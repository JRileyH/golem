"""Running a validated project with docker compose, and routing it.

A project's variants (deploy.py) run the same way, each as a compose project of its own,
golemv-<slug>-<variant>, with volumes of its own, at the project's own address for anyone
holding its cookie: golem-<slug>=<variant>."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import yaml

from .validate import APPS_NETWORK, OWN_IMAGE_RE, Project

LOGGING = {"driver": "json-file", "options": {"max-size": "10m", "max-file": "3"}}
PROJECT_PREFIX = "golem-"
VARIANT_PREFIX = "golemv-"  # no project's name starts with it: theirs are golem-<slug>
VARIANT_PRIORITY = 10_000  # over a project's own route, whose priority is its rule's length
COPIER = "busybox:1.37"  # copies a project's volume into a variant's (Docker.copy_volume)


class ComposeError(Exception):
    def __init__(self, step: str, output: str):
        super().__init__(f"docker compose {step} failed")
        self.step = step
        self.output = output


def project_name(slug: str) -> str:
    return f"{PROJECT_PREFIX}{slug}"


def variant_key(slug: str, variant: str) -> str:
    """A variant's name among the deployer's: its slug and its name, which has no `-` (validate.VARIANT_RE)."""
    return f"{slug}-{variant}"


def network_alias(slug: str, variant: str = "") -> str:
    # Dotted, so it can't collide with any service or container name (see validate.SERVICE_NAME_RE).
    return f"{variant}.{slug}.golem" if variant else f"{slug}.golem"


def cookie_name(slug: str) -> str:
    """The cookie that says which of a project's variants a browser sees: none for the project itself."""
    return f"golem-{slug}"


def override(slug: str, sha: str, org: str, project: Project, variant: str = "") -> dict:
    """What the deployer layers over every project: ignored by any Traefik on the box that reads
    Docker labels, logs rotated,
    public service on the apps network, and the project's own images pinned to the commit."""
    labels = {"traefik.enable": "false", "golem.slug": slug, **({"golem.variant": variant} if variant else {})}
    services = {
        name: {
            "labels": dict(labels),
            "restart": "unless-stopped",
            "logging": LOGGING,
        }
        for name in project.services
    }
    # A compose file can't know its own commit, so it names the project's images untagged and the
    # deployer pins them to the commit being deployed. Its own images (golem.local/<slug>) are in
    # Docker already, loaded from that commit's build (images.py), and exist nowhere else: never
    # pulled. A project still on ghcr.io has its images pinned too, and pulled as before.
    old = f"ghcr.io/{org}/{slug}"
    for name, image in project.images.items():
        if is_own(slug, image):
            services[name]["image"] = f"{image}:{sha}"
            services[name]["pull_policy"] = "never"
        elif image == old or (image.startswith(old + "/") and ":" not in image and "@" not in image):
            services[name]["image"] = f"{image}:{sha}"
    services[project.public_service]["networks"] = {
        "default": {},
        APPS_NETWORK: {"aliases": [network_alias(slug, variant)]},
    }
    return {"services": services, "networks": {APPS_NETWORK: {"external": True, "name": APPS_NETWORK}}}


def is_own(slug: str, image: str) -> bool:
    """Whether a compose file's image is one of the project's own, as validation lets it be named:
    golem.local/<slug> or golem.local/<slug>/<name>, untagged."""
    found = OWN_IMAGE_RE.fullmatch(image) if isinstance(image, str) else None
    return bool(found) and found["slug"] == slug and not found["pin"]


def own_images(slug: str, sha: str, project: Project) -> list[str]:
    """The project's own images a deploy of commit `sha` runs, by the names Docker must hold them under."""
    return sorted({f"{image}:{sha}" for image in project.images.values() if is_own(slug, image)})


def pulled(override_data: dict) -> list[str]:
    """The services whose images are pulled before a deploy: all but those the override says never to pull."""
    return [name for name, service in override_data["services"].items() if service.get("pull_policy") != "never"]


def route(slug: str, port: int, base_domain: str) -> dict:
    """Traefik dynamic config: <slug>.<base_domain> -> the public service. Routes name no
    entrypoint: they get Traefik's default ones (HTTPS on a server, HTTP locally)."""
    return _route(slug, base_domain, f"http://{network_alias(slug)}:{port}")


