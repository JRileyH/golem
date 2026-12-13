## kit-pairs

Every route and model has its test file, named after it, so each change is checked where it's
made: `app/routes/scores.py` has `tests/routes/test_scores.py`, `app/models/scores.py` has
`tests/models/test_scores.py`. Add each test listed: a route's through the `client` fixture
(`client.get(...)`, `client.post(..., data=...)`), a model's on the `db` fixture, as the tests
beside it do. A generator writes the test with the file; these were made by hand.

## kit-off-switches

A comment switching a ruff rule or a type check off (`# noqa`, `# ruff: noqa`, `# type: ignore`,
`# ty: ignore`, `# pyright: ignore`) lets one mistake through every check after it. Delete each,
and fix the code the check found: give it a type, narrow with `isinstance` or a check that
raises, parse unknown data with a pydantic model (`golem kit docs stack`).

## kit-migrations

A migration on main has run on the live database already, and won't run again: a change to it
never reaches the database, and one deleted breaks the next. Restore each listed (`git checkout
origin/main -- <path>`), and make the change as a new migration: change the table's file, then
`bin/db-migration <what>`.

## kit-pins

The kit's stack card, generators and checks were written and checked against exact versions. A
different version of one is a different API than every step is told. Set each back to the kit's
version in pyproject.toml (`"name==version"`), then `uv lock` to bring uv.lock with it. Versions
move when golem upgrades the kit.
