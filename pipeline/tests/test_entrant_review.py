"""``scripts/entrant_review.py``: the check that sees an item of the expansion that a wiki pull lets into the kits with the numbers of the old game.

The held list keeps an item out only while it has no open source, and the release check asks the same functions, so an item that is held by its zones alone and gains an old-world source (a vendor, a drop, a
quest record) with no era is offered, and nothing fails. The tool lists every offered item of a catalog that touches the expansion and is not in the baseline (``fixtures/held-zones/entrants-2026-11-24.json``,
the set on the catalog of the base world). The expansion is the tool's own constants (its 27 zone ids and its tags), and not the held list, which holds none of them since 2026-12-12. These tests run it on the catalog of the
base world (``held_helpers.py``: the committed catalog with the evidence that the held list of 2026-12-04 and the old era lists give it, which is the set that the baseline holds; the tool exits 0), on copies of that
catalog in which an entrant is planted (the evidence of the planted item is what the ladder gives it with the held zones counted as flagged, as the catalog of the day of a patch would have it), on the live rules (no zone and no
era held: the tool still sees the expansion), and on inputs that are missing or damaged (exit 2, one line).
"""

from __future__ import annotations

import copy
import dataclasses
import json
import subprocess
import sys
from pathlib import Path

import pytest
from held_helpers import (
    CHARDOK_ERAS,
    EPIC_ERAS,
    EXPANSION_ERAS,
    EXPANSION_ZONES,
    REPO,
    WEARABLE,
    base_derived,  # noqa: F401 (the fixtures)
    base_rules,  # noqa: F401
    catalog,  # noqa: F401
    held,  # noqa: F401
    hand_with,
    ladder,  # noqa: F401
    table,  # noqa: F401
)

from trioforge.data import evidence as ev
from trioforge.data.jsonio import load_strict

SCRIPTS = REPO / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import entrant_review as er  # noqa: E402

SCRIPT = SCRIPTS / "entrant_review.py"
BASELINE = REPO / "fixtures" / "held-zones" / "entrants-2026-11-24.json"
#: a zone of the old world that the client flags and the held list does not hold: a source here is open
OLD_ZONE = "Nagafen's Lair"
NEW_KEY = "w990000001"


# ---- the world and the planted copies -----------------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def world(catalog, base_rules, base_derived):  # noqa: F811
    """The context of the catalog build, as the tool makes it from the rules of the base world (the held list, the hand lists and the alias table of 2026-12-04, the quest table of the base): the zones of the expansion count as flagged (the day of the patch)."""
    return er.world_of(catalog, base_rules, base_derived)


#: the frozen rules and derived folders that ``run`` gives the tool unless a test names its own (set for the module by the fixture below)
BASE_WORLD: dict = {}


@pytest.fixture(autouse=True, scope="module")
def _the_tool_runs_in_the_base_world(base_rules, base_derived):  # noqa: F811
    BASE_WORLD.update(rules=base_rules, derived=base_derived)
    yield
    BASE_WORLD.clear()


def in_the_base_world(arguments) -> list[str]:
    """The arguments as given, with the frozen ``--rules`` and ``--derived`` of the base world added unless the test names its own."""
    given = [str(argument) for argument in arguments]
    for flag, key in (("--rules", "rules"), ("--derived", "derived")):
        if flag not in given:
            given += [flag, str(BASE_WORLD[key])]
    return given


@pytest.fixture(scope="module")
def committed(tmp_path_factory, catalog):  # noqa: F811
    """The catalog of the base world as a file (the committed catalog's document with the items that the ladder gives the evidence of the base): the set that the baseline holds is exactly what the tool finds in it."""
    return written(tmp_path_factory.mktemp("entrants"), catalog)


def codes(evidence) -> set[str]:
    return {reason["code"] for reason in evidence["reasons"]}


