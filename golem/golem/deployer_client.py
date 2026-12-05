"""golem's own calls to the deployer. Workers only read from it (`golem-deploy`)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

import httpx

log = logging.getLogger(__name__)

NOT_DEPLOYED = "has not been deployed"
DEPLOY_TIMEOUT = 900  # fetching the commit's image from GitHub, pulling the others and waiting for the site to answer
# The deployer's codes for a commit whose image is neither on GitHub nor on the box (its
# artifact lasts a day; a kept image exists only where it was fetched): the build can make it again.
IMAGE_GONE = frozenset({"image-missing", "image-expired"})
KEEP_MIN, KEEP_MAX = 1, 20  # how many of a project's releases may have their images kept (deployer/images.py)
UPGRADE_TIMEOUT = 600  # fetching, fast-forwarding and bootstrap.sh; the rebuild happens after it answers


class DeployerError(Exception):
    """The deployer couldn't be reached or isn't set up right: not the project's fault."""


class NotConnected(DeployerError):
    """The box has no GitHub App yet, or it isn't installed on the org (Settings, GitHub)."""


@dataclass(frozen=True)
class Deployment:
    ok: bool
    url: str = ""
    problem: str = ""  # why it didn't deploy, for a worker to fix: rejected rules, or the app's logs
    code: str = ""  # the deployer's name for the kind of refusal, when golem itself can act on it (IMAGE_GONE)


class Deployer(Protocol):
    async def deploy(self, slug: str, sha: str) -> Deployment: ...
    async def deploy_variant(self, slug: str, variant: str, sha: str) -> Deployment: ...
    async def stop_variant(self, slug: str, variant: str) -> None: ...
    async def variants(self) -> list[dict]: ...
    async def validate(self, slug: str, sha: str) -> Deployment: ...
    async def stop(self, slug: str) -> None: ...
    async def delete(self, slug: str) -> None: ...
    async def projects(self) -> list[str]: ...
    async def version(self, fetch: bool = False) -> dict: ...
    async def upgrade(self) -> dict: ...
    async def github(self, fresh: bool = False) -> dict: ...
    async def github_connect(self, code: str) -> dict: ...
    async def github_disconnect(self) -> dict: ...
    async def github_token(self, slug: str, access: str) -> dict: ...
    async def github_repo(self, slug: str, description: str) -> dict: ...
    async def images(self) -> dict: ...
    async def images_keep(self, keep: int) -> dict: ...


