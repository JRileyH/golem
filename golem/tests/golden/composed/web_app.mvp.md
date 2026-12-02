Build the first version, the MVP, from the plan (`docs/specs/mvp.md`), with
tests for its core paths. The Architect tries it on the live site next: this is what they
see first.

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

Message: what to try and, briefly, what's deliberately not there yet.

## What this step is about

The plan (`docs/brief.md`, `docs/specs/mvp.md`). It said: (what spec said)
