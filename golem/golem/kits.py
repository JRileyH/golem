"""Kits: a framework choice for golem's projects, packaged (docs/kits/README.md).

A kit (`kits/<key>/`) is how a project's code is built: its first commit (`starter/`, with
`{{vars}}` golem fills in), the texts its workers get (`prompts/instructions.md` for every step,
and `prompts/stages/<stage>.md`, `## <part>` sections replacing golem's codebase parts of a stage,
the ones `stages.yml` marks `codebase`), its docs (`docs/`, the stack card first) and `kit.yml`,
what it is. `none` is the kit-less kit: no starter, nothing changed, golem's texts as they are.

A project has a kit and the version it was laid down at (Project.kit, kit_version): set once,
by the New project form or the plan step (`golem kit choose`), when the `starter` block lays the
starter down, and changed after that only by a switch-kits or upgrade job (not built yet). ""
means Auto: not chosen yet.

A kit's texts reach a step when it runs, not when its job starts as a mode's do: on Auto the kit
is only chosen during the job's own plan step, and the steps after it are the kit's. golem has
one version of each kit, the one in its image; a project pinned to an older one gets this one's
texts (a patch only changes texts, by the plan's versioning rule; an upgrade job moves the rest).

Like modes, the files have a fixed format, checked as they're read: a key golem doesn't know, a
var it can't fill, a part that isn't a codebase part, are refused. Nothing in a kit runs: it's
data and text, which is what makes a kit from anywhere safe to install later.
"""

from __future__ import annotations

import json
import keyword
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from . import generators, stages
from .generators import Generator, GeneratorError

FOLDER = Path(__file__).resolve().parents[2] / "kits"  # in a checkout; Settings.process_dir / "kits" in the image
NONE = "none"  # the kit-less kit: golem's way before kits (skills/new-repo.md)
FORMAT = 1  # the kit format golem reads
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
KIT_JSON = ".golem/kit.json"  # in a project on a kit: which kit, at which version (a guard file)
VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(-[0-9a-z.]+)?$")
KIT_KEYS = {"key", "name", "version", "format", "about", "for", "language", "pins", "dependencies", "generators", "zones", "guards", "vars", "replaces"}
LANGUAGES = ("typescript", "python")  # what a kit's code is in: which files and manifest its kit rules read (kitrules.PROFILES)
# Words a language keeps, refused as a generator's names: `golem kit add page import` would write `def import(`.
RESERVED = {"python": frozenset(keyword.kwlist), "typescript": frozenset()}
REQUIRED = {"key", "name", "version", "format", "about", "for"}
# A var in a starter's files: `{{name}}`, no spaces. A `{{` after `$` is GitHub Actions' own (`${{ … }}`).
VAR_RE = re.compile(r"(?<!\$)\{\{([a-z][a-z0-9_.]*)\}\}")
# The vars golem can fill in, and what each is: a kit's `vars` names those its starter uses.
VARS = {
    "slug": "the project's slug (its repo and image name)",
    "name": "the project's name, as written",
    "name.json": "the name as a JSON string, quotes included (safe in code)",
    "summary": "one line on what it is",
    "summary.json": "the summary as a JSON string",
    "golem.url": "the project's live address",
    "golem.widget": "golem's widget script address",
    "golem.platform": "the server's image platform (linux/arm64)",
    "kit.version": "the kit's version",
}
STARTER_COMMIT = "Starter: the {name} kit ({key} {version})"


class KitError(ValueError):
    """Something about a kit golem can't use: a file it can't read, a starter it can't lay down."""


@dataclass(frozen=True)
class Zone:
    """Where one kind of thing lives (a glob: `*` within a folder, `**` across folders), and the test
    each file of it must have, if any (`{stem}`: its name without the extension)."""

    path: str
    kind: str
    test: str = ""

    def matches(self, path: str) -> bool:
        return bool(glob_re(self.path).match(path))

    def test_for(self, path: str) -> str:
        name = Path(path).name
        stem = name[: -len(".tsx")] if name.endswith(".tsx") else name[: -len(".ts")] if name.endswith(".ts") else Path(path).stem
        return self.test.replace("{stem}", stem)