def held_zone_only(catalog, world) -> dict:  # noqa: F811
    """The first wearable that a held zone holds and nothing else lets in, in the catalog as it is today: no open source, no era tag, not offered."""
    found = [
        item
        for item in catalog
        if WEARABLE & set(item["slots"]) and not item["era_tags"] and item["evidence"]["level"] not in er.OFFERED and ev.held_by_zones(item, world.context)
    ]
    assert len(found) >= 50, len(found)  # (a world that has something to hold: 68 today)
    return copy.deepcopy(found[0])


def with_evidence(item: dict, world, **replace) -> dict:  # noqa: F811
    """``item`` with the evidence the ladder gives it in the context of the day of a patch (``replace`` changes the context, for the hand lists)."""
    item["evidence"] = ev.classify(item, dataclasses.replace(world.context, **replace))
    return item


def entrant(world, *, drops=(), sold_by=(), crafted=(), era_tags=(), key=NEW_KEY, **replace) -> dict:  # noqa: F811
    """A new item of the catalog (a copy of the shape of a real one) with the given sources and era tags, and the evidence that the ladder gives it."""
    item = {
        "key": key, "name": "Test Entrant Ring", "wiki": {"pageid": 990000001, "revid": 1, "title": "Test Entrant Ring"}, "slots": ["FINGER"], "classes": ["ALL"], "races": ["ALL"], "deity": None,
        "flags": [], "stats": {"STA": 5}, "sv": {}, "weight": 0.1, "size": "TINY", "item_type": None, "item_type_source": None, "weapon": None, "container_capacity": None, "instrument_mods": {},
        "effects": [], "required_level": 40, "recommended_level": 42,
        "sources": {"drops": [{"zone": zone, "npc": "a test creature"} for zone in drops], "sold_by": [{"zone": zone, "npc": "a test vendor"} for zone in sold_by], "quests": [], "crafted": list(crafted)},
        "categories": [], "era_tags": list(era_tags), "lucy_img_id": None, "tier_rule": "fixed0", "parse_warnings": [], "parse_warnings_overflow": 0,
    }  # fmt: skip
    return with_evidence(item, world, **replace)


