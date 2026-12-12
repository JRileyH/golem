React Router 8 (framework mode) on TypeScript 7, SQLite through Drizzle, zod, Tailwind,
Vitest and Playwright. `AGENTS.md` says how to run and test it; `golem kit docs stack` has the
exact versions and their APIs as they are, which differ from what you may remember: read it
before writing against an API you're not sure of.

## Where things go

| What | Where | Its test |
| --- | --- | --- |
| A page or form at a URL | `app/routes/<name>.tsx` (flat-routes name: `notes.$id.edit`): its loader, action and page | `tests/routes/<name>.test.ts` |
| A JSON endpoint | `app/routes/<name>.ts`: a loader or action, no page | `tests/routes/<name>.test.ts` |
| A table | `app/db/schema/<name>.ts`, then `npm run db:generate -- --name <what changed>` | |
| Reading and writing a table, and what it accepts (zod) | `app/models/<name>.server.ts` | `tests/models/<name>.server.test.ts` |
| Part of a page | `app/components/<feature>/<Name>.tsx`; shared UI parts in `app/components/ui/` | `tests/components/`, where it has behaviour of its own |
| A plain helper, no I/O | `app/lib/<name>.ts` | with what uses it |
| The look: colors, type, shape | the tokens in `app/styles/theme.css` | |
| A journey through the app | `tests/e2e/<name>.spec.ts` | |
| Anything none of these fits | `app/custom/`, with a decision memory whose `paths` name it (skills/memory.md) | |

## Rules

- **Copy the shape of what's there.** The starter's notes feature (or what the project made
  of it) is how a feature is built here: table, model, routes, components, tests, journey.
  Build new ones the same way, not a second way.
- **Layers:** routes reach the database only through a model; components get their data from
  the route's loader, never from a model; `lib/` has no I/O. The linter holds these.
- **No way round the compiler:** no `any`, `!`, `as` (`as const` is fine), `@ts-` comments or
  lint-disable comments. Narrow with checks (`if (!x) throw …`); parse unknown data with zod.
- **Links** are `href("/notes/:id", { id })`, so a link to a route that doesn't exist fails the
  compiler.
- **Schema changes:** change the table's file, then `npm run db:generate -- --name <what>`.
  Never write or edit a migration by hand, and never touch one that's on main. If `npm run
  db:check` says this branch's migrations clash with main's, `npm run db:remake -- <name>`.
- **The kit's files stay as they are:** the configs, the build, `bin/test` and the rest
  `AGENTS.md` lists as the kit's. They're golem's kit's to change, not a project's.
- **Packages:** add one only when nothing in the stack does the job, and record why as a
  decision memory.
- **Tests:** every route and model has its test file, named after it. `bin/test` runs
  everything CI runs; `npx vitest run <file>` runs one.