class DeployerClient:
    def __init__(self, url: str, secret: str, admin_secret: str = "", client: httpx.AsyncClient | None = None):
        self.client = client or httpx.AsyncClient(base_url=url, headers={"X-Deployer-Secret": secret}, timeout=120)
        self.admin_secret = admin_secret

    async def deploy(self, slug: str, sha: str) -> Deployment:
        """Deploy a pushed commit whose checks passed."""
        return await self._deploy("/deploy", {"slug": slug, "sha": sha})

    async def deploy_variant(self, slug: str, variant: str, sha: str) -> Deployment:
        """A PR's commit, its checks passed, as one of the project's variants (trials.py): at the
        project's address for anyone with its cookie, on a copy of its data made the first time."""
        return await self._deploy("/variant", {"slug": slug, "variant": variant, "sha": sha})

    async def stop_variant(self, slug: str, variant: str) -> None:
        """A variant gone, with its copies of the project's data. Not being there is fine."""
        try:
            r = await self.client.post("/variant/stop", json={"slug": slug, "variant": variant})
        except httpx.HTTPError as e:
            raise DeployerError(f"the deployer didn't answer ({type(e).__name__})") from None
        if r.status_code != 200:
            raise DeployerError(_problem(r))

    async def variants(self) -> list[dict]:
        """Every variant the deployer is running: {slug, variant, sha, deployed_at}."""
        try:
            r = await self.client.get("/variants")
        except httpx.HTTPError as e:
            raise DeployerError(f"the deployer didn't answer ({type(e).__name__})") from None
        if r.status_code != 200:
            raise DeployerError(_problem(r))
        return r.json()["variants"]

    async def _deploy(self, path: str, data: dict) -> Deployment:
        try:
            r = await self.client.post(path, json=data, timeout=DEPLOY_TIMEOUT)
            body = r.json()
        except httpx.HTTPError as e:
            raise DeployerError(f"the deployer didn't answer ({type(e).__name__})") from None
        except ValueError:
            raise DeployerError(f"the deployer said {r.status_code}") from None
        if body.get("ok"):
            return Deployment(True, url=body.get("url", ""))
        if r.status_code == 422:  # the project broke a rule
            return Deployment(False, problem="\n".join(body.get("reasons") or []), code=str(body.get("code") or ""))
        if r.status_code == 502 and "logs" in body:  # it started but didn't answer
            return Deployment(False, problem=f"{body.get('error')}\n\nLogs:\n{str(body['logs'])[-4000:]}")
        raise DeployerError(_problem(r))

    async def validate(self, slug: str, sha: str) -> Deployment:
        """Whether a pushed commit's deploy/compose.yml passes the deployer's rules, deploying nothing."""
        try:
            r = await self.client.post("/validate", json={"slug": slug, "sha": sha})
            body = r.json()
        except httpx.HTTPError as e:
            raise DeployerError(f"the deployer didn't answer ({type(e).__name__})") from None
        except ValueError:
            raise DeployerError(f"the deployer said {r.status_code}") from None
        if body.get("ok"):
            return Deployment(True)
        if r.status_code == 422:
            return Deployment(False, problem="\n".join(body.get("reasons") or []))
        raise DeployerError(_problem(r))

    async def stop(self, slug: str) -> None:
        """Stop a project, keeping its data. Not having been deployed is fine."""
        try:
            r = await self.client.post("/stop", json={"slug": slug})
        except httpx.HTTPError as e:
            log.warning("stopping %s: %s", slug, e)
            return
        if r.status_code != 200 and NOT_DEPLOYED not in r.text:
            log.warning("stopping %s: %s %s", slug, r.status_code, r.text[:300])

    async def delete(self, slug: str) -> None:
        """Take a project down and delete its data and route. Not having been deployed is fine."""
        try:
            r = await self.client.post(
                "/delete", json={"slug": slug}, headers={"X-Deployer-Admin-Secret": self.admin_secret}
            )
        except httpx.HTTPError as e:
            raise DeployerError(f"the deployer didn't answer ({type(e).__name__})") from None
        if r.status_code != 200 and NOT_DEPLOYED not in r.text:
            raise DeployerError(_problem(r))

    async def projects(self) -> list[str]:
        """Every project the deployer has deploy files for, running or stopped."""
        try:
            r = await self.client.get("/projects")
        except httpx.HTTPError as e:
            raise DeployerError(f"the deployer didn't answer ({type(e).__name__})") from None
        if r.status_code != 200:
            raise DeployerError(_problem(r))
        return r.json()["projects"]

    async def version(self, fetch: bool = False) -> dict:
        """golem's own version: what's running, what GitHub has on the box's channel (fetched first if `fetch`), the last upgrade."""
        try:
            r = await self.client.get("/version", params={"fetch": "1"} if fetch else None)
        except httpx.HTTPError as e:
            raise DeployerError(f"the deployer didn't answer ({type(e).__name__})") from None
        if r.status_code != 200:
            raise DeployerError(_problem(r))
        return {k: v for k, v in r.json().items() if k != "ok"}

    async def upgrade(self) -> dict:
        """Upgrade golem to the latest on its channel: {from, to}. The stack restarts after this answers."""
        try:
            r = await self.client.post("/upgrade", headers={"X-Deployer-Admin-Secret": self.admin_secret}, timeout=UPGRADE_TIMEOUT)
        except httpx.HTTPError as e:
            raise DeployerError(f"the deployer didn't answer ({type(e).__name__})") from None
        if r.status_code != 200:
            raise DeployerError(_problem(r))
        return {k: v for k, v in r.json().items() if k != "ok"}

    # The box's own GitHub App. Its key stays in the deployer (deployer/github_app.py): golem
    # passes on the code that makes it, and asks for what it needs with the admin secret, which
    # no worker holds.

    async def github(self, fresh: bool = False) -> dict:
        """Whether the App is connected and installed on the org, and what it lacks. `fresh` asks GitHub again."""
        try:
            r = await self.client.get("/github", params={"fresh": "1"} if fresh else None)
        except httpx.HTTPError as e:
            raise DeployerError(f"the deployer didn't answer ({type(e).__name__})") from None
        if r.status_code != 200:
            raise DeployerError(_problem(r))
        return {k: v for k, v in r.json().items() if k != "ok"}

    async def github_connect(self, code: str) -> dict:
        """Hand on the one-time code GitHub gave the browser; the deployer trades it for the App. The new status."""
        return await self._github("/github/connect", {"code": code})

    async def github_disconnect(self) -> dict:
        """Have the deployer forget the App. The new status."""
        return await self._github("/github/disconnect", None)

    async def github_token(self, slug: str, access: str) -> dict:
        """A 1-hour token for one project's repo, `read` or `write`: {token, expires_at}. NotConnected without an App."""
        return await self._github("/github/token", {"slug": slug, "access": access})

    async def github_repo(self, slug: str, description: str) -> dict:
        """Have the deployer create <org>/<slug>, private: {repo, url}."""
        return await self._github("/github/repo", {"slug": slug, "description": description})

    async def images(self) -> dict:
        """How many of each project's releases have their images kept on the box, and about what
        the kept images weigh: {keep, min, max, projects: [{slug, images, bytes}], bytes}."""
        try:
            r = await self.client.get("/images")
        except httpx.HTTPError as e:
            raise DeployerError(f"the deployer didn't answer ({type(e).__name__})") from None
        if r.status_code != 200:
            raise DeployerError(_problem(r))
        return {k: v for k, v in r.json().items() if k != "ok"}

    async def images_keep(self, keep: int) -> dict:
        """Set how many are kept. The Architect's to set: it takes the admin secret, which no worker holds."""
        return await self._github("/images/keep", {"keep": keep})

    async def _github(self, path: str, data: dict | None) -> dict:
        try:
            r = await self.client.post(path, json=data, headers={"X-Deployer-Admin-Secret": self.admin_secret})
        except httpx.HTTPError as e:
            raise DeployerError(f"the deployer didn't answer ({type(e).__name__})") from None
        if r.status_code == 409:
            raise NotConnected(_problem(r))
        if r.status_code != 200:
            raise DeployerError(_problem(r))
        return {k: v for k, v in r.json().items() if k != "ok"}


