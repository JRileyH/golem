# rr-app's stack, as it is

The exact versions this kit pins, and what's different about them from what you may
remember. Where this and your memory disagree, this is right: it was written against
these versions, and every API in it was checked by building with them.

## React Router 8, framework mode

- **It isn't Remix.** Import from `react-router`, never `@remix-run/*` (Remix 2's
  packages) or `react-router-dom` (only a re-export, kept for old code). Remix 3 is a
  different framework, not built on React: nothing from it applies here.
- **Routes are files** in `app/routes/`, named the flat-routes way: `.` is `/`,
  `$id` is a param, `_index` is a folder's index, a leading `_` is a layout with no
  URL of its own, a trailing `_` on a segment stops it nesting in its parent's layout,
  `[.]` is a literal dot. `notes.$id.edit.tsx` is `/notes/:id/edit`. `app/routes.ts`
  reads them all: never edit it, never add a route table.
- **Types come from the route's own file:** `import type { Route } from "./+types/<file name>";`
  then `Route.LoaderArgs`, `Route.ActionArgs`, `Route.ComponentProps`. The page gets
  `loaderData` and `actionData` as props, typed: don't call `useLoaderData` in a route.
  `npm run typecheck` generates the types first (`react-router typegen`). On golem, run it
  as `npm run typecheck -- --singleThreaded`, as `bin/test` does: tsc's parallel checkers
  can overrun golem's memory cap.
- **Loaders and actions return plain objects.** `data(value, { status })` only to set a
  status or headers; `redirect(url)` returns a `Response`. There is no `json()` and no
  `defer()`: return a promise inside the object to stream it.
- **Links are checked:** `href("/notes/:id", { id })` builds a URL from a route's
  pattern and fails the compiler for a route that doesn't exist. Use it in every `to=`,
  `action=` and `redirect()`.
- **Forms:** `<Form method="post">` posts to the route's own `action`; `useNavigation()`
  says when it's submitting; `useFetcher()` posts without navigating.
- **Middleware is always on** (no flag in 8). `context` in a loader is a
  `RouterContextProvider`: `createContext()` makes a key, middleware sets it,
  `context.get(key)` reads it. Use it for the signed-in user once the project has
  accounts (the recipe).
- **Server-only code** goes in `*.server.ts` files; the build refuses to send one to
  the browser. Models are `.server.ts`.
- **`meta()`** returns a list of `{ title }` and `{ name, content }`; write it with no
  arguments unless it needs the loader's data.
- **Imports:** `~/` is `app/` (`import { site } from "~/lib/site";`).

## Drizzle ORM 1.0 (rc.6) on `node:sqlite`

- **One table per file** in `app/db/schema/`. Columns take their name from the key:
  `text: text().notNull()`, no name string. `integer({ mode: "boolean" })`,
  `integer({ mode: "timestamp_ms" })` for dates.
- **The database is `db`** from `~/db/client.server`, and only models import it.
- **Queries are awaited**, even though SQLite here is synchronous underneath:
  `await db.select().from(notes).where(eq(notes.id, id))`. `.returning()` gives an
  array: take `[0]` and check it.
- **No relational query API** (`db.query.*`) unless the project defines relations
  with `defineRelations`; joins with `.innerJoin()` / `.leftJoin()` are the default.
- **Migrations are folders** in `app/db/migrations/`, `<UTC timestamp>_<name>/`
  with `migration.sql` and `snapshot.json`, and no journal. Make one with
  `npm run db:generate -- --name <what it does>` after changing the schema; never write
  or edit one by hand, and never touch one that's on main. They run when the app starts.
- **A new column on a table with rows** needs `.default(…)` or to allow null: SQLite
  can't add a NOT NULL column without a default, and the live database has rows even
  when the tests' empty ones don't.
- **Clashes:** `npm run db:check` fails when this branch's migrations clash with
  main's (both altering one column). Fix it with `npm run db:remake -- <name>`, which
  throws away this branch's own migrations and makes one on top of main's.

## zod 4

- Schemas for what a model accepts live in the model (`NewNote` in
  `notes.server.ts`), so every way in checks the same.
- `schema.safeParse(value)` then `.success`; field errors for a form:
  `z.flattenError(result.error).fieldErrors` (not `error.flatten()`).
- String formats are top-level: `z.email()`, `z.url()`, `z.uuid()`, not
  `z.string().email()`. A custom message is the second argument or `{ error: "…" }`.

## Tailwind 4

- No `tailwind.config.js`. The theme is CSS: tokens in `app/styles/theme.css` under
  `@theme` (`--color-brand` gives `bg-brand`, `text-brand`). `app/app.css` imports
  Tailwind and the theme: don't edit it.
- Use the tokens (`text-muted`, `border-line`, `rounded-ui`), not raw colours, so a
  design pass changes the look in one file.

## TypeScript 7

- The native compiler: `tsc` is fast enough to run after every change. There's no
  `baseUrl`; `types` is listed explicitly in `tsconfig.json`.
- Strictest settings, and the ways round them are lint errors: no `any`, no `!`, no
  `as` (but `as const`), no `@ts-` comments. Narrow with checks (`if (!x) throw …`),
  parse unknown data with zod.
- Node runs `.ts` files directly (type stripping): `scripts/*.ts` need no build.

## Oxlint, not ESLint

- `npm run lint` is Oxlint with type-aware rules. There's no ESLint config and
  `eslint-*` packages don't apply. Comments switching a rule off fail golem's lint:
  fix the code instead.
- Folder rules: components never import models, the database or `.server` files; routes
  reach the database only through models; models know nothing of pages; `lib/` is
  plain helpers.

## Tests

- **Vitest 5** for routes and models: call the loader or action with
  `requestArgs(path)` or `formArgs(path, fields)` from `tests/support/args.ts`. Each
  test file gets its own fresh database in memory.
- **Playwright 1.66** for journeys in `tests/e2e/`, against the built app. Find things
  by role and label (`getByRole("button", { name: "Save" })`), as a person would.
- Every route and model has its test file, named after it.
- **Running some:** `bin/test <file or folder>...` runs only those tests, the journeys among
  them in the browser against a build, after the rest; `bin/test --fast` runs every check
  but the build and the journeys. CI runs `bin/test` whole.

## Behaviour checks

What an app did before a switch of kits, kept as checks the rebuilt app must pass, in
`tests/behavior/`: Playwright tests (`@playwright/test`), a file per feature
(`notes.spec.ts`), each taking the site's address from `BASE_URL`
(`test.use({ baseURL: process.env.BASE_URL })` is already in `playwright.config.ts`).
Run them against a running site with `BASE_URL=<address> npx playwright test tests/behavior`;
`bin/test` runs them against the built app with the journeys.
