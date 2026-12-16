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

What the Architect picked: (what choose said) Build that, from its files.
