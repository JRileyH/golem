"""Smaller pieces: built-in workflows, intake, the harness's reading of Claude Code output, the deploy CLI."""

from __future__ import annotations

import asyncio
import gzip
import json
import os
import re
import signal
import stat
import sys
import time

import httpx
import pytest
from conftest import REPO

from golem import cli, config, deploy_cli, inbox, intake, options, plan, workflows
from golem.config import Settings
from golem.deployer_client import DeployerClient, DeployerError
from golem.harness import HOOKS, ClaudeHarness, Taken, interpret, merge_results
from golem.store import EFFORTS, MODELS, Step, Store
from golem.workspace import About, WorkspaceError

# --- settings -----------------------------------------------------------------


def test_settings_need_a_domain_and_an_org():
    for env in ({"GITHUB_ORG": "me"}, {"BASE_DOMAIN": "example.com"}):
        with pytest.raises(SystemExit, match="BASE_DOMAIN and GITHUB_ORG must be set"):
            Settings.from_env(env)


def test_settings_need_a_web_password():
    for password in ({}, {"GOLEM_WEB_PASSWORD": ""}):
        with pytest.raises(SystemExit, match="GOLEM_WEB_PASSWORD must be set"):
            Settings.from_env({"BASE_DOMAIN": "example.com", "GITHUB_ORG": "me", **password})


def test_the_memory_cap_is_read_from_the_container(tmp_path):
    v2, v1 = tmp_path / "memory.max", tmp_path / "memory.limit_in_bytes"
    assert config.memory_cap((v2, v1)) is None  # not in a container
    v1.write_text(f"{1536 * 2**20}\n")
    assert config.memory_cap((v2, v1)) == 1536 * 2**20  # cgroup v1
    v1.write_text("9223372036854771712\n")
    assert config.memory_cap((v2, v1)) is None  # v1's way of saying none
    v2.write_text("max\n")
    assert config.memory_cap((v2, v1)) is None
    v2.write_text("1073741824\n")
    assert config.memory_cap((v2, v1)) == 2**30  # v2 first


def test_out_of_memory_kills_are_counted_from_the_container(tmp_path):
    v2, v1 = tmp_path / "memory.events", tmp_path / "memory.oom_control"
    assert config.oom_kills((v2, v1)) is None  # not in a container
    v1.write_text("oom_kill_disable 0\nunder_oom 0\noom_kill 3\n")
    assert config.oom_kills((v2, v1)) == 3  # cgroup v1
    v2.write_text("low 0\nhigh 0\nmax 412\noom 230\noom_kill 101\noom_group_kill 0\n")  # as job 73's worker read it
    assert config.oom_kills((v2, v1)) == 101  # v2 first
    v2.write_text("low 0\n")
    assert config.oom_kills((v2, v1)) is None  # a kernel too old to count them


def test_the_boxs_memory_is_read_from_proc(tmp_path):
    meminfo = tmp_path / "meminfo"
    assert config.host_memory(meminfo) is None  # a Mac
    meminfo.write_text("MemTotal:        8039612 kB\nMemFree:          412300 kB\n")
    assert config.host_memory(meminfo) == 8039612 * 1024 and config.size(config.host_memory(meminfo)) == "7.7 GB"


def test_sizes_read_as_the_architect_reads_them():
    assert (config.size(1536 * 2**20), config.size(2**30), config.size(512 * 2**20)) == ("1.5 GB", "1 GB", "512 MB")


@pytest.mark.parametrize(
    "domain, edge_port, url",
    [
        ("example.com", "", "https://golem.example.com"),
        ("example.com", "127.0.0.1:8800", "https://golem.example.com"),  # behind the box's own proxy
        ("localhost", "8800", "http://golem.localhost:8800"),
        ("localhost", "127.0.0.1:8800", "http://golem.localhost:8800"),
        ("localhost", "80", "http://golem.localhost"),
    ],
)
def test_links_use_traefiks_port_only_locally(domain, edge_port, url):
    env = {"BASE_DOMAIN": domain, "GITHUB_ORG": "me", "GOLEM_WEB_PASSWORD": "pw", "EDGE_PORT": edge_port}
    assert Settings.from_env(env).url("golem") == url


@pytest.mark.parametrize("machine, platform", [("aarch64", "linux/arm64"), ("arm64", "linux/arm64"), ("x86_64", "linux/amd64")])
def test_project_images_are_built_for_this_box(monkeypatch, machine, platform):
    env = {"BASE_DOMAIN": "example.com", "GITHUB_ORG": "me", "GOLEM_WEB_PASSWORD": "pw"}
    monkeypatch.setattr(config.platform, "machine", lambda: machine)
    assert Settings.from_env(env).platform == platform
    assert Settings.from_env({**env, "GOLEM_PLATFORM": "linux/riscv64"}).platform == "linux/riscv64"


# --- built-in workflows (workflows/) -----------------------------------------------


@pytest.mark.parametrize(
    "blocks, md, error",
    [
        ("[setup, {agent: a, turns: 5}, end]", "## b\nstuff", "agent block a has no '## a' section"),
        ("[setup, {agent: a, turns: 5}, ship-it, end]", "## a\nx", "unknown block 'ship-it'"),
        ("[setup, {agent: a, turns: 5, outputs: [ok, bad]}, end]", "## a\nx", "a's bad output isn't wired"),
        ("[setup, {agent: a, turns: 5, maybe: end}, end]", "## a\nx", "a has no maybe output"),
        ("[setup, {agent: a, turns: 5}, {do: checks, fail: nowhere}, end]", "## a\nx", "wired to 'nowhere'"),
        ("[setup, {agent: a, turns: 5}]", "## a\nx", "a's done output isn't wired"),
        ("[setup, {agent: a, do: push}, end]", "## a\nx", "one of agent, do"),
    ],
)
def test_bad_builtins_are_refused(blocks, md, error):
    import yaml

    with pytest.raises(ValueError, match=error):
        workflows.build(yaml.safe_load(blocks), md, False, {})


def test_every_builtin_section_is_some_tabs_agent(tmp_path):
    import shutil

    folder = tmp_path / "workflows"
    shutil.copytree(REPO / "workflows", folder)
    (folder / "question.md").write_text((folder / "question.md").read_text() + "\n## unused\n\nNobody runs this.\n")
    with pytest.raises(ValueError, match="question.md: sections without an agent block: unused"):
        workflows._load_all(folder)


def test_steps_golem_puts_in_are_part_of_the_section_they_are_in():
    names = ["setup", "sync", "change", "review", "docs", "sync", "push", "pr", "checks", "fix", "push", "pr", "checks", "merge", "deploy", "alert"]
    kinds = {"setup", "sync", "push", "pr", "checks", "merge", "deploy", "alert"}
    steps = [Step(i, 1, i, n if n in kinds else "agent", n) for i, n in enumerate(names, start=1)]
    assert [plan.step_class(steps, s) for s in steps] == [
        "plan", "build", "build", "finish", "finish", "ship", "ship", "ship", "ship", "ship", "ship", "ship", "ship", "ship", "ship", "finish",
    ]  # fmt: skip
    assert [s.name for s in plan.section(steps, steps[2])] == ["sync", "change"]
    assert [s.position for s in plan.section(steps, steps[9])] == list(range(6, 16))  # the fix is shipping
    assert plan.step_class([Step(1, 1, 1, "agent", "something-new")], Step(1, 1, 1, "agent", "something-new")) == "build"
    # Turns: building and shipping, read backwards from a step; everything else is none.
    assert [plan.turn_of(steps, s) for s in steps][:6] == ["none", "build", "build", "none", "none", "ship"]
    assert [s.position for s in plan.run_before(steps, steps[9])] == list(range(6, 11))
    assert [s.name for s in plan.run_before(steps, steps[2])] == ["sync", "change"]
    # A step that says its turn keeps it, whatever its name.
    steps[3].turn = "build"
    assert [s.name for s in plan.run_before(steps, steps[3])] == ["sync", "change", "review"]


def test_a_new_jobs_steps_say_the_turn_each_takes(golem):
    golem.store.add_project("trees", "Trees", "s")
    job = golem.store.add_job("trees", "change", "add a quiz", "feature")
    golem.scheduler.ensure_steps(job)
    steps = plan.planned(golem.settings, golem.store, golem.store.job(job.id))
    assert [(s.name, s.turn) for s in steps][:3] == [("setup", "none"), ("change", "build"), ("review", "none")]
    assert {s.turn for s in steps if s.kind in ("push", "pr", "checks", "merge", "deploy")} == {"ship"}
    assert golem.store.steps(job.id)[0].turn == "none"  # written with it


def test_changes_on_one_project_take_turns_at_building_and_shipping(tmp_path):
    from golem import turns

    store = Store(tmp_path / "golem.db")
    store.add_project("trees", "Trees", "s")
    store.update_project("trees", parallel_jobs=3)
    names = ["setup", "sync", "change", "review", "sync", "push", "pr", "checks", "merge", "deploy", "alert"]

    def change(at: str = ""):
        job = store.add_job("trees", "change", "r", "feature")
        store.add_steps(job.id, [Step(0, 0, 0, "agent" if n in ("change", "review") else n, n) for n in names])
        return job, store.steps(job.id)

    def on(job, steps, name: str, at: str, state: str = "queued", nth: int = 0):
        """The job's current step is the `nth` called `name`; everything before it done; its section started at `at`."""
        target = [s for s in steps if s.name == name][nth]
        for s in steps:
            if s.position < target.position:
                store.update_step(s.id, state="done", started_at=at, ended_at=at)
        store.update_step(target.id, state="running" if at else "pending", started_at=at or None)
        return store.update_job(job.id, state=state)

    a, a_steps = change()
    b, b_steps = change()
    a = on(a, a_steps, "change", "2026-11-20T10:00:00+00:00", "running")
    b = on(b, b_steps, "sync", "")  # about to build
    assert turns.wants(store, a) == turns.Turn("build", "2026-11-20T10:00:00+00:00")  # from its catch-up with main
    assert turns.blocked_by(store, b) == ("build", a)

    a = store.update_job(a.id, state="waiting")  # asked the Architect something: its build turn goes
    assert turns.blocked_by(store, b) is None
    b = on(b, b_steps, "change", "2026-11-20T11:00:00+00:00", "running")
    a = store.update_job(a.id, state="queued")  # the Architect answered: B is building now, then A, which started first
    assert turns.blocked_by(store, a) == ("build", b)
    b = store.update_job(b.id, state="parked")  # between B's steps, A goes ahead
    assert turns.blocked_by(store, a) is None and turns.blocked_by(store, b) == ("build", a)

    # Shipping: waiting keeps the turn, or another job could merge in between.
    a = on(a, a_steps, "checks", "2026-11-20T12:00:00+00:00", "waiting")
    b = on(b, b_steps, "sync", "", nth=1)
    assert turns.wants(store, b).kind == "ship" and turns.blocked_by(store, b) == ("ship", a)
    assert turns.blocked_by(store, a) is None  # nobody holds A up
    store.update_job(a.id, state="killed")
    assert turns.blocked_by(store, b) is None

    # Only changes take turns: a question or a new project never waits for one, nor holds one.
    q = store.add_job("trees", "change", "why?", "question")
    assert turns.wants(store, q) is None


