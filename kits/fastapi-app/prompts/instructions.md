Python 3.13 with uv: FastAPI (sync routes), pydantic 2, SQLite through SQLAlchemy 2.1 with
Alembic migrations, Jinja templates with htmx, pytest and Playwright, ruff and ty. `AGENTS.md`
says how to run and test it; `golem kit docs stack` has the exact versions and their APIs as
they are, which differ from what you may remember: read it before writing against an API
you're not sure of.

## Where things go, and what makes them

| What | Where | Made by | Its test |
| --- | --- | --- | --- |
| A new kind of thing the app keeps | its table, model and (with `--pages`) list, detail and edit pages | `golem kit add resource <one> <many> [--pages]` | written with it |
| A page that shows something | a router in `app/routes/<area>.py`, its template in `app/templates/<area>/` | `golem kit add page <name>` | `tests/routes/test_<area>.py` |
| A page with a form | `app/routes/<name>.py`, `app/templates/<name>/_form.html` | `golem kit add form <name>` | `tests/routes/test_<name>.py` |
| JSON endpoints | `app/routes/api_<name>.py`, under `/api/<name>` | `golem kit add api <name>` | `tests/routes/test_api_<name>.py` |
| Reading and writing a table, and what it accepts (pydantic) | `app/models/<many>.py` | `resource` | `tests/models/test_<many>.py` |
| A table's change | `app/db/tables/<many>.py`, then `bin/db-migration <what changed>` | by hand | the model's |
| What the app does apart from the web and the database | `app/domain/` (subpackages by area) | by hand | `tests/domain/` |
| A piece of the look used in more than one place | a macro in `app/templates/ui/<name>.html`, styled in `app/static/css/ui.css` | `golem kit add component <name>` | `tests/ui/test_<name>.py` |
| A journey through the app | `tests/e2e/test_<name>.py` | `golem kit add e2e <name>` | itself |
| Work that runs outside a request (a queue, a timer) | `app/workers/<name>.py`, its `work(stop)` run in a thread by the app | by hand (the background-work recipe) | `tests/workers/test_<name>.py` |
| Accounts, and who's signed in | `app/auth/`, users and sessions | `golem kit add auth` | written with it |
| A plain helper, no I/O | `app/lib/<name>.py` | by hand | with what uses it |
| Data the app ships with (lists, reference data) | `app/data/` | by hand | |
| Scripts for what htmx can't do | `app/static/js/<name>.js`, ES modules, no build | by hand | a journey |
| The look: colours, type, shape | the tokens in `app/static/css/tokens.css` | by hand | |
| Anything none of these fits | `app/custom/`, with a decision memory whose `paths` name it (skills/memory.md) | by hand | |

`golem kit` lists the generators and their arguments. Use one whenever it makes what you
need: it writes the kit's shape, with its test, in files of their own. Then fill in each
`KIT-TODO` it left (golem's lint won't push one), run `uv run ruff format .`, and run its tests.

## Rules

- **Copy the shape of what's there.** What the generators write, and what the project has
  made with them, is how a feature is built here. Build new ones the same way, not a
  second way.
- **Layers:** routes reach the database only through a model (`DbSession` handed to its
  functions); models take and return pydantic models, never ORM rows, and know nothing of
  the web; the domain knows nothing of the web or the database; `lib/` has no I/O. Each
  folder's `ruff.toml` holds these.
- **Sync routes** (`def`, not `async def`): FastAPI runs them in its threads, so the
  database code is plain. An `async def` route that calls a model blocks every request.
- **Pages answer htmx and browsers alike:** `web.render(request, page, context, part=…)`
  returns the part alone to htmx (with a 200, errors and all) and the page to anyone else;
  after a save without htmx, `web.redirect(request, "<route name>")`. Every form works
  without JavaScript.
- **Forms are checked on the server:** `web.check(Model, form)` gives the model or each
  field's error. A template's `required` or `maxlength` is a hint for people, not a check.
- **Links** are `path('<route name>', item_id=…)` in templates and `web.redirect(request,
  "<route name>")` in routes: a name that isn't a route fails the page, and its test.
- **No way round the checks:** every function typed, no `Any` where a type will do, and no
  `# noqa`, `# type: ignore` or `# ty: ignore`. Fix what ruff and ty found.
- **Schema changes:** change the table's file, then `bin/db-migration <what>`, and read what
  it made. Never edit a migration that's on main. If `bin/test` says this branch's
  migrations clash with main's, `bin/db-remake`.
- **The kit's files stay as they are:** the configs, the build, `bin/test` and the rest
  `AGENTS.md` lists as the kit's. golem's lint stops a push that changes one.
- **Every file has its place:** a file the map has no place for goes in `app/custom/`,
  with a decision memory saying why. golem's lint stops a push with a file elsewhere.
- **Packages:** add one only when nothing in the stack does the job (`uv add <name>==<version>`,
  exact), and record why as a decision memory. The recipes' packages are fine. The kit's
  pinned versions move only when golem upgrades the kit. System packages the image needs go
  in `deploy/apt-packages`.
- **Tests:** every route and model has its test file, named after it. `bin/test <file>...`
  runs just those (journeys in the browser), and `bin/test --fast` everything but the
  browser: ruff, ty, the migrations and the unit tests. `bin/test` alone runs everything
  CI runs, and is CI's to run.
