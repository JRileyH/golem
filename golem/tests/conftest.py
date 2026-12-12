from __future__ import annotations

import shutil
import time
from dataclasses import replace
from pathlib import Path

import pytest
import yaml

from golem import intake, kits, plan
from golem.bot import Bot
from golem.control import Control
from golem.config import Settings
from golem.deployer_client import DeployerError, Deployment, NotConnected
from golem.cards import Cards
from golem.harness import FakeHarness, RunResult
from golem.prompts import Prompts
from golem.scheduler import Scheduler
from golem.store import Job, Store
from golem.talk import Talk
from golem.workspace import LocalWorkspace

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def golems_kits():
    """golem's own kits for every test: a golem made with the `own` fixture points the process-wide
    kits folder (kits.use) at its copy, which mustn't outlast its test."""
    kits.use(REPO / "kits")
    kits.installed_in(None)
    yield
    kits.use(REPO / "kits")
    kits.installed_in(None)


class Said:
    """What golem said, read back from the conversation it keeps, by channel."""

    def __init__(self, store: Store):
        self.store = store

    def _golem(self) -> list:
        rows = self.store.db.execute("SELECT * FROM messages WHERE who = 'golem' ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    @property
    def sent(self) -> list[tuple[str, str, bool]]:
        """(channel, text, notice), oldest first."""
        return [(m["channel"], m["text"], not m["notify"]) for m in self._golem()]

    @property
    def images(self) -> list[tuple[str, str, str]]:
        """(channel, file name, caption) of each picture."""
        return [(m["channel"], m["image"].rsplit("/", 1)[-1], m["text"]) for m in self._golem() if m["image"]]

    def texts(self, channel: str) -> list[str]:
        return [text for where, text, _ in self.sent if where == channel]


class FakeDeployer:
    def __init__(self):
        self.stopped: list[str] = []
        self.deleted: list[str] = []
        self.deployed: list[str] = []  # what /projects lists
        self.fail: str | None = None  # set to make deletes fail with this reason
        self.deploys: list[tuple[str, str]] = []
        self.refuse: list[str | Deployment] = []  # problems for the next deploys, in order (a Deployment: with its code)
        self.validated: list[tuple[str, str]] = []
        self.invalid = ""  # set to make validating fail with these reasons
        self.versions: list[dict] = [{"enabled": False, "reason": "not set up"}]  # /version, in turn; the last repeats
        self.fetches: list[bool] = []
        self.upgrades = 0
        self.upgrade_refused = ""  # set to make upgrades fail with this reason
        self.variant_deploys: list[tuple[str, str, str]] = []  # (slug, variant, sha)
        self.running_variants: dict[tuple[str, str], str] = {}  # (slug, variant): sha, what /variants lists
        self.variants_stopped: list[tuple[str, str]] = []
        self.refuse_variants: list[str | Deployment] = []  # problems for the next variant deploys, in order
        # The box's GitHub App, as the deployer holds it: None until connected (deployer/github_app.py).
        self.app: dict | None = None
        self.codes: list[str] = []  # one-time codes handed on to it
        self.minted: list[tuple[str, str]] = []  # (slug, access) of each token it made
        self.token_life = 3600
        self.clock = time.time  # what its tokens' expiry is counted from
        self.repos: list[tuple[str, str]] = []  # (slug, description) of each repo it created
        self.github_fails = ""  # set to make its GitHub calls fail with this reason
        self.wanted = {"administration": "write", "contents": "write", "pull_requests": "write", "issues": "write",
                       "workflows": "write", "actions": "write"}  # what the real one says the App should ask for
        self.asked_fresh = 0  # times its status was asked for afresh
        self.keep = 3  # how many of a project's releases have their images kept
        self.kept: list[dict] = []  # what /images says each project holds: {slug, images, bytes}
        self.images_fail = ""  # set to make its images calls fail with this reason
        self.images_asked = 0

    async def images(self) -> dict:
        self.images_asked += 1
        if self.images_fail:
            raise DeployerError(self.images_fail)
        return {"keep": self.keep, "min": 1, "max": 20, "projects": list(self.kept), "bytes": sum(p["bytes"] for p in self.kept)}

    async def images_keep(self, keep: int) -> dict:
        if self.images_fail:
            raise DeployerError(self.images_fail)
        self.keep = keep
        return {"keep": keep}

    async def github(self, fresh: bool = False) -> dict:
        self.asked_fresh += bool(fresh)
        if self.github_fails:
            raise DeployerError(self.github_fails)
        if not self.app:
            return {"enabled": True, "connected": False, "org": "unlaunched", "wanted": dict(self.wanted)}
        return {"enabled": True, "connected": True, "org": "unlaunched", **self.app}

    async def github_connect(self, code: str) -> dict:
        if self.github_fails:
            raise DeployerError(self.github_fails)
        self.codes.append(code)
        self.app = {
            "app": "golem-unlaunched-dev",
            "name": "golem unlaunched.dev",
            "url": "https://github.com/apps/golem-unlaunched-dev",
            "install_url": "https://github.com/apps/golem-unlaunched-dev/installations/new",
            "installed": False,
            "missing": [],
        }
        return await self.github()

    async def github_disconnect(self) -> dict:
        self.app = None
        return await self.github()

    async def github_token(self, slug: str, access: str) -> dict:
        if self.github_fails:
            raise DeployerError(self.github_fails)
        if not self.app or not self.app.get("installed"):
            raise NotConnected("GitHub isn't connected: Settings, Connect GitHub")
        self.minted.append((slug, access))
        return {"token": f"ghs_{slug}_{access}_{len(self.minted)}", "expires_at": int(self.clock()) + self.token_life}

    async def github_repo(self, slug: str, description: str) -> dict:
        if self.github_fails:
            raise DeployerError(self.github_fails)
        if not self.app or not self.app.get("installed"):
            raise NotConnected("GitHub isn't connected: Settings, Connect GitHub")
        self.repos.append((slug, description))
        return {"repo": f"unlaunched/{slug}", "url": f"https://github.com/unlaunched/{slug}"}

    async def deploy(self, slug: str, sha: str) -> Deployment:
        self.deploys.append((slug, sha))
        if self.refuse:
            refused = self.refuse.pop(0)
            return refused if isinstance(refused, Deployment) else Deployment(False, problem=refused)
        return Deployment(True, url=f"https://{slug}.unlaunched.dev/")

    async def deploy_variant(self, slug: str, variant: str, sha: str) -> Deployment:
        self.variant_deploys.append((slug, variant, sha))
        if self.refuse_variants:
            refused = self.refuse_variants.pop(0)
            return refused if isinstance(refused, Deployment) else Deployment(False, problem=refused)
        self.running_variants[(slug, variant)] = sha
        return Deployment(True, url=f"https://{slug}.unlaunched.dev/")

    async def stop_variant(self, slug: str, variant: str) -> None:
        self.variants_stopped.append((slug, variant))
        self.running_variants.pop((slug, variant), None)

    async def variants(self) -> list[dict]:
        return [{"slug": s, "variant": v, "sha": sha, "deployed_at": ""} for (s, v), sha in self.running_variants.items()]

    async def validate(self, slug: str, sha: str) -> Deployment:
        self.validated.append((slug, sha))
        return Deployment(False, problem=self.invalid) if self.invalid else Deployment(True)

    async def stop(self, slug: str) -> None:
        self.stopped.append(slug)

    async def delete(self, slug: str) -> None:
        if self.fail:
            raise DeployerError(self.fail)
        self.deleted.append(slug)
        if slug in self.deployed:
            self.deployed.remove(slug)

    async def projects(self) -> list[str]:
        return list(self.deployed)

    async def version(self, fetch: bool = False) -> dict:
        self.fetches.append(fetch)
        return dict(self.versions.pop(0) if len(self.versions) > 1 else self.versions[0])

    async def upgrade(self) -> dict:
        if self.upgrade_refused:
            raise DeployerError(self.upgrade_refused)
        self.upgrades += 1
        return {"from": "a" * 40, "to": "b" * 40}


class Golem:
    """The bot and scheduler wired to fakes, as in production."""

    def __init__(self, tmp: Path, script=None, **overrides):
        self.settings = replace(
            Settings(
                base_domain="unlaunched.dev",
                edge_port="",
                harness="claude",
                org="unlaunched",
                deployer_url="http://deployer:8000",
                state_dir=tmp / "state",
                workspace_dir=tmp / "workspace",
                process_dir=REPO,
                web_password="pw",
                tmp_dir=tmp / "tmp",
                dev=True,  # golem's own tests are a golem dev's box: its dev features on (GOLEM_DEV)
                source="JRileyH/golem",
            ),
            **overrides,
        )
        self.settings.state_dir.mkdir(parents=True)
        self.store = Store(self.settings.state_dir / "golem.db")
        self.talk = Talk(self.store)  # what golem said and heard, kept for the web app
        self.chat = Said(self.store)
        self.harness = FakeHarness(script)
        self.workspace = LocalWorkspace(self.settings.workspace_dir)
        self.prompts = Prompts(self.settings)
        self.deployer = FakeDeployer()
        self.scheduler = Scheduler(
            self.settings, self.store, self.talk, self.harness, self.workspace, self.prompts, self.deployer,
            {"opencode": self.harness},  # the fake does OpenCode's runs too, as golem's fake harness does
        )
        self.bot = Bot(
            self.settings, self.store, self.talk, self.scheduler, self.harness, self.workspace, self.prompts, self.deployer
        )
        self.control = Control(self.store, self.scheduler)
        # Cards get their own scripted model and a pretend browser, out of the way of the job's script.
        self.card_calls: list = []
        self.shots: list[str] = []
        self.scheduler.cards = Cards(self.settings, self.store, FakeHarness(self.card), shoot=self.shoot)

    def card(self, call) -> RunResult:
        self.card_calls.append(call)
        card = {"tagline": "Name that tree", "description": "Flip cards until you know them.", "kind": "game"}
        return RunResult("verdict", verdict=card)

    async def shoot(self, url: str, path: Path) -> bool:
        self.shots.append(url)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\xff\xd8jpeg")
        return True

    async def new_project(self, idea: str, name: str = "Tree Cards", slug: str = "", **more) -> Job:
        """A project made on the New project form (bot.new_project), and its first job. Kit-less unless
        a test says (kit="" is Auto): the fake harness never runs `golem kit choose`."""
        more.setdefault("kit", "none")
        return await self.bot.new_project(name, idea, slug=slug or intake.slugify(name), **more)

    async def ask(self, slug: str, text: str, **more) -> Job:
        """A request on a project's page: always a job of its own (bot.ask)."""
        return await self.bot.ask(self.store.project(slug), text, **more)

    async def reply(self, slug: str, text: str, job: int = 0) -> str:
        """An answer to what a project's job is waiting on the Architect for, from its pane or Now (control.note)."""
        if not job:
            waiting = [j for j in self.store.jobs(("waiting",), limit=1000) if j.slug == slug]
            assert waiting, f"nothing on {slug} is waiting on the Architect"
            job = waiting[0].id
        return await self.control.note(job, text)

    async def note(self, slug: str, text: str, job: int = 0) -> str:
        """A note for a job under way, from its pane: by default the project's change under way."""
        return await self.control.note(job or self.store.active_job(slug, questions=False).id, text)

    async def step(self) -> None:
        """One scheduler turn: the next job's current step."""
        job = self.scheduler.pick(at="9999")  # CI waits and retries are due at once
        assert job is not None, "nothing queued"
        await self.scheduler.step(job)

    async def until(self, name: str) -> None:
        """Turn the scheduler until the job's current step is `name` (and hasn't run yet)."""
        for _ in range(100):
            job = self.scheduler.pick(at="9999")
            current = job and plan.current(self.scheduler.ensure_steps(job))
            if current and plan.label(current) == name and current.started_at is None:
                return
            await self.step()
        raise AssertionError(f"never got to {name}")

    async def finish(self) -> None:
        """Turn the scheduler until nothing is queued."""
        for _ in range(100):
            if self.scheduler.pick(at="9999") is None:
                return
            await self.step()
        raise AssertionError("still going after 100 steps")

    def labels(self, job_id: int, states=("done", "skipped", "failed")) -> list[str]:
        return [plan.label(s) for s in plan.shown(self.store.steps(job_id)) if s.state in states]



@pytest.fixture
def golem(tmp_path):
    return Golem(tmp_path)


@pytest.fixture
def own(tmp_path):
    """A golem whose process files (prompts, skills, workflows) are a copy, for tests that add
    workflows of their own (add_workflow)."""
    process = tmp_path / "process"
    for name in ("prompts", "skills", "workflows", "modes", "kits"):
        shutil.copytree(REPO / name, process / name)
    return Golem(tmp_path, process_dir=process)


def add_workflow(golem: Golem, key: str, blocks: list, md: str = "", start: str = "change") -> None:
    """A workflow of a test's own, written as golem's are: a file in its workflows folder."""
    folder = golem.settings.process_dir / "workflows"
    assert folder != REPO / "workflows", "use the `own` fixture: never write into golem's own files"
    spec = {"key": key, "name": key.replace("_", " ").title(), "start": start, "ingest": "For tests.", "blocks": blocks}
    if md:
        (folder / f"{key}.md").write_text(md)
        spec["md"] = f"{key}.md"
    (folder / f"{key}.yml").write_text(yaml.safe_dump(spec, sort_keys=False))


@pytest.fixture
def careful():
    """A mode other than golem's default (modes/), for the tests of picking one."""
    return "opencode-free"


def add_prompts(golem: Golem, key: str, stages: dict[str, str], instructions: str = "") -> Path:
    """A prompt set of a test's own and a mode of the same name that uses it (Claude power's
    models), written as golem's are, in its modes folder. The stage file it wrote last."""
    folder = golem.settings.process_dir / "modes"
    written = None
    for stage, text in stages.items():
        written = folder / "prompts" / key / "stages" / f"{stage}.md"
        written.parent.mkdir(parents=True, exist_ok=True)
        written.write_text(text)
    if instructions:
        (folder / "prompts" / key).mkdir(parents=True, exist_ok=True)
        (folder / "prompts" / key / "instructions.md").write_text(instructions)
    (folder / f"{key}.yml").write_text(f"name: {key.title()}\nharness: claude\nmodels: claude-power\nprompts: {key}\n")
    return written
