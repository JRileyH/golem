The compiler, the linter, the tests and golem's kit rules already hold this project's
shape: types, layers, file places, tests beside routes and models, the kit's files. Don't
spend your turns on those. Look for what they can't see:

- **Live data.** A new column on a table that has rows needs a default (or to allow
  null): SQLite refuses to add a NOT NULL column without one, so the migration passes
  every test, on empty databases, and fails at deploy. Read each new migration's SQL.
- **What a loader sends.** `loaderData` goes to the browser whole: a loader returns
  only what its page shows, never a whole row with secrets in it (a password hash, a
  token, someone else's email).
- **Who's asking.** Once the project has accounts, every action that changes something,
  and every loader that reads someone's own data, checks who's signed in first.
- **Checked on the server.** What a model accepts is in its zod schema; a form's
  `required` or `maxLength` is a hint for people, not a check.
- **Missing things.** A URL for something that isn't there is a 404 (`throw data(…, { status: 404 })`), not a crash.
- **Queries.** No query inside a loop over rows: one query with a join or `inArray`.
- **Tests that check.** A test that calls an action checks what it changed (through the
  model), not only that it redirected.
