"""`golem kit selftest`: proving a kit, in a scratch folder, with nothing from any project
(docs/kits/README.md, "Making a kit").

It lays the starter down with sample vars, commits it as main, runs each generator its
`selftest.yml` lists, then golem's lint (every kit rule must pass but KIT-TODOs, which the
generators leave on purpose), then the commands after them, then the starter's `bin/test`: the
code every generator writes must compile, lint and pass its tests before anyone fills it in. It
runs Node and the browser, so it runs where a worker does, or in golem's CI.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from . import generators, kits, lint
from .store import Project

SAMPLE = {"slug": "selftest", "name": 'Sam\'s "Big" List', "summary": "A kit's self-test: what every generator writes, at once.",
          "url": "https://selftest.example.dev/", "widget": "https://golem.example.dev/widget.js"}  # fmt: skip
GOLEM = "https://golem.example.dev"


def say(text: str) -> None:
    print(text, flush=True)


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.email=selftest@example.dev", "-c", "user.name=selftest", *args], cwd=root, check=True, capture_output=True)


def run(kit: kits.Kit, root: Path, platform: str, test: bool = True) -> list[str]:
    """Each problem the self-test found, in order; none when the kit's proven."""
    if kit.starter is None:
        return [f"{kit.key} has no starter: there's nothing to test"]
    if root.exists() and any(root.iterdir()):
        return [f"{root} isn't empty: the self-test needs a folder of its own"]
    root.mkdir(parents=True, exist_ok=True)
    values = kits.values(kit, platform=platform, **SAMPLE)
    say(f"Laying down {kit.label} in {root}")
    kits.lay(kit, root, values)
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "Starter")
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    problems = []
    for line in kit.selftest:
        gen = kit.generators[line[0]]
        try:
            written = generators.write(root, gen.plan(gen.parse(list(line[1:]))))
            say(f"golem kit add {' '.join(line)}: {len(written)} files")
        except generators.GeneratorError as e:
            problems.append(f"golem kit add {' '.join(line)}: {e}")
    project = Project(slug="selftest", name=SAMPLE["name"], summary=SAMPLE["summary"], mode="", model="", effort="", paused=False,
                      created_at="", kit=kit.key, kit_version=kit.version)  # fmt: skip
    for r in lint.run(root, project, GOLEM, (), values):
        if r.rule.key == "kit-todos":
            say(f"lint {r.rule.key}: {len(r.found.problems)} left by the generators, as they should be")
        elif not r.ok:
            problems += [f"lint {r.rule.key}: {p}" for p in r.found.problems]
        else:
            say(f"lint {r.rule.key}: {r.found.checked}")
    if problems or not test:
        return problems
    env = {**os.environ, "CI": os.environ.get("CI", "")}
    for command in [*kit.selftest_then, "bin/test"]:
        say(f"$ {command}")
        done = subprocess.run(command, shell=True, cwd=root, env=env, stdout=sys.stdout, stderr=sys.stderr)
        if done.returncode != 0:
            return [f"{command} failed (exit {done.returncode})"]
    return []
