"""Upgrading golem itself: its own checkout on the box, brought up to date with its channel on
GitHub and restarted on it, from the web app instead of a shell.

A box follows the channel its checkout is on (CHANNELS): `stable` or `edge`, whose images
GitHub Actions built (.github/workflows/images.yml moves `edge` once a commit's images are up;
promote.yml moves `stable` to a commit edge had), or, on a golem dev's box (GOLEM_DEV), `main`,
built on the box from the checkout (compose.dev.yml). bin/bootstrap.sh writes the commit's
images into .env (GOLEM_IMAGE_TAG), so a checkout and the images it runs always match.

The checkout is mounted into the deployer at the same path it has on the host
(GOLEM_HOST_DIR), so the paths compose hands the Docker daemon are the host's. `version`
fetches the channel and says how far behind the checkout is. `upgrade` (admin secret only:
golem holds it, workers never do) does what docs/runbook.md says to do by hand: a
fast-forward, `bin/bootstrap.sh`, then `docker compose up -d --build` (which pulls the new
images, or builds them on a dev's box). That last part runs in a helper container
(`finish`, from this same image), because restarting the stack replaces the deployer doing
it. The helper waits for golem and the deployer to come up healthy, and puts the previous
commit back if they don't. What happened is kept in `upgrade.json` for golem to read and
tell the Architect.

Only the channel as it is on GitHub is ever deployed, and only by fast-forward: a checkout
on another branch, with local changes, or with commits GitHub doesn't have is refused. golem's
repo is public, so none of it takes a token. Git runs as the checkout's owner, so the files it
writes stay theirs.
"""

from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .validate import Rejected

# The branches a box can follow. main: golem devs', built on the box. edge and stable: commits
# GitHub Actions built images for, every push to main and what's been promoted from edge.
CHANNELS = ("main", "edge", "stable")
DEV_ONLY = "main"  # its images may not exist yet: only a box that builds golem follows it
HEALTH_TIMEOUT = 300  # seconds for golem and the deployer to come up healthy after a rebuild
HEALTH_POLL = 5
SERVICES = ("golem", "deployer")
HELPER = "golem-upgrade"  # the helper container's name: one upgrade at a time
SHOWN = 30  # commits listed as what's new
FIX_TRAILER = "Golem-Fix"  # a commit's trailer naming the fix to golem it makes, "Golem-Fix: F12" (golem's triage.py)
FIXES_SCANNED = 300  # of main's latest commits, for the fixes they name
IMAGES = "label=golem.part"  # golem's own images (the Dockerfiles' label), for pruning the old ones
GITHUB_SSH = re.compile(r"^(?:ssh://)?git@github\.com[:/](.+?)(?:\.git)?/?$")

# Runs a command and returns (exit code, output). Docker commands go through one, so
# tests can stand in for Docker.
Run = Callable[..., tuple[int, str]]


def run(*args: str, cwd: Path | None = None, env: dict[str, str] | None = None, owner: tuple[int, int] | None = None,
        timeout: int = 1800) -> tuple[int, str]:  # fmt: skip
    """A command's exit code and output, run as `owner` (uid, gid) if given and we're root."""
    as_owner = {}
    if owner and os.geteuid() == 0 and owner[0] != 0:
        sock = Path("/var/run/docker.sock")
        groups = [sock.stat().st_gid] if sock.exists() else []  # bootstrap.sh checks the compose file
        as_owner = {"user": owner[0], "group": owner[1], "extra_groups": groups}
    try:
        p = subprocess.run(args, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout, **as_owner)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    return p.returncode, (p.stdout + p.stderr).strip()


def https_url(remote: str) -> str:
    """A GitHub remote as HTTPS, which needs no key in here; anything else as it is."""
    match = GITHUB_SSH.match(remote.strip())
    return f"https://github.com/{match.group(1)}.git" if match else remote.strip()


def tracking(branch: str) -> str:
    return f"refs/remotes/origin/{branch}"


