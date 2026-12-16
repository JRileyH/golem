## fixes.failed

Something failed before this step, and golem can't go on until it's fixed:

$problem

1. Find the cause. Reproduce it locally if you can: run the tests the output above
   says failed (just those, not the whole suite), or build the app the way the
   Dockerfile and the CI workflow do.
2. Fix the cause and commit. Don't skip, delete or weaken tests or the workflow
   to get a green build. Run the tests that failed again, and the tests for what
   your fix touched; CI runs the rest once golem pushes.
3. If the deployer rejected `deploy/compose.yml`, its rules are in
   skills/deploy.md. If the site didn't answer after deploying, the logs above
   (or `golem-deploy logs`) say why.
4. If golem's lint failed, the rule it checks and every file that breaks it are
   above: keep to the rule in each one. The lint is code, so the files are the
   whole story: it passes once they keep to it.

## fixes.gaps

Bring the repo in: give it the shape every golem project has (skills/new-repo.md) and
make it deploy through golem (skills/deploy.md), fixing each gap golem's checks found.

1. Read the README, any docs and the code first: what it does, and how it's built, run,
   tested and deployed today.
2. Fix every gap listed. Change how it's built, tested and deployed as much as that
   needs, but not what it does: no new features, no redesign.
   - **Deploying:** golem gives it HTTPS at its live URL, so drop any proxy of its own
     (Caddy, an nginx in front) and published ports; its one public service gets
     `golem.public` and `golem.port`. Data goes in named volumes. Settings go under
     `environment:` as plain values; anything that needs its public address gets the
     live URL.
   - **Files golem's way replaces** (compose files for running it by hand, a proxy's
     config): remove them, and say so in a decision memory (skills/memory.md).
   - **`AGENTS.md`:** write it from what you learned (stack, run, test, deploy,
     gotchas), with the template in skills/new-repo.md. Keep anything still true from
     the docs it had, but no counts, like how many tests: every change would edit them.
   - **README:** the live URL first, then what it already said about the project,
     corrected where it's now wrong (how to run it, where it lives).
   - **`docs/specs/`:** with no spec there, write `current.md`: what the project does
     today, as skills/spec-writing.md would put it, for later changes to build on.
   - **`docs/memory/`** (skills/memory.md): a decision memory for each choice you made
     bringing it in that a later worker would otherwise undo, and a memory for what you
     learnt that would have changed how you worked, had you known it. Most of what its
     old docs said belongs in `AGENTS.md` or the README; leave any `docs/lessons.md` or
     `docs/decisions.md` it has as they are.
3. Run its tests here, and look at it in the browser (skills/browser.md) as far as you
   can without Docker.

Use `blocked` only if a gap can't be fixed without something only the Architect can give (a
secret, an account, a decision about what the project is), and say what.

Message: what you changed to bring it in, in the Architect's terms, in a sentence or two.
