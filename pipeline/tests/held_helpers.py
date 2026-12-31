"""What the tests of the held list share: the files they read, the patched client's zone table, and the ladder run in memory over the real catalog. This module holds no tests.

These tests are about the MECHANISM of the held list, on the real data of the first expansion: the 27 zones and the 69 keys that the list held from 2026-12-04 to 2026-12-11. The live ``rules/held.json`` no longer holds
them (it holds the keys that stay held, and the mechanism for the next expansion), so the world of the mechanism tests is **frozen**, in ``fixtures/held-zones/``, and none of its files is a live one: the held list
(``held-2026-12-04.json``), the hand lists with the tags of the expansion out of era (``hand-lists-2026-10-14.json``), the alias table (``zone-aliases-2026-12-04.json``), the quest table (``quests-2026-10-11.json``) and
the items of the catalog of 2026-12-09 as far as these tests read them, with the evidence that catalog recorded (``catalog-items-2026-12-09.json``: the fields of an item that the ladder, the pools and the tests read, the
evidence as ``[level, indexes into reasons]``). A catalog, a quest table, an alias table or the hand lists made again on the day of a release do not move these tests; only the client's zone table is still the live one (the
patched table is a copy in ``fixtures/held-zones/`` and the earlier one is the frozen root's). ``test_held_frozen.py`` pins each frozen file by its SHA-256. The fixtures ``held``, ``ladder`` and ``catalog`` are that world;
``base_rules`` and ``base_derived`` are folders laid out like the checkout's ``rules/`` and ``derived/`` with the frozen files, for what is read from folders (``release.held_items``, ``entrant_review``); ``live_catalog`` is
the committed catalog as it is, for a test that states a fact about the live files. "Today" is the world of the frozen client table (the zones of the expansion not flagged) with the tags of the expansion read as out of
era, as the frozen hand lists read them.
"""

from __future__ import annotations

import copy
import functools
import json
import shutil
from pathlib import Path

import pytest

from trioforge.data import evidence as ev
from trioforge.data.jsonio import load_strict
from trioforge.precompute import grid

REPO = Path(__file__).resolve().parents[2]
PATCHED_TABLE = REPO / "fixtures" / "held-zones" / "zones.json"
#: the held list as it was from 2026-12-04 to 2026-12-11 (a copy of ``rules/held.json`` of that day): the 27 zones, the 3 era tags and the 69 keys that the tests of the mechanism are about
HELD_AT_THE_BASE = REPO / "fixtures" / "held-zones" / "held-2026-12-04.json"
#: the other frozen inputs of the world of the mechanism tests (see the top of this module)
HAND_AT_THE_BASE = REPO / "fixtures" / "held-zones" / "hand-lists-2026-10-14.json"
ALIASES_AT_THE_BASE = REPO / "fixtures" / "held-zones" / "zone-aliases-2026-12-04.json"
QUESTS_AT_THE_BASE = REPO / "fixtures" / "held-zones" / "quests-2026-10-11.json"
CATALOG_AT_THE_BASE = REPO / "fixtures" / "held-zones" / "catalog-items-2026-12-09.json"
#: the 27 rows of Resources/ZoneNames.txt that the client of 2026-12-01 flags and the client of 2026-11-17 did not
EXPANSION_ZONES = [78, 79, *range(81, 98), *range(102, 110)]
#: the tags of the expansion's items: its own, and the two that its class epics carry
EXPANSION_ERAS = ["Kunark Era"]
EPIC_ERAS = ["Epics Era", "EpicQuests Era"]
#: the two tags of the Chardok revamp, which let in a quest of Stonebrunt and a few drops that the first two sets do not
CHARDOK_ERAS = ["Chardok Era", "Chardok Revamp Era"]
WEARABLE = {
    "HEAD", "FACE", "EAR", "NECK", "SHOULDERS", "ARMS", "BACK", "WRIST", "HANDS", "FINGER", "CHEST", "LEGS", "FEET", "WAIST", "RANGE", "AMMO", "PRIMARY", "SECONDARY",
}  # fmt: skip


def flagged_of(path: Path) -> frozenset[int]:
    return frozenset(zone["id"] for zone in load_strict(path)["zones"] if zone["flagged"])


def zones_open_by_the_hand_lists(zone_ids) -> frozenset[int]:
    """The ids of ``zone_ids`` (the held zones) that the LIVE hand lists say exist although the client does not flag them: the zones that the live table lost the flag of and the game still has (Veeshan's Peak since the client of
    2026-12-14: its row reads 0 and 0). The ladder reads such a zone as live, whichever way it learns it, so the tests of the mechanism, which are about the table of the patch (the 27 flagged), read the live table with these
    put back."""
    return frozenset(ev.load_hand_lists(REPO / "rules" / "hand-lists.json").exists_unflagged_ids & frozenset(zone_ids))


