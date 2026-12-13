"""A kit's rules in golem's lint (kitrules.py, lint.py), on a checkout of rr-app's starter."""

from __future__ import annotations

import json
import subprocess

import pytest
from conftest import REPO

from golem import kits, lint
from golem.store import Project

GOLEM = "https://golem.unlaunched.dev"


def kit():
    return kits.load(REPO / "kits")["rr-app"]


def values():
    return kits.values(kit(), slug="trees", name="Trees", summary="Trees.", url="https://trees.unlaunched.dev/",
                       widget=f"{GOLEM}/widget.js", platform="linux/arm64")  # fmt: skip


def project(**more) -> Project:
    fields = {"slug": "trees", "name": "Trees", "summary": "Trees.", "mode": "", "model": "", "effort": "", "paused": False,
              "created_at": "", "kit": "rr-app", "kit_version": kit().version}  # fmt: skip
    return Project(**{**fields, **more})


def git(root, *args):
    subprocess.run(["git", "-c", "user.email=t@example.dev", "-c", "user.name=t", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def starter(tmp_path):
    """rr-app's starter, laid down and committed, with main where it is."""
    kits.lay(kit(), tmp_path, values())
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "Starter")
    git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    return tmp_path


def results(root, **more):
    return {r.rule.key: r for r in lint.run(root, project(**more), GOLEM, (), values())}


def test_the_starter_keeps_to_every_kit_rule(starter):
    found = results(starter)
    assert {"kit-guards", "kit-zones", "kit-pairs", "kit-todos", "kit-off-switches", "kit-migrations", "kit-pins"} <= set(found)
    assert all(r.ok for r in found.values()), {k: r.found.problems for k, r in found.items() if not r.ok}


def test_a_kit_less_project_gets_no_kit_rules(starter):
    assert not any(key.startswith("kit-") for key in results(starter, kit="none"))


def test_a_loosened_config_is_a_changed_guard(starter):
    tsconfig = starter / "tsconfig.json"
    tsconfig.write_text(tsconfig.read_text().replace('"strict": true', '"strict": false'))
    (starter / "bin/test").unlink()
    found = results(starter)["kit-guards"]
    assert any(p.startswith("tsconfig.json: line") and '"strict": false' in p for p in found.found.problems)
    assert "bin/test: it's gone; put it back as the kit has it" in found.found.problems


def test_a_file_the_map_has_no_place_for_and_a_route_without_its_test(starter):
    (starter / "server.ts").write_text("export const x = 1;\n")
    (starter / "app/routes/about.tsx").write_text("export default function About() { return null; }\n")
    found = results(starter)
    assert found["kit-zones"].found.problems == ["server.ts: the map has no place for it"]
    assert found["kit-pairs"].found.problems == ["app/routes/about.tsx: no tests/routes/about.test.ts"]


def test_todos_and_off_switches_are_found_in_code_not_docs(starter):
    (starter / "app/lib/math.ts").write_text("// KIT-TODO: the sum\n// oxlint-disable-next-line no-explicit-any\nexport const x = 1;\n")
    (starter / "docs").mkdir()
    (starter / "docs/notes.md").write_text("Fill in each KIT-TODO; never `@ts-ignore`.\n")
    found = results(starter)
    assert found["kit-todos"].found.problems == ["app/lib/math.ts (line 1): // KIT-TODO: the sum"]
    assert found["kit-off-switches"].found.problems == ["app/lib/math.ts (line 2): // oxlint-disable-next-line no-explicit-any"]


def test_a_migration_main_has_may_not_change_but_a_new_one_may_be_added(starter):
    (old,) = (starter / "app/db/migrations").glob("*/migration.sql")
    old.write_text(old.read_text() + "\nALTER TABLE notes ADD extra text;\n")
    new = starter / "app/db/migrations/20270101000000_more/migration.sql"
    new.parent.mkdir()
    new.write_text("CREATE TABLE more (id integer);\n")
    git(starter, "add", "-A")
    found = results(starter)["kit-migrations"]
    assert found.found.problems == [f"{old.relative_to(starter)}: changed, but main has it"]


def test_custom_code_needs_a_decision_memory_naming_it(starter):
    (starter / "app/custom").mkdir()
    (starter / "app/custom/canvas.ts").write_text("export const draw = 1;\n")
    assert results(starter)["kit-custom"].found.problems == ["app/custom/canvas.ts: no decision memory names it"]
    (starter / "docs/memory").mkdir(parents=True)
    (starter / "docs/memory/canvas-by-hand.md").write_text(
        "---\nkind: decision\nsummary: The board is drawn on a canvas by hand\npaths: [app/custom/]\n---\n\nNo component fits a game board.\n"
    )
    assert results(starter)["kit-custom"].ok


def test_a_pinned_package_moved_off_its_version(starter):
    package = json.loads((starter / "package.json").read_text())
    package["dependencies"]["react-router"] = "^8.6.0"
    package["dependencies"]["left-pad"] = "1.3.0"  # off-kit, but not a failure
    (starter / "package.json").write_text(json.dumps(package))
    found = results(starter)["kit-pins"]
    assert found.found.problems == ["package.json: react-router is ^8.6.0; the kit pins 8.5.4"]
    from golem import kitrules

    assert kitrules.extras(kit(), lint.Checkout(starter, [], "")) == ["left-pad"]


def test_a_project_on_an_older_minor_isnt_held_to_the_newer_kits_files(starter):
    tsconfig = starter / "tsconfig.json"
    tsconfig.write_text(tsconfig.read_text().replace('"strict": true', '"strict": false'))
    kit_json = starter / ".golem/kit.json"
    kit_json.write_text(kit_json.read_text().replace(kit().version, "0.0.1"))  # what the checkout says it's on
    found = results(starter)["kit-guards"]
    assert found.ok and "golem has" in found.found.checked


def test_the_fix_step_is_told_why_and_where(starter):
    (starter / "server.ts").write_text("export const x = 1;\n")
    broken = list(results(starter).values())
    said = lint.problem(broken, starter, GOLEM)
    assert "## every file where the map puts it" in said and "- server.ts: the map has no place for it" in said
    assert lint.summary(broken) == "1 file the map has no place for"


def test_the_selftest_lays_the_starter_runs_every_generator_and_holds_them_to_the_rules(tmp_path, capsys):
    from golem import cli

    env = {"GOLEM_KITS": str(REPO / "kits")}
    assert cli.main(["kit", "selftest", "rr-app", "--into", str(tmp_path / "t"), "--no-test"], env) == 0
    said = capsys.readouterr().out
    assert "golem kit add resource gadget gadgets --pages: 12 files" in said and "left by the generators, as they should be" in said
    assert "✓ rr-app" in said and (tmp_path / "t/app/routes/gadgets.$id_.edit.tsx").exists()
    assert cli.main(["kit", "selftest", "rr-app", "--into", str(tmp_path / "t"), "--no-test"], env) == 1  # not an empty folder
    assert "isn't empty" in capsys.readouterr().err


def test_a_starter_file_in_no_zone_is_refused(tmp_path):
    import shutil

    shutil.copytree(REPO / "kits/rr-app", tmp_path / "rr-app")
    (tmp_path / "rr-app/starter/stray.ts").write_text("export {};\n")
    with pytest.raises(kits.KitError, match="in none of its zones: stray.ts"):
        kits.load(tmp_path)


# --- a Python kit: fastapi-app ---------------------------------------------------------------


def py_kit():
    return kits.load(REPO / "kits")["fastapi-app"]


@pytest.fixture
def py_starter(tmp_path):
    """fastapi-app's starter, laid down and committed, with main where it is."""
    kits.lay(py_kit(), tmp_path, kits.values(py_kit(), slug="trees", name="Trees", summary="Trees.", url="https://trees.unlaunched.dev/",
                                             widget=f"{GOLEM}/widget.js", platform="linux/arm64"))  # fmt: skip
    git(tmp_path, "init", "-q", "-b", "main")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "Starter")
    git(tmp_path, "update-ref", "refs/remotes/origin/main", "HEAD")
    return tmp_path


