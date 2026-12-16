"""Time to live, what to fix next, how long steps usually take, and when what's queued should happen."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from golem import fixnext, glance, insights, insightspage, timeline
from golem.store import Step

T0 = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)


def at(minutes: float) -> str:
    return (T0 + timedelta(minutes=minutes)).isoformat(timespec="seconds")


def ran(store, job, step, start, end, cost=0.0, outcome="verdict", model="opus/high"):
    run = store.start_run(job.id, step.name, model, "/nowhere", step.id)
    store.finish_run(run, outcome, cost_usd=cost, input_tokens=1000, output_tokens=100)
    store.db.execute("UPDATE runs SET started_at = ?, ended_at = ? WHERE id = ?", (at(start), at(end), run))


def steps_of(store, job, *specs):
    store.add_steps(job.id, [Step(0, job.id, 0, kind, name) for kind, name in specs])
    return store.steps(job.id)


def test_estimates_and_the_forecast(golem):
    store = golem.store
    store.add_project("a", "A", "s")
    store.add_project("b", "B", "s")
    done = store.add_job("a", "new", "r", "standard")
    old = steps_of(store, done, ("agent", "spec"), ("checks", "checks"))
    ran(store, done, old[0], 0, 30)
    store.update_step(old[0].id, state="done", started_at=at(0), ended_at=at(30))
    store.update_step(old[1].id, state="done", started_at=at(30), ended_at=at(36))
    known = insights.estimates(store)
    assert known == {"spec": 1800.0, "CI": 360.0}
    assert insights.estimate(known, Step(0, 0, 0, "agent", "docs")) == 20 * 60  # never timed: a guess

    a = store.add_job("a", "change", "r", "feature")
    a_steps = steps_of(store, a, ("agent", "spec"), ("checks", "checks"), ("checkin", "checkin"), ("agent", "docs"))
    store.update_step(a_steps[0].id, state="running", started_at=at(100))
    b = store.add_job("b", "new", "r", "standard")
    b_steps = steps_of(store, b, ("agent", "spec"), ("alert", "alert"))
    now = T0 + timedelta(minutes=110)
    etas = insights.forecast([(store.job(a.id), store.steps(a.id)), (b, b_steps)], known, now)
    # spec has 20 of its usual 30 minutes left, then CI; at the check-in A waits for the Architect and B goes.
    assert {p: (e.start - now, e.end - now) for p, e in etas[a.id].items()} == {
        1: (timedelta(0), timedelta(minutes=20)),
        2: (timedelta(minutes=20), timedelta(minutes=26)),
        3: (timedelta(minutes=26), timedelta(minutes=26)),
    }
    assert etas[b.id][1].start - now == timedelta(minutes=26) and etas[b.id][2].start - now == timedelta(minutes=56)
    # A step over its usual time has a minute left.
    late = insights.forecast([(store.job(a.id), store.steps(a.id))], known, now + timedelta(hours=2))
    assert late[a.id][1].end - late[a.id][1].start == timedelta(minutes=1)


def test_the_forecast_with_two_workers(golem):
    store = golem.store
    for slug in ("a", "b"):
        store.add_project(slug, slug.upper(), "s")
    known = {"spec": 1800.0}
    a1, a2, b = store.add_job("a", "change", "r", "feature"), store.add_job("a", "change", "r", "feature"), store.add_job("b", "new", "r", "standard")
    order = [(job, steps_of(store, job, ("agent", "spec"))) for job in (a1, a2, b)]
    etas = insights.forecast(order, known, T0, workers=2)
    starts = {job.id: etas[job.id][1].start - T0 for job, _ in order}
    # B takes the second worker straight away; A's second job waits for A's first, not for a worker.
    assert starts == {a1.id: timedelta(0), a2.id: timedelta(minutes=30), b.id: timedelta(0)}
    one = insights.forecast(order, known, T0)
    assert [one[job.id][1].start - T0 for job, _ in order] == [timedelta(0), timedelta(minutes=30), timedelta(minutes=60)]


# --- a change's time, made up -------------------------------------------------------------------


def step(kind, name, start, end, *runs, **fields):
    """A step from minute `start` to `end`, with its runs (run) and any other fields (lines, port…)."""
    return kind, name, start, end, runs, fields


def run(start, end, outcome="verdict", cost=0.0, model="opus/high", **glance):
    return start, end, outcome, cost, model, glance


def change(store, *steps, created=0, state="done", states=(), slug="trees", title="A change"):
    """A change with these steps, made `created` minutes in, in `state`; `states` its states over time."""
    if not store.project(slug):
        store.add_project(slug, slug.title(), "s")
    job = store.add_job(slug, "change", title.lower(), "feature", title=title)
    store.db.execute("DELETE FROM job_states WHERE job_id = ?", (job.id,))  # the test says them
    store.db.executemany("INSERT INTO job_states (job_id, state, at) VALUES (?, ?, ?)", [(job.id, st, at(m)) for st, m in states])
    store.add_steps(job.id, [Step(0, job.id, 0, kind, name) for kind, name, *_ in steps])
    for row, (kind, name, start, end, runs, fields) in zip(store.steps(job.id), steps):
        fields = {"state": "done", **fields}
        store.update_step(row.id, started_at=at(start), ended_at=at(end) if end is not None else None, **fields)
        for a, b, outcome, cost, model, g in runs:
            r = store.start_run(job.id, name, model, "/nowhere", row.id)
            store.finish_run(r, outcome, cost_usd=cost, input_tokens=10, output_tokens=1, glance=json.dumps(g) if g else "")
            store.db.execute("UPDATE runs SET started_at = ?, ended_at = ? WHERE id = ?", (at(a), at(b), r))
    store.db.execute("UPDATE jobs SET created_at = ?, state = ? WHERE id = ?", (at(created), state, job.id))
    return store.job(job.id)


def usual(store, t=0, lines=30, review=(5, 3), ci=3, **more):
    """A change that went the usual way, from minute `t`: set up, change, review (minutes, lines it
    changed), docs, lint, CI and deploy: 23 minutes as it stands."""
    r_min, r_lines = review
    return change(
        store,
        step("setup", "setup", t, t + 1),
        step("agent", "change", t + 1, t + 11, run(t + 1, t + 11, cost=1.0), lines=lines),
        step("agent", "review", t + 11, t + 11 + r_min, run(t + 11, t + 11 + r_min, cost=0.5), lines=r_lines),
        step("agent", "docs", t + 11 + r_min, t + 13 + r_min, run(t + 11 + r_min, t + 13 + r_min, cost=0.1, model="sonnet/medium")),
        step("lint", "lint", t + 13 + r_min, t + 13.5 + r_min, port="pass"),
        step("checks", "checks", t + 13.5 + r_min, t + 13.5 + r_min + ci, port="pass"),
        step("deploy", "deploy", t + 13.5 + r_min + ci, t + 15 + r_min + ci, port="pass"),
        created=t,
        **more,
    )


def minutes(segments: dict) -> dict:
    return {k: round(v / 60, 1) for k, v in segments.items()}


def of(store, job) -> timeline.JobTime | None:
    return timeline.of(job, store.steps(job.id), store.runs(job.id), store.job_states([job.id])[job.id])


def test_time_to_live_is_golems_part_split_by_what_it_went_on(golem):
    store = golem.store
    job = change(
        store,
        step("setup", "setup", 5, 6),
        step("agent", "change", 6, 20, run(6, 12, "max_turns", cost=1.0), run(14, 20, cost=2.0), lines=40),  # 12-14: between its runs
        step("checkin", "checkin", 20, 30),  # waiting on the Architect, and so is 30-32: a question they answered
        step("agent", "review", 32, 40, run(32, 40, cost=0.5, tests=120, test_runs=2), lines=0),
        step("lint", "lint", 50, 51, port="fail", error="2 rules broken\nmore"),  # 40-45 parked (a retry), 45-50 queued
        step("agent", "fix", 51, 55, run(51, 55)),
        step("lint", "lint", 55, 56, port="pass", visit=2),
        step("checks", "checks", 56, 60, port="pass"),
        step("promote", "promote", 60, None, state="waiting"),  # its preview's up: golem's part is done
        state="waiting",
        states=[("queued", 0), ("running", 5), ("waiting", 22), ("running", 32), ("parked", 40), ("queued", 45), ("running", 50), ("waiting", 60)],
    )
    t = of(store, job)
    assert (t.stop, t.shipped, round(t.seconds / 60), round(t.waiting / 60), t.cost) == (at(60), True, 48, 12, 3.5)
    assert minutes(t.segments) == {"queue": 10.0, "set up": 1.0, "change": 12.0, "retries": 7.0, "review": 8.0, "lint": 2.0, "fix": 4.0, "CI": 4.0}
    assert (t.lines, t.band) == (40, "small")  # the change's own lines: not the review's or the fix's
    assert [s.label for s in t.steps] == ["set up", "change", "review", "lint", "fix", "lint", "CI"]  # check-ins aren't golem's steps
    assert [r["outcome"] for r in t.steps[1].dead] == ["max_turns"] and t.steps[2].glance.tests == 120

    # A job from before states were kept: its gaps are waiting to go on, its waits between runs retries.
    store.db.execute("DELETE FROM job_states WHERE job_id = ?", (job.id,))
    t = of(store, job)
    assert minutes(t.segments)["queue"] == 17.0 and minutes(t.segments)["retries"] == 2.0 and round(t.waiting / 60) == 10

    assert of(store, change(store, step("setup", "setup", 0, 1), step("agent", "change", 1, None, state="running"), state="running")) is None
    stopped = of(store, change(store, step("setup", "setup", 0, 1), step("agent", "change", 1, 9, run(1, 9)), state="killed"))
    assert (stopped.shipped, stopped.stop, round(stopped.seconds / 60)) == (False, at(9), 9)


def test_job_states_are_kept_as_they_change(golem):
    store = golem.store
    store.add_project("trees", "Trees", "s")
    job = store.add_job("trees", "change", "r", "feature")
    store.update_job(job.id, state="running")
    store.update_job(job.id, state="running", attempts=1)  # no change of state: nothing new
    store.update_job(job.id, state="parked", retry_at="2000-01-01T00:00:00+00:00")
    store.ready_jobs()  # due again
    store.update_job(job.id, state="running")
    store.requeue_interrupted()  # golem restarted
    assert [s for s, _ in store.job_states([job.id])[job.id]] == ["queued", "running", "parked", "queued", "running", "queued"]


def test_the_lines_a_step_changed_are_kept_with_it(golem):
    from test_flow import new_project, run as go, verdict

    async def commit_all(slug, message, *, job=None):  # each step leaves a commit, as workers do
        golem.workspace.commits += 1
        return True

    golem.workspace.commit_all = commit_all

    async def flow():
        await new_project(golem, [])
        golem.store.update_job(golem.store.active_job("tree-cards").id, state="done")
        job = await golem.ask("tree-cards", "count streaks")
        golem.harness.script = [verdict("done"), verdict("done"), verdict("done")]
        await golem.finish()
        return job

    job = go(flow())
    lines = {s.name: s.lines for s in golem.store.steps(job.id)}
    assert lines["setup"] is None  # nothing before it to count from
    assert lines["change"] == golem.workspace.lines_per_commit and lines["review"] == golem.workspace.lines_per_commit
    t = insights.report(golem.store).changes[-1]
    assert t.job.id == job.id and t.lines == 10 and t.band == "small"
    assert [s for s, _ in golem.store.job_states([job.id])[job.id]][:2] == ["queued", "running"]


def test_the_report_counts_what_golem_finished_in_the_window_and_the_one_before(golem):
    store = golem.store
    old = usual(store, t=0)  # done at 22
    new = [usual(store, t=60 * 24 * 10), usual(store, t=60 * 24 * 11, review=(15, 3))]
    stopped = change(store, step("setup", "setup", 60 * 24 * 12, 60 * 24 * 12 + 1), state="failed", created=60 * 24 * 12)
    r = insights.report(store, since=at(60 * 24 * 7), days=7)
    assert [t.job.id for t in r.changes] == [j.id for j in new] and [t.job.id for t in r.before] == [old.id]
    assert [t.job.id for t in r.unshipped] == [stopped.id]
    assert (insights.typical(r.changes), insights.slowest(r.changes)) == (28 * 60, 33 * 60)  # 23 and 33 minutes
    assert insights.bands(r.changes) == [("small", 2, 28 * 60)]
    assert insights.report(store).before == []  # all time has nothing before it
    assert insights.usage(r.changes).per_change == 1.6 and insights.usage(r.changes).models[0] == ("opus/high", 3.0)

    assert insights.order(r.changes) == ["set up", "change", "review", "docs", "lint", "CI", "deploy"]  # nothing queued
    assert dict(insights.anatomy(r.changes))["review"] == 10 * 60  # 5 and 15 minutes: 10 on average
    assert insights.slow_tail(r.changes)[0].job.id == new[1].id
    spread = {k: (len(v), m) for k, v, m in insights.spread(r.changes)}
    assert spread["review"] == (2, 10 * 60)
    now = datetime.fromisoformat(at(60 * 24 * 14))
    points = insights.trend(r.changes, r.since, now, 7)
    assert len(points) == 7 and [round(v / 60) for _, v, _ in points if v is not None] == [23, 33]

    store.put(insights.SINCE, at(60 * 24 * 11 - 1))  # started over: only what golem finished since counts
    r = insights.report(store, since=at(60 * 24 * 7), days=7)
    assert [t.job.id for t in r.changes] == [new[1].id] and r.before == []  # the window before is from before the reset


# --- the checks ---------------------------------------------------------------------------------


def found(store) -> dict[str, fixnext.Finding]:
    return {f.key: f for f in insights.report(store).findings}


def test_a_check_says_nothing_about_changes_that_went_the_usual_way(golem):
    for i in range(6):
        usual(golem.store, t=100 * i)
    assert found(golem.store) == {}


def test_waiting_to_go_on_and_reviews_that_changed_nothing(golem):
    store = golem.store
    for i in range(3):  # set up only starts 10 minutes after the request, and the review changes nothing
        job = usual(store, t=100 * i, review=(6, 0))
        store.db.execute("UPDATE jobs SET created_at = ? WHERE id = ?", (at(100 * i - 10), job.id))
    usual(store, t=400, review=(6, 12))
    f = found(store)
    q = f["queue"]
    assert (q.title, q.lever, round(q.minutes, 1)) == ("3 of 4 changes waited over 5m for a worker or their turn", "capacity", 7.5)
    assert len(q.examples) == 3
    rv = f["reviews"]
    assert (rv.title, rv.lever, round(rv.minutes, 1)) == ("3 of 4 reviews changed nothing", "workflow", 4.5)
    assert rv.detail == ["Those took 6m each, for a pass and no fixes.", "Reviews that changed nothing, by size of change: small: 3 of 4."]
    assert [x.key for x in insights.report(store).findings] == ["queue", "reviews"]  # most time first


def test_rework_after_a_failed_check_and_runs_that_died(golem):
    store = golem.store
    for i in range(2):
        t = 100 * i
        change(
            store,
            step("agent", "change", t, t + 10, run(t, t + 3, "max_turns"), run(t + 4, t + 10), lines=20, max_turns=400),
            step("checks", "checks", t + 10, t + 13, port="fail", error="test_score failed"),
            step("agent", "fix", t + 13, t + 18, run(t + 13, t + 18)),
            step("lint", "lint", t + 18, t + 19, port="pass", visit=2),
            step("checks", "checks", t + 19, t + 22, port="pass", visit=2),
            created=t,
        )
    f = found(store)
    ci = f["rework:CI"]
    assert (ci.title, ci.lever, ci.kind, round(ci.minutes)) == ("CI failed on 2 of 2 changes, then a fix", "prompt", "instructions", 9)
    assert ci.detail == ["Each round took 9m: the fix, then everything from lint on again.", "The latest: test_score failed"]
    dead = f["dead:max_turns"]
    assert (dead.title, dead.lever, round(dead.minutes)) == ("2 runs ran out of turns", "workflow", 4)  # each run, and the wait after it
    assert dead.fix.startswith("Raise change's turn cap") and "(a cap of 400 turns)" in dead.detail[0]


def test_tests_run_over_and_over_and_time_lost_in_runs(golem):
    store = golem.store
    for i in range(3):
        t = 100 * i
        change(
            store,
            step("agent", "change", t, t + 10, run(t, t + 10, waiting=90, compacted=1), lines=20),
            step("agent", "review", t + 10, t + 20, run(t + 10, t + 20, tests=300, test_runs=6, full_test_runs=3, full_tests=240, version=glance.VERSION,
                                                       timeouts=1, missing=["rg"])),  # fmt: skip
            created=t,
        )
    f = found(store)
    tests = f["tests:reruns:review"]
    # Two of each step's three whole-suite runs, 80s each, were more than it needed.
    assert (tests.title, tests.lever, round(tests.minutes, 2)) == ("Review runs the whole suite 3 times a step", "prompt", 2.67)
    assert "9 whole-suite runs and 9 targeted, over 3 steps" in tests.detail[0]
    assert f["idle:waiting"].title == "Runs spent 1m a change sleeping or polling" and "mostly change" in f["idle:waiting"].detail[0]
    assert f["trouble:timeouts"].title == "3 commands hit their time limit" and round(f["trouble:timeouts"].minutes) == 2
    assert f["trouble:missing"].title == "Workers reached for tools that aren't installed: rg"
    assert f["trouble:compacted"].title == "Contexts filled up and were compacted 3 times"


def test_rerunning_the_tests_it_picks_and_glances_from_before_arent_reruns(golem):
    """F54: a stage rerunning the tests it's working on is doing its job, and glances kept before
    runs were told apart counted screenshot scripts as runs."""
    store = golem.store
    for i in range(3):
        t = 100 * i
        change(
            store,
            step("agent", "build", t, t + 10, run(t, t + 10, tests=300, test_runs=8, full_test_runs=1, full_tests=60, version=glance.VERSION)),
            step("agent", "review", t + 10, t + 20, run(t + 10, t + 20, tests=300, test_runs=9)),  # from before
            created=t,
        )
    assert not [k for k in found(store) if k.startswith("tests:")]


def test_slow_ci_steps_out_of_line_and_quicker_models(golem):
    store = golem.store
    for i, ci in enumerate((2, 6, 6, 6)):
        usual(store, t=100 * i, ci=ci)
    usual(store, t=500, review=(40, 3))  # its review took 8 times the usual
    f = found(store)
    ci = f["shipping:CI"]
    assert (ci.title, ci.lever, round(ci.minutes, 1)) == ("CI takes 6m a change", "environment", 1.8)  # 3m over the quickest quarter's 3m, 3 times in 5
    out = f["outliers:review"]
    assert out.title == "1 review step took 3× their usual or more" and out.examples[0].job.id == 5
    assert out.detail == ["#5's took 40m, against 5m usually for a small change: nothing golem measures stands out, so read its log."]

    for i in range(3):  # small changes too, their docs slower on opus
        t = 1000 + 20 * i
        change(store, step("agent", "change", t, t + 5, run(t, t + 5), lines=20),
               step("agent", "docs", t + 5, t + 11, run(t + 5, t + 11, model="opus/high")), created=t)  # fmt: skip
    m = found(store)["models:docs:small:opus/high"]
    assert (m.title, m.lever, round(m.minutes, 1)) == ("Docs takes 6m on opus/high, 2m on sonnet/medium", "model", 1.5)
    assert m.detail[0].startswith("Medians over 3 and 5 small changes.")


def test_small_changes_finishing_slower_than_they_were_made(golem):
    store = golem.store
    for i in range(3):
        t = 100 * i
        change(
            store,
            step("agent", "change", t, t + 2, run(t, t + 2), lines=5),
            step("agent", "review", t + 2, t + 8, run(t + 2, t + 8), lines=2),
            step("agent", "docs", t + 8, t + 11, run(t + 8, t + 11)),
            created=t,
        )
    f = found(store)["finish"]
    assert f.title == "Small changes take longer to review and document than to make" and round(f.minutes) == 7
    assert f.detail == ["On 3 small changes (up to 60 lines): making them took 2m, review and docs 9m (medians)."]


# --- the page -----------------------------------------------------------------------------------


def test_the_page_leads_with_time_to_live_and_what_to_fix_next(golem):
    store = golem.store
    for i in range(3):
        usual(store, t=100 * i, review=(6, 0))
    r = insights.report(store)
    html = insightspage.page(r, None, signed_in=True, filed={}, now=datetime.fromisoformat(at(400)))
    assert html.index("Time to live") < html.index("Fix next") < html.index("Where a change") < html.index("How much each part varies")
    assert "<b>24m</b><span>typical change</span>" in html and "<span>Small (up to 60 lines)</span><b>24m</b><small>3 changes</small>" in html
    assert "<b>3 of 3 reviews changed nothing</b><span class=saves>up to ~6m a change</span>" in html
    assert "<input type=hidden name=action value='report-insight'><input type=hidden name=value value='all:reviews'>" in html
    assert "<span class=lever title='its stages, care and turn caps (workflows/ in golem&#39;s repo)'>Workflow</span>" in html
    assert f"<a href='/p/trees/jobs/1' title='trees: A change'>#1</a>" in html
    signed_out = insightspage.page(r, None, signed_in=False, filed={})
    assert "report-insight" not in signed_out and "Fix next" in signed_out
    filed = store.add_report("friction", "costly", "x", source="architect", fingerprint=insights.REPORTED + "reviews")
    assert f"Reported for triage (#{filed.id})" in insightspage.page(r, None, True, {"reviews": filed})
    assert "golem hasn't finished a change in this window yet." in insightspage.page(insights.report(store, at(10_000)), 7, True, {})


def test_insights_starts_over_from_the_box_and_the_jobs_keep_what_ran(golem):
    from golem import resetinsights

    store = golem.store
    assert resetinsights.plan(store) == resetinsights.NOTHING
    job = usual(store, t=0)
    text = resetinsights.plan(store)
    assert text.startswith("This starts Insights over from now: it counts only what golem finishes after this.\n")
    assert "- Left out: everything it has counted so far, 1 job(s), 23m of golem's time and $1.60 of usage" in text
    assert "Nothing is deleted" in text

    mark = resetinsights.reset(store)
    r = insights.report(store)
    assert (r.changes, r.since, r.reset) == ([], mark, mark)
    assert resetinsights.plan(store) == resetinsights.NOTHING
    assert insights.per_step(store, job.id) and insights.estimates(store)["change"] == 600.0  # the job keeps them

    store.put(insights.SINCE, at(25))  # started over a while ago, after the first change, and another finished since
    usual(store, t=30)
    r = insights.report(store)
    assert len(r.changes) == 1
    assert "everything it has counted since 1 Oct 2026, when it last started over, 1 job(s)" in resetinsights.plan(store)
    html = insightspage.page(r, None, False, {})
    assert "<a href='/insights?days=all' class=on>Since 1 Oct 2026</a>" in html  # not All time any more
    assert "<p class=hint>Counting from 1 Oct 2026, when Insights was reset.</p>" in html
    assert "Counting from" not in insightspage.page(insights.report(store, since=at(28)), 7, False, {})  # a window that starts later
    assert resetinsights.main(["--force"]) == 2  # only --yes, or nothing to say what it'd do


def test_tests_in_agent_steps_say_whether_workers_leave_the_whole_suite_to_ci(golem):
    """U48: the agent steps' testing, stage by stage, beside the window before's; and how often CI failed."""
    store = golem.store
    for i in range(2):
        t = 100 * i
        change(
            store,
            step("agent", "change", t, t + 10, run(t, t + 10, tests=120, test_runs=3, full_test_runs=2, full_tests=100, everything_runs=1,
                                                   timeouts=i, version=glance.VERSION)),  # fmt: skip
            step("agent", "review", t + 10, t + 15, run(t + 10, t + 15, tests=60, test_runs=4, full_test_runs=1, version=1)),  # read before
            step("checks", "checks", t + 15, t + 18, port="fail" if i == 0 else "pass"),
            created=t,
        )
    last = store.runs(2)[0]["id"]  # the second change's change step: killed for memory
    store.db.execute("UPDATE runs SET error = ? WHERE id = ?", ("killed out of memory: 1.5 GB was full", last))
    r = insights.report(store)
    rows = {row.stage: row for row in insights.tests(r.changes)}
    assert (rows["change"].steps, rows["change"].share, rows["change"].everything, rows["change"].targeted) == (2, 0.2, 1.0, 1.0)
    assert (rows["change"].oom, rows["change"].timeouts) == (1, 1)
    assert (rows["review"].share, rows["review"].everything, rows["review"].targeted) == (0.2, None, 3.0)  # all of CI's isn't counted yet
    assert insights.ci_failed(r.changes) == 1
    every = found(store)["tests:everything:change"]
    assert (every.title, every.lever) == ("Change ran everything CI runs in 2 of 2 steps", "prompt") and "`golem tests <files>`" in every.fix

    r.before = r.changes[:1]
    html = str(insightspage.tests(r, 30))
    assert "<th scope=row>change</th><td>2</td><td>20%</td><td>1</td><td>1</td><td>1<small class=was>was 0</small></td>" in html
    assert "<th scope=row>review</th><td>2</td><td>20%</td><td>—</td><td>3</td>" in html
    assert "CI failed, then a fix: 1 of 2 changes (the 30 days before: 1 of 1)" in html
    assert "Memory kills are counted from" in html and "<code>just reglance</code> on the box" in html
