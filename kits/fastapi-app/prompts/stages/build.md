## builds.skeleton

A skeleton that deploys, so hosting is proven before features are built. golem has laid
the kit's starter down as the first commit on your branch: the stack, its checks, the
build and deploy files, `AGENTS.md`, and a small notes feature built end to end, the
kit's example. Make it this project's:

1. Read `AGENTS.md`, run `golem kit` (the map and the generators) and read
   `golem kit docs stack`.
2. Delete the notes example: its table, model, routes, templates and tests
   (`app/db/tables/notes.py`, `app/models/notes.py`, `app/routes/notes.py`,
   `app/templates/notes/`, `tests/**/test_notes.py`), its migration in
   `app/db/migrations/versions/`, and its link in `app/templates/layout.html`'s nav.
3. If the spec's MVP (`docs/specs/mvp.md`) keeps some kind of thing (most do), make the
   main one with `golem kit add resource <one> <many> --pages`, and fill in its
   `KIT-TODO`s with its fields only: the MVP is the next step. Then make the first
   migration (`bin/db-migration <many>`). If it keeps nothing, skip this.
4. The home page (`app/templates/home/index.html`): the project's name and a line about
   it, styled simply with the tokens, linking to the list if there is one. The name lives
   in `app/data/site.json`. Change the nav in `app/templates/layout.html` to match.
5. A journey (`golem kit add e2e <name>`) through what's there: open the home page and,
   if there's a list, add one and see it.
6. `bin/test --fast` passes, and so does your journey (`bin/test tests/e2e/test_<name>.py`).
   Run it as the image does (`uv run uvicorn app.main:app --port
   $GOLEM_PORT`) and check the page in the browser (skills/browser.md).

Leave the kit's own files as they are (`AGENTS.md` lists them).

## builds.everything

1. Write a short spec paragraph in `README.md` (what it is, what it does), under the
   live URL. Put the Architect's request word for word in `docs/brief.md`.
2. golem has laid the kit's starter down: read `AGENTS.md`, `golem kit` and
   `golem kit docs stack`, then delete the notes example (table, model, routes,
   templates, tests, its migration and its link in the nav).
3. Build the whole thing in one pass with the kit's generators (`resource --pages` for
   each kind of thing it keeps, `page`, `form`, `component`, a journey through the main
   thing it's for), filling in every `KIT-TODO`, and fix what's broken or ugly in the
   browser at phone size.

Message: one or two sentences on what the Architect can do on the site. It's what they
read when golem tells them it's done.
