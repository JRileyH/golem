## builds.skeleton

A skeleton that deploys, so hosting is proven before features are built. golem has laid
the kit's starter down as the first commit on your branch: the stack, its checks, the
build and deploy files, `AGENTS.md`, and a small notes feature built end to end, the
kit's example. Make it this project's:

1. Read `AGENTS.md`, run `golem kit` (the map and the generators) and read
   `golem kit docs stack`.
2. Delete the notes example: its table, model, routes, component, tests and journey
   (`app/db/schema/notes.ts`, `app/models/notes.server.ts`, `app/routes/notes.*`,
   `app/components/notes/`, `tests/**/notes*`), and its migration folder in
   `app/db/migrations/`.
3. If the spec's MVP (`docs/specs/mvp.md`) keeps some kind of thing (most do), make the
   main one with `golem kit add resource <one> <many> --pages`, and fill in its
   `KIT-TODO`s with its fields only: the MVP is the next step. Then make its migration
   (`npm run db:generate -- --name <many>`). If it keeps nothing, skip this.
4. The home page (`app/routes/_index.tsx`): the project's name and a line about it,
   styled simply with the theme's tokens, linking to the list if there is one. The name
   and the line live in `app/lib/site.ts`. Change the nav in `app/root.tsx` to match.
5. A journey (`golem kit add e2e <name>`) through what's there: open the home page and,
   if there's a list, add one and see it.
6. `bin/test` passes. Build it as the Dockerfile does (`npm run build`, then
   `npm run start` on your port) and check the page in the browser (skills/browser.md).

Leave the kit's own files as they are (`AGENTS.md` lists them).
