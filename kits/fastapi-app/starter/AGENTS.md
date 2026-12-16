# {{name}}

{{summary}} Live at {{golem.url}}

- **Kit:** golem's `fastapi-app` kit (`.golem/kit.json` says which version). `golem kit`
  shows its map (where each kind of thing goes), its generators and its recipes;
  `golem kit docs stack` has the exact versions and their APIs. Build the kit's way:
  `golem kit add <generator> …` writes a new part with its test, leaving `KIT-TODO`s to
  fill in.
- **Stack:** Python 3.13 with uv, FastAPI (sync routes), pydantic 2, SQLite through
  SQLAlchemy 2.1 with Alembic migrations, Jinja templates with htmx, pytest and Playwright,
  ruff and ty.
- **Run locally:** `uv sync`, then `uv run uvicorn app.main:app --reload --port ${PORT:-8000}`.
- **Test:** `bin/test` runs everything CI does: ruff, ty, the migrations check, the tests,
  the browser journeys. `bin/test --fast` runs all but the journeys, and
  `bin/test <file>...` just those tests (`bin/test tests/routes/test_<name>.py`).
- **Database:** change a table in `app/db/tables/`, then `bin/db-migration <what>`, and
  read what it made. Never edit a migration that's on main; if `bin/test` says this
  branch's migrations clash with main's, `bin/db-remake`.
- **Deploy:** golem merges to main and deploys the merge commit once the `build`
  workflow passes on it (see golem's deploy skill). The database lives in the `data`
  volume; system packages the image needs go in `deploy/apt-packages`.
- **Gotchas:** the kit's files (`ruff.toml`s, `ty.toml`, `pytest.ini`, the build,
  `bin/test`, `app/main.py`, `app/web.py` and the rest listed in the kit) are the kit's:
  golem's lint stops a push that changes them. A comment switching off a ruff rule or a
  type check (`# noqa`, `# type: ignore`) fails it too.
- **Design:** anything visible follows `docs/design.md` (once there is one); its tokens
  live in `app/static/css/tokens.css`.
- **golem's widget:** every page served to a browser loads
  `<script src="{{golem.widget}}" defer></script>` last in `<body>`, in
  `app/templates/layout.html` (the layout every page extends, error pages too).
