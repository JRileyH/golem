"""`golem tests PATH…` (testsfor.py): the tests to run for the files a worker changed."""

from pathlib import Path

from golem import cli, testsfor

MEMORY = """---
name: draft-owner
summary: A draft is the browser's.
kind: rule
paths: [app/routes/drafts.py]
enforced_by: [tests/routes/test_drafts.py::test_owner]
---

The browser owns a draft.
"""


def repo(root: Path, kit: bool = True) -> Path:
    files = {
        "app/routes/drafts.py": "def owner(): ...\n",
        "app/models/scores.py": "def total(): ...\n",
        "app/templates/scores/index.html": "<h1>Scores</h1>\n",
        "tests/routes/test_drafts.py": "def test_owner(): ...\n",
        "tests/routes/test_scores.py": "from app.models import scores\n",
        "tests/models/test_scores.py": "from app.models.scores import total\n",
        "tests/test_board.py": "import app.models.scores as s\n",
        "tests/test_scoresheet.py": "from app.models.scoresheet import x\n",  # a longer name, not this module
        "tests/e2e/test_scores.py": "page.goto(f'{site_url}/scores')\n",
        "tests/e2e/test_home.py": "page.goto(site_url)\n",
        "docs/memory/draft-owner.md": MEMORY,
    }
    if kit:
        files[".golem/kit.json"] = "{}"
    for path, text in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(text)
    return root


def test_the_tests_for_changed_files_surest_first(tmp_path):
    from golem import memory

    root = repo(tmp_path)
    entries = memory.load(root / "docs" / "memory", "project")
    found = testsfor.find(root, ["app/routes/drafts.py", "app/models/scores.py", "app/templates/scores/index.html"], entries)
    assert found.memory == {"tests/routes/test_drafts.py::test_owner": ["draft-owner"]}
    assert found.named == ["tests/models/test_scores.py"]  # the one in a folder like the file's own
    assert found.importing == ["tests/routes/test_scores.py", "tests/test_board.py"]
    assert found.journeys == ["tests/e2e/test_scores.py"] and found.mentions == ["scores"]  # index.html: its folder's name


def test_js_imports_and_test_files_named_after_dotted_routes(tmp_path):
    for path, text in {
        "app/routes/notes._index.tsx": "export default function Notes() {}\n",
        "app/models/notes.server.ts": "export function list() {}\n",
        "tests/routes/notes._index.test.ts": "import Notes from '~/routes/notes._index';\n",
        "tests/routes/notes.new.test.ts": 'import { list } from "../../app/models/notes.server";\n',
        "tests/models/notes.server.test.ts": "",
        "tests/e2e/notes.spec.ts": "await page.goto('/notes');\n",
    }.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(text)
    found = testsfor.find(tmp_path, ["app/models/notes.server.ts", "app/routes/notes._index.tsx"], [])
    assert found.named == ["tests/models/notes.server.test.ts", "tests/routes/notes._index.test.ts"]
    assert found.importing == ["tests/routes/notes.new.test.ts"]
    assert found.journeys == ["tests/e2e/notes.spec.ts"]


def test_golem_tests_says_what_to_run(tmp_path, capsys, monkeypatch):
    root = repo(tmp_path / "tree")
    env = {"GOLEM_MEMORY_PROJECT": str(root / "docs" / "memory"), "GOLEM_MEMORY_GOLEM": ""}
    monkeypatch.chdir(root / "app")
    assert cli.main(["tests", "routes/drafts.py", "models/scores.py"], env) == 0  # relative to where it's asked
    out = capsys.readouterr().out
    assert out.startswith("Tests for app/routes/drafts.py, app/models/scores.py:\n\n- tests/routes/test_drafts.py::test_owner (memory draft-owner says")
    assert "Journeys that mention scores, so may go through it (a guess" in out
    assert "Run them: bin/test tests/routes/test_drafts.py::test_owner tests/models/test_scores.py tests/routes/test_scores.py tests/test_board.py tests/e2e/test_scores.py\n" in out
    assert cli.main(["tests", str(root / "app/templates/scores/index.html")], env) == 0
    assert capsys.readouterr().out.count("- tests/") == 1


def test_golem_tests_off_a_kit_and_with_nothing_found(tmp_path, capsys, monkeypatch):
    root = repo(tmp_path, kit=False)
    monkeypatch.chdir(root)
    assert cli.main(["tests", "app/models/scores.py"], {}) == 0
    assert "Run them as AGENTS.md says: tests/models/test_scores.py" in capsys.readouterr().out
    assert cli.main(["tests", "README.md"], {}) == 0
    assert capsys.readouterr().out.startswith("No tests found for README.md. Write one for what you changed")