def glob_re(pattern: str) -> re.Pattern[str]:
    """A zone's glob as a regex over a path from the repo's root."""
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(f"^{out}$")


@dataclass(frozen=True)
class Kit:
    key: str
    name: str
    version: str
    about: str
    for_: str  # what it's for: the plan step reads it to choose a kit on Auto
    folder: Path
    language: str = "typescript"  # LANGUAGES: a kit.yml without one is typescript, as every kit before it was
    pins: dict[str, str] = field(default_factory=dict)
    guards: tuple[str, ...] = ()
    replaces: tuple[str, ...] = ()  # the only files the starter may overwrite in a new repo
    vars: tuple[str, ...] = ()
    instructions: str = ""  # told to every agent step of a project on this kit
    parts: dict[str, dict[str, str]] = field(default_factory=dict)  # stage -> codebase part -> its text, in place of golem's
    generators: dict[str, Generator] = field(default_factory=dict)
    zones: tuple[Zone, ...] = ()
    allowed: tuple[str, ...] = ()  # packages a project may add without them counting as off-kit
    review: str = ""  # the kit's review checklist: what its checks can't see (prompts/review.md)
    rules: dict[str, str] = field(default_factory=dict)  # kit rule key -> its own why, in place of golem's (prompts/rules.md)
    selftest: tuple[tuple[str, ...], ...] = ()  # generator runs that prove it (selftest.yml), each a command line
    selftest_then: tuple[str, ...] = ()  # shell commands after them, before bin/test
    source: dict[str, str] = field(default_factory=dict)  # an installed kit's repo, tag and commit (SOURCE); {} for golem's own

    def zone(self, path: str) -> Zone | None:
        """The zone a file is in: the first that matches, as kit.yml orders them."""
        return next((z for z in self.zones if z.matches(path)), None)

    @property
    def starter(self) -> Path | None:
        found = self.folder / "starter"
        return found if found.is_dir() else None

    @property
    def label(self) -> str:
        return f"{self.key} {self.version}"

    def docs(self) -> list[str]:
        """Its docs' topics, as `golem kit docs` takes them: `stack`, `recipes/auth`."""
        root = self.folder / "docs"
        return sorted(str(p.relative_to(root).with_suffix("")) for p in root.rglob("*.md")) if root.is_dir() else []

    def doc(self, topic: str) -> str | None:
        """A doc's text, by topic; None for one it doesn't have (or a path out of its docs)."""
        return (self.folder / "docs" / f"{topic}.md").read_text() if topic in self.docs() else None

    def stage_parts(self, stage: str, parts: dict[str, str]) -> dict[str, str]:
        """A stage block's texts with this kit's codebase parts in their place: only parts the block uses."""
        mine = self.parts.get(stage, {})
        return {name: mine.get(name, text) for name, text in parts.items()}


# --- reading the files -------------------------------------------------------------------------

_LOADED: dict[tuple, dict[str, Kit]] = {}
_BROKEN: dict[str, str] = {}  # installed kits that can't be read, by key: why
_where: list[Path | None] = [FOLDER, None]  # golem's own kits (its image's), and the ones the Architect installed


def use(folder: Path) -> None:
    """Where golem's own kits are: `<process dir>/kits` (workflows.Library says)."""
    _where[0] = folder


def installed_in(folder: Path | None) -> None:
    """Where the kits the Architect installed are: `<state dir>/kits` (Scheduler says)."""
    _where[1] = folder


def where() -> Path:
    assert _where[0] is not None
    return _where[0]


def folders() -> list[Path]:
    """Every folder kits are read from, golem's own first: as GOLEM_KITS gives them to `golem kit`."""
    return [f for f in _where if f is not None]


def load(folder: Path | None = None) -> dict[str, Kit]:
    """Every kit, by key, read once per version of its files: golem's own, then the installed ones
    (an installed kit can't take one of golem's keys: install refuses it, and it's skipped here).
    With `folder`, only that folder's."""
    found: dict[str, Kit] = {}
    for f in [folder] if folder else folders():
        for key, kit in _folder(f).items():
            found.setdefault(key, kit)
    return found