def test_changes_ready_to_ship_wait_for_the_others_on_their_way_and_go_together(tmp_path):
    from golem import shipments, turns

    store = Store(tmp_path / "golem.db")
    store.add_project("trees", "Trees", "s")
    store.update_project("trees", parallel_jobs=4)
    names = ["setup", "sync", "change", "review", "push", "pr", "checks", "merge", "deploy", "alert"]
    turn = {"sync": "build", "change": "build", "push": "ship", "pr": "ship", "checks": "ship", "merge": "ship", "deploy": "ship"}

    def change():
        job = store.add_job("trees", "change", "r", "feature")
        kinds = {"change": "agent", "review": "agent"}
        store.add_steps(job.id, [Step(0, 0, 0, kinds.get(n, n), n, turn=turn.get(n, "none")) for n in names])
        return job, store.steps(job.id)

    def on(job, steps, name: str, at: str = "", state: str = "queued"):
        target = next(s for s in steps if s.name == name)
        for s in steps:
            if s.position < target.position:
                store.update_step(s.id, state="done", started_at="2026-11-24T10:00:00+00:00", ended_at="2026-11-24T10:00:00+00:00")
        store.update_step(target.id, state="running" if at else "pending", started_at=at or None)
        return store.update_job(job.id, state=state), target

    (a, a_steps), (b, b_steps), (c, c_steps) = change(), change(), change()
    a, a_push = on(a, a_steps, "push")  # ready to ship
    b, _ = on(b, b_steps, "review", "2026-11-24T11:00:00+00:00", "running")  # still on its way
    c, c_push = on(c, c_steps, "push")
    assert shipments.ready(store, a) and shipments.on_its_way(store, b) and not shipments.on_its_way(store, a)
    assert turns.blocked_by(store, a) == ("together", b) and turns.blocked_by(store, c) == ("together", b)
    assert turns.waiting_for(store, a) == f"waiting for job {b.id} so they ship together"

    b = store.update_job(b.id, state="waiting")  # asked the Architect something: the others don't wait for them
    assert turns.blocked_by(store, a) is None and turns.blocked_by(store, c) == ("together", a)  # the oldest carries it
    store.update_job(b.id, state="running")
    store.update_project("trees", parallel_jobs=2)  # as many ready as go at once: they go
    assert turns.blocked_by(store, a) is None
    store.update_project("trees", parallel_jobs=4)

    shipment = shipments.form(store, a, a_push.id)
    assert (shipment.carrier, shipment.jobs) == (a.id, {a.id: a_push.id, c.id: c_push.id})
    assert turns.blocked_by(store, c) == ("riding", a) and turns.waiting_for(store, c) == f"shipping with job {a.id}"
    assert shipments.rides(store, c) == shipment and shipments.rides(store, a) is None and shipments.form(store, a, a_push.id) is None
    d, d_steps = change()
    d, _ = on(d, d_steps, "push")  # ready once it's started: the next shipment
    assert turns.blocked_by(store, d) == ("ship", a) and turns.waiting_for(store, d) == f"waiting for job {a.id} to finish shipping"

    assert shipments.over(store, shipment) == "shipping" and not shipments.gathered(store, shipment)
    on(a, a_steps, "deploy", "2026-11-24T12:00:00+00:00", "parked")
    assert shipments.over(store, shipment) == "shipping"
    on(a, a_steps, "alert")
    assert shipments.over(store, shipment) == "shipped"
    store.update_job(a.id, state="killed")
    assert shipments.over(store, shipment) == "dropped"

    # One change at a time: nothing ships together, nothing waits.
    store.update_project("trees", parallel_jobs=1)
    assert not shipments.ready(store, d) and shipments.form(store, d, 0) is None


def test_proposals_are_read_from_a_verdict_and_shown_with_what_the_architect_said():
    from golem.proposals import MAX_PER_RUN, collect, past
    from golem.store import Proposal

    raw = [
        {"title": "  Offline   mode ", "gain": "Cards work on  hikes.", "changes": [" The deck opens offline ", "", "A badge says so", "c", "d", "e"],
         "saw": "No service worker.", "tradeoff": "A stale deck until reload.", "size": "medium", "plan": "Cache it.\r\n\n\n\nTest offline."},
        {"title": "", "gain": "untitled"},  # dropped
        {"title": "Nothing said", "gain": " ", "changes": []},  # dropped: nothing to decide from
        "not a proposal",
        {"title": "Bigger cards", "gain": "", "changes": ["Cards fill the screen"], "size": "huge"},
        *[{"title": f"Extra {i}", "gain": "x", "size": "small"} for i in range(5)],
    ]
    assert MAX_PER_RUN == 1 and collect("nonsense") == []
    [(title, body, card)] = collect(raw)
    assert title == "Offline mode" and card == {
        "gain": "Cards work on hikes.", "changes": ["The deck opens offline", "A badge says so", "c", "d"], "saw": "No service worker.",
        "tradeoff": "A stale deck until reload.", "size": "medium", "plan": "Cache it.\n\nTest offline.",
    }  # fmt: skip
    assert body == (
        "Cards work on hikes.\n\n- The deck opens offline\n- A badge says so\n- c\n- d\n\n"
        "Seen: No service worker.\nTrade-off: A stale deck until reload.\nSize: medium.\n\nPlan:\nCache it.\n\nTest offline."
    )
    # No gain, no size it can't use: the changes alone are enough to decide from.
    assert collect(raw[1:]) == [("Bigger cards", "- Cards fill the screen", {"gain": "", "changes": ["Cards fill the screen"], "saw": "",
                                                                             "tradeoff": "", "size": "", "plan": ""})]  # fmt: skip

    def made(title, state, reason=""):
        return Proposal(1, "t", 1, "polish", title, "body", state, reason, None, "2026-10-01T00:00:00+00:00", None)

    listed = past([made("Dark mode", "rejected", "it's a  daytime\napp"), made("Streaks", "accepted"), made("Sounds", "open")])
    assert listed.splitlines() == [
        "- [polish] Dark mode — turned down: “it's a daytime app”",
        "- [polish] Streaks — accepted",
        "- [polish] Sounds — not decided yet",
    ]
    assert past([]) == "(none yet: these are the first)"


# --- intake -------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, slug",
    [("Tree Cards", "tree-cards"), ("  Hello, World!! ", "hello-world"), ("x", "xapp"), ("", "project"), ("a" * 40, "a" * 31)],
)
def test_slugify(text, slug):
    assert intake.slugify(text) == slug
    assert intake.valid_slug(slug)


@pytest.mark.parametrize("slug", ["golem", "-x", "x", "ab-", "UPPER", "a_b", "a" * 32])
def test_invalid_slugs(slug):
    assert not intake.valid_slug(slug)


def test_unique_slug():
    taken = {"trees", "trees-2", "golem-app-2"}

    async def is_taken(slug):
        return slug in taken

    assert asyncio.run(intake.unique_slug("oaks", is_taken)) == "oaks"
    assert asyncio.run(intake.unique_slug("trees", is_taken)) == "trees-3"
    assert asyncio.run(intake.unique_slug("golem", is_taken)) == "golem-app-3"


MIMIC = About("mimic", "Tabletop data in, cards out", False, True, "# mimic\n\nTabletop data in, visual outputs out. $words stays.\n")


def adopt_triage(tmp_path, script, words="cards for my D&D table, use sonnet"):
    from golem.harness import FakeHarness

    harness = FakeHarness(script)
    brief = asyncio.run(intake.adopt_triage(
        harness, REPO / "prompts" / "adopt.md", "mimic", words, MIMIC, tmp_path, tmp_path / "log.gz", {}, ["Game"]
    ))  # fmt: skip
    return brief, harness.calls


def test_an_adopted_repos_brief_puts_the_architects_words_first(tmp_path):
    verdict = {"name": "Mimic", "summary": "Printable cards for a D&D table.", "tag": "none", "mode": "unspecified",
               "model": "sonnet", "effort": "unspecified"}  # fmt: skip
    brief, [call] = adopt_triage(tmp_path, [verdict])
    assert brief == intake.Brief("Mimic", "mimic", "Printable cards for a D&D table.", model="sonnet")
    assert (call.model, call.label) == ("haiku", "adopt")
    assert "slug" not in call.schema["properties"] and "slug" not in call.schema["required"]
    assert "cards for my D&D table, use sonnet" in call.prompt and "Tabletop data in, cards out" in call.prompt
    assert "outputs out. $words stays." in call.prompt  # filled in one pass: the README's own text stays as it is


def test_an_adopted_repos_brief_without_a_model(tmp_path):
    from golem.harness import RunResult

    brief, _ = adopt_triage(tmp_path, [RunResult("error", error="boom")], words="")
    assert brief == intake.Brief("mimic", "mimic", "Tabletop data in, cards out")  # the README's heading, the description
    brief, _ = adopt_triage(tmp_path, [RunResult("error", error="boom")], words="my card printer")
    assert brief.summary == "my card printer"  # the Architect's words win
    bare = intake.adopt_fallback("card-shop", "", About("card-shop", "", False, True, "Prints cards.\n"))
    assert (bare.name, bare.summary) == ("Card Shop", "Prints cards.")


# --- job titles ----------------------------------------------------------------


def test_a_models_title_is_tidied():
    assert plan.clean_title(" “Library  View\nRedesign.” ") == "Library View Redesign"
    assert plan.clean_title(None) == plan.clean_title("  ") == ""
    long = plan.clean_title("Word " * 30)
    assert len(long) == plan.TITLE_CHARS and long.endswith("…")


def test_a_job_without_a_title_goes_by_its_request(tmp_path):
    store = Store(tmp_path / "db")
    store.add_project("mimic", "Mimic", "s")
    titled = store.add_job("mimic", "change", "I'd like you to make it a grid", "feature", title="Grid Layout")
    adopted = store.add_job("mimic", "adopt", "!adopt mimic cards for my table", "adopt")
    rambling = store.add_job("mimic", "change", "so basically " * 10 + "\nand more", "feature")
    assert plan.title(titled) == "Grid Layout"
    assert plan.title(adopted) == "cards for my table"  # not the command
    assert len(plan.title(rambling)) == plan.TITLE_CHARS and plan.title(rambling).endswith("…")


# --- options ------------------------------------------------------------------

PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x01\x86\x00\x00\x03\x4c rest of it"  # 390 x 844


