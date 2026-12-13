"""golem's lint: the Architect's decisions about golem's apps, checked by code before every push.

The workflows tell workers the house rules (every page loads golem's widget…), and a review step
looks for them, but an agent can miss one or decide it doesn't apply. A check in code can't. The
lint block runs before every push (ship.yml; workflows.py refuses a push with anything else in
front of it), so whatever an agent step changed is checked before it reaches the repo. A rule
broken fails the step: its problems, file by file, with the decision behind the rule, go to the
fix step after it, and the lint runs again, as after failed CI.

A rule is one decision: what it is, why (the fix step is told), whether it applies to a project
(a setting of the project's, like golem's widget), and a check of the job's checkout. Checks
read files and nothing else: no agents, no network, a second or so. They see what a push
would send, the files git doesn't ignore. The rules live here, in golem, not in the app's repo,
where a worker could change them.

They check the code, so they can't see what a page becomes when it's served. Each says what it
looks for, simply enough that a rule that can't tell passes, rather than failing work that's fine,
and says so: golem files a report about itself (reports.py) where a rule couldn't see what it
checks, so the Architect learns where to teach it more (or turn its setting off).

Pure, but for reading the checkout.
"""

from __future__ import annotations

import fnmatch
import os
import re
import subprocess
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from . import kitrules, kits, memory
from .store import INTERNAL, Project

MAX_BYTES = 512 * 1024  # bigger files are data or bundles, not what anyone edits
MAX_LISTED = 30  # problems listed per rule; the count says the rest
# Folders that aren't the app's own code, when there's no git to say what it ignores.
NOT_OURS = {".git", "node_modules", "vendor", "vendors", "third_party", "dist", "build", ".next", ".svelte-kit", ".nuxt",
            ".output", "coverage", "target", ".venv", "venv", "__pycache__", ".pytest_cache", ".cache"}  # fmt: skip
# Files that are never pages the app serves: tests, copies of others' code, and docs/, golem's
# documentation of the project (specs, and the options and design rounds it showed the Architect).
NOT_SERVED_RE = re.compile(r"^docs/|(^|/)(tests?|__tests__|spec|e2e|fixtures|__snapshots__|vendor|vendors|third_party)/|\.(test|spec)\.[^/]+$|\.min\.[a-z]+$")


@dataclass
class Checkout:
    """The files a rule looks at: the job's checkout, what a push would send."""

    root: Path
    files: list[str]  # relative paths, /-separated
    golem: str  # golem's address (https://golem.<domain>)
    # Names a `memory:` comment may point at besides the project's memories: golem's own, and the
    # project's retired ones (`golem memory show` says why one went; a change there can drop it).
    memories: frozenset[str] = frozenset()
    kit: kitrules.Context | None = None  # the project's kit, for the kit's rules (kitrules.py); None for a kit-less one

    def text(self, name: str) -> str | None:
        """A file's text; None for one too big to be code, or not text."""
        path = self.root / name
        try:
            if path.stat().st_size > MAX_BYTES:
                return None
            data = path.read_bytes()
        except OSError:
            return None
        if b"\0" in data[:8192]:
            return None
        return data.decode("utf-8", errors="replace")


@dataclass
class Found:
    """What a rule found: its problems (each a file and what's wrong), and when there are
    none, what it checked, for the step's summary. A rule that couldn't see what it's for
    (no pages, for golem's widget) says why in `blind`, a line for golem's reports, with
    what it saw in `blind_detail`."""

    problems: list[str] = field(default_factory=list)
    checked: str = ""
    blind: str = ""
    blind_detail: str = ""
    why: str = ""  # the rule's why in its kit's words (prompts/rules.md), in place of the rule's own