def written(folder: Path, items, name: str = "catalog.json") -> Path:
    """A copy of the committed catalog's document with ``items`` for its items."""
    document = load_strict(REPO / "derived" / "catalog.json")
    document["items"] = list(items)
    path = folder / name
    path.write_text(json.dumps(document, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return path


def run(capsys, *arguments) -> tuple[int, str, str]:
    """The tool in this process: ``(exit status, standard output, standard error)``."""
    status = er.main(in_the_base_world(arguments))
    captured = capsys.readouterr()
    return status, captured.out, captured.err


def printed_keys(out: str) -> list[str]:
    """The keys of the items that the text output names: the first word of each head line (a head line is not indented and has the level in brackets after the name)."""
    return [line.split("  ")[0] for line in out.splitlines() if line and not line[0].isspace() and "  [" in line]


# ---- the committed catalog is the baseline --------------------------------------------------------------------------------------------------------------


def test_on_the_catalog_of_the_base_world_the_tool_finds_exactly_the_baseline_and_exits_0(capsys, catalog, world, committed):  # noqa: F811
    status, out, err = run(capsys, "--catalog", committed, "--baseline", BASELINE)
    assert (status, err) == (0, "") and "no item that touches the expansion is new" in out and printed_keys(out) == []
    document = load_strict(BASELINE)
    found = [er.baseline_form(entry) for entry in er.entrants(catalog, world)]
    assert [{key: value for key, value in entry.items() if key != "reason"} for entry in document["items"]] == found  # (an entry that is added later may carry a reason; the rest is the tool's)
    assert len(found) > 700 and sum(entry["wearable"] for entry in found) > 200  # (a set that has something in it: 790, of which 231 are wearables)


def test_the_baseline_says_what_it_is_and_counts_its_items_by_kind():
    document = load_strict(BASELINE)
    assert list(document) == ["note", "counts", "items"]
    assert document["note"].startswith("The offered items") and "entrant_review.py" in document["note"]
    items = document["items"]
    assert [entry["key"] for entry in items] == sorted(entry["key"] for entry in items) and len({entry["key"] for entry in items}) == len(items)
    kinds = [{part.split(":")[0] for part in entry["touches"]} for entry in items]
    assert all(entry["touches"] and entry["open_sources"] for entry in items)
    assert document["counts"] == {
        "items": len(items),
        "wearable": sum(1 for entry in items if entry["wearable"]),
        "not_wearable": sum(1 for entry in items if not entry["wearable"]),
        "touch_zone": sum("zone" in found for found in kinds),
        "touch_era": sum("era" in found for found in kinds),
        "touch_ingredient": sum("ingredient" in found for found in kinds),
    }


def test_every_item_of_the_baseline_is_an_offered_item_of_the_committed_catalog(catalog):  # noqa: F811
    by_key = {item["key"]: item for item in catalog}
    assert all(by_key[entry["key"]]["evidence"]["level"] in er.OFFERED and by_key[entry["key"]]["name"] == entry["name"] for entry in load_strict(BASELINE)["items"])


# ---- the expansion is the tool's own list, not the held list -------------------------------------------------------------------------------------------------


def test_the_constants_of_the_tool_are_the_zones_and_tags_that_the_held_list_of_the_expansion_held(held):
    """The 27 zone ids and the tags that the list of 2026-12-04 held, and the two tags of the class epics: the tool no longer learns them from the held list, so they are pinned to what that list held."""
    assert er.EXPANSION_ZONE_IDS == held.zone_ids == frozenset(EXPANSION_ZONES) and len(er.EXPANSION_ZONE_IDS) == 27
    assert {ev.era_key(tag) for tag in er.EXPANSION_ERAS} == held.eras == {ev.era_key(tag) for tag in EXPANSION_ERAS + CHARDOK_ERAS}
    assert tuple(er.EPIC_ERAS) == tuple(EPIC_ERAS)


def test_with_the_live_rules_that_hold_no_zone_and_no_era_the_tool_still_knows_the_expansion(capsys, tmp_path, catalog):  # noqa: F811
    """The live held list holds two keys and nothing else, and the live hand lists read the tags as in era: the world of the tool has the expansion's zones and tags all the same, and an offered item that
    has a place in a zone of the expansion, or a tag of it, is reported (the planted items are classified in that world, where they are at the level wiki)."""
    live = er.world_of(catalog, REPO / "rules", REPO / "derived")
    assert live.context.held.zone_ids == frozenset() and not live.context.held.eras
    assert live.zone_ids == er.EXPANSION_ZONE_IDS and live.eras == {ev.era_key(tag) for tag in (*er.EXPANSION_ERAS, *er.EPIC_ERAS)}
    assert live.context.flagged >= er.EXPANSION_ZONE_IDS
    in_a_zone = entrant(live, drops=["Karnor's Castle"], key="w990000005")
    with_a_tag = entrant(live, drops=[OLD_ZONE], era_tags=["Kunark Era"], key="w990000006")
    assert [in_a_zone["evidence"]["level"], with_a_tag["evidence"]["level"]] == ["wiki", "wiki"]
    status, out, err = run(capsys, "--catalog", written(tmp_path, [*catalog, in_a_zone, with_a_tag]), "--baseline", BASELINE, "--rules", REPO / "rules", "--derived", REPO / "derived")
    assert (status, err) == (1, "") and {"w990000005", "w990000006"} <= set(printed_keys(out))  # (the live files may name more than the two: it is the planted ones that must be named)
    assert "touches: zone: Karnor's Castle\n" in out and "touches: era: Kunark Era\n" in out


# ---- an entrant is reported -------------------------------------------------------------------------------------------------------------------------------


def test_a_held_zone_only_item_that_gains_an_old_world_vendor_with_no_era_is_reported(capsys, tmp_path, catalog, world):  # noqa: F811
    """The case the check is for: the item is held by its zones alone (no source of the old world, no era tag), the pull gives it a vendor in a zone that is open, and the ladder offers it."""
    item = held_zone_only(catalog, world)
    assert ev._zone_status(OLD_ZONE, world.context)[0] == "live" and ev.held_by_zones(item, world.context)
    item["sources"]["sold_by"].append({"zone": OLD_ZONE, "npc": "a test vendor"})
    with_evidence(item, world)
    assert item["evidence"]["level"] == "wiki" and "live-source:vendor" in codes(item["evidence"])  # (the planted copy is what a catalog of the day would hold)
    path = written(tmp_path, [item if other["key"] == item["key"] else other for other in catalog])
    status, out, err = run(capsys, "--catalog", path, "--baseline", BASELINE)
    assert (status, err) == (1, "")
    assert printed_keys(out) == [item["key"]] and item["name"] in out
    assert "live-source:vendor" in out and "touches: zone: " in out and "[wiki" in out
    assert "1 offered item(s) touch the expansion and are not in the baseline" in out


def test_the_tool_run_as_a_command_exits_0_on_the_catalog_of_the_base_world_and_1_on_a_planted_entrant(tmp_path, catalog, world, committed):  # noqa: F811
    item = held_zone_only(catalog, world)
    item["sources"]["sold_by"].append({"zone": OLD_ZONE, "npc": "a test vendor"})
    with_evidence(item, world)
    planted = written(tmp_path, [item if other["key"] == item["key"] else other for other in catalog])

    def command(path: Path) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), *in_the_base_world(["--catalog", path, "--baseline", BASELINE])], capture_output=True, text=True, encoding="utf-8", timeout=300, check=False)

    clean = command(committed)
    assert (clean.returncode, clean.stderr) == (0, "") and clean.stdout.count("\n") == 1
    found = command(planted)
    assert (found.returncode, found.stderr) == (1, "") and item["key"] in found.stdout and item["name"] in found.stdout