def _folder(folder: Path) -> dict[str, Kit]:
    files = sorted(p for p in folder.rglob("*") if p.is_file()) if folder.is_dir() else []
    stamp = (str(folder), *((str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in files))
    if stamp not in _LOADED:
        for old in [s for s in _LOADED if s[0] == str(folder)]:
            del _LOADED[old]
        found: dict[str, Kit] = {}
        for p in sorted(folder.iterdir()) if folder.is_dir() else []:
            if not (p / "kit.yml").is_file():
                continue
            if folder != _where[1]:  # golem's own must all be readable: its CI proves them
                found[p.name] = _kit(p)
                continue
            try:  # an installed one that isn't (a golem update made the format stricter) is left out, not fatal
                found[p.name] = _kit(p)
                _BROKEN.pop(p.name, None)
            except (KitError, OSError, yaml.YAMLError) as e:
                _BROKEN[p.name] = str(e)
        _LOADED[stamp] = found
    return _LOADED[stamp]


def broken() -> dict[str, str]:
    """Installed kits golem can't read, and why: shown on Settings → Kits, and left out of everything else."""
    load()
    return dict(_BROKEN)


def get(key: str) -> Kit | None:
    return load().get(key)


def _kit(folder: Path) -> Kit:
    name = f"kits/{folder.name}"
    if not KEY_RE.match(folder.name):
        raise KitError(f"{name}: a kit's key is lowercase letters, digits and dashes")
    if links := sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_symlink()):
        raise KitError(f"{name}: {', '.join(links[:3])} is a link: a kit's files are its own, never a link to somewhere else")
    spec = yaml.safe_load((folder / "kit.yml").read_text()) or {}
    if not isinstance(spec, dict):
        raise KitError(f"{name}/kit.yml: not a map")
    if unknown := set(spec) - KIT_KEYS:
        raise KitError(f"{name}/kit.yml: golem doesn't know {', '.join(sorted(unknown))}")
    if missing := REQUIRED - set(spec):
        raise KitError(f"{name}/kit.yml: it needs {', '.join(sorted(missing))}")
    if spec["key"] != folder.name:
        raise KitError(f"{name}/kit.yml: its key is {spec['key']}, not its folder's name")
    if spec["format"] != FORMAT:
        raise KitError(f"{name}/kit.yml: format {spec['format']} is one golem can't read (it reads {FORMAT})")
    version = str(spec["version"])
    if not VERSION_RE.match(version):
        raise KitError(f"{name}/kit.yml: a version is major.minor.patch")
    language = str(spec.get("language") or "typescript")
    if language not in LANGUAGES:
        raise KitError(f"{name}/kit.yml: language {language} isn't one golem's kit rules read ({', '.join(LANGUAGES)})")
    declared = spec.get("vars") or {}
    if unknown := set(declared) - set(VARS):
        raise KitError(f"{name}/kit.yml: golem can't fill the var(s) {', '.join(sorted(unknown))}")
    kit = Kit(
        key=folder.name, name=str(spec["name"]), version=version, about=str(spec["about"]).strip(), for_=" ".join(str(spec["for"]).split()),
        folder=folder, language=language, pins={str(k): str(v) for k, v in (spec.get("pins") or {}).items()},
        guards=tuple(str(g) for g in spec.get("guards") or ()), replaces=tuple(str(r) for r in spec.get("replaces") or ()),
        vars=tuple(declared), instructions=_read(folder / "prompts" / "instructions.md"), parts=_parts(folder, name),
        generators=_generators(folder, name, spec.get("generators") or [], language), zones=_zones(spec.get("zones") or [], name),
        allowed=tuple(str(d) for d in (spec.get("dependencies") or {}).get("allowed") or ()), review=_read(folder / "prompts" / "review.md"),
        rules=_rules(folder, name),
        **_selftest(folder, name), source=_source(folder),
    )  # fmt: skip
    for gen in kit.generators.values():
        if gen.recipe and gen.recipe not in kit.docs():
            raise KitError(f"{name}/generators/{gen.name}: its recipe {gen.recipe} isn't in docs/")
    for run in kit.selftest:
        gen = kit.generators.get(run[0])
        if gen is None:
            raise KitError(f"{name}/selftest.yml: no generator {run[0]}")
        try:
            gen.parse(list(run[1:]))
        except GeneratorError as e:
            raise KitError(f"{name}/selftest.yml: {' '.join(run)}: {e}") from e
    if bad := [f for f in (*kit.guards, *kit.replaces, *(z.path for z in kit.zones)) if not _inside(f)]:
        raise KitError(f"{name}/kit.yml: {', '.join(bad[:3])} isn't a path inside a project (no leading /, no ..)")
    if kit.starter is not None:
        for path, text in _texts(kit.starter):
            if unknown := {m.group(1) for m in VAR_RE.finditer(text)} - set(kit.vars):
                raise KitError(f"{name}/starter/{path}: var(s) its kit.yml doesn't list: {', '.join(sorted(unknown))}")
        if missing := [g for g in kit.guards if not (kit.starter / g).is_file()]:
            raise KitError(f"{name}/kit.yml: guard file(s) its starter doesn't have: {', '.join(missing)}")
        if kit.zones:  # the starter keeps to its own map
            files = [p.relative_to(kit.starter).as_posix() for p in kit.starter.rglob("*") if p.is_file()]
            if loose := sorted(f for f in files if f not in kit.guards and kit.zone(f) is None):
                raise KitError(f"{name}/starter: file(s) in none of its zones: {', '.join(loose[:5])}")
    elif kit.guards:
        raise KitError(f"{name}/kit.yml: guard files, but no starter to have them")
    if kit.starter is not None and kit.version not in {m.group(1) for m in CHANGELOG_RE.finditer(_read(folder / "CHANGELOG.md"))}:
        raise KitError(f"{name}/CHANGELOG.md: it has no section for {kit.version} (## {kit.version}): an upgrade follows it")
    return kit


