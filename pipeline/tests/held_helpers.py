"""What the tests of the held list share: the live files they read, the patched client's zone table, and the ladder run in memory over the real catalog. This module holds no tests.

The catalog is the one in ``derived/``, the zone table the one of ``derived/client/``, the rules the ones of ``rules/``; the patched client's zone table is a copy in ``fixtures/held-zones/`` and the earlier one
is the frozen root's, so neither moves when the live files do. "Today" is the world of the frozen client table (the zones of the expansion not flagged) with the tags of the expansion read as out of era: the
tags are put into the lists in memory, so the answer does not depend on what the live era list says.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from trioforge.data import evidence as ev
from trioforge.data.jsonio import load_strict
from trioforge.precompute import grid

REPO = Path(__file__).resolve().parents[2]
PATCHED_TABLE = REPO / "fixtures" / "held-zones" / "zones.json"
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


@pytest.fixture(scope="module")
def catalog():
    return load_strict(REPO / "derived" / "catalog.json")["items"]


@pytest.fixture(scope="module")
def table():
    return load_strict(REPO / "derived" / "client" / "zones.json")["zones"]


@pytest.fixture(scope="module")
def held(table):
    return ev.load_held_lists(REPO / "rules" / "held.json", zone_ids=[zone["id"] for zone in table])


@pytest.fixture(scope="module")
def ladder(catalog, table):
    """What the ladder is made from, besides the items and the flags: the live alias table, the live hand lists, the quest table."""
    return {
        "aliases": ev.load_aliases(REPO / "rules" / "zone-aliases.json", zone_ids=[zone["id"] for zone in table]),
        "hand": load_strict(REPO / "rules" / "hand-lists.json"),
        "quests": ev.QuestTable.from_data(load_strict(REPO / "derived" / "quests.json"), "quests.json"),
    }


def hand_data_with(ladder, *, era_in=(), era_out=()) -> dict:
    """The live hand lists (as the file says them) with the tags of ``era_in`` read as in era and those of ``era_out`` as out of era, in memory."""
    data = copy.deepcopy(ladder["hand"])
    for tag in era_in:
        data["out_of_era_tags"] = [t for t in data["out_of_era_tags"] if ev.era_key(t) != ev.era_key(tag)]
        if all(ev.era_key(t) != ev.era_key(tag) for t in data["in_era_tags"]):
            data["in_era_tags"].append(tag)
    for tag in era_out:
        data["in_era_tags"] = [t for t in data["in_era_tags"] if ev.era_key(t) != ev.era_key(tag)]
        if all(ev.era_key(t) != ev.era_key(tag) for t in data["out_of_era_tags"]):
            data["out_of_era_tags"].append(tag)
    return data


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