@dataclass(frozen=True)
class Rule:
    key: str
    name: str  # how it reads: "golem's widget on every page"
    failed: Callable[[int], str]  # the step's summary when it's broken in n places: "2 pages don't load golem's widget"
    why: Callable[[Checkout], str]  # the decision and how to keep to it, for the fix step
    applies: Callable[[Project], bool]
    check: Callable[[Checkout], Found]


@dataclass
class Result:
    rule: Rule
    found: Found

    @property
    def ok(self) -> bool:
        return not self.found.problems


# --- golem's widget on every page -------------------------------------------------------


def widget_address(golem: str) -> str:
    return f"{golem}/widget.js"


def widget_tag(golem: str) -> str:
    return f'<script src="{widget_address(golem)}" defer></script>'


@dataclass(frozen=True)
class Syntax:
    """How pages are written in one kind of file: where a page starts, a script tag loading an
    address ({url}), and what's a comment (a tag in one loads nothing)."""

    name: str
    document: re.Pattern
    script: str
    comment: re.Pattern

    def loads(self, url: str) -> re.Pattern:
        return re.compile(self.script.replace("{url}", re.escape(url)), re.I | re.M)


# HTML, and everything written in it: an HTML file, a layout or template of any kind, a JSX root
# layout or a string a server sends. A page starts at `<!doctype html>` or an `<html>` tag (Next's
# `<Html>` too); the tag is a <script> (or Next's <Script>), its address quoted or in JSX braces.
HTML = Syntax(
    "HTML",
    re.compile(r"<!doctype\s+html|<html[\s>]", re.I),
    r"<script\b[^>]*?\bsrc\s*=\s*\{?\s*[\"']?{url}[\"'\s>]",
    re.compile(r"<!--.*?-->", re.S),
)
# Templates that write HTML without angle brackets: a page starts at `doctype html` or an `html` tag.
PUG = Syntax(
    "Pug",
    re.compile(r"^[ \t]*(doctype[ \t]+html|html)\b", re.M | re.I),
    r"^[ \t]*script\b[^\n]*?\bsrc\s*=\s*[\"']{url}[\"']",  # script(src="…" defer)
    re.compile(r"^[ \t]*//.*$", re.M),
)
HAML = Syntax(
    "Haml",
    re.compile(r"^[ \t]*(!!!|%html\b)", re.M),
    r"^[ \t]*%script\b[^\n]*?\bsrc[\"']?\s*(:|=>|=)\s*[\"']{url}[\"']",  # %script{src: "…", defer: true}
    re.compile(r"^[ \t]*(-#|/).*$", re.M),
)
SLIM = Syntax(
    "Slim",
    re.compile(r"^[ \t]*(doctype[ \t]+html|html)\b", re.M | re.I),
    r"^[ \t]*script\b[^\n]*?\bsrc\s*=\s*[\"']{url}[\"']",  # script src="…" defer
    re.compile(r"^[ \t]*/.*$", re.M),
)
SYNTAXES = {".pug": PUG, ".jade": PUG, ".haml": HAML, ".slim": SLIM}  # by suffix; anything else is HTML
# Files that can't be a page, though they may show one in an example.
NOT_PAGES = {".md", ".markdown", ".txt", ".rst", ".json", ".lock", ".yml", ".yaml", ".toml", ".csv", ".svg", ".xml", ".map",
             ".css", ".scss", ".sql", ".ini", ".cfg", ".env", ".sh"}  # fmt: skip


def check_widget(c: Checkout) -> Found:
    """Every file that starts a page loads golem's widget."""
    url, pages, missing = widget_address(c.golem), 0, []
    for name in c.files:
        suffix = Path(name).suffix.lower()
        if NOT_SERVED_RE.search(name) or suffix in NOT_PAGES:
            continue
        syntax = SYNTAXES.get(suffix, HTML)
        text = c.text(name)
        if text is None or not syntax.document.search(text):
            continue
        text = syntax.comment.sub(lambda m: "\n" * m.group().count("\n"), text)  # its lines where they were
        start = syntax.document.search(text)
        if start is None:  # only ever in a comment
            continue
        pages += 1
        if not syntax.loads(url).search(text):
            missing.append(f"{name} (its page starts on line {text.count(chr(10), 0, start.start()) + 1})")
    if missing:
        return Found(missing)
    if pages:
        return Found(checked=f"{pages} page{'s' if pages != 1 else ''} load{'s' if pages == 1 else ''} golem's widget")
    return Found(checked="golem's widget: found no pages", blind="golem's lint found no pages to check for golem's widget",
                 blind_detail=_no_pages(c))  # fmt: skip