def _generators(folder: Path, name: str, listed: list, language: str) -> dict[str, Generator]:
    """Its generators: exactly the ones kit.yml lists, each a folder in generators/."""
    there = sorted(p.name for p in (folder / "generators").iterdir() if p.is_dir()) if (folder / "generators").is_dir() else []
    if sorted(str(g) for g in listed) != there:
        raise KitError(f"{name}/kit.yml: its generators ({', '.join(map(str, listed)) or 'none'}) aren't the folders in generators/ ({', '.join(there) or 'none'})")
    try:
        return {g: generators.load(folder / "generators" / g, f"{name}/generators/{g}", RESERVED.get(language, frozenset())) for g in there}
    except GeneratorError as e:
        raise KitError(str(e)) from e


def _source(folder: Path) -> dict[str, str]:
    try:
        found = json.loads((folder / SOURCE).read_text())
    except (OSError, ValueError):
        return {}
    return {k: str(v) for k, v in found.items()} if isinstance(found, dict) else {}


def _selftest(folder: Path, name: str) -> dict:
    path = folder / "selftest.yml"
    if not path.is_file():
        return {}
    spec = yaml.safe_load(path.read_text()) or {}
    if not isinstance(spec, dict) or set(spec) - {"runs", "then"}:
        raise KitError(f"{name}/selftest.yml: it has runs and then, and nothing else")
    runs = tuple(tuple(str(r).split()) for r in spec.get("runs") or ())
    return {"selftest": runs, "selftest_then": tuple(str(c) for c in spec.get("then") or ())}


def _zones(listed: list, name: str) -> tuple[Zone, ...]:
    found = []
    for z in listed:
        if not isinstance(z, dict) or set(z) - {"path", "kind", "test"} or not z.get("path") or not z.get("kind"):
            raise KitError(f"{name}/kit.yml: a zone is {{path, kind, test}}: {z}")
        found.append(Zone(str(z["path"]), str(z["kind"]), str(z.get("test") or "")))
    return tuple(found)


def _read(path: Path) -> str:
    return path.read_text().strip() if path.is_file() else ""


def _rules(folder: Path, name: str) -> dict[str, str]:
    """Its own words for golem's kit rules (prompts/rules.md, a `## <rule key>` section each): what
    the fix step is told a rule is for, in the kit's commands and files."""
    from .kitrules import RULES  # kitrules reads kits; this reads it only once both are loaded

    path = folder / "prompts" / "rules.md"
    if not path.is_file():
        return {}
    text = path.read_text()
    names, bodies = stages.SECTION_RE.findall(text), stages.SECTION_RE.split(text)[2::2]
    if other := set(names) - {r.key for r in RULES}:
        raise KitError(f"{name}/prompts/rules.md: there's no kit rule {', '.join(sorted(other))} (golem kit rules: {', '.join(r.key for r in RULES)})")
    return {n: b.strip() for n, b in zip(names, bodies, strict=True) if b.strip()}


