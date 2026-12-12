# The bench: one app, grown the same way on any kit

A fixed script for building the same app on two kits (or a kit and `none`) and comparing
how each grows (docs/kits/README.md, "Comparing kits"). It's also the kits' final test:
between them, the brief and the changes use every part of `rr-app` a real project would.
Not a kit (no `kit.yml`): golem doesn't load it.

## Running it

1. **New project**, from the New project form, with `brief.md`'s request word for word.
   Kit: the one under test (or **Auto**, to test the plan step choosing). Same mode on
   every run.
2. **Check in** when it asks: reply "looks good" and pick the design round's
   recommendation, so every run gets the same answers.
3. **Each change in `changes.md`**, in order, as a request on the project's page, once the
   one before is live (promote it if it's staged). Changes 5 and 6 go **together**: set
   Project settings → Changes at once to 2 first, and send both before either finishes,
   so their migrations clash and the kit's way of remaking them is tested.
4. **Read the results:** Insights (Usage by kit; each change's time to live and fix
   loops), `just compare <slug-a> <slug-b>` for the two projects side by side, and the
   code. Write what it showed in `docs/kits/learnings.md`.

## What each change tests

| # | Change | What it uses |
| --- | --- | --- |
| brief | Plants and when they're due | the starter, `golem kit choose` (on Auto), the skeleton step's `resource`, `db:remake` on the first migration |
| 1 | A photo of each plant | the uploads recipe, an `api` route serving files, the data volume |
| 2 | Rooms, and filtering by room | a column on a table with rows (a default), a filter in the URL |
| 3 | Accounts | the `auth` generator and the accounts recipe, data that's someone's own, moving existing rows to an owner |
| 4 | Watering history, paged | a page joining two tables, the pagination recipe |
| 5 + 6 | Fertilising, and a share link (together) | two migrations at once (`db:check`, `db:remake`), a token route |
| 7 | Overdue plants in red | a change to something early, the design guide's tokens |
| 8 | Due this week, by room | an aggregate query, a new page in the nav |
