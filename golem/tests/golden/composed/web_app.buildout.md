1. If the Architect asked for changes (under "The Architect's feedback"), make those first,
   ahead of the rest of the plan. Update the plan if their feedback changed it.
2. Build out the rest of the plan: the spec's "after the MVP" list that's worth
   doing, with tests for core paths.
3. Polish: go through every screen in the browser at phone size and fix rough
   edges (spacing, empty states, loading, feedback on every action).

Add or update tests for the paths you touch, and keep the project's tests passing
(if the project has none yet, add one as skills/new-repo.md says).
Run the tests for what you touched, as you go and once more before you finish: the
unit tests for the code you changed, and the browser journeys for the pages you
changed: `golem tests <the files you changed>` lists them, and the project's
`AGENTS.md` says how to run one. If you changed code that
much else uses, run the project's fast checks whole too (unit tests, lint, types:
the ones that finish in a minute or two). Never run the whole `bin/test` or every
browser journey here: CI runs all of it once golem pushes, and golem sends back
anything that fails there to be fixed. Put long output in a file
(`<command> > $TMPDIR/test.log 2>&1; tail -5 $TMPDIR/test.log`), read what failed
from it rather than running it again to see, and rerun just those until they pass.

Check the result in a real browser as you go (skills/browser.md), at phone and
desktop sizes, and look at the screenshots: fix what looks wrong or feels clumsy.

## What this step is about

The Architect tried it, and their reply is under "The Architect's feedback": what they asked for comes first.
