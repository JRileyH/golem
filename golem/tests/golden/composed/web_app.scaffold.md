A skeleton that deploys, so hosting is proven before features are built.

1. Follow skills/new-repo.md: app skeleton, `Dockerfile`, `deploy/compose.yml`,
   the build workflow, `AGENTS.md`, `CLAUDE.md`, `README.md`. A styled page with
   the project's name and a line about it is enough for the app itself.
2. Build it locally the way the Dockerfile does and check the page in the
   browser (skills/browser.md).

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

The plan (`docs/brief.md`, `docs/specs/mvp.md`). It said: (what spec said)