def _no_pages(c: Checkout) -> str:
    """What golem's report says when a project with the widget on has no page the lint can see."""
    kinds = Counter(Path(name).suffix.lower() or Path(name).name for name in c.files if not NOT_SERVED_RE.search(name))
    common = ", ".join(f"{k} ×{n}" for k, n in sorted(kinds.items(), key=lambda kv: (-kv[1], kv[0]))[:20])
    return (
        f"golem's widget is on for this project, but none of its {len(c.files)} files starts a page the way golem's lint "
        "knows: `<!doctype html>` or an `<html>` tag, or `doctype html`/`html` in Pug, Haml (`!!!`, `%html`) or Slim. "
        "Either it makes its pages another way, which the lint can't see (a framework that writes the page itself, "
        "like Next's pages router without a `_document`, Nuxt or Gatsby; HTML built in code), so nothing checks that "
        "they load the widget, or it serves no pages and its widget should be off (its settings page). If it's the "
        "first, teach golem's lint how that stack starts a page (golem/golem/lint.py).\n\n"
        f"Its files, by kind (outside tests, docs/ and others' code): {common or 'none'}."
    )


def widget_why(c: Checkout) -> str:
    return (
        "The Architect views and picks a trial's previews (and, later, staged changes) in golem's panel on the site "
        "itself, so a page without golem's widget is a page they can't review there. Every file that starts an HTML "
        "page (`<!doctype html>` or an `<html>` tag: each HTML file, layout and template, error and 404 pages) "
        f"loads it, exactly as\n\n    {widget_tag(c.golem)}\n\nlast in `<body>`, in that same file (not an include "
        "or partial), at that address: not bundled, copied or wrapped (skills/new-repo.md). Put it in the shared layout "
        "where there is one. In Pug, Haml or Slim, the same tag in its own syntax: "
        f'`script(src="{widget_address(c.golem)}" defer)`, `%script{{src: "{widget_address(c.golem)}", defer: true}}` or '
        f"`script src=\"{widget_address(c.golem)}\" defer`. Tests, docs/ and comments don't count. If AGENTS.md doesn't "
        "say every page loads it, add that line too."
    )


WIDGET = Rule(
    key="widget",
    name="golem's widget on every page",
    failed=lambda n: "1 page doesn't load golem's widget" if n == 1 else f"{n} pages don't load golem's widget",
    why=widget_why,
    applies=lambda project: project.widget and project.slug != INTERNAL,
    check=check_widget,
)

# --- memories golem can read ----------------------------------------------------------------

# A comment pointing at a memory (skills/memory.md): `# memory: wizard-draft-ownership (before …)`,
# in any comment syntax. Only a hyphenated name counts, unless it's a memory's: a config comment
# like `# memory: 512m` isn't one.
ANCHOR_RE = re.compile(r"(?:#|//|/\*|<!--|--|;|\*|\{#|%)[ \t]*memory:[ \t]*([a-z0-9]+(?:-[a-z0-9]+)*)\b")
PROSE = {".md", ".markdown", ".txt", ".rst"}  # never code: a memory's comment is never in one, but an example of one may be


