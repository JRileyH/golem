"""The box's own GitHub App: its private key, and the 1-hour tokens made with it.

The Architect makes the App from golem's Settings (a manifest, then Install on the org). GitHub
hands the browser a one-time code; golem passes it here, and this container trades it for the
App's key. The key is worth more than any token: it never expires and can mint a token for
anything the App may do. So it stays here, beside the Docker socket, in one file only this
container reads. golem's container, where every worker runs, never sees it.

What leaves is a token for one repo, for an hour, with exactly the permissions of its use:
`write` for golem's own steps, `read` for an agent run. Repo administration never leaves at
all: the permission that creates a repo also deletes repos, so this module offers "create" and
nothing else.
"""

from __future__ import annotations

import base64
import json
import os
import re
import threading
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

from .source import GitHubError
from .validate import Rejected, check_slug

API = "https://api.github.com"
API_VERSION = "2022-11-28"

# What the App is asked for when it's made (golem's manifest asks for exactly these), and so
# what its installation should hold. Metadata read comes with any of them.
WANTED = {
    "administration": "write",
    "contents": "write",
    "pull_requests": "write",
    "issues": "write",
    "workflows": "write",
    "actions": "write",
}
# What a token carries, by its use. Nothing here holds administration.
ACCESS = {
    # golem's own steps on a project: clone, push, PR, merge, issues, labels, reading and re-running CI.
    "write": {"contents": "write", "pull_requests": "write", "issues": "write", "workflows": "write", "actions": "write"},
    # An agent run: it reads its own project's repo and nothing else.
    "read": {"contents": "read", "pull_requests": "read", "issues": "read", "actions": "read"},
}
# The deployer's own reads before a deploy: the compose file and the commit's workflow runs.
DEPLOY = {"contents": "read", "actions": "read"}
CREATE = {"administration": "write"}

MIN_LEFT = 30 * 60  # a token handed out always has at least this long to live
JWT_LIFE = 9 * 60  # GitHub allows the App's own signed requests 10 minutes at most
STATUS_FOR = 60  # how long what GitHub said about the installation is believed
CODE_RE = re.compile(r"[A-Za-z0-9_-]{1,255}")
MAX_DESCRIPTION = 350  # GitHub's own limit
LEVELS = {"read": 1, "write": 2, "admin": 3}

NOT_CONNECTED = "GitHub isn't connected: Settings, Connect GitHub"


class NotConnected(GitHubError):
    """There is no App yet, or it isn't installed on the org."""


class AppStore:
    """The App as GitHub gave it, key included, in one file only this user can read."""

    def __init__(self, path: Path):
        self.path = path

    def load(self) -> dict | None:
        try:
            return json.loads(self.path.read_text())
        except FileNotFoundError:
            return None

    def save(self, app: dict) -> None:
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        # Made 600 from its first byte: never readable by anyone else, even for a moment.
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(json.dumps(app))
        os.chmod(tmp, 0o600)  # an old .tmp left by a crash keeps its mode through O_CREAT
        os.replace(tmp, self.path)

    def forget(self) -> None:
        self.path.unlink(missing_ok=True)


def app_jwt(app_id: int | str, pem: str, now: float) -> str:
    """The App's own signature on a request (RS256): who it is, for the next few minutes."""
    key = serialization.load_pem_private_key(pem.encode(), password=None)
    # Issued a minute ago, for a clock that runs ahead of GitHub's.
    claims = {"iat": int(now) - 60, "exp": int(now) + JWT_LIFE, "iss": str(app_id)}
    signing = f"{_b64({'alg': 'RS256', 'typ': 'JWT'})}.{_b64(claims)}"
    signature = key.sign(signing.encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{signing}.{base64.urlsafe_b64encode(signature).rstrip(b'=').decode()}"


def _b64(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data, separators=(",", ":")).encode()).rstrip(b"=").decode()


