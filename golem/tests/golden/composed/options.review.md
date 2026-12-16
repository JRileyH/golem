You are a fresh pair of eyes on the work this step is about (below). Review it
with skills/review.md against what it says to hold it to and `AGENTS.md` only:
don't trust earlier reasoning, read the diff and use the app.

Fix what you find, one commit per fix, each message saying what was wrong.

After each fix, run the tests for what it touched: the unit tests for that code and
the browser journeys for those pages. Never the whole suite: CI runs it once golem
pushes. If you changed no code (nothing, or only docs), run none.

Message: the most important thing you fixed.

## What this step is about

The work since the job began: `git log --oneline 80437a44a661..HEAD` and `git diff 80437a44a661..HEAD`.

What each step since said:
- options: (what options said)
- change: (what change said)

Hold it to: the Architect's request (above); what the Architect picked, with its files in `docs/options/` (under "Done so far"), and what they said about it; this job's mini-spec in docs/specs/, if it has one.
