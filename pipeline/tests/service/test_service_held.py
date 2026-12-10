"""The held list in the kit service: an item that the list holds is left out of what a visitor owns, and the answer says so.

From the day players loot the items of the new expansion, a visitor may own one that the held list (``rules/held.json``) keeps out of every kit until its numbers are real. Upgrade would value it at its old numbers, so
the service leaves it out of the owned items before any solve (Equip now, the farm path, the best sets and Every slot all start from them) and names the keys it left out in ``held`` on the first part of the stream.
The field is there only when something was left out, so every answer that left nothing out is the answer it was, and a page that does not read it ignores it.

The set is the one the release check names (``release.held_items``). It is worked out once, when the service starts (``Settings.held_from == "list"``, what the service's own environment says unless it is told
otherwise), and the workers are given it; a service that cannot work it out does not start. An engine made in code holds nothing unless it is told to (the tests of the fixture worlds, whose invented catalogs the real
held list does not fit). The invented catalog of the site fixture has one hidden item, ``w90041`` (a helm that no kit may hold), which these tests put on the list.
"""

from __future__ import annotations

import json
import shutil

import frozen
import pytest
from service_helpers import REPO, read

from trioforge.precompute import release
from trioforge.service import engine as engine_module
from trioforge.service import schema
from trioforge.service.engine import DataError, Engine, Settings
from trioforge.service.schema import RequestError

HELD = "w90041"  # (hidden in the invented catalog: the one item of it that the real list's rule, hidden until real, fits)
SOURCE = [{"kind": "public-text", "ref": "a note of the developers"}]
VIEW = read(REPO / "fixtures" / "site" / "upgrade-view.json")
SCENARIO = VIEW["scenario"]
OWNED = [list(entry) for entry in VIEW["owned"]]
TRIO = "pal-mnk-ber"


def held_file(*keys):
    return json.dumps({"version": "2026-12-04", "zones": [], "eras": [], "items": [{"key": key, "name": "Held", "note": "kept out by its key", "seal": "model", "source": SOURCE, "date": "2026-12-04"} for key in keys]})


def root_with(folder, *keys, held=True):
    """A tables root made like the frozen one (its rules and client tables), with a held list of ``keys`` (or none at all)."""
    root = folder / "root"
    shutil.copytree(frozen.ROOT, root, ignore=shutil.ignore_patterns("catalog.json", "racials.json", "README.md"))
    (root / "rules" / "held.json").unlink(missing_ok=True)
    if held:
        (root / "rules" / "held.json").write_text(held_file(*keys), encoding="utf-8")
    return root


@pytest.fixture(scope="module")
def listed(tmp_path_factory, catalog_path):
    """An engine whose held list (that of its tables root) names the hidden helm."""
    root = root_with(tmp_path_factory.mktemp("listed"), HELD)
    return Engine(Settings(catalog_path=str(catalog_path), tables_root=str(root), max_trios=2, held_from="list"))


@pytest.fixture(scope="module")
def plain(catalog_path):
    return Engine(Settings(catalog_path=str(catalog_path), tables_root=str(frozen.ROOT), max_trios=2))


def request(mode, owned, **more):
    document = {"mode": mode, "trio": TRIO, "level": 50, "scenario": SCENARIO, "owned": owned, "tier_mode": {"mode": "ready4"}, **more}
    if mode == "farm-path":
        document.setdefault("steps", 2)
    elif mode == "best-sets":
        document.setdefault("k", 2)
    return document


def parts_of(engine, document):
    return list(engine.upgrade(document))


def stripped(part):
    """A part of the stream as the page reads it: without the versions, the time it took and the field under test."""
    return {name: value for name, value in part.items() if name not in ("versions", "held", "elapsed_ms")}


def same_numbers(left, right):
    return stripped(left) == stripped(right)


# ---- the set -----------------------------------------------------------------------------------------------------------------


def test_the_engine_holds_what_the_list_names_and_an_engine_made_in_code_holds_nothing(listed, plain):
    assert listed.held() == frozenset({HELD})
    assert plain.held() == frozenset()


def test_the_set_of_the_committed_tree_is_the_set_the_release_check_names():
    """The service on the checkout's own files (its rules, its client tables, its catalog): the very set of ``release.held_items``, and none of its items is one a candidate can be (a candidate is an item the catalog
    gives at the level strict or wiki, and the held items are hidden or disputed there)."""
    made = Engine(Settings(held_from="list"))
    held = made.held()
    data = made._data()
    named = release.held_items(data.root / "rules", data.root / "derived", data.document)
    assert held == frozenset(named) and len(held) > 1000
    levels = {item["key"]: (item.get("evidence") or {}).get("level") for item in data.document["items"]}
    assert {levels[key] for key in held} <= {"hidden", "disputed"}


