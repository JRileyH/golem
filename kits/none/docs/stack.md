# Kit-less: picking a stack

A project with no kit picks its own stack, once, in its plan step, and records why as a
decision memory (skills/memory.md). Pick the smallest stack that does the job well:

- **Static site** (plain HTML/CSS/JS, or a Vite build) served by `nginx:1.29-alpine`.
  Best for games, tools and anything that can keep state in the browser
  (`localStorage`).
- **Small server** (Node or Python) when it needs shared data or server work.
  SQLite in a named volume before reaching for Postgres.

Whatever you pick, it has the shape every golem project has (skills/new-repo.md): the
app listens on `0.0.0.0` on one port, `bin/test` runs its tests, the build workflow
builds its image, and every page loads golem's widget.
