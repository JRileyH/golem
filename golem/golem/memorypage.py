"""A project's Memory tab (docs/ux/pages/memory.md): its memories (memory.py), each with what golem
has seen workers do with it; the flags waiting to be weighed; golem's upkeep of them (upkeep.py),
when it runs and what each run did and why; and the memories it retired, to put back.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from html import escape

from . import memory, upkeep
from .pages import _hidden, action_form, select_form, setting_row, settings_card, signin_card, when
from .store import Project

SHOWN_RUNS = 6  # upkeep runs listed
SHOWN_JOBS = 5  # recent jobs listed for a memory
WHEN = {"manual": "Only when you press Run now", "nightly": "Nightly"}


def href(project: Project) -> str:
    return f"/p/{project.slug}/memory"


def page(project: Project, entries: list[memory.Entry], signals: dict[str, dict], flags: list[dict], tombstones: dict[str, dict],
         runs: list[dict], events: list[dict], at: str, signed_in: bool, now: datetime, repo: str, pending: dict | None = None) -> str:  # fmt: skip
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


def memories_card(project: Project, entries: list[memory.Entry], signals: dict[str, dict], events: list[dict], repo: str) -> str:
    if not entries:
        return ("<section class=card><h2>Memories</h2><p class=empty>None yet. Workers write one only when knowing it at the start "
                "would have changed what they did (skills/memory.md).</p></section>")  # fmt: skip
    jobs: dict[str, list[int]] = {}
    for e in events:  # newest first
        seen = jobs.setdefault(e["name"], [])
        if e["what"] != "shown" and e["job_id"] not in seen and len(seen) < SHOWN_JOBS:
            seen.append(e["job_id"])
    always = [e for e in entries if e.scope == "always"]
    rows = "".join(_memory(project, e, signals.get(e.name) or {}, jobs.get(e.name, []), repo) for e in always + [e for e in entries if e.scope != "always"])
    said = f"{len(entries)} · {len(always)} in every prompt, {len(entries) - len(always)} reached at the code they're about"
    return f"<section class=card><h2>Memories <span class=muted>{escape(said)}</span></h2><ul class=memory-list>{rows}</ul></section>"


def _memory(project: Project, e: memory.Entry, s: dict, jobs: list[int], repo: str) -> str:
    tags = "<span class='badge waiting'>always</span> " if e.scope == "always" else ""
    mine = " <span class=muted>· your call</span>" if e.by == "architect" else ""
    trouble = f" <span class='badge trouble'>{escape(e.problems[0])}</span>" if e.problems else ""
    seen = (f"listed in {s.get('shown', 0)} prompts · opened {s.get('opened', 0)}× (last {_day(s.get('last_opened'))}) · "
            f"code it's about changed {s.get('touched', 0)}× · flagged {s.get('flagged', 0)}×")  # fmt: skip
    facts = [f"<dt>Seen</dt><dd>{escape(seen)}</dd>"]
    if e.paths:
        facts.append(f"<dt>About</dt><dd>{escape(', '.join(e.paths))}</dd>")
    if e.enforced_by:
        facts.append(f"<dt>Checked by</dt><dd>{escape(', '.join(e.enforced_by))}</dd>")
    if e.since:
        facts.append(f"<dt>Since</dt><dd>{escape(e.since)}</dd>")
    if jobs:
        links = ", ".join(f"<a href='/p/{escape(project.slug)}/jobs/{j}'>#{j}</a>" for j in jobs)
        facts.append(f"<dt>Used lately</dt><dd>{links}</dd>")
    file = f"<a href='{escape(repo)}/blob/main/{memory.FOLDER}/{escape(e.name)}.md' target=_blank rel=noopener>its file ↗</a>"
    return (
        f"<li><details data-key=memory-{escape(e.name)}><summary>{tags}<b>{escape(e.name)}</b> <span class=muted>{escape(e.kind)}</span>"
        f"{mine}{trouble}<br><span class=sub>{escape(e.gist)}</span></summary>"
        f"<p class=memory-body>{escape(e.body)}</p><dl class=facts>{''.join(facts)}</dl><p class=hint>{file}</p></details></li>"
    )


def flags_card(project: Project, flags: list[dict]) -> str:
    if not flags:
        return ""
    rows = "".join(
        f"<li><b>{escape(f['name'])}</b>: “{escape(f['why'])}”"
        + (f" <span class=muted>(<a href='/p/{escape(project.slug)}/jobs/{f['job_id']}'>job #{f['job_id']}</a>)</span>" if f.get("job_id") else "")
        + "</li>"
        for f in flags
    )
    return (f"<section class=card><h2>Flagged as wrong <span class=muted>{len(flags)}</span></h2><ul class=memory-story>{rows}</ul>"
            "<p class=hint>Workers' word that a memory misled them. Upkeep's next run checks each against the code.</p></section>")  # fmt: skip


def runs_card(project: Project, runs: list[dict], architect: set[str], repo: str, now: datetime) -> str:
    done = [r for r in runs if r["state"] not in ("asked", "running")][:SHOWN_RUNS]
    if not done:
        return ""
    items = []
    for r in done:
        head = {"quiet": "Nothing to weigh", "failed": "Didn't finish"}.get(r["state"], upkeep.report(r["actions"]))
        commit = f" · <a href='{escape(repo)}/commit/{escape(r['sha'])}' target=_blank rel=noopener>{escape(r['sha'][:7])} ↗</a>" if r["sha"] else ""
        what = "".join(
            f"<li><b>{escape(a['name'])}</b>{' <span class=muted>(your call)</span>' if a['name'] in architect else ''}: "
            f"{escape(upkeep.ACTIONS.get(a['action'], a['action']))}. {escape(a.get('why', ''))}"
            + (f" <span class=muted>→ {escape(a['into'])}</span>" if a.get("into") else "") + "</li>"
            for a in r["actions"]
        )  # fmt: skip
        found = ", ".join(f"{f['name']} ({f['kind']})" for f in r["findings"])
        notes = f"<p class=hint>{escape(r['notes'])}</p>" if r["notes"] else ""
        found_line = f"<p class=hint>Its check found: {escape(found)}</p>" if found else ""
        items.append(
            f"<li><details data-key=upkeep-{r['id']}><summary>{when(_dt(r['created_at']), now)} · {escape(r['why'])} · "
            f"<b>{escape(head)}</b>{commit}</summary>{found_line}<ul class=memory-story>{what}</ul>{notes}</details></li>"
        )
    return f"<section class=card><h2>What upkeep did</h2><ul class=memory-list>{''.join(items)}</ul></section>"


def retired_card(project: Project, tombstones: dict[str, dict], back: str) -> str:
    if not tombstones:
        return ""
    rows = []
    for name, t in sorted(tombstones.items(), key=lambda kv: kv[1]["retired_at"], reverse=True):
        control = ("<span class=muted>Goes back at upkeep's next run.</span>" if t.get("restore")
                   else action_form("memory-restore", "Put back", slug=project.slug, value=name, back=back))  # fmt: skip
        rows.append(f"<li><b>{escape(name)}</b> <span class=muted>{escape(t['retired_at'][:10])}</span>: {escape(t['summary'])}"
                    f"<br><span class=sub>Retired: {escape(t['why'])}</span> {control}</li>")  # fmt: skip
    return f"<section class=card><h2>Retired <span class=muted>{len(rows)}</span></h2><ul class=memory-story>{''.join(rows)}</ul></section>"


def settings(project: Project, runs: list[dict], at: str, back: str, now: datetime, pending: dict | None = None) -> str:
    """When golem's upkeep keeps this project's memories true, the time of night (golem-wide, UTC),
    Run now, and how the last run went."""
    slug = project.slug
    labels = {**WHEN, "nightly": f"Nightly at {at} UTC"}
    rows = setting_row("When", select_form("upkeep", "" if project.upkeep == "off" else project.upkeep, ("manual", "nightly"), "Off",
                                           labels, action="setting", slug=slug, back=back))  # fmt: skip
    hours = "".join(f"<option{' selected' if f'{h:02}:00' == at else ''}>{h:02}:00</option>" for h in range(24))
    nxt = upkeep.threshold(now, at) + timedelta(days=1)
    time = (f"<form method=post action=/act class=inline>{_hidden(action='upkeep-at', back=back)}"
            f"<select name=value aria-label='The time upkeep runs, UTC' onchange='this.form.submit()'>{hours}</select></form>")  # fmt: skip
    rows += setting_row("Time, UTC", time, "For every project. Only once nothing's under way on it.")
    if project.upkeep == "nightly":
        rows += setting_row("Next", f"<span>{when(nxt, now)}</span>")
    asked = pending
    if asked:
        now_control = f"<span class=muted>{'Under way' if asked['state'] == 'running' else 'As soon as nothing is under way on it'}</span>"
    elif project.upkeep == "off":
        now_control = "<span class=muted>Off</span>"
    else:
        now_control = action_form("upkeep-now", "Run now", slug=slug, back=back)
    last = next((r for r in runs if r["state"] not in ("asked", "running")), None)
    said = f"Last run {_day(last['created_at'])}: {_said(last)}." if last else "It hasn't run yet."
    rows += setting_row("Run now", now_control, said)
    how = (
        "<p>Memories go out of date: code moves, golem's tools change, and a lesson that once mattered stops mattering. "
        "Each night (or when you press Run now), once nothing is under way on the project, golem checks its memories with "
        "code, for free: the ones workers flagged as wrong, those naming files that are gone, those nobody has opened and "
        "nothing they're about has changed in a month, always ones past what a prompt lists, and, after golem changes, "
        "those about golem's tools. Only if it finds something does a small agent weigh it against the code: keep, "
        "rewrite, merge, split, move it in or out of every prompt, retire it, or propose a test instead.</p>"
        "<p>What it changes goes straight to main, memories alone, never forced, so it never touches work under way: "
        "CI runs on it like any commit, and nothing is deployed. Every action says why here. A retired memory can be put "
        "back from Retired, and your own calls are changed only where the code plainly contradicts them.</p>"
    )
    return settings_card("Upkeep", rows, how, id="upkeep")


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
