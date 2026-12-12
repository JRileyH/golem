"""Staged changes: golem's feature flags. A change is built and shipped to a preview of its own,
at the live site's address for the Architect only, and goes live when they promote it.

Most feature flags are if-statements in the app's code, switched per user, and each one is a
debt: code paths to keep working both ways, and to clean up once the feature's out. golem's are
whole builds instead (the deployer's variants: trials.py). A staged change's PR is built and
served as a variant of the project, at its own address, to the browsers with its cookie
(golem-<slug>=s<job>), on a copy of the live site's data; everyone else sees the live site. The
app's code has no flags in it, so there's nothing to clean up: promoting the change merges its
PR and deploys it like any change, and its preview and its copy of the data go. Dropping it
closes its PR and they go too. golem's widget shows the Architect each staged change on the site
itself, to switch between them and the live site, and promote or drop each.

**What you see is what ships.** A preview is always the live site with one change on top: its
branch caught up with main, so it holds everything live. When anything else goes live (another
change promoted, or one that went straight to live), each staged change catches up with main
again, through golem's lint and CI, and its preview is built again on a fresh copy of the live
data: what the Architect looks at is what promoting it would ship. Promoting merges exactly that,
nothing more: should main move between their click and the merge, the change goes back to its
preview, rebuilt, for them to look at again. The widget says when a preview's been rebuilt since
they last looked at it. Only one variant shows at a time (the cookie names one), so two staged
changes are never seen together before both are live: the second is seen on top of the first
once the first is promoted.

**Change it.** Neither promoting nor dropping it, the Architect can say what to change about what
they see (Scheduler.change): their words go to the block that built it (reviser), which works
on the same branch, and it goes the way it first went, through review, golem's lint and CI to
its preview, built again on its copy of the data, and back to wait at its promote block. Until
then it's building again, as it was before its first preview.

**Short-lived.** Each staged change holds a copy of the live site's data and a preview's
containers until it's promoted or dropped, and its PR waits on main. The widget and the Now page
show what's waiting; decide each soon.

A staged change takes turns building like any change, and counts among the changes under way on
its project (Project.parallel_jobs) until its preview is up. Its shipping to the preview takes no
turn and never rides in a shipment (shipments.py): nothing it does goes near main. Waiting on the
Architect it holds nothing, and other changes go ahead. Promoted, it's a change on its way to live
like any other, shipping alone. It catches up with main before each run of building or shipping,
on any project, since main can move under it while it waits (Scheduler.needs_sync).

Which changes are staged: a project's changes are, unless its settings say YOLO (Project.yolo:
straight to live); a request can say either way for itself (Job.release). Only changes (not new
projects, adoptions or trial arms, whose pick is their promotion), on a project that's live and
whose CI keeps a PR's image when it has the preview label (trials.keeps_previews): otherwise
golem says so and the change goes straight to live.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import engine, plan
from .store import ACTIVE, INTERNAL, Job, Project, Step

BUILDING, STAGED, PROMOTE, DROP = "building", "staged", "promote", "drop"  # Job.staged
UNPROMOTED = (BUILDING, STAGED)  # its work stays off main: shipping goes to its preview
BLOCK = "promote"  # the block golem puts before End (with_promote)
CHANGE = "change"  # the promote block's way back to the build, with what the Architect would change (Scheduler.change)
LOOK_PAST = ("review", "docs")  # agent blocks after the build that look over it: a change goes to the build before them
WAITING = "Staged: waiting for you to promote, change or drop it."  # its promote block, waiting on the Architect


ALWAYS = ("kit_upgrade", "kit_switch")  # workflows whose changes are always staged: moving a project's kit is tried on a preview first


def chosen(job: Job, project: Project) -> bool:
    """Whether the job is to be staged: its workflow always is, its request said so, or it said nothing
    on a project that stages its changes."""
    return job.workflow in ALWAYS or job.release == "staged" or (job.release == "" and not project.yolo)


def stageable(job: Job, project: Project) -> bool:
    """Whether the job is the kind of job that's staged: a change (not a new project, an adoption,
    a question or a trial's arm, whose pick is its promotion), on one of the Architect's projects."""
    return job.kind == "change" and job.start == "change" and not job.trial and project.slug != INTERNAL


def why_not(project: Project, live: bool, previews: bool) -> str:
    """Why the project's changes can't be staged ("" if they can): `live`, whether it's been
    deployed; `previews`, whether its CI keeps PR images (trials.keeps_previews)."""
    if not live:
        return "the project isn't live yet"
    if not previews:
        return "its CI doesn't keep PR images yet"
    return ""


def variant(job: Job) -> str:
    """A staged change's preview, as the deployer names it: "s42" (job 42)."""
    return f"s{job.id}"