def test_collect_keeps_files_in_the_checkout_and_copies_the_first_pictures(tmp_path):
    checkout, dest = tmp_path / "repo", tmp_path / "state"
    a = checkout / "docs/options/job-7/a"
    a.mkdir(parents=True)
    for name in ("1.png", "2.PNG", "3.jpg", "4.webp"):
        (a / name).write_bytes(PNG)
    (a / "hero.css").write_text("body {}")
    (a / "huge.png").write_bytes(b"x" * (options.MAX_IMAGE_BYTES + 1))
    (tmp_path / "secret.png").write_bytes(PNG)
    (a / "link.png").symlink_to(tmp_path / "secret.png")
    (checkout / ".git").mkdir()
    (checkout / ".git/config.png").write_bytes(PNG)
    raw = [
        {"title": "Round", "description": "Soft.", "files": [
            "docs/options/job-7/a/huge.png", "docs/options/job-7/a/1.png", "docs/options/job-7/a/hero.css", "../secret.png",
            "docs/options/job-7/a/link.png", ".git/config.png", "docs/options/job-7/a/2.PNG", "docs/options/job-7/a/3.jpg",
            "docs/options/job-7/a/4.webp", "docs/options/job-7/a/missing.png",
        ]},
        "nonsense",
        {"title": "", "description": "No files.", "files": []},
    ]  # fmt: skip
    made = options.collect(raw, checkout, dest, "12")
    assert [(o.letter, o.title) for o in made] == [("A", "Round"), ("B", "Option B")]
    a_files = ["huge.png", "1.png", "hero.css", "2.PNG", "3.jpg", "4.webp"]
    assert made[0].files == [f"docs/options/job-7/a/{name}" for name in a_files]
    assert made[0].images == ["12-a-1.png", "12-a-2.png", "12-a-3.jpg"]  # the first three that aren't too big
    assert (dest / "12-a-2.png").read_bytes() == PNG and sorted(p.name for p in dest.iterdir()) == made[0].images
    assert made[0].where == "docs/options/job-7/a/" and made[1].where == ""
    assert all(options.is_image(name) for name in made[0].images)
    assert not any(options.is_image(name) for name in ("../12-a-1.png", "12-a-1.svg", "golem.db", "x-a-1.png"))


def test_collect_design_keeps_a_doc_that_runs_nothing_and_its_shared_pages(tmp_path):
    checkout, dest = tmp_path / "repo", tmp_path / "state"
    rounds = checkout / "docs/design/rounds/job-7/round-1"
    rounds.mkdir(parents=True)
    (rounds / "doc.html").write_text("<!doctype html><style>body{}</style><section class=page>Directions</section>")
    for n in range(1, 6):
        (rounds / f"p{n}.png").write_bytes(PNG)
    raw = {
        "doc": "docs/design/rounds/job-7/round-1/doc.html",
        "pages": ["../secret.png", *(f"docs/design/rounds/job-7/round-1/p{n}.png" for n in range(1, 6))],
        "questions": ["Wordmark:   Oxanium or Zilla Slab?", "", "Icon: Granite or Kiln?"],
        "recommendation": "B, with Oxanium and the Kiln icon.",
    }
    design, problem = options.collect_design(raw, checkout, dest, "12")
    assert problem == "" and (design.doc, design.source) == ("12-doc.html", "docs/design/rounds/job-7/round-1/doc.html")
    assert design.pages == ["12-p-1.png", "12-p-2.png", "12-p-3.png", "12-p-4.png"]  # the first four
    assert design.questions == ["Wordmark: Oxanium or Zilla Slab?", "Icon: Granite or Kiln?"]
    assert (dest / "12-doc.html").read_text().startswith("<!doctype html>")
    assert options.is_doc("12-doc.html") and options.is_image("12-p-1.png")
    assert not any(options.is_doc(name) for name in ("12-doc.htm", "../12-doc.html", "x-doc.html", "12-doc.html.png"))

    def problem_with(doc: str, text: str | bytes = "<p>hi</p>") -> str:
        path = checkout / doc
        path.write_bytes(text) if isinstance(text, bytes) else path.write_text(text)
        return options.collect_design({"doc": doc}, checkout, tmp_path / "other", "13")[1]

    assert "has a <script>" in problem_with("a.html", "<p>hi</p><SCRIPT>fetch('/act')</SCRIPT>")
    assert "has a <script>" in problem_with("b.html", "<meta http-equiv=refresh content='0;url=/act'>")
    assert "isn't an HTML file" in problem_with("c.pdf")
    assert "is over 10 MB" in problem_with("d.html", b"x" * (options.MAX_DOC_BYTES + 1))
    assert "returned no doc" in options.collect_design({"doc": "../outside.html"}, checkout, dest, "14")[1]
    assert not (tmp_path / "other").exists()  # nothing copied for a doc it refused
    skipped, problem = options.collect_design({"skip": "They said keep the look."}, checkout, dest, "15")
    assert (skipped.skip, skipped.doc, problem) == ("They said keep the look.", "", "")


@pytest.mark.parametrize(
    "reply, more, picked",
    [
        ("B", False, ["B"]),
        ("b.", False, ["B"]),
        ("Option c", False, ["C"]),
        ("B, but bigger eyes", False, ["B"]),
        ("A mix of B and C", False, []),  # "A" the word, not the option: the next step reads it all
        ("E", False, []),  # not one of them
        ("none of these, try more pastel", True, []),
        ("show me some other options", True, []),
        ("the pastel one but with more contrast", False, []),
    ],
)
def test_replies_to_options_without_a_model(reply, more, picked):
    assert options.plain_reply(reply, ["A", "B", "C"]) == options.Reply(more, picked)


@pytest.mark.parametrize(
    "text, wants",
    [
        ("i'd like to decide on a new art style, show me 3 that are more chibi", True),
        ("give me some options for the logo and I'll pick", True),
        ("mock up a couple of layouts so I can choose", True),
        ("make the hero more chibi", False),
        ("add a quiz mode", False),
    ],
)
def test_asking_for_options_without_a_model(text, wants):
    assert options.asks_for_options(text) is wants


@pytest.mark.parametrize(
    "text, kind",
    [
        ("give it a design pass", "design"),
        ("redesign it so it feels like a field guide", "design"),
        ("it needs a new look and a logo", "design"),
        ("show me some logo options and I'll pick", "options"),
        ("make the button blue", "change"),
        ("why is the header grey?", "question"),
    ],
)
def test_what_a_message_asks_for_without_a_model(golem, text, kind):
    from dataclasses import replace

    fake = replace(golem.settings, harness="fake")
    kinds = golem.bot.kinds()
    assert asyncio.run(options.read_request(golem.harness, fake, text, kinds, fallback="change")) == [options.Request(kind, "")]


KINDS = [
    options.Kind("change", False, ""),
    options.Kind("question", True, ""),
    options.Kind("options", False, "", asks_you=True),
    options.Kind("design", False, "", asks_you=True),
]


def test_a_message_of_one_kind_is_one_job_of_all_its_words():
    one = {"jobs": [{"workflow": "change", "title": "Dark Mode", "words": "add dark mode"}]}
    assert options.pieces(one, KINDS) == [options.Request("change", "Dark Mode")]
    # Two changes are still one change job, never split however unrelated
    two = {"jobs": [{"workflow": "change", "title": "Dark Mode", "words": "add dark mode"},
                    {"workflow": "change", "title": "Typo", "words": "fix the typo"}]}  # fmt: skip
    assert options.pieces(two, KINDS) == [options.Request("change", "Dark Mode")]
    # Something golem has no workflow for is dropped; nothing it has is no job at all
    odd = {"jobs": [{"workflow": "nope", "title": "X", "words": "x"}, {"workflow": "question", "title": "Why", "words": "why?"}]}
    assert options.pieces(odd, KINDS) == [options.Request("question", "Why")]
    assert options.pieces({"jobs": [{"workflow": "nope", "title": "X", "words": "x"}]}, KINDS) == []
    assert options.pieces({}, KINDS) == []


def test_a_message_of_several_kinds_is_a_job_each_in_golems_order():
    verdict = {"jobs": [
        {"workflow": "change", "title": "Faster Timer", "words": "make the timer 30 seconds"},
        {"workflow": "options", "title": "Chibi Cards", "words": "show me three chibi card styles"},
        {"workflow": "question", "title": "Which Model", "words": "what model did the mvp use?"},
        {"workflow": "change", "title": "Bigger Buttons", "words": "and bigger buttons"},
    ]}  # fmt: skip
    assert options.pieces(verdict, KINDS) == [
        options.Request("question", "Which Model", "what model did the mvp use?"),  # answers in minutes
        options.Request("options", "Chibi Cards", "show me three chibi card styles"),  # waits on the Architect's pick
        options.Request("change", "Faster Timer", "make the timer 30 seconds\n\nand bigger buttons"),  # every change in one
    ]


def test_a_split_without_words_for_each_is_the_job_that_builds():
    verdict = {"jobs": [{"workflow": "question", "title": "Why Slow", "words": "why is it slow?"},
                        {"workflow": "change", "title": "Speed It Up", "words": ""}]}  # fmt: skip
    assert options.pieces(verdict, KINDS) == [options.Request("change", "Speed It Up")]


def test_what_a_pick_tells_the_next_step():
    found = [options.Option("A", "Round", "", ["docs/o/a/1.png", "docs/o/a/x.css"], []), options.Option("B", "Ink", "", ["docs/o/b.png"], [])]
    assert options.picked(options.Reply(False, ["B"]), found, "b please") == "You picked B (Ink). You said: “b please”. Files: docs/o/b.png."
    assert options.picked(options.Reply(False, ["A", "B"]), found, "") == (
        "You picked A (Round) and B (Ink). Files: A in docs/o/a/; B in docs/o/b.png."
    )
    assert options.picked(options.Reply(False, []), found, "you choose") == (
        "You didn't pick one option, so the next step decides from what you said. You said: “you choose”."
    )


def test_what_another_round_tells_the_next_step():
    found = [options.Option("A", "Field guide", "", ["docs/r/a/1.png"], []), options.Option("B", "Arcade", "", [], [])]
    assert options.again(options.Reply(True, ["A"]), found, "a but more icons", True) == (
        "You settled on A (Field guide) (docs/r/a/1.png) and asked for another round: “a but more icons”"
    )
    assert options.again(options.Reply(True, []), found, "warmer", True) == "You asked for another round: “warmer”"
    assert options.again(options.Reply(True, []), found, "none of these", False) == "You asked for other options: “none of these”"
    assert options.plain_reply("another round please", ["A", "B"]) == options.Reply(True, [])  # without a model
    assert options.plain_reply("different directions", ["A", "B"]).more


def test_a_pick_is_about_the_round_just_before_it():
    one = [{"letter": x, "title": x, "description": "", "files": [], "images": []} for x in "AB"]
    first = Step(1, 1, 2, "agent", "options", options=one)
    second = Step(3, 1, 4, "agent", "options", state="skipped")  # another round, skipped from the status page
    picks = [Step(2, 1, 3, "choose", "choose"), Step(4, 1, 5, "choose", "choose")]
    steps = [first, picks[0], second, picks[1]]
    assert options.shown(steps, picks[0]) == (first, [options.Option(**o) for o in one])
    assert options.shown(steps, picks[1]) == (second, [])  # not round one's again
    assert options.shown(steps, first)[0] is first and options.shown(steps, Step(5, 1, 6, "agent", "change")) == (None, [])


def test_the_doc_renderer_renders_in_the_sandbox_golem_serves_docs_in():
    from golem.web import DOC_POLICY

    tool = (REPO / "golem/tools/golem-render-doc.mjs").read_text()
    assert f'const POLICY = "{DOC_POLICY}";' in tool  # what a worker sees is what the Architect sees
    assert f"MAX_BYTES = {options.MAX_IMAGE_BYTES // 2**20} * 1024 * 1024" in tool


def test_every_worker_tool_is_installed():
    dockerfile = (REPO / "golem/Dockerfile").read_text()
    for tool in sorted((REPO / "golem/tools").glob("golem-*.mjs")):
        assert f"golem/tools/{tool.name} /usr/local/bin/{tool.stem}" in dockerfile, tool.name


