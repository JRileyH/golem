"""Reading runs' logs again for their glances (reglance.py), once golem reads them differently."""

from __future__ import annotations

import gzip
import json

from test_glance import answer, at, call

from golem import reglance
from golem.glance import Glance
from golem.store import Step, Store


def log(path, *events) -> str:
    with gzip.open(path, "wt") as f:
        f.writelines(json.dumps(e) + "\n" for e in events)
    return str(path)


def test_glances_are_read_again_and_a_run_whose_log_is_gone_keeps_its_own(tmp_path):
    store = Store(tmp_path / "golem.db")
    store.add_project("mimic", "Mimic", "s")
    job = store.add_job("mimic", "change", "r", "feature")
    store.add_steps(job.id, [Step(0, job.id, 0, "agent", "review")])
    step = store.steps(job.id)[0]
    events = [
        {"type": "system", "subtype": "init", "timestamp": at(0)},
        call(0, "a", "Bash", command="node shot.mjs <<'EOF'\nimport { chromium } from 'playwright'\nEOF"), answer(30, "a"),
        call(30, "b", "Bash", command="uv run pytest -q tests/test_quiz.py"), answer(40, "b"),
        call(40, "c", "Bash", command="bin/test"), answer(100, "c"),
    ]
    old = json.dumps({"tests": 100, "test_runs": 3, "work": 0})  # the screenshot script counted
    read = store.start_run(job.id, "review", "opus", log(tmp_path / "1.jsonl.gz", *events), step.id)
    store.finish_run(read, "verdict", glance=old)
    gone = store.start_run(job.id, "review", "opus", str(tmp_path / "gone.jsonl.gz"), step.id)
    store.finish_run(gone, "verdict", glance=old)

    looked = reglance.regather(store, keep=False)
    assert (looked.read, looked.changed, looked.gone) == (1, 1, 1)
    assert store.run(read)["glance"] == old  # a dry run keeps nothing

    done = reglance.regather(store)
    g = Glance.from_json(store.run(read)["glance"])
    assert (g.test_runs, g.full_test_runs, g.tests, g.work) == (2, 1, 70, 30)
    assert store.run(gone)["glance"] == old
    assert reglance.said(done, True) == (  # over the runs read again: the one whose log is gone isn't compared
        "Read the logs of 1 run again: 1 glance changed. The logs of 1 run are gone: they keep their glances.\n\n"
        "Test runs a step, before → after (of them, the whole suite; of those, everything CI runs), over the steps that ran any:\n"
        "  mimic · review: 1 step · 3.0 → 2.0 (1.0; 1.0)\n"
    )
    assert reglance.regather(store).changed == 0  # once is enough
