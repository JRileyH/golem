"""Connecting the box to GitHub (docs/ux/pages/golem-settings.md: General, the GitHub card).

The box has a GitHub App of its own on its org, made from Settings rather than as tokens by hand:

1. Connect GitHub posts a manifest (what the App is and may do) to GitHub, with a `state` only a
   signed-in page of this golem could have made.
2. The Architect taps Create there; GitHub sends them back to /github/created with a one-time
   code, which golem hands to the deployer. The deployer trades it for the App and keeps its key:
   golem never sees it, so no run can read it.
3. golem sends them on to install the App on the org, and GitHub sends them back to
   /github/installed.

After that the deployer makes each project's tokens from the App (tokens.py).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import time

from .config import Settings
from .deployer_client import Deployer, DeployerError
from .tokens import Tokens

STATE_SECONDS = 3600  # as long as GitHub's one-time code works
STATUS_FOR = 30  # seconds the deployer's answer is reused: pages ask on every load
NAME_CHARS = 34  # GitHub's limit on an App's name
CODE_RE = re.compile(r"[A-Za-z0-9_-]{1,255}")


def app_name(domain: str) -> str:
    """The App's name, after the box's domain: names are unique across all of GitHub. The Architect
    can change it on GitHub's page if it's taken."""
    return ("golem-" + re.sub(r"[^a-z0-9]+", "-", domain.lower()).strip("-"))[:NAME_CHARS].rstrip("-")


def manifest(settings: Settings, wanted: dict[str, str]) -> dict:
    """What GitHub is asked to create. `wanted` is the deployer's list of permissions (its WANTED):
    the manifest asks for exactly those, and the deployer checks the installation holds them."""
    home = settings.url("golem")
    return {
        "name": app_name(settings.base_domain),
        "url": home,
        "redirect_url": f"{home}/github/created",
        "setup_url": f"{home}/github/installed",
        "public": False,  # only its own org can install it
        # GitHub wants an address even for a webhook that's off. Nothing is ever sent to it.
        "hook_attributes": {"url": f"{home}/github/hook", "active": False},
        "default_permissions": dict(wanted),
        "default_events": [],
    }


def create_url(org: str, state: str) -> str:
    """Where the manifest is posted: GitHub's new-App page for the org."""
    return f"https://github.com/organizations/{org}/settings/apps/new?state={state}"


def make_state(key: bytes, now: float) -> str:
    """Proof that a trip to GitHub began on a signed-in page here: a time it holds until, signed with
    the web app's key. It comes back with the code, so no one else's link can connect an App."""
    expires = str(int(now) + STATE_SECONDS)
    return f"{expires}.{_sign(key, expires)}"


def state_ok(key: bytes, state: str, now: float) -> bool:
    expires, _, signature = state.partition(".")
    return expires.isdigit() and int(expires) >= now and hmac.compare_digest(signature, _sign(key, expires))


def _sign(key: bytes, expires: str) -> str:
    return hmac.new(key, f"github:{expires}".encode(), hashlib.sha256).hexdigest()


def manifest_json(settings: Settings, wanted: dict[str, str]) -> str:
    return json.dumps(manifest(settings, wanted), separators=(",", ":"))


def problems(status: dict) -> list[str]:
    """What's wrong with a connected App, each as a sentence saying what to do. None: it works."""
    org = status.get("org", "the org")
    if not status.get("installed"):
        return [f"It isn't installed on {org} yet: install it, for all repositories."]
    found = []
    if status.get("suspended"):
        found.append(f"It's suspended on {org}: unsuspend it on GitHub.")
    if status.get("missing"):
        found.append(f"It lacks {_listed(status['missing'])}: approve its permissions on GitHub.")
    if not status.get("all_repos", True):
        found.append("It's installed on chosen repositories only, so a new project's repo isn't covered: choose All repositories on GitHub.")
    return found


def _listed(names: list[str]) -> str:
    names = [n.replace("_", " ") for n in names]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


class GitHub:
    """The box's GitHub App as golem sees it: what the deployer says of it, and the three things
    Settings does to it (connect, look again, disconnect)."""

    def __init__(self, settings: Settings, deployer: Deployer, tokens: Tokens | None = None, has_token: bool = False, now=time.time):
        self.settings = settings
        self.deployer = deployer
        self.tokens = tokens
        self.has_token = has_token  # GOLEM_GITHUB_TOKEN is set: what golem uses while no App is connected
        self.now = now
        self._status: dict | None = None
        self._at = 0.0

    async def status(self, fresh: bool = False) -> dict:
        """The deployer's answer (deployer_client.github), or {"error": why} if it can't give one.
        `fresh` has it ask GitHub again."""
        if not fresh and self._status is not None and self.now() - self._at < STATUS_FOR:
            return self._status
        try:
            return self._keep(await self.deployer.github(fresh))
        except DeployerError as e:
            return self._keep({"error": str(e)})

    def _keep(self, status: dict) -> dict:
        self._status, self._at = status, self.now()
        return status

    def _changed(self) -> None:
        if self.tokens is not None:  # whatever it holds was made the old way, or by an App now gone
            self.tokens.forget()

    async def connect(self, code: str) -> dict:
        """Hand GitHub's one-time code to the deployer. The new status; DeployerError if it's refused."""
        if not CODE_RE.fullmatch(code):
            raise DeployerError("that isn't a code from GitHub: start again from Connect GitHub")
        status = self._keep(await self.deployer.github_connect(code))
        self._changed()
        return status

    async def look_again(self) -> dict:
        """The status asked of GitHub now: after installing the App, or changing it there."""
        status = await self.status(fresh=True)
        self._changed()
        return status

    async def disconnect(self) -> dict:
        """Have the deployer forget the App. What it was (for saying where to delete it on GitHub)."""
        before = await self.status()
        self._keep(await self.deployer.github_disconnect())
        self._changed()
        return before

    async def news(self) -> str:
        """A line for Now while golem can't use GitHub properly; "" when it can, or can't tell."""
        status = await self.status()
        if status.get("error") or not status.get("enabled", True):
            return ""
        if not status.get("connected"):
            return "" if self.has_token else "GitHub isn't connected, so nothing can be built or shipped: connect it in Settings."
        wrong = problems(status)
        if not wrong or (self.has_token and not status.get("installed")):  # the token still works until the App is installed
            return ""
        return "golem's GitHub App needs you, in Settings. " + wrong[0]
