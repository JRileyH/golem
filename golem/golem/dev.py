"""golem on a laptop, to click around (`just dev`): the whole app on this machine's own address, its
workers faked (FakeHarness: every step answers done), no deployer and no GitHub. It starts with
demo.py's projects, kept in var/dev between runs (`just dev --fresh` starts again), and restarts
when golem's code, templates or static files change.

It takes nothing from the environment: no token or secret a box's settings hold reaches it.
"""

from __future__ import annotations

import argparse
import asyncio
import shutil
from pathlib import Path

from .config import Settings

ROOT = Path(__file__).resolve().parents[2]  # the checkout: workflows/, skills/, prompts/, modes/
HERE = ROOT / "var" / "dev"
PASSWORD = "dev"


def settings(port: int) -> Settings:
    return Settings(
        base_domain="localhost",
        edge_port=str(port),  # links (golem.localhost:<port>) come back here
        harness="fake",
        org="local",
        deployer_url="http://127.0.0.1:9",  # nothing there: deployer calls fail at once, as with no deployer
        state_dir=HERE / "state",
        workspace_dir=HERE / "workspace",
        process_dir=ROOT,
        web_password=PASSWORD,
        tmp_dir=HERE / "tmp",
        dev=True,
    )


def seed(s: Settings) -> None:
    """demo.py's projects, into a golem with no database yet."""
    from . import demo
    from .harness import FakeHarness
    from .prompts import Prompts
    from .scheduler import Scheduler
    from .store import Store
    from .talk import Talk
    from .workspace import LocalWorkspace

    s.state_dir.mkdir(parents=True, exist_ok=True)
    store = Store(s.state_dir / "golem.db")
    demo.fill(store, Scheduler(s, store, Talk(store), FakeHarness(), LocalWorkspace(s.workspace_dir), Prompts(s), None))


def run(port: int) -> None:
    from .__main__ import serve

    s = settings(port)
    if not (s.state_dir / "golem.db").exists():
        seed(s)
    print(f"\n  golem: http://golem.localhost:{port}  (password: {PASSWORD})\n", flush=True)
    asyncio.run(serve(s, {}, port, host="127.0.0.1"))


def main() -> None:
    parser = argparse.ArgumentParser(prog="just dev", description=__doc__.split("\n\n")[0])
    parser.add_argument("--port", type=int, default=8700)
    parser.add_argument("--fresh", action="store_true", help="forget var/dev and start from the demo again")
    args = parser.parse_args()
    if args.fresh:
        shutil.rmtree(HERE, ignore_errors=True)
    import watchfiles

    package = Path(__file__).parent
    watchfiles.run_process(package, target=run, args=(args.port,), callback=lambda changes: print("  changed: restarting", flush=True))


if __name__ == "__main__":
    main()
