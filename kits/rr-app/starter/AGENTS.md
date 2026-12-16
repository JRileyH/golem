# {{name}}

{{summary}} Live at {{golem.url}}

- **Kit:** golem's `rr-app` kit (`.golem/kit.json` says which version). `golem kit`
  shows its map (where each kind of thing goes), its generators and its recipes;
  `golem kit docs stack` has the exact versions and their APIs. Build the kit's way:
  `golem kit add <generator> …` writes a new part with its test, leaving `KIT-TODO`s to
  fill in.
- **Stack:** TypeScript 7 (strictest), React Router 8 in framework mode (flat routes in
  `app/routes/`), SQLite through Node's `node:sqlite` with Drizzle ORM 1.0, zod 4,
  Tailwind 4, Vitest and Playwright, Oxlint.
- **Run locally:** `npm ci`, then `npm run dev` (port from `PORT`, else 5173).
- **Test:** `bin/test` runs everything CI does: types, lint, migrations check, unit
  tests, the build, the browser journeys. `bin/test --fast` runs all but the build and the
  journeys, and `bin/test <file>...` just those tests (`bin/test tests/routes/<route>.test.ts`).
- **Database:** change a table in `app/db/schema/`, then `npm run db:generate -- --name <what>`.
  Never edit a migration that's on main; if `db:check` says this branch's migrations
  clash with main's, `npm run db:remake -- <what>`.
- **Deploy:** golem merges to main and deploys the merge commit once the `build`
  workflow passes on it (see golem's deploy skill). The database lives in the `data`
  volume.
- **Gotchas:** the kit's config files (`tsconfig.json`, `.oxlintrc.json`, the build,
  `bin/test` and the rest listed in the kit) are the kit's: golem's lint stops a push
  that changes them. A comment switching off a lint rule or the compiler fails it too.
- **Design:** anything visible follows `docs/design.md` (once there is one); its tokens
  live in `app/styles/theme.css`.
- **golem's widget:** every page served to a browser loads
  `<script src="{{golem.widget}}" defer></script>` last in `<body>`, in `app/root.tsx`
  (the document every page shares, error pages too).
