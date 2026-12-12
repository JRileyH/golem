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
