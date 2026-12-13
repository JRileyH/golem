"""A kit's rules, in golem's lint (lint.py): the kit's shape, checked by code before every push.

The project checks (the compiler, the linter, the tests) live in the project's repo and run in
`bin/test` and CI. These are the ones a worker could talk its way past there: changing the
configs those checks read, putting code where the map has no place for it, leaving a generator's
`KIT-TODO`, editing a migration that's on main, switching a check off with a comment. They live in
golem, read the kit's `kit.yml`, and read files and git and nothing else, as every lint rule does
(docs/kits/README.md, "Kit rules").

Each applies to a project on a kit with a starter (not `none`), and only if golem has that kit.
"""

from __future__ import annotations

import fnmatch
import json
import re
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field

from . import kits, memory
from .kits import Kit

TODO_RE = re.compile(r"KIT-TODO")


@dataclass(frozen=True)
class Profile:
    """What the kit rules read in a kit's language (Kit.language): where its code is, the comments
    that switch its checks off, and the manifest its packages are pinned in."""

    code: frozenset[str]  # extensions a KIT-TODO or an off switch counts in
    off: re.Pattern[str]  # a comment that turns a check off: the linter's or the type checker's
    manifest: str  # the file its packages are listed in
    runtime: str  # the pin that's the language's own version, not a package (the image has it)
    app: frozenset[str]  # extensions of the app's own code under app/, for off_kit_share
    packages: Callable[[str], dict[str, str]]  # the manifest's text -> each package and its version (spec)
    configs: frozenset[str] = frozenset()  # names of the checks' configs: one in a folder rules that folder


def _npm(text: str) -> dict[str, str]:
    package = json.loads(text)
    return {**(package.get("dependencies") or {}), **(package.get("devDependencies") or {})}


# A requirement in pyproject.toml (PEP 508): its name, then `==1.2.3` or another spec, extras and markers aside.
REQUIREMENT_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*([^;]*)")


def python_name(name: str) -> str:
    """A Python package's name as PyPI compares them (PEP 503): `Jinja2` and `jinja2` are one."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _pyproject(text: str) -> dict[str, str]:
    """[project].dependencies, its optional-dependencies and every [dependency-groups] list: name ->
    its version if pinned exactly (`==`), else its spec as written."""
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise ValueError(str(e)) from e
    project = data.get("project") or {}
    listed = list(project.get("dependencies") or [])
    for extra in (project.get("optional-dependencies") or {}).values():
        listed += list(extra)
    for group in (data.get("dependency-groups") or {}).values():
        listed += [r for r in group if isinstance(r, str)]  # {include-group = …} adds nothing of its own
    found = {}
    for requirement in listed:
        if m := REQUIREMENT_RE.match(str(requirement)):
            spec = m.group(2).strip()
            if spec.startswith("(") and spec.endswith(")"):  # the old way: name (==1.0)
                spec = spec[1:-1].strip()
            found[python_name(m.group(1))] = spec[2:].strip() if spec.startswith("==") and "," not in spec else spec
    return found


PROFILES = {
    "typescript": Profile(
        code=frozenset({".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".css", ".sql", ".html"}),
        # Oxlint's, ESLint's or Biome's, or the compiler's.
        off=re.compile(r"(oxlint|eslint)-disable|biome-ignore|@ts-(ignore|expect-error|nocheck)\b"),
        manifest="package.json", runtime="node", app=frozenset({".ts", ".tsx", ".css"}), packages=_npm,
        configs=frozenset({"tsconfig.json", ".oxlintrc.json", "eslint.config.js", "eslint.config.mjs", ".eslintrc.json", "biome.json"}),
    ),
    "python": Profile(
        code=frozenset({".py", ".pyi", ".js", ".mjs", ".css", ".html", ".sql"}),
        # ruff's (or flake8's) noqa, in any case as ruff takes it, or a type checker's: ty's, pyright's, mypy's.
        off=re.compile(r"#\s*(noqa\b|(ruff|flake8)\s*:\s*noqa|type\s*:\s*ignore|ty\s*:\s*ignore|pyright\s*:\s*(ignore|basic))", re.I),
        manifest="pyproject.toml", runtime="python", app=frozenset({".py", ".html", ".css", ".js"}), packages=_pyproject,
        configs=frozenset({"ruff.toml", ".ruff.toml", "ty.toml", "pyproject.toml", "setup.cfg", "tox.ini", "pytest.ini", "mypy.ini", ".flake8", "pyrightconfig.json"}),
    ),
}  # fmt: skip
assert set(PROFILES) == set(kits.LANGUAGES)


def profile(kit: Kit) -> Profile:
    return PROFILES[kit.language]


def _name(kit: Kit, name: str) -> str:
    return python_name(name) if kit.language == "python" else name


@dataclass
class Found:
    """What a kit rule found: its problems, else what it checked (lint.Found, which wraps it)."""

    problems: list[str] = field(default_factory=list)
    checked: str = ""


@dataclass(frozen=True)
class Context:
    """What the kit rules need beyond the checkout's files."""

    kit: Kit
    version: str  # the project's kit version: its guard files are the kit's at this version
    values: dict[str, str]  # the starter's vars, filled in for the project (kits.values)
    changed: tuple[tuple[str, str], ...] = ()  # (status, path) of files changed since main, by git (lint.changes)