def test_golem_screenshot_says_what_it_takes():
    tool = (REPO / "golem/tools/golem-screenshot.mjs").read_text()
    usage = tool.split("const USAGE = `", 1)[1].split("`;", 1)[0]
    skill = (REPO / "skills/browser.md").read_text()
    flags = re.findall(r'^\s+"?([a-z-]+)"?: \{ type:', tool, re.M)  # parseArgs' options
    assert {"dark", "cookie", "storage-state", "local-storage", "help"} <= set(flags)
    for flag in flags:  # in its --help, and in the skill workers read
        assert f"--{flag}" in usage and f"--{flag}" in skill, flag


# --- reading Claude Code's result ---------------------------------------------


def result(**fields):
    return {"type": "result", "subtype": "success", "is_error": False, "session_id": "s", "num_turns": 4,
            "total_cost_usd": 0.5, "usage": {"input_tokens": 10, "cache_read_input_tokens": 90, "output_tokens": 7},
            **fields}  # fmt: skip


def test_interpret_verdict():
    r = interpret(result(structured_output={"verdict": "done", "message": "hi"}), None, 0)
    assert (r.outcome, r.verdict, r.session_id) == ("verdict", {"verdict": "done", "message": "hi"}, "s")
    assert r.usage == {"num_turns": 4, "cost_usd": 0.5, "input_tokens": 100, "output_tokens": 7}


@pytest.mark.parametrize(
    "fields, outcome",
    [
        ({"subtype": "error_max_turns", "is_error": True}, "max_turns"),
        ({"is_error": True, "result": "Claude usage limit reached. Your limit will reset at 5pm"}, "limit"),
        ({"is_error": True, "api_error_status": 429, "result": "x"}, "limit"),
        ({"is_error": True, "result": "API Error: 500"}, "error"),
        ({"structured_output": {"verdict": "maybe", "message": ""}}, "error"),
        ({}, "error"),
    ],
)
def test_interpret_failures(fields, outcome):
    assert interpret(result(**fields), None, 1).outcome == outcome


def test_a_run_that_goes_on_after_background_tasks_counts_every_stretch():
    """As cl-trees' review did (job 84): it hit its turn cap, a background task woke it, and it went on
    to finish. Each result line has its own stretch's turns and tokens; cost and API time run on."""
    capped = result(subtype="error_max_turns", is_error=True, num_turns=151, total_cost_usd=9.22, duration_api_ms=755231,
                    usage={"input_tokens": 308, "cache_creation_input_tokens": 297066, "cache_read_input_tokens": 28092208, "output_tokens": 61135})
    done = result(num_turns=19, total_cost_usd=10.47, duration_api_ms=837854, structured_output={"verdict": "done", "message": "ok"},
                  usage={"input_tokens": 34, "cache_creation_input_tokens": 18535, "cache_read_input_tokens": 4911688, "output_tokens": 5846})
    r = interpret(merge_results([capped, done]), None, 0)
    assert (r.outcome, r.verdict["verdict"]) == ("verdict", "done")  # judged by how it ended
    assert r.usage == {"num_turns": 170, "cost_usd": 10.47, "input_tokens": 308 + 297066 + 28092208 + 34 + 18535 + 4911688, "output_tokens": 61135 + 5846}
    assert merge_results([done]) is done and merge_results([]) is None


def test_interpret_without_a_result():
    assert interpret(None, "s", 1, "You've hit your usage limit").outcome == "limit"
    r = interpret(None, "s", 1, "segfault")
    assert (r.outcome, r.error) == ("error", "claude exited 1 without a result: segfault")


def test_a_run_killed_for_memory_says_so_with_its_last_command():
    """Jobs 55, 65, 68 and 73's runs: killed at golem's memory cap while running a test suite,
    with nothing on stderr, so each retry started over and ran the same suite again."""
    r = interpret(None, "s", -9, "", killed=2, command="npx playwright test", cap=1536 * 2**20)
    assert (r.outcome, r.session_id) == ("error", "s")
    assert r.error == ("killed out of memory: golem's 1.5 GB memory cap (GOLEM_MEM_LIMIT) was full; "
                       "2 processes killed. The last command was `npx playwright test`")  # fmt: skip
    assert interpret(None, "s", -6, killed=1, command="bin/test").error.startswith(
        "killed out of memory: golem's memory cap (GOLEM_MEM_LIMIT) was full; 1 process killed. The last command was `bin/test`")
    assert interpret(None, "s", 137, killed=1).error.endswith("1 process killed. It hadn't run a command yet")
    # No kill counted (outside a container, or killed some other way): as before.
    assert interpret(None, "s", -9, "", killed=0, command="bin/test").error == "claude exited -9 without a result: "
    assert interpret(None, "s", 1, "segfault", killed=3).error == "claude exited 1 without a result: segfault"  # it exited itself


def test_a_run_reads_the_kill_count_before_and_after(tmp_path, monkeypatch):
    counts = iter([58, 60])
    monkeypatch.setattr(config, "oom_kills", lambda: next(counts))
    monkeypatch.setattr(config, "memory_cap", lambda: 2**30)
    binary = tmp_path / "claude"
    binary.write_text(f"#!{sys.executable}\nimport json, os, signal, sys\nsys.stdin.read()\n"
                      'print(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "pytest -n 8"}}]}}), flush=True)\n'
                      "os.kill(os.getpid(), signal.SIGKILL)\n")  # fmt: skip
    binary.chmod(binary.stat().st_mode | stat.S_IEXEC)
    r = asyncio.run(
        ClaudeHarness(str(binary)).run(cwd=tmp_path, prompt="x", model="haiku", max_turns=5, log_path=tmp_path / "log.jsonl.gz", env={})
    )
    assert r.error == "killed out of memory: golem's 1 GB memory cap (GOLEM_MEM_LIMIT) was full; 2 processes killed. The last command was `pytest -n 8`"


FAKE_CLAUDE = """#!{python}
import json, sys
prompt = sys.stdin.read()
print(json.dumps({{"type": "system", "subtype": "init", "session_id": "sess-1"}}))
print(json.dumps({{"type": "assistant", "message": {{"content": [{{"type": "text", "text": "working"}}]}}}}))
print(json.dumps({{"type": "result", "subtype": "success", "is_error": False, "num_turns": 2,
                  "structured_output": {{"verdict": "done", "message": "argv=" + " ".join(sys.argv[1:]) + " prompt=" + prompt}}}}))
"""


def test_claude_harness_runs_the_cli(tmp_path):
    binary = tmp_path / "claude"
    binary.write_text(FAKE_CLAUDE.format(python=sys.executable))
    binary.chmod(binary.stat().st_mode | stat.S_IEXEC)
    log_path = tmp_path / "logs" / "001-spec.jsonl.gz"

    r = asyncio.run(
        ClaudeHarness(str(binary)).run(
            cwd=tmp_path, prompt="build it", model="sonnet", max_turns=60, log_path=log_path, env={}, resume="old"
        )
    )
    assert (r.outcome, r.session_id) == ("verdict", "sess-1")
    message = r.verdict["message"]
    assert "-p --output-format stream-json --verbose --model sonnet --max-turns 60 --permission-mode bypassPermissions" in message
    assert "--setting-sources project,local" in message  # never user-level settings a run before it left (memory.py)
    assert "--resume old" in message and message.endswith("prompt=build it")
    assert "--settings" not in message  # no inbox, no hook
    with gzip.open(log_path, "rt") as f:
        assert [json.loads(line)["type"] for line in f] == ["system", "assistant", "result"]


def test_a_run_with_an_inbox_hears_notes_after_each_tool_call(tmp_path):
    binary = tmp_path / "claude"
    binary.write_text(FAKE_CLAUDE.format(python=sys.executable))
    binary.chmod(binary.stat().st_mode | stat.S_IEXEC)
    r = asyncio.run(
        ClaudeHarness(str(binary)).run(
            cwd=tmp_path, prompt="x", model="sonnet", max_turns=5, log_path=tmp_path / "log.jsonl.gz", env={"GOLEM_INBOX": str(tmp_path / "in")}
        )
    )
    assert f"--settings {json.dumps(HOOKS)}" in r.verdict["message"]
    assert HOOKS["hooks"]["PostToolUse"][0]["hooks"][0]["command"] == "golem inbox"


def test_the_inbox_hands_each_note_over_once_and_says_which_were_heard(tmp_path, capsys):
    folder = tmp_path / "inbox"
    assert not inbox.post(folder, 1, "too early") and inbox.close(folder) == []  # no run: nothing to hear it
    inbox.open_(folder)
    assert inbox.post(folder, 7, "the API is v2 now") and inbox.post(folder, 12, "skip the logo\nit's coming")
    assert cli.main(["inbox"], env={"GOLEM_INBOX": str(folder)}) == 0
    said = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert said["hookEventName"] == "PostToolUse"
    context = said["additionalContext"]
    assert context.startswith(inbox.HEADING) and context.endswith("> the API is v2 now\n\n> skip the logo\n> it's coming")
    assert cli.main(["inbox"], env={"GOLEM_INBOX": str(folder)}) == 0 and capsys.readouterr().out == ""  # once each
    assert cli.main(["inbox"], env={}) == 0 and capsys.readouterr().out == ""  # outside a step: quietly nothing
    inbox.post(folder, 13, "after the last tool call")
    assert inbox.close(folder) == [7, 12] and not folder.exists()  # 13 wasn't heard: the next step gets it


LEAVES_SOMETHING_RUNNING = """#!{python}
import json, subprocess, sys
sys.stdin.read()
left = subprocess.Popen(["sleep", "300"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
print(json.dumps({{"type": "result", "subtype": "success", "is_error": False, "num_turns": 1,
                  "structured_output": {{"verdict": "done", "message": str(left.pid)}}}}))
"""


def test_what_a_run_leaves_running_is_stopped_when_it_ends(tmp_path):
    binary = tmp_path / "claude"
    binary.write_text(LEAVES_SOMETHING_RUNNING.format(python=sys.executable))
    binary.chmod(binary.stat().st_mode | stat.S_IEXEC)
    r = asyncio.run(
        ClaudeHarness(str(binary)).run(
            cwd=tmp_path, prompt="serve it", model="sonnet", max_turns=5, log_path=tmp_path / "log.jsonl.gz",
            env={"PATH": os.environ["PATH"], "GOLEM_TMP": str(tmp_path)},
        )  # fmt: skip
    )
    left = int(r.verdict["message"])
    for _ in range(200):  # a dev server it forgot would hold its port for the next worker
        try:
            os.kill(left, 0)
        except ProcessLookupError:
            return
        time.sleep(0.01)
    os.kill(left, signal.SIGKILL)
    raise AssertionError("the process the run left behind is still running")