def py_results(root):
    values = kits.values(py_kit(), slug="trees", name="Trees", summary="Trees.", url="https://trees.unlaunched.dev/",
                         widget=f"{GOLEM}/widget.js", platform="linux/arm64")  # fmt: skip
    return {r.rule.key: r for r in lint.run(root, project(kit="fastapi-app", kit_version=py_kit().version), GOLEM, (), values)}


def test_the_python_starter_keeps_to_every_kit_rule(py_starter):
    found = py_results(py_starter)
    assert {"widget", "kit-guards", "kit-zones", "kit-pairs", "kit-todos", "kit-off-switches", "kit-migrations", "kit-pins"} <= set(found)
    assert all(r.ok for r in found.values()), {k: r.found.problems for k, r in found.items() if not r.ok}
    assert "16 packages at the kit's versions" in found["kit-pins"].found.checked


def test_pythons_off_switches_are_found(py_starter):
    (py_starter / "app/lib/sums.py").write_text("x = 1  # noqa: F841\ny: int = 'a'  # type: ignore[assignment]\nz = 2  # ty: ignore\n")
    (py_starter / "app/lib/fine.py").write_text('"""Says noqa in a docstring, which switches nothing off."""\n')
    (py_starter / "app/lib/loud.py").write_text("# flake8: noqa\nimport json  # NoQA: F401\n")
    (py_starter / "app/domain/x").mkdir(parents=True)
    (py_starter / "app/domain/x/ruff.toml").write_text('[lint]\nselect = ["E"]\n')  # rules its folder, not the kit's
    found = py_results(py_starter)["kit-off-switches"]
    assert sorted(p.split(":")[0] for p in found.found.problems) == [
        "app/domain/x/ruff.toml", "app/lib/loud.py (line 1)", "app/lib/loud.py (line 2)",
        "app/lib/sums.py (line 1)", "app/lib/sums.py (line 2)", "app/lib/sums.py (line 3)"]  # fmt: skip


