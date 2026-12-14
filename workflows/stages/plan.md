## base

Decide anything the request leaves open yourself and carry on: a choice a later
worker would otherwise undo is a decision memory (skills/memory.md).

## writes.spec

Turn the request into a spec. The repo is new: it has only a README.

1. Write `docs/brief.md`: the Architect's request word for word, then the brief (name,
   one-paragraph summary, who it's for).
2. Write `docs/specs/mvp.md` with skills/spec-writing.md: the MVP, what comes
   after it, what's out of scope, and the bar for "good" (see the quality bar).
3. The stack. If the project has no kit yet ("Choosing the kit", above), choose
   the one that fits what the Architect asked for with `golem kit choose <key>
   --why "<one line>"`: a kit fixes the stack, the layout and the checks, so
   prefer one that fits over `none`. golem lays its starter down after this
   step. `golem kit docs stack --kit <key>` shows a kit's stack before you
   choose. On `none` (chosen, or the project's already), choose the stack
   (`golem kit docs stack --kit none`) and record why as a decision memory
   (skills/memory.md). On any other kit, the kit is the stack: plan with it.

Message: the MVP in one sentence. Use `blocked` only if the request could mean
two very different products.

## writes.mini-spec

Read `AGENTS.md`, `README.md` and the docs the change touches (`docs/brief.md`,
a spec) first: they say how this project is built and tested, and `golem memory
for <path>` says what's known about the files it touches. Work out what the Architect wants. If it's a bug, reproduce it first.
Then write a short mini-spec in `docs/specs/`: what changes, what doesn't, and
how you'll know it works.

Message: the change in one sentence. Use `blocked` only if the request is
ambiguous in a way that changes what gets built.

## care.thorough

Research what makes this kind of thing good: think about the best existing apps
or games like it and what makes them satisfying. Write the findings that matter
into the plan, with a concrete bar for "good": the details that make it
delightful.

## writes.switch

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

Message: what it does, as the list of features you recorded, and how big the rebuild
is (features, tables, data to move), for the Architect to check before it starts.

