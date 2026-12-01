# Memory

golem remembers what workers learn about working on a project as memories: a file each, in
the project's `docs/memory/`. What helps on any project (a deploy gotcha, a quirk of one of
golem's tools) is golem's own memory, in `$GOLEM_MEMORY_GOLEM`, written the same way. Your
prompt lists the memories every step should know; the rest are each about one part of the
code, and reached there.

## Reading

- Before you change a file: `golem memory for <path>` prints every memory about it.
- A `memory: <name>` comment in the code points at one: `golem memory show <name>`, if you're
  doing what its note in brackets says.
- `golem memory search <words>` finds memories by what they say, and retired ones with why.

## Writing one

Most work teaches nothing worth remembering, and every memory costs the workers after you
attention. Write one only if knowing it at the start would have changed what you did, and
nothing already says it: not the code, a test, `AGENTS.md` or another memory (search first).

Then put it where it costs least and still holds:

1. **A test**, if it can be checked. Name the test for what it guards. If why it's there
   isn't plain from the test, give it a comment `memory: <name>` and write that memory too
   (`enforced_by` naming the test).
2. **A local memory** (`scope: local`), if it's about one part of the code. Put a comment at
   that code pointing at it, with when to read it: `# memory: wizard-draft-ownership (before
   changing how drafts are stored)`, in the file's own comment syntax.
3. **An always memory** (`scope: always`), only if every step on the project should know it:
   how the Architect wants something done everywhere, a limit of the box it runs on. Its
   summary is in every prompt, so there are few.

One lesson per memory: two things learnt are two files.

## The file

`docs/memory/<name>.md`, the name a few lowercase words joined by hyphens, the same as the
file's:

```
---
name: wizard-draft-ownership
kind: rule
scope: local
paths: [src/server/static/wizard.js, tests/test_wizard_draft.py]
enforced_by: [tests/test_wizard_draft.py]
by: worker
summary: A wizard draft is the browser's; no other page's code reads or clears it.
since: 2026-11-30 job 124
---
The draft is kept after each step and cleared only when the wizard ends, is left on
purpose or is started over. Review found Sign in from the "Signed out" page lost a
resumed run because it went home instead of back to the record.
```

- `kind`: `rule` (do this, or don't), `gotcha` (a trap: something that doesn't work as
  you'd think), `decision` (a choice made, and why), `preference` (the Architect's taste, or
  what they want to approve), `fact` (how things are: a limit, another system).
- `scope`: `always` or `local`.
- `paths`: the files or folders it's about (globs work). A local memory needs one: it's how
  it's found, and how golem tells it may have gone stale when they change.
- `enforced_by`: the tests that check it, if any.
- `by`: `worker`, or `architect` when it records the Architect's own call.
- `summary`: the gist, one line of at most 120 characters. It's what the index and search show.
- `since`: today's date and `job $GOLEM_JOB`.
- The body: the lesson and why (what went wrong, what review found), in about 150 words at most.

## Decisions

A choice the request left open that a later worker would otherwise undo or ask about is a
`decision` memory, usually local, its `paths` what it shapes: "The share bar's errors say
what they were doing: Stop sharing failed, not Sign in again." Small choices nobody would
question need none.

## When one is wrong

You have the code in front of you, so you're the best judge of a memory about it. One that's
wrong: fix it in place if you're sure how, and say so in your message. One you're unsure of,
or that misled you: `golem memory flag <name> "why"`, for golem's upkeep to weigh. Delete a
memory only with what it's about: deleting the code deletes its memory, and its comments.

## A project not moved yet

A project from before memories keeps the rest in `docs/lessons.md` and `docs/decisions.md`
until golem moves them (your prompt says so when they're there). Read those as before, but
add nothing to them: new memories are files here.
