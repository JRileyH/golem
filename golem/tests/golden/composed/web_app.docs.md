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

Message: one or two sentences on what the Architect can do on the site now. It's what
they read when golem tells them it's done.

## What this step is about

The work since the job last shipped: `git log --oneline c98714408e76..HEAD` and `git diff c98714408e76..HEAD`.

What each step since said:
- buildout: (what buildout said)
- review: (what review said)