def variant_route(slug: str, variant: str, port: int, base_domain: str) -> dict:
    """Traefik dynamic config: <slug>.<base_domain>, with the cookie golem-<slug>=<variant>, -> the
    variant's public service, over the project's own route. Named <slug>_<variant>: a slug has no `_`."""
    name = f"{slug}_{variant}"
    cookie = rf"(^|;\s*){cookie_name(slug)}={variant}(;|$)"
    routes = _route(name, base_domain, f"http://{network_alias(slug, variant)}:{port}")
    routes["http"]["routers"][name] = {
        "rule": f"Host(`{slug}.{base_domain}`) && HeaderRegexp(`Cookie`, `{cookie}`)",
        "service": name,
        "priority": VARIANT_PRIORITY,
    }
    return routes


def golem_route(base_domain: str) -> dict:
    """golem's own hosts: the status page at golem.<base_domain> and the projects page at
    projects.<base_domain>. Both are reserved slugs, so no project can claim them."""
    routes = _route("golem", base_domain, "http://golem:8000")
    routes["http"]["routers"]["projects"] = {"rule": f"Host(`projects.{base_domain}`)", "service": "golem"}
    return routes


def _route(name: str, base_domain: str, url: str) -> dict:
    return {
        "http": {
            "routers": {name: {"rule": f"Host(`{name}.{base_domain}`)", "service": name}},
            "services": {name: {"loadBalancer": {"servers": [{"url": url}]}}},
        }
    }


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text)
    tmp.replace(path)


def dump(data: dict) -> str:
    return yaml.safe_dump(data, sort_keys=False)


