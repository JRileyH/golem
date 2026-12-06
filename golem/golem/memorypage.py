"""A project's Memory tab (docs/ux/pages/memory.md): its memories (memory.py), each with what golem
has seen workers do with it; the flags waiting to be weighed; golem's upkeep of them (upkeep.py),
when it runs and what each run did and why; and the memories it retired, to put back.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from . import memory, upkeep
from .pages import _hidden, action_form, select_form, setting_row, settings_card, signin_card, when
from .render import Markup, macros
from .store import Project

T = macros("memorypage.html")
SHOWN_RUNS = 6  # upkeep runs listed
SHOWN_JOBS = 5  # recent jobs listed for a memory
WHEN = {"manual": "Only when you press Run now", "nightly": "Nightly"}


def href(project: Project) -> str:
    return f"/p/{project.slug}/memory"


def page(project: Project, entries: list[memory.Entry], signals: dict[str, dict], flags: list[dict], tombstones: dict[str, dict],
         runs: list[dict], events: list[dict], at: str, signed_in: bool, now: datetime, repo: str, pending: dict | None = None) -> Markup:  # fmt: skip
    back = href(project)
    if not signed_in:
        return signin_card(back)
    architect = {e.name for e in entries if e.by == "architect"}
    return (
        memories_card(project, entries, signals, events, repo)
        + flags_card(project, flags)
        + runs_card(project, runs, architect, repo, now)
        + retired_card(project, tombstones, back)
        + settings(project, runs, at, back, now, pending)
    )


def memories_card(project: Project, entries: list[memory.Entry], signals: dict[str, dict], events: list[dict], repo: str) -> Markup:
    if not entries:
        return T.memories_card("", [])
    jobs: dict[str, list[int]] = {}
    for e in events:  # newest first
        seen = jobs.setdefault(e["name"], [])
        if e["what"] != "shown" and e["job_id"] not in seen and len(seen) < SHOWN_JOBS:
            seen.append(e["job_id"])
    always = [e for e in entries if e.scope == "always"]
    rows = [_memory(project, e, signals.get(e.name) or {}, jobs.get(e.name, []), repo) for e in always + [e for e in entries if e.scope != "always"]]
    said = f"{len(entries)} · {len(always)} in every prompt, {len(entries) - len(always)} reached at the code they're about"
    return T.memories_card(said, rows)


def _memory(project: Project, e: memory.Entry, s: dict, jobs: list[int], repo: str) -> Markup:
    seen = (f"listed in {s.get('shown', 0)} prompts · opened {s.get('opened', 0)}× (last {_day(s.get('last_opened'))}) · "
            f"code it's about changed {s.get('touched', 0)}× · flagged {s.get('flagged', 0)}×")  # fmt: skip
    facts = [("Seen", seen)]
    if e.paths:
        facts.append(("About", ", ".join(e.paths)))
    if e.enforced_by:
        facts.append(("Checked by", ", ".join(e.enforced_by)))
    if e.since:
        facts.append(("Since", e.since))
    file = f"{repo}/blob/main/{memory.FOLDER}/{e.name}.md"
    return T.memory(e, e.scope == "always", e.by == "architect", facts, project.slug, jobs, file)


def flags_card(project: Project, flags: list[dict]) -> Markup | str:
    if not flags:
        return ""
    return T.flags_card(flags, project.slug)


def runs_card(project: Project, runs: list[dict], architect: set[str], repo: str, now: datetime) -> Markup | str:
    done = [r for r in runs if r["state"] not in ("asked", "running")][:SHOWN_RUNS]
    if not done:
        return ""
    items = [
        {"id": r["id"], "when": when(_dt(r["created_at"]), now), "why": r["why"], "sha": r["sha"], "notes": r["notes"],
         "head": {"quiet": "Nothing to weigh", "failed": "Didn't finish"}.get(r["state"], upkeep.report(r["actions"])),
         "found": ", ".join(f"{f['name']} ({f['kind']})" for f in r["findings"]),
         "actions": [{"name": a["name"], "mine": a["name"] in architect, "action": upkeep.ACTIONS.get(a["action"], a["action"]),
                      "why": a.get("why", ""), "into": a.get("into")} for a in r["actions"]]}
        for r in done
    ]  # fmt: skip
    return T.runs_card(items, repo)


def retired_card(project: Project, tombstones: dict[str, dict], back: str) -> Markup | str:
    if not tombstones:
        return ""
    rows = [
        {"name": name, "date": t["retired_at"][:10], "summary": t["summary"], "why": t["why"], "restoring": bool(t.get("restore")),
         "put_back": "" if t.get("restore") else action_form("memory-restore", "Put back", slug=project.slug, value=name, back=back)}
        for name, t in sorted(tombstones.items(), key=lambda kv: kv[1]["retired_at"], reverse=True)
    ]  # fmt: skip
    return T.retired_card(rows)


def settings(project: Project, runs: list[dict], at: str, back: str, now: datetime, pending: dict | None = None) -> Markup:
    """When golem's upkeep keeps this project's memories true, the time of night (golem-wide, UTC),
    Run now, and how the last run went."""
    slug = project.slug
    labels = {**WHEN, "nightly": f"Nightly at {at} UTC"}
    rows = setting_row("When", select_form("upkeep", "" if project.upkeep == "off" else project.upkeep, ("manual", "nightly"), "Off",
                                           labels, action="setting", slug=slug, back=back))  # fmt: skip
    nxt = upkeep.threshold(now, at) + timedelta(days=1)
    rows += setting_row("Time, UTC", T.upkeep_time(_hidden(action="upkeep-at", back=back), at), "For every project.")
    if project.upkeep == "nightly":
        rows += setting_row("Next", T.upkeep_next(when(nxt, now)))
    asked = pending
    if asked:
        now_control = T.muted("Under way" if asked["state"] == "running" else "As soon as nothing is under way on it")
    elif project.upkeep == "off":
        now_control = T.muted("Off")
    else:
        now_control = action_form("upkeep-now", "Run now", slug=slug, back=back)
    last = next((r for r in runs if r["state"] not in ("asked", "running")), None)
    said = f"Last run {_day(last['created_at'])}: {_said(last)}." if last else "It hasn't run yet."
    rows += setting_row("Run now", now_control, said)
    return settings_card("Upkeep", rows, id="upkeep")


def _said(run: dict) -> str:
    if run["state"] == "quiet":
        return "nothing to weigh"
    if run["state"] == "failed":
        return "didn't finish"
    return upkeep.report(run["actions"])


def _day(value: str | None) -> str:
    return value[:10] if value else "never"


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value)
