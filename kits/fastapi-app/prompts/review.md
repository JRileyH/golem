ruff, ty, the tests and golem's kit rules already hold this project's shape: types,
layers, file places, tests beside routes and models, the kit's files. Don't spend your
turns on those. Look for what they can't see:

- **Live data.** A new column on a table that has rows needs a `server_default` (or to
  allow None): SQLite refuses to add a NOT NULL column without one, so the migration
  passes every test, on empty databases, and fails at deploy. Read each new migration,
  and check a rename isn't a drop and an add (which loses the column's data).
- **What a page or endpoint sends.** A template sees what the route gives it and an
  endpoint answers with its return type: a pydantic model with only what's shown, never
  a model that carries a password hash, a token or someone else's email.
- **Who's asking.** Once the project has accounts, every route that changes something,
  and every one that reads someone's own data, takes `SignedIn` and checks the thing is
  theirs.
- **Checked on the server.** What a model accepts is in its pydantic model, and routes
  go through `web.check`; a form's `required` or `maxlength` is a hint for people, not a
  check.
- **Missing things.** A URL for something that isn't there is a 404
  (`raise HTTPException(status_code=404, …)`), not a crash.
- **Blocking.** No `async def` route that calls a model or other blocking code; no
  long work (a PDF, an email) inside a request that people wait on without a reason
  (the background-work recipe).
- **Queries.** No query inside a loop over rows: one query with a join, `in_()` or
  `selectinload`.
- **Escaping.** Jinja escapes what it prints; `| safe` and `Markup()` only on what the
  app made itself, never on what a person typed.
- **Tests that check.** A test that posts a form checks what it changed (through the
  model), not only that it redirected.
