# fastapi-app's stack, as it is

The exact versions this kit pins, and what's different about them from what you may
remember. Where this and your memory disagree, this is right: it was written against
these versions, and every API in it was checked by building with them.

## Python 3.13 and uv

- **uv runs everything:** `uv sync` makes `.venv` from `uv.lock`; `uv run <tool>` runs a
  tool from it (`uv run pytest`, `uv run alembic …`). There's no pip, no
  `requirements.txt` and no activating a virtualenv.
- **A package:** `uv add "name==1.2.3"` (exact: the kit's packages are pinned, and yours
  should be too) writes pyproject.toml and uv.lock. A package for tests only:
  `uv add --dev …`. The kit's own pins move only when golem upgrades the kit.
- **Today's syntax** (ruff's `UP` rules hold it): `list[str]`, `X | None`, `type` aliases,
  generics as `def first[T](items: list[T]) -> T`, `match`. `datetime.now(UTC)`, never a
  naive datetime (ruff's `DTZ`).
- **The app isn't a package to install** (`[tool.uv] package = false`): imports are
  absolute from the repo's root, `from app.models import scores`, never relative.

## FastAPI 0.168 (Starlette 1.10)

- **Routers are found:** every module in `app/routes/` has a `router = APIRouter()`, and
  `app/main.py` includes them all. Never edit `main.py`; never include a router by hand.
  Pages' routers are `APIRouter(include_in_schema=False)`, so only the API is in
  `/api/docs`. An area's pages live in one module (`scores.py` has `/scores`,
  `/scores/{item_id}`, its edit and delete).
- **Routes are sync `def`.** FastAPI runs them in a thread pool; the database code is
  plain and blocking. `async def` only for a route that awaits something and touches no
  model; an `async def` that calls a model blocks every request.
