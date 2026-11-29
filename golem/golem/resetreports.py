"""Start reports and triage over, once a big change to golem has made them out of date.

    python -m golem.resetreports          say what would be deleted (exit 3 if nothing)
    python -m golem.resetreports --yes    delete it

`just reset-reports` runs this on the box, over ssh, after asking: no page offers it. It deletes
every report about golem; golem's fixes to itself, waiting, taken or decided, and the brief of
what the Architect decided on them (digest.py); and golem's own jobs about them (its triages, the
reports the Architect asked for, the digests of those decisions) with their steps, runs, notes,
logs and scratch files. It keeps the triage setting and its mode, golem's news, and every project
with its jobs, proposals and briefs. golem can keep running: it won't while one of those jobs is
under way, since it would write about reports that are gone.
"""

from __future__ import annotations

import shutil
import sys

from . import digest
from .config import Settings
from .store import ACTIVE, DIGEST, INTERNAL, REPORT, TRIAGE, Job, Store

NOTHING = "Nothing to reset: there are no reports about golem, fixes to it or triage jobs."


def jobs(store: Store) -> list[Job]:
    """golem's own jobs about the reports: its triages, the reports the Architect asked for, and
    the digests of their decisions on golem's fixes (not those on a project's proposals)."""
    found = store.jobs_from(TRIAGE) + store.jobs_from(REPORT) + [j for j in store.jobs_from(DIGEST) if digest.of(j)[0] == INTERNAL]
    return sorted(found, key=lambda j: j.id)


def plan(store: Store) -> str:
    """What a reset would delete, for the Architect to read before saying yes."""
    reports, fixes, found = store.reports(limit=100_000), store.proposals(INTERNAL, ("open", "accepted", "rejected", "dismissed"), 100_000), jobs(store)
    if not (reports or fixes or found or store.digest(INTERNAL)):
        return NOTHING
    waiting = sum(p.state == "open" for p in fixes)
    taken = sum(p.state == "accepted" and p.stage != "fixed" for p in fixes)
    on = "on" if store.get("triage") == "on" else "off"
    return "\n".join([
        "This deletes, for good:",
        f"- {len(reports)} report(s) about golem, new or old",
        f"- {len(fixes)} fix(es) golem proposed to itself ({waiting} waiting on you, {taken} taken and not running yet), "
        "and what golem learned from your decisions on them",
        f"- {len(found)} of golem's own job(s) about them (triages, reports you asked for, digests), with their logs",
        f"Kept: triage ({on}) and its mode, golem's news, and every project with its jobs and proposals.",
    ])  # fmt: skip


def busy(store: Store) -> Job | None:
    """One of those jobs under way, if any."""
    return next((j for j in jobs(store) if j.state in ACTIVE), None)


def reset(store: Store, settings: Settings) -> tuple[int, int, int]:
    """Delete it all (see the module's docstring). Returns how many reports, fixes and jobs went."""
    found = [j.id for j in jobs(store)]
    reports, fixes = store.clear_reports(found)
    for job_id in found:
        for path in (settings.job_logs(job_id), settings.job_tmp(job_id)):
            shutil.rmtree(path, ignore_errors=True)
    return reports, fixes, len(found)


def main(argv: list[str]) -> int:
    if argv not in ([], ["--yes"]):
        print(__doc__, file=sys.stderr)
        return 2
    settings = Settings.from_env()
    store = Store(settings.state_dir / "golem.db")
    if (going := busy(store)) is not None:
        print(f"Job #{going.id} ({going.title or going.request.splitlines()[0]}) is under way: wait for it, or stop it, then run this again.",
              file=sys.stderr)  # fmt: skip
        return 1
    if not argv:
        text = plan(store)
        print(text)
        return 3 if text == NOTHING else 0
    reports, fixes, found = reset(store, settings)
    print(f"Done: deleted {reports} report(s), {fixes} fix(es) and {found} job(s). New reports start from here.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
