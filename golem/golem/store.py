"""SQLite: the project registry, the job queue and each job's steps, the Architect's notes to jobs,
run records, the conversation (talk.py), and reports about golem itself (reports.py).

One process owns the database and every call is short, so a single connection is enough.
"""

from __future__ import annotations

import sqlite3
import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field, fields
from datetime import UTC, datetime, timedelta
from pathlib import Path

from .reports import BACK_AFTER, WATCH_DAYS, worst

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS projects (
    slug TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    summary TEXT NOT NULL,
    mode TEXT NOT NULL DEFAULT '',  -- the mode (modes.py) its requests run in unless they ask for another, '' for golem's: the Architect's setting
    model TEXT NOT NULL DEFAULT 'opus',
    effort TEXT NOT NULL DEFAULT 'high',
    paused INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    tag TEXT NOT NULL DEFAULT '',    -- what sort of project it is (tags), '' for none
    proposals TEXT NOT NULL DEFAULT 'off',  -- how often golem looks for improvements to propose (EVERY)
    proposals_max INTEGER NOT NULL DEFAULT 5,  -- proposals awaiting the Architect before golem stops making more
    proposals_off TEXT NOT NULL DEFAULT '',  -- kinds of proposal (proposals.LENSES) the Architect turned off, comma-separated
    parallel_jobs INTEGER NOT NULL DEFAULT 1, -- changes that may be under way at once, taking turns (turns.py)
    vacuum INTEGER NOT NULL DEFAULT 0, -- 1: it runs as on a fresh golem, sharing nothing with other projects (Settings.lessons, job_claude)
    proposals_mode TEXT NOT NULL DEFAULT '', -- the mode its proposals jobs run in (proposals.py), '' for its own default mode
    widget INTEGER NOT NULL DEFAULT 1, -- 1: every page of it loads golem's widget, and golem's lint checks it does (lint.py)
    yolo INTEGER NOT NULL DEFAULT 0, -- 1: its changes go straight to the live site unless a request says to stage it; 0: staged first (staged.py)
    upkeep TEXT NOT NULL DEFAULT 'nightly', -- when golem's upkeep keeps its memories true (UPKEEPS, upkeep.py)
    -- The kit it's built on (kits.py), empty until chosen (Auto), none for kit-less; and the kit's version its starter was laid down at.
    kit TEXT NOT NULL DEFAULT '',
    kit_version TEXT NOT NULL DEFAULT ''
);
-- The few big-picture sorts of project ("Game"), shown on the projects page in their color.
CREATE TABLE IF NOT EXISTS tags (
    name TEXT PRIMARY KEY,
    color INTEGER NOT NULL,          -- 1-8, the projects page's palette
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL REFERENCES projects(slug),
    kind TEXT NOT NULL,              -- new | change
    request TEXT NOT NULL,           -- the Architect's words that started the job
    playbook TEXT NOT NULL,
    phase INTEGER NOT NULL DEFAULT 0,
    state TEXT NOT NULL DEFAULT 'queued',
    priority INTEGER NOT NULL DEFAULT 0,
    resume_session TEXT,             -- set when a blocked step should continue its session
    attempts INTEGER NOT NULL DEFAULT 0,
    retry_at TEXT,
    issue INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',  -- what it's about in a few words ("Quiz Mode"); '' for none (plan.title)
    worktree INTEGER NOT NULL DEFAULT 0, -- 1: it works in a tree of its own (workspace.TREES); 0: in the project's checkout
    start TEXT NOT NULL DEFAULT 'change', -- where it came from and what it may do (STARTS)
    workflow TEXT NOT NULL DEFAULT '',   -- the workflow it runs, by key ('' from before workflows)
    mode TEXT NOT NULL DEFAULT '',       -- the mode it runs in (modes.py): asked for, or settled when it starts; '' until then
    graph TEXT NOT NULL DEFAULT '',      -- its own flattened copy of the workflow (engine.flatten), from when it started; '' before
    graph_hash TEXT NOT NULL DEFAULT '', -- the workflow's digest when it was copied, to tell whether it's changed since
    vars TEXT NOT NULL DEFAULT '{}',     -- JSON: its counters, settings for blocks still to come, the loop guard (engine.blank_vars)
    trial INTEGER,                       -- the trial it's an arm of (trials.py), if any
    arm TEXT NOT NULL DEFAULT '',        -- which arm: a | b; '' for a job that isn't one
    release TEXT NOT NULL DEFAULT '',    -- how its request said to ship it: staged | live (yolo); '' for its project's way (staged.py)
    staged TEXT NOT NULL DEFAULT '',     -- a staged change, where it is: building | staged | promote | drop; '' for one that isn't (staged.py)
    seen TEXT NOT NULL DEFAULT '',       -- a staged change: the commit of its preview the Architect last looked at in golem's widget
    pointed TEXT NOT NULL DEFAULT '',    -- JSON: asked from golem's widget, the page and what they pointed at on it (pointing.py); '' otherwise
    files TEXT NOT NULL DEFAULT '',      -- JSON: the files the Architect attached to its request (attachments.py); '' for none
    -- The kit its project's code was on when it ran (kits.py), and that kit's version: for Insights, by kit. '' before it set up.
    kit TEXT NOT NULL DEFAULT '',
    kit_version TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    text TEXT NOT NULL,
    consumed INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    step_id INTEGER,                 -- for one step rather than the next
    node_id TEXT NOT NULL DEFAULT '' -- for one block of the workflow rather than the next (a check-in's reply_to)
);
-- Unused since modes (modes.py): the stage blocks' texts as the Architect changed them in Settings → Blocks, kept for
-- `python -m golem.modes export` to turn into a prompt set.
CREATE TABLE IF NOT EXISTS stage_texts (
    stage TEXT NOT NULL,
    part TEXT NOT NULL,              -- base, plan, <setting>.<option> or care.<level>
    text TEXT NOT NULL,
    seeded TEXT NOT NULL DEFAULT '', -- the digest of golem's text it came from
    edited INTEGER NOT NULL DEFAULT 0,
    upstream TEXT NOT NULL DEFAULT '',  -- golem's newer text's digest, once the Architect has changed theirs
    sig TEXT NOT NULL DEFAULT '',    -- golem's signature: changed outside the web app, golem's text is used
    updated_at TEXT NOT NULL,
    PRIMARY KEY (stage, part)
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    phase TEXT NOT NULL,
    model TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    outcome TEXT,
    session_id TEXT,
    num_turns INTEGER,
    cost_usd REAL,
    input_tokens INTEGER,
    output_tokens INTEGER,
    log_path TEXT
);
-- A job's steps, in order: each a visit to a block of its workflow (engine.py), written as the
-- job gets there, and the output it left by. Loops come back to a block: its visits count up.
CREATE TABLE IF NOT EXISTS steps (
    id INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    position INTEGER NOT NULL,
    kind TEXT NOT NULL,              -- agent, script, or one of golem's own (engine.CODE, checkin, choose, counter, condition, alert)
    name TEXT NOT NULL,
    max_turns INTEGER,
    optional INTEGER NOT NULL DEFAULT 0,  -- the Architect may skip it
    state TEXT NOT NULL DEFAULT 'pending',
    summary TEXT,                    -- what it did, or what it's waiting for
    problem TEXT,                    -- a fix step's: what to fix
    error TEXT,                      -- why the last attempt failed
    links TEXT NOT NULL DEFAULT '{}',  -- JSON {label: url}: the PR, commit, CI run, site
    started_at TEXT,
    ended_at TEXT,
    model TEXT,                      -- the Architect's choice for this step, over the defaults
    effort TEXT,
    options TEXT NOT NULL DEFAULT '[]', -- JSON: an options step's options (options.py)
    design TEXT NOT NULL DEFAULT '{}',  -- JSON: a design round's doc, pages, questions and pick (options.Design)
    turn TEXT NOT NULL DEFAULT '',      -- the turn it takes on its project: build | ship | none; '' from before (turns.py)
    node_id TEXT NOT NULL DEFAULT '',   -- the block of the job's workflow it's a visit to (engine.py); '' from before
    port TEXT NOT NULL DEFAULT '',      -- the output it left by, once it's done
    visit INTEGER NOT NULL DEFAULT 0,   -- which visit to its block it is: 1, 2… (loops come back)
    head TEXT NOT NULL DEFAULT '',      -- the job's branch's commit once it was done, for what came since (about.py)
    item TEXT NOT NULL DEFAULT '{}',    -- unused: a checklist item's (checklist mode, gone), kept with the jobs that had them
    lines INTEGER                       -- lines its commits changed (added and taken out), once it was done; NULL if not known
);
-- Each job's states over time (queued, running, waiting, parked, done…), from when each began: how long
-- it waited for a worker, on the Architect, or for a retry (timeline.py). Written by every change of state.
CREATE TABLE IF NOT EXISTS job_states (
    job_id INTEGER NOT NULL REFERENCES jobs(id),
    state TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS job_states_by_job ON job_states (job_id, at);
-- What the projects page shows for a live project (cards.py).
CREATE TABLE IF NOT EXISTS cards (
    slug TEXT PRIMARY KEY,
    tagline TEXT NOT NULL,
    description TEXT NOT NULL,
    kind TEXT NOT NULL,              -- game | app | tool | site: says what its button does
    image TEXT,                      -- screenshot file name in <state>/cards, once one's taken
    updated_at TEXT NOT NULL
);
-- Everything the Architect and golem say to each other (talk.py).
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY,
    channel TEXT NOT NULL,           -- a project's slug, or inbox | status
    who TEXT NOT NULL,               -- architect | golem
    text TEXT NOT NULL,
    image TEXT,                      -- a picture's URL in the web app
    notify INTEGER NOT NULL DEFAULT 0,  -- golem wanted the Architect's attention: a question, a check-in, done
    at TEXT NOT NULL,
    job_id INTEGER,                  -- the job it's about: its activity (none for golem-wide news, or from before)
    step_id INTEGER                  -- and the step, if one: where a notification opens
);
CREATE INDEX IF NOT EXISTS messages_by_channel ON messages (channel, id);
-- The Architect's devices that get push notifications (push.py): each browser's Web Push subscription.
CREATE TABLE IF NOT EXISTS subscriptions (
    endpoint TEXT PRIMARY KEY,
    keys TEXT NOT NULL,              -- JSON {p256dh, auth}
    label TEXT NOT NULL DEFAULT '',  -- which device, from its browser
    created_at TEXT NOT NULL
);
-- Unused since modes (modes.py): each kind of agent step's model and effort as Settings had them, kept for
-- `python -m golem.modes export` to turn into a model config. The name '*' is every other kind.
CREATE TABLE IF NOT EXISTS defaults (
    name TEXT PRIMARY KEY,
    model TEXT NOT NULL DEFAULT '',
    effort TEXT NOT NULL DEFAULT ''
);
-- Improvements golem proposed for a project while it had nothing else to do (proposals.py),
-- and what the Architect made of them. An accepted one becomes a change job.
CREATE TABLE IF NOT EXISTS proposals (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL REFERENCES projects(slug),
    job_id INTEGER NOT NULL REFERENCES jobs(id),  -- the proposals job that made it
    lens TEXT NOT NULL,              -- the kind of improvement it was looking for (proposals.LENSES)
    title TEXT NOT NULL,
    body TEXT NOT NULL,              -- the whole of it as plain text: what, why, how big, how to build it
    card TEXT NOT NULL DEFAULT '{}', -- JSON: its fields for the card the Architect decides from (proposals.collect); {} before cards
    state TEXT NOT NULL DEFAULT 'open',  -- open | accepted | rejected | dismissed (off the Architect's list with no feedback: workers never see it)
    reason TEXT NOT NULL DEFAULT '', -- the Architect's why, if they gave one
    built_by INTEGER,                -- the change job an accepted one became, once it's queued
    created_at TEXT NOT NULL,
    decided_at TEXT,
    issue INTEGER,                   -- its GitHub issue: a record, never read back
    priority TEXT NOT NULL DEFAULT '', -- a fix to golem (triage.py): critical | major | minor; '' for a project's
    stage TEXT NOT NULL DEFAULT '',  -- a fix to golem the Architect took: '' (its prompt given) | merged (on main) | fixed (running)
    fix_commit TEXT NOT NULL DEFAULT '', -- the commit on main that names it (its Golem-Fix trailer)
    fixed_at TEXT                    -- when golem was first seen running it, or the Architect marked it fixed
);
-- What the Architect has said about a project's proposals (or, slug golem, golem's fixes to
-- itself), condensed (digest.py): it stands in for their decisions up to `upto` in the prompts.
CREATE TABLE IF NOT EXISTS digests (
    slug TEXT PRIMARY KEY,
    brief TEXT NOT NULL,
    upto TEXT NOT NULL,              -- the decided_at of the latest decision it folds in
    updated_at TEXT NOT NULL
);
-- What golem has seen of each memory (memory.py), kept here so nothing a run does is a commit.
-- Whose: slug and tier, a project's own (tier project) or golem's for every project (tier golem,
-- slug golem; a project in a vacuum's golem tier is its own slug's).
CREATE TABLE IF NOT EXISTS memory_signals (
    slug TEXT NOT NULL,
    tier TEXT NOT NULL,              -- project | golem
    name TEXT NOT NULL,
    shown INTEGER NOT NULL DEFAULT 0,    -- steps whose prompt listed it (the index)
    opened INTEGER NOT NULL DEFAULT 0,   -- runs that read it: golem memory show or for, or its file
    touched INTEGER NOT NULL DEFAULT 0,  -- changes merged that changed what it's about (its paths)
    flagged INTEGER NOT NULL DEFAULT 0,  -- times a worker said it was wrong or misled it
    first_seen TEXT NOT NULL,
    last_shown TEXT,
    last_opened TEXT,
    last_touched TEXT,
    last_flagged TEXT,
    PRIMARY KEY (slug, tier, name)
);
-- What each job did with memories, a row each time, for its pages (memory_signals has the totals):
-- each listed in a step's prompt, opened by a run (and how), written, edited or deleted by one, or
-- about what the change merged changed. Flags are in memory_flags, with their job and step.
CREATE TABLE IF NOT EXISTS memory_events (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL,              -- whose memory: the project's, or golem's (as memory_signals)
    tier TEXT NOT NULL,
    name TEXT NOT NULL,
    what TEXT NOT NULL,              -- shown | opened | touched | wrote | edited | deleted
    how TEXT NOT NULL DEFAULT '',    -- opened: golem memory show, for <paths>, or its file read
    job_id INTEGER NOT NULL,
    step_id INTEGER,
    run_id INTEGER,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS memory_events_by_job ON memory_events (job_id, id);
-- A worker's word that a memory was wrong or misled it (golem memory flag), for upkeep to weigh.
CREATE TABLE IF NOT EXISTS memory_flags (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL,
    tier TEXT NOT NULL,
    name TEXT NOT NULL,
    why TEXT NOT NULL,
    job_id INTEGER,
    step_id INTEGER,
    run_id INTEGER,
    state TEXT NOT NULL DEFAULT 'new',   -- new | seen (upkeep has weighed it)
    created_at TEXT NOT NULL
);
-- Memories retired, with why: golem memory show says so for one asked after, and search lists
-- them so a lesson retired isn't written again. Putting one back takes its file from git's history.
CREATE TABLE IF NOT EXISTS memory_tombstones (
    slug TEXT NOT NULL,
    tier TEXT NOT NULL,
    name TEXT NOT NULL,
    summary TEXT NOT NULL,
    why TEXT NOT NULL,
    job_id INTEGER,                  -- the upkeep (or change) that retired it
    retired_at TEXT NOT NULL,
    restore INTEGER NOT NULL DEFAULT 0,  -- 1: the Architect asked for it back (Put back): upkeep's next run does it
    PRIMARY KEY (slug, tier, name)
);
-- Each run of golem's upkeep of a project's memories (upkeep.py): what its code pass found, what
-- it did about each and why, and its commit on main. Its report on the Memory tab.
CREATE TABLE IF NOT EXISTS memory_upkeeps (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL,
    why TEXT NOT NULL,               -- nightly | asked (Run now)
    state TEXT NOT NULL,             -- asked | running | quiet | done | failed
    job_id INTEGER,                  -- its hidden job, when there was something to judge or put back
    findings TEXT NOT NULL DEFAULT '[]',  -- JSON: what its code pass found (memory.checkup)
    actions TEXT NOT NULL DEFAULT '[]',   -- JSON: what it did, each with why
    notes TEXT NOT NULL DEFAULT '',  -- what went wrong, or what it left alone
    sha TEXT NOT NULL DEFAULT '',    -- its commit on main
    golem TEXT NOT NULL DEFAULT '',  -- the commit of golem it ran on: a change since is worth a look at memories about golem's tools
    created_at TEXT NOT NULL,
    ended_at TEXT
);
-- Changes on one project that ship together (shipments.py): one job's ship steps carry them all.
CREATE TABLE IF NOT EXISTS shipments (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL,
    carrier INTEGER NOT NULL,        -- the job whose ship steps ship them all
    jobs TEXT NOT NULL,              -- JSON [[job id, step id]…], the carrier first: each job and the step its run of ship steps began at
    state TEXT NOT NULL DEFAULT 'shipping',  -- shipping | shipped | dropped (the carrier stopped before it shipped)
    created_at TEXT NOT NULL,
    ended_at TEXT
);
-- Requests run two ways (trials.py): each of its arms is a job, the same request in a mode of its
-- own, on a branch of its own, until the Architect picks one to ship.
CREATE TABLE IF NOT EXISTS trials (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL,
    request TEXT NOT NULL,           -- the Architect's words, as each arm was asked
    title TEXT NOT NULL DEFAULT '',
    base TEXT NOT NULL DEFAULT '',   -- the commit of main both arms start from, once the first has set up
    issue INTEGER,                   -- the issue both arms work on
    pick TEXT NOT NULL DEFAULT '',   -- a | b | neither once the Architect has decided; '' until then
    note TEXT NOT NULL DEFAULT '',   -- what the Architect said about it as they picked
    created_at TEXT NOT NULL,
    decided_at TEXT
);
-- Reports about golem itself (reports.py): workers' (`golem report`) and golem's own incidents,
-- for golem's triage to turn into proposals for golem. No foreign keys: they outlive their projects.
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,              -- agent | golem | architect (reports.SOURCES)
    kind TEXT NOT NULL,                -- reports.KINDS
    impact TEXT NOT NULL,              -- blocked | costly | minor: for an incident, the worst it's been
    summary TEXT NOT NULL,             -- one line
    detail TEXT NOT NULL DEFAULT '',
    fingerprint TEXT NOT NULL DEFAULT '',  -- what makes golem's incidents the same one; insights:<key> for one from Insights; '' for others
    count INTEGER NOT NULL DEFAULT 1,  -- how many times it's happened
    first_seen TEXT NOT NULL,
    last_seen TEXT NOT NULL,
    job_id INTEGER,                    -- where it happened (the latest time): job, step and run
    step_id INTEGER,
    run_id INTEGER,
    slug TEXT NOT NULL DEFAULT '',
    label TEXT NOT NULL DEFAULT '',    -- the step, as the Architect sees it
    model TEXT NOT NULL DEFAULT '',    -- the run's engine, for a worker's
    version TEXT NOT NULL DEFAULT '',  -- golem's commit then
    state TEXT NOT NULL DEFAULT 'new', -- new | triaged | accepted | dismissed (reports.STATES)
    proposal_id INTEGER,               -- the proposal for golem that cites it
    triage_job INTEGER,                -- the triage job that read it
    note TEXT NOT NULL DEFAULT '',     -- triage's word on it, for one it didn't make a proposal of
    came_back INTEGER,                 -- the fix to golem it came back after, within reports.WATCH_DAYS of golem running it
    baseline INTEGER NOT NULL DEFAULT 0 -- its count when it was last triaged or decided: to tell it's back (reports.BACK_AFTER)
);
CREATE INDEX IF NOT EXISTS reports_by_state ON reports (state, id);
CREATE INDEX IF NOT EXISTS reports_by_fingerprint ON reports (fingerprint);
-- Keys the Architect's own agent sessions use golem with, through its MCP server (agents.py, mcp.py).
-- Only each key's hash is kept: workers run as golem's user and can read this database.
CREATE TABLE IF NOT EXISTS agent_keys (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,                -- what the Architect called it ("Laptop")
    level TEXT NOT NULL,               -- read | held | full (agents.LEVELS)
    hash TEXT NOT NULL UNIQUE,         -- the key's SHA-256
    hint TEXT NOT NULL,                -- its last four characters, to tell it apart
    created_at TEXT NOT NULL,
    used_at TEXT                       -- when an agent last used it
);
"""

# Columns added after the first release, added to older databases on open.
ERRORS_SINCE = "run_errors_since"  # kv: when runs started keeping their error (runs.error), so memory kills are counted from then
MIGRATIONS = {
    "projects": {
        "model": "TEXT NOT NULL DEFAULT 'opus'",
        "effort": "TEXT NOT NULL DEFAULT 'high'",
        "tag": "TEXT NOT NULL DEFAULT ''",
        "proposals": "TEXT NOT NULL DEFAULT 'off'",
        "proposals_max": "INTEGER NOT NULL DEFAULT 5",
        "proposals_off": "TEXT NOT NULL DEFAULT ''",
        "parallel_jobs": "INTEGER NOT NULL DEFAULT 1",
        "vacuum": "INTEGER NOT NULL DEFAULT 0",
        "proposals_mode": "TEXT NOT NULL DEFAULT ''",
        "widget": "INTEGER NOT NULL DEFAULT 1",
        "yolo": "INTEGER NOT NULL DEFAULT 0",
        "upkeep": "TEXT NOT NULL DEFAULT 'nightly'",
        # Projects from before kits are kit-less: built the way golem picked per project then.
        "kit": "TEXT NOT NULL DEFAULT 'none'",
        "kit_version": "TEXT NOT NULL DEFAULT ''",
    },
    "memory_tombstones": {"restore": "INTEGER NOT NULL DEFAULT 0"},
    # Jobs from before trees have 0 and finish in the project's checkout, where their work is.
    "jobs": {
        "title": "TEXT NOT NULL DEFAULT ''",
        "worktree": "INTEGER NOT NULL DEFAULT 0",
        "start": "TEXT NOT NULL DEFAULT 'change'",
        "workflow": "TEXT NOT NULL DEFAULT ''",
        "mode": "TEXT NOT NULL DEFAULT ''",
        "graph": "TEXT NOT NULL DEFAULT ''",
        "graph_hash": "TEXT NOT NULL DEFAULT ''",
        "vars": "TEXT NOT NULL DEFAULT '{}'",
        "trial": "INTEGER",
        "arm": "TEXT NOT NULL DEFAULT ''",
        "release": "TEXT NOT NULL DEFAULT ''",
        "staged": "TEXT NOT NULL DEFAULT ''",
        "seen": "TEXT NOT NULL DEFAULT ''",
        "pointed": "TEXT NOT NULL DEFAULT ''",
        "files": "TEXT NOT NULL DEFAULT ''",
        "kit": "TEXT NOT NULL DEFAULT ''",
        "kit_version": "TEXT NOT NULL DEFAULT ''",
        "asked_by": "TEXT NOT NULL DEFAULT ''",
        "held": "INTEGER NOT NULL DEFAULT 0",
    },
    "proposals": {
        "issue": "INTEGER",
        "card": "TEXT NOT NULL DEFAULT '{}'",
        "priority": "TEXT NOT NULL DEFAULT ''",
        "stage": "TEXT NOT NULL DEFAULT ''",
        "fix_commit": "TEXT NOT NULL DEFAULT ''",
        "fixed_at": "TEXT",
    },
    "runs": {
        "step_id": "INTEGER",
        "glance": "TEXT NOT NULL DEFAULT ''",  # where its time went (glance.py), once it ended
        "cost_estimated": "INTEGER NOT NULL DEFAULT 0",  # cost_usd worked out from its log at API prices (pricing.py), not said by the harness
        "error": "TEXT NOT NULL DEFAULT ''",  # why it failed, as the harness said (harness.OOM for a memory kill); kept since 2026-12-16
    },
    "steps": {
        "optional": "INTEGER NOT NULL DEFAULT 0",
        "model": "TEXT",
        "effort": "TEXT",
        "options": "TEXT NOT NULL DEFAULT '[]'",
        "design": "TEXT NOT NULL DEFAULT '{}'",
        "turn": "TEXT NOT NULL DEFAULT ''",
        "node_id": "TEXT NOT NULL DEFAULT ''",
        "port": "TEXT NOT NULL DEFAULT ''",
        "visit": "INTEGER NOT NULL DEFAULT 0",
        "head": "TEXT NOT NULL DEFAULT ''",
        "item": "TEXT NOT NULL DEFAULT '{}'",  # unused (checklist mode, gone): kept with the jobs that had them
        "lines": "INTEGER",
    },
    "messages": {"job_id": "INTEGER", "step_id": "INTEGER"},
    "reports": {"came_back": "INTEGER", "baseline": "INTEGER NOT NULL DEFAULT 0"},
    "notes": {"step_id": "INTEGER", "node_id": "TEXT NOT NULL DEFAULT ''"},  # a note for one step (or block) rather than the next
}
# Columns golem no longer uses, dropped from older databases on open.
DROPPED = {"messages": ("via",), "cards": ("tags",)}
GAME = "Game"  # the one tag golem starts with
TAG_COLOR = 7

# Jobs in these states hold or want the worker slot, or wait on the Architect; anything else is finished.
ACTIVE = ("queued", "running", "waiting", "parked")
FINISHED = ("done", "failed", "killed")
# Steps in these states are still to do: the first of them is the job's current step.
OPEN = ("pending", "running", "waiting")
# The rest: done, skipped, failed (it left by its fail output, or an agent was blocked), and
# stopped (it was under way when its job was stopped or given up on: it never finished).
# Which steps a job stopped leaves stopped: under way, waiting on the Architect, or failed and
# waiting to be tried again or for a hint (pending again, with its error).
UNFINISHED_STEP = "(state IN ('running', 'waiting') OR (state = 'pending' AND error IS NOT NULL))"
# Where a job comes from, which says what it may do: a new project from the inbox, a change to
# one from its conversation, a question about one (look), golem's own look for improvements
# (propose), taking on a repo golem didn't make (adopt). `sub` is for workflows used only inside
# others, never a job's own.
STARTS = ("new", "change", "look", "propose", "adopt")
# golem's triage of the reports about itself (triage.py): a job's start too, but none of a
# workflow's, so no workflow can start one or be one.
TRIAGE = "triage"
# A report the Architect asked for on a step that was stopped or failed (stepreport.py): the same.
REPORT = "report"
# A rewrite of what the Architect has said about golem's proposals, condensed (digest.py): the same.
DIGEST = "digest"
# golem's upkeep of a project's memories (upkeep.py): the same. It pushes memory commits to main
# itself, golem's code and not the job, only with nothing under way on the project.
UPKEEP = "upkeep"
# Jobs that only look: nothing is committed, pushed or deployed, so they can run between the
# steps of a project's change.
LOOKS = ("look", "propose", TRIAGE, REPORT, DIGEST, UPKEEP)
UPKEEPS = ("off", "manual", "nightly")  # when golem's upkeep keeps a project's memories true
EVERY = ("off", "hourly", "daily", "weekly")  # how often a project gets proposals
# golem's own project, hidden from every list of projects (its slug is reserved: intake.RESERVED):
# where its jobs about itself belong, its triage of reports about golem (triage.py).
INTERNAL = "golem"
MEMORY_TABLES = ("memory_signals", "memory_flags", "memory_tombstones", "memory_events", "memory_upkeeps")  # all keyed by slug (memory.py)
MEMORY_SEEN = ("shown", "opened", "touched")  # what golem counts of a memory, besides flags
MEMORY_CHANGED = ("wrote", "edited", "deleted")  # what a run did to a memory's file
MODELS = ("fable", "opus", "sonnet", "haiku")
MAX_WORKERS = 8  # steps that can run at once, across projects (the workers setting, kv `workers`)
# A job that isn't a trial's arm, or is the arm the Architect picked: one whose work goes to main (trials.py).
# A change whose work only goes near main once the Architect says so: a trial's arm they haven't picked,
# and a staged change waiting on them (its preview up) or dropped. Nothing waits for one (change_jobs).
ON_MAIN = (
    " AND (trial IS NULL OR EXISTS (SELECT 1 FROM trials WHERE trials.id = jobs.trial AND trials.pick = jobs.arm))"
    " AND staged NOT IN ('staged', 'drop')"
)
CHANGES_AT_ONCE = (1, 2, 3, 4)  # what a project's parallel_jobs can be
EFFORTS = ("low", "medium", "high", "xhigh", "max")


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def later(delta: timedelta) -> str:
    return (datetime.now(UTC) + delta).isoformat(timespec="seconds")


def _chunks(ids: list[int], size: int = 500) -> list[list[int]]:
    """Ids a few hundred at a time, for `IN (…)`."""
    return [ids[i : i + size] for i in range(0, len(ids), size)]


@dataclass
class Project:
    slug: str
    name: str
    summary: str
    mode: str
    model: str  # "" for each step's default (plan.engine)
    effort: str
    paused: bool
    created_at: str
    tag: str = ""  # a Tag's name, or "" for none
    proposals: str = "off"  # how often golem looks for improvements to propose (EVERY)
    proposals_max: int = 5  # proposals awaiting the Architect before golem stops making more
    # Kinds of proposal the Architect turned off, comma-separated (proposals.LENSES): every kind is on
    # until they turn it off, new ones too.
    proposals_off: str = ""
    # Changes that may be under way at once; they take turns at building and ship together (turns.py, shipments.py).
    parallel_jobs: int = 1
    # It runs as on a fresh golem: lessons of its own from nothing, and each job a Claude Code of its own
    # with nothing in it (Scheduler.lessons_path, worker_env).
    vacuum: bool = False
    proposals_mode: str = ""  # the mode its proposals jobs run in (proposals.start), "" for its default mode
    # Every page of it loads golem's widget (widget.py), and golem's lint checks that before each push (lint.py).
    # Off for a project with no pages (an API).
    widget: bool = True
    # Its changes go straight to the live site, not staged behind a preview for the Architect to promote (staged.py),
    # unless a request says to stage it.
    yolo: bool = False
    upkeep: str = "nightly"  # when golem's upkeep keeps its memories true (UPKEEPS, upkeep.py)
    # The kit it's built on (kits.py): "" until chosen (Auto: the plan step chooses), "none" for kit-less.
    # Set once, when its starter is laid down (Scheduler.do_starter), with the kit's version then.
    kit: str = ""
    kit_version: str = ""


@dataclass
class Proposal:
    """An improvement golem proposed for a project, and what the Architect made of it."""

    id: int
    slug: str
    job_id: int
    lens: str
    title: str
    body: str
    state: str  # open | accepted | rejected | dismissed (off the Architect's list with no feedback: workers never see it)
    reason: str
    built_by: int | None  # the change job building it, once accepted and queued
    created_at: str
    decided_at: str | None
    issue: int | None = None  # its GitHub issue, a record of it there: golem never reads it back
    card: str = "{}"  # JSON: its fields for the card the Architect decides from (proposals.collect); {} before cards
    priority: str = ""  # a fix to golem (triage.py): critical | major | minor; "" for a project's
    stage: str = ""  # a fix to golem the Architect took: "" (its prompt given) | merged (on main) | fixed (golem runs it)
    fix_commit: str = ""  # the commit on main that names it (its Golem-Fix trailer)
    fixed_at: str | None = None  # when golem was first seen running it, or the Architect marked it fixed


@dataclass
class Report:
    """Something that got in the way of golem's work, about golem itself (reports.py)."""

    id: int
    source: str  # agent | golem | architect
    kind: str
    impact: str
    summary: str
    detail: str
    fingerprint: str
    count: int
    first_seen: str
    last_seen: str
    job_id: int | None
    step_id: int | None
    run_id: int | None
    slug: str
    label: str
    model: str
    version: str
    state: str  # new | triaged | accepted | dismissed
    proposal_id: int | None
    triage_job: int | None
    note: str
    came_back: int | None = None  # the fix to golem it came back after (reports.WATCH_DAYS)
    baseline: int = 0  # its count when it was last triaged or decided (reports.BACK_AFTER)


# Where a report came from: what golem knows about a run or step, filled in by golem, never the worker.
REPORT_PLACE = ("job_id", "step_id", "run_id", "slug", "label", "model", "version")


@dataclass
class Trial:
    """A request run two ways on one project (trials.py): its arms are jobs, a and b."""

    id: int
    slug: str
    request: str
    title: str
    base: str  # the commit of main both arms start from; "" until the first has set up
    issue: int | None  # the issue both arms work on
    pick: str  # a | b | neither once the Architect has decided; "" until then
    note: str
    created_at: str
    decided_at: str | None = None


@dataclass
class Shipment:
    """Changes on one project shipping together (shipments.py): the carrier's ship steps ship them
    all, and the others' go by as done once it has."""

    id: int
    slug: str
    carrier: int  # the job whose ship steps ship them all
    jobs: dict[int, int]  # each job it ships, the carrier first: the step its run of ship steps began at
    state: str  # shipping | shipped | dropped
    created_at: str
    ended_at: str | None = None

    @property
    def riders(self) -> list[int]:
        """The jobs it ships besides the carrier, oldest first."""
        return [j for j in self.jobs if j != self.carrier]


@dataclass
class Tag:
    """A big-picture sort of project ("Game"); each project has one or none."""

    name: str
    color: int  # 1-8
    created_at: str = ""


@dataclass
class AgentKey:
    """A key an agent session uses golem with (agents.py): its name, what it may do, never the key."""

    id: int
    name: str
    level: str  # agents.LEVELS
    hash: str
    hint: str
    created_at: str
    used_at: str | None = None


@dataclass
class Card:
    slug: str
    tagline: str
    description: str
    kind: str
    image: str | None = None
    updated_at: str = ""


@dataclass
class Said:
    """One message in the conversation."""

    id: int
    channel: str
    who: str  # architect | golem
    text: str
    image: str | None
    notify: bool
    at: str
    job_id: int | None = None  # the job it's about, for its activity
    step_id: int | None = None


@dataclass
class Job:
    id: int
    slug: str
    kind: str
    request: str
    playbook: str
    phase: int
    state: str
    priority: int
    resume_session: str | None
    attempts: int
    retry_at: str | None
    issue: int | None
    created_at: str
    updated_at: str
    title: str = ""  # what it's about in a few words ("Quiz Mode"); plan.title has one for every job
    worktree: int = 0  # 1: it works in a git worktree of its own (Scheduler.tree); 0: in the project's checkout
    start: str = "change"  # where it came from (STARTS)
    workflow: str = ""  # the workflow it runs, by key; "" from before workflows
    mode: str = ""  # the mode it runs in (modes.py): asked for, or settled when it starts (Scheduler.pin)
    graph: str = ""  # JSON: its own flattened copy (engine.flatten), kept as its record; "" until it starts
    graph_hash: str = ""
    vars: str = "{}"  # JSON: counters, settings for blocks still to come, the loop guard (engine.blank_vars)
    trial: int | None = None  # the trial it's an arm of (trials.py), if any
    arm: str = ""  # which arm, a or b; "" for a job that isn't one
    release: str = ""  # how its request said to ship it: staged, or live (yolo); "" for its project's way (staged.chosen)
    # A staged change (staged.py), where it is: building (its preview to come), staged (its preview up, waiting on the
    # Architect), promote (promoted: shipping to the live site), drop (dropped). "" for a change that isn't staged.
    staged: str = ""
    seen: str = ""  # a staged change: its preview's commit the Architect last looked at in golem's widget
    pointed: str = ""  # JSON: asked from golem's widget, the page and what they pointed at on it (pointing.py)
    files: str = ""  # JSON: the files the Architect attached to its request (attachments.py)
    kit: str = ""  # the kit its project's code was on when it ran (kits.py); "" until it set up
    kit_version: str = ""  # that kit's version
    asked_by: str = ""  # the agent key that asked for it, by name (agents.py); "" for the Architect or golem
    held: int = 0  # 1: an agent asked for it and it waits on the Architect's OK before it starts (agents.held)


# A job's columns but those only its own page needs (its graph and vars, which can be large): for listing many.
LISTED = ", ".join(f.name for f in fields(Job) if f.name not in ("graph", "graph_hash", "vars"))


@dataclass
class Step:
    id: int  # 0 for steps a job will get but hasn't yet (see plan.planned)
    job_id: int
    position: int
    kind: str
    name: str
    max_turns: int | None = None
    optional: bool = False
    state: str = "pending"  # pending | running | waiting | done | skipped | failed
    summary: str | None = None
    problem: str | None = None
    error: str | None = None
    links: dict[str, str] = field(default_factory=dict)
    started_at: str | None = None
    ended_at: str | None = None
    model: str | None = None  # the Architect's choice for this step; None for the defaults
    effort: str | None = None
    options: list[dict] = field(default_factory=list)  # an options step's, as options.Option fields
    design: dict = field(default_factory=dict)  # a design step's round, as options.Design fields
    turn: str = ""  # the turn it takes on its project: build | ship | none; "" if not written down (plan.turn_of)
    node_id: str = ""  # the block of the job's workflow it's a visit to; "" from before workflows
    port: str = ""  # the output it left by, once done (engine.advance)
    visit: int = 0  # which visit to its block: loops come back
    head: str = ""  # the job's branch's commit once it was done ("" if it touches no tree, or from before)
    lines: int | None = None  # lines its commits changed, once it was done; None if not known (Scheduler.mark_head)


class Store:
    @classmethod
    def read_only(cls, path: Path | str) -> Store:
        """The database as it is, for reading only: no schema or migrations, so a golem of another
        version can go on using it meanwhile, its work undisturbed (compare.py)."""
        store = cls.__new__(cls)
        store.db = sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True, check_same_thread=False)
        store.db.row_factory = sqlite3.Row
        return store

    def __init__(self, path: Path | str):
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript(SCHEMA)
        for table, columns in MIGRATIONS.items():
            have = self._columns(table)
            for column, decl in columns.items():
                if column not in have:
                    self.db.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
                    if (table, column) == ("runs", "error"):  # Insights counts memory kills from here (insights.tests)
                        self.put(ERRORS_SINCE, now())
        self.db.execute("CREATE INDEX IF NOT EXISTS messages_by_job ON messages (job_id, id)")
        if self.get("tags") is None:
            # Cards used to carry a few tags each, written by the card's model. Only "Game" said
            # much, so it's the one tag to start with: on every project whose card was a game.
            self.db.execute("INSERT OR IGNORE INTO tags (name, color, created_at) VALUES (?, ?, ?)", (GAME, TAG_COLOR, now()))
            if "tags" in self._columns("cards"):
                self.db.execute(
                    "UPDATE projects SET tag = ? WHERE slug IN (SELECT slug FROM cards WHERE kind = 'game' OR tags LIKE ?)",
                    (GAME, f'%"{GAME}"%'),
                )
            self.put("tags", "1")
        for table, columns in DROPPED.items():
            for column in self._columns(table) & set(columns):
                self.db.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
        if self.get("report_baselines") is None:
            # Reports read before baselines (docs/ux R8) start from their count, so none comes back at once.
            self.db.execute("UPDATE reports SET baseline = count WHERE state != 'new'")
            self.put("report_baselines", "1")
        if self.get("job_starts") is None:
            # Jobs said what they were only by their kind and playbook.
            self.db.execute(
                "UPDATE jobs SET start = CASE WHEN kind IN ('new', 'adopt') THEN kind WHEN playbook = 'question' THEN 'look'"
                " WHEN playbook = 'proposals' THEN 'propose' ELSE 'change' END"
            )
            self.put("job_starts", "1")
        if self.get("project_modes") is None:
            # Modes became the Architect's to make (workflows): "standard" was every workflow's default tab.
            self.db.execute("UPDATE projects SET mode = '' WHERE mode = 'standard'")
            self.put("project_modes", "1")
        if self.get("project_engines") is None:
            # Projects used to always name a model and effort, opus and high unless the Architect said
            # otherwise. Those now come from each step's defaults, which start out the same.
            self.db.execute("UPDATE projects SET model = '' WHERE model = 'opus'")
            self.db.execute("UPDATE projects SET effort = '' WHERE effort = 'high'")
            self.put("project_engines", "1")
        if self.get("workflow_files") is None:
            # Workflows were kept here, for the Architect to edit; now golem reads its own from its files.
            self.db.execute("DROP TABLE IF EXISTS workflow_tabs")
            self.db.execute("DROP TABLE IF EXISTS workflows")
            for key in ("workflow_key", "modes_seeded", *(f"fallback_{s}" for s in STARTS)):
                self.db.execute("DELETE FROM kv WHERE key = ?", (key,))
            self.put("workflow_files", "1")
        if self.get("golems_modes") is None:
            # Modes were the Architect's to make, each a tab of a workflow; now they're golem's (plan.MODES),
            # and none of the old ones is among them.
            self.db.execute("DROP TABLE IF EXISTS modes")
            self.db.execute("UPDATE projects SET mode = ''")
            self.put("golems_modes", "1")
        if self.get("architect_messages") is None:
            # The person golem works for was named in its messages; they're the Architect now.
            self.db.execute("UPDATE messages SET who = 'architect' WHERE who = 'riggy'")
            self.put("architect_messages", "1")
        if self.get("stopped_steps") is None:
            # A job stopped (or given up on) left the step it was on running for good, so it looked
            # under way, its time counting up. Such steps are stopped, ending when the job did.
            ended = "COALESCE(ended_at, (SELECT updated_at FROM jobs WHERE jobs.id = steps.job_id))"
            self.db.execute(
                f"UPDATE steps SET state = 'stopped', ended_at = CASE WHEN started_at IS NULL THEN ended_at ELSE {ended} END"
                f" WHERE {UNFINISHED_STEP} AND job_id IN (SELECT id FROM jobs WHERE state IN ('killed', 'failed'))"
            )
            self.put("stopped_steps", "1")

    def _columns(self, table: str) -> set[str]:
        return {r["name"] for r in self.db.execute(f"PRAGMA table_info({table})")}

    # --- kv -------------------------------------------------------------------

    def get(self, key: str) -> str | None:
        row = self.db.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None

    def put(self, key: str, value: str) -> None:
        self.db.execute(
            "INSERT INTO kv (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    # --- projects -------------------------------------------------------------

    def add_project(
        self, slug: str, name: str, summary: str, mode: str = "", model: str = "", effort: str = "", kit: str = ""
    ) -> Project:
        """`kit`: the one the Architect picked, "" for Auto (the plan step chooses), "none" for kit-less.
        Always written: an older database's column defaults to "none", for the projects from before kits."""
        self.db.execute(
            "INSERT INTO projects (slug, name, summary, mode, model, effort, kit, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (slug, name, summary, mode, model, effort, kit, now()),
        )
        return self.project(slug)

    def project(self, slug: str) -> Project | None:
        row = self.db.execute("SELECT * FROM projects WHERE slug = ?", (slug,)).fetchone()
        return _project(row) if row else None

    def projects(self) -> list[Project]:
        """The Architect's projects, the latest first: not golem's own (INTERNAL)."""
        return [_project(r) for r in self.db.execute("SELECT * FROM projects WHERE slug != ? ORDER BY created_at DESC", (INTERNAL,))]

    def internal_project(self) -> Project:
        """golem's own project (INTERNAL), made the first time it's wanted: where golem's jobs about
        itself belong (its triage, triage.py), since every job, run and proposal has a project."""
        self.db.execute(
            "INSERT OR IGNORE INTO projects (slug, name, summary, model, effort, created_at) VALUES (?, ?, ?, '', '', ?)",
            (INTERNAL, "golem", "golem itself: its jobs about how golem works", now()),
        )
        return self.project(INTERNAL)

    def set_paused(self, slug: str, paused: bool) -> None:
        self.db.execute("UPDATE projects SET paused = ? WHERE slug = ?", (int(paused), slug))

    def update_project(self, slug: str, **fields: str | int) -> Project:
        assert set(fields) <= {"name", "mode", "model", "effort", "tag", "proposals", "proposals_max", "proposals_off", "parallel_jobs", "vacuum",
                               "proposals_mode", "widget", "yolo", "upkeep", "kit", "kit_version"}, fields  # fmt: skip
        columns = ", ".join(f"{name} = ?" for name in fields)
        self.db.execute(f"UPDATE projects SET {columns} WHERE slug = ?", (*fields.values(), slug))
        return self.project(slug)

    def move_project(self, old: str, new: str) -> Project:
        """Give a project a new slug, keeping its jobs."""
        with self.db:
            self.db.execute("BEGIN")
            self.db.execute(
                "INSERT INTO projects (slug, name, summary, mode, model, effort, paused, created_at, tag, proposals, proposals_max, proposals_off, parallel_jobs, vacuum, proposals_mode, widget, yolo, upkeep, kit, kit_version)"
                " SELECT ?, name, summary, mode, model, effort, paused, created_at, tag, proposals, proposals_max, proposals_off, parallel_jobs, vacuum, proposals_mode, widget, yolo, upkeep, kit, kit_version"
                " FROM projects WHERE slug = ?",
                (new, old),
            )
            self.db.execute("UPDATE jobs SET slug = ? WHERE slug = ?", (new, old))
            self.db.execute("UPDATE proposals SET slug = ? WHERE slug = ?", (new, old))
            self.db.execute("UPDATE digests SET slug = ? WHERE slug = ?", (new, old))
            for table in MEMORY_TABLES:
                self.db.execute(f"UPDATE {table} SET slug = ? WHERE slug = ?", (new, old))
            self.db.execute("UPDATE shipments SET slug = ? WHERE slug = ?", (new, old))
            self.db.execute("UPDATE trials SET slug = ? WHERE slug = ?", (new, old))
            self.db.execute("UPDATE cards SET slug = ? WHERE slug = ?", (new, old))
            self.db.execute("UPDATE messages SET channel = ? WHERE channel = ?", (new, old))
            self.db.execute("DELETE FROM projects WHERE slug = ?", (old,))
        return self.project(new)

    def delete_project(self, slug: str) -> list[int]:
        """Remove a project with its jobs, notes and runs. Returns the job ids (their logs go too)."""
        jobs = "SELECT id FROM jobs WHERE slug = ?"
        with self.db:
            self.db.execute("BEGIN")
            ids = [r["id"] for r in self.db.execute(jobs, (slug,))]
            self.db.execute(f"DELETE FROM notes WHERE job_id IN ({jobs})", (slug,))
            self.db.execute(f"DELETE FROM runs WHERE job_id IN ({jobs})", (slug,))
            self.db.execute(f"DELETE FROM steps WHERE job_id IN ({jobs})", (slug,))
            self.db.execute(f"DELETE FROM job_states WHERE job_id IN ({jobs})", (slug,))
            self.db.execute("DELETE FROM proposals WHERE slug = ?", (slug,))
            self.db.execute("DELETE FROM digests WHERE slug = ?", (slug,))
            for table in MEMORY_TABLES:
                self.db.execute(f"DELETE FROM {table} WHERE slug = ?", (slug,))
            self.db.execute(f"DELETE FROM memory_events WHERE job_id IN ({jobs})", (slug,))  # with golem's memories too
            self.db.execute("DELETE FROM shipments WHERE slug = ?", (slug,))
            self.db.execute("DELETE FROM trials WHERE slug = ?", (slug,))
            self.db.execute("DELETE FROM jobs WHERE slug = ?", (slug,))
            self.db.execute("DELETE FROM cards WHERE slug = ?", (slug,))
            self.db.execute("DELETE FROM messages WHERE channel = ?", (slug,))
            self.db.execute("DELETE FROM projects WHERE slug = ?", (slug,))
        return ids

    def import_jobs(self, jobs: list[tuple[Job, list[Step]]]) -> list[int]:
        """A project's past jobs as GitHub remembers them (history.py), finished, with their steps,
        under new numbers: the numbers in their issues were an earlier golem's. Returns the new ids."""
        ids = []
        with self.db:
            self.db.execute("BEGIN")
            for job, steps in jobs:
                row = {k: v for k, v in asdict(job).items() if k != "id"}
                cur = self.db.execute(f"INSERT INTO jobs ({', '.join(row)}) VALUES ({', '.join('?' * len(row))})", tuple(row.values()))
                ids.append(cur.lastrowid)
                self.db.executemany(
                    "INSERT INTO steps (job_id, position, kind, name, state, summary, links) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    [(cur.lastrowid, i, s.kind, s.name, s.state, s.summary, json.dumps(s.links)) for i, s in enumerate(steps, start=1)],
                )
        return ids

    def live_projects(self) -> list[tuple[Project, str]]:
        """Projects with a site: deployed by a step, or with a finished job (from before steps
        were tracked). With when they last went live, latest first."""
        rows = self.db.execute(
            "SELECT projects.*, MAX(COALESCE(steps.ended_at, jobs.updated_at)) AS live_at FROM projects"
            " JOIN jobs USING (slug) LEFT JOIN steps ON steps.job_id = jobs.id AND steps.kind = 'deploy' AND steps.state = 'done'"
            " WHERE (steps.id IS NOT NULL OR jobs.state = 'done') AND projects.slug != ? GROUP BY projects.slug ORDER BY live_at DESC",
            (INTERNAL,),
        )
        found = []
        for r in rows:
            data = dict(r)
            live_at = data.pop("live_at")
            found.append((_project(data), live_at))
        return found

    # --- agent keys -----------------------------------------------------------

    def add_agent_key(self, name: str, level: str, hash: str, hint: str) -> AgentKey:
        cur = self.db.execute(
            "INSERT INTO agent_keys (name, level, hash, hint, created_at) VALUES (?, ?, ?, ?, ?)", (name, level, hash, hint, now())
        )
        return self.agent_key(cur.lastrowid)

    def agent_key(self, key_id: int) -> AgentKey | None:
        row = self.db.execute("SELECT * FROM agent_keys WHERE id = ?", (key_id,)).fetchone()
        return AgentKey(**row) if row else None

    def agent_key_by_hash(self, hash: str) -> AgentKey | None:
        row = self.db.execute("SELECT * FROM agent_keys WHERE hash = ?", (hash,)).fetchone()
        return AgentKey(**row) if row else None

    def agent_keys(self) -> list[AgentKey]:
        """Every key, the oldest first."""
        return [AgentKey(**r) for r in self.db.execute("SELECT * FROM agent_keys ORDER BY id")]

    def update_agent_key(self, key_id: int, **fields) -> None:
        columns = ", ".join(f"{name} = ?" for name in fields)
        self.db.execute(f"UPDATE agent_keys SET {columns} WHERE id = ?", (*fields.values(), key_id))

    def delete_agent_key(self, key_id: int) -> None:
        self.db.execute("DELETE FROM agent_keys WHERE id = ?", (key_id,))

    # --- tags -----------------------------------------------------------------

    def tags(self) -> list[Tag]:
        """Oldest first, so "Game" leads."""
        return [Tag(**r) for r in self.db.execute("SELECT * FROM tags ORDER BY rowid")]

    def tag(self, name: str) -> Tag | None:
        """By name, any case."""
        row = self.db.execute("SELECT * FROM tags WHERE name = ? COLLATE NOCASE", (name,)).fetchone()
        return Tag(**row) if row else None

    def add_tag(self, name: str, color: int = 0) -> Tag:
        """A new tag, in `color` or the first color no tag has yet."""
        if not color:
            used = {t.color for t in self.tags()}
            color = next((c for c in range(1, 9) if c not in used), len(used) % 8 + 1)
        self.db.execute("INSERT INTO tags (name, color, created_at) VALUES (?, ?, ?)", (name, color, now()))
        return self.tag(name)

    def update_tag(self, name: str, new_name: str | None = None, color: int | None = None) -> Tag:
        """Rename a tag (its projects keep it) or give it a new color."""
        with self.db:
            self.db.execute("BEGIN")
            if color is not None:
                self.db.execute("UPDATE tags SET color = ? WHERE name = ?", (color, name))
            if new_name is not None and new_name != name:
                self.db.execute("UPDATE tags SET name = ? WHERE name = ?", (new_name, name))
                self.db.execute("UPDATE projects SET tag = ? WHERE tag = ?", (new_name, name))
        return self.tag(new_name or name)

    def delete_tag(self, name: str) -> None:
        """The tag goes, and its projects have none."""
        with self.db:
            self.db.execute("BEGIN")
            self.db.execute("UPDATE projects SET tag = '' WHERE tag = ?", (name,))
            self.db.execute("DELETE FROM tags WHERE name = ?", (name,))

    def tag_counts(self) -> dict[str, int]:
        """{tag: how many projects have it}."""
        return {r["tag"]: r["n"] for r in self.db.execute("SELECT tag, COUNT(*) AS n FROM projects WHERE tag != '' GROUP BY tag")}

    # --- cards ----------------------------------------------------------------

    def card(self, slug: str) -> Card | None:
        row = self.db.execute("SELECT slug, tagline, description, kind, image, updated_at FROM cards WHERE slug = ?", (slug,)).fetchone()
        return Card(**row) if row else None

    def put_card(self, card: Card) -> Card:
        self.db.execute(
            "INSERT OR REPLACE INTO cards (slug, tagline, description, kind, image, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (card.slug, card.tagline, card.description, card.kind, card.image, now()),
        )
        return self.card(card.slug)

    # --- the conversation -----------------------------------------------------

    def add_message(
        self, channel: str, who: str, text: str, image: str | None = None, notify: bool = False,
        job_id: int | None = None, step_id: int | None = None,
    ) -> Said:  # fmt: skip
        cur = self.db.execute(
            "INSERT INTO messages (channel, who, text, image, notify, at, job_id, step_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (channel, who, text, image, int(notify), now(), job_id, step_id),
        )
        return self.messages(channel, after=cur.lastrowid - 1, limit=1)[0]

    def job_messages(self, job_id: int, limit: int = 200) -> list[Said]:
        """A job's activity: what golem and the Architect said about it, oldest first (its latest `limit`)."""
        rows = self.db.execute("SELECT * FROM messages WHERE job_id = ? ORDER BY id DESC LIMIT ?", (job_id, limit)).fetchall()[::-1]
        return [Said(**{**dict(r), "notify": bool(r["notify"])}) for r in rows]

    def messages(self, channel: str, limit: int = 200, after: int = 0) -> list[Said]:
        """A channel's latest messages (or the first after id `after`), oldest first."""
        if after:
            rows = self.db.execute(
                "SELECT * FROM messages WHERE channel = ? AND id > ? ORDER BY id LIMIT ?", (channel, after, limit)
            ).fetchall()
        else:
            rows = self.db.execute(
                "SELECT * FROM messages WHERE channel = ? ORDER BY id DESC LIMIT ?", (channel, limit)
            ).fetchall()[::-1]
        return [Said(**{**dict(r), "notify": bool(r["notify"])}) for r in rows]

    # --- push subscriptions ---------------------------------------------------

    def add_subscription(self, endpoint: str, keys: dict[str, str], label: str = "") -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO subscriptions (endpoint, keys, label, created_at) VALUES (?, ?, ?, ?)",
            (endpoint, json.dumps(keys), label, now()),
        )

    def subscriptions(self) -> list[dict]:
        """In the form pywebpush takes: {endpoint, keys: {p256dh, auth}}, with the device's label."""
        rows = self.db.execute("SELECT * FROM subscriptions ORDER BY created_at")
        return [{"endpoint": r["endpoint"], "keys": json.loads(r["keys"]), "label": r["label"]} for r in rows]

    def forget_subscription(self, endpoint: str) -> None:
        self.db.execute("DELETE FROM subscriptions WHERE endpoint = ?", (endpoint,))

    # --- jobs -----------------------------------------------------------------

    def add_job(
        self, slug: str, kind: str, request: str, playbook: str, priority: int = 0, title: str = "", start: str = "", release: str = ""
    ) -> Job:
        """A new job, which works in a tree of its own (Job.worktree)."""
        start = start or start_of(kind, playbook)
        assert start in (*STARTS, TRIAGE, REPORT, DIGEST, UPKEEP), start
        assert release in ("", "staged", "live"), release
        cur = self.db.execute(
            "INSERT INTO jobs (slug, kind, request, playbook, priority, created_at, updated_at, title, worktree, start, release)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)",
            (slug, kind, request, playbook, priority, now(), now(), title, start, release),
        )
        self._log_states([cur.lastrowid], "queued")
        return self.job(cur.lastrowid)

    def job(self, job_id: int) -> Job | None:
        row = self.db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return Job(**row) if row else None

    def update_job(self, job_id: int, **fields) -> Job:
        """Change a job. Its copy of its workflow stays with it once it's over: its record of how it went."""
        if isinstance(fields.get("vars"), dict):
            fields["vars"] = json.dumps(fields["vars"])
        fields["updated_at"] = now()
        if "state" in fields:
            self._log_states([job_id], fields["state"])
        columns = ", ".join(f"{name} = ?" for name in fields)
        self.db.execute(f"UPDATE jobs SET {columns} WHERE id = ?", (*fields.values(), job_id))
        return self.job(job_id)

    def _log_states(self, job_ids: list[int], state: str) -> None:
        """Each job's new state, from now (job_states), unless it's in it already."""
        at = now()
        for job_id in job_ids:
            last = self.db.execute("SELECT state FROM job_states WHERE job_id = ? ORDER BY at DESC, rowid DESC LIMIT 1", (job_id,)).fetchone()
            if last is None or last["state"] != state:
                self.db.execute("INSERT INTO job_states (job_id, state, at) VALUES (?, ?, ?)", (job_id, state, at))

    def job_states(self, job_ids: list[int]) -> dict[int, list[tuple[str, str]]]:
        """Each job's states over time, as (state, from when), oldest first."""
        found: dict[int, list[tuple[str, str]]] = {i: [] for i in job_ids}
        for chunk in _chunks(job_ids):
            rows = self.db.execute(
                f"SELECT job_id, state, at FROM job_states WHERE job_id IN ({', '.join('?' * len(chunk))}) ORDER BY at, rowid", chunk
            )
            for r in rows:
                found[r["job_id"]].append((r["state"], r["at"]))
        return found

    def change_jobs(self, slug: str, arms: bool = False) -> list[Job]:
        """The project's unfinished jobs that change it (not questions or proposals), oldest first.
        A trial's arms only change it once the Architect picks one (trials.py): until then they take no
        turns and nothing waits for them, so they're left out unless `arms`."""
        marks, looks = ", ".join("?" * len(ACTIVE)), ", ".join("?" * len(LOOKS))
        rows = self.db.execute(
            f"SELECT * FROM jobs WHERE slug = ? AND state IN ({marks}) AND start NOT IN ({looks}){'' if arms else ON_MAIN} ORDER BY id",
            (slug, *ACTIVE, *LOOKS),
        )
        return [Job(**r) for r in rows]

    def active_job(self, slug: str, questions: bool = True) -> Job | None:
        """The project's oldest unfinished job, if any. A question or a look for proposals can
        come in between its changes (`questions=False` leaves them out, and a trial's arms not yet
        picked: change_jobs); a project allows one change at a time unless it says more (turns.behind)."""
        marks = ", ".join("?" * len(ACTIVE))
        skip = "" if questions else f" AND start NOT IN ({', '.join('?' * len(LOOKS))}){ON_MAIN}"
        row = self.db.execute(
            f"SELECT * FROM jobs WHERE slug = ? AND state IN ({marks}){skip} ORDER BY id LIMIT 1",
            (slug, *ACTIVE, *(() if questions else LOOKS)),
        ).fetchone()
        return Job(**row) if row else None

    def jobs(self, states: tuple[str, ...] | None = None, limit: int = 50) -> list[Job]:
        if states:
            marks = ", ".join("?" * len(states))
            rows = self.db.execute(
                f"SELECT * FROM jobs WHERE state IN ({marks}) ORDER BY priority DESC, id LIMIT ?", (*states, limit)
            )
        else:  # the latest first, by when they began: a job brought back from GitHub has a new number but its old date
            rows = self.db.execute("SELECT * FROM jobs ORDER BY created_at DESC, id DESC LIMIT ?", (limit,))
        return [Job(**r) for r in rows]

    def project_jobs(self, slug: str, limit: int = 1000) -> list[Job]:
        """A project's jobs, the latest first (by when they began, as `jobs`)."""
        rows = self.db.execute("SELECT * FROM jobs WHERE slug = ? ORDER BY created_at DESC, id DESC LIMIT ?", (slug, limit))
        return [Job(**r) for r in rows]

    def job_list(self, slug: str) -> list[Job]:
        """Every one of a project's jobs, the latest first (as `jobs`), without their graphs and
        vars (LISTED): to list and search them all."""
        rows = self.db.execute(f"SELECT {LISTED} FROM jobs WHERE slug = ? ORDER BY created_at DESC, id DESC", (slug,))
        return [Job(**r) for r in rows]

    def project_job_count(self, slug: str) -> int:
        return self.db.execute("SELECT COUNT(*) FROM jobs WHERE slug = ?", (slug,)).fetchone()[0]

    def active_job_ids(self) -> set[int]:
        """Every unfinished job's id."""
        marks = ", ".join("?" * len(ACTIVE))
        return {r["id"] for r in self.db.execute(f"SELECT id FROM jobs WHERE state IN ({marks})", ACTIVE)}

    def ready_jobs(self, at: str | None = None, limit: int = 100) -> list[Job]:
        """Queued jobs whose project isn't paused, highest priority first; parked jobs come back
        once their time is up."""
        at = at or now()
        back = [r["id"] for r in self.db.execute("SELECT id FROM jobs WHERE state = 'parked' AND retry_at <= ?", (at,))]
        if back:
            self._log_states(back, "queued")
            self.db.execute("UPDATE jobs SET state = 'queued', retry_at = NULL WHERE state = 'parked' AND retry_at <= ?", (at,))
        rows = self.db.execute(
            "SELECT jobs.* FROM jobs JOIN projects USING (slug)"
            " WHERE jobs.state = 'queued' AND projects.paused = 0"
            " ORDER BY jobs.priority DESC, jobs.id LIMIT ?",
            (limit,),
        )
        return [Job(**r) for r in rows]

    def next_job(self, at: str | None = None) -> Job | None:
        """The first of the ready jobs."""
        return next(iter(self.ready_jobs(at, limit=1)), None)

    def requeue_interrupted(self) -> list[Job]:
        """After a restart, a job left `running` carries on from its current step."""
        jobs = self.jobs(("running",))
        self._log_states([r["id"] for r in self.db.execute("SELECT id FROM jobs WHERE state = 'running'")], "queued")
        self.db.execute("UPDATE jobs SET state = 'queued' WHERE state = 'running'")
        return jobs

    # --- notes ----------------------------------------------------------------

    def add_note(self, job_id: int, text: str, step_id: int | None = None, node_id: str = "") -> int:
        cur = self.db.execute(
            "INSERT INTO notes (job_id, text, created_at, step_id, node_id) VALUES (?, ?, ?, ?, ?)", (job_id, text, now(), step_id, node_id)
        )
        return cur.lastrowid

    def note(self, note_id: int) -> tuple[int, str, bool] | None:
        """A note's job, text and whether it's been passed on to a step."""
        row = self.db.execute("SELECT job_id, text, consumed FROM notes WHERE id = ?", (note_id,)).fetchone()
        return (row["job_id"], row["text"], bool(row["consumed"])) if row else None

    def drop_note(self, note_id: int) -> None:
        self.db.execute("DELETE FROM notes WHERE id = ?", (note_id,))

    def pending_notes(self, job_id: int, step_id: int | None = None, node_id: str = "") -> list[tuple[int, str]]:
        """Notes not yet passed on: those for whichever step is next, and those for `step_id` (or
        for its block of the job's workflow, `node_id`)."""
        rows = self.db.execute(
            "SELECT id, text FROM notes WHERE job_id = ? AND consumed = 0 AND (step_id IS NULL OR step_id = ?)"
            " AND (node_id = '' OR node_id = ?) ORDER BY id",
            (job_id, step_id, node_id or "\0"),
        )
        return [(r["id"], r["text"]) for r in rows]

    def node_notes(self, job_id: int, node_id: str) -> list[str]:
        rows = self.db.execute("SELECT text FROM notes WHERE job_id = ? AND node_id = ? ORDER BY id", (job_id, node_id))
        return [r["text"] for r in rows]

    def step_notes(self, step_id: int) -> list[str]:
        rows = self.db.execute("SELECT text FROM notes WHERE step_id = ? ORDER BY id", (step_id,))
        return [r["text"] for r in rows]

    def consume_notes(self, ids: list[int]) -> None:
        self.db.executemany("UPDATE notes SET consumed = 1 WHERE id = ?", [(i,) for i in ids])

    def aim_notes_at(self, job_id: int, ids: list[int], node_id: str) -> None:
        """Pass notes on to one block of the job's workflow rather than whichever step comes next:
        the others don't see them."""
        self.db.executemany("UPDATE notes SET node_id = ? WHERE id = ? AND job_id = ?", [(node_id, i, job_id) for i in ids])

    # --- steps ----------------------------------------------------------------

    def add_steps(self, job_id: int, steps: list[Step], after: int | None = None) -> None:
        """Append steps to the job, or insert them after the step at position `after`."""
        with self.db:
            self.db.execute("BEGIN")
            if after is None:
                row = self.db.execute("SELECT MAX(position) AS last FROM steps WHERE job_id = ?", (job_id,)).fetchone()
                after = row["last"] or 0
            else:
                self.db.execute(
                    "UPDATE steps SET position = position + ? WHERE job_id = ? AND position > ?", (len(steps), job_id, after)
                )
            for i, s in enumerate(steps, start=after + 1):
                self.db.execute(
                    "INSERT INTO steps (job_id, position, kind, name, max_turns, optional, state, summary, problem, links, turn,"
                    " node_id, port, visit, model, effort, started_at, ended_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (job_id, i, s.kind, s.name, s.max_turns, int(s.optional), s.state, s.summary, s.problem, json.dumps(s.links), s.turn,
                     s.node_id, s.port, s.visit, s.model, s.effort, s.started_at, s.ended_at),
                )

    def drop_steps_after(self, job_id: int, position: int) -> None:
        """Forget the steps after one (written by walking on from it, none started): undoing a skip."""
        self.db.execute("DELETE FROM steps WHERE job_id = ? AND position > ? AND started_at IS NULL", (job_id, position))

    def steps(self, job_id: int) -> list[Step]:
        rows = self.db.execute("SELECT * FROM steps WHERE job_id = ? ORDER BY position", (job_id,))
        return [_step(r) for r in rows]

    def step(self, step_id: int) -> Step | None:
        row = self.db.execute("SELECT * FROM steps WHERE id = ?", (step_id,)).fetchone()
        return _step(row) if row else None

    def update_step(self, step_id: int, **fields) -> Step:
        for name in ("links", "options", "design"):
            if name in fields:
                fields[name] = json.dumps(fields[name])
        columns = ", ".join(f"{name} = ?" for name in fields)
        self.db.execute(f"UPDATE steps SET {columns} WHERE id = ?", (*fields.values(), step_id))
        return self.step(step_id)

    def stop_steps(self, job_id: int) -> None:
        """The job's step under way, waiting on the Architect, or failed and waiting to be tried
        again (or for a hint) stopped with it: it never finished. One that had started ends now."""
        self.db.execute(
            f"UPDATE steps SET state = 'stopped', ended_at = CASE WHEN started_at IS NULL THEN ended_at ELSE COALESCE(ended_at, ?) END"
            f" WHERE job_id = ? AND {UNFINISHED_STEP}",
            (now(), job_id),
        )

    def resume_steps(self, job_id: int, error: str) -> list[Step]:
        """A stopped job's steps that stopped with it (stop_steps), open again: still to do, with
        `error` saying why they're starting over (prompts.step reads it as an earlier attempt)."""
        ids = [r["id"] for r in self.db.execute("SELECT id FROM steps WHERE job_id = ? AND state = 'stopped' ORDER BY position", (job_id,))]
        for step_id in ids:
            self.update_step(step_id, state="pending", error=error, started_at=None, ended_at=None)
        return [s for s in self.steps(job_id) if s.id in ids]

    def advance(self, job_id: int, close: int | None, closed: dict, rows: list[Step], vars: dict, **job: object) -> list[Step]:
        """A step's end and what comes after it, in one go: the step `close` updated with `closed`
        (its state, the output it left by…), `rows` added after the job's last step (blocks
        passed on the way, the next to do), the job's vars and any other `job` fields saved."""
        for name in ("links", "options", "design"):
            if name in closed:
                closed[name] = json.dumps(closed[name])
        with self.db:
            self.db.execute("BEGIN")
            if close is not None and closed:
                columns = ", ".join(f"{name} = ?" for name in closed)
                self.db.execute(f"UPDATE steps SET {columns} WHERE id = ?", (*closed.values(), close))
            last = self.db.execute("SELECT MAX(position) AS last FROM steps WHERE job_id = ?", (job_id,)).fetchone()["last"] or 0
            for i, s in enumerate(rows, start=last + 1):
                self.db.execute(
                    "INSERT INTO steps (job_id, position, kind, name, max_turns, optional, state, summary, problem, links, turn,"
                    " node_id, port, visit, model, effort, started_at, ended_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (job_id, i, s.kind, s.name, s.max_turns, int(s.optional), s.state, s.summary, s.problem, json.dumps(s.links),
                     s.turn, s.node_id, s.port, s.visit, s.model, s.effort, s.started_at, s.ended_at),
                )  # fmt: skip
            fields = {"vars": json.dumps(vars), **job, "updated_at": now()}
            if "state" in fields:
                self._log_states([job_id], str(fields["state"]))
            columns = ", ".join(f"{name} = ?" for name in fields)
            self.db.execute(f"UPDATE jobs SET {columns} WHERE id = ?", (*fields.values(), job_id))
        return self.steps(job_id)

    # --- shipments ------------------------------------------------------------

    def add_shipment(self, slug: str, carrier: int, jobs: dict[int, int]) -> Shipment:
        """Changes shipping together: `jobs` maps each (the carrier first) to the step its run of ship steps began at."""
        cur = self.db.execute(
            "INSERT INTO shipments (slug, carrier, jobs, created_at) VALUES (?, ?, ?, ?)",
            (slug, carrier, json.dumps([[j, s] for j, s in jobs.items()]), now()),
        )
        return self.shipment(cur.lastrowid)

    def shipment(self, shipment_id: int) -> Shipment | None:
        row = self.db.execute("SELECT * FROM shipments WHERE id = ?", (shipment_id,)).fetchone()
        return _shipment(row) if row else None

    def shipping(self, slug: str | None = None) -> list[Shipment]:
        """Shipments under way, oldest first: the project's (one at most: it holds the turn to ship), or every project's."""
        where, args = ("AND slug = ?", (slug,)) if slug else ("", ())
        rows = self.db.execute(f"SELECT * FROM shipments WHERE state = 'shipping' {where} ORDER BY id", args)
        return [_shipment(r) for r in rows]

    def shipments_of(self, job_id: int) -> list[Shipment]:
        """The shipments a job went out in, or is going out in, oldest first."""
        rows = self.db.execute(
            "SELECT DISTINCT shipments.* FROM shipments, json_each(shipments.jobs) WHERE json_extract(json_each.value, '$[0]') = ?"
            " ORDER BY shipments.id",
            (job_id,),
        )
        return [_shipment(r) for r in rows]

    # --- trials (trials.py) ----------------------------------------------------------

    def add_trial(self, slug: str, request: str, title: str = "") -> Trial:
        cur = self.db.execute("INSERT INTO trials (slug, request, title, created_at) VALUES (?, ?, ?, ?)", (slug, request, title, now()))
        return self.trial(cur.lastrowid)

    def trial(self, trial_id: int | None) -> Trial | None:
        row = self.db.execute("SELECT * FROM trials WHERE id = ?", (trial_id,)).fetchone() if trial_id else None
        return Trial(**row) if row else None

    def trials(self, slug: str = "", limit: int = 100, since: str = "") -> list[Trial]:
        """The latest trials first, started at or after `since`: a project's, or every project's."""
        where, args = ("AND slug = ?", (slug,)) if slug else ("", ())
        rows = self.db.execute(f"SELECT * FROM trials WHERE created_at >= ? {where} ORDER BY id DESC LIMIT ?", (since, *args, limit))
        return [Trial(**r) for r in rows]

    def update_trial(self, trial_id: int, **fields) -> Trial:
        columns = ", ".join(f"{name} = ?" for name in fields)
        self.db.execute(f"UPDATE trials SET {columns} WHERE id = ?", (*fields.values(), trial_id))
        return self.trial(trial_id)

    def arms(self, trial_id: int) -> list[Job]:
        """A trial's jobs, a then b."""
        return [Job(**r) for r in self.db.execute("SELECT * FROM jobs WHERE trial = ? ORDER BY arm, id", (trial_id,))]

    def off_main(self, job: Job) -> bool:
        """Whether the job's work stays on its own branch and PR for now, not merged or deployed: a trial's
        arm the Architect hasn't picked, or a staged change they haven't promoted (staged.py)."""
        return job.staged in ("building", "staged", "drop") or self.on_trial(job)

    def staged_jobs(self, slug: str) -> list[Job]:
        """The project's staged changes under way, oldest first: being built, waiting on the Architect, or promoted."""
        marks = ", ".join("?" * len(ACTIVE))
        rows = self.db.execute(
            f"SELECT * FROM jobs WHERE slug = ? AND state IN ({marks}) AND staged IN ('building', 'staged', 'promote') ORDER BY id", (slug, *ACTIVE)
        )
        return [Job(**r) for r in rows]

    def has_staged(self, slug: str) -> bool:
        """Whether any change on the project was ever staged: main can move under a change there while it's under way."""
        return self.db.execute("SELECT 1 FROM jobs WHERE slug = ? AND staged != '' LIMIT 1", (slug,)).fetchone() is not None

    def on_trial(self, job: Job) -> bool:
        """Whether the job is a trial's arm the Architect hasn't picked (yet): its work stays on its own
        branch and PR, and it takes no turns on its project (trials.py)."""
        if not job.trial:
            return False
        trial = self.trial(job.trial)
        return trial is None or trial.pick != job.arm

    def end_shipment(self, shipment_id: int, state: str) -> Shipment:
        assert state in ("shipped", "dropped"), state
        self.db.execute("UPDATE shipments SET state = ?, ended_at = ? WHERE id = ?", (state, now(), shipment_id))
        return self.shipment(shipment_id)

    # --- what the Architect set before modes (read by modes.py's export, to become a mode's files) -------

    def stage_texts(self) -> dict[tuple[str, str], dict]:
        """The stage blocks' texts the Architect changed in Settings → Blocks, before prompt sets (modes.py)."""
        rows = self.db.execute("SELECT * FROM stage_texts").fetchall()
        return {(r["stage"], r["part"]): {**dict(r), "edited": bool(r["edited"])} for r in rows}

    def defaults(self) -> dict[str, tuple[str, str]]:
        """Each kind of step's model and effort, as Settings had them before model configs (modes.py)."""
        return {r["name"]: (r["model"], r["effort"]) for r in self.db.execute("SELECT * FROM defaults")}

    # --- proposals ------------------------------------------------------------

    def add_proposals(self, slug: str, job_id: int, lens: str, made: list[tuple[str, str] | tuple[str, str, dict]]) -> list[Proposal]:
        """A proposals job's (title, body, card if it has one), in place of any it made before (its step ran again)."""
        with self.db:
            self.db.execute("BEGIN")
            self.db.execute("DELETE FROM proposals WHERE job_id = ? AND state = 'open'", (job_id,))
            self.db.executemany(
                "INSERT INTO proposals (slug, job_id, lens, title, body, card, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                [(slug, job_id, lens, title, body, json.dumps(card[0] if card else {}), now()) for title, body, *card in made],
            )
        return self.job_proposals(job_id)

    def decided_since(self, slug: str, since: str) -> list[Proposal]:
        """The Architect's thumbs up or down on a project's proposals (or golem's fixes to itself) after
        `since` (an ISO time; "" for all), the first decided first. Not those dismissed: they say nothing."""
        rows = self.db.execute(
            "SELECT * FROM proposals WHERE slug = ? AND state IN ('accepted', 'rejected') AND decided_at > ? ORDER BY decided_at, id",
            (slug, since),
        )
        return [Proposal(**r) for r in rows]

    def digest(self, slug: str) -> tuple[str, str, str] | None:
        """What the Architect has said about the project's proposals, condensed (digest.py): (brief, upto, updated_at)."""
        row = self.db.execute("SELECT * FROM digests WHERE slug = ?", (slug,)).fetchone()
        return (row["brief"], row["upto"], row["updated_at"]) if row else None

    def put_digest(self, slug: str, brief: str, upto: str) -> None:
        self.db.execute(
            "INSERT INTO digests (slug, brief, upto, updated_at) VALUES (?, ?, ?, ?)"
            " ON CONFLICT (slug) DO UPDATE SET brief = excluded.brief, upto = excluded.upto, updated_at = excluded.updated_at",
            (slug, brief, upto, now()),
        )

    # --- memory (memory.py) ---------------------------------------------------

    def memory_seen(self, slug: str, tier: str, names: Iterable[str], what: str, job_id: int | None = None, step_id: int | None = None,
                    run_id: int | None = None, how: dict[str, str] | None = None) -> None:  # fmt: skip
        """Count what golem saw of these memories, once each: `what` is shown (in a prompt's index),
        opened (by a run) or touched (by a change merged). In a job, its pages' rows too (`how`:
        by name, how each was opened)."""
        if what not in MEMORY_SEEN:
            raise ValueError(f"not something seen of a memory: {what}")
        at, names = now(), sorted(set(names))
        for name in names:
            self.db.execute(
                f"INSERT INTO memory_signals (slug, tier, name, {what}, last_{what}, first_seen) VALUES (?, ?, ?, 1, ?, ?)"
                f" ON CONFLICT (slug, tier, name) DO UPDATE SET {what} = {what} + 1, last_{what} = excluded.last_{what}",
                (slug, tier, name, at, at),
            )
        if job_id is not None:
            self.memory_happened(slug, tier, what, {n: (how or {}).get(n, "") for n in names}, job_id, step_id, run_id)

    def memory_happened(self, slug: str, tier: str, what: str, names: dict[str, str], job_id: int, step_id: int | None = None,
                        run_id: int | None = None) -> None:  # fmt: skip
        """What a job did with memories, for its pages: `what` (MEMORY_SEEN, MEMORY_CHANGED) with
        each of `names`, and how (by name)."""
        if what not in MEMORY_SEEN + MEMORY_CHANGED:
            raise ValueError(f"not something done with a memory: {what}")
        at = now()
        self.db.executemany(
            "INSERT INTO memory_events (slug, tier, name, what, how, job_id, step_id, run_id, at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(slug, tier, name, what, how, job_id, step_id, run_id, at) for name, how in sorted(names.items())],
        )

    def memory_events(self, job_id: int) -> list[dict]:
        """What a job did with memories, in order (memory_happened)."""
        return [dict(r) for r in self.db.execute("SELECT * FROM memory_events WHERE job_id = ? ORDER BY id", (job_id,))]

    def job_memory_flags(self, job_id: int) -> list[dict]:
        """The memories a job's runs flagged as wrong, in order."""
        return [dict(r) for r in self.db.execute("SELECT * FROM memory_flags WHERE job_id = ? ORDER BY id", (job_id,))]

    def memory_signals(self, slug: str, tier: str) -> dict[str, dict]:
        """What golem has seen of each of a tier's memories, by name."""
        rows = self.db.execute("SELECT * FROM memory_signals WHERE slug = ? AND tier = ?", (slug, tier))
        return {r["name"]: dict(r) for r in rows}

    def flag_memory(self, slug: str, tier: str, name: str, why: str, job_id: int | None = None, step_id: int | None = None,
                    run_id: int | None = None) -> int:  # fmt: skip
        """A worker's word that a memory was wrong or misled it."""
        at = now()
        cur = self.db.execute(
            "INSERT INTO memory_flags (slug, tier, name, why, job_id, step_id, run_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (slug, tier, name, why, job_id, step_id, run_id, at),
        )
        self.db.execute(
            "INSERT INTO memory_signals (slug, tier, name, flagged, last_flagged, first_seen) VALUES (?, ?, ?, 1, ?, ?)"
            " ON CONFLICT (slug, tier, name) DO UPDATE SET flagged = flagged + 1, last_flagged = excluded.last_flagged",
            (slug, tier, name, at, at),
        )
        return cur.lastrowid

    def memory_flags(self, slug: str, tier: str | None = None, state: str | None = "new") -> list[dict]:
        """A project's (or golem's) flags on its memories, oldest first: those not yet weighed, by default."""
        sql, args = "SELECT * FROM memory_flags WHERE slug = ?", [slug]
        if tier:
            sql, args = sql + " AND tier = ?", [*args, tier]
        if state:
            sql, args = sql + " AND state = ?", [*args, state]
        return [dict(r) for r in self.db.execute(sql + " ORDER BY id", args)]

    def retire_memory(self, slug: str, tier: str, name: str, summary: str, why: str, job_id: int | None = None) -> None:
        self.db.execute(
            "INSERT INTO memory_tombstones (slug, tier, name, summary, why, job_id, retired_at) VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (slug, tier, name) DO UPDATE SET summary = excluded.summary, why = excluded.why,"
            " job_id = excluded.job_id, retired_at = excluded.retired_at",
            (slug, tier, name, summary, why, job_id, now()),
        )

    def memory_tombstones(self, slug: str, tier: str) -> dict[str, dict]:
        """A tier's retired memories, by name: what each said and why it went."""
        rows = self.db.execute("SELECT * FROM memory_tombstones WHERE slug = ? AND tier = ?", (slug, tier))
        return {r["name"]: dict(r) for r in rows}

    def ask_restore(self, slug: str, tier: str, name: str) -> bool:
        """The Architect wants a retired memory back (Put back): upkeep's next run puts it back."""
        return self.db.execute("UPDATE memory_tombstones SET restore = 1 WHERE slug = ? AND tier = ? AND name = ?", (slug, tier, name)).rowcount > 0

    def unretire(self, slug: str, tier: str, name: str) -> None:
        """A memory put back: no longer retired."""
        self.db.execute("DELETE FROM memory_tombstones WHERE slug = ? AND tier = ? AND name = ?", (slug, tier, name))

    def flags_weighed(self, ids: Iterable[int]) -> None:
        """Flags upkeep has weighed: no longer new."""
        self.db.executemany("UPDATE memory_flags SET state = 'seen' WHERE id = ?", [(i,) for i in ids])

    def project_memory_events(self, slug: str, tier: str, limit: int = 2000) -> list[dict]:
        """What jobs did with a tier's memories lately, newest first (memory_happened), for its Memory tab."""
        rows = self.db.execute("SELECT * FROM memory_events WHERE slug = ? AND tier = ? ORDER BY id DESC LIMIT ?", (slug, tier, limit))
        return [dict(r) for r in rows]

    # --- golem's upkeep of a project's memories (upkeep.py) ---------------------------------

    def pending_upkeep(self, slug: str) -> dict | None:
        """A project's upkeep run asked for, or under way (its job still active): one at a time."""
        marks = ", ".join("?" * len(ACTIVE))
        r = self.db.execute(
            "SELECT u.id FROM memory_upkeeps u LEFT JOIN jobs j ON j.id = u.job_id WHERE u.slug = ?"
            f" AND (u.state = 'asked' OR (u.state = 'running' AND j.state IN ({marks}))) ORDER BY u.id DESC LIMIT 1",
            (slug, *ACTIVE),
        ).fetchone()  # fmt: skip
        return r and self.upkeep(r["id"])

    def ask_upkeep(self, slug: str) -> int | None:
        """Run now: a run asked for, unless one is asked for or under way already. Its id, or None."""
        if self.pending_upkeep(slug):
            return None
        return self.add_upkeep(slug, "asked", "asked")

    def add_upkeep(self, slug: str, why: str, state: str = "running", golem: str = "") -> int:
        cur = self.db.execute("INSERT INTO memory_upkeeps (slug, why, state, golem, created_at) VALUES (?, ?, ?, ?, ?)", (slug, why, state, golem, now()))
        return int(cur.lastrowid)

    def update_upkeep(self, upkeep_id: int, **fields) -> None:
        assert set(fields) <= {"state", "job_id", "findings", "actions", "notes", "sha", "golem", "ended_at"}, fields
        fields = {k: json.dumps(v) if k in ("findings", "actions") and not isinstance(v, str) else v for k, v in fields.items()}
        if fields.get("state") in ("quiet", "done", "failed") and "ended_at" not in fields:
            fields["ended_at"] = now()
        columns = ", ".join(f"{name} = ?" for name in fields)
        self.db.execute(f"UPDATE memory_upkeeps SET {columns} WHERE id = ?", (*fields.values(), upkeep_id))

    def upkeeps(self, slug: str, limit: int = 10) -> list[dict]:
        """A project's upkeep runs, newest first, their findings and actions read."""
        rows = self.db.execute("SELECT * FROM memory_upkeeps WHERE slug = ? ORDER BY id DESC LIMIT ?", (slug, limit))
        return [{**dict(r), "findings": json.loads(r["findings"] or "[]"), "actions": json.loads(r["actions"] or "[]")} for r in rows]

    def upkeep(self, upkeep_id: int) -> dict | None:
        r = self.db.execute("SELECT * FROM memory_upkeeps WHERE id = ?", (upkeep_id,)).fetchone()
        return r and {**dict(r), "findings": json.loads(r["findings"] or "[]"), "actions": json.loads(r["actions"] or "[]")}

    def upkeep_of(self, job_id: int) -> dict | None:
        """The upkeep run a hidden upkeep job is doing."""
        r = self.db.execute("SELECT id FROM memory_upkeeps WHERE job_id = ? ORDER BY id DESC LIMIT 1", (job_id,)).fetchone()
        return r and self.upkeep(r["id"])

    def proposal(self, proposal_id: int) -> Proposal | None:
        row = self.db.execute("SELECT * FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
        return Proposal(**row) if row else None

    def proposals(self, slug: str, states: tuple[str, ...] | None = None, limit: int = 200) -> list[Proposal]:
        """A project's proposals, newest first; only those in `states` if given."""
        states = states or ("open", "accepted", "rejected")  # not those the Architect dismissed: as if never proposed
        marks = ", ".join("?" * len(states))
        rows = self.db.execute(
            f"SELECT * FROM proposals WHERE slug = ? AND state IN ({marks}) ORDER BY id DESC LIMIT ?", (slug, *states, limit)
        )
        return [Proposal(**r) for r in rows]

    def proposals_waiting(self, slug: str, at: str) -> int:
        """How many of the project's proposals were awaiting the Architect at `at` (an ISO time): made by
        then and not decided yet."""
        row = self.db.execute(
            "SELECT COUNT(*) FROM proposals WHERE slug = ? AND created_at <= ? AND (decided_at IS NULL OR decided_at > ?)",
            (slug, at, at),
        ).fetchone()
        return row[0]

    def job_proposals(self, job_id: int) -> list[Proposal]:
        """What a proposals job proposed, in its order."""
        return [Proposal(**r) for r in self.db.execute("SELECT * FROM proposals WHERE job_id = ? ORDER BY id", (job_id,))]

    def decide_proposal(self, proposal_id: int, accepted: bool, reason: str) -> Proposal:
        self.db.execute(
            "UPDATE proposals SET state = ?, reason = ?, decided_at = ? WHERE id = ?",
            ("accepted" if accepted else "rejected", reason, now(), proposal_id),
        )
        return self.proposal(proposal_id)

    def dismiss_proposal(self, proposal_id: int) -> Proposal:
        """The Architect cleared it away without a verdict. Kept as a record, but listed only when asked for by state."""
        self.db.execute("UPDATE proposals SET state = 'dismissed', reason = '', decided_at = ? WHERE id = ?", (now(), proposal_id))
        return self.proposal(proposal_id)

    def unbuilt_proposals(self) -> list[Proposal]:
        """Accepted proposals with no job yet (their project was busy), oldest first. Not golem's
        for itself (INTERNAL): the Architect makes those."""
        rows = self.db.execute(
            "SELECT * FROM proposals WHERE state = 'accepted' AND built_by IS NULL AND slug != ? ORDER BY decided_at, id", (INTERNAL,)
        )
        return [Proposal(**r) for r in rows]

    def set_built_by(self, proposal_id: int, job_id: int) -> None:
        self.db.execute("UPDATE proposals SET built_by = ? WHERE id = ?", (job_id, proposal_id))

    def set_proposal_issue(self, proposal_id: int, issue: int | None) -> None:
        self.db.execute("UPDATE proposals SET issue = ? WHERE id = ?", (issue, proposal_id))

    def proposal_jobs(self, slug: str) -> list[Job]:
        """The project's proposals jobs, oldest first."""
        rows = self.db.execute("SELECT * FROM jobs WHERE slug = ? AND start = 'propose' ORDER BY id", (slug,))
        return [Job(**r) for r in rows]

    def jobs_from(self, start: str, limit: int = 1000) -> list[Job]:
        """Jobs that came from `start` (STARTS, TRIAGE), the latest `limit`, oldest first."""
        rows = self.db.execute(f"SELECT {LISTED} FROM jobs WHERE start = ? ORDER BY id DESC LIMIT ?", (start, limit))
        return [Job(**r) for r in rows][::-1]

    def add_triaged(self, job_id: int, upto: int, made: list[tuple], notes: dict[int, str], updates: list[tuple] = ()) -> list[Proposal]:
        """What a triage job (triage.py) made of the new reports up to #`upto`: its proposals for
        golem, (title, body, area, the reports each cites, its card, its priority: triage.Made), in
        place of any it made before (its step ran again); the fixes already waiting it added reports
        to or re-rated (triage.Update); each report it read triaged, with the proposal citing it or its note."""
        with self.db:
            self.db.execute("BEGIN")
            self.db.execute("DELETE FROM proposals WHERE job_id = ? AND state = 'open'", (job_id,))
            for title, body, area, cited, *more in made:
                card, priority = (more + [{}, ""])[:2]
                cur = self.db.execute(
                    "INSERT INTO proposals (slug, job_id, lens, title, body, card, priority, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (INTERNAL, job_id, area, title, body, json.dumps(card), priority, now()),
                )
                self.db.executemany(
                    "UPDATE reports SET proposal_id = ? WHERE id = ? AND id <= ? AND state = 'new'",
                    [(cur.lastrowid, i, upto) for i in cited],
                )
            for fix, cited, priority, why in updates:
                row = self.db.execute("SELECT * FROM proposals WHERE id = ? AND slug = ? AND state = 'open'", (fix, INTERNAL)).fetchone()
                if row is None:
                    continue
                self.db.executemany(
                    "UPDATE reports SET proposal_id = ? WHERE id = ? AND id <= ? AND state = 'new'", [(fix, i, upto) for i in cited]
                )
                if priority and priority != row["priority"]:
                    card = {**json.loads(row["card"] or "{}"), "rerated": {"from": row["priority"], "why": why}}
                    self.db.execute("UPDATE proposals SET priority = ?, card = ? WHERE id = ?", (priority, json.dumps(card), fix))
            self.db.executemany(
                "UPDATE reports SET note = ? WHERE id = ? AND id <= ? AND state = 'new' AND proposal_id IS NULL",
                [(why, i, upto) for i, why in notes.items()],
            )
            self.db.execute(
                "UPDATE reports SET state = 'triaged', triage_job = ?, baseline = count WHERE state = 'new' AND id <= ?", (job_id, upto)
            )
        return self.job_proposals(job_id)

    # --- reports about golem itself (reports.py) ---------------------------------

    def _insert_report(self, source: str, kind: str, impact: str, summary: str, detail: str, fingerprint: str, place: dict) -> int:
        at = now()
        extra = {k: v for k, v in place.items() if k in REPORT_PLACE and v is not None}
        columns = ["source", "kind", "impact", "summary", "detail", "fingerprint", "first_seen", "last_seen", *extra]
        cur = self.db.execute(
            f"INSERT INTO reports ({', '.join(columns)}) VALUES ({', '.join('?' * len(columns))})",
            (source, kind, impact, summary, detail, fingerprint, at, at, *extra.values()),
        )
        return cur.lastrowid

    def add_report(self, kind: str, impact: str, summary: str, detail: str = "", source: str = "agent", fingerprint: str = "", **place) -> Report:
        """A worker's report, or (`source` architect) one the Architect asked for (stepreport.py, or
        from Insights: its `fingerprint` says which of Insights' suggestions, insights.REPORTED).
        `place` is where it came from (REPORT_PLACE)."""
        return self.report(self._insert_report(source, kind, impact, summary, detail, fingerprint, place))

    def report_by_fingerprint(self, fingerprint: str) -> Report | None:
        """The latest report with that fingerprint, if any."""
        row = self.db.execute("SELECT * FROM reports WHERE fingerprint = ? ORDER BY id DESC LIMIT 1", (fingerprint,)).fetchone()
        return Report(**row) if row else None

    def file_incident(self, fingerprint: str, kind: str, impact: str, summary: str, detail: str = "", **place) -> Report:
        """One of golem's own incidents: counted on its report if it's had one, the latest of where
        and what it said kept, at its worst impact; a new report otherwise. Once golem runs the fix
        the Architect took for it, it happening again is news: a new report, marked as come back
        after that fix for reports.WATCH_DAYS (docs/ux R7). Until then, it counts up as before."""
        with self.db:
            self.db.execute("BEGIN")
            row = self.db.execute("SELECT * FROM reports WHERE fingerprint = ? ORDER BY id DESC LIMIT 1", (fingerprint,)).fetchone()
            fix = None
            if row is not None and row["state"] == "accepted":
                fix = self.db.execute("SELECT * FROM proposals WHERE id = ?", (row["proposal_id"],)).fetchone() if row["proposal_id"] else None
            if row is None or (row["state"] == "accepted" and (fix is None or fix["stage"] == "fixed")):
                found = self._insert_report("golem", kind, impact, summary, detail, fingerprint, place)
                fixed_at = fix["fixed_at"] if fix is not None else None
                if fixed_at and datetime.now(UTC) - datetime.fromisoformat(fixed_at) <= timedelta(days=WATCH_DAYS):
                    self.db.execute("UPDATE reports SET came_back = ? WHERE id = ?", (fix["id"], found))
            else:
                found = row["id"]
                latest = {k: place.get(k) for k in REPORT_PLACE if k in place}
                fields = {"count": row["count"] + 1, "last_seen": now(), "impact": worst(row["impact"], impact),
                          "summary": summary, "detail": detail, **latest}  # fmt: skip
                fields |= self._back(row, fields["count"], fields["impact"])
                self.db.execute(
                    f"UPDATE reports SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), found)
                )
        return self.report(found)

    def _back(self, row: sqlite3.Row, count: int, impact: str) -> dict:
        """An incident triage passed on, or whose fix the Architect turned down, new again once it's
        happened BACK_AFTER more times since, or got worse, with what was said of it before, for
        triage to look again with the new evidence (docs/ux R8). {} if it isn't back."""
        passed = row["state"] == "triaged" and row["proposal_id"] is None
        if not (passed or row["state"] == "dismissed"):
            return {}
        more, worse = count - row["baseline"], impact != row["impact"]
        if more < BACK_AFTER and not worse:
            return {}
        since = f"{more} more time{'s' if more != 1 else ''}" + (f", now {impact}" if worse else "")
        fix = self.db.execute("SELECT * FROM proposals WHERE id = ?", (row["proposal_id"],)).fetchone() if row["proposal_id"] else None
        if fix is not None and fix["state"] == "rejected":
            why = f": “{fix['reason']}”" if fix["reason"] else ""
            note = f"Back: {since} since the Architect turned down its fix, F{fix['id']} “{fix['title']}”{why}."
        else:
            note = f"Back: {since} since triage passed on it" + (f" (“{row['note']}”)." if row["note"] else ".")
        return {"state": "new", "proposal_id": None, "triage_job": None, "note": note, "baseline": count}

    def report(self, report_id: int) -> Report | None:
        row = self.db.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        return Report(**row) if row else None

    def reports(self, states: tuple[str, ...] | None = None, source: str = "", limit: int = 200) -> list[Report]:
        """Reports, the latest to happen first; only those in `states`, and from `source`, if given."""
        where, args = [], []
        if states:
            where.append(f"state IN ({', '.join('?' * len(states))})")
            args += states
        if source:
            where.append("source = ?")
            args.append(source)
        clause = f" WHERE {' AND '.join(where)}" if where else ""
        rows = self.db.execute(f"SELECT * FROM reports{clause} ORDER BY last_seen DESC, id DESC LIMIT ?", (*args, limit))
        return [Report(**r) for r in rows]

    def proposal_reports(self, proposal_id: int) -> list[Report]:
        """The reports a proposal for golem cites, oldest first."""
        return [Report(**r) for r in self.db.execute("SELECT * FROM reports WHERE proposal_id = ? ORDER BY id", (proposal_id,))]

    def decide_reports(self, proposal_id: int, state: str) -> None:
        """The reports a proposal for golem cites, accepted with it or dismissed."""
        assert state in ("accepted", "dismissed"), state
        self.db.execute("UPDATE reports SET state = ?, baseline = count WHERE proposal_id = ?", (state, proposal_id))

    def fixed_lately(self) -> list[Proposal]:
        """golem's fixes to itself it's run for no more than reports.WATCH_DAYS, the latest first: those
        whose trouble coming back is news (docs/ux R7). Older ones are settled."""
        since = (datetime.now(UTC) - timedelta(days=WATCH_DAYS)).isoformat(timespec="seconds")
        rows = self.db.execute(
            "SELECT * FROM proposals WHERE slug = ? AND state = 'accepted' AND stage = 'fixed' AND fixed_at >= ? ORDER BY fixed_at DESC",
            (INTERNAL, since),
        )
        return [Proposal(**r) for r in rows]

    def taken_fixes(self) -> list[Proposal]:
        """golem's fixes to itself the Architect took that golem isn't running yet, the first taken first."""
        rows = self.db.execute(
            "SELECT * FROM proposals WHERE slug = ? AND state = 'accepted' AND stage != 'fixed' ORDER BY decided_at, id", (INTERNAL,)
        )
        return [Proposal(**r) for r in rows]

    def ship_fix(self, proposal_id: int, stage: str, commit: str = "") -> Proposal:
        """A fix to golem the Architect took, merged (a commit on main names it) or fixed (golem runs it, or the Architect says so)."""
        assert stage in ("merged", "fixed"), stage
        self.db.execute(
            "UPDATE proposals SET stage = ?, fix_commit = CASE WHEN ? != '' THEN ? ELSE fix_commit END,"
            " fixed_at = CASE WHEN ? = 'fixed' THEN ? ELSE fixed_at END WHERE id = ?",
            (stage, commit, commit, stage, now(), proposal_id),
        )
        return self.proposal(proposal_id)

    def report_counts(self, proposal_ids: list[int]) -> dict[int, int]:
        """How many times the trouble each proposal for golem answers has happened, all its reports
        together, by proposal."""
        if not proposal_ids:
            return {}
        marks = ", ".join("?" * len(proposal_ids))
        rows = self.db.execute(f"SELECT proposal_id, SUM(count) FROM reports WHERE proposal_id IN ({marks}) GROUP BY proposal_id", proposal_ids)
        return {r[0]: r[1] for r in rows}

    def set_aside(self, proposal_id: int, note: str) -> None:
        """A fix golem set aside when its backlog was full (triage.trim): off the list as if dismissed,
        its reports triaged with `note` and no fix, so they come back only if the trouble repeats."""
        with self.db:
            self.db.execute("BEGIN")
            self.db.execute("UPDATE reports SET proposal_id = NULL, note = ?, baseline = count WHERE proposal_id = ?", (note, proposal_id))
            self.db.execute(
                "UPDATE proposals SET state = 'dismissed', reason = 'Set aside: the backlog was full', decided_at = ? WHERE id = ?",
                (now(), proposal_id),
            )

    def untriage_reports(self, proposal_id: int) -> int:
        """The reports a fix to golem cites, back as new with what triage said of them gone, for a
        later triage: the Architect dismissed the fix (docs/ux R2). Returns how many."""
        cur = self.db.execute(
            "UPDATE reports SET state = 'new', proposal_id = NULL, triage_job = NULL, note = '' WHERE proposal_id = ?", (proposal_id,)
        )
        return cur.rowcount

    def clear_reports(self, jobs: list[int]) -> tuple[int, int]:
        """Forget the reports about golem and its triage of them, for when a big change to golem
        left them out of date (resetreports.py): every report, golem's proposals for itself (waiting,
        taken or decided), the brief of what the Architect decided on them (digest.py), and golem's
        own `jobs` about them with their steps, runs and notes. Golem's news and the triage setting
        stay. Returns how many reports and proposals went."""
        marks = ", ".join("?" * len(jobs)) or "NULL"
        with self.db:
            self.db.execute("BEGIN")
            reports = self.db.execute("DELETE FROM reports").rowcount
            proposals = self.db.execute("DELETE FROM proposals WHERE slug = ?", (INTERNAL,)).rowcount
            self.db.execute("DELETE FROM digests WHERE slug = ?", (INTERNAL,))  # it condensed decisions that are gone
            for table in ("notes", "runs", "steps", "job_states"):
                self.db.execute(f"DELETE FROM {table} WHERE job_id IN ({marks})", jobs)
            self.db.execute(f"DELETE FROM jobs WHERE id IN ({marks}) AND slug = ?", (*jobs, INTERNAL))
        return reports, proposals

    def new_reports(self, limit: int = 100) -> list[Report]:
        """Reports triage hasn't read yet, oldest first."""
        rows = self.db.execute("SELECT * FROM reports WHERE state = 'new' ORDER BY id LIMIT ?", (limit,))
        return [Report(**r) for r in rows]

    # --- runs -----------------------------------------------------------------

    def start_run(self, job_id: int, phase: str, model: str, log_path: str, step_id: int | None = None) -> int:
        cur = self.db.execute(
            "INSERT INTO runs (job_id, phase, model, started_at, log_path, step_id) VALUES (?, ?, ?, ?, ?, ?)",
            (job_id, phase, model, now(), log_path, step_id),
        )
        return cur.lastrowid

    def finish_run(self, run_id: int, outcome: str, **usage) -> None:
        fields = {"outcome": outcome, "ended_at": now(), **usage}
        columns = ", ".join(f"{name} = ?" for name in fields)
        self.db.execute(f"UPDATE runs SET {columns} WHERE id = ?", (*fields.values(), run_id))

    def runs_without_cost(self) -> list[dict]:
        """Ended runs that kept no cost and have a log to work one out from (pricing.py)."""
        rows = self.db.execute(
            "SELECT * FROM runs WHERE ended_at IS NOT NULL AND cost_usd IS NULL AND log_path IS NOT NULL ORDER BY id"
        )
        return [dict(r) for r in rows]

    def set_usage(self, run_id: int, **usage) -> None:
        """An ended run's usage, worked out again from its log (pricing.py)."""
        if usage:
            columns = ", ".join(f"{name} = ?" for name in usage)
            self.db.execute(f"UPDATE runs SET {columns} WHERE id = ?", (*usage.values(), run_id))

    def set_glance(self, run_id: int, glance: str) -> None:
        """A finished run's glance, read again from its log (reglance.py)."""
        self.db.execute("UPDATE runs SET glance = ? WHERE id = ?", (glance, run_id))

    def run(self, run_id: int) -> dict | None:
        row = self.db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return dict(row) if row else None

    def finished_runs(self, since: str = "") -> list[dict]:
        """Runs that ended, started at or after `since`, with their project and step."""
        rows = self.db.execute(
            "SELECT runs.*, jobs.slug, steps.name AS step_name FROM runs JOIN jobs ON jobs.id = runs.job_id"
            " LEFT JOIN steps ON steps.id = runs.step_id WHERE runs.ended_at IS NOT NULL AND runs.started_at >= ?"
            " ORDER BY runs.id",
            (since,),
        )
        return [dict(r) for r in rows]

    def finished_steps(self, since: str = "") -> list[tuple[Step, str]]:
        """Steps that ran and ended at or after `since`, with their project's slug."""
        rows = self.db.execute(
            "SELECT steps.*, jobs.slug FROM steps JOIN jobs ON jobs.id = steps.job_id"
            " WHERE steps.started_at IS NOT NULL AND steps.ended_at >= ? ORDER BY steps.ended_at",
            (since,),
        )
        found = []
        for r in rows:
            data = dict(r)
            slug = data.pop("slug")
            found.append((_step(data), slug))
        return found

    def jobs_ran_since(self, since: str, starts: tuple[str, ...]) -> list[Job]:
        """The projects' jobs started from one of `starts` (STARTS), golem's own aside, with a step
        that began or ended at or after `since` ("" for all of them), oldest first."""
        rows = self.db.execute(
            f"SELECT * FROM jobs WHERE slug != ? AND start IN ({', '.join('?' * len(starts))}) AND EXISTS (SELECT 1 FROM steps"
            " WHERE steps.job_id = jobs.id AND (steps.started_at >= ? OR steps.ended_at >= ?)) ORDER BY id",
            (INTERNAL, *starts, since, since),
        )
        return [Job(**r) for r in rows]

    def usage_besides(self, since: str, starts: tuple[str, ...]) -> dict[str, float]:
        """What the runs since `since` of every other job (questions, proposals, golem's own: not from
        `starts`, or golem's) cost at API prices, by where the job started (STARTS)."""
        rows = self.db.execute(
            f"SELECT jobs.start, SUM(runs.cost_usd) AS cost FROM runs JOIN jobs ON jobs.id = runs.job_id WHERE runs.ended_at IS NOT NULL"
            f" AND runs.started_at >= ? AND (jobs.slug = ? OR jobs.start NOT IN ({', '.join('?' * len(starts))})) GROUP BY jobs.start",
            (since, INTERNAL, *starts),
        )
        return {r["start"]: r["cost"] or 0.0 for r in rows}

    def steps_of(self, job_ids: list[int]) -> dict[int, list[Step]]:
        """Each job's steps, in order."""
        found: dict[int, list[Step]] = {i: [] for i in job_ids}
        for chunk in _chunks(job_ids):
            rows = self.db.execute(f"SELECT * FROM steps WHERE job_id IN ({', '.join('?' * len(chunk))}) ORDER BY job_id, position", chunk)
            for r in rows:
                found[r["job_id"]].append(_step(r))
        return found

    def runs_of(self, job_ids: list[int]) -> dict[int, list[dict]]:
        """Each job's runs that ended, in order."""
        found: dict[int, list[dict]] = {i: [] for i in job_ids}
        for chunk in _chunks(job_ids):
            rows = self.db.execute(
                f"SELECT * FROM runs WHERE job_id IN ({', '.join('?' * len(chunk))}) AND ended_at IS NOT NULL ORDER BY id", chunk
            )
            for r in rows:
                found[r["job_id"]].append(dict(r))
        return found

    def runs(self, job_id: int | None = None, limit: int = 50) -> list[dict]:
        if job_id is None:
            rows = self.db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,))
        else:
            rows = self.db.execute("SELECT * FROM runs WHERE job_id = ? ORDER BY id", (job_id,))
        return [dict(r) for r in rows]


def start_of(kind: str, playbook: str) -> str:
    """Where a job came from, by its kind and playbook (STARTS)."""
    if kind in ("new", "adopt"):
        return kind
    return {"question": "look", "proposals": "propose"}.get(playbook, "change")


def _step(row: sqlite3.Row | dict) -> Step:
    data = dict(row)
    data["links"] = json.loads(data["links"] or "{}")
    data["options"] = json.loads(data.get("options") or "[]")
    data["design"] = json.loads(data.get("design") or "{}")
    data.pop("item", None)  # unused: a checklist item's (checklist mode, gone)
    data["optional"] = bool(data["optional"])
    return Step(**data)


def _shipment(row: sqlite3.Row) -> Shipment:
    data = dict(row)
    data["jobs"] = {int(j): int(s) for j, s in json.loads(data["jobs"])}
    return Shipment(**data)


def _project(row: sqlite3.Row | dict) -> Project:
    # Only Project's fields: older databases have a column golem no longer uses.
    data = {f.name: row[f.name] for f in fields(Project)}
    data["paused"] = bool(data["paused"])
    data["vacuum"] = bool(data["vacuum"])
    data["widget"] = bool(data["widget"])
    data["yolo"] = bool(data["yolo"])
    return Project(**data)
