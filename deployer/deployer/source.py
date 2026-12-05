"""Where compose files come from: pushed commits only, never an agent's workspace."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Protocol

import httpx

from .validate import Rejected

COMPOSE_PATH = "deploy/compose.yml"
PASSING = frozenset({"success", "neutral", "skipped"})


class GitHubError(Exception):
    """GitHub refused or failed a request: a configuration problem, not a bad project."""


class Source(Protocol):
    def compose_file(self, slug: str, sha: str) -> str: ...
    def failing_checks(self, slug: str, sha: str) -> list[str]: ...


class Credential(Protocol):
    """What a project's repo is read with, asked for at each request: it may change while the deployer runs."""

    @property
    def name(self) -> str: ...  # for an error's hint: which credential GitHub refused
    def token(self, slug: str) -> str: ...


class Fixed:
    """One token for every repo, for as long as the deployer runs: DEPLOYER_GITHUB_TOKEN, the old way."""

    def __init__(self, token: str, name: str = "DEPLOYER_GITHUB_TOKEN"):
        self._token = token
        self.name = name

    def token(self, slug: str) -> str:
        return self._token


class GitHubSource:
    """Reads <org>/<slug> through the GitHub API with a read-only credential."""

    def __init__(self, org: str, credential: Credential, client: httpx.Client | None = None):
        self.org = org
        self.credential = credential
        self.client = client or httpx.Client(base_url="https://api.github.com", headers={"X-GitHub-Api-Version": "2022-11-28"}, timeout=15)

    def _headers(self, slug: str, accept: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.credential.token(slug)}", "Accept": accept}

    def compose_file(self, slug: str, sha: str) -> str:
        r = self.client.get(
            f"/repos/{self.org}/{slug}/contents/{COMPOSE_PATH}",
            params={"ref": sha},
            headers=self._headers(slug, "application/vnd.github.raw+json"),
        )
        if r.status_code == 404:
            raise Rejected([f"{COMPOSE_PATH} not found in {self.org}/{slug} at {sha}; is the commit pushed?"])
        _check(r, f"reading {COMPOSE_PATH}", self.credential.name)
        return r.text

    def failing_checks(self, slug: str, sha: str) -> list[str]:
        # Workflow runs, not check runs: fine-grained tokens can't get the Checks
        # permission, but they can get Actions read.
        r = self.client.get(
            f"/repos/{self.org}/{slug}/actions/runs",
            params={"head_sha": sha, "per_page": 100},
            headers=self._headers(slug, "application/vnd.github+json"),
        )
        _check(r, "reading workflow runs", self.credential.name)
        latest: dict[int, dict] = {}
        for run in r.json()["workflow_runs"]:
            # A workflow started again for the same commit replaces its earlier run.
            if run["workflow_id"] not in latest or run["id"] > latest[run["workflow_id"]]["id"]:
                latest[run["workflow_id"]] = run
        if not latest:
            return ["no workflow runs on this commit yet; wait for CI to start"]
        return [
            f"{run['name']}: {run['conclusion'] or run['status']}"
            for run in latest.values()
            if run["status"] != "completed" or run["conclusion"] not in PASSING
        ]


def _check(r: httpx.Response, doing: str, credential: str) -> None:
    if r.is_success:
        return
    try:
        detail = r.json().get("message", "")
    except ValueError:
        detail = ""
    hints = {401: f"{credential} is invalid or expired", 403: f"{credential} lacks a permission, or the rate limit was hit"}
    parts = [f"GitHub returned {r.status_code} {doing}", detail, hints.get(r.status_code, "")]
    raise GitHubError("; ".join(p for p in parts if p))


class LocalSource:
    """Reads bare repos at <git_dir>/<slug>.git. Local mode only; there is no CI."""

    def __init__(self, git_dir: Path):
        self.git_dir = git_dir

    def compose_file(self, slug: str, sha: str) -> str:
        repo = self.git_dir / f"{slug}.git"
        if not repo.is_dir():
            raise Rejected([f"no repository for `{slug}`"])
        result = subprocess.run(
            ["git", "-c", "safe.directory=*", "--git-dir", str(repo), "show", f"{sha}:{COMPOSE_PATH}"],
            capture_output=True,
            text=True,
            timeout=15,
        )
        if result.returncode != 0:
            raise Rejected([f"{COMPOSE_PATH} not found in `{slug}` at {sha}; is the commit pushed?"])
        return result.stdout

    def failing_checks(self, slug: str, sha: str) -> list[str]:
        return []
