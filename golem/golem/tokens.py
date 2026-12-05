"""The GitHub tokens golem works with: one project's repo each, an hour each, never on disk.

The box's GitHub App and its key live in the deployer (deployer/github_app.py). golem asks it
for a token when a step needs one: `write` for golem's own gh and git calls on a project,
`read` for an agent run. Each is kept here, in memory, until it has fifteen minutes left; the
deployer never hands one out with under thirty, so one in use always has time to finish a call.

While no App is connected, the answer is GOLEM_GITHUB_TOKEN (GH_TOKEN in golem's environment):
the old way, one token for everything, and how a box set up with it keeps working until the
Architect connects an App from Settings.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from .deployer_client import Deployer, NotConnected

RENEW_BEFORE = 15 * 60  # a token this close to its end is replaced before it's used again
ASK_AGAIN_AFTER = 60  # while no App is connected, how long before the deployer is asked again


class Tokens:
    def __init__(self, deployer: Deployer, fallback: str = "", now: Callable[[], float] = time.time):
        self.deployer = deployer
        self.fallback = fallback
        self.now = now
        self.held: dict[tuple[str, str], tuple[str, float]] = {}  # (slug, access) -> the token, when it expires
        self.unconnected_at: float | None = None  # when the deployer last said there's no App

    async def get(self, slug: str, access: str) -> str:
        """A token for <org>/<slug>, `read` or `write`. With no App connected: the token variable, or ""."""
        held = self.held.get((slug, access))
        if held and held[1] - self.now() >= RENEW_BEFORE:
            return held[0]
        if self.unconnected_at is not None and self.now() - self.unconnected_at < ASK_AGAIN_AFTER:
            return self.fallback
        try:
            made = await self.deployer.github_token(slug, access)
        except NotConnected:
            self.unconnected_at = self.now()
            self.held.clear()  # an App that's gone: nothing made with it is worth keeping
            return self.fallback
        self.unconnected_at = None
        self.held[(slug, access)] = (made["token"], float(made["expires_at"]))
        return made["token"]

    def forget(self) -> None:
        """Start over: the App was just connected or disconnected."""
        self.held.clear()
        self.unconnected_at = None
