Rebuild this project on its new kit. golem has laid the kit's starter down on this
branch in place of the old code, keeping `docs/` and the behaviour checks in
`tests/behavior/`; the old app is on main (`git ls-tree -r --name-only origin/main`,
`git show origin/main:<path>`). The plan is `docs/specs/kit-switch.md`, and the
Architect's reply to it is under "The Architect's feedback".

1. Read the plan, `AGENTS.md` and `golem kit`, and take out the starter's example as
   the kit says.
2. Rebuild feature by feature, in the plan's order, with the kit's generators: its
   content, copy and assets brought across from main, and its look (`docs/design.md`
   if it has one). Code already in the new kit's language and on its libraries isn't
   rewritten: bring it across from main (`git checkout origin/main -- <path>`, then
   `git mv` it) into its place on the kit's map, and change only what the kit's checks
   and map need. A feature is done when its behaviour checks pass against this
   build. Change a check only where the plan says that behaviour changes.
3. The data: the new app takes the old one's over on its first start, once, as the
   plan says, and leaves the old data where it was. Keep the old data volume's name in
   `deploy/compose.yml` so the live data is there. Test the move on data in the old
   shape.
4. `bin/test` runs the behaviour checks with the rest, and CI runs it once golem pushes.
   Here, run each feature's behaviour checks as you finish it, and the fast checks
   whole at the end.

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

Message: what the Architect should try on the preview: every feature, on a copy of
the live data.

## What this step is about

The Architect tried it, and their reply is under "The Architect's feedback": what they asked for comes first.
