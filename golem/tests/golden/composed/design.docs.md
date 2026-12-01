1. `README.md` leads with the live URL and what the project does; `AGENTS.md`
   is accurate (stack, run, test, deploy, gotchas). Update them where the work
   this step is about (below) made them wrong, and `docs/design.md` if it
   changed the look (a new component, color or screen pattern later work should
   reuse). They say how, never how many: no count of tests, files or routes
   (skills/new-repo.md). Every change would edit that line, and changes made at
   once conflict on it.
2. Retro: add anything a future worker on this project should know to the end of
   `docs/lessons.md`. Add lessons that apply to every project (a deploy gotcha,
   a CI trick) to the golem lessons file.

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
