# rr-app changelog

A section per version, newest first: what changed and, for a minor or major, how to move
a project's code from the version before (the upgrade kit job follows it).

## 0.1.2 (2026-12-16)

`bin/test` runs part of the checks: `bin/test --fast` everything but the build and the
browser journeys, and `bin/test <file>...` only the tests named, journeys among them in the
browser against a build. Plain `bin/test` runs everything, as before, and CI runs it so. A
patch: a project picks it up at its next job, when golem rewrites the kit's guard files.

## 0.1.1 (2026-12-14)

The checks fit golem's memory cap: under golem (`GOLEM_SLOT` set), `bin/test` runs
`tsc --singleThreaded`, Playwright runs one browser at a time and Vitest two test
files. CI runs them as before, and what passes doesn't change. A patch: a project
picks it up at its next job, when golem rewrites the kit's guard files.

## 0.1.0 (2026-12-12)

The first version, made by hand (K0 in `docs/kits/README.md`): the starter, its
project checks, and the stack card's first draft. No generators or kit rules yet.