def table_with_the_open_zones_flagged(rows, zone_ids) -> list[dict]:
    """The rows of a zone table with the flag of the zones of ``zone_ids`` that the live hand lists say exist put back (see :func:`zones_open_by_the_hand_lists`); the rows are copies."""
    open_ids = zones_open_by_the_hand_lists(zone_ids)
    return [{**row, "flagged": True} if row["id"] in open_ids else dict(row) for row in rows]


def hand_data_of(data, *, era_in=(), era_out=()) -> dict:
    """The hand lists ``data`` (as a file says them) with the tags of ``era_in`` read as in era and those of ``era_out`` as out of era, in memory."""
    data = copy.deepcopy(data)
    for tag in era_in:
        data["out_of_era_tags"] = [t for t in data["out_of_era_tags"] if ev.era_key(t) != ev.era_key(tag)]
        if all(ev.era_key(t) != ev.era_key(tag) for t in data["in_era_tags"]):
            data["in_era_tags"].append(tag)
    for tag in era_out:
        data["in_era_tags"] = [t for t in data["in_era_tags"] if ev.era_key(t) != ev.era_key(tag)]
        if all(ev.era_key(t) != ev.era_key(tag) for t in data["out_of_era_tags"]):
            data["out_of_era_tags"].append(tag)
    return data


def hand_data_at_the_base() -> dict:
    """The hand lists of the base (the frozen file): the five tags of the expansion are out of era in it."""
    return load_strict(HAND_AT_THE_BASE)


def rules_at_the_base(folder: Path) -> Path:
    """A rules folder at ``folder`` (which must not exist) with the three files that the held list is read with, all frozen: the held list, the hand lists and the alias table of the base."""
    folder.mkdir(parents=True)
    shutil.copyfile(HELD_AT_THE_BASE, folder / "held.json")
    shutil.copyfile(HAND_AT_THE_BASE, folder / "hand-lists.json")
    shutil.copyfile(ALIASES_AT_THE_BASE, folder / "zone-aliases.json")
    return folder


def derived_at_the_base(folder: Path) -> Path:
    """A derived folder at ``folder`` (which must not exist): the frozen quest table and the live client's tables (``client/``)."""
    folder.mkdir(parents=True)
    shutil.copyfile(QUESTS_AT_THE_BASE, folder / "quests.json")
    shutil.copytree(REPO / "derived" / "client", folder / "client")
    return folder


@functools.lru_cache(maxsize=1)
def _catalog_at_the_base() -> list:
    """The items of the frozen catalog fixture (``catalog-items-2026-12-09.json``), the evidence expanded to what the catalog records: ``{"level", "reasons": [{"code", "seal", "text"}]}``. Cached for the whole run."""
    document = load_strict(CATALOG_AT_THE_BASE)
    reasons = [{"code": code, "seal": seal, "text": text} for code, seal, text in document["reasons"]]
    items = []
    for item in document["items"]:
        level, indexes = item["evidence"]
        items.append(
            {
                **item,
                "evidence": {"level": level, "reasons": [dict(reasons[index]) for index in indexes]},
                "parse_warnings": [{"code": code, "field": field} for code, field in item["parse_warnings"]],
            }
        )
    return items


@pytest.fixture(scope="module")
def catalog():
    """The items of the frozen catalog of 2026-12-09 (see the top of this module), with the evidence it recorded."""
    return list(_catalog_at_the_base())


@pytest.fixture(scope="module")
def live_catalog():
    """The items of the committed catalog as they are, with the evidence that it records."""
    return load_strict(REPO / "derived" / "catalog.json")["items"]


@pytest.fixture(scope="module")
def table():
    return load_strict(REPO / "derived" / "client" / "zones.json")["zones"]


@pytest.fixture(scope="module")
def held(table):
    """The held list of the base: the committed copy of ``rules/held.json`` of 2026-12-04 (27 zones, 3 eras, 69 keys)."""
    return ev.load_held_lists(HELD_AT_THE_BASE, zone_ids=[zone["id"] for zone in table])


@pytest.fixture(scope="module")
def base_rules(tmp_path_factory):
    """A rules folder with the held list, the hand lists and the alias table of the base (:func:`rules_at_the_base`), for what is read from a folder of rules."""
    return rules_at_the_base(tmp_path_factory.mktemp("base-rules") / "rules")


@pytest.fixture(scope="module")
def base_derived(tmp_path_factory):
    """A derived folder with the quest table of the base and the live client tables (:func:`derived_at_the_base`), for what is read from a folder of derived files."""
    return derived_at_the_base(tmp_path_factory.mktemp("base-derived") / "derived")


@pytest.fixture(scope="module")
def ladder(catalog, table):
    """What the ladder is made from, besides the items and the flags: the alias table, the hand lists and the quest table of the base (frozen)."""
    return {
        "aliases": ev.load_aliases(ALIASES_AT_THE_BASE, zone_ids=[zone["id"] for zone in table]),
        "hand": hand_data_at_the_base(),
        "quests": ev.QuestTable.from_data(load_strict(QUESTS_AT_THE_BASE), "quests.json"),
    }