class Docker:
    """Compose projects under one directory, named <prefix><key>: the projects (golem-<slug>), or
    their variants (golemv-<slug>-<variant>: variant_key)."""

    def __init__(self, projects_dir: Path, pull_policy: str, prefix: str = PROJECT_PREFIX):
        self.projects_dir = projects_dir
        self.pull_policy = pull_policy
        self.prefix = prefix

    def dir(self, slug: str) -> Path:
        return self.projects_dir / slug

    def volume(self, slug: str, name: str) -> str:
        """The Docker volume a compose project's volume `name` is: every volume has no options, so it's <project>_<name>."""
        return f"{self.prefix}{slug}_{name}"

    def login(self, registry: str, user: str, token: str) -> None:
        result = subprocess.run(
            ["docker", "login", registry, "--username", user, "--password-stdin"],
            input=token,
            capture_output=True,
            text=True,
            env=_clean_env(),
            timeout=30,
        )
        if result.returncode != 0:
            raise SystemExit(f"docker login {registry} failed")

    def up(self, slug: str, compose_text: str, override_data: dict) -> None:
        d = self.dir(slug)
        write_atomic(d / "compose.yml", compose_text)
        write_atomic(d / "override.yml", dump(override_data))
        self._pull(slug, override_data)
        self._check("up", self._compose(slug, "up", "--detach", "--remove-orphans"))

    def _pull(self, slug: str, override_data: dict) -> None:
        """Pull what a deploy needs from a registry: named service by service, so a project's own
        images, which are in no registry, are never asked for."""
        wanted = pulled(override_data)
        if self.pull_policy == "always" and wanted:
            self._check("pull", self._compose(slug, "pull", *wanted))

    def create(self, slug: str, compose_text: str, override_data: dict) -> None:
        """The project's containers, networks and volumes, made but not started."""
        d = self.dir(slug)
        write_atomic(d / "compose.yml", compose_text)
        write_atomic(d / "override.yml", dump(override_data))
        self._pull(slug, override_data)
        self._check("create", self._compose(slug, "up", "--no-start"))

    def pause(self, slug: str) -> None:
        self._check("pause", self._compose(slug, "pause"))

    def unpause(self, slug: str) -> None:
        self._check("unpause", self._compose(slug, "unpause"))

    def volume_exists(self, name: str) -> bool:
        return _docker("volume", "inspect", name).returncode == 0

    def copy_volume(self, source: str, target: str) -> None:
        """Everything in one volume into another (both by name, checked: validate.VOLUME_NAME_RE)."""
        result = _docker(
            "run", "--rm", "--network", "none",
            "--mount", f"type=volume,src={source},dst=/from,readonly", "--mount", f"type=volume,src={target},dst=/to",
            COPIER, "cp", "-a", "/from/.", "/to/",
        )  # fmt: skip
        self._check("copy", result)

    def image_id(self, name: str) -> str:
        """The id of the image Docker holds under `name`, or "" if it holds none."""
        result = _docker("image", "inspect", "--format", "{{.Id}}", name)
        return result.stdout.strip() if result.returncode == 0 else ""

    def load(self, path: Path) -> list[str]:
        """Load an image file (checked first: images.py). The names Docker says it loaded."""
        result = _docker("load", "--input", str(path))
        self._check("load", result)
        said = "Loaded image: "
        return [line[len(said) :].strip() for line in result.stdout.splitlines() if line.startswith(said)]

    def remove_image(self, name: str) -> bool:
        """Take a name off an image; the image goes, and its disk space comes back, when that was
        its last name. Never forced: Docker refuses for an image a container uses, and it stays.
        Whether the name went."""
        return _docker("image", "rm", name).returncode == 0

    def images(self) -> list[dict]:
        """Every image Docker holds, a row for each name it has: repo, tag, digest and id. An
        image with no tag has the tag `<none>`."""
        result = _docker("image", "ls", "--no-trunc", "--digests", "--format", "{{json .}}")
        self._check("images", result)
        rows = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
        return [{"repo": r.get("Repository", ""), "tag": r.get("Tag", ""), "digest": r.get("Digest", ""), "id": r.get("ID", "")} for r in rows]

    def image_sizes(self, ids: list[str]) -> dict[str, int]:
        """The size in bytes of each image, by id. One Docker no longer holds is left out."""
        sizes = {}
        for image in ids:  # one at a time: a missing image fails only its own answer
            result = _docker("image", "inspect", "--format", "{{.Size}}", image)
            if result.returncode == 0 and result.stdout.strip().isdigit():
                sizes[image] = int(result.stdout.strip())
        return sizes

    def down(self, slug: str, volumes: bool = False) -> None:
        # Data goes only with volumes=True, from /delete. Every volume a project can declare
        # has no options (validate.py), so they are all golem-<slug>_* and nobody else's.
        self._check("down", self._compose(slug, "down", "--remove-orphans", *(["--volumes"] if volumes else [])))

    def ps(self, slug: str) -> list[dict]:
        result = self._compose(slug, "ps", "--all", "--format", "json")
        if result.returncode != 0:
            return []
        containers = []
        for line in result.stdout.splitlines():
            parsed = json.loads(line) if line.strip() else []
            containers.extend(parsed if isinstance(parsed, list) else [parsed])
        return [{"service": c.get("Service"), "state": c.get("State"), "status": c.get("Status")} for c in containers]

    def logs(self, slug: str, service: str | None, tail: int) -> str:
        args = ["logs", "--no-color", "--tail", str(tail)]
        if service:
            args.append(service)
        result = self._compose(slug, *args)
        return result.stdout + result.stderr

    def _compose(self, slug: str, *args: str) -> subprocess.CompletedProcess:
        d = self.dir(slug)
        files = [a for f in ("compose.yml", "override.yml") if (d / f).exists() for a in ("--file", str(d / f))]
        return subprocess.run(
            ["docker", "compose", "--project-name", f"{self.prefix}{slug}", *files, *args],
            capture_output=True,
            text=True,
            env=_clean_env(),
            cwd=d if d.exists() else None,
            timeout=600,
        )

    @staticmethod
    def _check(step: str, result: subprocess.CompletedProcess) -> None:
        if result.returncode != 0:
            raise ComposeError(step, (result.stdout + result.stderr)[-4000:])


def _docker(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", *args], capture_output=True, text=True, env=_clean_env(), timeout=600)


def _clean_env() -> dict[str, str]:
    """Compose runs with almost nothing in its environment, so a project can't read the deployer's tokens."""
    keep = ("PATH", "HOME", "DOCKER_HOST", "DOCKER_CONFIG")
    return {k: os.environ[k] for k in keep if k in os.environ}
