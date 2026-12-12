You are a fresh pair of eyes on the work this step is about (below). Review it
with skills/review.md against what it says to hold it to and `AGENTS.md` only:
don't trust earlier reasoning, read the diff and use the app.

Fix what you find, one commit per fix, each message saying what was wrong.

Don't run the whole test suite to start with: the step that built this ran it,
and shipping runs it again. As you fix, run only the tests for what you touched.
After your last fix, run the whole suite once, with its output in a file:
`bin/test > $TMPDIR/test.log 2>&1; tail -5 $TMPDIR/test.log`. Read what failed
from that file and rerun just those until they pass. If you changed no code
(nothing, or only docs), don't run it at all.

Message: the most important thing you fixed.

Also, for this step:

Hold it to the behaviour checks in tests/behavior/ and the plan in docs/specs/kit-switch.md: every feature the old app had, on the new kit. A check loosened without the plan saying why is a finding.

## What this step is about

The work since the job began: `git log --oneline 80437a44a661..HEAD` and `git diff 80437a44a661..HEAD`.

What each step since said:
- record: (what record said)
- rebuild: (what rebuild said)

Hold it to: the Architect's request (above); `tests/behavior/`; `docs/specs/kit-switch.md`.
