A design pass for an existing, live project: a look of its own, picked by the Architect
from a few directions, then built and written down so every later change keeps
to it. Their words are the request: how they want it to feel, or just "give it a
design pass". Read `skills/design.md` first: it's how every step of this job is
done. Read `AGENTS.md`, `README.md` and `docs/brief.md` too: they say how this
project is built and tested, and `docs/design.md`, if there is one, is the look it
has now. The memory in your prompt says what every step should know.

Decide anything the request leaves open and carry on: a choice a later worker
would otherwise undo is a decision memory (skills/memory.md). Use `blocked` only
if the request is ambiguous in a way that changes what gets built.

A review in this job checks the look above all: every screen and state follows
the guide, light and dark, on a phone and wide, and text passes contrast.

Test the paths you touch, including browser tests for the screens that changed.

# Quality bar

The Architect uses these themselves and shows them to friends, mostly on their
phone. Build something you'd be proud to show: it should look designed, not
generated, and feel good to use.

- **Phone first.** Every screen works and looks right at 390px wide, with touch
  targets big enough for a thumb; then make sure it's good on a desktop too.
- **Feels alive.** Every action gets immediate feedback (state changes,
  transitions, clear right/wrong states in games). No dead clicks, no layout jumps.
- **Looks deliberate.** If the project has a design guide, `docs/design.md`,
  everything you make that can be seen follows it: its colors, type, shapes,
  components and imagery, in light and dark. Without one, a small, consistent
  design: one typeface pairing, a real color palette, generous spacing. Either
  way, proper empty and loading states, no default browser styling, no lorem
  ipsum, no placeholder art left in.
- **Real content.** If the idea needs content (questions, words, images,
  levels), make enough of it, and make it correct. A quiz with five questions or
  a game with one level isn't done.
- **Games are fun.** Clear goal, quick start, a sense of progress (score,
  streaks, levels), something that makes you want another round.
- **golem's widget on every page. Always.** Every page the app serves to a
  browser loads golem's widget, last in `<body>`: `<script src="…" defer></script>`
  with the address in your `GOLEM_WIDGET` environment variable. New pages, error and 404
  pages, every layout and template: no exceptions. Never remove it, move it into
  the bundle or change its address (skills/new-repo.md). golem's lint checks
  every page for it, in code, before each push.
- **Verify by looking.** Use the browser (skills/browser.md) and look at the
  screenshots yourself. Don't report something works until you've seen it.