def check_memory(c: Checkout) -> Found:
    """Each of the project's memories reads right (memory.parse), names files that are there, and
    every comment pointing at a memory names one. Nothing to check, with no memories and no comments."""
    folder = memory.FOLDER + "/"
    entries, problems = [], []
    for name in c.files:
        if not name.startswith(folder) or not name.endswith(".md"):
            continue
        if "/" in name[len(folder) :]:
            problems.append(f"{name}: a memory goes straight in {memory.FOLDER}/, not a folder in it, or golem never reads it")
            continue
        if Path(name).stem.lower() == "readme":
            continue
        text = c.text(name)
        entry = memory.parse(text or "", Path(name).stem, "project")
        entries.append(entry)
        problems += [f"{name}: {p}" for p in entry.problems]
        problems += [f"{name}: its path `{p}` is nothing in the repo" for p in entry.paths if not _there(p, c.files)]
        problems += [f"{name}: `{t}` in its enforced_by is nothing in the repo" for t in entry.enforced_by if not _there(t.split("::")[0], c.files)]
    known = {e.name for e in entries} | set(c.memories)
    anchors = 0
    for name in c.files:
        if name.startswith("docs/") or Path(name).suffix.lower() in PROSE or (text := c.text(name)) is None or "memory:" not in text:
            continue
        for m in ANCHOR_RE.finditer(text):
            if m.group(1) in known:
                anchors += 1
            elif "-" in m.group(1):
                problems.append(f"{name} (line {text.count(chr(10), 0, m.start()) + 1}): `memory: {m.group(1)}` names no memory")
    if problems:
        return Found(problems)
    if not entries and not anchors:
        return Found()
    said = f"{len(entries)} memor{'y' if len(entries) == 1 else 'ies'} in order"
    return Found(checked=said + (f", {anchors} comment{'s' if anchors != 1 else ''} pointing at them" if anchors else ""))


def _there(path: str, files: list[str]) -> bool:
    """Whether a memory's path is in the repo: a file, a folder holding one, or a glob matching one."""
    path = path.strip().removeprefix("./").rstrip("/")
    return bool(path) and any(f == path or f.startswith(path + "/") or fnmatch.fnmatch(f, path) for f in files)


def memory_why(c: Checkout) -> str:
    return (
        "golem reads a project's memories itself: every step's prompt lists the summaries of those with `scope: always`, "
        "and `golem memory for <path>` finds the rest by their `paths` (skills/memory.md has the format). A memory golem "
        "can't read right is misread or never found; a path that's gone leads nowhere, and means what it says may be out "
        "of date; a `memory:` comment naming no memory sends a worker to nothing. Put each right where it's listed: the "
        "fields as skills/memory.md says them; where this work moved or renamed what a memory names, its `paths` and "
        "`enforced_by` to where it is now; where it deleted what a memory is about, the memory too (and the comments naming "
        "it), unless it still holds for what replaced it; a comment's mistyped name, the memory's right one."
    )


MEMORY = Rule(
    key="memory",
    name="memories golem can read",
    failed=lambda n: "1 problem with the project's memories" if n == 1 else f"{n} problems with the project's memories",
    why=memory_why,
    applies=lambda project: True,
    check=check_memory,
)

# --- the kit's rules ------------------------------------------------------------------------


def _kit_rule(r: kitrules.KitRule) -> Rule:
    def check(c: Checkout) -> Found:
        if c.kit is None:
            return Found()
        found = r.check(c, c.kit)
        return Found(found.problems, found.checked, why=c.kit.kit.rules.get(r.key, ""))

    return Rule(key=r.key, name=r.name, failed=r.failed, why=lambda c: r.why, check=check,
                applies=lambda project: project.kit not in ("", kits.NONE) and project.slug != INTERNAL)  # fmt: skip


KIT_RULES = tuple(_kit_rule(r) for r in kitrules.RULES)
RULES = (WIDGET, MEMORY, *KIT_RULES)


# --- running them ---------------------------------------------------------------------


