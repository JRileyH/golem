## kit-pairs

Every route and model has its test file, named after it, so each change is checked where it's
made. Add each test listed: call the loader or action with `requestArgs`/`formArgs`
(tests/support/args.ts), as the tests beside it do. A generator writes the test with the file;
these were made by hand.

## kit-off-switches

A comment switching a lint rule or the compiler off (`oxlint-disable`, `eslint-disable`,
`@ts-ignore`, `@ts-expect-error`, `@ts-nocheck`) lets one mistake through every check after it.
Delete each, and fix the code the check found: narrow a type with a check, parse unknown data
with zod (`golem kit docs stack`).

## kit-migrations

A migration on main has run on the live database already, and won't run again: a change to it
never reaches the database, and one deleted breaks the next. Restore each listed (`git checkout
origin/main -- <path>`), and make the change as a new migration: change the table's file, then
`npm run db:generate -- --name <what>`.

## kit-pins

The kit's stack card, generators and checks were written and checked against exact versions. A
different version of one is a different API than every step is told. Set each back to the kit's
version in package.json and run `npm install` to bring the lock file with it. Versions move when
golem upgrades the kit.