@dataclass
class Upgrader:
    checkout: Path | None  # the host path, mounted at the same path; None: upgrades are off
    data_dir: Path  # where upgrade.json is kept
    mode: str  # bootstrap.sh's: server or local
    dev: bool = False  # GOLEM_DEV: this box builds golem from its checkout, and may follow main
    docker: Run = run
    running: str = ""  # the commit the stack was built from: HEAD when the deployer started

    def __post_init__(self) -> None:
        if self.enabled and not self.running:
            self.running = self.head()

    # --- reading ----------------------------------------------------------------

    @property
    def enabled(self) -> bool:
        return self.checkout is not None and (self.checkout / ".git").exists()

    @property
    def status_path(self) -> Path:
        return self.data_dir / "upgrade.json"

    def git(self, *args: str) -> tuple[int, str]:
        """Git in the checkout, as its owner. golem's repo is public: reading it takes no token."""
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": "/tmp",
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "safe.directory",  # owned by someone else, from inside a container
            "GIT_CONFIG_VALUE_0": "*",
        }
        return run("git", *args, cwd=self.checkout, env=env, owner=self.owner())

    def owner(self) -> tuple[int, int]:
        st = self.checkout.stat()
        return st.st_uid, st.st_gid

    def head(self, ref: str = "HEAD") -> str:
        code, out = self.git("rev-parse", "--verify", "--quiet", ref)
        return out if code == 0 else ""

    def branch(self) -> str:
        code, out = self.git("rev-parse", "--abbrev-ref", "HEAD")
        return out if code == 0 else ""

    def channel_problem(self, branch: str) -> str:
        """Why the checkout's branch isn't a channel this box can follow; "" if it is."""
        if branch not in CHANNELS:
            return f"the checkout is on {branch or 'no branch'}, not {', '.join(CHANNELS[:-1])} or {CHANNELS[-1]}"
        if branch == DEV_ONLY and not self.dev:
            return f"the checkout is on {DEV_ONLY}, which only golem devs follow (GOLEM_DEV): switch it to stable or edge"
        return ""

    def fetch(self, branch: str) -> str:
        """Bring the checkout's idea of the channel on GitHub up to date. Returns what went wrong, or ""."""
        code, remote = self.git("remote", "get-url", "origin")
        if code != 0:
            return "the checkout has no origin remote"
        code, out = self.git("fetch", "--quiet", "--no-tags", https_url(remote), f"+refs/heads/{branch}:{tracking(branch)}")
        return "" if code == 0 else f"couldn't fetch {branch}: {out[-300:]}"

    def version(self, fetch: bool = False) -> dict:
        """What's running, what GitHub has on the channel, and the last upgrade's outcome."""
        if not self.enabled:
            return {"enabled": False, "reason": "GOLEM_HOST_DIR isn't set to golem's checkout (bin/bootstrap.sh sets it)"}
        branch = self.branch()
        channel_problem = self.channel_problem(branch)
        problem = self.fetch(branch) if fetch and not channel_problem else ""
        head, latest = self.head(), self.head(tracking(branch)) if not channel_problem else ""
        _, changed = self.git("status", "--porcelain", "--untracked-files=no")
        commits, behind, ahead = [], "0", "0"
        if head and latest:
            _, log = self.git("log", "--format=%H%x09%s", f"-{SHOWN}", f"{head}..{latest}")
            commits = [dict(zip(("sha", "subject"), line.split("\t", 1))) for line in log.splitlines() if "\t" in line]
            _, behind = self.git("rev-list", "--count", f"{head}..{latest}")
            _, ahead = self.git("rev-list", "--count", f"{latest}..{head}")
        return {
            "enabled": True,
            "dev": self.dev,
            "fixes": self.fixes(latest) if self.dev else {},
            "running": self.running,
            "checkout": head,
            "latest": latest,
            "behind": int(behind) if behind.isdigit() else 0,
            "ahead": int(ahead) if ahead.isdigit() else 0,
            "commits": commits,
            "branch": branch,
            "channel_problem": channel_problem,
            "clean": not changed,
            "fetch_error": problem,
            "upgrade": self.status(),
        }

    def fixes(self, latest: str) -> dict[str, dict]:
        """The fixes to golem that main's latest commits name in a `Golem-Fix:` trailer (golem's
        triage.py), by name (F12): the newest commit naming each, and whether what's running has it.
        A golem dev's only: on any other box, nobody makes golem's fixes."""
        if not latest:
            return {}
        code, log = self.git("log", f"-{FIXES_SCANNED}", f"--format=%H%x09%(trailers:key={FIX_TRAILER},valueonly,separator=%x2C)", latest)
        if code != 0:
            return {}
        _, ran = self.git("rev-list", f"-{FIXES_SCANNED * 2}", self.running) if self.running else (0, "")
        has, found = set(ran.split()), {}
        for line in log.splitlines():
            sha, _, names = line.partition("\t")
            for name in re.split(r"[,\s]+", names.strip()):
                if re.fullmatch(r"[Ff]\d+", name):
                    found.setdefault(name.upper(), {"sha": sha, "running": sha in has})
        return found

    def status(self) -> dict | None:
        try:
            return json.loads(self.status_path.read_text())
        except (OSError, ValueError):
            return None

    def write_status(self, **fields: str) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.status_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({**(self.status() or {}), **fields}))
        tmp.replace(self.status_path)

    # --- upgrading --------------------------------------------------------------

    def upgrade(self) -> dict:
        """Fast-forward to the channel on GitHub, run bootstrap.sh, and leave the restart to the helper."""
        if not self.enabled:
            raise Rejected(["upgrades are off: GOLEM_HOST_DIR isn't set to golem's checkout"])
        if (self.status() or {}).get("state") == "running" or self.helper_running():
            raise Rejected(["an upgrade is already under way"])
        v = self.version(fetch=True)
        branch = v["branch"]
        reasons = [p for p in (v["channel_problem"], v["fetch_error"]) if p]
        if not v["clean"]:
            reasons.append("the checkout has local changes")
        if v["ahead"]:
            reasons.append(f"the checkout has {v['ahead']} commit(s) GitHub's {branch} doesn't")
        if not reasons and not v["behind"]:
            reasons.append(f"already up to date with {branch}")
        if reasons:
            raise Rejected(reasons)
        old, new = v["checkout"], v["latest"]
        code, out = self.git("merge", "--ff-only", "--quiet", tracking(branch))
        if code != 0:
            raise Rejected([f"couldn't fast-forward to {new[:7]}: {out[-300:]}"])
        code, out = self.bootstrap()
        if code != 0 or "still to fill in" in out:
            self.put_back(old)
            raise Rejected([f"bin/bootstrap.sh needs a hand on the box, so nothing changed: {out[-500:]}"])
        self.write_status(state="running", started=_now(), ended="", detail="", **{"from": old, "to": new})
        code, out = self.start_helper(old, new)
        if code != 0:
            self.put_back(old)
            self.write_status(state="failed", ended=_now(), detail=f"couldn't start the upgrade: {out[-300:]}")
            raise Rejected([f"couldn't start the upgrade: {out[-300:]}"])
        return {"from": old, "to": new}

    def bootstrap(self) -> tuple[int, str]:
        """bin/bootstrap.sh, as the checkout's owner: it also writes the checkout's commit into .env
        as the images to run (GOLEM_IMAGE_TAG)."""
        return run("bin/bootstrap.sh", self.mode, cwd=self.checkout, env=self.bootstrap_env(), owner=self.owner())

    def put_back(self, old: str) -> None:
        """The checkout back on `old`, and .env back on its images."""
        self.git("reset", "--keep", old)
        self.bootstrap()

    def bootstrap_env(self) -> dict[str, str]:
        return {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": "/tmp"}

    def helper_running(self) -> bool:
        code, out = self.docker("docker", "ps", "--quiet", "--filter", f"name=^{HELPER}$")
        return code == 0 and bool(out.strip())

    def start_helper(self, old: str, new: str) -> tuple[int, str]:
        """The rest, from a container outside the stack, which the rebuild leaves alone. It gets the
        deployer's own mounts (the Docker socket, the checkout, upgrade.json's volume) and image."""
        me = socket.gethostname()  # a container's hostname is its id
        code, out = self.docker("docker", "inspect", "--format", "{{.Image}} {{.Config.Image}}", me)
        if code != 0:
            return code, out
        image, _, name = out.strip().partition(" ")
        # By id: the very code running now. But a box's Docker can lose the image under a running
        # container (seen after a hand-run `just up` built a new one under its name): then by its name,
        # the deployer this checkout last built or pulled, rather than no upgrade at all.
        if name and self.docker("docker", "image", "inspect", "--format", "{{.Id}}", image)[0] != 0:
            image = name
        return self.docker(
            "docker", "run", "--detach", "--rm", "--name", HELPER, "--volumes-from", me, "--env", f"DEPLOYER_DATA_DIR={self.data_dir}",
            image.strip(), "python", "-m", "deployer.upgrade", str(self.checkout), self.mode, old, new,
        )  # fmt: skip

    # --- in the helper ----------------------------------------------------------

    def compose(self, *args: str, timeout: int = 3600) -> tuple[int, str]:
        """Compose from inside the checkout: COMPOSE_FILE in its .env (compose.http.yml, compose.dev.yml)
        is resolved against the working directory, not --project-directory."""
        return self.docker("docker", "compose", "--project-directory", str(self.checkout), *args, cwd=self.checkout,
                           timeout=timeout)  # fmt: skip

    def finish(self, old: str, new: str, sleep: Callable[[float], None] = time.sleep) -> None:
        """Pull (or, on a dev's box, build) and restart the stack on `new`; back to `old` if it won't
        come up healthy. Once it has, golem's images from before go."""
        code, out = self.compose("up", "--detach", "--build")
        if code != 0:  # images are pulled or built before anything is replaced: the old stack is still up
            self.put_back(old)
            self.write_status(state="failed", ended=_now(), detail=f"the new images didn't pull or build, so nothing changed: {out[-800:]}")
            return
        sick = self.wait_healthy(sleep)
        if not sick:
            self.write_status(state="done", ended=_now(), detail="")
            self.prune()
            return
        self.put_back(old)
        code, out = self.compose("up", "--detach", "--build")
        back = f"and {old[:7]} is running again" if code == 0 else f"and putting {old[:7]} back failed too: {out[-400:]}"
        self.write_status(state="rolled back", ended=_now(), detail=f"{sick} on {new[:7]}, {back}")

    def prune(self) -> None:
        """golem's images no container uses any more: every upgrade brings new ones. This helper's
        own (the deployer's from before) is still in use, so it goes next time."""
        self.docker("docker", "image", "prune", "--all", "--force", "--filter", IMAGES, timeout=600)

    def wait_healthy(self, sleep: Callable[[float], None]) -> str:
        """"" once golem and the deployer are healthy; otherwise what wasn't, after HEALTH_TIMEOUT."""
        deadline = time.monotonic() + HEALTH_TIMEOUT
        while True:
            health = self.health()
            sick = [s for s in SERVICES if health.get(s) != "healthy"]
            if not sick:
                return ""
            if time.monotonic() >= deadline:
                return ", ".join(f"{s} was {health.get(s) or 'not running'}" for s in sick)
            sleep(HEALTH_POLL)

    def health(self) -> dict[str, str]:
        """{service: its health}, from `docker compose ps` (one JSON object a line, or a list)."""
        code, out = self.compose("ps", "--format", "json", *SERVICES, timeout=60)
        if code != 0:
            return {}
        try:
            rows = json.loads(out) if out.startswith("[") else [json.loads(line) for line in out.splitlines() if line.strip()]
        except ValueError:
            return {}
        return {r.get("Service", ""): r.get("Health") or r.get("State", "") for r in rows if isinstance(r, dict)}


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def main(argv: list[str]) -> None:
    """The helper: `python -m deployer.upgrade <checkout> <bootstrap mode> <old sha> <new sha>`."""
    checkout, mode, old, new = argv
    data_dir = Path(os.environ.get("DEPLOYER_DATA_DIR", "/data"))
    Upgrader(Path(checkout), data_dir, mode=mode, running=old).finish(old, new)


if __name__ == "__main__":
    main(sys.argv[1:])