- **Dependencies are `Annotated`** (ruff's `FAST` rules): `session: DbSession`,
  `user: SignedIn`, `form: web.FormFields`. Never `= Depends(...)` as a default.
- **Every route has a name** (`@router.get("/scores", name="scores")`), and links use it:
  `path('scores')` in a template, `web.redirect(request, "score", item_id=…)` in a route.
- **Errors:** `raise HTTPException(status_code=404, detail="…")`. A browser gets the
  error page (`app/templates/errors/error.html`), `/api/` gets JSON. A 3xx raised from a
  dependency (`SignedIn`) is a redirect.
- **Starlette 1.10's TestClient** uses `httpx2`, not `httpx` (the kit pins it); `import
  httpx` isn't there.
- **The API:** JSON endpoints under `/api/<name>` (the `api` generator), each returning a
  pydantic model as its return type: that's its response, validated, and its schema in
  `/api/docs`.

## pydantic 2.14 and pydantic-settings 2.16

- **A model's two pydantic models:** what one is (`Score`, `from_attributes=True`, made
  from its row with `Score.model_validate(row)`) and what a new or changed one must be
  (`NewScore`, its fields checked with `Field(min_length=…, max_length=…, ge=…)`).
  `model_dump()`, `model_validate()`, `model_config = ConfigDict(...)`: never v1's
  `.dict()`, `.parse_obj()` or `class Config`.
- **A form:** `web.check(NewScore, form)` gives `(model, {})` or `(None, errors by
  field)`. A form's fields are strings; pydantic turns `"3"` into `3` for an `int` field.
  A model's `list[str]` field gets every value sent under its name (checkboxes, a
  multiple select), and `[]` for none. An error about the whole form (a
  `model_validator`'s) is `errors["form"]`, shown by `form_error(errors)` from
  `ui/field.html`.
- **Settings** are `app/settings.py`'s `Settings` (`settings().database_path`), from the
  environment by name (`DATABASE_PATH`). Add one as a typed field with a default.

## SQLAlchemy 2.1 on SQLite, and Alembic 1.20

- **One table a file** in `app/db/tables/`, a class named `<Thing>Row`:
  `name: Mapped[str] = mapped_column(String(200))`, `notes: Mapped[str | None]`,
  `created_at: Mapped[datetime] = mapped_column(default=now)` (a `datetime` column keeps
  UTC: it must be given one with a timezone, and it comes back with one). Links:
  `owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)`.
- **Only models use tables.** A model function takes the session first and returns
  pydantic models: `def listed(session: Session) -> list[Score]`. Queries are 2.x
  style: `session.scalars(select(ScoreRow).where(ScoreRow.owner_id == id_))`,
  `session.get(ScoreRow, id_)`, `session.scalar(select(func.count()).select_from(ScoreRow))`.
  Never `session.query(...)` (1.x). A function that changes data ends with
  `session.commit()`.
- **No query in a loop:** load related rows with one query (`.where(X.id.in_(ids))`, a
  join, or `selectinload` on a relationship).
- **Migrations:** change a table's file, then `bin/db-migration <what changed>`: it
  compares the tables with a scratch database at the latest migration and writes the
  difference to `app/db/migrations/versions/`. Read it: a renamed column comes out as a
  drop and an add (write `op.alter_column(…, new_column_name=…)` instead), and SQLite
  changes columns in batch mode (`with op.batch_alter_table(...)`), which it writes for
  you. Never touch a migration that's on main. They run as the app starts.
- **A new column on a table with rows** needs `server_default=` (or to allow None):
  SQLite can't add a NOT NULL column without one, and the live database has rows even
  when the tests' empty ones don't.
- **Clashes:** `bin/test` fails when this branch's migrations and main's both follow the
  same one (two heads). `bin/db-remake` moves this branch's own on top of main's,
  as they are: nothing is made again, so a migration written by hand comes along.
- **The checks:** `alembic check` in `bin/test` fails when a table changed without its
  migration.

## Pages: Jinja 3.1 and htmx 2.0

- **Templates** live in `app/templates/<area>/`: a page extends `layout.html`
  (`{% extends "layout.html" %}`, blocks `title`, `head`, `content`); a part a page
  includes, which htmx asks for alone, starts with `_` (`_list.html`). Jinja's own
  expressions are always written with spaces, `{{ item.name }}`.
- **In every template:** `path('<route name>', item_id=…)`, `static('css/app.css')` (the
  address with its content's hash), `site_name`, `request`.
- **Answering htmx:** `web.render(request, "scores/index.html", context,
  part="scores/_list.html", status=422)` gives htmx the part alone (with a 200, so it
  swaps it in, errors and all) and anyone else the page with `status`. A form carries
  both `action=` and `hx-post=`, so it works without JavaScript too. After a save
  without htmx: `web.redirect(request, "scores")` (a 303).
- **htmx 2:** `hx-post`, `hx-get`, `hx-target="#scores"`, `hx-swap="outerHTML"`,
  `hx-trigger`, `hx-confirm`. It doesn't swap a 4xx or 5xx, which is why errors come back
  as a 200 to it. No `hx-on` handlers with code in them: a script that's needed is an ES
  module in `app/static/js/`, loaded with `<script type="module" src="{{ static('js/x.js') }}">`.
- **UI macros** in `app/templates/ui/`: `button(label, kind="primary"|"quiet"|"danger")`,
  `field(name, label, value=, error=, type=, multiline=)`, `{% call card() %}…{% endcall %}`.
  Extra keyword arguments become attributes (`field(..., autocomplete="email")`).
  Import them in each template that uses them (`{% from "ui/field.html" import field %}`).
  A macro gets only its arguments: give it URLs, not `path()`.
- **Styles:** `tokens.css` holds every colour, font, size and space as a custom
  property; `ui.css` styles the macros; `app.css` the app's own pages. Modern CSS, no
  build: nesting, `@layer`, `:is()`, `clamp()`. Tokens only, never raw colours. `base.css`
  is the kit's.
- **Escaping:** Jinja escapes everything it prints. `| safe` or `Markup()` only on HTML
  the app made itself, never on what someone typed.

## Safety, built in

- **Cross-site requests:** `app/main.py` refuses a POST, PUT, PATCH or DELETE that a
  browser says came from another site (`Origin`, `Sec-Fetch-Site`). With the session
  cookie's `SameSite=Lax`, that's the defence against forged forms: there's no token to
  add to forms. So another site's pages can't call the API from a browser either; scripts,
  servers and phone apps can.
- **Accounts** (`golem kit add auth`, then the accounts recipe): passwords hashed with
  scrypt (two at a time, so a flood of sign-ins can't take the memory), a random session
  token in an HttpOnly cookie (`__Host-session` over https, so no other app on the domain
  can set it), kept only as its hash. Ten wrong passwords in a row and the account waits a
  quarter of an hour. An htmx request that isn't signed in is sent to sign in whole
  (`HX-Redirect`), not given the sign-in page as its part.
- **Headers:** `nosniff`, a strict referrer policy, and no framing by other sites
  (`X-Frame-Options`, `frame-ancestors`) on every response.
- **Size:** a request body over `max_body_mb` (settings, 20 by default) is refused with a
  413 before anything keeps it. An app taking bigger uploads raises it in its settings.
- **Bad addresses:** a page's path or query that doesn't parse (`/things/abc`) is the
  error page, a 404 or 400; the API answers with pydantic's JSON.

## Workers

- **Long-running work** goes in `app/workers/<name>.py` as `def work(stop: Event) -> None`:
  `app/main.py` runs each in a thread from the app's start until `stop` is set as it
  stops. A worker loops on `while not stop.wait(seconds):`, reaches the database through
  models with `with new_session() as session:`, and logs and carries on when one round
  fails. The background-work recipe has one.

## ruff 0.17 and ty 1.4

- **`uv run ruff format .`** after writing code (bin/test checks it's formatted),
  `uv run ruff check --fix .` for what it can fix itself, `uv run ty check` for types.
- **What they hold:** every function's parameters and return typed (`ANN`); no `print`
  (`T20`: use `logging.getLogger(__name__)`); no commented-out code; no bare
  `except Exception` that swallows it (`BLE`); pathlib, not `os.path`; security (`S`:
  no `subprocess` with a shell, no `pickle`, no SQL built from strings).
- **The layers are import rules:** `app/routes/` and `app/workers/` can't import
  `sqlalchemy` or a table; `app/models/` can't import FastAPI or the web; `app/domain/`
  can't import either. Each folder's `ruff.toml` says so (`TID251`).
- **ty** checks every import is a package pyproject.toml lists
  (`missing-direct-dependency`), and that what may be None is checked before it's used.
- No `# noqa`, `# type: ignore` or `# ty: ignore`: golem's lint fails a push with one.
  Fix the code.