def hand_data_with(ladder, *, era_in=(), era_out=()) -> dict:
    """The hand lists of the base (as the file says them) with the tags of ``era_in`` read as in era and those of ``era_out`` as out of era, in memory."""
    return hand_data_of(ladder["hand"], era_in=era_in, era_out=era_out)


def hand_with(ladder, *, era_in=(), era_out=()):
    """The live hand lists with the tags of ``era_in`` read as in era and those of ``era_out`` as out of era, in memory."""
    return ev.HandLists.from_data(hand_data_with(ladder, era_in=era_in, era_out=era_out), "this test")


def context_of(catalog, ladder, *, flagged, hand, held, **more):
    """The context the catalog build gives the ladder (:func:`trioforge.data.evidence.context_for`), with ``more``: ``community_keys``, ``seen_keys`` or ``catalog_keys_allowed``."""
    return ev.context_for(catalog, flagged=flagged, aliases=ladder["aliases"], hand=hand, quests=ladder["quests"], held=held, **more)


def classified(catalog, ladder, *, flagged, hand, held, **more):
    """``{key: evidence}`` of every item of the catalog under the given zone flags, hand lists and held list (the ladder as the catalog build runs it, in memory: the context is made by the function the build uses)."""
    context = context_of(catalog, ladder, flagged=flagged, hand=hand, held=held, **more)
    return {item["key"]: ev.classify(item, context) for item in catalog}


def levels(results) -> dict[str, str]:
    return {key: evidence["level"] for key, evidence in results.items()}


def same_but_the_held_reason(results, other) -> bool:
    """Every item has the same level and the same reasons in both, but that an item that its zones hold in ``results`` (the client flags a held zone there) says ``held-until-real`` and says nothing
    of its closed zones (``zone-unreleased``, ``zones-not-in-eql``) where ``other`` (the client does not flag it) said what it said."""
    closed = {"zones-not-in-eql", "zone-unreleased"}
    for key, evidence in results.items():
        codes, other_codes = {r["code"] for r in evidence["reasons"]}, {r["code"] for r in other[key]["reasons"]}
        if "held-until-real" in codes and "held-until-real" not in other_codes:
            codes, other_codes = codes - closed - {"held-until-real"}, other_codes - closed
        if evidence["level"] != other[key]["level"] or codes != other_codes:
            return False
    return True


def wiki_wearables(catalog, results) -> set[str]:
    return {item["key"] for item in catalog if results[item["key"]]["level"] in ("strict", "wiki") and WEARABLE & set(item["slots"])}


def default_pool(catalog, results) -> set[str]:
    """The items of the default kits, as the production selection gives them (``trioforge.precompute.grid.select_items`` and ``pool_dicts`` at the wiki level), with the evidence of ``results`` in
    place of the catalog's and no class filter (every item is open to every class, so the one filter that is left out is the trio's): wiki or strict, wearable, not a note against best-in-slot, no deity."""
    items = [{**item, "evidence": results[item["key"]], "classes": ["ALL"]} for item in catalog]
    return {item["key"] for item in grid.pool_dicts(grid.select_items(items, ("PAL", "MNK", "BER")), "wiki")}


def has_a_zone_source_today(results, key) -> bool:
    """A live source that is a place (a drop, a vendor, foraging, a quest giver in a zone), in the world of today: the item has a source that is open while its era tag is not, which is the design."""
    return any(reason["code"].startswith("live-source:") and reason["code"] != "live-source:craft" for reason in results[key]["reasons"])


def place_context(catalog, ladder):
    """A context to ask the ladder where an item has places (:func:`trioforge.data.evidence._place_names`): the live aliases, hand lists and quest table, and the names the items alone can say. The zone flags and the held list
    are not read when the names of the places are listed, so none is given."""
    return context_of(catalog, ladder, flagged=frozenset(), hand=ev.HandLists.from_data(ladder["hand"], "this test"), held=ev.HeldLists())


def place_zones(item, context) -> list[str]:
    """The zone names of every place the ladder reads for an item (``evidence._place_names``): its drops, its foraging, its vendors, the zone of the giver of each quest that it finds for the item, and
    the zones that the item's quest links name. A note about the places of an item is held to what the ladder sees."""
    return sorted(ev._place_names(item, context))


def held_places(item, context, held) -> list[str]:
    """The zone names among the item's places (:func:`place_zones`) that reach a zone of the held list (whether or not the client flags it)."""
    return [name for name in place_zones(item, context) if set(context.aliases.get(ev.zkey(name), ())) & held.zone_ids]


def open_source(results, key) -> str | None:
    """The first live source the ladder found for the item (the code of the reason: ``live-source:Nagafen's Lair``), or None."""
    return next((reason["code"] for reason in results[key]["reasons"] if reason["code"].startswith("live-source:")), None)


def is_a_place_source(code: str | None) -> bool:
    """A live source that is a place of the item itself (a drop, a vendor, foraging), and not a quest record or a recipe: the quest records are what the test of the items that only a record lets in
    looks for, so a record is not counted here (its giver's zone is a place of the item for :func:`held_places`)."""
    return bool(code) and code.startswith("live-source:") and code not in ("live-source:quest", "live-source:craft")
