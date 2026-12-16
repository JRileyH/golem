Move this project's code to the newer version of its kit. golem has already rewritten
the kit's own files (its configs, `bin/test`, `.golem/kit.json`); what's left is the
code the project owns. The kit's changelog, from the version it was on to the new one,
oldest first:

$problem

1. Follow each section in order: run the commands it gives (codemods, `npm install`),
   and make the code changes it describes, across the whole project, not only the
   example it shows.
2. Leave the kit's own files as golem wrote them: if one seems wrong, say so in your
   message rather than changing it back.
3. Get the tests passing: the project's fast checks whole (unit tests, lint, types),
   and the browser journeys for what the changelog changed; CI runs every journey once
   golem pushes. A test that fails because the framework now behaves differently is
   fixed in the code, as the changelog says; never by loosening the test.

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

Message: what changed for the Architect to try on the preview, in a sentence or two
(often nothing they'd see).

## What this step is about

The Architect's request (above).