def test_pythons_pins_are_read_from_pyproject(py_starter):
    from golem import kitrules

    pyproject = py_starter / "pyproject.toml"
    text = pyproject.read_text().replace('"fastapi==0.168.0"', '"FastAPI>=0.168"').replace('"jinja2==3.1.6",', '"Jinja2 == 3.1.6",\n    "left_pad==1.0",')
    pyproject.write_text(text)
    found = py_results(py_starter)["kit-pins"]
    assert found.found.problems == ["pyproject.toml: fastapi is >=0.168; the kit pins 0.168.0"]  # Jinja2 == 3.1.6 is jinja2 at its pin
    assert kitrules.extras(py_kit(), lint.Checkout(py_starter, [], "")) == ["left-pad"]
    pyproject.write_text("[project\n")
    assert py_results(py_starter)["kit-pins"].found.problems == ["pyproject.toml: not something golem can read"]


def test_the_fix_step_is_told_the_kits_own_why(py_starter):
    (py_starter / "app/lib/sums.py").write_text("x = 1  # noqa\n")
    said = lint.problem(list(py_results(py_starter).values()), py_starter, GOLEM)
    assert "`# ty: ignore`, `# pyright: ignore`" in said and "@ts-ignore" not in said  # fastapi-app's words, not golem's or rr-app's


def test_a_generator_refuses_names_its_code_uses_and_the_languages_own():
    from golem.generators import GeneratorError

    page = py_kit().generators["page"]
    assert page.parse(["how-it-works"]) == {"name": "how-it-works"}
    for name in ("import", "web", "class"):
        with pytest.raises(GeneratorError, match=f"{name} is a name the code it writes uses already"):
            page.parse([name])
    with pytest.raises(GeneratorError, match="errors is a name"):
        py_kit().generators["resource"].parse(["error", "errors"])
    assert kit().generators["page"].parse(["import"])  # TypeScript has no def import(