## Tests: pytest 9 and Playwright 1.66

- **Fixtures** (`tests/support/`): `client`, the app on a fresh database migrated as the
  live one is (`client.get("/scores")`, `client.post("/scores", data={...})`,
  `headers={"HX-Request": "true"}` for what htmx gets); `db`, a session on a fresh
  database, for models; `site_url`, the running app, for the browser.
- **Every route and model has its test file:** `tests/routes/test_<module>.py`,
  `tests/models/test_<module>.py`, `tests/workers/test_<module>.py`. A test that posts a
  form checks what it changed.
- **Journeys** (`tests/e2e/test_<name>.py`) drive a real browser against the app started
  on an empty database: `page.goto(f"{site_url}/scores")`, find things by role and label
  (`page.get_by_role("button", name="Save")`, `page.get_by_label("Name")`), and
  `expect(...)` what a person would see.
- Unit tests run in parallel (`-n auto`; on golem, `-n "$PYTEST_WORKERS"`, as `bin/test`
  does, to fit its memory cap); warnings are errors.
- **Running some:** `bin/test <file or folder>...` runs only those tests, the journeys among
  them in the browser after the rest; `bin/test --fast` runs every check but the browser
  journeys. CI runs `bin/test` whole.

## Behaviour checks

What an app did before a switch of kits, kept as checks the rebuilt app must pass, in
`tests/behavior/`: pytest-playwright tests, a file per feature (`test_notes.py`), each
going to `site_url`, which is `BASE_URL` when it's set. Run them against a running site with
`BASE_URL=<address> uv run pytest tests/behavior`; `bin/test` runs them against the app
it starts, with the journeys.
