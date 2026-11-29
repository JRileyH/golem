"""What the Architect said about golem's proposals, condensed (digest.py, docs/ux decision R2): so
the prompts that make proposals don't grow with every decision."""

from __future__ import annotations

import asyncio

from golem import digest, proposals, triage
from golem.harness import RunResult
from golem.store import DIGEST, INTERNAL, TRIAGE


def run(coro):
    return asyncio.run(coro)


def decide(store, slug: str, job_id: int, n: int, start: int = 0) -> list:
    made = store.add_proposals(slug, job_id, "polish", [(f"Idea {i}", "x") for i in range(start, start + n)])[-n:]  # the job's, these last
    for i, p in enumerate(made):
        store.decide_proposal(p.id, i % 2 == 0, f"because {start + i}" if i % 3 == 0 else "")
        store.db.execute("UPDATE proposals SET decided_at = ? WHERE id = ?", (f"2026-11-{10 + (start + i) // 24:02d}T{(start + i) % 24:02d}:00:00+00:00", p.id))
    return made


def test_every_ten_decisions_are_condensed_into_a_brief_the_prompts_get_instead(golem):
    async def go():
        store = golem.store
        store.internal_project()
        made_by = store.add_job(INTERNAL, "change", "Triage golem's reports up to #1", "triage", start=TRIAGE)
        store.update_job(made_by.id, state="done")  # golem has nothing else to do
        decide(store, INTERNAL, made_by.id, digest.AFTER - 1)
        assert golem.scheduler.condense() is None  # nine: not yet
        decide(store, INTERNAL, made_by.id, 1, start=9)
        job = golem.scheduler.condense()
        assert (job.slug, job.start, job.worktree, job.priority) == (INTERNAL, DIGEST, 0, proposals.PRIORITY)
        assert digest.of(job) == (INTERNAL, "2026-11-10T09:00:00+00:00") and golem.scheduler.condense() is None  # one at a time

        golem.harness.script = [RunResult("verdict", {"verdict": "done", "message": "First brief.", "brief": "Takes small fixes; turned down Idea 1 (slow)."},
                                          session_id="s")]  # fmt: skip
        await golem.step()
        call = golem.harness.calls[-1]
        assert call.schema == digest.SCHEMA and call.label == "digest" and call.cwd == golem.settings.job_tmp(job.id) / "work"
        assert "fixes to golem itself" in call.prompt and "(none yet: this is the first)" in call.prompt and "$" not in call.prompt
        assert "- [polish] Idea 0 — accepted: “because 0”\n- [polish] Idea 1 — turned down\n" in call.prompt and "at most 300 words" in call.prompt
        assert store.job(job.id).state == "done"
        assert store.digest(INTERNAL)[:2] == ("Takes small fixes; turned down Idea 1 (slow).", "2026-11-10T09:00:00+00:00")

        decide(store, INTERNAL, made_by.id, 1, start=10)  # one more since
        assert golem.scheduler.condense() is None
        prompt = golem.scheduler.triage_prompt(made_by, store.project(INTERNAL))
        assert "Condensed from their earlier decisions:\n\nTakes small fixes; turned down Idea 1 (slow).\n\nSince then, newest first:\n\n- [polish] Idea 10" in prompt
        assert "Idea 3 —" not in prompt  # condensed: not word for word any more

        store.add_project("trees", "Trees", "")
        looked = store.add_job("trees", "change", "Look at its polish for things to propose", "proposals", start="propose")
        decide(store, "trees", looked.id, digest.AFTER, start=20)
        store.db.execute("UPDATE jobs SET state = 'done'")
        job = golem.scheduler.condense()
        assert digest.of(job)[0] == "trees"
        golem.harness.script = [RunResult("verdict", {"verdict": "done", "message": "m", "brief": ""}, session_id="s")] * 4
        await golem.step()
        assert store.digest("trees") is None and store.job(job.id).state == "parked"  # no brief: it tries again

        assert "Condensed" not in proposals.history("", []) and proposals.history("", []) == "(none yet: these are the first)"

        from golem import proposalspage
        shown = proposalspage.learned(store.digest(INTERNAL), None)  # on the Proposals tab and Reports' Triage card: never hidden
        assert "<summary>What golem has learned from your decisions</summary>" in shown and "Takes small fixes; turned down Idea 1 (slow)." in shown
        assert proposalspage.learned(None, None) == ""
        assert triage.name(store.proposals(INTERNAL)[0]).startswith("F")

    run(go())
