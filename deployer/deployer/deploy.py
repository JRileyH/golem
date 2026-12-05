"""The deploy, validate, stop, delete, status and logs operations behind the API.

A variant is another commit of a project, a PR's (golem's trial arms), served at the project's
own address to anyone with its cookie, golem-<slug>=<variant>; everyone else sees the project.
It runs as a compose project of its own (compose.VARIANT_PREFIX) on a copy of the project's
data: the first time it's deployed, each of the project's volumes is copied into the variant's,
with the project paused meanwhile so the copy is of one moment, as a snapshot would be. Its own
code can then migrate and write as it likes without touching the project's data. Stopping a
variant deletes it and its copies: it's only ever a preview."""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

import httpx

from . import compose
from .config import Settings
from .images import Store
from .source import Source
from .validate import VOLUME_NAME_RE, Rejected, check_sha, check_slug, check_variant, validate_compose

MAX_LOG_LINES = 1000
MAX_RELEASES = 50  # of one project, remembered: far more than the images ever kept


class DeployFailed(Exception):
    def __init__(self, message: str, logs: str = ""):
        super().__init__(message)
        self.message = message
        self.logs = logs


@dataclass
class State:
    sha: str
    services: list[str]
    public_service: str
    port: int
    deployed_at: str
    copied: list[str] | None = None  # a variant's: the project's volumes copied into its own when it was first deployed


