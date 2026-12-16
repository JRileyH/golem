"""A run at a glance (glance.py): where its time went and what went wrong, from its events."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from golem import glance
from golem.glance import SOME, SUITE, Glance

T0 = datetime(2026, 11, 26, 17, 0, tzinfo=UTC)


def at(seconds: float) -> str:
    return (T0 + timedelta(seconds=seconds)).isoformat()


def call(t: float, key: str, name: str, **data) -> dict:
    return {"type": "assistant", "timestamp": at(t), "message": {"content": [{"type": "tool_use", "id": key, "name": name, "input": data}]}}


def answer(t: float, key: str, text: str = "ok", error: bool = False) -> dict:
    return {"type": "user", "timestamp": at(t), "message": {"content": [{"type": "tool_result", "tool_use_id": key, "content": text, "is_error": error}]}}


# The checklist item from 2026-11-26: built for 2½ minutes, fumbled stopping a server, ran the
# whole Playwright suite into Claude Code's time limit, watched it, gave its verdict at 5:41, and
# went on to 10:33 re-sending it each time a watch woke it.
ITEM = [
    {"type": "system", "subtype": "init", "timestamp": at(0)},
    call(10, "e1", "Edit", file_path="src/App.svelte"), answer(20, "e1"),
    call(154, "b1", "Bash", command='pkill -f "vite preview"'), answer(155, "b1", "snapshot.sh: line 159: pkill: command not found", True),
    call(155, "b2", "Bash", command="ps -eo pid,args"), answer(158, "b2", "/bin/bash: line 1: ps: command not found", True),
    call(168, "b3", "Bash", command="CI=1 npx playwright test --reporter=line"),
    answer(288, "b3", "Command did not complete within its 120s timeout and was moved to the background (ID: b9j)."),
    call(291, "m1", "Monitor", command="until grep -q passed out", description="the suite"), answer(291, "m1", "Monitor started"),
    call(311, "s1", "Bash", command="sleep 5"), answer(316, "s1", ""),
    call(335, "k1", "Bash", command="kill 205028"), answer(337, "k1"),
    call(341, "v1", "StructuredOutput", verdict="blocked", message="0.59 against 0.6"), answer(341, "v1", "Structured output provided successfully"),
    call(592, "v2", "StructuredOutput", verdict="blocked", message="0.59 against 0.6"), answer(592, "v2", "Structured output provided successfully"),
    call(633, "v3", "StructuredOutput", verdict="blocked", message="0.59 against 0.6"), answer(633, "v3", "Structured output provided successfully"),
    {"type": "result", "subtype": "success", "timestamp": at(633)},
]


def test_where_a_runs_time_went_and_what_went_wrong():
    g = glance.of(ITEM)
    assert (g.tests, g.after) == (120, 292)  # the suite; 5:41 to 10:33
    assert g.waiting == 5  # the sleep (the Monitor call itself returned at once)
    assert g.work == 341 - 120 - 5
    assert g.test_runs == 1 and g.missing == ["pkill", "ps"] and g.timeouts == 1
    assert (g.slowest, g.slowest_public, g.slowest_seconds) == ("CI=1 npx playwright test --reporter=line", "Bash", 120)
    assert glance.times(g) == "tests 2m · waiting 5s · after its verdict 4m · work 3m"
    assert glance.warnings(g) == ["went on 4m after its verdict", "1 command hit the time limit", "not installed: pkill, ps"]
    assert glance.slowest(g, True) == "slowest: CI=1 npx playwright test --reporter=line (2m)" and glance.slowest(g, False) == "slowest: Bash (2m)"
    assert glance.doing(g, True) == ""  # it's over


def test_a_running_run_says_what_its_on_and_counts_it_up_to_now():
    reading = glance.Reading()
    for event in ITEM[:8]:  # into the suite, not back yet
        reading.read(event)
    g = reading.glance(T0 + timedelta(seconds=228))
    assert g.running and g.tests == 60 and g.after == 0
    assert glance.doing(g, True) == "now: CI=1 npx playwright test --reporter=line for 1m"
    assert glance.doing(g, False) == "now: Bash for 1m"  # commands are for the Architect signed in
    reading.read(ITEM[8])
    assert glance.doing(reading.glance(T0 + timedelta(seconds=300)), True) == "now: thinking for 12s"


def test_a_glance_keeps_and_steps_add_up_their_runs():
    g = glance.of(ITEM)
    back = Glance.from_json(g.to_json())
    assert back == g
    assert Glance.from_json("") is None and Glance.from_json("[1]") is None
    both = glance.merged([g, Glance(work=60, timeouts=1, missing=["lsof"])])
    assert both.work == g.work + 60 and both.timeouts == 2 and both.missing == ["lsof", "pkill", "ps"]
    assert glance.merged([]) is None


def test_secrets_are_masked_and_tests_told_from_other_commands():
    events = [
        {"type": "system", "subtype": "init", "timestamp": at(0)},
        call(1, "a", "Bash", command="curl -H 'token: s3cr3t-value' https://x"), answer(100, "a"),
        call(100, "b", "Bash", command="bin/test"), answer(130, "b", "Timed out 5000ms waiting for expect", True),  # a test's words: not a timeout
        {"type": "system", "subtype": "compact_boundary", "timestamp": at(131)},
    ]
    g = glance.of(events, mask=lambda text: text.replace("s3cr3t-value", "•••"))
    assert "s3cr3t" not in g.slowest and g.tests == 30 and g.timeouts == 0
    assert glance.warnings(g) == ["its context filled and was compacted"]


def test_events_whose_message_is_a_plain_string_are_passed_over():
    """Some events carry their message as a string, not an object: `just reglance` stopped at one."""
    from golem.watch import Steps

    events = [
        {"type": "system", "subtype": "init", "timestamp": at(0)},
        {"type": "system", "subtype": "notice", "message": "Something happened", "timestamp": at(1)},
        {"type": "assistant", "message": "a string", "timestamp": at(2)},
        {"type": "user", "message": ["not", "blocks"], "timestamp": at(3)},
        {"type": "rate_limit_event", "rate_limit_info": "rejected", "timestamp": at(4)},
        call(5, "b", "Bash", command="bin/test"), answer(65, "b"),
    ]
    g = glance.of(events)
    assert (g.test_runs, g.tests, g.limited) == (1, 60, 0)
    assert [line.rsplit("  ", 1)[1] for line in Steps(T0).lines(events)[1:]] == ["→ Bash bin/test", "← ok"]  # after "started on"


# Commands from mimic's logs (F54): naming a test tool isn't running the tests. In job 111's review,
# 10 of 15 "test runs" were Playwright screenshot scripts.
@pytest.mark.parametrize(
    "command",
    [
        'node --input-type=module <<\'EOF\'\nimport { chromium } from "playwright";\nconst b = await chromium.launch();\nEOF',
        "cat >> tests/test_x.py <<EOF\n@pytest.mark.slow\ndef test_x(): pass\nEOF",
        "tail -3 $TMPDIR/pytest.log",
        "grep pytest pyproject.toml",
        "npx playwright install chromium",
        "node shot.mjs  # takes playwright screenshots",
        "node -e \"import('playwright').then(p => p.chromium.launch()); console.log(1)\"",
        "git commit -m 'run pytest; fix it'",
    ],
)
def test_a_command_naming_a_test_tool_isnt_a_test_run(command):
    assert glance.test_run(command) == ""


@pytest.mark.parametrize(
    "command, kind",
    [
        ("timeout 590 uv run pytest -q tests/a.py", SOME),
        ("(bin/test > $TMPDIR/t.log 2>&1 &)", SUITE),
        ("uv run --with pytest-xdist pytest -n auto", SUITE),
        ('/usr/bin/time -f "%e s" bin/test', SUITE),
        ("CI=1 npx playwright test --reporter=line", SUITE),
        ("cd /work/mimic && bin/test 2>&1 | tail -20", SUITE),
        ("npx playwright test tests/e2e/quiz.spec.ts --reporter line", SOME),
        ("uv run pytest tests/test_a.py::test_one -x", SOME),
        ("pytest -k quiz", SOME),
        ("pytest --lf", SOME),
        ("npm test -- src/quiz.test.ts", SOME),
        ("npm run test", SUITE),
        ("npx vitest run", SUITE),
        ("npx vitest run src/quiz", SOME),
        ("go test ./...", SUITE),
        ("go test -run TestQuiz ./...", SOME),
        ("python -m pytest tests/", SUITE),
        ("bash -lc 'cd app && bin/test' 2>&1", SUITE),
        ("pytest tests/a.py && bin/test", SUITE),  # the whole suite once is a whole-suite run
        ("for f in tests/test_*.py; do uv run pytest -q $f; done", SOME),
        ("if bin/test; then echo ok; fi", SUITE),
        ("timeout -k 5 590 bin/test", SUITE),
        ("./bin/test tests/test_quiz.py", SOME),
        ("node --test", SUITE),
    ],
)
def test_a_test_run_is_the_whole_suite_or_the_tests_it_picks(command, kind):
    assert glance.test_run(command) == kind


def test_a_glance_tells_whole_suite_runs_from_targeted_ones():
    events = [
        {"type": "system", "subtype": "init", "timestamp": at(0)},
        call(0, "a", "Bash", command="uv run pytest -q tests/test_quiz.py"), answer(10, "a"),
        call(10, "b", "Bash", command="uv run pytest -q tests/test_quiz.py -k score"), answer(15, "b"),
        call(15, "c", "Bash", command="node shot.mjs <<'EOF'\nimport { chromium } from 'playwright'\nEOF"), answer(75, "c"),
        call(75, "d", "Bash", command="bin/test 2>&1 | tail -5"), answer(135, "d"),
    ]
    g = glance.of(events)
    assert (g.test_runs, g.full_test_runs, g.tests, g.full_tests, g.work) == (3, 1, 75, 60, 60)  # the screenshot is work
    assert glance.times(g) == "tests 1m (1 whole suite, 2 targeted) · work 1m"
    assert Glance.from_json(g.to_json()) == g
    # One kept from before counted differently: its runs are only a number.
    old = Glance.from_json('{"tests": 300, "test_runs": 8}')
    assert old.version == 0 and glance.times(old) == "tests 5m (8 runs)"
    assert glance.merged([g, old]).version == 0 and glance.merged([g, g]).full_test_runs == 2


@pytest.mark.parametrize(
    "command, whole",
    [
        ("bin/test > $TMPDIR/test.log 2>&1; tail -5 $TMPDIR/test.log", True),  # everything CI runs
        ("timeout 590 ./bin/test", True),
        ("bin/test --fast", False),  # the whole fast tier is a worker's to run
        ("bin/test tests/routes/test_notes.py tests/e2e/test_notes.py", False),
        ("bin/test tests/e2e", True),  # every journey
        ("uv run pytest tests/e2e tests/behavior/", True),
        ("npx playwright test", True),
        ("npm run e2e", True),
        ("npm run e2e -- tests/e2e/notes.spec.ts", False),
        ("npx playwright test -g notes", False),
        ("uv run pytest -n 2", False),  # the unit tests whole: a whole-suite run, but not everything
        ("bash -c 'cd app && bin/test'", True),
    ],
)
def test_everything_ci_runs_is_told_from_the_rest(command, whole):
    assert glance.everything(command) is whole
    assert glance.test_run(command) in (SUITE, SOME)


def test_a_glance_counts_runs_of_everything():
    events = [
        {"type": "system", "subtype": "init", "timestamp": at(0)},
        call(0, "a", "Bash", command="bin/test --fast"), answer(30, "a"),
        call(30, "b", "Bash", command="bin/test > $TMPDIR/test.log 2>&1"), answer(90, "b"),
        call(90, "c", "Bash", command="npm run e2e -- tests/e2e/a.spec.ts"), answer(100, "c"),
    ]
    g = glance.of(events)
    assert (g.version, g.test_runs, g.full_test_runs, g.everything_runs) == (glance.VERSION, 3, 2, 1)
    assert glance.merged([g, g]).everything_runs == 2