def test_a_held_item_at_a_level_that_makes_it_a_candidate_stops_the_service(tmp_path, catalog_path):
    root = root_with(tmp_path, "w90029")  # (a breastplate that the invented catalog gives at the level strict)
    with pytest.raises(DataError) as caught:
        Engine(Settings(catalog_path=str(catalog_path), tables_root=str(root), held_from="list")).held()
    assert "strict" in str(caught.value) and "wiki" in str(caught.value) and "w90029" in str(caught.value) and "\n" not in str(caught.value)


@pytest.mark.parametrize(("keys", "named"), [(None, "held.json"), (("w1",), "does not have")])
def test_a_list_that_cannot_be_read_is_a_data_error_in_the_words_of_the_release_check(tmp_path, catalog_path, keys, named):
    root = root_with(tmp_path, *(keys or ()), held=keys is not None)  # (no list at all; a list that names an item the invented catalog lacks)
    with pytest.raises(DataError) as caught:
        Engine(Settings(catalog_path=str(catalog_path), tables_root=str(root), held_from="list")).held()
    assert named in str(caught.value) and str(root) not in str(caught.value) and len(str(caught.value).splitlines()) == 1


def test_the_settings_say_where_the_set_comes_from():
    assert Settings().held_from == "none" and Settings().held_keys is None
    assert Settings(held_from="list").held_from == "list"
    for bad in ("", "all", None, True):
        with pytest.raises(ValueError):
            Settings(held_from=bad)
    for bad in ("w1", ["w1"], ("w1", 2), (None,)):
        with pytest.raises(ValueError):
            Settings(held_keys=bad)
    given = Engine(Settings(held_keys=("w90041", "w90001")))
    assert given.held() == frozenset({"w90041", "w90001"})


# ---- what is left out --------------------------------------------------------------------------------------------------------


def test_a_held_owned_item_is_left_out_and_named_and_the_values_are_those_of_the_request_without_it(listed, plain):
    without = parts_of(plain, request("farm-path", OWNED))
    assert "held" not in without[0], "a request that owns nothing held has the answer it had"
    kept = parts_of(plain, request("farm-path", [*OWNED, [f"{HELD}@4", 1]]))
    assert f"{HELD}@4" in kept[0]["kit"] and not same_numbers(kept[0], without[0]), "(the helm is a good one: with the list not holding it Equip now wears it, so the test shows a difference)"
    held = parts_of(listed, request("farm-path", [*OWNED, [f"{HELD}@4", 1]]))
    assert held[0]["held"] == [HELD]
    assert same_numbers(held[0], without[0]) and f"{HELD}@4" not in held[0]["kit"]
    assert [stripped(part) for part in held[1:]] == [stripped(part) for part in without[1:]], "the steps after Equip now are those of the request without it"


@pytest.mark.parametrize("mode", ["farm-path", "best-sets", "every-slot"])
def test_every_mode_leaves_the_item_out_and_says_so_on_its_first_part(listed, plain, mode):
    owned = [*OWNED, [f"{HELD}@4", 1]]
    held, without = parts_of(listed, request(mode, owned)), parts_of(plain, request(mode, OWNED))
    assert held[0]["held"] == [HELD] and "held" not in without[0]
    assert all("held" not in part for part in held[1:]), "it is on the first part only"
    assert [stripped(part) for part in held] == [stripped(part) for part in without]


def test_every_slot_given_a_kit_that_wears_a_held_item_is_a_bad_kit(listed):
    kit = [f"{HELD}@4", *([None] * 21)]
    with pytest.raises(RequestError) as caught:
        parts_of(listed, request("every-slot", [*OWNED, [f"{HELD}@4", 1]], kit=kit, buffs=[]))
    assert (caught.value.code, caught.value.field) == ("bad-kit", "kit")
    assert caught.value.message == engine_module.HELD_KIT_WORDS, "it says why: the item is held"


def test_the_item_at_two_tiers_is_named_once_and_both_are_left_out(listed, plain):
    owned = [*OWNED, [f"{HELD}@4", 1], [f"{HELD}@0", 2]]
    held = parts_of(listed, request("farm-path", owned, steps=1))
    assert held[0]["held"] == [HELD]
    assert same_numbers(held[0], parts_of(plain, request("farm-path", OWNED, steps=1))[0])


