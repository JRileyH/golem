"""A kit's generators: the routine parts of a project, written the kit's way (docs/kits/README.md).

A generator (`kits/<key>/generators/<name>/`) is a `generator.yml` and templates: arguments in,
files out, the same files for the same arguments. No scripts and no logic in templates: a
template is text with `{{vars}}`, each an argument or one of its forms (`{{name.pascal}}`,
`{{path.url}}`). What's left for the worker is marked `KIT-TODO: <what goes here>` in code that
already compiles, with a test that already passes; golem's lint fails a push with one left.

A generator writes new files and never touches one that's there: if any of its files exists,
nothing is written. So two changes making two forms never edit the same file.

    name: form
    about: A page with a form that saves something.
    when: People create or edit something on a page.
    args:
      - {name: path, kind: route, about: "The route, as a flat-routes file name: todos.new"}
      - {name: pages, kind: flag, about: "Its pages too"}
    files:
      - {from: route.tsx, to: "app/routes/{{path}}.tsx"}
      - {from: list.tsx, to: "app/routes/{{plural}}._index.tsx", if: pages}
    next: Fill in each KIT-TODO, then run bin/test.
    recipe: forms   # a doc (docs/recipes/forms.md) to read next, if any

Argument kinds, and the forms each gives a template:

- `word`: lowercase words joined by dashes (`todo-item`): as given, `.pascal` (TodoItem),
  `.camel` (todoItem), `.snake` (todo_item), `.words` (todo item), `.title` (Todo item).
- `route`: a flat-routes file name (`todos.$id.edit`): as given, `.url` (/todos/:id/edit),
  `.example` (/todos/1/edit), `.params.json` ({"id": "1"}), `.pascal` (TodosIdEdit).
- `pascal`: a component's name (`ScoreBoard`): as given.
- `flag`: on or off (`--pages`); only names files to write (`if`), no forms.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

KINDS = ("word", "route", "pascal", "flag")
KEYS = {"name", "about", "when", "args", "files", "next", "recipe", "refuse"}
ARG_KEYS = {"name", "kind", "about"}
FILE_KEYS = {"from", "to", "if"}
NAME_RE = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
WORD_RE = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
PASCAL_RE = re.compile(r"^[A-Z][A-Za-z0-9]{0,60}$")
# A flat-routes segment: a word, a `$param`, `_index`, or a pathless `_layout`; a trailing `_` opts out of nesting.
SEGMENT_RE = re.compile(r"^(\$[a-z][a-zA-Z0-9]*|_index|_?[a-z0-9][a-z0-9-]*)_?$")
TODO = "KIT-TODO"
VAR_RE = re.compile(r"(?<!\$)\{\{([a-z][a-z0-9_.]*)\}\}")


class GeneratorError(ValueError):
    """A generator golem can't use, or arguments it can't take."""


@dataclass(frozen=True)
class Arg:
    name: str
    kind: str
    about: str

    @property
    def flag(self) -> bool:
        return self.kind == "flag"

    def usage(self) -> str:
        return f"[--{self.name}]" if self.flag else f"<{self.name}>"


@dataclass(frozen=True)
class File:
    source: str  # the template, in the generator's folder
    to: str  # where it goes in the project, with vars
    when: str = ""  # the flag that must be on for it, "" for always


@dataclass(frozen=True)
class Generator:
    name: str
    about: str
    when: str
    args: tuple[Arg, ...]
    files: tuple[File, ...]
    next: str
    recipe: str
    folder: Path
    refuse: frozenset[str] = frozenset()  # names its code already uses, and the language's own words

    def usage(self) -> str:
        return " ".join(["golem kit add", self.name, *(a.usage() for a in self.args)])

    def parse(self, given: list[str]) -> dict[str, str | bool]:
        """Its arguments from a command line: the values in order, then any `--flag`."""
        flags = {a.name for a in self.args if a.flag}
        on = {g[2:] for g in given if g.startswith("--")}
        if unknown := on - flags:
            raise GeneratorError(f"{self.name} has no --{', --'.join(sorted(unknown))}. Usage: {self.usage()}")
        values = [g for g in given if not g.startswith("--")]
        wanted = [a for a in self.args if not a.flag]
        if len(values) != len(wanted):
            raise GeneratorError(f"{self.name} takes {len(wanted)} value(s), not {len(values)}. Usage: {self.usage()}")
        found: dict[str, str | bool] = {a.name: a.name in on for a in self.args if a.flag}
        for arg, value in zip(wanted, values, strict=True):
            check(arg, value)
            if arg.kind == "word" and value.replace("-", "_") in self.refuse:
                raise GeneratorError(f"{arg.name}: {value} is a name the code it writes uses already, or one the language keeps; say it another way")
            found[arg.name] = value
        return found

    def values(self, given: dict[str, str | bool]) -> dict[str, str]:
        return {k: v for a in self.args if not a.flag for k, v in forms(a, str(given[a.name])).items()}

    def next_for(self, given: dict[str, str | bool]) -> str:
        """What to do after it, for these arguments."""
        return fill(self.next, self.values(given))

    def plan(self, given: dict[str, str | bool]) -> dict[str, str]:
        """What it writes for these arguments: path in the project -> text."""
        values = self.values(given)
        out = {}
        for f in self.files:
            if f.when and not given.get(f.when):
                continue
            to = fill(f.to, values)
            if to.startswith("/") or ".." in Path(to).parts:
                raise GeneratorError(f"{self.name} would write outside the project: {to}")
            out[to] = fill((self.folder / f.source).read_text(), values)
        return out


def check(arg: Arg, value: str) -> None:
    """A value for an argument, or why it can't be one."""
    if arg.kind == "word" and not WORD_RE.match(value):
        raise GeneratorError(f"{arg.name}: lowercase words joined by dashes, like todo-item (not {value!r})")
    if arg.kind == "pascal" and not PASCAL_RE.match(value):
        raise GeneratorError(f"{arg.name}: a component's name, like ScoreBoard (not {value!r})")
    if arg.kind == "route" and not all(SEGMENT_RE.match(s) for s in value.split(".")):
        raise GeneratorError(f"{arg.name}: a flat-routes file name, like todos.$id.edit or todos._index (not {value!r})")