def guards(c, k: Context):
    """Each guard file is the kit's, its vars filled in: a worker can't loosen a check by editing its config."""
    if not kits.same_minor(k.version, k.kit.version):
        return Found(checked=f"the kit's files: this project is on {k.kit.key} {k.version}, golem has {k.kit.version} (an upgrade job moves it)")
    assert k.kit.starter is not None
    values = {**k.values, "kit.version": k.version}
    problems = []
    for path in k.kit.guards:
        theirs = c.text(path)
        mine = kits.fill((k.kit.starter / path).read_text(), values)
        if theirs is None:
            problems.append(f"{path}: it's gone; put it back as the kit has it")
        elif theirs != mine:
            problems.append(f"{path}: {_first_difference(theirs, mine)}")
    if problems:
        return Found(problems)
    return Found(checked=f"the kit's {len(k.kit.guards)} files as the kit has them")


def _first_difference(theirs: str, mine: str) -> str:
    a, b = theirs.splitlines(), mine.splitlines()
    for i, (x, y) in enumerate(zip(a, b, strict=False)):
        if x != y:
            return f"line {i + 1} is `{x.strip()[:80]}`; the kit's is `{y.strip()[:80]}`"
    return f"it has {len(a)} lines; the kit's has {len(b)}" if len(a) != len(b) else "its line endings or last newline differ from the kit's"


def zones(c, k: Context):
    """Every file is in one of the kit's zones (the map), or is one of its guard files."""
    guarded = set(k.kit.guards)
    loose = [f"{name}: the map has no place for it" for name in c.files if name not in guarded and k.kit.zone(name) is None]
    if loose:
        return Found(loose)
    return Found(checked=f"{len(c.files)} files where the map puts them")


def pairs(c, k: Context):
    """Each file in a zone that has a test has its test (a route made by hand, with none)."""
    have = set(c.files)
    missing, counted = [], 0
    for name in c.files:
        zone = k.kit.zone(name)
        if zone is None or not zone.test:
            continue
        counted += 1
        if (test := zone.test_for(name)) not in have:
            missing.append(f"{name}: no {test}")
    if missing:
        return Found(missing)
    return Found(checked=f"{counted} routes and models with their tests") if counted else Found()


def todos(c, k: Context):
    """No generator's `KIT-TODO` left unfilled."""
    left = []
    for name in _code(c, k.kit):
        text = c.text(name) or ""
        left += [f"{name} (line {text.count(chr(10), 0, m.start()) + 1}): {_line(text, m.start())}" for m in TODO_RE.finditer(text)]
    return Found(left) if left else Found(checked="no KIT-TODO left")