def _parts(folder: Path, name: str) -> dict[str, dict[str, str]]:
    """Its codebase parts of golem's stages: only parts `stages.yml` marks codebase."""
    catalog = stages.catalog()
    parts: dict[str, dict[str, str]] = {}
    for path in sorted((folder / "prompts" / "stages").glob("*.md")):
        stage = catalog.get(path.stem)
        if stage is None:
            raise KitError(f"{name}/prompts/stages/{path.name}: there's no stage {path.stem}")
        text = path.read_text()
        names, bodies = stages.SECTION_RE.findall(text), stages.SECTION_RE.split(text)[2::2]
        if other := set(names) - stage.codebase:
            ours = ", ".join(sorted(stage.codebase)) or "none"
            raise KitError(f"{name}/prompts/stages/{path.name}: a kit changes only a stage's codebase parts ({ours}), not {', '.join(sorted(other))}")
        parts[stage.key] = {n: b.strip() for n, b in zip(names, bodies, strict=True) if b.strip()}
    return parts


def _texts(root: Path):
    """A starter's text files, by path: the ones that may hold vars."""
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        try:
            yield path.relative_to(root).as_posix(), path.read_text()
        except UnicodeDecodeError:
            continue


# --- laying a starter down -----------------------------------------------------------------------


def values(kit: Kit, *, slug: str, name: str, summary: str, url: str, widget: str, platform: str) -> dict[str, str]:
    """What a starter's vars are, for a project."""
    return {
        "slug": slug, "name": name, "name.json": json.dumps(name, ensure_ascii=False), "summary": summary,
        "summary.json": json.dumps(summary, ensure_ascii=False), "golem.url": url, "golem.widget": widget,
        "golem.platform": platform, "kit.version": kit.version,
    }  # fmt: skip


def fill(text: str, found: dict[str, str]) -> str:
    """A file's text with its vars filled in. A var golem has no value for is an error, not left in."""
    if unknown := {m.group(1) for m in VAR_RE.finditer(text)} - set(found):
        raise KitError(f"no value for {', '.join(sorted(unknown))}")
    return VAR_RE.sub(lambda m: found[m.group(1)], text)


