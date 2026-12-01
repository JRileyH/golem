1. `README.md` leads with the live URL and what the project does; `AGENTS.md`
   is accurate (stack, run, test, deploy, gotchas). Update them where the work
   this step is about (below) made them wrong, and `docs/design.md` if it
   changed the look (a new component, color or screen pattern later work should
   reuse). They say how, never how many: no count of tests, files or routes
   (skills/new-repo.md). Every change would edit that line, and changes made at
   once conflict on it.
2. Memory (skills/memory.md): are the memories about what this work changed
   (`golem memory for <path>...`) still true? Fix one it made wrong, and delete one
   whose code it deleted. Then the retro: did this work teach something that
   would have changed what a worker did, had they known it at the start? Usually
   not, and then write nothing. If it did, put it where it costs least: a test, a
   local memory with a comment at its code, or, only if every step should know
   it, an always memory. A lesson for any project goes in golem's memory.

Message: what changed, in the Architect's terms ("the quiz now shows the answer after
each question"), not the code's. It's what they read when golem tells them the
change is live.

## What this step is about

The work since the job began: `git log --oneline 80437a44a661..HEAD` and `git diff 80437a44a661..HEAD`.

What each step since said:
- design: (what design said)
- guide: (what guide said)
- apply: (what apply said)
- review: (what review said)
