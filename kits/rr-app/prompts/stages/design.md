## makes.restyle

Restyle the whole app from `docs/design.md` and its assets (skills/design.md), the
kit's way, so the look lives in one file and every part follows it:

1. **Tokens first,** in `app/styles/theme.css`: the guide's colours, type, radius and
   shadows as `@theme` tokens (`--color-brand` gives `bg-brand` and `text-brand`), and
   its fonts as files in `public/fonts/` with an `@font-face` each in that file. Dark:
   the same tokens again inside `@media (prefers-color-scheme: dark) { :root { … } }`,
   so nothing else changes for it. Keep the token names the parts already use (`page`,
   `surface`, `ink`, `muted`, `line`, `brand`, `brand-ink`, `danger`, `ui`); add new
   ones beside them.
2. **Then the shared parts** in `app/components/ui/` to the guide's components, then
   each feature's components in `app/components/<feature>/`, then the pages and
   `app/root.tsx`'s nav and layout. Tokens only: no raw colours or sizes, no inline
   styles. A new shared part: `golem kit add component ui <Name>`.
3. **Icons and the manifest** in `public/`, linked from `app/root.tsx`'s `links()`.
4. Check it in a real browser on a phone and wide, light and dark
   (`golem-screenshot --dark`), beside the picked direction's pages in
   `docs/design/rounds/`. `bin/test --fast` passes; CI runs the journeys, which find things by role and
   label, so a restyle shouldn't break them. If building it showed the guide was wrong
   somewhere, fix the guide.
