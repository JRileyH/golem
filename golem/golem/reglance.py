"""Read finished runs' logs again for their glances (glance.py), once golem reads logs differently
and the glances it kept are out of date. Since 2026-12-02 (F54) a glance counts a command as a test
run only when it starts a test runner, and tells whole-suite runs from targeted ones: glances kept
before counted screenshot scripts and heredocs too, and Insights' Fix next leaves them out. Since
2026-12-16 (U48) it counts runs of everything CI runs too, which Insights' Tests in agent steps shows.

    python -m golem.reglance             read them again and keep the new glances
    python -m golem.reglance --dry-run   only say what would change

`just reglance` runs this in the running golem, on the box. A glance is only what golem read from a
run's log, so this changes nothing else, and a run whose log is gone keeps the glance it has. It
says, by project and stage, the test runs a step before and after, and how many are the whole suite.
"""

from __future__ import annotations

import os
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from . import glance, reports
from .config import Settings
from .glance import Glance
from .store import Store
from .watch import Tail


@dataclass
class Stage:
    """A project's stage's test runs, over its steps that ran any."""

    steps: set[int] = field(default_factory=set)
    before: int = 0  # as counted before
    after: int = 0
    full: int = 0  # of `after`, the whole suite
    everything: int = 0  # of `full`, everything CI runs or every browser test (glance.everything)


@dataclass
class Done:
    read: int = 0  # runs whose log was read again
    changed: int = 0  # of them, those whose glance is different now
    gone: int = 0  # runs whose log is gone: they keep their glance
    unread: dict[int, str] = field(default_factory=dict)  # runs whose log golem couldn't read, and why: they keep theirs too
    stages: dict[tuple[str, str], Stage] = field(default_factory=lambda: defaultdict(Stage))


def regather(store: Store, keep: bool = True) -> Done:
    """Every finished run's glance, read again from its log; kept unless `keep` is False."""
    done = Done()
    for run in store.finished_runs():
        path = run.get("log_path")
        try:
            events = Tail(Path(path)).events() if path else []
            new = glance.of(events, lambda text: reports.redact(text, os.environ)) if events else None  # as the scheduler keeps it
        except Exception as e:  # one log it can't read doesn't stop the rest
            done.unread[run["id"]] = repr(e)[:200]
            continue
        if new is None:
            done.gone += 1
            continue
        done.read += 1
        old = Glance.from_json(run.get("glance")) or Glance()
        text = new.to_json()
        if text != (run.get("glance") or ""):
            done.changed += 1
            if keep:
                store.set_glance(run["id"], text)
        if old.test_runs or new.test_runs:
            s = done.stages[(run["slug"], run.get("step_name") or run["phase"])]
            s.steps.add(run.get("step_id") or -run["id"])
            s.before, s.after, s.full = s.before + old.test_runs, s.after + new.test_runs, s.full + new.full_test_runs
            s.everything += new.everything_runs
    return done


def said(done: Done, kept: bool) -> str:
    """What it did, or would do, for the Architect."""
    lines = [
        f"{'Read' if kept else 'Would read'} the logs of {_n(done.read, 'run')} again: {_n(done.changed, 'glance')} "
        f"{'changed' if kept else 'would change'}." + (f" The logs of {_n(done.gone, 'run')} are gone: they keep their glances." if done.gone else "")
    ]  # fmt: skip
    if done.unread:
        lines.append(f"Couldn't read the logs of {_n(len(done.unread), 'run')}, which keep their glances:")
        lines += [f"  run {run_id}: {why}" for run_id, why in sorted(done.unread.items())[:10]]
    if done.stages:
        lines += ["", "Test runs a step, before → after (of them, the whole suite; of those, everything CI runs), over the steps that ran any:"]
        for (slug, stage), s in sorted(done.stages.items(), key=lambda kv: (kv[0][0], -len(kv[1].steps))):
            n = len(s.steps)
            lines.append(f"  {slug} · {stage}: {_n(n, 'step')} · {s.before / n:.1f} → {s.after / n:.1f} ({s.full / n:.1f}; {s.everything / n:.1f})")
    return "\n".join(lines) + "\n"


def _n(n: int, what: str) -> str:
    return f"{n} {what}{'s' if n != 1 else ''}"


def main(argv: list[str]) -> int:
    if argv not in ([], ["--dry-run"]):
        print(__doc__, file=sys.stderr)
        return 2
    db = Settings.from_env().state_dir / "golem.db"
    if not db.is_file():
        print(f"No golem database at {db}.", file=sys.stderr)
        return 2
    keep = not argv
    store = Store(db) if keep else Store.read_only(db)
    sys.stdout.write(said(regather(store, keep), keep))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
