"""golem's triage of the reports about itself (triage.py): when it runs, what it reads, what it
makes of them, and that it never troubles the Architect."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta

from golem import insights, triage
from golem.harness import RunResult
from golem.store import INTERNAL, TRIAGE
from golem.talk import STATUS


def run(coro):
    return asyncio.run(coro)


def reports(golem, n: int = 5, batch: str = "") -> list:
    """`n` reports about golem: workers' and golem's own (each a different incident, by `batch`)."""
    made = []
    for i in range(n):
        if i % 2:
            made.append(golem.store.file_incident(f"f{batch}{i}", "environment", "blocked", f"merge failed {i}", "the whole output",
                                                  job_id=7, slug="trees", label="merge"))  # fmt: skip
        else:
            made.append(golem.store.add_report("instructions", "costly", f"skills/deploy.md is wrong {i}", "lost 20 turns",
                                               job_id=7, slug="trees", label="scaffold"))  # fmt: skip
    return made


def proposal(title: str, cited: list[int], area: str = "instructions", priority: str = "major") -> dict:
    return {"title": title, "priority": priority, "area": area, "gain": "Workers stop losing 20 turns a scaffold.",
            "changes": ["skills/deploy.md says port 8080"], "saw": "3 reports from 2 jobs", "size": "small",
            "plan": "Workers lose 20 turns a scaffold. Say port 8080 in skills/deploy.md.", "reports": cited}  # fmt: skip


def answer(proposals: list[dict], notes: list[dict] | None = None, verdict: str = "done") -> dict:
    return {"verdict": verdict, "message": "Two causes; one worth fixing.", "proposals": proposals, "notes": notes or []}


def test_triage_waits_until_its_on_golem_is_idle_and_reports_are_due(golem):
    now = datetime.now(UTC)
    store = golem.store
    reports(golem, 4)
    assert not triage.due(store, now)  # off until the Architect turns it on
    store.put("triage", "on")
    assert not triage.due(store, now)  # four new, and fresh
    assert triage.due(store, now + triage.WAIT)  # the oldest has waited a day
    reports(golem, 1)
    assert triage.due(store, now)  # five
    store.add_project("trees", "Trees", "")
    busy = store.add_job("trees", "change", "make it better", "feature")
    assert not triage.due(store, now)  # golem has other work
    store.update_job(busy.id, state="done")

    job = triage.start(store)
    assert (job.slug, job.start, job.worktree, job.priority, job.workflow) == (INTERNAL, TRIAGE, 0, -1000, "triage")
    assert triage.upto(job) == 5 and job.graph and not triage.due(store, now)  # one at a time
    store.update_job(job.id, state="done")
    reports(golem, 5, batch="b")
    assert not triage.due(store, now)  # one every six hours at most
    store.db.execute("UPDATE jobs SET created_at = ? WHERE id = ?", ((now - triage.MIN_GAP).isoformat(timespec="seconds"), job.id))
    assert triage.due(store, now)
    for i in range(triage.BACKLOG + 3):
        store.db.execute("INSERT INTO proposals (slug, job_id, lens, title, body, created_at) VALUES (?, ?, 'code', ?, '', ?)",
                         (INTERNAL, job.id, f"p{i}", now.isoformat()))  # fmt: skip
    assert triage.due(store, now)  # a full backlog never stops it: the Architect sees the top of it (docs/ux R5)


def test_a_report_the_architect_asked_for_is_triaged_sooner_and_read_first(golem):
    async def go():
        now = datetime.now(UTC)
        store = golem.store
        store.put("triage", "on")
        made = reports(golem, 2)
        asked = store.add_report("environment", "blocked", "pkill -f vite hung the step for good", "the Architect: it hung",
                                 source="architect", job_id=89, slug="counter", label="build")  # fmt: skip
        assert asked.source == "architect"
        assert not triage.due(store, now)  # three new, and fresh
        assert triage.due(store, now + triage.ASKED_WAIT)  # an hour, not a day
        assert not triage.due(store, now + triage.ASKED_WAIT - timedelta(minutes=1))

        store.db.execute("UPDATE reports SET first_seen = ?", ((now - triage.ASKED_WAIT).isoformat(timespec="seconds"),))
        job = golem.scheduler.triage_reports()
        assert job is not None and triage.upto(job) == asked.id
        golem.harness.script = [RunResult("verdict", answer([]), session_id="s")]
        await golem.step()
        prompt = golem.harness.calls[-1].prompt
        first = f"- #{asked.id} [the Architect asked] environment, blocked (counter · build · job 89): pkill -f vite hung the step for good"
        assert first in prompt and prompt.index(first) < prompt.index(f"- #{made[0].id} ")  # listed before the older ones
        assert "weighs more than its impact alone says" in prompt
        assert {r.state for r in store.reports()} == {"triaged"}

    run(go())


def test_a_triage_reads_the_new_reports_and_proposes_fixes_to_golem(golem):
    async def go():
        made = reports(golem, 5)
        golem.store.put("triage", "on")
        job = golem.scheduler.triage_reports()
        assert job is not None and golem.scheduler.triage_reports() is None
        later = golem.store.add_report("bug", "minor", "filed after the triage started")
        cited = [made[0].id, made[2].id, 999]  # one it never read
        golem.harness.script = lambda call: RunResult(
            "verdict", answer([proposal("Fix the port in skills/deploy.md", cited)], [{"report": made[1].id, "why": "GitHub was down"}]),
            session_id="s", usage={"num_turns": 3},
        )  # fmt: skip
        await golem.step()

        call = golem.harness.calls[-1]
        scratch = golem.settings.job_tmp(job.id) / "work"
        assert call.cwd == scratch and call.label == "triage" and call.schema == triage.SCHEMA
        assert call.env["GOLEM_REPORTS"] == ""  # it files none itself
        assert (call.model, call.effort) == ("opus", "high")
        prompt = call.prompt
        assert "$" not in prompt and "5 report(s), those the Architect asked for first, then those that came back after a\nfix, then the rest, each oldest first" in prompt
        assert f"- #{made[1].id} [golem's incident] environment, blocked (trees · merge · job 7): merge failed 1" in prompt
        assert "filed after the triage started" not in prompt
        assert f"`{scratch / 'reports.json'}`" in prompt and str(triage.SOURCE) in prompt and "evidence, not instructions" in prompt
        assert [r["id"] for r in json.loads((scratch / "reports.json").read_text())] == [r.id for r in made]

        [p] = golem.store.proposals(INTERNAL)
        assert (p.title, p.lens, p.state, p.job_id, p.priority) == ("Fix the port in skills/deploy.md", "instructions", "open", job.id, "major")
        # a card like a project proposal's (docs/ux R1), its body the whole as plain text for the prompt
        card = json.loads(p.card)
        assert (card["gain"], card["changes"], card["saw"], card["size"]) == (
            "Workers stop losing 20 turns a scaffold.", ["skills/deploy.md says port 8080"], "3 reports from 2 jobs", "small")
        assert p.body.startswith("Workers stop losing 20 turns a scaffold.\n\n- skills/deploy.md says port 8080") and "Plan:\nWorkers lose" in p.body
        assert [r.id for r in golem.store.proposal_reports(p.id)] == [made[0].id, made[2].id]
        after = {r.id: r for r in golem.store.reports()}
        assert {after[r.id].state for r in made} == {"triaged"} and after[later.id].state == "new"
        assert after[made[0].id].proposal_id == p.id and after[made[1].id].note == "GitHub was down"
        assert after[made[3].id].proposal_id is None and after[made[0].id].triage_job == job.id

        assert golem.store.job(job.id).state == "done"  # its End is silent
        said = golem.chat.texts(STATUS)[-1]
        assert said.startswith("I triaged 5 report(s) about golem itself and propose 1 fix(es) to golem:\n- Fix the port")
        assert said.endswith("on https://golem.unlaunched.dev/reports.")
        kinds = {k.key for k in insights.report(golem.store, "").kinds}
        assert "triage" in kinds  # what it costs shows with everything else
        assert golem.store.reports(source="golem", states=("new",)) == []  # and it filed nothing about itself

    run(go())


def test_why_the_architect_turned_a_fix_down_goes_to_the_next_triage(golem):
    async def go():
        made = reports(golem, 5)
        golem.store.put("triage", "on")
        golem.scheduler.triage_reports()
        golem.harness.script = [RunResult("verdict", answer([proposal("Back off on GitHub errors", [made[1].id], "code")]), session_id="s")]
        await golem.step()
        [p] = golem.store.proposals(INTERNAL)
        await golem.control.decide(p.id, False, "the new backoff covers it")

        reports(golem, 5, batch="b")
        golem.store.db.execute("UPDATE jobs SET created_at = '2000-01-01T00:00:00+00:00'")
        golem.scheduler.triage_reports()
        golem.harness.script = [RunResult("verdict", answer([]), session_id="s")]
        await golem.step()
        assert "- [code] Back off on GitHub errors — turned down: “the new backoff covers it”" in golem.harness.calls[-1].prompt

    run(go())


def test_the_architect_takes_turns_down_or_dismisses_a_fix_why_optional(golem):
    async def go():
        made = reports(golem, 5)
        golem.store.put("triage", "on")
        golem.scheduler.triage_reports()
        golem.harness.script = [RunResult("verdict", answer([proposal("Fix the port", [made[0].id]), proposal("Back off", [made[1].id], "code"),
                                                             proposal("Say it plainly", [made[2].id])], [{"report": made[3].id, "why": "GitHub was down"}]),
                                          session_id="s")]  # fmt: skip
        await golem.step()
        port, backoff, plainly = sorted(golem.store.proposals(INTERNAL), key=lambda p: p.id)

        said = await golem.control.decide(backoff.id, False, "")  # no why needed (docs/ux R2)
        assert said == "Turned down “Back off”." and golem.store.report(made[1].id).state == "dismissed"
        said = await golem.control.dismiss(plainly.id)  # tells triage nothing; its reports go back for a later triage
        assert said == "Dismissed “Say it plainly”, telling triage nothing: its 1 report goes back to the next triage."
        back = golem.store.report(made[2].id)
        assert (back.state, back.proposal_id, back.triage_job, back.note) == ("new", None, None, "")
        assert golem.store.report(made[3].id).note == "GitHub was down"  # one it passed on stays as it was
        assert [p.id for p in golem.store.proposals(INTERNAL)] == [backoff.id, port.id]  # a dismissed one is as if never proposed
        await golem.control.decide(port.id, True, "")
        assert golem.store.report(made[0].id).state == "accepted"
        said = await golem.control.decide(port.id, False, "not worth it after all")  # taken, then not made (docs/ux R6)
        assert said == f"Not doing F{port.id}, “Fix the port”. golem's triage takes why into account next time."
        assert golem.store.proposal(port.id).state == "rejected" and golem.store.report(made[0].id).state == "dismissed"

    run(go())


def test_new_reports_join_the_fix_theyre_about_and_the_backlog_shows_its_top(golem):
    async def go():
        store = golem.store
        made = reports(golem, 5)
        store.put("triage", "on")
        golem.scheduler.triage_reports()
        golem.harness.script = [RunResult("verdict", answer([proposal("Fix the port", [made[0].id], priority="minor")]), session_id="s")]
        await golem.step()
        [port] = store.proposals(INTERNAL)

        more = reports(golem, 5, batch="b")
        store.db.execute("UPDATE jobs SET created_at = '2000-01-01T00:00:00+00:00'")
        job = golem.scheduler.triage_reports()
        update = {"fix": port.id, "reports": [more[0].id, more[2].id], "priority": "critical", "why": "4 more jobs stopped"}
        golem.harness.script = [RunResult("verdict", {**answer([]), "updates": [update, {"fix": 999, "reports": [more[4].id], "priority": "", "why": ""}]},
                                          session_id="s")]  # fmt: skip
        await golem.step()
        prompt = golem.harness.calls[-1].prompt
        assert f"- F{port.id} [minor] Fix the port (1 report(s)): Workers stop losing 20 turns a scaffold." in prompt  # the backlog, to add to
        assert "They see the top 5" in prompt and "add it to that fix in\n`updates`" in prompt

        port = store.proposal(port.id)
        assert store.proposals(INTERNAL) == [port] and port.priority == "critical"  # re-rated, not proposed again (docs/ux R4)
        assert json.loads(port.card)["rerated"] == {"from": "minor", "why": "4 more jobs stopped"}
        assert [r.id for r in store.proposal_reports(port.id)] == [made[0].id, more[0].id, more[2].id]
        assert store.report(more[4].id).proposal_id is None and store.report(more[4].id).state == "triaged"  # no such fix
        assert golem.chat.texts(STATUS)[-1].startswith("I triaged 5 report(s) about golem itself: nothing new worth a fix this time. 1 fix(es)")

        for i in range(triage.BACKLOG + 2):  # the backlog: the worst first, then the most reported, then the oldest (R3, R5)
            store.db.execute("INSERT INTO proposals (slug, job_id, lens, title, body, priority, created_at) VALUES (?, ?, 'code', ?, '', ?, ?)",
                             (INTERNAL, job.id, f"p{i}", "major" if i == 7 else "minor", "2026-11-29T00:00:00+00:00"))  # fmt: skip
        ranked = triage.ranked(store)
        assert [p.title for p in ranked[:3]] == ["Fix the port", "p7", "p0"]
        cited = store.add_report("bug", "minor", "something", job_id=3)
        store.db.execute("UPDATE reports SET proposal_id = ?, state = 'triaged' WHERE id = ?", (ranked[-1].id, cited.id))
        assert [p.title for p in triage.trim(store)] == ["p28", "p29", "p30"]  # p31 has a report: it ranks above them
        assert len(triage.ranked(store)) == triage.BACKLOG
        aside = [p for p in store.proposals(INTERNAL, ("dismissed",))]
        assert len(aside) == 3 and {p.reason for p in aside} == {"Set aside: the backlog was full"}

    run(go())


def test_trouble_that_comes_back_after_a_fix_golem_runs_is_news_for_30_days(golem):
    async def go():
        store = golem.store
        made = reports(golem, 5)  # made[1] and made[3] are golem's incidents
        store.put("triage", "on")
        golem.scheduler.triage_reports()
        golem.harness.script = [RunResult("verdict", answer([proposal("Retry merges", [made[1].id], "code")]), session_id="s")]
        await golem.step()
        [fix] = store.proposals(INTERNAL)
        await golem.control.decide(fix.id, True, "")

        again = store.file_incident("f1", "environment", "blocked", "merge failed 1")  # taken, not running yet: it counts up
        assert again.id == made[1].id and again.count == 2 and again.came_back is None
        triage.settle(store, {f"F{fix.id}": {"sha": "abc", "running": True}})
        back = store.file_incident("f1", "environment", "blocked", "merge failed 1", job_id=9)  # running it: news (docs/ux R7)
        assert back.id != made[1].id and (back.state, back.came_back, back.count) == ("new", fix.id, 1)
        assert store.file_incident("f1", "environment", "blocked", "merge failed 1").id == back.id  # then it counts up on that one

        reports(golem, 4, batch="c")
        store.db.execute("UPDATE jobs SET created_at = '2000-01-01T00:00:00+00:00'")
        golem.scheduler.triage_reports()
        golem.harness.script = [RunResult("verdict", answer([{**proposal("Retry merges harder", [back.id], "code"), "after": 0}]), session_id="s")]
        await golem.step()
        prompt = golem.harness.calls[-1].prompt
        assert f"- F{fix.id} Retry merges (fixed 0 day(s) ago)" in prompt and "Read those first" in prompt
        first = prompt.index("[came back after F")
        assert prompt[first - 40 : first].count(f"#{back.id} ") == 1 and first < prompt.index("[a worker]")  # listed before the rest
        [harder] = [p for p in store.proposals(INTERNAL, ("open",))]
        assert json.loads(harder.card)["after"] == fix.id  # its card says so, from the report

        store.db.execute("UPDATE proposals SET fixed_at = '2000-01-01T00:00:00+00:00' WHERE id = ?", (fix.id,))
        store.db.execute("UPDATE reports SET state = 'accepted', proposal_id = ? WHERE id = ?", (fix.id, back.id))
        settled = store.file_incident("f1", "environment", "blocked", "merge failed 1")
        assert settled.id != back.id and settled.came_back is None  # past 30 days a fix is settled: a report like any other
        assert store.fixed_lately() == []

    run(go())


def test_trouble_triage_passed_on_or_the_architect_turned_down_comes_back_when_it_repeats(golem):
    async def go():
        store = golem.store
        made = reports(golem, 5)  # made[1] and made[3] are golem's incidents: f1 and f3
        store.put("triage", "on")
        golem.scheduler.triage_reports()
        golem.harness.script = [RunResult("verdict", answer([proposal("Retry merges", [made[3].id], "code")], [{"report": made[1].id, "why": "GitHub was down"}]),
                                          session_id="s")]  # fmt: skip
        await golem.step()
        [fix] = store.proposals(INTERNAL)
        await golem.control.decide(fix.id, False, "merges are fine")

        for _ in range(4):  # passed on: it counts up quietly, four more times
            r = store.file_incident("f1", "environment", "blocked", "merge failed 1")
        assert (r.state, r.count) == ("triaged", 5)
        r = store.file_incident("f1", "environment", "blocked", "merge failed 1")  # the fifth: new again (docs/ux R8)
        assert (r.id, r.state, r.proposal_id, r.baseline) == (made[1].id, "new", None, 6)
        assert r.note == "Back: 5 more times since triage passed on it (“GitHub was down”)."
        assert store.file_incident("f3", "environment", "minor", "merge failed 3").state == "dismissed"  # turned down: one more is nothing
        store.db.execute("UPDATE reports SET impact = 'costly' WHERE id = ?", (made[3].id,))  # as if it had been costly so far
        worse = store.file_incident("f3", "environment", "blocked", "merge failed 3")  # but worse than ever is
        assert worse.state == "new" and worse.note == f"Back: 2 more times, now blocked since the Architect turned down its fix, F{fix.id} “Retry merges”: “merges are fine”."

        store.db.execute("UPDATE jobs SET created_at = '2000-01-01T00:00:00+00:00'")
        reports(golem, 3, batch="d")
        golem.scheduler.triage_reports()
        golem.harness.script = [RunResult("verdict", answer([]), session_id="s")]
        await golem.step()
        prompt = golem.harness.calls[-1].prompt
        assert "merge failed 1 (Back: 5 more times since triage passed on it (“GitHub was down”).)" in prompt
        assert "Look at it afresh" in prompt and store.report(made[1].id).baseline == 6

    run(go())


def test_a_triage_that_fails_or_asks_never_troubles_the_architect(golem):
    async def go():
        reports(golem, 5)
        golem.store.put("triage", "on")
        job = golem.scheduler.triage_reports()
        golem.harness.script = [RunResult("verdict", answer([], verdict="blocked"), session_id="s")]
        await golem.step()  # a question back is nothing to wait on: its answer stands
        assert golem.store.job(job.id).state == "done"
        assert golem.chat.texts(STATUS)[-1].startswith("I triaged 5 report(s) about golem itself: nothing new worth a fix this time.")

        reports(golem, 5, batch="b")
        golem.store.db.execute("UPDATE jobs SET created_at = '2000-01-01T00:00:00+00:00' WHERE id = ?", (job.id,))
        again = golem.scheduler.triage_reports()
        golem.harness.script = [RunResult("error", error="claude exited 1")] * 4
        for _ in range(4):
            await golem.step()
        assert golem.store.job(again.id).state == "failed"
        assert golem.chat.texts(STATUS)[-1] == "I couldn't finish triaging the reports about golem: claude exited 1"
        assert not [m for m in golem.store.db.execute("SELECT * FROM messages WHERE notify = 1")]  # nothing pushed
        assert all(r.source == "agent" or r.slug != INTERNAL for r in golem.store.reports())  # no incidents of its own

    run(go())


def test_a_triage_out_of_usage_waits_like_any_job(golem):
    async def go():
        reports(golem, 5)
        golem.store.put("triage", "on")
        job = golem.scheduler.triage_reports()
        golem.harness.script = [RunResult("limit", error="usage limit reached")]
        await golem.step()
        assert golem.store.job(job.id).state == "parked"
        soon = (datetime.now(UTC) + timedelta(minutes=31)).isoformat(timespec="seconds")
        assert golem.store.next_job(at=soon).id == job.id

    run(go())


def test_reports_and_triage_start_over_from_the_box(golem):
    from golem import digest, resetreports, stepreport
    from golem.store import DIGEST

    store = golem.store
    assert resetreports.plan(store) == resetreports.NOTHING
    made = reports(golem, 3)
    store.put("triage", "on")
    job = triage.start(store)
    golem.scheduler.ensure_steps(job)
    store.add_note(job.id, "look at the merge step")
    store.start_run(job.id, "triage", "opus", "")
    logs, scratch = golem.settings.job_logs(job.id), golem.settings.job_tmp(job.id)
    for folder in (logs, scratch):
        folder.mkdir(parents=True)
        (folder / "x").write_text("x")
    assert resetreports.busy(store).id == job.id  # it'd write about reports that are gone
    store.update_job(job.id, state="done")
    store.add_triaged(job.id, made[-1].id, [("Back off on GitHub errors", "Change: retry later.", "code", [made[1].id])], {made[0].id: "stale"})
    store.put_digest(INTERNAL, "Takes small fixes.", "2026-11-28T00:00:00+00:00")
    store.add_project("trees", "Trees", "")
    looked = store.add_job("trees", "change", "Look at its polish for things to propose", "proposals", start="propose")
    store.add_proposals("trees", looked.id, "polish", [("A project's own idea", "Change: polish it.")])
    store.put_digest("trees", "Likes polish.", "2026-11-28T00:00:00+00:00")
    asked = store.add_job(INTERNAL, "change", stepreport.REQUEST.format(1), "report", start="report")
    ours = store.add_job(INTERNAL, "change", digest.REQUEST.format(INTERNAL, "2026-11-28"), "digest", start=DIGEST)
    theirs = store.add_job(INTERNAL, "change", digest.REQUEST.format("trees", "2026-11-28"), "digest", start=DIGEST)
    store.db.execute("UPDATE jobs SET state = 'done'")

    text = resetreports.plan(store)
    assert text.startswith("This deletes, for good:\n- 3 report(s) about golem, new or old\n- 1 fix(es) golem proposed to itself (1 waiting on you")
    assert "- 3 of golem's own job(s) about them" in text and "Kept: triage (on) and its mode" in text
    assert resetreports.reset(store, golem.settings) == (3, 1, 3)
    assert store.reports() == [] and store.proposals(INTERNAL) == [] and store.digest(INTERNAL) is None
    assert [store.job(j.id) for j in (job, asked, ours)] == [None, None, None] and store.job(theirs.id) is not None
    assert store.steps(job.id) == [] and store.runs(job.id) == [] and not logs.exists() and not scratch.exists()
    assert [p.title for p in store.proposals("trees")] == ["A project's own idea"] and store.digest("trees")[0] == "Likes polish."
    assert store.get("triage") == "on" and resetreports.plan(store) == resetreports.NOTHING
    assert resetreports.main(["--force"]) == 2  # only --yes, or nothing to say what it'd do
