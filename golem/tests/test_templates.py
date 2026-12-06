"""The web app's HTML comes only from its templates (golem/templates, README.md there): no module
builds HTML in strings, escapes by hand, or turns a string into HTML unseen."""

import ast
import re
from pathlib import Path

from golem import render

PACKAGE = Path(render.__file__).parent
NAMES = (r"(a|p|div|span|section|article|li|ul|ol|dl|dt|dd|form|input|button|select|option|textarea|label|svg|path|"
         r"h[1-6]|b|i|small|time|details|summary|img|nav|main|header|footer|table|tr|td|th|code|pre|br|strong|em|link|"
         r"meta|style|script|iframe|dialog|figure|output|meter|progress)")  # fmt: skip
# HTML, not a word in angle brackets (`<path>`, `<time>` as placeholders): a closing tag, a tag with
# attributes, a <br> or a doctype.
TAG = re.compile(rf"</{NAMES}>|<{NAMES}\s[^<>]*>|<br>|<!doctype", re.I)
# Strings with a tag in them that aren't the web app's HTML: lint.py looks for HTML in a project's files.
NOT_PAGES = {"lint.py"}


def modules():
    return [p for p in sorted(PACKAGE.glob("*.py")) if p.name not in NOT_PAGES]


def docstrings(tree: ast.AST) -> set[int]:
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                found.add(id(first.value))
    return found


def test_no_module_builds_html_in_a_string():
    found = []
    for path in modules():
        tree = ast.parse(path.read_text())
        skip = docstrings(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
                text = node.value
                if TAG.search(re.sub(r"`[^`]*`", "", text)):  # a tag quoted in backticks is a message's text
                    found.append(f"{path.name}:{node.lineno}: {text[:80]!r}")
    assert not found, "HTML belongs in a template (golem/templates/README.md):\n" + "\n".join(found)


def test_nothing_escapes_by_hand_or_marks_a_string_as_html():
    found = []
    for path in modules():
        text = path.read_text()
        for n, line in enumerate(text.splitlines(), 1):
            if re.search(r"\bfrom html import\b|^import html\b|\bhtml\.escape\(", line):
                found.append(f"{path.name}:{n}: escapes by hand")
            if re.search(r"(?<![\w.])html\(", line) and path.name != "render.py":
                found.append(f"{path.name}:{n}: render.html (transitional) is still called")
    for path in sorted(render.TEMPLATES.glob("*.html")):
        for n, line in enumerate(path.read_text().splitlines(), 1):
            if re.search(r"\|\s*safe\b", line):
                found.append(f"templates/{path.name}:{n}: |safe")
    assert not found, "\n".join(found)


def test_every_template_compiles_and_every_module_uses_its_own():
    for path in sorted(render.TEMPLATES.glob("*.html")):
        render.ENV.get_template(path.name)
    for path in modules():
        if path.name == "render.py":
            continue
        for name in re.findall(r"macros\(\"([\w.]+)\"\)", path.read_text()):
            assert (render.TEMPLATES / name).exists(), f"{path.name} asks for templates/{name}"