def _pascal(word: str) -> str:
    return "".join(p[:1].upper() + p[1:] for p in re.split(r"[-_]", word) if p)


def forms(arg: Arg, value: str) -> dict[str, str]:
    """An argument's value in every form its kind gives a template, by var name."""
    n = arg.name
    if arg.kind == "word":
        parts = value.split("-")
        words = " ".join(parts)
        pascal = _pascal(value)
        return {n: value, f"{n}.pascal": pascal, f"{n}.camel": pascal[:1].lower() + pascal[1:], f"{n}.snake": "_".join(parts),
                f"{n}.words": words, f"{n}.title": words[:1].upper() + words[1:]}  # fmt: skip
    if arg.kind == "route":
        segments = [s.rstrip("_") if s != "_index" else s for s in value.split(".")]
        url, example, params = [], [], {}
        for s in segments:
            if s == "_index" or s.startswith("_"):
                continue
            if s.startswith("$"):
                url.append(f":{s[1:]}")
                example.append("1")
                params[s[1:]] = "1"
            else:
                url.append(s)
                example.append(s)
        pascal = "".join("Index" if s == "_index" else _pascal(s.lstrip("$_")) for s in segments)
        return {n: value, f"{n}.url": "/" + "/".join(url), f"{n}.example": "/" + "/".join(example),
                f"{n}.params.json": json.dumps(params), f"{n}.pascal": pascal}  # fmt: skip
    return {n: value}