def files(root: Path) -> list[str]:
    """The checkout's files a push would send: those git doesn't ignore (tracked, or new). Without
    git, every file outside the folders that are never the app's own (NOT_OURS)."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=root, capture_output=True, check=True, timeout=60,
        ).stdout.decode(errors="replace")  # fmt: skip
        return sorted({name for name in out.split("\0") if name and (root / name).is_file()})
    except (OSError, subprocess.SubprocessError):
        pass
    found = []
    for at, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in NOT_OURS]
        found += [(Path(at) / n).relative_to(root).as_posix() for n in names]
    return sorted(found)


def applying(project: Project) -> list[Rule]:
    return [rule for rule in RULES if rule.applies(project)]


def changes(root: Path) -> tuple[tuple[str, str], ...]:
    """The files changed since the checkout left main, with git's status for each (A, M, D, R…):
    committed or not. Nothing without git, or with no main to compare to."""
    try:
        base = subprocess.run(["git", "merge-base", "origin/main", "HEAD"], cwd=root, capture_output=True, check=True, timeout=60).stdout.decode().strip()
        out = subprocess.run(["git", "diff", "--name-status", "--no-renames", base], cwd=root, capture_output=True, check=True, timeout=60).stdout.decode()
    except (OSError, subprocess.SubprocessError):
        return ()
    return tuple((line.split("\t", 1)[0], line.split("\t", 1)[1]) for line in out.splitlines() if "\t" in line)


def run(root: Path, project: Project, golem: str, memories: Iterable[str] = (), values: dict[str, str] | None = None) -> list[Result]:
    """Each rule that applies to the project, checked on the checkout at `root` (`memories`: names
    a comment may point at beside the project's memories, Checkout.memories; `values`: its kit's
    vars, kits.values, for its kit's rules). A rule that found nothing to check here isn't in the list."""
    rules = applying(project)
    kit = kits.get(project.kit) if project.kit not in ("", kits.NONE) else None
    if kit is None or kit.starter is None:  # kit-less, or a kit this golem doesn't have: no kit rules
        rules = [r for r in rules if r not in KIT_RULES]
    if not rules:
        return []
    context = None
    if kit is not None and kit.starter is not None:
        version = kits.checkout_version(root) or project.kit_version or kit.version  # the checkout's own word first
        context = kitrules.Context(kit, version, values or {}, changes(root))
    checkout = Checkout(root, files(root), golem, frozenset(memories), context)
    results = [Result(rule, rule.check(checkout)) for rule in rules]
    return [r for r in results if r.found.problems or r.found.checked or r.found.blind]


def summary(results: list[Result]) -> str:
    """The step's summary: what's broken, else what was checked, and what couldn't be."""
    broken = [r for r in results if not r.ok]
    if broken:
        return "; ".join(r.rule.failed(len(r.found.problems)) for r in broken)
    seen = [r.found.checked for r in results if not r.found.blind]
    blind = [r.found.checked for r in results if r.found.blind]
    said = [f"Kept to golem's rules: {'; '.join(seen)}." if seen else "", f"Couldn't check {'; '.join(blind)} (on Reports)." if blind else ""]
    return " ".join(x for x in said if x)


def problem(results: list[Result], root: Path, golem: str) -> str:
    """What the fix step is told: each rule broken, why it's a rule, and where it's broken."""
    checkout = Checkout(root, [], golem)
    parts = [
        "golem's lint found work that breaks a rule golem checks with code before every push. It isn't a judgement call: the push waits until the lint passes."
    ]
    for r in results:
        if r.ok:
            continue
        listed = r.found.problems[:MAX_LISTED]
        more = len(r.found.problems) - len(listed)
        parts.append(
            f"## {r.rule.name}\n\n{r.found.why or r.rule.why(checkout)}\n\nWhere it's broken:\n"
            + "\n".join(f"- {p}" for p in listed)
            + (f"\n- …and {more} more" if more > 0 else "")
        )
    return "\n\n".join(parts)