def with_promote(snap: dict) -> dict:
    """A staged change's copy of its workflow: everything that went to End goes to a promote block
    first. It waits there for the Architect, its preview up, and leaves for End once they've decided
    (its usual way on: nothing more is predicted), back to the lint before its last push to ship it
    once they promote it (`ship`), to build its preview again on top of what went live since
    (`refresh`), or back to the block that built it with what they'd change (`change`: reviser)."""
    nodes, edges = snap["nodes"], snap["edges"]
    ends = [nid for nid, n in nodes.items() if n["type"] == "end"]
    pushes = [nid for nid in engine.happy_path(snap) if nodes[nid]["type"] == "push"]
    if not ends or not pushes:
        raise engine.GraphError("only a workflow that ships can be staged")
    lint = next((nid for nid, outs in edges.items() if nodes[nid]["type"] == "lint" and outs.get("pass") == pushes[-1]), pushes[-1])
    builder = reviser(snap)
    for outs in edges.values():
        for port, to in outs.items():
            if to in ends:
                outs[port] = BLOCK
    nodes[BLOCK] = {"id": BLOCK, "type": BLOCK, "ref": BLOCK, "path": "", "name": BLOCK}
    edges[BLOCK] = {"end": ends[0], "ship": lint, "refresh": lint, CHANGE: builder}
    return snap


def reviser(snap: dict) -> str:
    """The block a change the Architect asks for at a staged change's preview goes to: the last
    agent block before its first push that isn't a review or docs (the change's Build, a design
    pass's restyle), so what looks over the build looks over the change too, and it ships the
    way it first did."""
    nodes, path = snap["nodes"], engine.happy_path(snap)
    first_push = next((i for i, nid in enumerate(path) if nodes[nid]["type"] == "push"), len(path))
    agents = [nid for nid in path[:first_push] if nodes[nid]["type"] == "agent" and nodes[nid].get("stage") not in LOOK_PAST]
    if not agents:
        raise engine.GraphError("only a workflow with a block that builds can be staged")
    return agents[-1]


def changeable(snap: dict) -> dict:
    """A staged change's copy with its promote block's `change` wired: copies taken before it had
    one get it now, as the Architect asks for a change (wired as with_promote would have)."""
    outs = snap["edges"][BLOCK]
    if CHANGE not in outs:
        outs[CHANGE] = reviser(snap)
    return snap


@dataclass
class Item:
    """A staged change as the Architect sees it in golem's widget and on its page."""

    job: Job
    where: str  # building | changing (a change the Architect asked for at its preview) | ready | rebuilding | promoting
    preview: str  # its preview's commit, while one is up; ""
    rebuilt: bool  # its preview was built again on top of what went live since it was first staged
    unseen: bool  # up, and the Architect hasn't looked at this build of it in the widget

    @property
    def ready(self) -> bool:
        return self.where == "ready"


def item(job: Job, steps: list[Step]) -> Item:
    current = plan.current(steps)
    waiting = job.state == "waiting" and current is not None and current.kind == BLOCK
    previews = [s for s in steps if s.kind == "deploy" and s.state == "done" and s.links.get("preview")]
    rebuilt = any(s.kind == BLOCK and s.port == "refresh" for s in steps)
    if job.staged == PROMOTE:
        where = "promoting"
    elif job.staged == BUILDING:
        where = "changing" if any(s.kind == BLOCK and s.port == CHANGE for s in steps) else "building"
    elif waiting and previews:
        where = "ready"
    else:
        where = "rebuilding"
    preview = (previews[-1].links.get("commit", "") if previews else "") if where == "ready" else ""
    return Item(job, where, preview, rebuilt, bool(preview) and job.seen != preview)


def waiting(jobs: list[Job]) -> list[Job]:
    """Of a project's staged changes, those still to decide."""
    return [j for j in jobs if j.state in ACTIVE and j.staged in UNPROMOTED]
