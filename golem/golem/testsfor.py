"""`golem tests PATH…`: the tests to run for the files a worker changed, so it runs those and
leaves the whole suite to CI (prompts/step.md, workflows/stages/build.md). It runs nothing.

Four ways a test is found, surest first:
- **a memory names it:** the `enforced_by` of each memory about a changed file (memory.py);
- **named after it:** `test_<name>.py`, `<name>_test.py`, `<name>.test.ts`, `<name>.spec.ts`…
  (the kits' "every route and model has its test file, named after it"), those in a folder
  named like the file's own first when there are several;
- **importing it:** a test whose text imports the changed module (Python's dotted name, or a
  JS/TS import ending in its path). A text search, not a dependency graph;
- **journeys that may go through it:** a browser test mentioning the file's name (or its
  folder's, for `index.html` and the like). Nothing maps a page to the journeys that visit
  it, so this is a guess, and says so.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from . import memory

TEST_FILE = re.compile(r"(?:^|/)(?:test_[^/]+\.py|[^/]+_test\.py|[^/]+\.(?:test|spec)\.[cm]?[jt]sx?)$")
BROWSER = ("tests/e2e/", "tests/behavior/", "e2e/", "tests/journeys/")  # where a project's browser tests live
# Names too common to say which journeys go through a file: its folder's name is used instead.
GENERIC = {"index", "main", "app", "root", "layout", "base", "web", "utils", "util", "helpers", "types", "init", "page", "route", "routes"}
TEXT_LIMIT = 1_000_000  # bytes of a test file read: past it, it's data, not a test


@dataclass
class Found:
    memory: dict[str, list[str]] = field(default_factory=dict)  # test → the memories naming it
    named: list[str] = field(default_factory=list)
    importing: list[str] = field(default_factory=list)
    journeys: list[str] = field(default_factory=list)
    mentions: list[str] = field(default_factory=list)  # the words the journeys were found by

    def every(self) -> list[str]:
        return list(dict.fromkeys([*self.memory, *self.named, *self.importing, *self.journeys]))


def browser(path: str) -> bool:
    return any(path.startswith(b) for b in BROWSER)


def test_files(root: Path) -> list[str]:
    """Every test file in the checkout, relative to it: git's (new ones too), else a walk."""
    try:
        out = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=root,
                             capture_output=True, text=True, check=True).stdout.splitlines()  # fmt: skip
    except (OSError, subprocess.CalledProcessError):
        out = [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() and "node_modules" not in p.parts]
    return sorted(p for p in dict.fromkeys(out) if TEST_FILE.search(p) and "node_modules/" not in p)


def find(root: Path, paths: list[str], entries: list[memory.Entry], tests: list[str] | None = None) -> Found:
    """The tests for `paths` (relative to `root`), each once, in the surest group it's in."""
    tests = test_files(root) if tests is None else tests
    found, seen = Found(), set()

    def keep(group: list[str], path: str) -> None:
        if path not in seen:
            seen.add(path)
            group.append(path)

    for e in entries:
        if any(memory.about(e, p) for p in paths):
            for t in e.enforced_by:
                t = t.strip().removeprefix("./")
                if (root / t.split("::")[0]).exists():
                    found.memory.setdefault(t, []).append(e.name)
                    seen |= {t, t.split("::")[0]}
    for p in paths:
        if TEST_FILE.search(p) and p in tests:  # a test it changed is a test to run
            keep(found.named, p)
    for p in paths:
        for t in _named(p, tests):
            keep(found.named, t)
    texts = {t: _read(root / t) for t in tests if t not in seen}
    for p in paths:
        pattern = _imports(p)
        if pattern is None:
            continue
        for t, text in texts.items():
            if not browser(t) and pattern.search(text):
                keep(found.importing, t)
    for p in paths:
        word = _word(p)
        if not word or TEST_FILE.search(p):
            continue
        mention = re.compile(rf"(?<![\w-]){re.escape(word)}(?![\w-])", re.I)
        hits = [t for t, text in texts.items() if browser(t) and mention.search(text)]
        for t in hits:
            keep(found.journeys, t)
        if hits and word not in found.mentions:
            found.mentions.append(word)
    return found


