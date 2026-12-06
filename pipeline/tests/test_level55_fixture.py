"""The level-55 set that the browser tests of the shipped mode are made from (``level55_fixture.py``): what it is, and that it cannot be mistaken for the frozen level-50 world.

The set is made by the real precompute from the invented catalog with the live ``rules/`` and ``derived/client/`` (one narrow run, about 25 seconds, made once here), so these tests hold what ``tests-e2e/remote55.spec.mjs`` relies on:
every file says level 55 and the live rules version, the folder is what a page build reads, the views that the browser tests compare place by place are the ones on which the tie stage and the plain solve agree, the weights view
of the slider test is a view whose kit differs from the default's, and the maker refuses the frozen root and a folder under ``fixtures/``.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import frozen
import level55_fixture as maker
import pytest
import test_site_build
from engine_fixture import REPO, SLUG

from trioforge import rules as rules_module
from trioforge.site import data


def need_node_alone():
    """The reader of the mark is a Node script that imports one module of ``scripts/`` and nothing that is bundled, so it needs ``node`` and not esbuild (``need_node`` of the site build's tests asks for both). Where Node is missing a test is
    skipped, and failed when ``TRIOFORGE_REQUIRE_NODE`` is 1, as the other tests that run Node are."""
    if shutil.which("node") is None:
        message = "Node is needed"
        if os.environ.get("TRIOFORGE_REQUIRE_NODE") == "1":
            pytest.fail(message)
        pytest.skip(message)


@pytest.fixture(scope="module")
def writes():
    """What the one make of :func:`folder` did, in order: the run of the precompute, and the name of each file written through the maker's writer (``expect.json``, ``sources-manifest.json`` and the mark)."""
    return []


@pytest.fixture(scope="module")
def folder(tmp_path_factory, writes):
    from trioforge import precompute

    out = tmp_path_factory.mktemp("level55")
    written, run = maker._written, precompute.run

    def record_written(path, value):
        writes.append(path.name)
        written(path, value)

    def record_run(*args, **kwargs):
        writes.append("precompute")
        return run(*args, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(maker, "_written", record_written)
        patch.setattr(precompute, "run", record_run)
        maker.make(out)  # (the one make of the module: nothing is made twice to see the order)
    yield out
    shutil.rmtree(out, ignore_errors=True)


@pytest.fixture(scope="module")
def expect(folder):
    return json.loads((folder / "expect.json").read_text(encoding="utf-8"))


def live_rules():
    return rules_module.load(REPO / "rules" / "rules.json")


def test_the_maker_refuses_the_frozen_root_and_a_folder_under_the_committed_fixtures(tmp_path):
    for root in (frozen.ROOT, frozen.ROOT / "rules"):
        with pytest.raises(maker.FrozenWorldRefused, match="frozen level-50 world"):
            maker.make(tmp_path / "out", root)
    with pytest.raises(maker.FrozenWorldRefused, match="under fixtures/"):
        maker.make(REPO / "fixtures" / "site" / "results-level55")
    assert not (REPO / "fixtures" / "site" / "results-level55").exists()
    assert not (tmp_path / "out").exists()  # (a refused root makes nothing)


def _tree(path):
    """A small checkout of its own: the live rules and client tables (so that it is a root the maker takes) and a ``fixtures/`` folder."""
    shutil.copytree(REPO / "rules", path / "rules")
    shutil.copytree(REPO / "derived" / "client", path / "derived" / "client")
    (path / "fixtures" / "site").mkdir(parents=True)
    shutil.copy(REPO / "fixtures" / "site" / "sources-manifest.json", path / "fixtures" / "site")
    return path


def _listing(path):
    return sorted(entry.relative_to(path).as_posix() for entry in path.rglob("*"))


FOLDERS = ["", "rules", "rules/more", "derived", "derived/client", "fixtures", "fixtures/site/results-level55"]


@pytest.mark.parametrize("which", ["repository", "root"])
@pytest.mark.parametrize("inside", FOLDERS, ids=lambda inside: inside or "the tree itself")
def test_the_maker_refuses_a_folder_anywhere_inside_either_tree_it_reads(tmp_path, monkeypatch, which, inside):
    """The checkout that holds the script and the root it is given are both read: a folder that is either of them, or anything in them (the rules, the client tables, the fixtures), would be written into."""
    repository, root = _tree(tmp_path / "repository"), _tree(tmp_path / "root")
    monkeypatch.setattr(maker, "REPO", repository)
    tree = repository if which == "repository" else root
    before = [_listing(repository), _listing(root)]
    with pytest.raises(maker.FrozenWorldRefused, match="inside" if not inside.startswith("fixtures") else "under fixtures/"):
        maker.make(tree / inside if inside else tree, root)
    assert [_listing(repository), _listing(root)] == before  # (nothing was made, in either tree)


def test_the_maker_takes_a_folder_below_the_build_folder_of_a_tree_and_a_folder_outside_both(tmp_path, monkeypatch):
    """What the browser tests do: their worlds are made below ``build/`` (git ignores it), and the temporary folders of the tests are outside. The build folder itself is not one: the results are written into it."""
    repository, root = _tree(tmp_path / "repository"), _tree(tmp_path / "root")
    monkeypatch.setattr(maker, "REPO", repository)
    for out in (repository / "build" / "world", root / "build" / "a" / "b", tmp_path / "elsewhere"):
        assert maker.refuse_folder(out, repository, root) == out.resolve()
    for out in (repository / "build", root / "build"):
        with pytest.raises(maker.FrozenWorldRefused, match="inside"):
            maker.refuse_folder(out, repository, root)


def test_every_file_of_the_results_says_level_55_and_the_live_rules_version(folder, expect):
    results = folder / "results"
    rules = live_rules()
    assert rules.get("level.current") == maker.LEVEL == expect["level"] == 55
    version = rules.version
    assert version != frozen.RULES_VERSION and expect["rules_version"] == version
    for name in ("strict-own", "strict-group", "wiki-own", "wiki-group", "defaults", "robust", "runnerups/index", "engine-l55"):  # (the four shards, the defaults, the robust file, the runner-ups' index and the engine bundle)
        document = json.loads((results / SLUG / f"{name}.json").read_text(encoding="utf-8"))
        assert (document["level"], document["rules_version"], document["data_release"]) == (55, version, expect["data_release"]), name
    assert (results / SLUG / "engine-l55.json").is_file() and not (results / SLUG / "engine-l50.json").exists()
    items = json.loads((results / "items.json").read_text(encoding="utf-8"))
    assert (items["rules_version"], items["data_release"]) == (version, expect["data_release"])
    assert not (results / SLUG / "chunks").exists()


def test_the_folder_is_what_a_page_build_reads(folder, expect):
    """Shards, defaults, runner-ups, the seals and the engine files: the real reader takes it whole, for the rules version of the live files."""
    names = {path.relative_to(folder / "results").as_posix() for path in (folder / "results").rglob("*") if path.is_file()}
    assert {"items.json", f"{SLUG}/defaults.json", f"{SLUG}/robust.json", f"{SLUG}/runnerups/index.json", f"{SLUG}/engine-l55.json"} <= names
    trio = data.load_trio(folder / "results" / SLUG, rules_version=expect["rules_version"])
    assert trio.defaults.value == expect["default"]["F"] and trio.defaults.race == "OGR"
    assert (folder / "catalog.json").is_file()


def test_the_default_view_is_a_view_of_the_narrow_grid_and_the_views_compared_agree_on_their_kit(expect):
    view = expect["default"]["view"]
    assert view == {"role": "tank", "setup": "dw", "tier": 4, "evidence": "strict", "buffs": "own"}
    assert expect["compared"][0]["view"] == view
    agreeing = [one for one in expect["compared"] if one["agree"]]
    assert expect["compared"][0] in agreeing and len(agreeing) >= 3
    for one in agreeing:  # (the tie stage of the results and the plain solve of Python's engine: the same kit place by place, and the same value to the two decimals the results keep)
        assert one["plain"]["keys"] == one["results"]["kit"]
        assert round(one["plain"]["value"], 2) == one["results"]["value"]
    assert round(expect["compared"][0]["plain"]["value"], 2) == expect["default"]["F"]


def test_what_expect_json_records_is_what_an_engine_made_again_from_the_folder_gives(folder, expect):
    """The records of the maker are held to a fresh :class:`Engine` (made here from the catalog the maker wrote and the live tables, which shares nothing with the maker's own engine object): the plain solve of the default view
    and of the view under changed weights give the kit, the buffs and the value that ``expect.json`` records. Nothing here compares the maker's records with each other."""
    from trioforge.service.engine import Engine, Settings

    engine = Engine(Settings(catalog_path=str(folder / "catalog.json"), tables_root=str(REPO), max_trios=2))
    asked = expect["compared"][0]
    answer = engine.best_kit(asked["request"])
    for name in ("kit", "buffs", "value", "F", "setup", "status", "proven"):
        assert answer[name] == asked["plain"][name], name
    assert maker.keys_of(answer["kit"]) == asked["plain"]["keys"]
    assert (answer["versions"]["data_release"], answer["versions"]["rules_version"]) == (expect["data_release"], expect["rules_version"])
    changed = engine.best_kit(expect["ac2"]["request"])
    assert (maker.keys_of(changed["kit"]), changed["value"]) == (expect["ac2"]["answer"]["keys"], expect["ac2"]["answer"]["value"])


def test_the_weights_view_of_the_slider_is_not_the_default_view(expect):
    default = expect["compared"][0]["plain"]
    ac2 = expect["ac2"]["answer"]
    assert expect["ac2"]["request"]["weights"] == {"multipliers": {"AC": 2}}
    assert ac2["keys"] != default["keys"], "armor class x2 moves the kit, so the slider test can tell a service that answered for another world"
    assert ac2["value"] != default["value"]
    assert (ac2["status"], ac2["proven"]) == ("optimal", True)


def test_the_upgrade_case_is_a_step_that_gains_and_a_path_that_ends_there(expect):
    short = expect["upgrade"]["short"]
    equip, step, done = short["parts"]
    assert (equip["type"], equip["index"], step["type"], step["index"], done["type"], done["stopped"]) == ("step", 0, "step", 1, "done", "no-gain")
    assert step["ident"].startswith("w90008@") and step["gain_value"] > 0
    assert short["request"]["level"] == 55 and short["request"]["expect_release"] == expect["data_release"]
    assert short["dump"].startswith("Location\tName\tID\tCount\tSlots\r\n") and len(short["dump"].splitlines()) == 1 + len(short["request"]["owned"])


# ---- the cases of the haste rule: a step that costs value, and a step that costs nothing ---------------------------------------------------------------


def test_the_zero_case_is_a_step_and_a_set_with_a_gain_of_exactly_zero(expect):
    zero = expect["zero"]
    assert zero["priorities"] == "n0n0n0n0" and zero["weights"] == {"custom": {"AC": 0, "ATK": 0, "HASTE": 0, "END": 0}}
    upgrade = zero["upgrade"]
    equip, step, done = upgrade["parts"]
    assert (equip["type"], step["type"], step["index"], step["ident"], step["gain"], step["gain_value"], done["stopped"]) == ("step", "step", 1, "w90008@4", "0/1", 0.0, "no-gain")
    for k in ("2", "3"):
        _, shown, end = upgrade["sets"][k]["parts"]
        assert [added["ident"] for added in shown["acquired"]] == ["w90008@4"] and (shown["gain"], shown["gain_value"]) == ("0/1", 0.0), k
        assert end["stopped"] == "finished"
    assert upgrade["request"]["weights"] == zero["weights"]


@pytest.fixture(scope="module")
def variant_engine(tmp_path_factory):
    from trioforge.service.engine import Engine, Settings

    path = tmp_path_factory.mktemp("variant") / "catalog.json"
    path.write_bytes(json.dumps(maker.catalog_of(True), sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return Engine(Settings(catalog_path=str(path), tables_root=str(REPO), max_trios=2))


def test_the_variant_adds_one_invented_earring_to_the_catalog_and_nothing_else():
    from engine_fixture import catalog

    plain = maker.catalog_of(False)
    assert plain == catalog() and plain["items"] == catalog()["items"]
    more = maker.catalog_of(True)
    assert [item["key"] for item in more["items"]] == sorted([item["key"] for item in plain["items"]] + [maker.VARIANT_ITEM["key"]], key=lambda key: int(key[1:]))
    assert [item for item in more["items"] if item["key"] != maker.VARIANT_ITEM["key"]] == plain["items"]
    added = next(item for item in more["items"] if item["key"] == maker.VARIANT_ITEM["key"])
    assert (added["name"], added["slots"], added["stats"], added["evidence"]["level"]) == (maker.VARIANT_ITEM["name"], ["EAR"], {"HP": 600}, "strict")
    real = json.loads((REPO / "derived" / "catalog.json").read_text(encoding="utf-8"))["items"]  # (invented: no item of the real catalog has this key or this name)
    assert maker.VARIANT_ITEM["key"] not in {item["key"] for item in real} and maker.VARIANT_ITEM["name"] not in {item["name"] for item in real}


def test_in_the_variant_the_hoop_costs_value_and_the_step_and_the_sets_that_bring_it_lose(variant_engine):
    versions = variant_engine.versions()
    names = {item["key"]: item["name"] for item in maker.catalog_of(True)["items"]}
    loss = maker.loss_case(variant_engine, versions, names)
    equip, step, done = loss["upgrade"]["parts"]
    assert (equip["type"], step["type"], step["index"], step["ident"], done["stopped"]) == ("step", "step", 1, "w90008@4", "no-gain")
    assert step["gain_value"] < 0 and equip["value"] + step["gain_value"] == pytest.approx(step["value"])
    assert float(step["gain_value"]) == pytest.approx(-499.3005525)
    for k in ("2", "3"):
        _, shown, _ = loss["upgrade"]["sets"][k]["parts"]
        assert [added["ident"] for added in shown["acquired"]] == ["w90008@4"] and shown["gain_value"] == step["gain_value"], k
    # the best kit of the view wears the hoop and the earring (the rule at work: the player's kit before the step is worth more than the kit with the hoop)
    assert {"w90008", "w90201"} <= {ident.split("@")[0] for ident in loss["best"]["kit"] if ident}
    assert equip["value"] > loss["best"]["value"]


def test_in_the_variant_a_kit_given_as_a_link_is_valued_as_it_is_and_is_worth_more_than_the_best_kit_of_the_view(variant_engine):
    versions = variant_engine.versions()
    names = {item["key"]: item["name"] for item in maker.catalog_of(True)["items"]}
    loss = maker.loss_case(variant_engine, versions, names)
    kit = loss["link"]["request"]["kit"]
    assert not any(ident and ident.startswith("w90008@") for ident in kit)  # (no hoop: the kit does not wear the best haste, and nobody says it must)
    assert loss["link"]["answer"]["value"] > loss["best"]["value"] + 400
    assert loss["link"]["answer"]["value"] == pytest.approx(loss["upgrade"]["parts"][0]["value"])  # (the value of Equip now: the kit is the one it wears)
    assert loss["link"]["answer"]["exact"] is True and loss["link"]["answer"]["left"] == []


def test_the_variant_earring_is_owned_at_a_tier_its_tier_rule_allows(variant_engine):
    """The cases own the earring at +4: a drop arrives at +0 to +4, so that is a tier it can have (the hoop is a fixed0 item and is owned at +4 only by being brought there)."""
    from trioforge.model import tiers

    names = {item["key"]: item["name"] for item in maker.catalog_of(True)["items"]}
    loss = maker.loss_case(variant_engine, variant_engine.versions(), names)
    record = next(item for item in maker.catalog_of(True)["items"] if item["key"] == maker.VARIANT_ITEM["key"])
    owned = [(ident, count) for ident, count in loss["upgrade"]["request"]["owned"] if ident.startswith(f"{maker.VARIANT_ITEM['key']}@")]
    assert owned and all(int(ident.rsplit("@", 1)[1]) <= tiers.arrival_tier(record, tiers.MAX_DIFFICULTY) for ident, _ in owned)


def _worth(engine, weights):
    """The best kit of the default view with the rule ``haste.wear_best`` on (the service's answer) and with it off (the same program with the rule left out): the two values."""
    import dataclasses
    import time

    from trioforge.service import schema
    from trioforge.service.engine import solve_view

    asked = schema.parse_request(maker.request_of(engine.versions(), weights=weights))
    ctx, given = engine._context(asked), asked.weights
    view = ctx.view(
        asked.race, asked.role, asked.buffs, asked.evidence, asked.tier, asked.setup, deity=asked.deity, reincarnations=asked.reincarnations, backstab=asked.backstab,
        multipliers=None if given is None else dict(given.multipliers), custom=None if given is None else dict(given.custom), regen_T=None if given is None else given.regen_t,
    )  # fmt: skip
    assert view.options.wear_best_haste, "the rule holds the build of the view"
    on = solve_view(view.profile, view.pruned, asked.setup, view.buffset, view.options, budget_ms=60_000, started=time.perf_counter())
    off = solve_view(view.profile, view.pruned, asked.setup, view.buffset, dataclasses.replace(view.options, wear_best_haste=frozenset()), budget_ms=60_000, started=time.perf_counter())
    return float(on.F), float(off.F)


@pytest.fixture(scope="module")
def base_engine(tmp_path_factory):
    from trioforge.service.engine import Engine, Settings

    path = tmp_path_factory.mktemp("base") / "catalog.json"
    path.write_bytes(json.dumps(maker.catalog_of(False), sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return Engine(Settings(catalog_path=str(path), tables_root=str(REPO), max_trios=2))


def test_the_variant_is_there_for_the_kit_link_only_the_base_catalog_gives_every_other_case_of_the_haste_rule(base_engine, variant_engine):
    """A kit link is valued with no weights (the role's own). At those, the best kit of the base catalog wears the hoop whether the rule holds or not, so no kit is worth more than it: the earring that is worth more than the
    hoop is what gives a link that is. With armor class, attack, haste and endurance Off the rule costs value in the base catalog itself, which is what the losing step and the zero step need."""
    on, off = _worth(base_engine, None)
    assert on == off  # (the rule costs nothing at the role's own weights: a kit link is never worth more than the best kit)
    on, off = _worth(variant_engine, None)
    assert off > on + 400  # (with the earring it does)
    on, off = _worth(base_engine, maker.ZERO_WEIGHTS)
    assert off - on == pytest.approx(125.86, abs=0.01)  # (the losing step of the base catalog: the hoop at zero weights)


# ---- Every slot: a swap that does not wear the best haste the player owns ------------------------------------------------------------------------------------------------------------------


def _slots_of(parts):
    return next(part for part in parts if part["type"] == "slots")["rows"]


def test_in_the_variant_every_slot_marks_the_swaps_that_take_the_hoop_off_and_an_owned_earring_among_them_gains(variant_engine):
    """The player owns the best kit and four earrings, so Equip now wears the hoop; the earring in the place of the hoop is a swap of an item the player has that gains (+499) and takes the haste off."""
    names = {item["key"]: item["name"] for item in maker.catalog_of(True)["items"]}
    loss = maker.loss_case(variant_engine, variant_engine.versions(), names)
    case = loss["slots"]
    equip, slots, done = case["parts"]
    assert (equip["type"], slots["type"], done["type"], done["stopped"]) == ("step", "slots", "done", "finished")
    assert "w90008@4" in equip["kit"] and "w90201@4" in equip["kit"]  # (the hoop, and an earring that the player has three more of)
    assert dict(map(tuple, case["request"]["owned"]))["w90201@4"] == 4
    assert case["request"]["kit"] == equip["kit"] and case["request"]["buffs"] == equip["buffs"] and case["request"]["limit"] == 3
    rows = _slots_of(case["parts"])
    hoop_place = next(row for row in rows if row["current"] == "w90008@4")
    gaining = [swap for swap in hoop_place["swaps"] if swap["delta_value"] > 0]
    assert [(swap["ident"], swap.get("below_haste")) for swap in gaining] == [("w90201@4", True)]
    assert gaining[0]["delta_value"] == pytest.approx(499.3005525)
    for row in rows:  # (only the place that holds the hoop has swaps that take the haste off: every swap there does, and none anywhere else)
        assert all(swap.get("below_haste") is True for swap in row["swaps"]) if row is hoop_place else all("below_haste" not in swap for swap in row["swaps"]), row["place"]


def test_the_marks_are_the_same_for_the_kit_the_page_gives_as_for_the_kit_of_equip_now_that_the_service_makes(variant_engine):
    names = {item["key"]: item["name"] for item in maker.catalog_of(True)["items"]}
    case = maker.loss_case(variant_engine, variant_engine.versions(), names)["slots"]
    asked = {name: value for name, value in case["request"].items() if name not in ("kit", "buffs")}  # (no kit: Equip now's kit and buffs are the service's own)
    assert _slots_of(list(variant_engine.upgrade(asked))) == _slots_of(case["parts"])


def test_a_swap_with_no_mark_has_the_three_fields_it_had_and_an_answer_of_level_50_has_no_mark_at_all(tmp_path):
    """The frozen level-50 rules hold no build to the rule ``haste.wear_best``: the answer of the same question has no ``below_haste`` anywhere. A swap that is not marked has no such field either."""
    from engine_fixture import catalog
    from trioforge.service.engine import Engine, Settings

    path = tmp_path / "catalog.json"
    path.write_bytes(json.dumps(catalog(), sort_keys=True, separators=(",", ":")).encode("utf-8"))
    old = Engine(Settings(catalog_path=str(path), tables_root=str(frozen.ROOT), max_trios=2))
    asked = {
        "mode": "every-slot", "trio": SLUG, "level": 50, "scenario": dict(maker.UPGRADE_SCENARIO), "tier_mode": {"mode": "ready4"}, "budget_ms": 60_000, "limit": 3,
        "owned": [["w90001@4", 1], ["w90007@4", 2], ["w90008@4", 1], ["w90009@4", 2], ["w90026@4", 1], ["w80113@4", 1]], "expect_release": old.versions()["data_release"],
    }  # fmt: skip
    rows = _slots_of(list(old.upgrade(asked)))
    assert sum(len(row["swaps"]) for row in rows) > 0
    assert all(set(swap) == {"ident", "delta", "delta_value"} for row in rows for swap in row["swaps"])


def test_the_mark_is_made_when_equip_now_ends_on_its_time_with_a_kit(variant_engine, monkeypatch):
    """The bar is solved before any kit, so a kit that the solver ended with on its time still has the true bar: the swaps are marked as when it was proven (and the stream says it ended on its time)."""
    import dataclasses

    from trioforge import upgrade as upgrade_module

    names = {item["key"]: item["name"] for item in maker.catalog_of(True)["items"]}
    case = maker.loss_case(variant_engine, variant_engine.versions(), names)["slots"]
    asked = {name: value for name, value in case["request"].items() if name not in ("kit", "buffs")}
    real = upgrade_module.solve_scenario

    def stopped(*args, **kwargs):
        found = real(*args, **kwargs)
        return dataclasses.replace(found, solution=dataclasses.replace(found.solution, status="time_limit"))

    monkeypatch.setattr(upgrade_module, "solve_scenario", stopped)
    parts = list(variant_engine.upgrade(asked))
    assert parts[0]["status"] == "time_limit" and parts[0]["kit"] is not None
    marked = [(row["place"], swap["ident"]) for row in _slots_of(parts) for swap in row["swaps"] if swap.get("below_haste")]
    assert ("EAR", "w90201@4") in marked
    assert parts[-1]["type"] == "done" and parts[-1]["stopped"] == "time"


# ---- the completion mark ----------------------------------------------------------------------------------------------------------------------------------------------------------------------

#: the folder of the maker and of the files it hashes (the checkout's ``pipeline/tests``)
TESTS = Path(maker.__file__).resolve().parent


def _sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_the_maker_writes_its_completion_mark_last(folder, expect, writes):
    """A folder that has the mark was made whole; ``scripts/remote-preview.mjs`` keeps a folder for the next start only if it has it (``tests-js/remote-preview-level55.test.mjs`` holds the two names equal). The order is the order of the
    writes the maker made (recorded in the one make of the folder), not the times of the files, which two writes can share."""
    mark = folder / maker.COMPLETE
    assert json.loads(mark.read_text(encoding="utf-8")) == {
        "level": 55,
        "variant": False,
        "rules_version": expect["rules_version"],
        "data_release": expect["data_release"],
        "maker_sha256": {name: _sha256(TESTS / name) for name in maker.MAKER_FILES},
        "rules_sha256": _sha256(REPO / "rules" / "rules.json"),
    }
    others = [path for path in folder.rglob("*") if path.is_file() and path != mark]
    assert {"catalog.json", "expect.json", "sources-manifest.json"} <= {path.name for path in others}
    assert writes[-1] == maker.COMPLETE and writes.count(maker.COMPLETE) == 1, writes
    assert {"precompute", "expect.json", "sources-manifest.json"} <= set(writes[:-1]), writes  # (the results, the expect file and the manifest: all of them before the mark)


def test_an_old_mark_in_the_folder_is_removed_before_anything_is_written_so_a_re_make_that_stops_halfway_leaves_none(tmp_path, monkeypatch):
    """A re-make into a folder that holds a whole set from an earlier make writes into it: if it stops halfway, the old mark must not stand over a set that is torn."""
    from trioforge import precompute

    out = tmp_path / "made"
    out.mkdir()
    (out / maker.COMPLETE).write_text(json.dumps({"level": 55, "variant": False, "rules_version": "old", "data_release": "old"}), encoding="utf-8")
    seen = []

    def stops(*args, **kwargs):
        seen.append(sorted(path.name for path in out.iterdir()))  # (what is in the folder when the run of the results begins: the catalog is written, the old mark is gone)
        raise RuntimeError("the run stopped")

    monkeypatch.setattr(precompute, "run", stops)
    with pytest.raises(RuntimeError, match="stopped"):
        maker.make(out)
    assert not (out / maker.COMPLETE).exists()
    assert seen == [["catalog.json"]]


def test_the_old_mark_is_gone_before_the_catalog_is_written(tmp_path, monkeypatch):
    """Before anything else: a make that stops at its very first write (here, the catalog cannot be made) has already taken the old mark away."""
    out = tmp_path / "made"
    out.mkdir()
    (out / maker.COMPLETE).write_text("{}", encoding="utf-8")

    def stops(*args, **kwargs):
        raise RuntimeError("the catalog stopped")

    monkeypatch.setattr(maker, "catalog_of", stops)
    with pytest.raises(RuntimeError, match="catalog stopped"):
        maker.make(out)
    assert list(out.iterdir()) == []


def test_a_run_that_stops_leaves_no_mark(tmp_path, monkeypatch):
    from trioforge import precompute

    def stops(*args, **kwargs):
        raise RuntimeError("the run stopped")

    monkeypatch.setattr(precompute, "run", stops)
    with pytest.raises(RuntimeError, match="stopped"):
        maker.make(tmp_path / "made")
    assert not (tmp_path / "made" / maker.COMPLETE).exists()


# ---- the mark says which maker made the folder -------------------------------------------------------------------------------------------------------------------------------------------------


def test_the_mark_records_the_hash_of_each_file_the_invented_catalog_and_the_grid_come_from_and_of_the_rules_file(folder):
    """The invented catalog is not in ``level55_fixture.py`` alone: ``catalog_of`` calls ``engine_fixture.catalog``, which builds items with ``precompute_items.make_item``, and the grid is ``shard_fixture``'s. An edit of any of
    the four, or of the rules file, with no change of the rules version, must change the mark."""
    mark = json.loads((folder / maker.COMPLETE).read_text(encoding="utf-8"))
    assert maker.MAKER_FILES == ("level55_fixture.py", "engine_fixture.py", "shard_fixture.py", "precompute_items.py")
    assert list(mark["maker_sha256"]) == list(maker.MAKER_FILES)
    assert mark["maker_sha256"] == {name: _sha256(TESTS / name) for name in maker.MAKER_FILES}
    assert mark["rules_sha256"] == _sha256(REPO / "rules" / "rules.json")
    for value in [*mark["maker_sha256"].values(), mark["rules_sha256"]]:
        assert re.fullmatch(r"[0-9a-f]{64}", value), value


def test_one_edit_of_a_file_of_the_maker_in_a_copy_changes_its_hash_and_no_other(tmp_path):
    for name in maker.MAKER_FILES:
        shutil.copy(TESTS / name, tmp_path / name)
    before = maker.maker_hashes(tmp_path)
    assert before == maker.maker_hashes()  # (a copy as it is gives the hashes of the maker's own folder)
    assert maker.maker_hashes() == maker.maker_hashes(TESTS)  # (and the maker's own folder is the one of its file)
    for name in maker.MAKER_FILES:
        path = tmp_path / name
        original = path.read_bytes()
        path.write_bytes(original + b"# an edit\n")
        after = maker.maker_hashes(tmp_path)
        assert {other for other in after if after[other] != before[other]} == {name}
        path.write_bytes(original)
        assert maker.maker_hashes(tmp_path) == before


def test_the_script_that_keeps_a_folder_reads_the_mark_the_maker_wrote_and_refuses_it_after_one_edit_of_any_file_in_a_copy_of_the_root(folder, tmp_path):
    """The reader (``level55Made`` of ``scripts/remote-preview.mjs``) and the writer (this maker) agree on the names, the hash and the files of the root they are compared with: the real folder is kept for the real checkout and for a copy
    of the five files the mark covers, and for none of the copies with one edit of one of the five."""
    need_node_alone()
    script = "import { level55Made } from './scripts/remote-preview.mjs'; process.stdout.write(String(level55Made(process.argv[1], { root: process.argv[2], variant: false })));"

    def kept(root: Path) -> str:
        done = subprocess.run(["node", "--input-type=module", "-e", script, str(folder), str(root)], cwd=REPO, capture_output=True, text=True, encoding="utf-8", timeout=120, check=False)
        assert done.returncode == 0, done.stderr
        return done.stdout

    assert kept(REPO) == "true"
    files = [Path("pipeline") / "tests" / name for name in maker.MAKER_FILES] + [Path("rules") / "rules.json"]
    copy = tmp_path / "root"
    for relative in files:
        (copy / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO / relative, copy / relative)
    assert kept(copy) == "true"
    for relative in files:
        original = (copy / relative).read_bytes()
        (copy / relative).write_bytes(original + b"\n")
        assert kept(copy) == "false", relative
        (copy / relative).write_bytes(original)
    assert kept(copy) == "true"


def test_the_reader_test_itself_is_gated_on_the_one_gate_and_on_no_other(folder, tmp_path, monkeypatch):
    """The test above, the one that runs the reader, is gated on :func:`need_node_alone` and on nothing before it: with that gate replaced by one that raises, it raises that and nothing else (it
    was not skipped for want of esbuild, and it did not start Node first). The helper's own behaviour is held by the test below."""

    class Gate(Exception):
        pass

    def gate() -> None:
        raise Gate

    monkeypatch.delenv("TRIOFORGE_REQUIRE_NODE", raising=False)
    monkeypatch.setattr(test_site_build, "node_ready", lambda: False)  # (a machine with no esbuild: a gate on it would skip the test before it reached ours)
    monkeypatch.setattr(sys.modules[__name__], "need_node_alone", gate)
    started: list[object] = []
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: started.append(args))
    try:
        with pytest.raises(Gate):
            test_the_script_that_keeps_a_folder_reads_the_mark_the_maker_wrote_and_refuses_it_after_one_edit_of_any_file_in_a_copy_of_the_root(folder, tmp_path)
    except pytest.skip.Exception:
        pytest.fail("the test of the reader was skipped for want of esbuild before it reached its gate on Node alone")
    assert started == []


def test_the_reader_test_asks_for_node_alone_and_not_for_esbuild(monkeypatch):
    """A machine that has Node and no esbuild (no ``npm ci`` yet) runs the test of the reader; one with no Node skips it, or fails it when Node is required."""
    monkeypatch.delenv("TRIOFORGE_REQUIRE_NODE", raising=False)
    monkeypatch.setattr(test_site_build, "node_ready", lambda: False)  # (esbuild is not there)
    monkeypatch.setattr(shutil, "which", lambda name, *args, **kwargs: "node" if name == "node" else None)
    try:
        need_node_alone()
    except pytest.skip.Exception:
        pytest.fail("a machine with Node and no esbuild skipped the test of the reader")
    monkeypatch.setattr(shutil, "which", lambda name, *args, **kwargs: None)
    with pytest.raises(pytest.skip.Exception):
        need_node_alone()
    monkeypatch.setenv("TRIOFORGE_REQUIRE_NODE", "1")
    with pytest.raises(pytest.fail.Exception):
        need_node_alone()
