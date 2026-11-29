"""Start trials over, once a change to golem's modes (their models, harnesses or prompt sets) has made
the trials so far, and which mode the Architect picked in them, out of date.

    python -m golem.resettrials          say what it would put away (exit 3 if nothing)
    python -m golem.resettrials --yes    do it

`just reset-trials` runs this on the box, over ssh, after asking: no page offers it. A trial's arms
are jobs on its project, and the one the Architect picked shipped as a change, so it deletes
nothing: it marks now (kv `trials_since`), and from then on a project's Trials tab and Insights'
Trials: which mode won list only trials started after that, and count only their picks
(trials.listed). Each older trial keeps its arms' jobs and its own page, which they link to. Not
while an arm of one is still going (working, waiting on the pick, or picked and shipping): it would
leave the lists while it still needs the Architect or is still shipping.
"""

from __future__ import annotations

import sys

from . import trials
from .config import Settings
from .store import Store, Trial, now
from .watch import day

ALL = 100_000


def nothing(store: Store) -> str:
    since = store.get(trials.SINCE)
    return f"Nothing to reset: no trials have started since trials started over on {day(since)}." if since else "Nothing to reset: there are no trials yet."


def plan(store: Store) -> str:
    """What starting over would put away, for the Architect to read before saying yes."""
    found = trials.listed(store, limit=ALL)
    if not found:
        return nothing(store)
    picks = " · ".join(f"{name}: {n}" for name, n in trials.tally([(t, store.arms(t.id)) for t in found])) or "none picked"
    projects = len({t.slug for t in found})
    return "\n".join([
        "This starts trials over from now: a project's Trials tab and Insights list only trials started after this.",
        f"- Put away: {len(found)} trial(s) on {projects} project(s), and which mode you picked in them ({picks})",
        "Nothing is deleted: each arm keeps its job on its project, which still links to its trial's page, and modes aren't touched.",
    ])  # fmt: skip


def busy(store: Store) -> Trial | None:
    """A listed trial with an arm still going, if any."""
    return next((t for t in trials.listed(store, limit=ALL) if trials.going(store, t)), None)


def reset(store: Store) -> str:
    """List only trials started from now (see the module's docstring). Returns the mark."""
    at = now()
    store.put(trials.SINCE, at)
    return at


def main(argv: list[str]) -> int:
    if argv not in ([], ["--yes"]):
        print(__doc__, file=sys.stderr)
        return 2
    store = Store(Settings.from_env().state_dir / "golem.db")
    if (going := busy(store)) is not None:
        print(f"Trial {going.id} on {going.slug} ({trials.title(going)}) still has an arm going: pick one or stop it, "
              "or let the one you picked ship, then run this again.", file=sys.stderr)  # fmt: skip
        return 1
    if not argv:
        text = plan(store)
        print(text)
        return 3 if text.startswith("Nothing to reset") else 0
    at = reset(store)
    print(f"Done: trials list only those started from {at.replace('T', ' ')[:16]} UTC on.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
