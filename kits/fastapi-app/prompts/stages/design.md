## makes.restyle

Restyle the whole app from `docs/design.md` and its assets (skills/design.md), the
kit's way, so the look lives in one file and every part follows it:

1. **Tokens first,** in `app/static/css/tokens.css`: the guide's colours, type, radius
   and shadows as custom properties, and its fonts as files in `app/static/fonts/` with
   an `@font-face` each in that file. Dark: the same tokens again inside
   `@media (prefers-color-scheme: dark) { :root { … } }`, so nothing else changes for
   it. Keep the token names the styles already use (`--color-page`, `--color-surface`,
   `--color-text`, `--color-muted`, `--color-line`, `--color-brand`,
   `--color-brand-text`, `--color-danger`, `--radius-ui`); add new ones beside them.
2. **Then the shared parts:** the UI macros in `app/templates/ui/` and their styles in
   `app/static/css/ui.css` to the guide's components, then each page's templates and
   `app/static/css/app.css`, then `app/templates/layout.html`'s header, nav and footer.
   Tokens only: no raw colours or sizes, no `style=` attributes. A new shared part:
   `golem kit add component <name>`.
3. **Icons and the manifest** in `app/static/img/`, linked from `layout.html`'s
   `<head>` with `static()`.
4. Check it in a real browser on a phone and wide, light and dark
   (`golem-screenshot --dark`), beside the picked direction's pages in
   `docs/design/rounds/`. `bin/test --fast` passes; CI runs the journeys, which find things
   by role and label, so a restyle shouldn't break them. If building it showed the guide was wrong
   somewhere, fix the guide.
