# Memory

golem remembers what workers learn about working on a project as memories: a file each, in
the project's `docs/memory/`. What helps on any project (a deploy gotcha, a quirk of one of
golem's tools) is golem's own memory, in `$GOLEM_MEMORY_GOLEM`, written the same way. Your
prompt lists the memories every step should know; the rest are each about one part of the
code, and reached there.

## Reading

- Before you change files: `golem memory for <path>...` prints every memory about them. Name
  every file you're about to change in one call, not one call each.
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
or that misled you: `golem memory flag <name> "why"`: golem's upkeep weighs flags each night,
against the code. Delete a memory only with what it's about: deleting the code deletes its
memory, and its comments. A `memory:` comment naming a retired one (`golem memory show` says
why it went): drop it, or point it at what replaced it, when you change that file.

golem's lint checks every memory before a push: that it reads right, that the files in its
`paths` and `enforced_by` are there, and that each `memory:` comment names one. Renaming or
deleting code means putting its memories right in the same change.

## A project not moved yet

A project from before memories keeps the rest in `docs/lessons.md` and `docs/decisions.md`
until golem moves them (your prompt says so when they're there). Read those as before, but
add nothing to them: new memories are files here. If catching up with main finds one of them
moved into memories after your work added to it, write what you added as memories instead.

## Moving a project's memory

When a request asks you to move `docs/lessons.md` or `docs/decisions.md` (or the sections it
names) into memories, you write many at once. The bar and the places above still hold for
each entry, so many entries become no memory at all. For each one:

1. **Does it still hold?** Check it against the code, the log's later entries (a later
   change may have undone it) and golem's tools as they are now (run the tool, or its
   `--help`): what a tool couldn't do once, it may do now. One that no longer holds goes.
2. **Is it said already?** If the code, a test, `AGENTS.md`, golem's skills or a memory
   already in `docs/memory/` (`golem memory search`) says it, it goes. If a memory says part
   of it, add the rest to that memory. If a test checks it but not why, the test gets a
   `memory:` comment and the memory names the test in `enforced_by`.
3. **One lesson each.** An entry that bundles two things becomes two memories, or one, or none.
4. **Where it goes:** most are `local`, with `paths` and a comment at the code a worker would
   be about to change. `always` is only for what every step acts on, such as how the
   Architect wants their app everywhere. A handful, rarely over fifteen: each one is in every
   prompt.
5. **Decisions:** the log holds every change's choices, and most are now plain from the code,
   or nobody would undo them. Keep the ones a later worker would otherwise undo or ask about.
   Keep every call of the Architect's that still holds (`by: architect`): a worker can't make
   it again.

In each file, `since` is when the entry was written and where it came from:
`since: 2026-11-29 (docs/decisions.md, issue #64)`. Write "the Architect" wherever the old
entry named them. Then delete what you moved: the whole file, or the sections, leaving the
rest under their headings. Also delete every pointer to it, in `AGENTS.md`, the README and
the docs. Keep no copy for history; git has it.

Your message says how many entries became how many memories (always, local, and checked by
a test), and lists each that went because it no longer holds, with why, for the Architect
to check. If the request is more than you can do well in one go, move whole sections and say
which are left.