def test_a_new_key_with_a_drop_in_a_held_zone_and_an_open_source_is_reported(capsys, tmp_path, catalog, world, held):  # noqa: F811
    zone = held.zones[min(held.zones)]
    assert set(world.context.aliases[ev.zkey(zone)]) & held.zone_ids
    item = entrant(world, drops=[zone, OLD_ZONE])
    assert item["evidence"]["level"] == "wiki" and f"live-source:{OLD_ZONE}" in codes(item["evidence"])
    status, out, err = run(capsys, "--catalog", written(tmp_path, [*catalog, item]), "--baseline", BASELINE)
    assert (status, err) == (1, "") and printed_keys(out) == [NEW_KEY]
    assert f"touches: zone: {zone}" in out and f"live-source:{OLD_ZONE}" in out and "wearable" in out


def test_a_drop_in_a_held_zone_alone_stays_hidden_and_is_not_reported_whether_or_not_the_client_flags_the_zone(capsys, tmp_path, catalog, world, held):  # noqa: F811
    zone = held.zones[min(held.zones)]
    today = {"flagged": world.context.flagged - held.zone_ids}  # (the client of today does not flag the zone; the client of the patch does)
    for replace in ({}, today):
        item = entrant(world, drops=[zone], **replace)
        assert item["evidence"]["level"] == "hidden"
        status, out, err = run(capsys, "--catalog", written(tmp_path, [*catalog, item]), "--baseline", BASELINE)
        assert (status, err, printed_keys(out)) == (0, "", []), replace.keys()
    assert "held-until-real" in codes(entrant(world, drops=[zone])["evidence"])


