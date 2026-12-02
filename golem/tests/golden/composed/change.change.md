Build what this step is about (below): the Architect's pick, their reply, the plan, or
their request.

1. Work out what the Architect wants. If it's a bug, reproduce it first.
2. For anything bigger than a small fix, with no plan before this step, write a
   short mini-spec in `docs/specs/` (what changes, what doesn't, how you'll know
   it works).
3. Make the change.

Add or update tests for the paths you touch, and keep all the project's tests
passing (if the project has none yet, add one as skills/new-repo.md says).
While you work, run only the tests for what you touched (the project's
`AGENTS.md` says how to run one). The whole suite can be slow: run it once, when
you're done, not in the background as you go, with its output in a file:
`bin/test > $TMPDIR/test.log 2>&1; tail -5 $TMPDIR/test.log`. Read what failed
from that file rather than running it again to see, and rerun just those until
they pass. Run the whole suite again only if you changed code after it.

Check the result in a real browser as you go (skills/browser.md), at phone and
desktop sizes, and look at the screenshots: fix what looks wrong or feels clumsy.

## What this step is about

The Architect's request (above).