class GitHubApp:
    def __init__(self, org: str, store: AppStore, client: httpx.Client | None = None, now: Callable[[], float] = time.time):
        self.org = org
        self.store = store
        self.now = now
        self.client = client or httpx.Client(base_url=API, timeout=15)
        self.lock = threading.Lock()  # one mint at a time: two askers share the token the first one made
        self.tokens: dict[tuple[str, str], tuple[str, float]] = {}  # (slug, use) -> the token, when it expires
        self.seen: tuple[float, dict] | None = None  # when GitHub was last asked about the installation, what it said

    # --- Connecting --------------------------------------------------------------------------

    @property
    def connected(self) -> bool:
        return self.store.load() is not None

    def connect(self, code: object) -> dict:
        """Trade the one-time code GitHub gave the browser for the App itself, and keep it."""
        if not isinstance(code, str) or not CODE_RE.fullmatch(code):
            raise Rejected(["code must be the one-time code GitHub sent back"])
        app = self.store.load()
        if app:
            raise Rejected([f"GitHub is already connected as `{app['slug']}`: disconnect it first"])
        r = self.client.post(f"/app-manifests/{code}/conversions", headers=self._headers())
        if r.status_code in (404, 422):
            raise Rejected(["GitHub doesn't know that code: it works once, within an hour. Start again from Connect GitHub"])
        _check(r, "creating the App")
        made = r.json()
        owner = (made.get("owner") or {}).get("login", "")
        if owner.lower() != self.org.lower():
            raise Rejected([f"that App belongs to `{owner}`, not `{self.org}` (GITHUB_ORG): delete it on GitHub and start again"])
        self.store.save({"id": made["id"], "slug": made["slug"], "name": made["name"], "url": made["html_url"], "pem": made["pem"]})
        self._forget_memory()
        return self.status()

    def disconnect(self) -> dict:
        """Forget the App and every token made with it. The App itself stays on GitHub until deleted there."""
        self.store.forget()
        self._forget_memory()
        return self.status()

    def status(self, fresh: bool = False) -> dict:
        """Whether there's an App, whether it's installed on the org, and what it's missing."""
        app = self.store.load()
        if not app:
            return {"connected": False, "org": self.org, "wanted": dict(WANTED)}  # what golem's manifest asks GitHub for: stated here alone
        base = {
            "connected": True,
            "org": self.org,
            "app": app["slug"],
            "name": app["name"],
            "url": app["url"],
            "install_url": f"{app['url']}/installations/new",
        }
        try:
            installation = self._installation(app, fresh)
        except NotConnected:
            return {**base, "installed": False, "missing": sorted(WANTED)}
        granted = installation.get("permissions") or {}
        missing = sorted(p for p, level in WANTED.items() if LEVELS.get(granted.get(p, ""), 0) < LEVELS[level])
        return {
            **base,
            "installed": True,
            "missing": missing,
            "all_repos": installation.get("repository_selection") == "all",
            "suspended": bool(installation.get("suspended_at")),
        }

    # --- Tokens ------------------------------------------------------------------------------

    def token(self, slug: object, access: object) -> dict:
        """A token for one project's repo, to hand to golem: `read` or `write`."""
        if not isinstance(access, str) or access not in ACCESS:
            raise Rejected([f"access must be one of: {', '.join(sorted(ACCESS))}"])
        token, expires = self._token(check_slug(slug), access, ACCESS[access])
        return {"token": token, "expires_at": int(expires)}

    def deploy_token(self, slug: str) -> str:
        """The deployer's own read of a project before deploying it. Never leaves this container."""
        return self._token(check_slug(slug), "deploy", DEPLOY)[0]

    def create_repo(self, slug: object, description: object = "") -> dict:
        """Make <org>/<slug>, private. The token that can do it is made here, used once and revoked."""
        slug = check_slug(slug)
        if not isinstance(description, str) or len(description) > MAX_DESCRIPTION or any(ord(c) < 32 for c in description):
            raise Rejected([f"description must be one line of at most {MAX_DESCRIPTION} characters"])
        with self.lock:
            token, _ = self._mint(CREATE, None)
        try:
            r = self.client.post(
                f"/orgs/{self.org}/repos",
                headers=self._headers(token),
                json={"name": slug, "description": description, "private": True},
            )
            if r.status_code == 422:
                raise Rejected([f"{self.org}/{slug} already exists on GitHub"])
            _check(r, f"creating {self.org}/{slug}")
        finally:
            # Best effort: it would expire within the hour anyway.
            try:
                self.client.delete("/installation/token", headers=self._headers(token))
            except httpx.HTTPError:
                pass
        return {"repo": f"{self.org}/{slug}", "url": r.json().get("html_url", "")}

    # --- Inside ------------------------------------------------------------------------------

    def _token(self, slug: str, use: str, permissions: dict[str, str]) -> tuple[str, float]:
        with self.lock:
            held = self.tokens.get((slug, use))
            if held and held[1] - self.now() >= MIN_LEFT:
                return held
            made = self._mint(permissions, slug)
            self.tokens[(slug, use)] = made
            return made

    def _mint(self, permissions: dict[str, str], slug: str | None) -> tuple[str, float]:
        """An installation token with exactly these permissions, for one repo (or, with no slug, the org's)."""
        app = self._app()
        installation = self._installation(app)
        body: dict = {"permissions": permissions}
        if slug is not None:
            body["repositories"] = [slug]
        r = self.client.post(f"/app/installations/{installation['id']}/access_tokens", headers=self._signed(app), json=body)
        if r.status_code == 404:  # uninstalled since we last looked
            self.seen = None
            raise NotConnected(f"the GitHub App isn't installed on {self.org}: Settings, Install")
        if r.status_code == 422:
            what = f"{self.org}/{slug}" if slug else self.org
            raise GitHubError(f"GitHub refused a token for {what}: {_message(r)} (does the repo exist, and does the App hold these permissions?)")
        _check(r, "making a token")
        made = r.json()
        return made["token"], datetime.fromisoformat(made["expires_at"]).timestamp()

    def _app(self) -> dict:
        app = self.store.load()
        if not app:
            raise NotConnected(NOT_CONNECTED)
        return app

    def _installation(self, app: dict, fresh: bool = False) -> dict:
        """The App's installation on the org, found with the App's own key. An installation id
        from anywhere else (the address GitHub sends the browser back to) is never used: GitHub
        warns that one can be forged."""
        if self.seen and not fresh and self.now() - self.seen[0] < STATUS_FOR:
            return self.seen[1]
        r = self.client.get(f"/orgs/{self.org}/installation", headers=self._signed(app))
        if r.status_code == 404:
            self.seen = None
            raise NotConnected(f"the GitHub App isn't installed on {self.org}: Settings, Install")
        _check(r, "finding the App's installation")
        self.seen = (self.now(), r.json())
        return self.seen[1]

    def _signed(self, app: dict) -> dict[str, str]:
        return self._headers(app_jwt(app["id"], app["pem"], self.now()))

    def _headers(self, bearer: str = "") -> dict[str, str]:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": API_VERSION}
        if bearer:
            headers["Authorization"] = f"Bearer {bearer}"
        return headers

    def _forget_memory(self) -> None:
        with self.lock:
            self.tokens.clear()
        self.seen = None


