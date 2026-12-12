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

Hold it to the kit's changelog since the version main is on (`git show origin/main:.golem/kit.json`, then `golem kit changes --since <that version>`): every section followed, across the whole project.

## What this step is about

The work since the job began: `git log --oneline 80437a44a661..HEAD` and `git diff 80437a44a661..HEAD`.

What each step since said:
- upgrade: (what upgrade said)

Hold it to: the Architect's request (above).