GOES_ON_AFTER_ITS_VERDICT = """#!{python}
import json, sys, time
sys.stdin.read()
def say(event):
    print(json.dumps(event), flush=True)
say({{"type": "system", "subtype": "init", "session_id": "sess-2"}})
say({{"type": "assistant", "message": {{"id": "m1", "usage": {{"input_tokens": 5, "cache_read_input_tokens": 95, "output_tokens": 3}},
     "content": [{{"type": "tool_use", "id": "v1", "name": "StructuredOutput", "input": {{"verdict": "blocked", "message": "first"}}}}]}}}})
say({{"type": "user", "message": {{"content": [{{"type": "tool_result", "tool_use_id": "v1", "is_error": True, "content": "bad"}}]}}}})
say({{"type": "assistant", "message": {{"id": "m2", "usage": {{"input_tokens": 1, "output_tokens": 4}},
     "content": [{{"type": "tool_use", "id": "v2", "name": "StructuredOutput", "input": {{"verdict": "done", "message": "built it"}}}}]}}}})
say({{"type": "user", "message": {{"content": [{{"type": "tool_result", "tool_use_id": "v2", "content": "Structured output provided successfully"}}]}}}})
time.sleep(300)  # a watch it started, still pending: Claude Code waits on it before its result
"""


def test_a_run_that_goes_on_after_its_verdict_is_ended(tmp_path):
    binary = tmp_path / "claude"
    binary.write_text(GOES_ON_AFTER_ITS_VERDICT.format(python=sys.executable))
    binary.chmod(binary.stat().st_mode | stat.S_IEXEC)
    started = time.monotonic()
    r = asyncio.run(
        ClaudeHarness(str(binary), grace=0.3).run(
            cwd=tmp_path, prompt="build it", model="haiku", max_turns=5, log_path=tmp_path / "log.jsonl.gz", env={"PATH": os.environ["PATH"]}
        )
    )
    assert time.monotonic() - started < 15
    assert (r.outcome, r.verdict, r.session_id) == ("verdict", {"verdict": "done", "message": "built it"}, "sess-2")  # the one it took
    assert r.usage == {"num_turns": 2, "cost_usd": None, "input_tokens": 101, "output_tokens": 7}  # no cost: Claude Code never said


def test_an_event_whose_message_is_a_string_is_read_past():
    """As job 141's change run sent (run 338): Claude Code denied a command, in an event whose
    message is a string. Reading it ended the run, 26 turns in."""
    taken = Taken()
    taken.read({"type": "system", "subtype": "permission_denied", "message": "Dangerous rm operation detected: rm -rf $TMPDIR/$out"})
    taken.read({"type": "assistant", "message": {"id": "m1", "usage": {"input_tokens": 5, "output_tokens": 3}, "content": [{"type": "text", "text": "on it"}]}})
    taken.read({"type": "user", "message": "not an object either"})
    assert taken.usage == {"m1": {"input_tokens": 5, "output_tokens": 3}} and taken.verdict is None


