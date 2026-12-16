You are a fresh pair of eyes on the work this step is about (below). Review it
with skills/review.md against what it says to hold it to and `AGENTS.md` only:
don't trust earlier reasoning, read the diff and use the app.

Fix what you find, one commit per fix, each message saying what was wrong.

After each fix, run the tests for what it touched: the unit tests for that code and
the browser journeys for those pages. Never the whole suite: CI runs it once golem
pushes. If you changed no code (nothing, or only docs), run none.

Message: the most important thing you fixed.

## What this step is about

The work since the job last shipped: `git log --oneline c98714408e76..HEAD` and `git diff c98714408e76..HEAD`.

What each step since said:
- buildout: (what buildout said)

Hold it to: the Architect's request (above); `docs/brief.md`; `docs/specs/mvp.md`; what the Architect picked, with its files in `docs/design/rounds/` (under "Done so far"), and what they said about it; `docs/design.md`.
