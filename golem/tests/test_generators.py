"""A kit's generators (generators.py) and `golem kit add` (cli.py)."""

from __future__ import annotations

import json

import pytest
from conftest import REPO

from golem import cli, generators, kits
from golem.generators import Arg, GeneratorError


def rr():
    return kits.load(REPO / "kits")["rr-app"]


def test_a_routes_forms_give_its_url_an_example_and_its_params():
    found = generators.forms(Arg("path", "route", ""), "scores.$id_.edit")
    assert found["path.url"] == "/scores/:id/edit" and found["path.example"] == "/scores/1/edit"
    assert json.loads(found["path.params.json"]) == {"id": "1"} and found["path.pascal"] == "ScoresIdEdit"
    index = generators.forms(Arg("path", "route", ""), "_auth.games._index")
    assert (index["path.url"], index["path.pascal"], index["path.params.json"]) == ("/games", "AuthGamesIndex", "{}")


def test_a_words_forms():
    found = generators.forms(Arg("name", "word", ""), "game-round")
    assert {k: found[f"name.{k}"] for k in ("pascal", "camel", "snake", "words", "title")} == {
        "pascal": "GameRound", "camel": "gameRound", "snake": "game_round", "words": "game round", "title": "Game round",
    }  # fmt: skip


@pytest.mark.parametrize(
    ("given", "said"),
    [
        (["resource", "score"], "takes 2 value(s), not 1"),
        (["resource", "Score", "scores"], "lowercase words"),
        (["resource", "score", "scores", "--everything"], "no --everything"),
        (["page", "../../etc"], "flat-routes file name"),
        (["component", "ui", "button"], "a component's name"),
    ],
)
def test_arguments_a_generator_cant_take_are_refused(given, said):
    gen = rr().generators[given[0]]
    with pytest.raises(GeneratorError) as e:
        gen.parse(given[1:])
    assert said in str(e.value)


def test_a_resource_with_pages_writes_its_table_model_pages_and_their_tests():
    gen = rr().generators["resource"]
    given = gen.parse(["game-round", "game-rounds", "--pages"])
    planned = gen.plan(given)
    assert set(planned) >= {"app/db/schema/game-rounds.ts", "app/models/game-rounds.server.ts", "tests/models/game-rounds.server.test.ts",
                            "app/routes/game-rounds.$id_.edit.tsx", "tests/routes/game-rounds.$id_.edit.test.ts",
                            "app/components/game-rounds/GameRoundItem.tsx"}  # fmt: skip
    assert 'sqliteTable("game_rounds"' in planned["app/db/schema/game-rounds.ts"]
    assert "export async function listGameRounds()" in planned["app/models/game-rounds.server.ts"]
    assert all("{{" not in text for text in planned.values())
    assert "db:generate -- --name game_rounds" in gen.next_for(given)
    assert len(gen.plan(gen.parse(["score", "scores"]))) == 3  # without --pages: table, model, its test


def test_every_file_a_generator_writes_is_in_a_zone_and_has_its_test():
    kit = rr()
    for name, args in (("resource", ["gadget", "gadgets", "--pages"]), ("page", ["about"]), ("form", ["contact"]),
                       ("api", ["api.gadgets"]), ("component", ["gadgets", "GadgetBadge"]), ("e2e", ["add-a-gadget"])):  # fmt: skip
        gen = kit.generators[name]
        planned = gen.plan(gen.parse(args))
        for path in planned:
            zone = kit.zone(path)
            assert zone is not None, f"{name} writes {path}, in no zone"
            if zone.test and not path.startswith("app/models/"):  # a model's test is the resource's
                assert zone.test_for(path) in planned, f"{name} writes {path} without {zone.test_for(path)}"


def test_a_generator_golem_cant_use_is_refused_as_it_is_read(tmp_path):
    folder = tmp_path / "page"
    folder.mkdir()
    (folder / "route.tsx").write_text("export const x = '{{path.nope}}';\n")
    (folder / "generator.yml").write_text("name: page\nabout: A page.\nargs:\n  - {name: path, kind: route}\nfiles:\n  - {from: route.tsx, to: 'app/routes/{{path}}.tsx'}\n")
    with pytest.raises(GeneratorError, match="var.s. no argument gives: path.nope"):
        generators.load(folder, "page")
    (folder / "generator.yml").write_text("name: page\nargs:\n  - {name: path, kind: magic}\nfiles: []\n")
    with pytest.raises(GeneratorError, match="its kind one of"):
        generators.load(folder, "page")


def checkout(tmp_path):
    (tmp_path / ".golem").mkdir()
    (tmp_path / ".golem/kit.json").write_text('{"kit": "rr-app", "version": "0.1.0"}')
    (tmp_path / "app").mkdir()
    return {"GOLEM_KITS": str(REPO / "kits"), "GOLEM_KIT": "rr-app"}


def test_golem_kit_add_writes_from_anywhere_in_the_checkout_and_never_overwrites(tmp_path, monkeypatch, capsys):
    env = checkout(tmp_path)
    monkeypatch.chdir(tmp_path / "app")
    assert cli.main(["kit", "add", "form", "scores.new"], env) == 0
    said = capsys.readouterr().out
    assert "app/routes/scores.new.tsx" in said and "Next: Fill in each KIT-TODO" in said and 'href("/scores/new")' in said
    assert "KIT-TODO" in (tmp_path / "app/routes/scores.new.tsx").read_text()
    (tmp_path / "tests/routes/scores.new.test.ts").write_text("mine")
    assert cli.main(["kit", "add", "form", "scores.new"], env) == 2
    assert "already there" in capsys.readouterr().err and (tmp_path / "tests/routes/scores.new.test.ts").read_text() == "mine"
    assert cli.main(["kit", "add", "nope"], env) == 2 and "Its generators: api, auth, component" in capsys.readouterr().err


def test_golem_kit_add_needs_the_checkout(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["kit", "add", "page", "about"], {"GOLEM_KITS": str(REPO / "kits"), "GOLEM_KIT": "rr-app"}) == 1
    assert "no .golem/kit.json" in capsys.readouterr().err


def test_the_map_lists_the_generators(tmp_path, capsys):
    assert cli.main(["kit"], {"GOLEM_KITS": str(REPO / "kits"), "GOLEM_KIT": "rr-app"}) == 0
    shown = capsys.readouterr().out
    assert "golem kit add resource <name> <plural> [--pages]" in shown and "When: The app keeps a new kind of thing" in shown
