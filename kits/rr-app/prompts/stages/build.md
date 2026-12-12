## builds.skeleton

A skeleton that deploys, so hosting is proven before features are built. golem has laid
the kit's starter down as the first commit on your branch: the stack, its checks, the
build and deploy files, `AGENTS.md`, and a small notes feature built end to end as the
kit's example. Make it this project's:

1. Read `AGENTS.md` and `golem kit docs stack`. Run `bin/test` once to see the starter
   pass as it is.
2. The notes example: if the spec's MVP (`docs/specs/mvp.md`) keeps a list of some kind
   of thing (most do), turn the notes into that thing, in the same shape: its table, model,
   list page, form, their tests and journey, renamed and reshaped, not a second pattern
   beside the first. Just its fields and that one list and form: the MVP is the next step.
   If nothing in the spec is like it, delete the notes example (table, model, routes,
   component, tests, journey).
3. Either way, the notes migration is still this branch's own: run
   `npm run db:remake -- <what the schema is now>` so the project's first migration is its
   own, and no notes table ships that it doesn't need.
4. The home page (`app/routes/_index.tsx`): the project's name and a line about it, styled
   simply with the theme's tokens, linking to the list if there is one. The name and the
   line live in `app/lib/site.ts`.
5. `bin/test` passes. Build it as the Dockerfile does (`npm run build`, then
   `npm run start` on your port) and check the page in the browser (skills/browser.md).

Leave the kit's own files as they are (`AGENTS.md` lists them).