def off_switches(c, k: Context):
    """No comment switching a lint rule or the compiler off, and no config of the checks but the
    kit's: one in a folder (app/domain/x/ruff.toml) takes the place of the kit's for everything in it."""
    found = []
    for name in _code(c, k.kit):
        text = c.text(name) or ""
        found += [f"{name} (line {text.count(chr(10), 0, m.start()) + 1}): {_line(text, m.start())}" for m in profile(k.kit).off.finditer(text)]
    configs = profile(k.kit).configs
    found += [f"{name}: a config of the checks the kit doesn't have, which rules its folder instead of the kit's"
              for name in c.files if "/" in name and name.rsplit("/", 1)[1] in configs and name not in k.kit.guards]  # fmt: skip
    return Found(found) if found else Found(checked="no check switched off")


def migrations(c, k: Context):
    """No migration that main has is changed or deleted: a database that ran it won't run it again."""
    zoned = [z for z in k.kit.zones if z.kind == "migration"]
    if not zoned:
        return Found()
    bad = [f"{path}: {'deleted' if status == 'D' else 'changed'}, but main has it" for status, path in k.changed
           if status[:1] in "MDR" and any(z.matches(path) for z in zoned)]  # fmt: skip
    return Found(bad) if bad else Found(checked="main's migrations as they were")


def custom(c, k: Context):
    """Each file in the custom zone is named by a decision memory saying why it couldn't be done the kit's way."""
    zoned = [name for name in c.files if (z := k.kit.zone(name)) is not None and z.kind == "custom"]
    if not zoned:
        return Found()
    covered = [p for e in decisions(c) for p in e.paths]
    bare = [f"{name}: no decision memory names it" for name in zoned if not any(_names(p, name) for p in covered)]
    return Found(bare) if bare else Found(checked=f"{len(zoned)} custom file{'s' if len(zoned) != 1 else ''}, each with its decision")


def decisions(c) -> list[memory.Entry]:
    folder = memory.FOLDER + "/"
    found = []
    for name in c.files:
        if name.startswith(folder) and name.endswith(".md") and "/" not in name[len(folder) :]:
            entry = memory.parse(c.text(name) or "", name[len(folder) : -3], "project")
            if entry.kind == "decision":
                found.append(entry)
    return found


def _names(path: str, name: str) -> bool:
    path = path.strip().removeprefix("./").rstrip("/")
    return bool(path) and (name == path or name.startswith(path + "/") or fnmatch.fnmatch(name, path))


def pins(c, k: Context):
    """Each package the kit pins is at the kit's version: versions move only by upgrading the kit."""
    lang = profile(k.kit)
    try:
        deps = {_name(k.kit, n): v for n, v in lang.packages(c.text(lang.manifest) or "").items()}
    except ValueError:
        return Found([f"{lang.manifest}: not something golem can read"])
    pinned = {_name(k.kit, name): v for name, v in k.kit.pins.items() if name != lang.runtime}
    if not kits.same_minor(k.version, k.kit.version):
        return Found(checked=f"pins: this project is on {k.kit.key} {k.version}, golem has {k.kit.version}")
    wrong = [f"{lang.manifest}: {name} is {deps[name] or 'unpinned'}; the kit pins {v}" if name in deps else f"{lang.manifest}: no {name}; the kit pins {v}"
             for name, v in pinned.items() if deps.get(name) != v]  # fmt: skip
    return Found(wrong) if wrong else Found(checked=f"{len(pinned)} packages at the kit's versions")


def extras(kit: Kit, c) -> list[str]:
    """The packages a project added that the kit neither pins nor allows: off-kit."""
    lang = profile(kit)
    try:
        deps = lang.packages(c.text(lang.manifest) or "")
    except ValueError:
        return []
    known = {_name(kit, d) for d in (*kit.pins, *kit.allowed)}
    return sorted(d for d in deps if _name(kit, d) not in known)


def off_kit_share(c, kit: Kit) -> float:
    """The custom zone's lines over all the app's code lines (app/), 0 to 1."""
    app = [name for name in c.files if name.startswith("app/") and "." + name.rsplit(".", 1)[-1] in profile(kit).app]
    lines = {name: (c.text(name) or "").count("\n") for name in app}
    custom_lines = sum(n for name, n in lines.items() if (z := kit.zone(name)) is not None and z.kind == "custom")
    return custom_lines / max(sum(lines.values()), 1)