def _named(path: str, tests: list[str]) -> list[str]:
    """Tests named after the file, those in a folder named like one of its own first."""
    p = PurePosixPath(path)
    stem = p.name.rsplit(".", 1)[0]
    if not stem or stem == "__init__":
        return []
    names = {f"test_{stem}.py", f"{stem}_test.py"} | {f"{stem}.{k}.{x}" for k in ("test", "spec") for x in ("ts", "tsx", "js", "jsx", "mts", "mjs")}
    matches = [t for t in tests if PurePosixPath(t).name in names]
    folders = set(p.parent.parts)
    close = [t for t in matches if folders & set(PurePosixPath(t).parent.parts[1:])]
    return close or matches


def _imports(path: str) -> re.Pattern[str] | None:
    """What a test importing the file says: Python's dotted name, or a JS/TS import ending in it."""
    p = PurePosixPath(path)
    if p.suffix == ".py":
        parts = list(p.with_suffix("").parts)
        if parts[-1] == "__init__":
            parts = parts[:-1]
        if not parts:
            return None
        if parts[0] == "src" and len(parts) > 1:
            parts = parts[1:]
        dotted, parent, name = ".".join(parts), ".".join(parts[:-1]), parts[-1]
        ways = [rf"(?<![\w.]){re.escape(dotted)}(?![\w])"]
        if parent:
            ways.append(rf"from\s+{re.escape(parent)}\s+import\s+[^\n]*(?<![\w.]){re.escape(name)}(?!\w)")
        return re.compile("|".join(ways))
    if p.suffix in (".ts", ".tsx", ".js", ".jsx", ".mts", ".mjs"):
        tail = "/".join(p.with_suffix("").parts[-2:])
        return re.compile(rf"""["'](?:[^"'\n]*[/~])?{re.escape(tail)}(?:\.[cm]?[jt]sx?)?["']""")
    return None


def _word(path: str) -> str:
    """The name a journey would mention a file by: its own, or its folder's when that's too common."""
    p = PurePosixPath(path)
    for name in (p.name.split(".")[0], p.parent.name):
        word = name.strip("_$[]()+")
        if word and word.lower() not in GENERIC and len(word) > 2:
            return word
    return ""


def _read(path: Path) -> str:
    try:
        with open(path, errors="replace") as f:
            return f.read(TEXT_LIMIT)
    except OSError:
        return ""


def render(paths: list[str], found: Found, on_kit: bool) -> str:
    every = found.every()
    if not every:
        return (f"No tests found for {', '.join(paths)}. Write one for what you changed; if it's code much "
                "else uses, run the project's fast checks whole.\n")  # fmt: skip
    lines = [f"Tests for {', '.join(paths)}:", ""]
    for test, names in found.memory.items():
        lines.append(f"- {test} (memory {', '.join(names)} says it checks this)")
    lines += [f"- {t} (named after it)" for t in found.named if t not in found.memory]
    lines += [f"- {t} (imports it)" for t in found.importing]
    if found.journeys:
        lines.append(f"Journeys that mention {', '.join(found.mentions)}, so may go through it (a guess: read them first):")
        lines += [f"- {t}" for t in found.journeys]
    lines.append("")
    files = " ".join(every)
    lines.append(f"Run them: bin/test {files}" if on_kit else f"Run them as AGENTS.md says: {files}")
    lines.append("CI runs the whole suite once golem pushes.")
    return "\n".join(lines) + "\n"


def repo_root(start: Path) -> Path:
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=start, capture_output=True, text=True, check=True).stdout.strip()
        return Path(out) if out else start
    except (OSError, subprocess.CalledProcessError):
        return start