def test_an_item_of_the_baseline_is_not_reported_and_the_same_item_is_when_it_is_not_in_the_baseline(capsys, tmp_path, catalog, committed):  # noqa: F811
    entry = next(entry for entry in load_strict(BASELINE)["items"] if entry["wearable"])
    document = load_strict(BASELINE)
    without = tmp_path / "without.json"
    without.write_text(json.dumps({**document, "items": [other for other in document["items"] if other["key"] != entry["key"]]}), encoding="utf-8")
    status, out, err = run(capsys, "--catalog", committed, "--baseline", BASELINE)
    assert (status, err, printed_keys(out)) == (0, "", [])
    status, out, err = run(capsys, "--catalog", committed, "--baseline", without)
    assert (status, err, printed_keys(out)) == (1, "", [entry["key"]])
    assert entry["name"] in out and entry["touches"][0] in out


def test_with_no_baseline_every_item_found_is_new(capsys, committed):
    status, out, err = run(capsys, "--catalog", committed)
    assert (status, err) == (1, "") and len(printed_keys(out)) == load_strict(BASELINE)["counts"]["items"]


def test_json_prints_the_new_items_in_the_form_of_the_baseline(capsys, tmp_path, catalog, world, held, committed):  # noqa: F811
    zone = held.zones[min(held.zones)]
    item = entrant(world, drops=[zone, OLD_ZONE])
    status, out, err = run(capsys, "--catalog", written(tmp_path, [*catalog, item]), "--baseline", BASELINE, "--json")
    assert (status, err) == (1, "")
    assert json.loads(out) == [{"key": NEW_KEY, "name": "Test Entrant Ring", "wearable": True, "touches": [f"zone: {zone}"], "open_sources": [f"live-source:{OLD_ZONE}"]}]
    status, out, _ = run(capsys, "--catalog", committed, "--baseline", BASELINE, "--json")
    assert (status, json.loads(out)) == (0, [])


def test_the_output_of_the_documented_command_is_a_baseline_that_the_next_review_reads(capsys, tmp_path, committed):
    """The command that makes a baseline, as CONTRIBUTING.md and the docstring give it: ``entrant_review.py --catalog <the release catalog> --json > <file>`` (it exits 1: it names items). The file is the list of
    the items, and ``read_baseline`` reads it, so the next review against it names nothing; a list whose entries have no key is refused as an object without items is."""
    command = subprocess.run([sys.executable, str(SCRIPT), *in_the_base_world(["--catalog", committed, "--json"])], capture_output=True, text=True, encoding="utf-8", timeout=300, check=False)
    assert (command.returncode, command.stderr) == (1, "")
    baseline = tmp_path / "entrants-release-day.json"
    baseline.write_text(command.stdout, encoding="utf-8")
    listed = json.loads(command.stdout)
    assert isinstance(listed, list) and len(listed) == load_strict(BASELINE)["counts"]["items"]
    assert er.read_baseline(baseline) == {entry["key"] for entry in listed}
    status, out, err = run(capsys, "--catalog", committed, "--baseline", baseline)
    assert (status, err, printed_keys(out)) == (0, "", []) and "no item that touches the expansion is new" in out
    object_form = tmp_path / "entrants-object.json"
    object_form.write_text(json.dumps({"note": "the same set", "items": listed}), encoding="utf-8")
    assert er.read_baseline(object_form) == er.read_baseline(baseline)
    keyless = tmp_path / "entrants-keyless.json"
    keyless.write_text(json.dumps([{"name": "no key"}]), encoding="utf-8")
    assert "the baseline is not a file" in refused(capsys, "--catalog", committed, "--baseline", keyless)


# ---- what else touches the expansion ------------------------------------------------------------------------------------------------------------------