def lay(kit: Kit, root: Path, found: dict[str, str]) -> list[str]:
    """The kit's starter, written into a checkout with its vars filled in: the files written. A file
    the checkout already has is an error, and nothing is written, unless the kit `replaces` it (the
    README golem's new repo starts with) or it's already what the starter would write (a step tried
    again)."""
    if kit.starter is None:
        return []
    files = {p.relative_to(kit.starter).as_posix(): _filled(p, found) for p in sorted(kit.starter.rglob("*")) if p.is_file()}
    clash = [rel for rel, data in files.items() if (root / rel).exists() and rel not in kit.replaces and (root / rel).read_bytes() != data]
    if clash:
        raise KitError(f"the checkout already has {', '.join(clash[:5])}: the {kit.key} starter would overwrite it")
    for rel, data in files.items():
        target = _within(root, rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod((kit.starter / rel).stat().st_mode & 0o777)  # bin/test stays executable
    return list(files)


# --- versions ------------------------------------------------------------------------------------
# A patch (0.1.0 → 0.1.1) changes only the kit's own files (its guards), its prompts, docs and
# generators: golem applies it by itself, at the start of a project's next job. A minor or major
# version changes code the project owns, so it takes an upgrade job (kit_upgrade.yml).


def same_minor(a: str, b: str) -> bool:
    return a.split(".")[:2] == b.split(".")[:2]


def _numbers(version: str) -> tuple[int, ...]:
    return tuple(int(n) for n in version.split("-")[0].split(".")) if VERSION_RE.match(version) else ()


def newer_patch(have: str, kit: Kit) -> bool:
    """Whether golem's kit is a later patch of the version a project is on."""
    return bool(_numbers(have)) and same_minor(have, kit.version) and _numbers(kit.version) > _numbers(have)


def newer_minor(have: str, kit: Kit) -> bool:
    """Whether golem's kit is a later minor or major version than a project's: an upgrade job's to apply."""
    return bool(_numbers(have)) and not same_minor(have, kit.version) and _numbers(kit.version) > _numbers(have)


def checkout_kit(root: Path) -> tuple[str, str]:
    """The kit and version a checkout says it's on (`.golem/kit.json`): its code's record, which
    golem's row for the project follows (Scheduler.do_merge). ("", "") if it doesn't say."""
    try:
        found = json.loads((root / KIT_JSON).read_text())
    except (OSError, ValueError):
        return "", ""
    return (str(found.get("kit") or ""), str(found.get("version") or "")) if isinstance(found, dict) else ("", "")


def checkout_version(root: Path) -> str:
    """The kit version a checkout says it's on; "" if it doesn't say."""
    return checkout_kit(root)[1]


# What a switch of kits keeps from the old code: the docs (brief, specs, memories, design) and the
# checks of what the app did, which the rebuild must pass. The rest is on main, to read.
KEEP_ON_SWITCH = ("docs/", "tests/behavior/")


def clear_for_switch(root: Path, files: list[str]) -> list[str]:
    """The old code's files taken out of a checkout, for a new kit's starter to go in their place: the
    ones removed. `files` are the checkout's (lint.files)."""
    gone = [f for f in files if not f.startswith(KEEP_ON_SWITCH)]
    for f in gone:
        (root / f).unlink(missing_ok=True)
    for folder in sorted({(root / f).parent for f in gone}, key=lambda p: -len(p.parts)):
        while folder != root and folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
            folder = folder.parent
    return gone


CHANGELOG_RE = re.compile(r"^## (\d+\.\d+\.\d+(?:-[0-9a-z.]+)?)\b.*$", re.M)


def changes_since(kit: Kit, have: str) -> str:
    """Its CHANGELOG.md's sections for the versions after `have`, up to its own, oldest first: what an
    upgrade job follows to move a project's code across."""
    text = _read(kit.folder / "CHANGELOG.md")
    heads = list(CHANGELOG_RE.finditer(text))
    sections = []
    for i, head in enumerate(heads):
        version = _numbers(head.group(1))
        if _numbers(have) < version <= _numbers(kit.version):
            end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
            sections.append(text[head.start() : end].strip())
    return "\n\n".join(reversed(sections))


def section(kit: Kit, version: str) -> str:
    """Its CHANGELOG.md's section for one version; "" if it has none."""
    text = _read(kit.folder / "CHANGELOG.md")
    heads = list(CHANGELOG_RE.finditer(text))
    for i, head in enumerate(heads):
        if head.group(1) == version:
            return text[head.start() : heads[i + 1].start() if i + 1 < len(heads) else len(text)].strip()
    return ""


def patch(kit: Kit, root: Path, found: dict[str, str]) -> list[str]:
    """The kit's own files (its guards) in a checkout made the kit's copy, vars filled in: the ones
    that changed. Nothing else is touched: the rest of the starter is the project's since it was laid."""
    if kit.starter is None:
        return []
    written = []
    for rel in kit.guards:
        data, target = _filled(kit.starter / rel, found), _within(root, rel)
        if target.is_file() and target.read_bytes() == data:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod((kit.starter / rel).stat().st_mode & 0o777)
        written.append(rel)
    return written


def _inside(path: str) -> bool:
    """Whether a kit's path stays inside the project it's for."""
    return bool(path) and not path.startswith(("/", "\\")) and ".." not in Path(path).parts and "\\" not in path


def _within(root: Path, rel: str) -> Path:
    """`rel` in a checkout, refused if it would land outside it."""
    target = root / rel
    if not target.resolve().is_relative_to(root.resolve()):
        raise KitError(f"{rel} would be written outside the project")
    return target


def _filled(path: Path, found: dict[str, str]) -> bytes:
    try:
        return fill(path.read_text(), found).encode()
    except UnicodeDecodeError:  # not text: as it is
        return path.read_bytes()


# --- what a step is told ------------------------------------------------------------------------


def intro(kit: Kit | None) -> str:
    """What every agent step of a project on the kit is told, after its workflow's own text."""
    if kit is None or kit.key == NONE or not kit.instructions:
        return ""
    return f"# The kit: {kit.name} ({kit.label})\n\nThis project is built on golem's {kit.key} kit. Build it the kit's way.\n\n{kit.instructions}"


def choosing(kits: dict[str, Kit]) -> str:
    """The kits a plan step on Auto chooses from, a line each."""
    return "\n".join(f"- `{k.key}`: {k.name}. {k.for_}" for k in kits.values())


# --- `golem kit choose`: the plan step's pick, for the starter block ---------------------------------


def write_choice(path: Path, key: str, why: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"kit": key, "why": why}))