class OfflineDeployer:
    """For HARNESS=fake: every deploy works and nothing is running."""

    def __init__(self, url: str):
        self.url = url

    async def deploy(self, slug: str, sha: str) -> Deployment:
        return Deployment(True, url=self.url.format(slug=slug))

    async def deploy_variant(self, slug: str, variant: str, sha: str) -> Deployment:
        return Deployment(True, url=self.url.format(slug=slug))

    async def stop_variant(self, slug: str, variant: str) -> None:
        pass

    async def variants(self) -> list[dict]:
        return []

    async def validate(self, slug: str, sha: str) -> Deployment:
        return Deployment(True)

    async def stop(self, slug: str) -> None:
        pass

    async def delete(self, slug: str) -> None:
        pass

    async def projects(self) -> list[str]:
        return []

    async def version(self, fetch: bool = False) -> dict:
        return {"enabled": False, "reason": "there's no deployer with HARNESS=fake"}

    async def upgrade(self) -> dict:
        raise DeployerError("there's no deployer with HARNESS=fake")

    async def github(self, fresh: bool = False) -> dict:
        return {"enabled": False, "connected": False}

    async def github_connect(self, code: str) -> dict:
        raise DeployerError("there's no deployer with HARNESS=fake")

    async def github_disconnect(self) -> dict:
        raise DeployerError("there's no deployer with HARNESS=fake")

    async def github_token(self, slug: str, access: str) -> dict:
        raise NotConnected("there's no GitHub with HARNESS=fake")

    async def github_repo(self, slug: str, description: str) -> dict:
        raise DeployerError("there's no deployer with HARNESS=fake")

    async def images(self) -> dict:
        return {"enabled": False}

    async def images_keep(self, keep: int) -> dict:
        raise DeployerError("there's no deployer with HARNESS=fake")


def _problem(r: httpx.Response) -> str:
    try:
        body = r.json()
    except ValueError:
        return f"the deployer said {r.status_code}"
    return "; ".join(body.get("reasons") or [body.get("error") or f"the deployer said {r.status_code}"])
