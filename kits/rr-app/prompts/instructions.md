React Router 8 (framework mode) on TypeScript 7, SQLite through Drizzle, zod, Tailwind,
Vitest and Playwright. `AGENTS.md` says how to run and test it; `golem kit docs stack` has the
exact versions and their APIs as they are, which differ from what you may remember: read it
before writing against an API you're not sure of.

## Where things go, and what makes them

| What | Where | Made by | Its test |
| --- | --- | --- | --- |
| A new kind of thing the app keeps | its table, model and (with `--pages`) list, new, detail and edit pages | `golem kit add resource <one> <many> [--pages]` | written with it |
| A page that shows something | `app/routes/<name>.tsx` (flat-routes name: `scores.$id`) | `golem kit add page <name>` | `tests/routes/<name>.test.ts` |
| A page with a form | `app/routes/<name>.tsx` | `golem kit add form <name>` | `tests/routes/<name>.test.ts` |
| A JSON endpoint | `app/routes/<name>.ts` (`api.scores`) | `golem kit add api <name>` | `tests/routes/<name>.test.ts` |
| Reading and writing a table, and what it accepts (zod) | `app/models/<name>.server.ts` | `resource` | `tests/models/<name>.server.test.ts` |
| A table's change | `app/db/schema/<name>.ts`, then `npm run db:generate -- --name <what changed>` | by hand | the model's |
| Part of a page | `app/components/<feature>/<Name>.tsx`; shared parts in `app/components/ui/` | `golem kit add component <feature> <Name>` | `tests/components/<feature>/<Name>.test.tsx` |
| A journey through the app | `tests/e2e/<name>.spec.ts` | `golem kit add e2e <name>` | itself |
| A plain helper, no I/O | `app/lib/<name>.ts` | by hand | with what uses it |
| The look: colors, type, shape | the tokens in `app/styles/theme.css` | by hand | |
| Anything none of these fits | `app/custom/`, with a decision memory whose `paths` name it (skills/memory.md) | by hand | |

`golem kit` lists the generators and their arguments. Use one whenever it makes what you
need: it writes the kit's shape, with its test, in files of their own. Then fill in each
`KIT-TODO` it left (golem's lint won't push one), and run its tests.

## Rules

- **Copy the shape of what's there.** What the generators write, and what the project has
  made with them, is how a feature is built here. Build new ones the same way, not a
  second way.
- **Layers:** routes reach the database only through a model; components get their data
  from the route's loader, never from a model; `lib/` has no I/O. The linter holds these.
- **No way round the compiler:** no `any`, `!`, `as` (`as const` is fine), `@ts-` comments
  or comments switching a lint rule off. Narrow with checks (`if (!x) throw …`); parse
  unknown data with zod.
- **Links** are `href("/scores/:id", { id })` in every `to=`, `action=` and `redirect()`,
  so a link to a route that doesn't exist fails the compiler.
- **Schema changes:** change the table's file, then `npm run db:generate -- --name <what>`.
  Never write or edit a migration by hand, and never touch one that's on main. If `npm run
  db:check` says this branch's migrations clash with main's, `npm run db:remake -- <name>`.
- **The kit's files stay as they are:** the configs, the build, `bin/test` and the rest
  `AGENTS.md` lists as the kit's. golem's lint stops a push that changes one.
- **Every file has its place:** a file the map has no place for goes in `app/custom/`,
  with a decision memory saying why. golem's lint stops a push with a file elsewhere.
- **Packages:** add one only when nothing in the stack does the job, and record why as a
  decision memory. The kit's pinned versions move only when golem upgrades the kit.
- **Tests:** every route and model has its test file, named after it. `bin/test <file>...`
  runs just those (journeys in the browser, against a build), and `bin/test --fast`
  everything but the build and the browser: types, lint, migrations and the unit tests.
  `bin/test` alone runs everything CI runs, and is CI's to run.
