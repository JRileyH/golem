# fastapi-app changelog

A section per version, newest first: what changed and, for a minor or major, how to move
a project's code from the version before (the upgrade kit job follows it).

## 0.1.2 (2026-12-16)

`bin/test` runs part of the checks: `bin/test --fast` everything but the browser journeys,
and `bin/test <file>...` only the tests named, journeys among them in the browser. Plain
`bin/test` runs everything, as before, and CI runs it so. A patch: a project picks it up at
its next job, when golem rewrites the kit's guard files.

## 0.1.1 (2026-12-14)

The unit tests fit golem's memory cap: `bin/test` runs `pytest -n "${PYTEST_WORKERS:-auto}"`,
and golem's workers set `PYTEST_WORKERS=2`. CI runs them as before, and what passes doesn't
change. A patch: a project picks it up at its next job, when golem rewrites the kit's guard
files.

## 0.1.0 (2026-12-13)

The first version: the starter, its project checks, the generators, the stack card and
its recipes.
