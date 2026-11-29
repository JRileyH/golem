"""What the Architect has said about golem's proposals, condensed (docs/ux decision R2): a short
brief that stands in for the whole history of their decisions in the prompts that make proposals,
so those prompts don't grow forever with every 👍 and 👎.

One brief per project for its proposals (proposals.py), and one for golem's fixes to itself
(store.INTERNAL, triage.py). Once AFTER decisions have come since a brief was written (or there
was none), and golem has nothing else to do, a digest job rewrites it from the brief before and
those decisions: what the Architect wants proposed and what not, and why, in general terms, with
the specific ideas they turned down named briefly so they aren't proposed again. Its prompt is
`prompts/digest.md`, and its brief is kept to WORDS.

A proposals or triage prompt then has the brief, plus the decisions since it was written, word
for word (`proposals.history`). The job belongs to golem's own project and is one agent block,
built here as triage's is, in a scratch directory; it reads nothing but its prompt.
"""

from __future__ import annotations

import json

from . import engine, workflows
from .harness import VERDICT_SCHEMA
from .proposals import PRIORITY
from .store import ACTIVE, DIGEST, INTERNAL, Job, Proposal, Store

REQUEST = "Condense the Architect's decisions on {}'s proposals up to {}"  # its slug and the latest decision it folds in
TITLE = "Condense what the Architect decided"
TURNS = 8
AFTER = 10  # decisions since the brief before it's rewritten
WORDS = 300  # the most a brief may run to
CHARS = 4000  # kept of what the job wrote, whatever it says

MD = """\
What the Architect has said about golem's proposals, condensed into a short brief.

## digest

Rewrite the brief from the one before and the decisions since (prompts/digest.md has them)."""

SCHEMA = {
    **VERDICT_SCHEMA,
    "properties": {
        **VERDICT_SCHEMA["properties"],
        "brief": {"type": "string", "description": f"The new brief, in at most {WORDS} words"},
    },
}


def graph() -> dict:
    """A digest job's workflow: its one agent block, then End (silent)."""
    return workflows.build([{"agent": "digest", "turns": TURNS, "turn": "none"}, "end"], MD, False, {})


def snapshot() -> dict:
    def nothing_to_open(key: str) -> engine.Sub:
        raise engine.GraphError("a digest has no containers")

    return engine.flatten(engine.Sub("digest", "Digest", graph()), DIGEST, nothing_to_open)


def waiting(store: Store, slug: str) -> list[Proposal]:
    """The decisions on a project's proposals (or golem's fixes to itself) since its brief, oldest first."""
    brief = store.digest(slug)
    return store.decided_since(slug, brief[1] if brief else "")


def due(store: Store, spare: bool = False) -> str:
    """The project (or INTERNAL) whose brief is due a rewrite, when golem has nothing else to do; "" if none."""
    if store.jobs(("queued", "parked"), limit=1) or (not spare and store.jobs(("running",), limit=1)):
        return ""
    if any(j.state in ACTIVE for j in store.jobs_from(DIGEST, limit=20)):
        return ""
    for slug in [INTERNAL, *(p.slug for p in store.projects())]:
        if len(waiting(store, slug)) >= AFTER:
            return slug
    return ""


def start(store: Store, slug: str) -> Job:
    """A digest job on golem's own project for `slug`'s brief, folding in the decisions up to the latest now."""
    store.internal_project()
    upto = waiting(store, slug)[-1].decided_at
    job = store.add_job(INTERNAL, "change", REQUEST.format(slug, upto), "digest", priority=PRIORITY, title=TITLE, start=DIGEST)
    snap = snapshot()
    mode = store.get("triage_mode") or ""  # what the Architect set for golem's looks at itself
    return store.update_job(job.id, worktree=0, workflow="digest", mode=mode, graph=json.dumps(snap), graph_hash=engine.digest(snap))


def of(job: Job) -> tuple[str, str]:
    """The slug a digest job is for and the latest decision it folds in, from its request."""
    head, _, upto = job.request.rpartition(" up to ")
    slug = head.removeprefix("Condense the Architect's decisions on ").removesuffix("'s proposals")
    return slug, upto


def folded(store: Store, job: Job) -> list[Proposal]:
    """The decisions the job folds into the brief: those since the brief, up to the one its request names."""
    slug, upto = of(job)
    return [p for p in waiting(store, slug) if (p.decided_at or "") <= upto]


def line(p: Proposal) -> str:
    """A decision, for the digest prompt."""
    said = {"accepted": "accepted", "rejected": "turned down"}.get(p.state, p.state)
    why = f": “{' '.join(p.reason.split())}”" if p.reason else ""
    return f"- [{p.lens}] {p.title} — {said}{why}"


def keep(store: Store, job: Job, raw: object) -> bool:
    """The brief a digest job wrote, kept for its slug; False if it wrote none."""
    text = str(raw or "").strip()
    if not text:
        return False
    slug, upto = of(job)
    store.put_digest(slug, text[:CHARS], upto)
    return True
