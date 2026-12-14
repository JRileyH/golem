This project is moving to another kit: rebuilt on the new kit's starter, feature by
feature, in this job. Before anything is rebuilt, pin down what it does now, so the
rebuild can't quietly lose any of it:

1. Choose the kit it moves to: `golem kit choose <key> --why "<one line>"`, the one
   the Architect named, else the one that fits it best (`golem kit list`, `golem kit
   docs stack --kit <key>`). Moving to kit-less isn't a switch.
2. Write behaviour checks of what it does now, in `tests/behavior/`, written the way the
   new kit's stack card says (its "Behaviour checks": `golem kit docs stack --kit <key>`),
   a file per feature, each taking the site's address from `BASE_URL`. Cover every page,
   every action and every rule a person would notice, and find things by role, label and
   text, never by CSS classes or the old code's structure: the same checks must hold the
   rebuilt app. Each check makes the data it needs.
   Run them until they pass against the deployed commit served locally, never the live
   site: a `git worktree` in `$TMPDIR` of the commit `golem-deploy status` says is
   deployed, served on `$GOLEM_PORT` (`BASE_URL=http://127.0.0.1:$GOLEM_PORT`), with a
   password you set for it if it has one. Run one local server at a time: memory is
   shared with other workers. Then look at a page or two of the live site
   (`golem-screenshot "$GOLEM_URL"`) to see the local copy looks like it.
3. Write `docs/specs/kit-switch.md`: each feature, with its checks; anything the local
   copy did differently from the live site; the data the app keeps (on the server, in
   files, in the browser's storage) and where each piece goes in the new kit's tables;
   anything that changes or goes, and why; and the order to rebuild in.

Decide anything the request leaves open yourself and carry on: a choice a later
worker would otherwise undo is a decision memory (skills/memory.md).

Message: what it does, as the list of features you recorded, and how big the rebuild
is (features, tables, data to move), for the Architect to check before it starts.