def test_the_keys_are_in_the_order_of_the_owned_list_whatever_order_the_set_has(catalog_path):
    made = Engine(Settings(catalog_path=str(catalog_path), tables_root=str(frozen.ROOT), max_trios=2, held_keys=("w90001", HELD)))  # (a set that is given is not checked: the helm is held here, and so is a strict one)
    owned = [[f"{HELD}@4", 1], *OWNED]
    assert parts_of(made, request("farm-path", owned, steps=1))[0]["held"] == [HELD, "w90001"]


def test_an_owned_list_of_held_items_alone_is_the_answer_of_an_empty_list(listed, plain):
    held, empty = parts_of(listed, request("farm-path", [[f"{HELD}@4", 1]])), parts_of(plain, request("farm-path", []))
    assert held[0]["held"] == [HELD] and held[0]["kit"] is not None and all(place is None for place in held[0]["kit"])
    assert [stripped(part) for part in held] == [stripped(part) for part in empty]


def test_a_held_bow_is_no_bow_owned_and_the_bow_setup_without_another_is_refused(catalog_path, plain):
    """The bow setup puts a bow in the range place, so with none owned there is no answer (``no-bow``). The check is made on the owned items that are left once the held ones are out: a bow that the list holds is not
    one the visitor owns. The invented catalog has the one bow, ``w90038``, and a range item that is no bow, ``w90037``."""
    bow, scenario = "w90038", {"race": "HUM", "role": "ranged", "buffs": "own", "evidence": "wiki", "setup": "ranged"}

    def ask(owned):
        return {**request("farm-path", owned, steps=1), "trio": "pal-rng-mnk", "scenario": scenario}

    held = Engine(Settings(catalog_path=str(catalog_path), tables_root=str(frozen.ROOT), max_trios=2, held_keys=(bow,)))
    owned = [["w80158@0", 1], [f"{bow}@4", 1]]
    assert any(ident and ident.startswith(bow) for ident in parts_of(plain, ask(owned))[0]["kit"]), "(with the list not holding it the bow is worn in the range place)"
    for gear in (owned, [*owned, ["w90037@4", 1]]):
        with pytest.raises(RequestError) as caught:
            parts_of(held, ask(gear))
        assert (caught.value.code, caught.value.status) == ("no-bow", 422)


def test_an_unknown_owned_item_is_still_refused_with_its_place_in_the_request(listed):
    with pytest.raises(RequestError) as caught:
        parts_of(listed, request("farm-path", [[f"{HELD}@4", 1], ["w99999@0", 1]]))
    assert caught.value.code == "unknown-item" and "entry 2" in caught.value.message


def test_a_held_item_is_never_a_candidate_in_the_invented_world_either(listed):
    """The candidates of a request are the items the catalog gives at strict or wiki: the held one (hidden) is not among the steps, whatever the visitor owns."""
    parts = parts_of(listed, request("farm-path", [[f"{HELD}@4", 1]], steps=8))
    assert all(not str(part.get("ident", "")).startswith(HELD) for part in parts if part["type"] == "step")


# ---- the service ----------------------------------------------------------------------------------------------------------------

def http():
    """The pieces of the HTTP layer (a test client, the settings of the service and its application), or a skip where the packages of requirements-service.txt are not installed."""
    pytest.importorskip("fastapi", reason="the HTTP layer needs the packages of requirements-service.txt")
    pytest.importorskip("httpx", reason="the test client needs httpx")
    from fastapi.testclient import TestClient

    from trioforge.service.app import ServiceSettings, create_app

    return TestClient, ServiceSettings, create_app


def lines_of(text):
    return [json.loads(line) for line in text.splitlines() if line]


def test_the_service_that_has_the_list_works_it_out_at_start_and_its_workers_answer_with_it(tmp_path, catalog_path):
    TestClient, ServiceSettings, create_app = http()
    root = root_with(tmp_path, HELD)
    settings = ServiceSettings(engine=Settings(catalog_path=str(catalog_path), tables_root=str(root), max_trios=2, held_from="list"), workers=1, queue=2)
    document = request("farm-path", [*OWNED, [f"{HELD}@4", 1]], steps=1)
    with TestClient(create_app(settings)) as client:
        reply = client.post("/v1/upgrade", content=json.dumps(document), headers={"content-type": "application/json"})
    assert reply.status_code == 200
    parts = lines_of(reply.text)
    assert parts[0]["held"] == [HELD] and f"{HELD}@4" not in parts[0]["kit"] and [part["type"] for part in parts][-1] == "done"
    assert not any("held" in part for part in parts[1:])


