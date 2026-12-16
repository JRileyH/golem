Build what this step is about (below): the Architect's pick, their reply, the plan, or
their request.

1. Work out what the Architect wants. If it's a bug, reproduce it first.
2. For anything bigger than a small fix, with no plan before this step, write a
   short mini-spec in `docs/specs/` (what changes, what doesn't, how you'll know
   it works).
3. Make the change.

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

The Architect's request (above).