def test_the_last_command_a_run_ran_is_kept():
    """For a run the kernel kills for memory: what it was running, by itself or a subagent."""
    def bash(cmd: str, parent: str | None = None) -> dict:
        return {"type": "assistant", "parent_tool_use_id": parent,
                "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": cmd}}]}}  # fmt: skip

    taken = Taken()
    assert taken.command == ""
    taken.read(bash("bin/test"))
    taken.read({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": "x"}}]}})
    assert taken.command == "bin/test"
    taken.read(bash("cd web &&\n  npx playwright test", parent="toolu_1"))  # a subagent's
    assert taken.command == "cd web && npx playwright test"
    taken.read(bash("echo " + "x" * 400))
    assert len(taken.command) == 200 and taken.command.endswith("…")


def test_workers_get_no_monitor(tmp_path):
    binary = tmp_path / "claude"
    binary.write_text(FAKE_CLAUDE.format(python=sys.executable))
    binary.chmod(binary.stat().st_mode | stat.S_IEXEC)
    r = asyncio.run(
        ClaudeHarness(str(binary)).run(cwd=tmp_path, prompt="x", model="haiku", max_turns=5, log_path=tmp_path / "log.jsonl.gz", env={})
    )
    assert "--disallowedTools Monitor" in r.verdict["message"]  # its watches keep a headless run alive after its verdict


# --- deployer client ----------------------------------------------------------


def deployer(handler) -> DeployerClient:
    client = httpx.AsyncClient(
        base_url="http://deployer:8000", headers={"X-Deployer-Secret": "s"}, transport=httpx.MockTransport(handler)
    )
    return DeployerClient("http://deployer:8000", "s", "admin", client)


def test_deployer_client_deletes_with_the_admin_secret():
    seen = []

    def handler(request):
        seen.append(request.headers.get("x-deployer-admin-secret"))
        if json.loads(request.content)["slug"] == "never":
            return httpx.Response(422, json={"ok": False, "reasons": ["`never` has not been deployed"]})
        if json.loads(request.content)["slug"] == "off":
            return httpx.Response(403, json={"ok": False, "reasons": ["deleting is off: DEPLOYER_ADMIN_SECRET is not set"]})
        return httpx.Response(200, json={"ok": True, "deleted": "trees"})

    d = deployer(handler)
    asyncio.run(d.delete("trees"))
    asyncio.run(d.delete("never"))  # nothing to delete is fine
    with pytest.raises(DeployerError, match="^deleting is off: DEPLOYER_ADMIN_SECRET is not set$"):
        asyncio.run(d.delete("off"))
    assert seen == ["admin"] * 3


def test_deployer_client_validates_a_commit():
    seen = []

    def handler(request):
        seen.append((request.url.path, json.loads(request.content)))
        if json.loads(request.content)["slug"] == "bad":
            return httpx.Response(422, json={"ok": False, "reasons": ["service `web`: `ports` is not allowed", "a memory limit is required"]})
        if json.loads(request.content)["slug"] == "down":
            return httpx.Response(502, json={"ok": False, "error": "GitHub returned 401 reading deploy/compose.yml"})
        return httpx.Response(200, json={"ok": True, "services": ["web"], "public_service": "web", "port": 80})

    d = deployer(handler)
    assert asyncio.run(d.validate("mimic", "a" * 40)).ok
    found = asyncio.run(d.validate("bad", "a" * 40))
    assert (found.ok, found.problem) == (False, "service `web`: `ports` is not allowed\na memory limit is required")
    with pytest.raises(DeployerError, match="^GitHub returned 401"):  # not the project's fault
        asyncio.run(d.validate("down", "a" * 40))
    assert seen[0] == ("/validate", {"slug": "mimic", "sha": "a" * 40})


def test_deployer_client_lists_projects():
    d = deployer(lambda request: httpx.Response(200, json={"ok": True, "projects": ["hello", "trees"]}))
    assert asyncio.run(d.projects()) == ["hello", "trees"]
    d = deployer(lambda request: httpx.Response(500, text="boom"))
    with pytest.raises(DeployerError, match="^the deployer said 500$"):
        asyncio.run(d.projects())


# --- store --------------------------------------------------------------------


def test_store_inserts_steps_in_order(tmp_path):
    store = Store(tmp_path / "db")
    store.add_project("trees", "Trees", "s")
    job = store.add_job("trees", "new", "idea", "standard")
    store.add_steps(job.id, [Step(0, job.id, 0, kind, kind) for kind in ("setup", "checks", "deploy")])
    store.add_steps(job.id, [Step(0, job.id, 0, "agent", "fix", 150, problem="CI failed"), Step(0, job.id, 0, "push", "push")], after=2)
    steps = store.steps(job.id)
    assert [(s.position, s.name) for s in steps] == [(1, "setup"), (2, "checks"), (3, "fix"), (4, "push"), (5, "deploy")]
    assert (steps[2].max_turns, steps[2].problem, steps[2].state, steps[2].links) == (150, "CI failed", "pending", {})
    assert store.update_step(steps[0].id, links={"repo": "https://x"}).links == {"repo": "https://x"}


def test_store_delete_project_leaves_other_projects_alone(tmp_path):
    store = Store(tmp_path / "db")
    for slug in ("trees", "birds"):
        store.add_project(slug, slug.title(), "s")
        job = store.add_job(slug, "new", "idea", "standard")
        store.add_note(job.id, f"note for {slug}")
        store.start_run(job.id, "spec", "opus/high", "log")
    assert store.delete_project("trees") == [1]
    assert [p.slug for p in store.projects()] == ["birds"]
    assert [j.slug for j in store.jobs()] == ["birds"]
    assert [r["job_id"] for r in store.runs()] == [2]
    assert store.pending_notes(1) == [] and store.pending_notes(2) == [(2, "note for birds")]


def test_notes_aimed_at_one_block_are_for_it_alone(tmp_path):
    store = Store(tmp_path / "db")
    store.add_project("trees", "Trees", "s")
    job = store.add_job("trees", "new", "idea", "standard")
    store.add_steps(job.id, [Step(0, job.id, 0, "agent", name, node_id=name) for name in ("design", "buildout")])
    design, buildout = store.steps(job.id)
    store.add_note(job.id, "the score is broken")
    store.aim_notes_at(job.id, [i for i, _ in store.pending_notes(job.id)], "buildout")
    assert store.pending_notes(job.id) == [] and store.pending_notes(job.id, design.id, "design") == []
    assert [text for _, text in store.pending_notes(job.id, buildout.id, "buildout")] == ["the score is broken"]
    store.add_note(job.id, "for the step itself", step_id=design.id)
    assert [text for _, text in store.pending_notes(job.id, design.id, "design")] == ["for the step itself"]


# --- golem-deploy ------------------------------------------------------------


def test_deploy_cli_is_scoped_to_the_job_project(monkeypatch):
    calls = []
    monkeypatch.setattr(deploy_cli, "call", lambda method, path, body=None: calls.append((method, path, body)) or 0)
    monkeypatch.setenv("GOLEM_SLUG", "trees")
    assert deploy_cli.main(["status"]) == 0
    assert deploy_cli.main(["logs", "web", "50"]) == 0
    assert deploy_cli.main(["stop"]) == 2
    assert deploy_cli.main(["deploy", "abc"]) == 2  # deploying is golem's own step
    assert calls == [
        ("GET", "/status?slug=trees", None),
        ("GET", "/logs?slug=trees&service=web&tail=50", None),
    ]
    monkeypatch.delenv("GOLEM_SLUG")
    assert deploy_cli.main(["status"]) == 2


# --- the golem command (cli.py) ----------------------------------------------


def test_golem_report_files_a_report_for_golem_to_read_after_the_run(tmp_path, capsys):
    from golem import cli

    path = tmp_path / "reports.jsonl"
    env = {"GOLEM_REPORTS": str(path), "GOLEM_RUN": "7"}
    assert cli.main(["report", "instructions", "costly", "skills/deploy.md says port 80; compose says 8080", "--detail", "lost 20 turns"], env) == 0
    assert "Filed." in capsys.readouterr().out
    [line] = path.read_text().splitlines()
    assert json.loads(line) == {"kind": "instructions", "impact": "costly", "summary": "skills/deploy.md says port 80; compose says 8080",
                                "detail": "lost 20 turns", "run": "7"}  # fmt: skip


def test_golem_report_says_what_it_wont_take(tmp_path, capsys, monkeypatch):
    from golem import cli

    path = tmp_path / "reports.jsonl"
    env = {"GOLEM_REPORTS": str(path), "GOLEM_RUN": "7"}
    assert cli.main(["report", "gripe", "minor", "x"], env) == 2
    # Later Python releases quote each choice (3.13.18 does, 3.13.11 doesn't).
    err = capsys.readouterr().err.replace("'", "")
    assert "invalid choice: gripe (choose from bug, instructions, environment, friction, wish)" in err
    assert cli.main(["report", "bug", "huge", "x"], env) == 2
    assert cli.main(["report", "bug", "minor", "two\nlines"], env) == 2
    assert "put the rest in --detail" in capsys.readouterr().err
    assert cli.main(["report", "bug", "minor", "x"], {}) == 1  # not in a step
    assert "only works inside one of golem's agent steps" in capsys.readouterr().err
    assert not path.exists()

    monkeypatch.setattr("sys.stdin", __import__("io").StringIO("from stdin\n" + "y" * 5000))
    assert cli.main(["report", "bug", "minor", "one", "--detail", "-"], env) == 0
    assert "cut to 4000 characters" in capsys.readouterr().out
    assert cli.main(["report", "wish", "minor", "two"], env) == 0
    assert cli.main(["report", "wish", "minor", "three"], env) == 1  # two a step
    assert "report only what cost you most" in capsys.readouterr().err
    assert cli.main(["report", "wish", "minor", "next step"], {**env, "GOLEM_RUN": "8"}) == 0
    assert [json.loads(line)["summary"] for line in path.read_text().splitlines()] == ["one", "two", "next step"]
    assert json.loads(path.read_text().splitlines()[0])["detail"].startswith("from stdin\nyyy")


def test_golem_deploy_is_golem_deploy(monkeypatch):
    from golem import cli

    calls = []
    monkeypatch.setattr(deploy_cli, "call", lambda method, path, body=None: calls.append((method, path)) or 0)
    monkeypatch.setenv("GOLEM_SLUG", "trees")
    assert cli.main(["deploy", "logs", "web", "50"], {}) == 0
    assert cli.main(["deploy", "deploy", "abc"], {}) == 2
    assert calls == [("GET", "/logs?slug=trees&service=web&tail=50")]


def test_golem_and_golem_deploy_run_golems_own_code_wherever_a_worker_is():
    dockerfile = (REPO / "golem/Dockerfile").read_text()
    for name, module in (("golem", "golem.cli"), ("golem-deploy", "golem.deploy_cli")):
        assert f"python -P -m {module} \"$@\"\\n' > /usr/local/bin/{name}" in dockerfile, name


def test_structured_output_with_a_custom_schema_is_not_a_verdict():
    """The bug that named a project after the first words of its dictation."""
    brief = {"name": "Leaf Peeper", "slug": "leaf-peeper", "summary": "s"}
    r = interpret(result(structured_output=brief), None, 0, verdict_expected=False)
    assert (r.outcome, r.verdict) == ("verdict", brief)
    assert interpret(result(structured_output=brief), None, 0).outcome == "error"


def test_a_summary_through_the_claude_harness(tmp_path):
    binary = tmp_path / "claude"
    binary.write_text(
        f"#!{sys.executable}\nimport json, sys\nsys.stdin.read()\n"
        "print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': False, 'structured_output':"
        " {'summary': 'Guess  the tree.', 'title': '“Tree Guessing Game.”'}}))\n"
    )
    binary.chmod(binary.stat().st_mode | stat.S_IEXEC)
    about = asyncio.run(
        intake.summarize(ClaudeHarness(str(binary)), REPO / "prompts" / "summary.md", "Leaf Peeper", "hey i would like a game where you guess the leaf",
                         cwd=tmp_path / "triage", log_path=tmp_path / "summary.jsonl.gz", env={})
    )  # fmt: skip
    assert about == intake.Summary("Guess the tree.", "Tree Guessing Game")


def test_older_databases_get_new_columns(tmp_path):
    import sqlite3

    db = sqlite3.connect(tmp_path / "old.db")
    db.execute(
        "CREATE TABLE projects (slug TEXT PRIMARY KEY, name TEXT NOT NULL, summary TEXT NOT NULL,"
        " mode TEXT NOT NULL DEFAULT 'standard', room_id TEXT UNIQUE, paused INTEGER NOT NULL DEFAULT 0,"
        " created_at TEXT NOT NULL)"
    )
    db.execute("INSERT INTO projects (slug, name, summary, created_at) VALUES ('hey', 'Hey', 's', 'now')")
    db.execute(
        "CREATE TABLE messages (id INTEGER PRIMARY KEY, channel TEXT NOT NULL, who TEXT NOT NULL, text TEXT NOT NULL,"
        " image TEXT, notify INTEGER NOT NULL DEFAULT 0, via TEXT NOT NULL DEFAULT 'old', at TEXT NOT NULL)"
    )
    db.execute("CREATE INDEX messages_by_channel ON messages (channel, id)")
    db.execute("INSERT INTO messages (channel, who, text, at) VALUES ('hey', 'riggy', 'hi', 'now')")
    db.execute(
        "CREATE TABLE jobs (id INTEGER PRIMARY KEY, slug TEXT NOT NULL, kind TEXT NOT NULL, request TEXT NOT NULL,"
        " playbook TEXT NOT NULL, phase INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL DEFAULT 'queued',"
        " priority INTEGER NOT NULL DEFAULT 0, resume_session TEXT, attempts INTEGER NOT NULL DEFAULT 0, retry_at TEXT,"
        " issue INTEGER, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)"
    )
    db.execute("INSERT INTO jobs (slug, kind, request, playbook, created_at, updated_at) VALUES ('hey', 'change', 'add a quiz', 'feature', 'now', 'now')")
    for kind, playbook in (("new", "standard"), ("change", "question"), ("change", "proposals"), ("adopt", "adopt")):
        db.execute("INSERT INTO jobs (slug, kind, request, playbook, created_at, updated_at) VALUES ('hey', ?, 'r', ?, 'now', 'now')", (kind, playbook))
    db.execute(
        "CREATE TABLE steps (id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL, position INTEGER NOT NULL, kind TEXT NOT NULL,"
        " name TEXT NOT NULL, max_turns INTEGER, state TEXT NOT NULL DEFAULT 'pending', summary TEXT, problem TEXT, error TEXT,"
        " links TEXT NOT NULL DEFAULT '{}', started_at TEXT, ended_at TEXT)"
    )
    db.execute("INSERT INTO steps (job_id, position, kind, name) VALUES (1, 1, 'agent', 'change')")
    db.commit()
    db.close()
    db = sqlite3.connect(tmp_path / "old.db")
    db.execute("ALTER TABLE projects ADD COLUMN model TEXT NOT NULL DEFAULT 'opus'")
    db.execute("ALTER TABLE projects ADD COLUMN effort TEXT NOT NULL DEFAULT 'high'")
    db.execute("INSERT INTO projects (slug, name, summary, effort, created_at) VALUES ('max', 'Max', 's', 'max', 'now')")
    db.commit()
    db.close()
    store = Store(tmp_path / "old.db")
    # Projects that named the old defaults now take each step's default; other choices stay.
    assert (store.project("hey").model, store.project("hey").effort) == ("", "")
    assert (store.project("max").model, store.project("max").effort) == ("", "max")
    store.update_project("hey", model="opus")
    assert Store(tmp_path / "old.db").project("hey").model == "opus"  # only once
    # Columns golem no longer uses are ignored, or dropped where they'd get in the way.
    store.add_message("hey", "golem", "hello")
    # What the Architect said was kept under the name golem's first owner went by.
    assert [(m.who, m.text) for m in store.messages("hey")] == [("architect", "hi"), ("golem", "hello")]
    assert "via" not in {r["name"] for r in store.db.execute("PRAGMA table_info(messages)")}
    # Jobs from before titles have none: they go by their request's first line.
    assert (store.job(1).title, plan.title(store.job(1))) == ("", "add a quiz")
    # Jobs from before start types get theirs from their kind and playbook.
    assert [store.job(i).start for i in range(1, 6)] == ["change", "new", "look", "propose", "adopt"]
    # Steps from before options and design rounds have none.
    [step] = store.steps(1)
    assert (step.options, step.design, step.optional) == ([], {}, False)
    store.update_step(step.id, design={"doc": "1-doc.html"})
    assert store.step(step.id).design == {"doc": "1-doc.html"}


def test_of_the_tags_cards_had_only_game_stays(tmp_path):
    import sqlite3

    db = sqlite3.connect(tmp_path / "old.db")
    db.execute(
        "CREATE TABLE projects (slug TEXT PRIMARY KEY, name TEXT NOT NULL, summary TEXT NOT NULL, mode TEXT NOT NULL DEFAULT"
        " 'standard', model TEXT NOT NULL DEFAULT '', effort TEXT NOT NULL DEFAULT '', paused INTEGER NOT NULL DEFAULT 0,"
        " created_at TEXT NOT NULL)"
    )
    db.execute(
        "CREATE TABLE cards (slug TEXT PRIMARY KEY, tagline TEXT NOT NULL, description TEXT NOT NULL, kind TEXT NOT NULL,"
        " tags TEXT NOT NULL DEFAULT '[]', image TEXT, updated_at TEXT NOT NULL)"
    )
    cards = {"trees": ("game", '["Game", "Trees"]'), "quiz": ("app", '["Game", "Quiz"]'), "garden": ("tool", '["Tool", "Gardening"]')}
    for slug, (kind, tags) in {**cards, "birds": ("", "")}.items():
        db.execute("INSERT INTO projects (slug, name, summary, created_at) VALUES (?, ?, 's', 'now')", (slug, slug.title()))
        if kind:
            db.execute("INSERT INTO cards VALUES (?, 't', 'd', ?, ?, NULL, 'now')", (slug, kind, tags))
    db.commit()
    db.close()
    store = Store(tmp_path / "old.db")
    assert {p.slug: p.tag for p in store.projects()} == {"trees": "Game", "quiz": "Game", "garden": "", "birds": ""}
    assert [(t.name, t.color) for t in store.tags()] == [("Game", 7)]
    assert "tags" not in {r["name"] for r in store.db.execute("PRAGMA table_info(cards)")}
    assert store.card("garden").kind == "tool"
    store.delete_tag("Game")
    assert Store(tmp_path / "old.db").tags() == [] and store.project("trees").tag == ""  # once only: what the Architect does stays


def test_steps_left_under_way_by_jobs_stopped_before_are_stopped_once(tmp_path):
    store = Store(tmp_path / "golem.db")
    store.add_project("trees", "Trees", "s")
    killed, running = store.add_job("trees", "change", "a", "feature"), store.add_job("trees", "change", "b", "feature")
    for job in (killed, running):
        store.add_steps(job.id, [Step(0, job.id, 0, "agent", "build", state="running", started_at="2026-11-28T10:00:00+00:00")])
    stuck = store.add_job("trees", "change", "c", "feature")  # its merge failed three times: it waited for the Architect
    store.add_steps(stuck.id, [Step(0, stuck.id, 0, "merge", "merge"), Step(0, stuck.id, 0, "deploy", "deploy")])
    store.update_step(store.steps(stuck.id)[0].id, error="GraphQL: Something went wrong")
    store.update_job(killed.id, state="killed")
    store.update_job(running.id, state="running")
    store.update_job(stuck.id, state="killed")
    ended = store.job(killed.id).updated_at
    store.db.execute("DELETE FROM kv WHERE key = 'stopped_steps'")  # a database from before
    store = Store(tmp_path / "golem.db")
    [stopped], [under_way] = store.steps(killed.id), store.steps(running.id)
    assert (stopped.state, stopped.ended_at) == ("stopped", ended)  # it ended with its job
    assert (under_way.state, under_way.ended_at) == ("running", None)
    assert [(s.state, s.ended_at) for s in store.steps(stuck.id)] == [("stopped", None), ("pending", None)]  # it never got to deploy


def test_tags_move_with_their_project(tmp_path):
    store = Store(tmp_path / "golem.db")
    store.add_project("trees", "Trees", "s")
    store.update_project("trees", tag="Game")
    assert store.move_project("trees", "tree-cards").tag == "Game"
    assert store.tag_counts() == {"Game": 1}


def test_a_job_reads_as_the_pieces_of_work_the_architect_would_name():
    from golem import progress

    def step(position, kind, name="", state="pending", **more):
        return Step(position, 1, position, kind, name or kind, state=state, **more)

    steps = [
        step(1, "setup", state="done"), step(2, "agent", "spec", state="done"), step(3, "agent", "scaffold", state="done"),
        step(4, "push", state="done"), step(5, "pr", state="done"), step(6, "checks", state="failed"),
        step(7, "agent", "fix", state="done", problem="CI failed: lint"), step(8, "push", state="done"),
        step(9, "checks", state="done"), step(10, "merge", state="done"), step(11, "deploy", state="running", started_at="now"),
        step(12, "agent", "mvp"), step(13, "checkin"), step(14, "alert"),
    ]  # fmt: skip
    found = progress.pieces(steps)
    # Setting up (done) and the alert aren't work the Architect asked for; the shipping steps belong to the work they ship.
    assert [(p.name, p.state) for p in found] == [
        ("Plan it", "done"), ("Set up hosting", "done"), ("Fix what broke", "now"), ("Build the MVP", "todo"), ("You try it", "todo")
    ]  # fmt: skip
    assert found[2].shipping.kind == "deploy" and not found[2].live and not found[1].live  # its CI failed: the fix ships it
    steps[10].state = "done"
    found = progress.pieces(steps)
    assert found[2].live and found[2].state == "done" and progress.current(found).name == "Build the MVP"
    steps[0].state = "running"
    assert progress.pieces(steps)[0].name == "Get ready"  # shown while it runs


# --- golem's own git steps, on a real repo ---------------------------------------


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    """A GitHubWorkspace whose `trees` checkout has a local bare repo as origin."""
    import subprocess

    from golem.workspace import GitHubWorkspace

    for name in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{name}_NAME", "golem")
        monkeypatch.setenv(f"GIT_{name}_EMAIL", "golem@example.com")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    (tmp_path / "gitconfig").write_text("[init]\n\tdefaultBranch = main\n")
    subprocess.run(["git", "init", "--quiet", "--bare", str(tmp_path / "origin.git")], check=True)
    subprocess.run(["git", "clone", "--quiet", str(tmp_path / "origin.git"), str(tmp_path / "ws" / "trees")], check=True)
    return GitHubWorkspace(tmp_path / "ws", "unlaunched")


def git(ws, *args) -> str:
    import subprocess

    return subprocess.run(["git", *args], cwd=ws.path("trees"), capture_output=True, text=True, check=True).stdout.strip()


def test_a_question_leaves_the_checkout_as_it_found_it(checkout):
    ws = checkout

    async def go():
        await ws.ensure_main("trees", "# Trees\n")
        (ws.path("trees") / "node_modules").mkdir()
        (ws.path("trees") / "node_modules" / "dep.js").write_text("x\n")
        assert await ws.clean("trees") and await ws.current_branch("trees") == "main"  # dependencies don't count
        (ws.path("trees") / "README.md").write_text("changed\n")
        (ws.path("trees") / "scratch.txt").write_text("notes\n")
        assert not await ws.clean("trees")
        await ws.discard("trees")
        assert await ws.clean("trees") and (ws.path("trees") / "README.md").read_text() == "# Trees\n"
        assert not (ws.path("trees") / "scratch.txt").exists() and (ws.path("trees") / "node_modules" / "dep.js").exists()

    asyncio.run(go())


def test_git_steps_branch_commit_push_and_land(checkout):
    ws = checkout

    async def go():
        await ws.ensure_main("trees", "# Trees\n")
        assert git(ws, "log", "--oneline", "origin/main").endswith("Start the project")
        await ws.ensure_main("trees", "# Trees\n")  # once only
        assert await ws.push_branch("trees", "golem/job-1") is None  # nothing new for main

        await ws.start_branch("trees", "golem/job-1")
        assert git(ws, "branch", "--show-current") == "golem/job-1"
        (ws.path("trees") / "app.js").write_text("hi\n")
        (ws.path("trees") / "node_modules").mkdir()
        (ws.path("trees") / "node_modules" / "dep.js").write_text("x\n")
        assert await ws.commit_all("trees", "Work left uncommitted")
        assert git(ws, "show", "--name-only", "--format=", "HEAD") == "app.js"  # never node_modules
        assert not await ws.commit_all("trees", "again")

        sha = await ws.push_branch("trees", "golem/job-1")
        assert sha == git(ws, "rev-parse", "origin/golem/job-1")
        await ws.start_branch("trees", "golem/job-1")  # already on it: stays

        git(ws, "push", "--quiet", "origin", "HEAD:main")  # as merging its PR would
        await ws.back_to_main("trees", "golem/job-1")
        assert git(ws, "branch", "--show-current") == "main" and await ws.main_sha("trees") == sha
        assert "golem/job-1" not in git(ws, "branch")  # gone locally, ready for the next work

    asyncio.run(go())


def in_tree(path, *args) -> str:
    import subprocess

    return subprocess.run(["git", *args], cwd=path, capture_output=True, text=True, check=True).stdout.strip()


def test_each_job_works_in_a_tree_of_its_own(checkout):
    ws = checkout

    async def go():
        await ws.ensure_main("trees", "# Trees\n")
        one = await ws.ensure_tree("trees", 1)
        assert one == ws.root / ".jobs" / "1" and in_tree(one, "rev-parse", "HEAD") == git(ws, "rev-parse", "origin/main")
        assert await ws.current_branch("trees", job=1) == "main"  # detached at main until its first step
        assert git(ws, "branch", "--show-current") == "main"  # the project's checkout stays on main
        assert await ws.ensure_tree("trees", 1) == one  # there already: as it is

        await ws.start_branch("trees", "golem/job-1", job=1)
        (one / "app.js").write_text("hi\n")
        assert await ws.commit_all("trees", "Work", job=1)
        assert await ws.current_branch("trees", job=1) == "golem/job-1" and git(ws, "branch", "--show-current") == "main"

        # A question about job 1's work looks in a tree of its own, and puts back only that.
        two = await ws.ensure_tree("trees", 2, at="golem/job-1")
        assert (two / "app.js").read_text() == "hi\n" and await ws.current_branch("trees", job=2) == "golem/job-1"  # at its work
        (two / "app.js").write_text("changed\n")
        (two / "scratch.txt").write_text("notes\n")
        await ws.discard("trees", job=2)
        assert (two / "app.js").read_text() == "hi\n" and not (two / "scratch.txt").exists()
        assert (one / "app.js").read_text() == "hi\n" and await ws.clean("trees", job=1)

        sha = await ws.push_branch("trees", "golem/job-1", job=1)
        assert sha == git(ws, "rev-parse", "origin/golem/job-1")
        in_tree(one, "push", "--quiet", "origin", "HEAD:main")  # as merging its PR would
        await ws.back_to_main("trees", "golem/job-1", job=1)
        assert in_tree(one, "branch", "--show-current") == "" and in_tree(one, "rev-parse", "HEAD") == sha  # landed on main, detached
        assert await ws.current_branch("trees", job=1) == "main"
        assert "golem/job-1" not in git(ws, "branch") and git(ws, "branch", "--show-current") == "main"

        # A tree that's lost comes back on its job's branch, with its work.
        three = await ws.ensure_tree("trees", 3)
        await ws.start_branch("trees", "golem/job-3", job=3)
        (three / "more.js").write_text("more\n")
        await ws.commit_all("trees", "More", job=3)
        await workspace.remove_tree(three)
        assert await ws.ensure_tree("trees", 3) == three
        assert await ws.current_branch("trees", job=3) == "golem/job-3" and (three / "more.js").read_text() == "more\n"

        # A question about a job that has no branch yet looks at main.
        four = await ws.ensure_tree("trees", 4, at="golem/job-99")
        assert in_tree(four, "rev-parse", "HEAD") == git(ws, "rev-parse", "origin/main")

        await ws.prune_trees({3})  # only job 3 is still under way
        assert sorted(p.name for p in (ws.root / ".jobs").iterdir()) == ["3"]
        assert len(git(ws, "worktree", "list").splitlines()) == 2  # the checkout and job 3's tree
        await ws.drop_tree("trees", 3)
        assert not three.exists() and len(git(ws, "worktree", "list").splitlines()) == 1

    from golem import workspace

    asyncio.run(go())


def test_a_branch_catches_up_with_main_or_says_where_it_conflicts(checkout):
    ws = checkout

    async def go():
        await ws.ensure_main("trees", "# Trees\n")
        for job, name in ((1, "README.md"), (2, "app.js")):  # 1 changes what main will change; 2 doesn't
            tree = await ws.ensure_tree("trees", job)
            await ws.start_branch("trees", f"golem/job-{job}", job=job)
            (tree / name).write_text(f"job {job}\n")
            await ws.commit_all("trees", f"Job {job}", job=job)
        assert await ws.sync_branch("trees", job=1) == (0, [])  # nothing new on main yet

        (ws.path("trees") / "README.md").write_text("# Trees, shipped\n")  # another change ships
        git(ws, "commit", "--quiet", "-am", "Shipped")
        git(ws, "push", "--quiet", "origin", "HEAD:main")

        assert await ws.sync_branch("trees", job=2) == (1, [])
        two = ws.tree_path(2)
        assert (two / "README.md").read_text() == "# Trees, shipped\n" and (two / "app.js").read_text() == "job 2\n"
        assert await ws.clean("trees", job=2) and await ws.sync_branch("trees", job=2) == (0, [])

        assert await ws.sync_branch("trees", job=1) == (1, ["README.md"])
        one = ws.tree_path(1)
        assert await ws.clean("trees", job=1) and (one / "README.md").read_text() == "job 1\n"  # merged back out
        status = in_tree(one, "status")
        assert "merging" not in status and "unmerged" not in status  # not left mid-merge

    asyncio.run(go())


def test_golems_upkeep_pushes_only_memories_to_main_never_over_what_moved(checkout):
    ws = checkout

    async def go():
        await ws.ensure_main("trees", "# Trees\n")
        tree = await ws.ensure_tree("trees", 1)  # a change, caught up with main
        await ws.start_branch("trees", "golem/job-1", job=1)
        up = await ws.ensure_tree("trees", 2, at="origin/main")  # upkeep's tree
        memories = up / "docs" / "memory"
        memories.mkdir(parents=True)
        (memories / "quiz-order.md").write_text("old\n")
        (up / "app.js").write_text("not a memory\n")  # an agent's stray edit: left out
        sha = await ws.push_memory("trees", "Memory upkeep: quiz-order written", job=2)
        assert sha and git(ws, "ls-tree", "-r", "--name-only", "origin/main").splitlines() == ["README.md", "docs/memory/quiz-order.md"]
        assert await ws.push_memory("trees", "nothing", job=2) is None  # nothing new in docs/memory/
        assert await ws.behind("trees", job=1) == 1 and await ws.moved("trees", job=1) == 0  # main moved, by memories alone

        (memories / "quiz-order.md").unlink()
        assert await ws.push_memory("trees", "Memory upkeep: quiz-order retired", job=2)
        assert await ws.deleted_memory("trees", "quiz-order") == "old\n" and await ws.deleted_memory("trees", "never") is None

        git(ws, "pull", "--quiet", "--ff-only", "origin", "main")
        (ws.path("trees") / "README.md").write_text("# Trees, shipped\n")  # a change ships meanwhile
        git(ws, "commit", "--quiet", "-am", "Shipped")
        git(ws, "push", "--quiet", "origin", "HEAD:main")
        assert await ws.moved("trees", job=1) == 1
        (memories / "late.md").write_text("late\n")
        with pytest.raises(WorkspaceError):  # never forced over what went live
            await ws.push_memory("trees", "Memory upkeep: late", job=2)
        assert "late.md" not in git(ws, "ls-tree", "-r", "--name-only", "origin/main")
        assert tree.exists()

    asyncio.run(go())


def test_two_changes_adding_to_the_logs_at_once_do_not_conflict(checkout):
    ws = checkout
    logs = ("docs/lessons.md", "docs/decisions.md")

    async def go():
        await ws.ensure_main("trees", "# Trees\n")
        for name in logs:
            (ws.path("trees") / name).parent.mkdir(exist_ok=True)
            (ws.path("trees") / name).write_text("# Log\n\n- first\n")
        (ws.path("trees") / "AGENTS.md").write_text("Run `bin/test`.\n")
        git(ws, "add", ".")
        git(ws, "commit", "--quiet", "-m", "Logs")
        git(ws, "push", "--quiet", "origin", "HEAD:main")
        for job in (1, 2):  # each adds a line to the end of both logs, as each change's docs step does
            tree = await ws.ensure_tree("trees", job)
            await ws.start_branch("trees", f"golem/job-{job}", job=job)
            for name in logs:
                (tree / name).write_text((tree / name).read_text() + f"- from job {job}\n")
            await ws.commit_all("trees", f"Job {job}", job=job)
        one = ws.tree_path(1)
        in_tree(one, "push", "--quiet", "origin", "HEAD:main")  # job 1 ships

        assert await ws.sync_branch("trees", job=2) == (1, [])  # no conflict: both kept, its own first
        two = ws.tree_path(2)
        for name in logs:
            assert (two / name).read_text() == "# Log\n\n- first\n- from job 2\n- from job 1\n"
        assert await ws.clean("trees", job=2)

        (one / "AGENTS.md").write_text("Run `bin/test` (12 tests).\n")  # any other file conflicts as before
        await ws.commit_all("trees", "Count", job=1)
        in_tree(one, "push", "--quiet", "origin", "HEAD:main")
        (two / "AGENTS.md").write_text("Run `bin/test` (13 tests).\n")
        await ws.commit_all("trees", "Count", job=2)
        assert await ws.sync_branch("trees", job=2) == (1, ["AGENTS.md"])
        assert (ws.path("trees") / ".git" / "info" / "attributes").read_text() == workspace.ATTRIBUTES  # in git's own files only
        assert "attributes" not in git(ws, "status", "--porcelain")

    from golem import workspace

    asyncio.run(go())


def test_ci_is_read_like_the_deployer_reads_it(checkout, monkeypatch):
    from golem import workspace

    runs = {"workflow_runs": [
        {"id": 1, "workflow_id": 9, "name": "build", "status": "completed", "conclusion": "failure", "html_url": "u1"},
        {"id": 2, "workflow_id": 9, "name": "build", "status": "in_progress", "conclusion": None, "html_url": "u2"},
    ]}  # fmt: skip

    async def fake_run(*args, cwd=None):
        if args[:2] == ("gh", "api"):
            return 0, json.dumps(runs)
        return 0, "npm test: 2 failing"

    monkeypatch.setattr(workspace, "run", fake_run)
    ci = asyncio.run(checkout.ci("trees", "abc"))
    assert (ci.state, ci.detail, ci.url) == ("pending", "build: in_progress", "u2")  # the rerun replaces the failure
    runs["workflow_runs"][1].update(status="completed", conclusion="failure")
    ci = asyncio.run(checkout.ci("trees", "abc"))
    assert (ci.state, ci.detail) == ("failed", "build: failure\n\nnpm test: 2 failing")
    runs["workflow_runs"][1].update(conclusion="success")
    assert asyncio.run(checkout.ci("trees", "abc")).state == "passed"
    runs["workflow_runs"].clear()
    assert asyncio.run(checkout.ci("trees", "abc")).state == "none"


def test_about_describes_a_repo_golem_did_not_make(checkout, monkeypatch):
    from golem import workspace
    from golem.workspace import About, LocalWorkspace

    calls = []

    async def fake_run(*args, cwd=None):
        calls.append(args)
        if args[:3] == ("gh", "repo", "view"):
            if args[3] == "unlaunched/gone":
                return 1, "GraphQL: Could not resolve to a Repository"
            return 0, json.dumps({"name": "mimic", "description": "Tabletop cards", "isArchived": False})
        if args[-1].endswith("branches/main"):
            return 1, '{"message":"Branch not found"}'
        return 0, "# mimic\n\nTabletop data in."

    monkeypatch.setattr(workspace, "run", fake_run)
    assert asyncio.run(checkout.about("mimic")) == About("mimic", "Tabletop cards", False, False, "# mimic\n\nTabletop data in.")
    assert ("gh", "api", "--silent", "repos/unlaunched/mimic/branches/main") in calls
    assert asyncio.run(checkout.about("gone")) is None

    # The pretend GitHub: a directory already in its workspace is a repo golem didn't make.
    local = LocalWorkspace(checkout.root)
    (checkout.root / "mimic").mkdir()
    (checkout.root / "mimic" / "README.md").write_text("# mimic\n")
    assert asyncio.run(local.about("mimic")) == About("mimic", "", False, True, "# mimic\n")
    assert asyncio.run(local.repo_exists("mimic")) and asyncio.run(local.about("nothing")) is None


def test_leftover_prs_on_golems_job_branches_are_closed(checkout, monkeypatch):
    from golem import workspace

    calls = []

    async def fake_run(*args, cwd=None):
        calls.append(args)
        if args[:3] == ("gh", "pr", "list"):
            return 0, json.dumps([
                {"number": 3, "headRefName": "golem/job-3"}, {"number": 5, "headRefName": "architect/tinkering"},
                {"number": 9, "headRefName": "golem/job-12"},
            ])  # fmt: skip
        return 0, ""

    monkeypatch.setattr(workspace, "run", fake_run)
    assert asyncio.run(checkout.close_leftover_prs("mimic")) == [3, 9]  # golem's own branches only
    closes = [c for c in calls if c[:3] == ("gh", "pr", "close")]
    assert [c[3] for c in closes] == ["3", "9"] and all(c[-1] == workspace.LEFTOVER for c in closes)


def test_deployer_client_deploys_and_says_what_to_fix():
    def handler(request):
        sha = json.loads(request.content)["sha"]
        if sha == "good":
            return httpx.Response(200, json={"ok": True, "url": "https://trees.unlaunched.dev", "sha": sha})
        if sha == "rules":
            return httpx.Response(422, json={"ok": False, "reasons": ["ports: not allowed", "mem_limit missing"]})
        if sha == "crash":
            return httpx.Response(502, json={"ok": False, "error": "didn't answer", "logs": "Error: EADDRINUSE"})
        return httpx.Response(502, json={"ok": False, "error": "GitHub returned 401"})

    d = deployer(handler)
    assert asyncio.run(d.deploy("trees", "good")).ok
    assert asyncio.run(d.deploy("trees", "rules")).problem == "ports: not allowed\nmem_limit missing"
    assert asyncio.run(d.deploy("trees", "crash")).problem == "didn't answer\n\nLogs:\nError: EADDRINUSE"
    with pytest.raises(DeployerError, match="GitHub returned 401"):  # golem's setup, not the project's code
        asyncio.run(d.deploy("trees", "config"))


def test_a_failed_github_call_keeps_its_exit_code_and_all_it_said(checkout, monkeypatch):
    from golem import workspace

    said = "warming up\n" * 3000 + "GraphQL: Something went wrong while executing your query (B7DC:1F1A)"

    async def broken(*args, cwd=None):
        return 1, said

    monkeypatch.setattr(workspace, "run", broken)
    with pytest.raises(workspace.WorkspaceError) as caught:
        asyncio.run(checkout.pull_request("trees", "golem/job-1"))
    message = str(caught.value)
    assert message.startswith("listing PRs on trees (exit 1): ") and message.endswith("(B7DC:1F1A)")
    assert len(message) < 700  # short enough for the step and the Architect's phone
    assert caught.value.detail == said[-workspace.DETAIL_CHARS :] and len(caught.value.detail) == workspace.DETAIL_CHARS


def test_a_merge_github_carried_out_despite_an_error_counts(checkout, monkeypatch):
    from golem import workspace
    from golem.workspace import PullRequest

    state = {"state": "MERGED", "mergeCommit": {"oid": "abc1234"}}
    calls = []

    async def flaky(*args, cwd=None):
        calls.append(args)
        if args[:3] == ("gh", "pr", "merge"):
            return 1, "GraphQL: Something went wrong while executing your query"
        if args[:3] == ("gh", "pr", "view"):
            return 0, json.dumps(state)
        return 0, ""

    monkeypatch.setattr(workspace, "run", flaky)
    pr = PullRequest(53, "https://github.com/unlaunched/trees/pull/53", "f00")
    assert asyncio.run(checkout.merge("trees", pr, "golem/job-7")) == "abc1234"
    assert ("git", "push", "--quiet", "origin", "--delete", "golem/job-7") in calls  # finished like any merge

    state.update(state="OPEN", mergeCommit=None)  # it really didn't merge
    with pytest.raises(workspace.WorkspaceError, match=r"merging PR #53 on trees \(exit 1\): GraphQL"):
        asyncio.run(checkout.merge("trees", pr, "golem/job-7"))


def test_a_token_without_actions_access_says_how_to_fix_it(checkout, monkeypatch):
    from golem import workspace

    async def forbidden(*args, cwd=None):
        return 1, '{"message":"Resource not accessible by personal access token","status":"403"}'

    monkeypatch.setattr(workspace, "run", forbidden)
    with pytest.raises(workspace.WorkspaceError, match="give it Actions read-only"):
        asyncio.run(checkout.ci("trees", "abc"))


def test_an_app_without_actions_access_says_where_to_fix_it(checkout, monkeypatch):
    from golem import workspace

    async def forbidden(*args, cwd=None):
        return 1, '{"message":"Resource not accessible by integration","status":"403"}'

    monkeypatch.setattr(workspace, "run", forbidden)
    with pytest.raises(workspace.WorkspaceError, match="^golem's GitHub App can't read CI: it lacks the Actions permission. Settings, GitHub says"):
        asyncio.run(checkout.ci("trees", "abc"))
