"""golem's lint (lint.py): the Architect's decisions about golem's apps, checked by code before every push."""

from __future__ import annotations

import subprocess
from pathlib import Path

from conftest import Golem
from test_flow import by_label, run, verdict

from golem import lint, plan
from golem.store import INTERNAL, Project

GOLEM = "https://golem.unlaunched.dev"
TAG = f'<script src="{GOLEM}/widget.js" defer></script>'


def project(widget: bool = True, slug: str = "trees") -> Project:
    return Project(slug, "Trees", "Tree flashcards.", "", "", "", False, "2026-11-28T00:00:00+00:00", widget=widget)


def write(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def check(root: Path, files: dict[str, str]) -> lint.Found:
    write(root, files)
    [result] = lint.run(root, project(), GOLEM)
    return result.found


def page(body: str = "<h1>Trees</h1>", tag: str = TAG) -> str:
    return f"<!doctype html>\n<html lang=en>\n<head><title>Trees</title></head>\n<body>\n{body}\n{tag}\n</body>\n</html>\n"


def test_every_page_loads_the_widget_however_the_app_makes_its_pages(tmp_path):
    found = check(tmp_path, {
        "index.html": page(),
        "templates/base.html": page("{% block content %}{% endblock %}"),  # a server's layout
        "templates/quiz.html": "{% extends 'base.html' %}{% block content %}<p>Quiz</p>{% endblock %}",  # starts no page
        "app/layout.tsx": f"export default function Root({{children}}) {{\n  return <html lang='en'><body>{{children}}"
                          f"<script src='{GOLEM}/widget.js' defer /></body></html>\n}}\n",  # JSX
        "src/app.html": f"<!DOCTYPE html>\n<html>\n<head>%sveltekit.head%</head>\n<body>%sveltekit.body%\n{TAG}</body></html>",
        "server.py": f'PAGE = """<!doctype html><html><body>{{}}<script src={{"{GOLEM}/widget.js"}} defer></script></body></html>"""',
        "src/main.js": "document.querySelector('#app').innerHTML = '<p>no page starts here</p>'",
    })  # fmt: skip
    assert found.problems == [] and found.checked == "5 pages load golem's widget"


def test_a_page_without_it_or_with_it_elsewhere_breaks_the_rule(tmp_path):
    found = check(tmp_path, {
        "index.html": page(),
        "404.html": page("<h1>Not found</h1>", tag=""),
        "about.html": page(tag=f"<!-- {TAG} -->"),  # a comment loads nothing
        "copied.html": page(tag='<script src="/static/widget.js" defer></script>'),  # not golem's own address
        "app/layout.tsx": "export default () => <html><body><Widget /></body></html>",  # an include doesn't count
    })  # fmt: skip
    assert found.problems == [
        "404.html (its page starts on line 1)",
        "about.html (its page starts on line 1)",
        "app/layout.tsx (its page starts on line 1)",
        "copied.html (its page starts on line 1)",
    ]


def test_tests_docs_others_code_and_what_git_ignores_are_not_the_apps_pages(tmp_path):
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    found = check(tmp_path, {
        ".gitignore": "dist/\nnode_modules/\ngenerated/\n",
        "index.html": page(),
        "dist/index.html": page(tag=""),  # built: never pushed
        "generated/report.html": page(tag=""),  # whatever else git ignores
        "node_modules/x/index.html": page(tag=""),
        "tests/fixtures/page.html": page(tag=""),
        "src/app.test.tsx": "render(<html><body/></html>)",
        "docs/design/rounds/job-3/round-1/a/index.html": page(tag=""),  # a design round's mockup, never served
        "static/vendor/lib.min.js": "x='<html>'",
        "README.md": "```html\n<!doctype html>\n```",
    })  # fmt: skip
    assert found.problems == [] and found.checked == "1 page loads golem's widget"


def test_templates_without_angle_brackets_are_pages_too(tmp_path):
    url = f"{GOLEM}/widget.js"
    found = check(tmp_path, {
        "views/layout.pug": f'doctype html\nhtml(lang="en")\n  body\n    block content\n    script(src="{url}" defer)\n',
        "views/index.pug": "extends layout\nblock content\n  h1 Trees\n",  # starts no page
        "views/error.pug": f'doctype html\nhtml\n  body\n    h1 Oops\n    //- script(src="{url}" defer)\n',  # a comment
        "app/views/layouts/application.html.haml": f'!!! 5\n%html\n  %body\n    = yield\n    %script{{src: "{url}", defer: true}}\n',
        "app/views/layouts/old.html.haml": f'%html\n  %body\n    %script{{:src => "{url}"}}\n',
        "app/views/layouts/admin.html.haml": "!!!\n%html\n  %body= yield\n",
        "views/layout.slim": f'doctype html\nhtml\n  body\n    == yield\n    script src="{url}" defer\n',
        "views/plain.slim": "html\n  body\n    p Hi\n",
    })  # fmt: skip
    assert found.problems == [
        "app/views/layouts/admin.html.haml (its page starts on line 1)",
        "views/error.pug (its page starts on line 1)",
        "views/plain.slim (its page starts on line 1)",
    ]


def test_a_project_whose_pages_it_cant_see_is_reported_not_failed(tmp_path):
    found = check(tmp_path, {"pages/index.tsx": "export default () => <main>Trees</main>", "pages/about.tsx": "x", "package.json": "{}",
                             "tests/page.html": page(tag="")})  # fmt: skip
    assert found.problems == [] and found.blind == "golem's lint found no pages to check for golem's widget"
    assert "Next's pages router without a `_document`" in found.blind_detail and "its widget should be off" in found.blind_detail
    assert found.blind_detail.endswith("by kind (outside tests, docs/ and others' code): .tsx ×2, .json ×1.")
    [result] = lint.run(tmp_path, project(), GOLEM)
    assert lint.summary([result]) == "Couldn't check golem's widget: found no pages (on Reports)."


def test_a_project_with_the_widget_off_or_golems_own_has_no_rules(tmp_path):
    write(tmp_path, {"index.html": page(tag="")})
    assert lint.run(tmp_path, project(widget=False), GOLEM) == []
    assert lint.run(tmp_path, project(slug=INTERNAL), GOLEM) == []
    [result] = lint.run(tmp_path, project(), GOLEM)
    assert not result.ok and lint.summary([result]) == "1 page doesn't load golem's widget"


def test_the_fix_step_is_told_the_rule_why_and_every_file_that_breaks_it(tmp_path):
    write(tmp_path, {f"p{n:02}.html": page(tag="") for n in range(33)})
    results = lint.run(tmp_path, project(), GOLEM)
    told = lint.problem(results, tmp_path, GOLEM)
    assert lint.summary(results) == "33 pages don't load golem's widget"
    assert "## golem's widget on every page" in told and f"    {TAG}\n" in told and "a page they can't review there" in told
    assert "- p00.html (its page starts on line 1)" in told and "- p29.html" in told and "p30.html" not in told
    assert told.endswith("- …and 3 more")


# --- memories golem can read -----------------------------------------------------------------


def note(name: str, paths: str = "[src/app.py]", summary: str = "Drafts are the browser's.", extra: str = "") -> str:
    return f"---\nname: {name}\nkind: rule\nscope: local\npaths: {paths}\n{extra}summary: {summary}\nsince: 2026-12-01 job 3\n---\nWhy it is so.\n"


def test_memories_that_read_right_and_name_whats_there_keep_to_the_rule(tmp_path):
    write(tmp_path, {
        "docs/memory/draft-owner.md": note("draft-owner", extra="enforced_by: [tests/test_app.py::test_drafts]\n"),
        "docs/memory/static-files.md": note("static-files", paths="[src/static, src/*.css]"),
        "docs/memory/README.md": "What these are.",
        "src/app.py": "# memory: draft-owner (before changing how drafts are kept)\nx = 1\n",
        "src/static/app.js": "// memory: theme-before-paint\n", "src/site.css": "/* memory: static-files */\n",
        "tests/test_app.py": "def test_drafts(): pass\n",
        "deploy/compose.yml": "# memory: 512m is the cap\n", "AGENTS.md": "Comments like `# memory: some-name (when)` point at one.\n",
    })  # fmt: skip
    [result] = lint.run(tmp_path, project(widget=False), GOLEM, ["theme-before-paint"])  # golem's own memory, pointed at
    assert result.ok and result.found.checked == "2 memories in order, 3 comments pointing at them"
    assert lint.summary([result]) == "Kept to golem's rules: 2 memories in order, 3 comments pointing at them."


def test_a_memory_misread_naming_whats_gone_or_a_comment_naming_none_breaks_the_rule(tmp_path):
    write(tmp_path, {
        "docs/memory/draft-owner.md": note("draft-ownr", summary="x" * 130, extra="enforced_by: [tests/test_gone.py]\n"),
        "docs/memory/old-path.md": note("old-path", paths="[src/app.py, src/renamed.py]"),
        "docs/memory/area/nested.md": note("nested"),
        "src/app.py": "# memory: draft-owner\n\nx = 1  # memory: no-such-memory (before x)\n",
        "src/page.html": "<!-- memory: also-missing -->\n",
    })  # fmt: skip
    [result] = lint.run(tmp_path, project(widget=False), GOLEM)
    assert result.found.problems == [
        "docs/memory/area/nested.md: a memory goes straight in docs/memory/, not a folder in it, or golem never reads it",
        "docs/memory/draft-owner.md: its name says 'draft-ownr' but its file is draft-owner.md",
        "docs/memory/draft-owner.md: its summary is 130 characters, past 120",
        "docs/memory/draft-owner.md: `tests/test_gone.py` in its enforced_by is nothing in the repo",
        "docs/memory/old-path.md: its path `src/renamed.py` is nothing in the repo",
        "src/app.py (line 3): `memory: no-such-memory` names no memory",
        "src/page.html (line 1): `memory: also-missing` names no memory",
    ]
    told = lint.problem([result], tmp_path, GOLEM)
    assert lint.summary([result]) == "7 problems with the project's memories"
    assert "## memories golem can read" in told and "unless it still holds for what replaced it" in told


def test_a_memory_whose_code_is_deleted_is_put_right_before_it_is_pushed(golem: Golem):
    async def go():
        golem.store.add_project("trees", "Trees", "Tree flashcards.")
        golem.store.update_project("trees", widget=0)
        job = golem.store.add_job("trees", "change", "rename the quiz", "feature")
        golem.harness.script = by_label({
            "change": [writes({"docs/memory/quiz-order.md": note("quiz-order", paths="[src/quiz.py]"), "src/cards.py": "x = 1\n"})],
            "fix": [writes({"docs/memory/quiz-order.md": note("quiz-order", paths="[src/cards.py]")})],
        })  # fmt: skip
        await golem.finish()
        assert golem.store.job(job.id).state == "done"
        steps = [s for s in golem.store.steps(job.id) if s.kind == "lint"]
        assert [(s.state, s.summary) for s in steps] == [
            ("failed", "1 problem with the project's memories"), ("done", "Kept to golem's rules: 1 memory in order."),
        ]  # fmt: skip
        fix = next(c for c in golem.harness.calls if c.label == "fix")
        assert "- docs/memory/quiz-order.md: its path `src/quiz.py` is nothing in the repo" in fix.prompt

    run(go())


# --- the lint block, in front of every push -------------------------------------------------


def writes(files: dict[str, str]):
    """An agent step that writes these files in its checkout."""

    def step(call):
        write(Path(call.cwd), files)
        return verdict("done", "Wrote the pages.")

    return step


def test_a_page_without_the_widget_is_fixed_before_it_is_pushed(golem: Golem):
    async def go():
        golem.store.add_project("trees", "Trees", "Tree flashcards.")
        job = golem.store.add_job("trees", "change", "add an about page", "feature")
        golem.harness.script = by_label({
            "change": [writes({"index.html": page(), "about.html": page("<h1>About</h1>", tag="")})],
            "fix": [writes({"about.html": page("<h1>About</h1>")})],
        })  # fmt: skip
        await golem.finish()
        assert golem.store.job(job.id).state == "done"
        assert golem.labels(job.id) == ["set up", "change", "review", "docs", "lint", "fix", "lint", "push", "PR", "CI", "merge", "deploy", "done"]
        steps = [s for s in golem.store.steps(job.id) if s.kind == "lint"]
        assert [(s.state, s.summary) for s in steps] == [
            ("failed", "1 page doesn't load golem's widget"), ("done", "Kept to golem's rules: 2 pages load golem's widget."),
        ]  # fmt: skip
        fix = next(c for c in golem.harness.calls if c.label == "fix")
        assert "- about.html (its page starts on line 1)" in fix.prompt and TAG in fix.prompt
        assert "✗ lint: 1 page doesn't load golem's widget. Fixing it." in golem.chat.texts("trees")
        assert [x for x in golem.workspace.actions if x.startswith("push")] == [f"push golem/job-{job.id}"]  # pushed once, fixed

    run(go())


def test_where_the_lint_sees_no_pages_golem_files_one_report_about_itself(golem: Golem):
    async def go():
        golem.store.add_project("trees", "Trees", "Tree flashcards.")
        golem.harness.script = by_label({"change": [writes({"pages/index.tsx": "export default () => <main/>"})] * 2})
        jobs = [golem.store.add_job("trees", "change", f"change {n}", "feature") for n in (1, 2)]
        await golem.finish()
        assert [golem.store.job(j.id).state for j in jobs] == ["done", "done"]
        lint_step = next(s for s in golem.store.steps(jobs[0].id) if s.kind == "lint")
        assert (lint_step.state, lint_step.summary) == ("done", "Couldn't check golem's widget: found no pages (on Reports).")
        [report] = golem.store.reports()
        assert (report.source, report.kind, report.impact, report.label, report.slug) == ("golem", "bug", "minor", "lint", "trees")
        assert report.summary == "golem's lint found no pages to check for golem's widget in Trees" and report.count == 2  # once a project
        assert ".tsx ×1" in report.detail

    run(go())


def test_with_the_widget_off_the_lint_has_nothing_to_check(golem: Golem):
    async def go():
        golem.store.add_project("trees", "Trees", "Tree flashcards.")
        golem.store.update_project("trees", widget=0)
        job = golem.store.add_job("trees", "change", "add an endpoint", "feature")
        golem.harness.script = by_label({"change": [writes({"api.html": page(tag="")})]})
        await golem.finish()
        lint_step = next(s for s in golem.store.steps(job.id) if s.kind == "lint")
        assert (lint_step.state, lint_step.summary) == ("skipped", "Nothing to check: golem's widget is off for this project, and it has no memories.")
        assert plan.label(lint_step) == "lint" and golem.store.job(job.id).state == "done"

    run(go())


def test_the_widget_is_a_projects_setting_on_its_settings_page(golem: Golem):
    from starlette.testclient import TestClient

    from golem.web import create_app

    app = TestClient(create_app(golem.settings, golem.store, golem.scheduler, golem.bot), base_url="https://golem.unlaunched.dev")
    golem.store.add_project("trees", "Trees", "Tree flashcards.")
    app.post("/login", data={"password": "pw", "back": "/"})
    html = app.get("/p/trees/settings").text
    assert "<h2>golem&#x27;s widget and lint</h2>" in html and golem.store.project("trees").widget
    assert "<span class=label>Lint: widget on every page<small>" in html and "<button>On</button>" in html  # it says what it does (docs/ux U24)
    assert "<b>Ask</b>" in html and "<b>Staged</b>" in html and "<b>Trials</b>" in html  # what each of the widget's tabs does (U34)
    r = app.post("/act", data={"action": "setting", "slug": "trees", "name": "widget", "value": "off", "back": "/p/trees/settings"})
    assert "Trees: golem&#x27;s widget is off, and golem&#x27;s lint doesn&#x27;t look for it." in r.text
    assert "<button>Off</button>" in r.text and not golem.store.project("trees").widget
    assert not golem.store.move_project("trees", "tree-cards").widget  # it goes with the project
