## base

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

## builds.auto

Build what this step is about (below): the Architect's pick, their reply, the plan, or
their request.

1. Work out what the Architect wants. If it's a bug, reproduce it first.
2. For anything bigger than a small fix, with no plan before this step, write a
   short mini-spec in `docs/specs/` (what changes, what doesn't, how you'll know
   it works).
3. Make the change.

## pick

Build what the Architect picked from the options an earlier step made. Their pick and
where its files are is under "Done so far"; what they said about it is under
"The Architect's feedback".

1. Start from the picked option's files in `docs/options/`: they're what the Architect
   chose, so match them, and reuse the sprites, styles and code there rather
   than starting again. Make any changes they asked for ("B, but bigger eyes"), or
   combine options if that's what they picked. If they didn't pick one (the pick
   was skipped or left to you), build the strongest and say which in your
   message.
2. Carry it through the whole app: every screen, asset and state the choice
   touches, not just what the screenshots showed. For anything bigger than a
   small change, write a short mini-spec in `docs/specs/` first. Check the
   result next to the option's screenshots.
3. Record the choice as a decision memory (skills/memory.md): which option, and
   the Architect's words, with `by: architect`.
   Leave `docs/options/` as it is: it's the record of what they were shown.

## builds.skeleton

A skeleton that deploys, so hosting is proven before features are built.

1. Follow skills/new-repo.md: app skeleton, `Dockerfile`, `deploy/compose.yml`,
   the build workflow, `AGENTS.md`, `CLAUDE.md`, `README.md`. A styled page with
   the project's name and a line about it is enough for the app itself.
2. Build it locally the way the Dockerfile does and check the page in the
   browser (skills/browser.md).

## builds.first-version

Build the first version, the MVP, from the plan (`docs/specs/mvp.md`), with
tests for its core paths. The Architect tries it on the live site next: this is what they
see first.

Message: what to try and, briefly, what's deliberately not there yet.

## builds.rest

1. If the Architect asked for changes (under "The Architect's feedback"), make those first,
   ahead of the rest of the plan. Update the plan if their feedback changed it.
2. Build out the rest of the plan: the spec's "after the MVP" list that's worth
   doing, with tests for core paths.
3. Polish: go through every screen in the browser at phone size and fix rough
   edges (spacing, empty states, loading, feedback on every action).

## builds.everything

1. Write a short spec paragraph in `README.md` (what it is, what it does), under
   the live URL. Put the Architect's request word for word in `docs/brief.md`.
2. Set the repo up with skills/new-repo.md.
3. Build the whole thing in one pass, and fix what's broken or ugly in the
   browser at phone size.

Message: one or two sentences on what the Architect can do on the site. It's what they
read when golem tells them it's done.

## builds.upgrade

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

Message: what changed for the Architect to try on the preview, in a sentence or two
(often nothing they'd see).

## builds.switch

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

Message: what the Architect should try on the preview: every feature, on a copy of
the live data.

## care.quick

Keep tests light: the image build is the only required check.

## care.thorough

Test thoroughly: unit tests for the logic, and browser tests (Playwright) for
the main and changed flows, running in CI. Hold the screenshots to the quality
bar, and the spec's if there is one. Smoke test the production build locally:
build it, serve it, and run the main flow in the browser.