def read_choice(path: Path) -> tuple[str, str] | None:
    """The kit a worker chose (`golem kit choose`), and why; None if none was."""
    try:
        said = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(said, dict) or not isinstance(said.get("kit"), str):
        return None
    return said["kit"], str(said.get("why") or "")


# --- installing ------------------------------------------------------------------------------------
# A kit of the Architect's own, or someone else's, is a git repo with kit.yml at its root. golem
# installs it at a tag, pinned by the commit the tag named then, into its state folder: a copy,
# without its history, so a tag moved later changes nothing until it's installed again. Installing
# a kit's key again replaces it: that's how an installed kit gets a new version, which reaches
# projects as golem's own kits' versions do (a patch by itself, a minor or major by an upgrade job).

SOURCE = ".source.json"  # in an installed kit's folder: where it came from
TAG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,99}$")


def install(url: str, tag: str, into: Path) -> Kit:
    """The kit at `url`'s `tag`, read and checked as golem's own are, then installed in `into`."""
    url, tag = url.strip(), tag.strip()
    if not (url.startswith("https://") or (url.startswith("/") and Path(url).is_dir())):
        raise KitError("A kit is installed from a git repo's https:// address.")
    if not TAG_RE.match(tag) or ".." in tag:
        raise KitError("Name the tag (or branch) to install it at, like v1.0.0.")
    into.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=into, prefix=".install-") as tmp:
        clone = Path(tmp) / "clone"
        _git("clone", "--quiet", "--depth", "1", "--branch", tag, "--", url, str(clone))
        commit = _git("-C", str(clone), "rev-parse", "HEAD").strip()
        shutil.rmtree(clone / ".git")
        try:
            spec = yaml.safe_load((clone / "kit.yml").read_text())
        except (OSError, yaml.YAMLError) as e:
            raise KitError(f"{url} at {tag} has no kit.yml a kit can be read from: {e}") from e
        key = str((spec or {}).get("key") or "") if isinstance(spec, dict) else ""
        if not KEY_RE.match(key):
            raise KitError(f"{url} at {tag}: its kit.yml has no key golem can use (lowercase letters, digits and dashes)")
        if any(key in _folder(f) for f in folders() if f != into):
            raise KitError(f"golem has a kit called {key} of its own: an installed kit needs a key of its own")
        staged = Path(tmp) / key
        clone.rename(staged)
        (staged / SOURCE).write_text(json.dumps({"repo": url, "tag": tag, "commit": commit}, indent=2) + "\n")
        _kit(staged)  # strict, as golem's own are: refused before anything's replaced
        target = into / key
        if target.exists():
            shutil.rmtree(target)
        staged.rename(target)
    return _folder(into)[key]


def remove(key: str, into: Path) -> None:
    """An installed kit taken out (Control.remove_kit checks no project is on it)."""
    target = into / key
    if not KEY_RE.match(key) or not (target / SOURCE).is_file():
        raise KitError(f"There's no installed kit called {key}.")
    shutil.rmtree(target)


def _git(*args: str) -> str:
    try:
        done = subprocess.run(["git", *args], capture_output=True, text=True, timeout=120, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    except (OSError, subprocess.TimeoutExpired) as e:
        raise KitError(f"git couldn't fetch it: {e}") from e
    if done.returncode != 0:
        said = (done.stderr or done.stdout).strip().splitlines()
        raise KitError(f"git couldn't fetch it: {said[-1] if said else 'no reason given'}")
    return done.stdout