def fill(text: str, values: dict[str, str]) -> str:
    if unknown := {m.group(1) for m in VAR_RE.finditer(text)} - set(values):
        raise GeneratorError(f"no value for {', '.join(sorted(unknown))}")
    return VAR_RE.sub(lambda m: values[m.group(1)], text)


def load(folder: Path, where: str, reserved: frozenset[str] = frozenset()) -> Generator:
    """A generator from its folder, checked: every var its templates use is one its arguments give.
    `reserved` are words its language keeps (`import`), refused as names as its own `refuse` are."""
    spec = yaml.safe_load((folder / "generator.yml").read_text()) or {}
    if not isinstance(spec, dict):
        raise GeneratorError(f"{where}/generator.yml: not a map")
    if unknown := set(spec) - KEYS:
        raise GeneratorError(f"{where}/generator.yml: golem doesn't know {', '.join(sorted(unknown))}")
    if spec.get("name") != folder.name or not NAME_RE.match(folder.name):
        raise GeneratorError(f"{where}/generator.yml: its name must be its folder's ({folder.name})")
    args = []
    for a in spec.get("args") or []:
        if not isinstance(a, dict) or set(a) - ARG_KEYS or a.get("kind") not in KINDS or not NAME_RE.match(str(a.get("name", ""))):
            raise GeneratorError(f"{where}/generator.yml: an argument is {{name, kind, about}}, its kind one of {', '.join(KINDS)}: {a}")
        args.append(Arg(str(a["name"]), str(a["kind"]), str(a.get("about") or "")))
    names = {a.name for a in args}
    flags = {a.name for a in args if a.flag}
    if len(names) != len(args):
        raise GeneratorError(f"{where}/generator.yml: two arguments with one name")
    given = {k for a in args if not a.flag for k in forms(a, "x" if a.kind != "pascal" else "X")}
    files = []
    for f in spec.get("files") or []:
        if not isinstance(f, dict) or set(f) - FILE_KEYS or not f.get("from") or not f.get("to"):
            raise GeneratorError(f"{where}/generator.yml: a file is {{from, to, if}}: {f}")
        if f.get("if") and f["if"] not in flags:
            raise GeneratorError(f"{where}/generator.yml: `if: {f['if']}` names no flag of its")
        template = folder / str(f["from"])
        if not template.is_file() or template.parent != folder:
            raise GeneratorError(f"{where}: no template {f['from']} beside its generator.yml")
        for text, what in ((template.read_text(), f["from"]), (str(f["to"]), f"the path {f['to']}")):
            if unknown := {m.group(1) for m in VAR_RE.finditer(text)} - given:
                raise GeneratorError(f"{where}/{what}: var(s) no argument gives: {', '.join(sorted(unknown))}")
        files.append(File(str(f["from"]), str(f["to"]), str(f.get("if") or "")))
    if not files:
        raise GeneratorError(f"{where}/generator.yml: it writes no files")
    if unknown := {m.group(1) for m in VAR_RE.finditer(str(spec.get("next") or ""))} - given:
        raise GeneratorError(f"{where}/generator.yml: its next text uses var(s) no argument gives: {', '.join(sorted(unknown))}")
    return Generator(folder.name, " ".join(str(spec.get("about") or "").split()), " ".join(str(spec.get("when") or "").split()),
                     tuple(args), tuple(files), str(spec.get("next") or "").strip(), str(spec.get("recipe") or ""), folder,
                     frozenset(str(w).replace("-", "_") for w in spec.get("refuse") or ()) | reserved)  # fmt: skip


def write(root: Path, planned: dict[str, str]) -> list[str]:
    """A generator's files, written into a checkout: none if any is there already."""
    if there := [p for p in planned if (root / p).exists()]:
        raise GeneratorError(f"already there: {', '.join(there)}. A generator never overwrites: pick another name, or edit those by hand.")
    if outside := [p for p in planned if not (root / p).resolve().is_relative_to(root.resolve())]:
        raise GeneratorError(f"{', '.join(outside)} would be written outside the project")
    for path, text in planned.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    return list(planned)
