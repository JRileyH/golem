"""Where compose files come from: pushed commits only, never an agent's workspace."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Protocol

import httpx

from .images import ARTIFACT, too_big
from .validate import Rejected, own_image

COMPOSE_PATH = "deploy/compose.yml"
PASSING = frozenset({"success", "neutral", "skipped"})
# Refusals golem acts on by running the commit's build again, once (Rejected.code).
IMAGE_MISSING = "image-missing"
IMAGE_EXPIRED = "image-expired"
NO_IMAGE = f"no image for this commit: its build must upload an artifact named `{ARTIFACT}` (skills/new-repo.md)"
EXPIRED = "this commit's image has expired on GitHub; run its build again"
CHUNK = 2**20


class GitHubError(Exception):
    """GitHub refused or failed a request: a configuration problem, not a bad project."""


class Source(Protocol):
    def compose_file(self, slug: str, sha: str) -> str: ...
    def failing_checks(self, slug: str, sha: str) -> list[str]: ...
    def fetch_image(self, slug: str, sha: str, target: Path, max_bytes: int) -> dict: ...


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

    def __init__(self, org: str, credential: Credential, client: httpx.Client | None = None, downloads: httpx.Client | None = None):
        self.org = org
        self.credential = credential
        self.client = client or httpx.Client(base_url="https://api.github.com", headers={"X-GitHub-Api-Version": "2022-11-28"}, timeout=15)
        # An artifact is downloaded from GitHub's storage, at an address GitHub signs for a
        # minute: a client of its own, which never carries the token.
        self.downloads = downloads or httpx.Client(timeout=httpx.Timeout(30, read=120))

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

    def runs(self, slug: str, sha: str) -> list[dict]:
        """The commit's workflow runs: of each workflow, the latest."""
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
        return list(latest.values())

    def failing_checks(self, slug: str, sha: str) -> list[str]:
        runs = self.runs(slug, sha)
        if not runs:
            return ["no workflow runs on this commit yet; wait for CI to start"]
        return [f"{run['name']}: {run['conclusion'] or run['status']}" for run in runs if run["status"] != "completed" or run["conclusion"] not in PASSING]

    def image_artifact(self, slug: str, sha: str) -> dict:
        """The one artifact holding the commit's image files: named `golem-image`, on a run of
        exactly this commit. Another commit's is never taken, however alike."""
        found, expired = [], False
        for run in self.runs(slug, sha):
            r = self.client.get(
                f"/repos/{self.org}/{slug}/actions/runs/{run['id']}/artifacts",
                params={"name": ARTIFACT, "per_page": 100},
                headers=self._headers(slug, "application/vnd.github+json"),
            )
            _check(r, "listing the build's artifacts", self.credential.name)
            mine = [a for a in r.json()["artifacts"] if a["name"] == ARTIFACT and (a.get("workflow_run") or {}).get("head_sha") == sha]
            live = [a for a in mine if not a["expired"]]
            expired = expired or len(live) < len(mine)
            if live:  # a run started again uploads again: its newest
                found.append(max(live, key=lambda a: a["id"]))
        if len(found) > 1:
            raise Rejected([f"this commit has {len(found)} artifacts named `{ARTIFACT}`; there must be one"])
        if not found:
            raise Rejected([EXPIRED], IMAGE_EXPIRED) if expired else Rejected([NO_IMAGE], IMAGE_MISSING)
        return found[0]

    def fetch_image(self, slug: str, sha: str, target: Path, max_bytes: int) -> dict:
        """Download the commit's image artifact (a zip, unchecked: images.py checks it) to
        `target`, refusing one over `max_bytes` as stated or as it arrives."""
        artifact = self.image_artifact(slug, sha)
        if artifact["size_in_bytes"] > max_bytes:
            raise Rejected([too_big(artifact["size_in_bytes"], max_bytes)])
        r = self.client.get(
            f"/repos/{self.org}/{slug}/actions/artifacts/{artifact['id']}/zip",
            headers=self._headers(slug, "application/vnd.github+json"),
            follow_redirects=False,
        )
        if r.status_code == 410:  # gone since it was listed
            raise Rejected([EXPIRED], IMAGE_EXPIRED)
        where = r.headers.get("location", "")
        if r.status_code != 302 or not where.startswith("https://"):
            if r.is_error:
                _check(r, "asking for the image's download", self.credential.name)
            raise GitHubError(f"GitHub returned {r.status_code} asking for the image's download, not a download address")
        size = 0
        try:
            with self.downloads.stream("GET", where) as got, target.open("wb") as out:
                if got.status_code != 200:
                    raise GitHubError(f"GitHub's storage returned {got.status_code} downloading the image")
                for chunk in got.iter_bytes(CHUNK):
                    size += len(chunk)
                    if size > max_bytes:
                        raise Rejected([f"image is over the cap of {max_bytes // 2**20} MB as downloaded"])
                    out.write(chunk)
        except httpx.HTTPError as e:
            raise GitHubError(f"downloading the image failed ({type(e).__name__}); try the deploy again") from None
        return {"id": artifact["id"], "bytes": size}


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

    def fetch_image(self, slug: str, sha: str, target: Path, max_bytes: int) -> dict:
        raise Rejected([f"no image for this commit: local mode has no builds, so build it into Docker yourself as {own_image(slug)}:{sha}"])