def test_a_service_that_cannot_work_the_set_out_does_not_start(tmp_path, catalog_path):
    TestClient, ServiceSettings, create_app = http()
    root = root_with(tmp_path, held=False)
    app = create_app(ServiceSettings(engine=Settings(catalog_path=str(catalog_path), tables_root=str(root), held_from="list"), workers=1, queue=2))
    with pytest.raises(DataError):
        with TestClient(app):
            pass


def test_the_settings_of_the_environment_hold_the_list_unless_it_is_told_not_to(monkeypatch):
    _, ServiceSettings, _ = http()
    monkeypatch.delenv("TRIOFORGE_SERVICE_HELD", raising=False)
    assert ServiceSettings.from_env().engine.held_from == "list", "what the image runs (it sets nothing of it)"
    monkeypatch.setenv("TRIOFORGE_SERVICE_HELD", "none")
    assert ServiceSettings.from_env().engine.held_from == "none"
    monkeypatch.setenv("TRIOFORGE_SERVICE_HELD", "list")
    assert ServiceSettings.from_env().engine.held_from == "list"
    for bad in ("all", "off", "0", "NONE"):
        monkeypatch.setenv("TRIOFORGE_SERVICE_HELD", bad)
        with pytest.raises(ValueError):
            ServiceSettings.from_env()


def test_the_contract_names_the_field_and_the_setting():
    assert schema.HELD_FIELD == "held"
    assert (engine_module.HELD_FROM, engine_module.HELD_ENV) == (("none", "list"), "TRIOFORGE_SERVICE_HELD")


# ---- the image --------------------------------------------------------------------------------------------------------------------


def image_files():
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location("image_files_for_held", REPO / "scripts" / "image_files.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_image_holds_the_module_that_works_the_set_out_and_none_of_the_releases():
    files = image_files().files(REPO)
    assert "pipeline/trioforge/data/heldset.py" in files and "derived/quests.json" in files
    assert "pipeline/trioforge/precompute/release.py" not in files, "the release module imports the site's build, which the image does not hold"


def test_neither_the_image_nor_the_deploy_script_sets_the_variable_that_turns_the_held_list_off():
    for name in ("Dockerfile", "deploy/deploy.sh"):
        assert engine_module.HELD_ENV not in (REPO / name).read_text(encoding="utf-8"), name


def test_a_service_made_of_the_files_of_the_image_alone_works_the_held_set_out_of_the_checkouts_own_list(tmp_path):
    """The proof that the image can start: the files ``scripts/image_files.py`` lists, and nothing else, copied into a folder; there a process that has only that folder on its path works the set out with the
    environment the image has (it sets nothing for the held list), and it is the set the release check names. Before the image held ``derived/quests.json`` such a service did not start."""
    import subprocess
    import sys

    app = tmp_path / "app"
    for name in image_files().files(REPO):
        target = app / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / name, target)
    code = "import json; from trioforge.service.engine import Engine, Settings; print(json.dumps(sorted(Engine(Settings(held_from='list')).held())))"
    environment = {name: value for name, value in __import__("os").environ.items() if not name.startswith("TRIOFORGE_")}
    done = subprocess.run([sys.executable, "-c", code], cwd=app, env={**environment, "PYTHONPATH": str(app / "pipeline"), "PYTHONUTF8": "1"}, capture_output=True, text=True, timeout=300, check=False)
    assert done.returncode == 0, done.stderr[-1500:]
    found = json.loads(done.stdout)
    here = Engine(Settings(held_from="list")).held()
    assert len(found) == len(set(found)) and set(found) == here and len(here) > 1000, "the very set, not its count and its ends"


# ---- the page's reader --------------------------------------------------------------------------------------------------------------


def test_the_pages_reader_names_the_field_the_service_writes():
    """The reader of the service's answers (``static/remote/service.js``) says the field in the one word the service writes it in; ``tests-js/remote-held.test.mjs`` holds what it does with it."""
    reader = (REPO / "pipeline" / "trioforge" / "site" / "static" / "remote" / "service.js").read_text(encoding="utf-8")
    assert f'export const HELD_FIELD = "{schema.HELD_FIELD}";' in reader