def test_an_offered_item_with_an_era_tag_of_the_held_list_or_of_the_epics_is_reported(capsys, tmp_path, catalog, world, ladder):  # noqa: F811
    """Read as in era (the day the hand lists say so) a tag of the expansion lets an item with a source that is open in. Each of the three kinds of tag is named."""
    hand = hand_with(ladder, era_in=["Kunark Era", "Chardok Era", "Chardok Revamp Era", "Epics Era", "EpicQuests Era"])
    items = [
        entrant(world, drops=[OLD_ZONE], era_tags=[tag], key=f"w99000000{number}", hand=hand)
        for number, tag in enumerate(["KUNARK ERA", "Chardok Revamp Era", "Epics Era", "EpicQuests Era"], 2)
    ]
    assert [item["evidence"]["level"] for item in items] == ["wiki"] * 4
    status, out, err = run(capsys, "--catalog", written(tmp_path, [*catalog, *items]), "--baseline", BASELINE)
    assert (status, err) == (1, "") and printed_keys(out) == [item["key"] for item in items]
    for tag in ("Kunark Era", "Chardok Revamp Era", "Epics Era", "Epicquests Era"):
        assert f"touches: era: {tag}\n" in out, tag


def test_an_offered_item_made_from_an_ingredient_that_carries_such_a_tag_is_reported(capsys, tmp_path, catalog, world, ladder):  # noqa: F811
    ingredient = next(item for item in catalog if "Kunark Era" in item["era_tags"] and "Chardok" not in item["name"] and not item["name"].startswith("Test"))
    hand = hand_with(ladder, era_in=["Kunark Era", "Chardok Era"])
    item = entrant(world, crafted=[{"container": "Forge", "ingredients": [ingredient["name"], "A Rusty Nail"]}], hand=hand, out_of_era_names=frozenset())  # (the day the tag is read as in era, the ingredient is no longer out of era)
    assert item["evidence"]["level"] == "wiki" and "live-source:craft" in codes(item["evidence"])
    status, out, err = run(capsys, "--catalog", written(tmp_path, [*catalog, item]), "--baseline", BASELINE)
    assert (status, err) == (1, "") and printed_keys(out) == [NEW_KEY]
    assert f"touches: ingredient: {ingredient['name']} (Kunark Era)\n" in out


def test_an_offered_item_with_no_place_in_a_held_zone_no_such_era_and_no_such_ingredient_is_not_reported(capsys, tmp_path, catalog, world):  # noqa: F811
    item = entrant(world, drops=[OLD_ZONE], sold_by=[OLD_ZONE])
    assert item["evidence"]["level"] == "wiki"
    status, out, err = run(capsys, "--catalog", written(tmp_path, [*catalog, item]), "--baseline", BASELINE)
    assert (status, err, printed_keys(out)) == (0, "", [])


def test_a_hidden_or_disputed_item_is_not_reported_however_much_it_touches_the_expansion(capsys, tmp_path, catalog, world, held):  # noqa: F811
    zone = held.zones[min(held.zones)]
    disputed = entrant(world, drops=[OLD_ZONE], era_tags=["Kunark Era"], key="w990000002")
    assert disputed["evidence"]["level"] == "disputed"  # (the live hand lists read the tag as out of era)
    status, out, err = run(capsys, "--catalog", written(tmp_path, [*catalog, disputed, entrant(world, drops=[zone], era_tags=["Kunark Era"], key="w990000003")]), "--baseline", BASELINE)
    assert (status, err, printed_keys(out)) == (0, "", [])


# ---- an input that is missing or cannot be read: exit 2, one line --------------------------------------------------------------------------------------


def refused(capsys, *arguments) -> str:
    status, out, err = run(capsys, *arguments)
    assert (status, out) == (2, "") and err.startswith("entrant_review: ") and err.count("\n") == 1 and len(err) < 300, err
    return err


def test_a_missing_catalog_or_baseline_gives_exit_2_and_one_line(capsys, tmp_path):
    assert "the catalog is missing" in refused(capsys, "--catalog", tmp_path / "none.json")
    assert "the baseline is missing" in refused(capsys, "--catalog", REPO / "derived" / "catalog.json", "--baseline", tmp_path / "none.json")


