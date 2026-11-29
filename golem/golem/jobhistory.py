"""A project's jobs, searched, on its Jobs tab (docs/ux decision U7): by words from its title or
request, or its number, and by how it went and its workflow; the latest first, a page at a time.

Without a search the Jobs pane lists the project's latest jobs and any still under way
(projectpage.JOBS_SHOWN); with one, or to see them all, it lists what this finds, in the same
rows. The rows are a part of the page (pages.region), so its refresh keeps the search they were
found by; the form isn't, so what's being typed in it is never lost.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from urllib.parse import urlencode

from . import plan
from .store import ACTIVE, Job, Project

PER_PAGE = 25  # found jobs to a page
STATES = {"": "Any", "active": "Under way", "done": "Done", "failed": "Failed", "killed": "Stopped"}


@dataclass
class Search:
    """What the page was asked for, from its address."""

    text: str = ""  # words that must all be in its title or request, or its number ("#12" or "12")
    state: str = ""  # one of STATES
    workflow: str = ""  # a workflow's key; "" for any
    page: int = 1
    asked: bool = False  # whether the address asked for a search at all, if only for all the jobs ("?q=")

    @classmethod
    def of(cls, params) -> Search:
        state, number = params.get("state", ""), params.get("page", "")
        return cls(
            text=" ".join(params.get("q", "").split())[:200],
            state=state if state in STATES else "",
            workflow=params.get("workflow", "")[:100],
            page=min(int(number), 10_000) if number.isdigit() and int(number) > 0 else 1,
            asked=any(k in params for k in ("q", "state", "workflow", "page")),
        )

    def narrowed(self) -> bool:
        return bool(self.text or self.state or self.workflow)

    def query(self, **changed) -> str:
        """Its address's query, with `changed`: what a link to another of its pages needs."""
        values = {"q": self.text, "state": self.state, "workflow": self.workflow, "page": self.page} | changed
        kept = {k: v for k, v in values.items() if v and (k != "page" or v > 1)}
        return f"?{urlencode(kept)}" if kept else "?q=" if self.asked else ""


def matches(job: Job, project: Project, search: Search) -> bool:
    if search.state == "active" and job.state not in ACTIVE or search.state not in ("", "active") and job.state != search.state:
        return False
    if search.workflow and plan.workflow_for(job, project)[0] != search.workflow:
        return False
    number = search.text.removeprefix("#")
    if number.isdigit() and int(number) == job.id:
        return True
    words = f"{plan.title(job)}\n{job.request}".lower()
    return all(w in words for w in search.text.lower().split())


def form(project: Project, jobs: list[Job], search: Search, flows: dict[str, str]) -> str:
    """The search: words, then how it went and its workflow, folded (each searches as it's picked).
    Its workflows are those the project's jobs ran."""
    keys = {plan.workflow_for(j, project)[0] for j in jobs} | ({search.workflow} if search.workflow else set())
    named = sorted(((flows.get(k) or k.replace("_", " ").capitalize(), k) for k in keys), key=lambda x: x[0].lower())
    states = "".join(f"<option value='{k}'{' selected' if k == search.state else ''}>{escape(v)}</option>" for k, v in STATES.items())
    workflows = "<option value=''>Any</option>" + "".join(
        f"<option value='{escape(k)}'{' selected' if k == search.workflow else ''}>{escape(name)}</option>" for name, k in named
    )
    where = f"/p/{escape(project.slug)}"
    clear = f"<a class=clear href='{where}'>Clear</a>" if search.asked else ""
    picked = [STATES[search.state]] if search.state else []
    picked += [next((n for n, k in named if k == search.workflow), search.workflow)] if search.workflow else []
    return (
        f"<form method=get action='{where}' class=job-search role=search><div class=search-row>"
        f"<input type=search name=q value='{escape(search.text)}' placeholder='Search its jobs: words, or a #' aria-label='Search the jobs'>"
        f"<button>Search</button></div><details class=filters{' open' if picked else ''}><summary>Filters"
        f"{escape(': ' + ', '.join(picked)) if picked else ''}</summary><div class=ask-row>"
        f"<label>State <select name=state onchange='this.form.submit()'>{states}</select></label>"
        f"<label>Workflow <select name=workflow onchange='this.form.submit()'>{workflows}</select></label></div></details>{clear}</form>"
    )


@dataclass
class Found:
    """A page of what a search found, and how to say it."""

    jobs: list[Job]  # this page of them
    count: str  # "16 jobs", "1 job of 16", "6–10 of 14 found"; "" when nothing matched
    newer: str  # the query for the page before ("" for none)
    older: str  # and after


def find(project: Project, jobs: list[Job], search: Search) -> Found:
    """The jobs the search finds, the latest first (as `jobs` are), a page of them."""
    found = [j for j in jobs if matches(j, project, search)]
    if not found:
        return Found([], "", "", "")
    pages = -(-len(found) // PER_PAGE)
    at = min(search.page, pages)
    shown = found[(at - 1) * PER_PAGE : at * PER_PAGE]
    of = f" of {len(jobs)}" if search.narrowed() else ""
    count = f"{len(found)} job{'s' if len(found) != 1 else ''}{of}"
    if pages > 1:
        first = (at - 1) * PER_PAGE + 1
        count = f"{first}–{first + len(shown) - 1} of {len(found)}{' found' if search.narrowed() else ' jobs'}"
    return Found(shown, count, search.query(page=at - 1) if at > 1 else "", search.query(page=at + 1) if at < pages else "")


def excerpt(job: Job, search: Search) -> str:
    """Where in its request the search's words are, if they aren't all in its title."""
    words = search.text.lower().split()
    if not words or all(w in plan.title(job).lower() for w in words):
        return ""
    return _excerpt(job.request, words)


def _excerpt(request: str, words: list[str], around: int = 60, size: int = 160) -> str:
    flat = " ".join(request.split())
    low = flat.lower()
    at = min((low.find(w) for w in words if w in low), default=-1)
    if at < 0:
        return ""
    start = max(at - around, 0)
    return ("…" if start else "") + flat[start : start + size] + ("…" if start + size < len(flat) else "")
