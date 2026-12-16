You are a fresh pair of eyes on the work this step is about (below). Review it
with skills/review.md against what it says to hold it to and `AGENTS.md` only:
don't trust earlier reasoning, read the diff and use the app.

Fix what you find, one commit per fix, each message saying what was wrong.

After each fix, run the tests for what it touched: the unit tests for that code and
the browser journeys for those pages. Never the whole suite: CI runs it once golem
pushes. If you changed no code (nothing, or only docs), run none.

Message: the most important thing you fixed.

Also, for this step:

Hold it to the kit's changelog since the version main is on (`git show origin/main:.golem/kit.json`, then `golem kit changes --since <that version>`): every section followed, across the whole project.

## What this step is about

The work since the job began: `git log --oneline 80437a44a661..HEAD` and `git diff 80437a44a661..HEAD`.

What each step since said:
- upgrade: (what upgrade said)

Hold it to: the Architect's request (above).