def test_a_catalog_or_baseline_that_cannot_be_read_gives_exit_2(capsys, tmp_path):
    broken = tmp_path / "broken.json"
    broken.write_text('{"items": [', encoding="utf-8")
    assert "the catalog cannot be read" in refused(capsys, "--catalog", broken)
    broken.write_text('{"items": {}}', encoding="utf-8")
    assert "no list of items" in refused(capsys, "--catalog", broken)
    broken.write_text('{"items": [', encoding="utf-8")
    assert "the baseline cannot be read" in refused(capsys, "--catalog", REPO / "derived" / "catalog.json", "--baseline", broken)
    broken.write_text('{"items": [{"name": "no key"}]}', encoding="utf-8")
    assert "the baseline is not a file" in refused(capsys, "--catalog", REPO / "derived" / "catalog.json", "--baseline", broken)
    broken.write_text('{"items": [{"key": "w1"}, {"key": "w1"}]}', encoding="utf-8")
    assert "lists a key twice" in refused(capsys, "--catalog", REPO / "derived" / "catalog.json", "--baseline", broken)


def test_a_missing_rules_or_derived_file_gives_exit_2(capsys, tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    catalog_path = REPO / "derived" / "catalog.json"
    assert "rules/held.json is missing" in refused(capsys, "--catalog", catalog_path, "--rules", empty)
    assert "derived/quests.json is missing" in refused(capsys, "--catalog", catalog_path, "--derived", empty)
    only_quests = tmp_path / "derived"
    (only_quests / "client").mkdir(parents=True)
    (only_quests / "quests.json").write_text((REPO / "derived" / "quests.json").read_text(encoding="utf-8"), encoding="utf-8")
    assert "the rules or the client's files cannot be read" in refused(capsys, "--catalog", catalog_path, "--derived", only_quests)


def test_an_item_the_ladder_cannot_read_or_that_has_no_evidence_level_gives_exit_2_naming_it(capsys, tmp_path, catalog, world):  # noqa: F811
    item = entrant(world, drops=[OLD_ZONE])
    unreadable = {**item, "sources": {**item["sources"], "drops": "Nagafen's Lair"}}  # (text where a list is due: the readers of the ladder would skip it without a word)
    assert f"{NEW_KEY} has drops that are not a list" in refused(capsys, "--catalog", written(tmp_path, [*catalog, unreadable]))
    no_level = {key: value for key, value in item.items() if key != "evidence"}
    assert f"{NEW_KEY} has no evidence level" in refused(capsys, "--catalog", written(tmp_path, [*catalog, no_level]))


def test_a_failure_that_nothing_names_is_exit_2_and_never_the_exit_1_of_a_crash(capsys, tmp_path, monkeypatch):
    def boom(*_):
        raise RuntimeError("the world could not be made")

    monkeypatch.setattr(er, "world_of", boom)
    small = tmp_path / "small.json"
    small.write_text('{"items": []}', encoding="utf-8")
    assert "failed before it could answer (RuntimeError): the world could not be made" in refused(capsys, "--catalog", small)


def test_contributing_tells_the_maintainer_to_run_the_tool_before_the_compute_and_what_to_do_with_what_it_names():
    text = " ".join((REPO / "CONTRIBUTING.md").read_text(encoding="utf-8").split())
    assert "On patch day, before the compute starts" in text
    paragraph = text[text.index("On patch day, before the compute starts") :].split(" - **")[0]
    assert "scripts/entrant_review.py --catalog" in paragraph and "the newest file of fixtures/held-zones/entrants-*.json" in paragraph and BASELINE.is_file()  # (the baseline is named by the pattern: the file of a release day replaces the earlier one)
    assert "--json > fixtures/held-zones/entrants-<release day>.json" in paragraph  # (the command that makes it: the test above reads its output back)
    assert "held by key in `rules/held.json`, with a note" in paragraph and "added to the baseline with a `reason`" in paragraph
    assert "changes the content hash of the catalog" in paragraph and "before the first chunk is computed" in paragraph