def _code(c, kit: Kit) -> list[str]:
    code = profile(kit).code
    return [name for name in c.files if not name.startswith("docs/") and ("." + name.rsplit(".", 1)[-1]) in code]


def _line(text: str, at: int) -> str:
    start = text.rfind("\n", 0, at) + 1
    end = text.find("\n", at)
    return text[start : end if end >= 0 else len(text)].strip()[:120]


# --- the rules ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class KitRule:
    key: str
    name: str
    failed: Callable[[int], str]
    why: str
    check: Callable


def _n(one: str, many: str) -> Callable[[int], str]:
    return lambda n: one if n == 1 else many.format(n=n)


RULES = (
    KitRule("kit-guards", "the kit's own files as the kit has them", _n("1 of the kit's files changed", "{n} of the kit's files changed"),
            "The kit's configs, build and test runner are its, not the project's: they hold the checks every change passes "
            "(the compiler's settings, the linter's rules, what bin/test runs). Loosening one to get past a failure hides the "
            "failure instead of fixing it. Put each file back exactly as the kit has it (the line it names shows the kit's), "
            "and fix what the check it holds found. If the kit is truly wrong, say so in your message: golem's kit is changed "
            "and every project gets it.", guards),
    KitRule("kit-zones", "every file where the map puts it", _n("1 file the map has no place for", "{n} files the map has no place for"),
            "Every file of a kit project is where its map (`golem kit`) puts that kind of thing, so every worker after you "
            "finds it where they'd look. Move each to its place (a generator, `golem kit add`, makes most of them). Something "
            "the map truly has no place for goes in `app/custom/`, with a decision memory whose `paths` name it saying why "
            "(skills/memory.md).", zones),
    KitRule("kit-pairs", "every route and model with its test", _n("1 file without its test", "{n} files without their tests"),
            "Every route and model has its test file, named after it, so each change is checked where it's made. Add each "
            "test listed, written the way the tests beside it are. A generator writes the test with the file; these were "
            "made by hand.", pairs),
    KitRule("kit-todos", "no KIT-TODO left", _n("1 KIT-TODO left", "{n} KIT-TODOs left"),
            "A generator marks what it leaves for you with `KIT-TODO`: each one listed is something the feature still needs "
            "(its fields, what it loads, its title). Do what each says and delete the marker. One that doesn't apply to this "
            "feature: delete what it marks along with it.", todos),
    KitRule("kit-off-switches", "no check switched off", _n("1 check switched off", "{n} checks switched off"),
            "A comment switching a lint rule or the type checker off lets one mistake through every check after it. Delete "
            "each, and fix the code the check found (`golem kit docs stack` says how this kit's code keeps to its checks).", off_switches),
    KitRule("kit-migrations", "main's migrations left as they are", _n("1 of main's migrations changed", "{n} of main's migrations changed"),
            "A migration on main has run on the live database already, and won't run again: a change to it never reaches the "
            "database, and one deleted breaks the next. Restore each listed (`git checkout origin/main -- <path>`), and make "
            "the change as a new migration, the way `golem kit docs stack` says.", migrations),
    KitRule("kit-custom", "every custom file with its decision", _n("1 custom file without a decision", "{n} custom files without a decision"),
            "Code in `app/custom/` is code the kit has no shape for, so the next worker needs to know why it's there and what "
            "it's for. Write a decision memory for each (skills/memory.md) whose `paths` name it (a file, its folder or a "
            "glob), saying why it couldn't be done the kit's way. Or move it where the map puts it, if it has a place.", custom),
    KitRule("kit-pins", "the kit's packages at the kit's versions", _n("1 package off the kit's version", "{n} packages off the kit's versions"),
            "The kit's stack card, generators and checks were written and checked against exact versions. A different version "
            "of one is a different API than every step is told. Set each back to the kit's version in the file each line "
            "names, and bring the lock file with it. Versions move when golem upgrades the kit.", pins),
)  # fmt: skip
