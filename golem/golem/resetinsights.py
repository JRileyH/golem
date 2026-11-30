"""Start Insights over, once a change to golem (its models, prompts or workflows) has made what it
counted out of date.

    python -m golem.resetinsights          say what it would stop counting (exit 3 if nothing)
    python -m golem.resetinsights --yes    start it over from now

`just reset-insights` runs this on the box, over ssh, after asking: no page offers it. Insights'
numbers are the jobs' own runs and steps, which stay with their jobs (their costs, transcripts and
logs), so it deletes nothing: it marks now (kv `insights_since`), and Insights counts only the jobs
golem finished its part of after that, its All time window becoming Since that day (insights.report). Now's time estimates
still learn from every step. Its Trials section isn't touched: trials start over apart (resettrials.py).
"""

from __future__ import annotations

import sys
from datetime import timedelta

from .config import Settings
from .insights import SINCE, report
from .store import Store, now
from .watch import day, span

NOTHING = "Nothing to reset: Insights has counted nothing so far."


def plan(store: Store) -> str:
    """What starting over would leave out, for the Architect to read before saying yes."""
    r, reset = report(store), store.get(SINCE)
    counted = r.changes + r.unshipped
    if not counted:
        return NOTHING
    so_far = f"since {day(reset)}, when it last started over" if reset else "so far"
    seconds, cost = sum(c.seconds for c in counted), sum(c.cost for c in counted)
    return "\n".join([
        "This starts Insights over from now: it counts only what golem finishes after this.",
        f"- Left out: everything it has counted {so_far}, {len(counted)} job(s), "
        f"{span(timedelta(seconds=seconds))} of golem's time and ${cost:,.2f} of usage",
        "Nothing is deleted: every job keeps its steps, runs, costs and transcripts, and Now's time estimates "
        "still learn from them. Trials on Insights aren't touched: just reset-trials starts those over.",
    ])  # fmt: skip


def reset(store: Store) -> str:
    """Count from now (see the module's docstring). Returns the mark."""
    at = now()
    store.put(SINCE, at)
    return at


def main(argv: list[str]) -> int:
    if argv not in ([], ["--yes"]):
        print(__doc__, file=sys.stderr)
        return 2
    store = Store(Settings.from_env().state_dir / "golem.db")
    if not argv:
        text = plan(store)
        print(text)
        return 3 if text == NOTHING else 0
    at = reset(store)
    print(f"Done: Insights counts from {at.replace('T', ' ')[:16]} UTC on.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
