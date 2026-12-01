A new project: a spec, a skeleton deployed to prove hosting, an MVP
that the Architect tries, a design pass they pick the look in, the rest of the spec, a
review with fresh eyes, and docs.

The Architect is the product manager, not a reviewer of details. Decide names,
libraries, layouts and similar yourself, and record one a later worker would
otherwise undo as a decision memory (skills/memory.md). The look is theirs to
pick: until the design pass after the MVP, keep it simple and tidy; from then on,
anything visible follows `docs/design.md`.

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