class Reader:
    """What the deployer reads a project's repo with before deploying it (source.Credential): the
    App once one is connected, else DEPLOYER_GITHUB_TOKEN if the box still has it (the old way,
    and how a box moves over without a reinstall), else nothing, and the deploy is refused."""

    def __init__(self, app: GitHubApp, fallback: str = ""):
        self.app = app
        self.fallback = fallback

    @property
    def using(self) -> str:
        return "app" if self.app.connected else "token" if self.fallback else "none"

    @property
    def name(self) -> str:
        return "the box's GitHub App" if self.app.connected else "DEPLOYER_GITHUB_TOKEN"

    def token(self, slug: str) -> str:
        if self.app.connected:
            return self.app.deploy_token(slug)
        if self.fallback:
            return self.fallback
        raise NotConnected(NOT_CONNECTED)


def _message(r: httpx.Response) -> str:
    try:
        return str(r.json().get("message", ""))
    except ValueError:
        return ""


def _check(r: httpx.Response, doing: str) -> None:
    if r.is_success:
        return
    hint = ""
    if r.status_code == 401:
        hint = "GitHub no longer knows this App (was it deleted?): Settings, Disconnect, then connect again"
    elif r.status_code == 403:
        hint = "the App lacks a permission, or the rate limit was hit"
    parts = [f"GitHub returned {r.status_code} {doing}", _message(r), hint]
    raise GitHubError("; ".join(p for p in parts if p))
