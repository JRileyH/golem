"""The GitHub tokens golem works with: one project's repo each, an hour each, never on disk.

The box's GitHub App and its key live in the deployer (deployer/github_app.py). golem asks it
for a token when a step needs one: `write` for golem's own gh and git calls on a project,
`read` for an agent run. Each is kept here, in memory, until it has fifteen minutes left; the
deployer never hands one out with under thirty, so one in use always has time to finish a call.

While no App is connected, the answer is GOLEM_GITHUB_TOKEN (GH_TOKEN in golem's environment):
the old way, one token for everything, and how a box set up with it keeps working until the
Architect connects an App from Settings.

An agent run is the one place a token is written down: the run's gh reads it from a file in the
job's own scratch directory (write_hosts), since a run outlasts a token and golem can't change a
running process's environment. The file holds a token that can only read, golem rewrites it
every twenty minutes while the run goes on, and it goes when the job's scratch directory does.
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from pathlib import Path

from .deployer_client import Deployer, NotConnected

RENEW_BEFORE = 15 * 60  # a token this close to its end is replaced before it's used again
ASK_AGAIN_AFTER = 60  # while no App is connected, how long before the deployer is asked again
REWRITE_EVERY = 20 * 60  # how often a run's token file is written again
RUN_LEFT = REWRITE_EVERY + 5 * 60  # what a token written for a run has left at least: until the next writing, and some
HOSTS = "hosts.yml"  # the file gh reads its sign-in from, in GH_CONFIG_DIR


class Tokens:
    def __init__(self, deployer: Deployer, fallback: str = "", now: Callable[[], float] = time.time):
        self.deployer = deployer
        self.fallback = fallback
        self.now = now
        self.held: dict[tuple[str, str], tuple[str, float]] = {}  # (slug, access) -> the token, when it expires
        self.unconnected_at: float | None = None  # when the deployer last said there's no App

    async def get(self, slug: str, access: str, left: float = RENEW_BEFORE) -> str:
        """A token for <org>/<slug>, `read` or `write`, with at least `left` seconds to go (the
        deployer's have thirty minutes or more). With no App connected: the token variable, or ""."""
        held = self.held.get((slug, access))
        if held and held[1] - self.now() >= left:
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


def hosts_yml(token: str) -> str:
    """gh's sign-in file for github.com with `token`; for git too, which asks gh (workspace.configure_git).
    With no token, a file that signs gh in to nothing."""
    if not token:
        return "{}\n"
    return f"github.com:\n    oauth_token: {token}\n    user: x-access-token\n    git_protocol: https\n"


def write_hosts(folder: Path, token: str) -> Path:
    """Write gh's sign-in file into `folder` (a run's GH_CONFIG_DIR), readable by golem's user
    alone from its first byte, and swapped in whole: a gh starting meanwhile reads the old file
    or the new one, never half of one."""
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path, new = folder / HOSTS, folder / f".{HOSTS}.new"
    fd = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(hosts_yml(token))
    os.replace(new, path)
    return path
