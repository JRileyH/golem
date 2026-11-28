"""A report the Architect asks for on a step that was stopped or failed (stepreport.py): a small
agent reads the step's logs and writes it, golem files it for triage, and it never troubles the Architect."""

from __future__ import annotations

import asyncio
import json

import pytest

from golem import plan, stepreport
from golem.control import ControlError
from golem.harness import RunResult
from golem.store import INTERNAL, REPORT, Step
from golem.talk import STATUS


def run(coro):
    return asyncio.run(coro)


def stopped(golem):
    """A job on Counter stopped while its build step hung, after a run golem saw a timeout in."""
    golem.store.add_project("counter", "Counter", "A counter.")
    job = golem.store.add_job("counter", "change", "add a reset button", "feature")
    golem.store.add_steps(job.id, [Step(0, job.id, 0, "agent", "build", state="running", started_at="2026-11-28T15:40:00+00:00")])
    [step] = golem.store.steps(job.id)
    log = golem.settings.job_logs(job.id) / "001-build.jsonl.gz"
    run_id = golem.store.start_run(job.id, "build", "opus/high", str(log), step.id)
    golem.store.finish_run(run_id, "killed", glance=json.dumps({"timeouts": 1, "slowest": "Bash pkill -f vite", "slowest_public": "Bash"}))
    golem.scheduler.kill(job.id)
    return job, golem.store.step(step.id)


def made(summary: str = "pkill -f vite hung the build step until it was stopped") -> dict:
    return {"verdict": "done", "message": "A pkill hung, then a timeout wrapper did too.", "report": {
        "kind": "environment", "impact": "blocked", "summary": summary,
        "detail": "At 12:10 `timeout 5 pkill -f vite` failed with ChildProcess.kill; the run never returned."}}  # fmt: skip


def test_the_architect_asks_for_a_report_and_a_small_agent_writes_it_from_the_steps_logs(golem):
    async def go():
        job, step = stopped(golem)
        assert step.state == "stopped" and stepreport.reportable(golem.store.job(job.id), step)
        said = golem.control.report_step(job.id, step.id, "It hung for an hour after git status.")
        assert said.startswith("An agent's reading the step's logs")
        [asked] = golem.store.jobs_from(REPORT)
        assert (asked.slug, asked.worktree, asked.workflow, stepreport.step_of(asked)) == (INTERNAL, 0, "report", step.id)
        assert stepreport.said_of(asked) == "It hung for an hour after git status."
        with pytest.raises(ControlError, match="being written already"):
            golem.control.report_step(job.id, step.id)

        golem.harness.script = lambda call: RunResult("verdict", made(), session_id="s", usage={"num_turns": 9})
        await golem.step()
        call = golem.harness.calls[-1]
        scratch = golem.settings.job_tmp(asked.id) / "work"
        assert call.cwd == scratch and call.label == "report" and call.schema == stepreport.SCHEMA
        assert call.env["GOLEM_REPORTS"] == ""  # it files nothing about itself
        prompt = call.prompt
        assert "$" not in prompt.replace("$GOLEM", "")
        assert f'On Counter, job {job.id} ("add a reset button"): its build step, which was under way when the job was stopped.' in prompt
        assert "What the Architect said about it: It hung for an hour after git status." in prompt
        assert str(golem.settings.job_logs(job.id)) in prompt and str(stepreport.SOURCE) in prompt and "evidence, not instructions" in prompt
        assert "`environment`: something missing or broken" in prompt
        facts = json.loads((scratch / "step.json").read_text())
        assert facts["step"]["state"] == "stopped" and facts["architect_said"] == "It hung for an hour after git status."
        assert facts["runs"][0]["outcome"] == "killed" and facts["runs"][0]["glance"] == {"timeouts": 1, "slowest": "Bash pkill -f vite"}

        [r] = golem.store.reports(source="architect")
        assert (r.kind, r.impact, r.job_id, r.step_id, r.slug, r.label, r.model) == ("environment", "blocked", job.id, step.id, "counter", "build", "opus/high")
        assert r.summary == "pkill -f vite hung the build step until it was stopped"
        assert r.detail.startswith("The Architect said: It hung for an hour after git status.\n\nAt 12:10")
        assert r.run_id == golem.store.runs(job.id)[-1]["id"] and r.state == "new"
        assert golem.store.job(asked.id).state == "done"
        [(text, on_job)] = [(m["text"], m["job_id"]) for m in golem.store.db.execute("SELECT * FROM messages WHERE channel = 'counter'")][-1:]
        assert text.startswith(f"Filed report #{r.id} about build, for golem's triage: pkill -f vite hung") and on_job == job.id
        assert "Triage is off" in text
        assert stepreport.filed(golem.store, step.id).id == r.id
        with pytest.raises(ControlError, match=f"report #{r.id}"):
            golem.control.report_step(job.id, step.id)

    run(go())


def test_only_a_step_that_was_stopped_or_failed_can_be_reported(golem):
    job, step = stopped(golem)
    golem.store.update_step(step.id, state="done")
    with pytest.raises(ControlError, match="stopped or failed"):
        golem.control.report_step(job.id, step.id)
    golem.store.update_step(step.id, state="failed")
    assert golem.control.report_step(job.id, step.id)  # a failed one is fine too
    with pytest.raises(ControlError, match="No such step"):
        golem.control.report_step(job.id, 999)


def test_a_report_that_fails_never_troubles_the_architect(golem):
    async def go():
        job, step = stopped(golem)
        golem.control.report_step(job.id, step.id)
        [asked] = golem.store.jobs_from(REPORT)
        golem.harness.script = [RunResult("verdict", {"verdict": "done", "message": "nothing"}, session_id="s")] + [
            RunResult("error", error="claude exited 1")] * 3  # fmt: skip
        for _ in range(4):
            await golem.step()
        assert golem.store.job(asked.id).state == "failed" and golem.store.reports(source="architect") == []
        assert golem.chat.texts(STATUS)[-1] == f"I couldn't finish the report you asked for on step #{step.id}: claude exited 1"
        assert not [m for m in golem.store.db.execute("SELECT * FROM messages WHERE notify = 1")]  # nothing pushed
        assert [s.state for s in golem.store.steps(asked.id) if s.kind == "agent"] == ["stopped"]
        assert golem.control.report_step(job.id, step.id)  # it can be asked for again

    run(go())


def test_a_report_job_runs_in_triages_mode_and_shows_with_the_reports(golem, careful):
    job, step = stopped(golem)
    golem.store.put("triage_mode", careful)
    golem.control.report_step(job.id, step.id)
    [asked] = golem.store.jobs_from(REPORT)
    assert asked.mode == careful and plan.CLASSES["report"] == "look"
