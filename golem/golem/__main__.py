"""golem: the bot, the scheduler and the web app, in one process."""

from __future__ import annotations

import asyncio
import logging
import os

import uvicorn

from .bot import Bot
from .config import Settings
from .deployer_client import DeployerClient, OfflineDeployer
from .github import GitHub
from .harness import ClaudeHarness, FakeHarness
from .opencode import OpenCodeHarness
from .prompts import Prompts
from .push import Push
from .scheduler import Scheduler
from .store import Store
from .talk import Talk
from .tokens import Tokens
from .web import create_app
from .workspace import GitHubWorkspace, LocalWorkspace, configure_git

log = logging.getLogger("golem")


async def main() -> None:
    await serve(Settings.from_env(), os.environ)


async def serve(settings: Settings, env, port: int = 8000, host: str = "0.0.0.0") -> None:
    """golem with these settings, its secrets from `env`: on a box, the environment; on a
    laptop, nothing (dev.py)."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # a line per request otherwise
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    # A new install starts empty, and takes nothing from the org unasked: adopting brings a repo back.
    store = Store(settings.state_dir / "golem.db")

    deployer = DeployerClient(settings.deployer_url, env.get("DEPLOYER_SECRET", ""), env.get("DEPLOYER_ADMIN_SECRET", ""))
    # Each project's GitHub token, from the box's App in the deployer; GH_TOKEN (GOLEM_GITHUB_TOKEN),
    # the old way, while no App is connected.
    tokens = Tokens(deployer, env.get("GH_TOKEN", ""))
    if settings.harness == "fake":
        harness, workspace = FakeHarness(), LocalWorkspace(settings.workspace_dir)
        agents = {"opencode": harness}
    else:
        harness, workspace = ClaudeHarness(), GitHubWorkspace(settings.workspace_dir, settings.org, tokens, deployer)
        agents = {"opencode": OpenCodeHarness()}
        await configure_git(f"golem@{settings.base_domain}")

    push = Push(settings, store)
    chat = Talk(store, push.notify)  # every message is kept for the web app; those that want the Architect are pushed
    prompts = Prompts(settings)
    # With the fake harness there's no real code to deploy: the pretend GitHub's commits don't exist.
    deploys = OfflineDeployer(settings.project_url("{slug}")) if settings.harness == "fake" else deployer
    scheduler = Scheduler(settings, store, chat, harness, workspace, prompts, deploys, agents,
                          tokens=None if settings.harness == "fake" else tokens)  # fmt: skip
    bot = Bot(settings, store, chat, scheduler, harness, workspace, prompts, deployer)

    # With the fake harness there's no deployer to hold an App: Settings says GitHub is off.
    github = GitHub(settings, deploys, tokens, bool(env.get("GH_TOKEN")))
    app = create_app(settings, store, scheduler, bot, push, github)
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, access_log=False))
    app.state.events.stopping = lambda: server.should_exit  # open pages' streams end, so a restart needn't wait on them
    log.info("started: the web app is at %s", settings.url("golem"))
    await asyncio.gather(server.serve(), scheduler.run_forever())


if __name__ == "__main__":
    asyncio.run(main())