class Deployer:
    def __init__(
        self,
        settings: Settings,
        source: Source,
        docker: compose.Docker,
        verify: Callable[..., str | None] | None = None,
        variants: compose.Docker | None = None,
        images: Store | None = None,
    ):
        self.settings = settings
        self.source = source
        self.docker = docker
        self.verify = verify or self.verify_through_traefik  # (slug, cookie="") -> the problem, or None
        # Each variant's deploy files in a directory of its own: /projects lists only the projects'.
        self.variants = variants or compose.Docker(docker.projects_dir.parent / "variants", docker.pull_policy, compose.VARIANT_PREFIX)
        # A project's own images, fetched from its commit's build when Docker lacks them.
        self.images = images or Store(source, docker, settings.data_dir / "images", settings.image_max_mb, settings.org)

    def fetch(self, slug: str, sha: str) -> str:
        """The compose file at a pushed commit, for a valid slug and sha."""
        check_slug(slug)
        check_sha(sha)
        return self.source.compose_file(slug, sha)

    def validate(self, slug: str, sha: str) -> dict:
        """Whether the compose file at a pushed commit passes every rule, by the same code and
        policy as a deploy, without deploying it or looking at its checks. golem asks before it
        takes on a repo it didn't make."""
        project = validate_compose(self.fetch(slug, sha), slug, self.settings.policy)
        return {"services": list(project.services), "public_service": project.public_service, "port": project.public_port}

    def deploy(self, slug: str, sha: str) -> dict:
        text = self.fetch(slug, sha)
        if self.settings.require_checks:
            failing = self.source.failing_checks(slug, sha)
            if failing:
                raise Rejected([f"checks have not all passed on {sha[:7]}: {', '.join(failing)}"])
        project = validate_compose(text, slug, self.settings.policy)
        image = self.images.ensure(slug, sha, project)
        override = compose.override(slug, sha, self.settings.org, project)

        try:
            self.docker.up(slug, text, override)
        except compose.ComposeError as e:
            raise DeployFailed(str(e), e.output) from None

        # Record what's running before verifying, so /logs and /stop work on a broken deploy.
        state = State(sha, list(project.services), project.public_service, project.public_port, _now())
        compose.write_atomic(self.state_path(slug), json.dumps(asdict(state), indent=2))
        route = compose.route(slug, project.public_port, self.settings.base_domain)
        compose.write_atomic(self.route_path(slug), compose.dump(route))

        problem = self.verify(slug)
        if problem:
            raise DeployFailed(f"{self.url(slug)} did not respond: {problem}", self.docker.logs(slug, None, 50))
        self.record_release(slug, sha, override)
        pruned = self.prune(slug)
        return {"url": self.url(slug), "sha": sha, **({"image": image} if image else {}), **({"pruned": pruned} if pruned else {})}

    def prune(self, slug: str) -> list[str]:
        """After a good deploy: the project's images go from Docker, but for those of its latest
        releases (as many as are kept, the live one first) and of its running previews. Never
        the deploy's failure: what couldn't be removed is still there next time."""
        commits: list[str] = []
        for release in reversed(self.releases(slug)):
            if release["sha"] not in commits:
                commits.append(release["sha"])
        keep = set(commits[: self.images.keep])
        keep |= {found["sha"] for found in self.list_variants()["variants"] if found["slug"] == slug and found["sha"]}
        try:
            return self.images.prune(slug, keep)
        except (compose.ComposeError, OSError, ValueError, subprocess.SubprocessError):
            return []

    def image_usage(self) -> dict:
        return self.images.usage(self.projects()["projects"])

    def record_release(self, slug: str, sha: str, override: dict) -> None:
        """A good live deploy, remembered: its commit, when, and Docker's id for each image the
        deployer pinned to the commit. These are what the kept images are kept for: a release
        whose images Docker still holds deploys again with nothing to download."""
        pinned = sorted({service["image"] for service in override["services"].values() if "image" in service})
        release = {"sha": sha, "deployed_at": _now(), "images": {name: self.docker.image_id(name) for name in pinned}}
        kept = [*self.releases(slug), release][-MAX_RELEASES:]
        compose.write_atomic(self.releases_path(slug), json.dumps(kept, indent=2))

    def releases(self, slug: str) -> list[dict]:
        """The project's good live deploys, oldest first. A commit deployed twice is there twice."""
        path = self.releases_path(slug)
        return json.loads(path.read_text()) if path.exists() else []

    def deploy_variant(self, slug: str, variant: str, sha: str) -> dict:
        """A commit of the project (a PR's, its checks passed) as one of its variants: at its own
        address for anyone with its cookie, on a copy of the project's data made the first time."""
        check_variant(variant)
        text = self.fetch(slug, sha)
        if self.settings.require_checks:
            failing = self.source.failing_checks(slug, sha)
            if failing:
                raise Rejected([f"checks have not all passed on {sha[:7]}: {', '.join(failing)}"])
        project = validate_compose(text, slug, self.settings.policy)
        bad = [v for v in project.volumes if not VOLUME_NAME_RE.fullmatch(v)]
        if bad:
            raise Rejected([f"volume names must match ^{VOLUME_NAME_RE.pattern}$: {', '.join(bad)}"])
        image = self.images.ensure(slug, sha, project)
        key, v = compose.variant_key(slug, variant), self.variants
        override = compose.override(slug, sha, self.settings.org, project, variant)
        previous = self.load_variant(slug, variant)
        try:
            if previous is None:  # the first time: its volumes, then the project's data copied into them
                v.create(key, text, override)
                copied = self.copy_data(slug, key, project.volumes)
            else:
                copied = previous.copied or []
            v.up(key, text, override)
        except compose.ComposeError as e:
            if previous is None:  # half made: gone, so the next try copies afresh
                self.remove_variant(slug, variant)
            raise DeployFailed(str(e), e.output) from None

        state = State(sha, list(project.services), project.public_service, project.public_port, _now(), copied)
        compose.write_atomic(v.dir(key) / "deployed.json", json.dumps(asdict(state), indent=2))
        route = compose.variant_route(slug, variant, project.public_port, self.settings.base_domain)
        compose.write_atomic(self.variant_route_path(slug, variant), compose.dump(route))

        problem = self.verify(slug, f"{compose.cookie_name(slug)}={variant}")
        if problem:
            raise DeployFailed(f"{self.url(slug)} with its cookie did not respond: {problem}", v.logs(key, None, 50))
        result = {"url": self.url(slug), "sha": sha, "variant": variant, "cookie": compose.cookie_name(slug), "copied": copied}
        return {**result, **({"image": image} if image else {})}

    def copy_data(self, slug: str, key: str, volumes: tuple[str, ...]) -> list[str]:
        """Each of the project's volumes the variant declares too, copied into the variant's, with
        the project paused meanwhile if it's running, and always started again. Those copied."""
        found = [name for name in volumes if self.docker.volume_exists(self.docker.volume(slug, name))]
        if not found:
            return []
        running = any(c.get("state") == "running" for c in self.docker.ps(slug))
        if running:
            self.docker.pause(slug)
        try:
            for name in found:
                self.docker.copy_volume(self.docker.volume(slug, name), self.variants.volume(key, name))
        finally:
            if running:
                self.docker.unpause(slug)
        return found

    def stop_variant(self, slug: str, variant: str) -> dict:
        """A variant taken down, with its copies of the project's data and its route. One that
        isn't there is fine: golem stops every variant it no longer wants, whatever happened."""
        check_slug(slug)
        check_variant(variant)
        had = self.variants.dir(compose.variant_key(slug, variant)).is_dir()
        if had:
            self.remove_variant(slug, variant)
        return {"stopped": had}

    def remove_variant(self, slug: str, variant: str) -> None:
        key = compose.variant_key(slug, variant)
        self.variant_route_path(slug, variant).unlink(missing_ok=True)
        try:
            self.variants.down(key, volumes=True)
        except compose.ComposeError as e:
            raise DeployFailed(str(e), e.output) from None
        shutil.rmtree(self.variants.dir(key), ignore_errors=True)

    def list_variants(self) -> dict:
        """Every variant with deploy files: its project, its name, its commit and when."""
        root, found = self.variants.projects_dir, []
        for d in sorted(root.iterdir()) if root.is_dir() else []:
            slug, _, variant = d.name.rpartition("-")
            state = self.load_variant(slug, variant) if slug else None
            found.append({"slug": slug, "variant": variant, "sha": state.sha if state else "", "deployed_at": state.deployed_at if state else ""})
        return {"variants": found}

    def load_variant(self, slug: str, variant: str) -> State | None:
        path = self.variants.dir(compose.variant_key(slug, variant)) / "deployed.json"
        return State(**json.loads(path.read_text())) if path.exists() else None

    def variant_route_path(self, slug: str, variant: str):
        return self.settings.routes_dir / f"{slug}.{variant}.yml"  # a slug has no `.`

    def stop(self, slug: str) -> dict:
        self.require_deployed(check_slug(slug))
        try:
            self.docker.down(slug)
        except compose.ComposeError as e:
            raise DeployFailed(str(e), e.output) from None
        self.route_path(slug).unlink(missing_ok=True)
        return {"stopped": slug}

    def delete(self, slug: str) -> dict:
        """Stop the project and delete its volumes, route and deploy files: all trace of it but the repo."""
        if not self.docker.dir(check_slug(slug)).is_dir():
            raise Rejected([f"`{slug}` has not been deployed"])
        for found in self.list_variants()["variants"]:  # its variants go with it
            if found["slug"] == slug:
                self.remove_variant(slug, found["variant"])
        try:
            self.docker.down(slug, volumes=True)
        except compose.ComposeError as e:
            raise DeployFailed(str(e), e.output) from None
        self.route_path(slug).unlink(missing_ok=True)
        shutil.rmtree(self.docker.dir(slug))
        try:  # its images go too: nothing is left to run them
            self.images.prune(slug, set())
        except (compose.ComposeError, OSError, ValueError, subprocess.SubprocessError):
            pass
        return {"deleted": slug}

    def projects(self) -> dict:
        """Every project with deploy files, running or stopped."""
        root = self.docker.projects_dir
        return {"projects": sorted(p.name for p in root.iterdir() if p.is_dir()) if root.is_dir() else []}

    def status(self, slug: str) -> dict:
        check_slug(slug)
        state = self.load_state(slug)
        return {
            "slug": slug,
            "deployed": asdict(state) if state else None,
            "route": self.url(slug) if self.route_path(slug).exists() else None,
            "containers": self.docker.ps(slug) if state else [],
            "releases": self.releases(slug),
        }

    def logs(self, slug: str, service: str | None, tail: str | None) -> dict:
        state = self.require_deployed(check_slug(slug))
        if service is not None and service not in state.services:
            raise Rejected([f"`{slug}` has no service `{service}` (services: {', '.join(state.services)})"])
        if tail is None:
            lines = 100
        elif tail.isdigit() and 1 <= int(tail) <= MAX_LOG_LINES:
            lines = int(tail)
        else:
            raise Rejected([f"tail must be a number from 1 to {MAX_LOG_LINES}"])
        return {"logs": self.docker.logs(slug, service, lines)}

    def verify_through_traefik(self, slug: str, cookie: str = "", attempts: int = 30, delay: float = 2) -> str | None:
        """Request the site through Traefik's internal entrypoint until it answers (with a
        variant's cookie, that variant). Returns the last problem, or None."""
        problem = "no response"
        headers = {"Host": f"{slug}.{self.settings.base_domain}", **({"Cookie": cookie} if cookie else {})}
        for _ in range(attempts):
            try:
                r = httpx.get(self.settings.traefik_url, headers=headers, timeout=5)
                # 404 is what Traefik returns before it has loaded the route.
                if r.status_code < 500 and r.status_code != 404:
                    return None
                problem = f"HTTP {r.status_code}"
            except httpx.HTTPError as e:
                problem = type(e).__name__
            time.sleep(delay)
        return problem

    def require_deployed(self, slug: str) -> State:
        state = self.load_state(slug)
        if state is None:
            raise Rejected([f"`{slug}` has not been deployed"])
        return state

    def load_state(self, slug: str) -> State | None:
        path = self.state_path(slug)
        return State(**json.loads(path.read_text())) if path.exists() else None

    def state_path(self, slug: str):
        return self.docker.dir(slug) / "deployed.json"

    def releases_path(self, slug: str):
        return self.docker.dir(slug) / "releases.json"

    def route_path(self, slug: str):
        return self.settings.routes_dir / f"{slug}.yml"

    def url(self, slug: str) -> str:
        """Traefik's port locally; on a server, https on the usual port, whether golem's
        Traefik holds 443 or a proxy in front of it does."""
        if self.settings.base_domain == "localhost":
            port = self.settings.edge_port.rpartition(":")[2]  # EDGE_PORT may be address:port
            return f"http://{slug}.localhost" + (f":{port}" if port else "")
        return f"https://{slug}.{self.settings.base_domain}"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
