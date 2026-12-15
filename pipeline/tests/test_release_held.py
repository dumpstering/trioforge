"""The release check of the held list: no kit of a release holds an item that the held list keeps out of every kit.

``release.held_items`` reads the held list of the checkout (``rules/held.json``) and the catalog the release is built from, and names the items an item's sources or its own key hold; ``release.check_no_held_item``
reads every kit of the four shards of every trio and refuses the release naming the item and the first kit that has it. The shards of these tests are the invented ones of the site fixture; the build test is the tiny real
world of ``test_release_build.py``. The red twin of each check is a copy that an edit has made a fault of: the same check, on the same files, passes before the edit and refuses after it.
"""

from __future__ import annotations

import copy
import json
import re
import shutil
from pathlib import Path

import frozen
import pytest
from held_helpers import (
    CHARDOK_ERAS,
    EPIC_ERAS,
    EXPANSION_ERAS,
    PATCHED_TABLE,
    REPO,
    WEARABLE,
    base_derived,  # noqa: F401 (the fixtures)
    base_rules,  # noqa: F401
    catalog,  # noqa: F401
    classified,
    context_of,
    flagged_of,
    hand_data_at_the_base,
    hand_data_with,
    hand_with,
    held,  # noqa: F401
    ladder,  # noqa: F401
    live_catalog,  # noqa: F401
    rules_at_the_base,
    table,  # noqa: F401
    wiki_wearables,
)
from release_helpers import SLUG, ItemTable, ShardFile, edit, load, save
from test_release_build import TRIOS, build, clone, nothing_left, world  # noqa: F401 (world is a fixture)
from test_release_checks import results_copy

from trioforge.data import evidence
from trioforge.data import evidence as ev
from trioforge.data.catalog import HELD_HASH_OF, held_content_sha256
from trioforge.data.jsonio import load_strict
from trioforge.effects import files as effects_files
from trioforge.precompute import assemble, release, shards
from trioforge.precompute.assemble import ReleaseRefused
from trioforge.sources import eqlegendstools

SOURCE = [{"kind": "public-text", "ref": "a note of the developers"}]
ENTRY = {"key": "w90", "name": "Held Ring", "note": "kept out by its key", "seal": "model", "source": SOURCE, "date": "2026-12-04"}
ALIASES = {"version": "2026-10-14", "seal": "model", "sources": [{"kind": "client-file", "ref": "Resources/ZoneNames.txt"}], "notes": ["invented zones"], "aliases": {"blarg marsh": [7], "zorblax hollow": [1], "mixed keep": [7, 9], "quuxen heights": [8], "blarg hideout": [7]}}


HASH = "0" * 64
#: the rows of the client's zone table of the synthetic checkouts: Zorblax Hollow (1) is flagged, Blarg Marsh (7) and Quuxen Heights (8) are not yet
ZONE_ROWS = [{"id": 1, "name": "Zorblax Hollow", "flagged": True}, {"id": 7, "name": "Blarg Marsh", "flagged": False}, {"id": 8, "name": "Quuxen Heights", "flagged": False}, {"id": 9, "name": "Quuxen Wood", "flagged": False}]
QUEST = {"title": "Inert Tests", "wiki_title": None, "giver": "Old Zorb", "zone": "Zorblax Hollow", "era": "Classic Era", "rewards": [], "wants": []}  # (a quest that no item of these tests has)
ONE_QUEST = {"provenance": {"inputs": [{"file": "x", "sha256": HASH, "date": "2026-10-11"}]}, "quests": [QUEST]}
NO_QUESTS = {"provenance": {"inputs": [{"file": "x", "sha256": HASH, "date": "2026-10-11"}]}, "quests": []}


def client_folder(derived: Path, rows=ZONE_ROWS) -> None:
    """A client extract that ``catalog.check_client`` takes: the manifest, and the zone table that records the game file it was read from."""
    folder = derived / "client"
    folder.mkdir(parents=True, exist_ok=True)
    record = {"file": "Resources/ZoneNames.txt", "sha256": HASH, "date": "2026-11-09"}
    (folder / "manifest.json").write_text(json.dumps({"generated": "2026-11-24", "inputs": [record], "outputs": [{"file": "zones.json", "inputs": [record["file"]], "generated": "2026-11-24"}]}), encoding="utf-8")
    (folder / "zones.json").write_text(json.dumps({"provenance": {"inputs": [record]}, "zones": list(rows)}), encoding="utf-8")


def rules_folder(tmp_path: Path, *, zones=({"id": 7, "name": "Blarg Marsh"},), items=(ENTRY,), eras=(), aliases=True, hand=True, quests=True, client=True) -> Path:
    """The rules, the quest table and the client's zone table of a synthetic checkout (``tmp_path/rules`` and ``tmp_path/derived``); a file that a test leaves out is not written."""
    folder = tmp_path / "rules"
    folder.mkdir(exist_ok=True)
    (folder / "held.json").write_text(json.dumps({"version": "2026-12-04", "zones": list(zones), "items": list(items), "eras": list(eras)}), encoding="utf-8")
    if aliases:
        (folder / "zone-aliases.json").write_text(json.dumps(ALIASES), encoding="utf-8")
    if hand:
        (folder / "hand-lists.json").write_text(json.dumps(hand_data_at_the_base()), encoding="utf-8")  # (the live lists with the tags of the expansion out of era: these worlds were made with them)
    derived = tmp_path / "derived"
    derived.mkdir(exist_ok=True)
    if quests and not (derived / "quests.json").exists():
        (derived / "quests.json").write_text(json.dumps(ONE_QUEST), encoding="utf-8")
    if client:
        client_folder(derived)
    return folder


def item(key: str, *zones: str, crafted: bool | str = False, sold_in: tuple[str, ...] = (), foraged_in: tuple[str, ...] = (), era_tags: tuple[str, ...] = ()) -> dict:
    """An item of the invented catalog: it drops in ``zones``, is sold by a vendor in each zone of ``sold_in``, is foraged in each zone of ``foraged_in``, is made in a container if ``crafted`` (the name of
    the container if it is text, else the forge, which is no cultural container), and carries ``era_tags``."""
    sold_by = [{"zone": zone, "npc": "A Merchant"} for zone in sold_in]
    container = crafted if isinstance(crafted, str) else "Forge"
    return {
        "key": key,
        "name": f"Item {key}",
        "era_tags": list(era_tags),
        "sources": {
            "drops": [{"zone": zone, "npcs": []} for zone in zones],
            "sold_by": sold_by,
            "foraged": [{"zone": zone} for zone in foraged_in],
            "quests": [],
            "crafted": [{"container": container, "ingredients": []}] if crafted else [],
        },
    }


def at(level: str, entry: dict) -> dict:
    """An item of a catalog at an evidence level (the shape of the public catalog's evidence)."""
    return {**entry, "evidence": {"level": level, "reasons": []}}


# ---- which items are held ------------------------------------------------------------------------------------------------------------------------


def test_the_items_a_release_keeps_out_are_those_whose_every_source_is_a_held_zone_and_those_on_the_list(tmp_path):
    document = {"items": [item("w1", "Blarg Marsh"), item("w2", "Zorblax Hollow"), item("w3", "Blarg Marsh", "Zorblax Hollow"), item("w4", "Blarg Marsh", crafted=True), item("w5"), item("w90", "Zorblax Hollow")]}  # (w90 is in the catalog: a held key that is not is refused)
    found = release.held_items(rules_folder(tmp_path), tmp_path / "derived", document)
    assert found == {"w1": "held by its zones (Blarg Marsh)", "w90": "on the held list of items"}


def test_an_item_that_only_a_vendor_of_a_held_zone_sells_is_held_and_one_that_a_vendor_of_an_open_zone_sells_too_is_not(tmp_path):
    items = [item("w1", sold_in=("Blarg Marsh",)), item("w2", sold_in=("Blarg Marsh", "Zorblax Hollow")), item("w3", sold_in=("Zorblax Hollow",)), item("w4", "Blarg Marsh", sold_in=("Blarg Marsh",))]
    assert release.held_items(rules_folder(tmp_path, items=()), tmp_path / "derived", {"items": items}) == {"w1": "held by its zones (Blarg Marsh)", "w4": "held by its zones (Blarg Marsh)"}


def test_an_item_that_is_foraged_only_in_a_held_zone_is_held_and_one_that_is_foraged_in_an_open_zone_too_is_not(tmp_path):
    items = [
        item("w1", foraged_in=("Blarg Marsh",)),  # (foraged only in the held zone)
        item("w2", foraged_in=("Zorblax Hollow",)),  # (foraged in an open zone)
        item("w3", foraged_in=("Blarg Marsh", "Zorblax Hollow")),  # (one open place)
        item("w4", "Zorblax Hollow", foraged_in=("Blarg Marsh",)),  # (a drop in an open zone and foraging in the held one)
        item("w5", foraged_in=("Nowhere",)),  # (a name no alias knows: no place in a held zone)
    ]
    assert release.held_items(rules_folder(tmp_path, items=()), tmp_path / "derived", {"items": items}) == {"w1": "held by its zones (Blarg Marsh)"}


def test_a_recipe_in_a_cultural_container_opens_nothing_and_one_in_another_container_opens_the_item(tmp_path):
    """The hand lists name the cultural containers, in which a recipe is no open source. An item that has a place in a held zone and a recipe is held when the recipe is cultural, and not when it is open."""
    items = [
        item("w1", "Blarg Marsh", crafted="Oggok Forge"),  # (a cultural container: no open source)
        item("w2", "Blarg Marsh", crafted=True),  # (the forge, which is no cultural container: an open source)
        item("w3", crafted="Oggok Forge"),  # (a cultural recipe and no place in a held zone: nothing to hold it by)
        item("w4", "Blarg Marsh", crafted="Teir`Dal Forge"),  # (another cultural container, as the hand lists spell it)
    ]
    assert release.held_items(rules_folder(tmp_path, items=()), tmp_path / "derived", {"items": items}) == {"w1": "held by its zones (Blarg Marsh)", "w4": "held by its zones (Blarg Marsh)"}


def test_the_zone_of_a_quest_the_table_places_there_is_read_from_the_quest_table_of_the_checkout(tmp_path):
    derived = tmp_path / "derived"
    derived.mkdir()
    quests = [{"title": "Blarg Tests", "wiki_title": None, "giver": "Old Zorb", "zone": "Blarg Marsh", "era": "Classic Era", "rewards": [], "wants": []}]
    (derived / "quests.json").write_text(json.dumps({"provenance": {"inputs": [{"file": "x", "sha256": "0" * 64, "date": "2026-10-11"}]}, "quests": quests}), encoding="utf-8")
    quest_item = item("w6")
    quest_item["sources"]["quests"] = ["Blarg Tests"]
    assert release.held_items(rules_folder(tmp_path, items=()), derived, {"items": [quest_item]}) == {"w6": "held by its zones (Blarg Marsh)"}


def hand_with_an_exists_entry(folder: Path) -> None:
    """The live hand lists with an entry that says the zone 7 exists although the client does not flag it."""
    lists = json.loads((folder / "hand-lists.json").read_text(encoding="utf-8"))
    lists["exists_unflagged_zones"].append({"names": ["Blarg Hideout"], "ids": [7], "seal": "developer", "source": SOURCE, "date": "2026-09-17"})
    (folder / "hand-lists.json").write_text(json.dumps(lists), encoding="utf-8")


def test_a_source_the_check_cannot_place_opens_nothing_so_the_item_is_held_by_the_one_it_can(tmp_path):
    """A name with no alias, a quest the table lacks, a quest with no zone, a quest in a zone that the client does not flag, a cultural container: none is an open source."""
    derived = tmp_path / "derived"
    derived.mkdir()
    quests = [
        {"title": "Quuxen Tests", "wiki_title": None, "giver": "Old Zorb", "zone": "Quuxen Heights", "era": "Classic Era", "rewards": [], "wants": []},
        {"title": "Zone-less Tests", "wiki_title": None, "giver": "Old Zorb", "zone": None, "era": "Classic Era", "rewards": [], "wants": []},
    ]
    (derived / "quests.json").write_text(json.dumps({"provenance": {"inputs": [{"file": "x", "sha256": HASH, "date": "2026-10-11"}]}, "quests": quests}), encoding="utf-8")
    items = [item("w1", "Blarg Marsh", "these comments"), item("w2", "Blarg Marsh"), item("w3", "Blarg Marsh"), item("w4", "Blarg Marsh"), item("w5", "Mixed Keep"), item("w6", "Blarg Marsh", "Zorblax Hollow")]
    items[1]["sources"]["quests"] = ["Unplaced Tests"]
    items[2]["sources"]["quests"] = ["Quuxen Tests"]
    items[3]["sources"]["quests"] = ["Zone-less Tests"]
    found = release.held_items(rules_folder(tmp_path, items=()), derived, {"items": items})
    assert found == {key: f"held by its zones ({zone})" for key, zone in (("w1", "Blarg Marsh"), ("w2", "Blarg Marsh"), ("w3", "Blarg Marsh"), ("w4", "Blarg Marsh"), ("w5", "Mixed Keep"))}  # (w6 has an open zone)


def test_a_held_zone_is_never_open_here_whether_the_client_flags_it_or_the_exists_list_names_it(tmp_path):
    document = {"items": [item("w1", "Blarg Marsh"), item("w2", "Blarg Hideout"), item("w3", "Zorblax Hollow")]}
    folder = rules_folder(tmp_path, items=())
    assert set(release.held_items(folder, tmp_path / "derived", document)) == {"w1", "w2"}  # (the client does not flag 7: the state before the patch)
    client_folder(tmp_path / "derived", [{**row, "flagged": True} for row in ZONE_ROWS])
    assert set(release.held_items(folder, tmp_path / "derived", document)) == {"w1", "w2"}  # (the client flags it: the state after)
    hand_with_an_exists_entry(folder)
    assert set(release.held_items(folder, tmp_path / "derived", document)) == {"w1", "w2"}  # (the exists list names it, by its id and by a name: neither opens it)


def test_an_item_with_a_tag_of_the_list_and_no_open_source_is_held_by_its_era_and_one_with_an_open_source_is_not(tmp_path):
    """The era hold is the ladder's (``evidence.held_by_era``), read from the sources and the tags of the catalog: a cultural container opens nothing, a drop in a held zone opens nothing, a drop, a vendor, foraging
    or a quest in an open zone or a recipe in a container that is not cultural does. The tag is read as the era lists read it, so another spelling of it holds as well."""
    blarg = ("Blarg Era",)
    quest_item = item("w11", era_tags=blarg)
    quest_item["sources"]["quests"] = ["Inert Tests"]  # (the quest of the invented table: given in Zorblax Hollow, which is open)
    items = [
        item("w1", era_tags=blarg),  # (no source)
        item("w2", "Zorblax Hollow", era_tags=blarg),  # (a drop in an open zone)
        item("w3", crafted=True, era_tags=blarg),  # (a recipe in a container that is not cultural)
        item("w4", "Blarg Marsh", era_tags=blarg),  # (a held zone and the tag)
        item("w5", era_tags=("Quuxen Era",)),  # (a tag that the list does not hold)
        item("w6", "Nowhere", era_tags=("BLARG era",)),  # (a name no alias knows: no open source)
        item("w7"),  # (no tag)
        item("w8", "Blarg Marsh"),  # (a held zone, no tag)
        item("w9", sold_in=("Zorblax Hollow",), era_tags=blarg),  # (a vendor in an open zone)
        item("w10", foraged_in=("Zorblax Hollow",), era_tags=blarg),  # (foraging in an open zone)
        quest_item,  # (a quest whose giver stands in an open zone)
        item("w12", sold_in=("Blarg Marsh",), era_tags=blarg),  # (a vendor in a held zone: no open source)
        item("w13", foraged_in=("Blarg Marsh",), era_tags=blarg),  # (foraging in a held zone: no open source)
    ]
    found = release.held_items(rules_folder(tmp_path, eras=blarg, items=()), tmp_path / "derived", {"items": items})
    assert found == {
        "w1": "held by its era tag (Blarg Era)",
        "w4": "held by its zones (Blarg Marsh) and by its era tag (Blarg Era)",
        "w6": "held by its era tag (Blarg Era)",
        "w8": "held by its zones (Blarg Marsh)",
        "w12": "held by its zones (Blarg Marsh) and by its era tag (Blarg Era)",
        "w13": "held by its zones (Blarg Marsh) and by its era tag (Blarg Era)",
    }  # (w2, w3, w9, w10 and w11 have an open drop, recipe, vendor, foraging place and quest: none is held, whatever the tag)
    opens = {"w2": "a drop", "w3": "a recipe", "w9": "a vendor", "w10": "foraging", "w11": "a quest"}
    assert not set(opens) & set(found) and {"w12", "w13"} <= set(found), opens  # (each kind of open source is in the world of the test and is named by the result as not held; the same kinds in a held zone are held)
    (tmp_path / "none").mkdir()
    assert release.held_items(rules_folder(tmp_path / "none", eras=(), items=()), tmp_path / "none" / "derived", {"items": items}) == {"w4": "held by its zones (Blarg Marsh)", "w8": "held by its zones (Blarg Marsh)", "w12": "held by its zones (Blarg Marsh)", "w13": "held by its zones (Blarg Marsh)"}  # (the control: no era on the list)


MISSING = [
    ("aliases", r"the checkout has no rules/zone-aliases\.json, which is read to place the zones and eras of the held list"),
    ("hand", r"the checkout has no rules/hand-lists\.json, which is read to place the zones and eras of the held list"),
    ("quests", r"the checkout has no derived/quests\.json, which is read to place the zones and eras of the held list"),
    ("client", r"the held list cannot be read: .*manifest\.json of the client extract"),
]


@pytest.mark.parametrize(("missing", "message"), MISSING)
def test_a_list_that_holds_eras_and_no_zone_is_refused_as_well_when_a_file_it_is_read_with_is_missing(tmp_path, missing, message):
    """The era hold asks the ladder whether a source is open, so it needs what the zone hold needs, whether or not the list holds a zone."""
    folder = rules_folder(tmp_path, zones=(), eras=("Blarg Era",), **{missing: False})
    with pytest.raises(ReleaseRefused, match=message):
        release.held_items(folder, tmp_path / "derived", {"items": [item("w90")]})


def test_a_checkout_with_no_held_list_is_refused_and_an_empty_list_asks_for_nothing_else(tmp_path):
    document = {"items": [item("w1", "Blarg Marsh"), item("w90")]}
    with pytest.raises(ReleaseRefused, match=r"^the checkout has no rules/held\.json, which says which zones, eras and items are kept out of every kit"):
        release.held_items(tmp_path / "nowhere", tmp_path / "derived", document)
    empty = rules_folder(tmp_path, zones=(), items=(), aliases=False, hand=False, quests=False, client=False)  # (an empty list is a file with no zone and no item: the worlds of the tests)
    assert release.held_items(empty, tmp_path / "derived", document) == {}


@pytest.mark.parametrize(("missing", "message"), MISSING)
def test_a_list_that_holds_zones_is_refused_when_a_file_it_is_read_with_is_missing(tmp_path, missing, message):
    folder = rules_folder(tmp_path, **{missing: False})
    with pytest.raises(ReleaseRefused, match=message):
        release.held_items(folder, tmp_path / "derived", {"items": [item("w90")]})


def test_a_held_zone_that_is_no_row_of_the_client_table_is_refused(tmp_path):
    folder = rules_folder(tmp_path, zones=({"id": 7, "name": "Blarg Marsh"}, {"id": 99, "name": "Nowhere"}))
    with pytest.raises(ReleaseRefused, match=r"the held list cannot be read.*99 is not a zone id of the client's table"):
        release.held_items(folder, tmp_path / "derived", {"items": [item("w90")]})


def test_a_held_item_that_is_not_in_the_catalog_is_refused_so_a_rename_is_seen(tmp_path):
    folder = rules_folder(tmp_path, items=(ENTRY, {**ENTRY, "key": "w91", "name": "Another"}))
    with pytest.raises(ReleaseRefused, match=r"the held list names 1 item that the catalog does not have: w91"):
        release.held_items(folder, tmp_path / "derived", {"items": [item("w90")]})


def test_an_error_while_the_sources_of_the_catalog_are_read_refuses_the_release(tmp_path, monkeypatch):
    folder = rules_folder(tmp_path)

    def fails(item, context):
        raise evidence.EvidenceError(["a source that cannot be read"], "the catalog")

    monkeypatch.setattr(evidence, "held_by_zones", fails)
    with pytest.raises(ReleaseRefused, match="the held list cannot be read.*a source that cannot be read"):
        release.held_items(folder, tmp_path / "derived", {"items": [item("w90")]})
    monkeypatch.undo()
    with pytest.raises(ReleaseRefused, match="the sources of the catalog cannot be read"):
        release.held_items(folder, tmp_path / "derived", {"items": [item("w90"), {"name": "an item with no key", "sources": {"drops": [{"zone": "Blarg Marsh"}]}}]})


@pytest.mark.parametrize(("zones", "eras"), [(({"id": 7, "name": "Blarg Marsh"},), ()), ((), ("Blarg Era",))], ids=["a list of zones", "a list of eras"])
def test_a_quest_table_with_no_quests_is_refused_when_the_list_holds_zones_or_eras(tmp_path, zones, eras):
    """The quest table says where a quest's giver stands, which makes a place of an item; an empty table would hold fewer items and say nothing (1,307 of 1,575 on the real catalog)."""
    folder = rules_folder(tmp_path, zones=zones, eras=eras, items=())
    (tmp_path / "derived" / "quests.json").write_text(json.dumps(NO_QUESTS), encoding="utf-8")
    with pytest.raises(ReleaseRefused, match=r"quest table .*no quests"):
        release.held_items(folder, tmp_path / "derived", {"items": [item("w1", "Blarg Marsh")]})
    empty = rules_folder(tmp_path / "empty", zones=(), eras=(), items=(), quests=False) if (tmp_path / "empty").mkdir() is None else None
    assert release.held_items(empty, tmp_path / "empty" / "derived", {"items": [item("w1")]}) == {}  # (a list that holds nothing asks for nothing)


BAD_SOURCES = [
    ("sources a list", lambda i: i.__setitem__("sources", [{"zone": "Blarg Marsh"}])),
    ("sources text", lambda i: i.__setitem__("sources", "Blarg Marsh")),
    ("drops text", lambda i: i["sources"].__setitem__("drops", "Blarg Marsh")),
    ("drops an object", lambda i: i["sources"].__setitem__("drops", {"zone": "Blarg Marsh"})),
    ("a drop that is text", lambda i: i["sources"].__setitem__("drops", ["Blarg Marsh"])),
    ("a drop zone that is a number", lambda i: i["sources"].__setitem__("drops", [{"zone": 7, "npcs": []}])),
    ("sold_by an object", lambda i: i["sources"].__setitem__("sold_by", {"zone": "Blarg Marsh"})),
    ("foraged text", lambda i: i["sources"].__setitem__("foraged", "Blarg Marsh")),
    ("quests text", lambda i: i["sources"].__setitem__("quests", "Blarg Tests")),
    ("a quest that is a number", lambda i: i["sources"].__setitem__("quests", [7])),
    ("quest_labels lists", lambda i: i["sources"].__setitem__("quest_labels", [["a", "b"]])),
    ("a label that is a number", lambda i: i["sources"].__setitem__("quest_labels", [{"title": "A", "label": 5}])),
    ("crafted text", lambda i: i["sources"].__setitem__("crafted", "Forge")),
    ("a container that is a number", lambda i: i["sources"].__setitem__("crafted", [{"container": 5, "ingredients": []}])),
    ("ingredients text", lambda i: i["sources"].__setitem__("crafted", [{"container": "Forge", "ingredients": "Iron"}])),
    ("era tags text", lambda i: i.__setitem__("era_tags", "Blarg Era")),
    ("an era tag that is a number", lambda i: i.__setitem__("era_tags", [7])),
    ("a wiki that is a list", lambda i: i.__setitem__("wiki", [])),
]


@pytest.mark.parametrize("change", [change for _, change in BAD_SOURCES], ids=[name for name, _ in BAD_SOURCES])
def test_a_catalog_item_whose_sources_are_not_in_a_form_the_ladder_reads_is_refused_naming_it(tmp_path, change):
    """A list where an object is due or text where a list is due was skipped by the ladder's readers, so the item dropped out of the held set and the set shrank in silence."""
    folder = rules_folder(tmp_path, eras=("Blarg Era",), items=())
    bad = item("w2", "Blarg Marsh", era_tags=("Blarg Era",))
    change(bad)
    with pytest.raises(ReleaseRefused, match=r"the sources of the catalog cannot be read.*w2"):
        release.held_items(folder, tmp_path / "derived", {"items": [item("w1", "Blarg Marsh"), bad]})
    assert set(release.held_items(folder, tmp_path / "derived", {"items": [item("w1", "Blarg Marsh"), item("w3", "Blarg Marsh", era_tags=("Blarg Era",))]})) == {"w1", "w3"}  # (the control: the same items in the form)


def test_a_catalog_item_with_no_sources_or_with_none_of_a_field_is_in_a_form_the_ladder_reads(tmp_path):
    folder = rules_folder(tmp_path, items=())
    items = [{"key": "w1", "name": "No Sources"}, {"key": "w2", "name": "Null Sources", "sources": None, "era_tags": None, "wiki": None}, {"key": "w3", "name": "Null Fields", "sources": {"drops": None, "quests": None, "crafted": None}}, item("w4", "Blarg Marsh")]
    assert set(release.held_items(folder, tmp_path / "derived", {"items": items})) == {"w4"}


@pytest.mark.parametrize("held", [{"zones": ({"id": 7, "name": "Blarg Marsh"},)}, {"zones": (), "eras": ("Blarg Era",)}], ids=["a list of zones", "a list of eras"])
def test_a_client_zone_table_with_no_rows_is_refused_and_so_is_one_that_does_not_parse(tmp_path, held):
    """The table says which zones the client flags and which ids a held zone may be; one with no row would flag nothing and hold nothing."""
    folder = rules_folder(tmp_path, items=(), **held)
    client_folder(tmp_path / "derived", [])
    with pytest.raises(ReleaseRefused, match=r"zone table has no rows"):
        release.held_items(folder, tmp_path / "derived", {"items": [item("w1", "Blarg Marsh")]})
    (tmp_path / "derived" / "client" / "zones.json").write_text("{", encoding="utf-8")
    with pytest.raises(ReleaseRefused, match=r"the held list cannot be read"):
        release.held_items(folder, tmp_path / "derived", {"items": [item("w1", "Blarg Marsh")]})


@pytest.mark.parametrize("missing", ["aliases", "hand", "quests", "client"])
def test_no_refusal_of_a_missing_file_says_a_word_twice(tmp_path, missing):
    """The messages were made of two pieces that each said ``which``."""
    folder = rules_folder(tmp_path, **{missing: False})
    with pytest.raises(ReleaseRefused) as raised:
        release.held_items(folder, tmp_path / "derived", {"items": [item("w90")]})
    assert re.search(r"\b(\w+)\s+\1\b", str(raised.value), re.IGNORECASE) is None, str(raised.value)
    with pytest.raises(ReleaseRefused) as raised:
        release.held_items(tmp_path / "nowhere", tmp_path, {"items": []})
    assert re.search(r"\b(\w+)\s+\1\b", str(raised.value), re.IGNORECASE) is None, str(raised.value)


def test_a_missing_held_list_is_refused_naming_the_zones_the_eras_and_the_items_it_keeps_out(tmp_path):
    """The list holds zones, eras and items, and the refusal says so (it named the zones and the items only)."""
    with pytest.raises(ReleaseRefused, match=r"^the checkout has no rules/held\.json, which says which zones, eras and items are kept out of every kit: a release cannot be held to the held list without it$"):
        release.held_items(tmp_path / "nowhere", tmp_path, {"items": []})


@pytest.mark.parametrize("error", [IndexError("list index out of range"), KeyError("x"), TypeError("x"), ValueError("x"), AttributeError("x")], ids=lambda error: type(error).__name__)
def test_a_reader_of_the_item_table_and_of_the_effects_files_that_raises_any_of_these_is_a_problem_and_not_a_trace(tmp_path, monkeypatch, error):
    """The check reads two files with the readers of the build, which are written for the files the build makes; one that is handed a file of another form may fail with an IndexError as well as the
    other errors that the guards name, and the release is refused in words either way."""
    folder = results_copy(tmp_path)

    def raises(*args, **kwargs):
        raise error

    monkeypatch.setattr(assemble, "evidence_map", raises)
    monkeypatch.setattr(release.effects_files, "check_release", raises)
    problems = found(folder, keys=set())
    assert any(problem.startswith("items.json cannot be read") for problem in problems) and any(problem.startswith("the effects files are not as the release writes them") for problem in problems), problems


def test_an_item_table_that_cannot_be_read_is_a_refusal_of_the_release_and_a_problem_of_the_check(tmp_path):
    """``assemble.evidence_map`` refuses a table it cannot read; the check turns it into a problem of the file, so that the other problems are listed with it, and the release is refused all the same."""
    keys = keys_of(results_copy(tmp_path, "keys"))
    for number, text in enumerate(("{}", "[]", '{"items": [3]}', '{"items": [{"key": "w1"}]}', '{"items": [{"id": 1, "evidence": {"level": "wiki"}}, {"id": 1, "evidence": {"level": "wiki"}}]}')):
        folder = results_copy(tmp_path, f"table{number}")
        (folder / "items.json").write_text(text, encoding="utf-8")
        assert any(problem.startswith("items.json cannot be read") for problem in found(folder, keys=keys)), text
        with pytest.raises(ReleaseRefused, match=r"items\.json cannot be read"):
            check(folder, keys=keys)


@pytest.mark.parametrize(
    ("text", "fault"),
    [("{", r"held\.json"), ('{"version": "2026-12-04"}', r"zones: missing"), ('{"version": "2026-12-04", "zones": [{"id": "7", "name": "x"}], "items": []}', r"zones\[0\]: id must be a whole number")],
    ids=["not JSON", "no zones", "an id that is text"],
)
def test_a_held_list_that_cannot_be_read_refuses_the_release_without_repeating_it(tmp_path, text, fault):
    """Every other file is there (the derived folder is the checkout's own), so the one fault is the list's: the message says which."""
    folder = rules_folder(tmp_path)
    (folder / "held.json").write_text(text, encoding="utf-8")
    with pytest.raises(ReleaseRefused, match=rf"^the held list cannot be read: .*{fault}") as raised:
        release.held_items(folder, tmp_path / "derived", {"items": []})
    assert str(raised.value).count("the held list cannot be read") == 1


def test_a_catalog_with_no_list_of_items_cannot_be_held_to_the_list(tmp_path):
    with pytest.raises(ReleaseRefused, match=r"^the catalog has no list of items, so no kit can be held to the held list$"):
        release.held_items(rules_folder(tmp_path), tmp_path / "derived", {})


@pytest.mark.parametrize("document", [None, [], [{"items": []}], "items", 3, {"items": None}, {"items": {}}], ids=["null", "a list", "a list that holds the catalog", "text", "a number", "no items", "items that are no list"])
def test_a_catalog_that_is_not_a_mapping_is_a_refusal_and_not_a_raw_error_in_both_readers(tmp_path, document):
    """``held_items`` and ``check_held_items_hidden`` read ``document["items"]``: a document of another type is refused in words, as a catalog with no list of items is."""
    with pytest.raises(ReleaseRefused, match=r"^the catalog has no list of items, so no kit can be held to the held list$"):
        release.held_items(rules_folder(tmp_path), tmp_path / "derived", document)
    with pytest.raises(ReleaseRefused, match=r"^the catalog has no list of items, so it cannot be held to the held list$"):
        release.check_held_items_hidden(document, {})


# ---- the public catalog holds none of them in a pool --------------------------------------------------------------------------------------------------


def test_the_public_catalog_may_hold_a_held_item_only_hidden_or_disputed(tmp_path):
    items = [at("hidden", item("w1", "Blarg Marsh")), at("disputed", item("w90")), at("wiki", item("w2", "Zorblax Hollow")), at("wiki", item("w3"))]
    document = {"items": items}
    held = release.held_items(rules_folder(tmp_path), tmp_path / "derived", document)
    assert set(held) == {"w1", "w90"} and release.check_held_items_hidden(document, held) == 4  # (every item of the catalog was read)


@pytest.mark.parametrize("level", ["wiki", "strict"])
def test_a_held_item_at_wiki_or_strict_level_refuses_the_release_naming_the_item_and_its_level(tmp_path, level):
    items = [at(level, item("w1", "Blarg Marsh")), at("hidden", item("w90"))]
    held = release.held_items(rules_folder(tmp_path), tmp_path / "derived", {"items": items})
    with pytest.raises(ReleaseRefused, match=re.escape(f"w1 (held by its zones (Blarg Marsh)) is {level}")) as raised:
        release.check_held_items_hidden({"items": items}, held)
    assert str(raised.value).startswith("the public catalog has 1 item at wiki or strict level that the held list keeps out of every kit")
    items[0] = at(level, item("w90"))  # (an item kept by its key)
    items[1] = at("hidden", item("w1", "Blarg Marsh"))
    with pytest.raises(ReleaseRefused, match=re.escape(f"w90 (on the held list of items) is {level}")):
        release.check_held_items_hidden({"items": items}, held)


def test_a_catalog_with_an_item_that_has_no_evidence_level_is_refused_and_not_skipped(tmp_path):
    held = release.held_items(rules_folder(tmp_path), tmp_path / "derived", {"items": [item("w90")]})
    assert set(held) == {"w90"}
    with pytest.raises(ReleaseRefused, match=r"w90 \(on the held list of items\) has no evidence level"):
        release.check_held_items_hidden({"items": [item("w90")]}, held)


def test_the_committed_catalog_has_no_held_item_at_wiki_or_strict_level_with_the_committed_rules(live_catalog):
    """The service image and the site are built from a commit, not from a release: the same assertion as the release's, on the committed files. The live list holds two keys and no zone and no era."""
    document = {"items": live_catalog}
    found = release.held_items(REPO / "rules", REPO / "derived", document)
    assert found and release.check_held_items_hidden(document, found) == len(live_catalog)
    assert [key for key in found if next(i for i in live_catalog if i["key"] == key)["evidence"]["level"] in ("strict", "wiki")] == []
    # exactly these items are named, and by what (a fact about the live files: a catalog made again after a patch moves them, and the test says so)
    assert found == {"w41": "on the held list of items", "w42": "on the held list of items"}


def test_the_committed_catalog_has_no_held_item_at_wiki_or_strict_level_with_the_rules_of_the_base(catalog, base_rules, base_derived):
    """The same assertion in the world of the first expansion (the committed copy of the list, the tags out of era, the evidence that the ladder gives there)."""
    document = {"items": catalog}
    found = release.held_items(base_rules, base_derived, document)
    assert found and release.check_held_items_hidden(document, found) == len(catalog)
    assert [key for key in found if next(i for i in catalog if i["key"] == key)["evidence"]["level"] in ("strict", "wiki")] == []
    # exactly these items are named, and by what (a fact about the world of the base: a catalog made again after a patch moves them, and the test says so)
    how = {key: (why.startswith("held by its zones"), "by its era tag" in why, why.endswith("held list of items")) for key, why in found.items()}
    counts = {combination: sum(1 for value in how.values() if value == combination) for combination in sorted(set(how.values()))}
    assert len(found) == 1702
    assert counts == {  # (by zones, by era, by key)
        (False, False, True): 47, (False, True, False): 125, (False, True, True): 7,
        (True, False, False): 364, (True, False, True): 10, (True, True, False): 1144, (True, True, True): 5,
    }  # fmt: skip
    assert sum(1 for zones, _, _ in how.values() if zones) == 1523 and sum(1 for _, era, _ in how.values() if era) == 1281 and sum(1 for _, _, key in how.values() if key) == 69
    wearables = {item["key"] for item in catalog if WEARABLE & set(item["slots"])}
    by_era_alone = {key for key, value in how.items() if value == (False, True, False)}
    assert len(by_era_alone & wearables) == 58  # (the 125 that only an era tag holds: 58 of them wearables)


# ---- no file of a release names one ----------------------------------------------------------------------------------------------------------------


def a_kit_item(folder: Path) -> tuple[str, list]:
    """An item that a kit of the fixture's strict-own shard holds, and the scenario that uses the kit (race, role, tier, setup)."""
    shard = ShardFile(folder / SLUG / "strict-own.json")
    row = shard.doc["scenarios"][0]
    return next(key for key in shard.kit(row) if key is not None), row[:4]


def keys_of(folder: Path) -> set[str]:
    """The keys of the catalog of an invented release: the item table's own (the folder of the fixture was made from a catalog of its own)."""
    return set(assemble.evidence_map(load(folder / "items.json")))


def check(folder: Path, held: dict | None = None, keys: set[str] | None = None, trios=(SLUG,)):
    return release.check_no_held_item(folder, list(trios), held or {}, keys_of(folder) if keys is None else keys)


def refused(folder: Path, held: dict | None = None, keys: set[str] | None = None) -> str:
    with pytest.raises(ReleaseRefused) as raised:
        check(folder, held, keys)
    return str(raised.value)


def found(folder: Path, held: dict | None = None, keys: set[str] | None = None) -> list[str]:
    """Every problem the check finds (the refusal names three)."""
    return release.held_problems(folder, [SLUG], held or {}, keys_of(folder) if keys is None else keys)[1]


def test_a_release_with_no_held_item_is_read_kit_by_kit_and_file_by_file_and_passes(tmp_path):
    folder = results_copy(tmp_path)
    read = check(folder)
    assert read.kits == sum(len(ShardFile(folder / SLUG / name).doc["kits"]) for name in shards.SHARD_NAMES) > 0
    assert read.files == len(list((folder / SLUG).rglob("*.json"))) + 1  # (every file of the trio, and the item table)
    assert check(folder, {"w999999": "on the held list of items"}) == read  # (an item that no file names)


def test_a_kit_that_holds_an_item_of_the_list_refuses_the_release_naming_the_item_and_the_kit(tmp_path):
    folder = results_copy(tmp_path)
    key, scenario = a_kit_item(folder)
    message = refused(folder, {key: "held by its zones (Blarg Marsh)"})
    race, role, tier, setup = scenario
    assert message.startswith("the release names an item that the held list keeps out of every kit, or one that the catalog does not have (")
    assert f"{key} (held by its zones (Blarg Marsh)) is in a kit of {SLUG}/strict-own.json: {race} {role} +{tier} {setup}" in message


def test_an_edit_that_puts_a_held_item_into_a_kit_makes_a_copy_that_passes_one_that_the_check_refuses(tmp_path):
    clean = results_copy(tmp_path, "clean")
    held = {"w999999": "on the held list of items"}
    assert check(clean, held).kits > 0  # (the clean copy)
    edited = results_copy(tmp_path, "edited")
    shard = ShardFile(edited / SLUG / "wiki-group.json")
    row = shard.doc["scenarios"][7]
    kit = shard.kit(row)
    kit[0] = "w999999"  # (the invented item takes the first place of the kit of one scenario)
    shard.set_kit(row, kit)
    (edited / SLUG / "wiki-group.json").write_text(json.dumps(shard.doc, separators=(",", ":")), encoding="utf-8")
    keys = keys_of(clean) | {"w999999"}  # (the catalog has the invented item: only the held list keeps it out)
    with pytest.raises(ReleaseRefused, match=re.escape(f"w999999 (on the held list of items) is in a kit of {SLUG}/wiki-group.json: {row[0]} {row[1]} +{row[2]} {row[3]}")):
        check(edited, held, keys)
    shutil.copy(clean / SLUG / "wiki-group.json", edited / SLUG / "wiki-group.json")  # (the edit taken back)
    assert check(edited, held, keys).kits > 0


def test_every_item_is_named_once_for_each_file_and_the_refusal_lists_three(tmp_path):
    folder = results_copy(tmp_path)
    keys = {row[0] for row in ShardFile(folder / SLUG / "strict-own.json").doc["items"]}
    held = {key: "on the held list of items" for key in keys}
    # the number of (item, file) pairs, counted by the test itself: each file of the trio that has the key of a held item as a string (a place of a kit is a number, so the kits are not in it; the item
    # list of each shard has the key of every item the shard uses), and each record of the item table that is wiki or strict
    pairs = set()
    for path in sorted((folder / SLUG).rglob("*.json")):
        pending = [load(path)]
        while pending:
            value = pending.pop()
            if isinstance(value, str) and value in keys:
                pairs.add((value, path.name if path.parent.name != "runnerups" else f"runnerups/{path.name}"))
            elif isinstance(value, list):
                pending.extend(value)
            elif isinstance(value, dict):
                pending.extend([*value.keys(), *value.values()])
    in_the_table = {(record.get("key") or f"w{record['id']}") for record in load(folder / "items.json")["items"] if record["evidence"]["level"] in ("strict", "wiki")} & keys
    expected = len(pairs) + len(in_the_table)
    message = refused(folder, held)
    count = re.search(r"\((\d+) found, one for each item and file\)", message)
    assert count and int(count.group(1)) == expected == len(found(folder, held)) and expected > 3, (count.group(1) if count else None, expected)
    assert re.search(r", and \d+ more$", message)


def test_a_kit_that_no_scenario_uses_is_read_too_and_counted(tmp_path):
    folder = results_copy(tmp_path)
    keys = keys_of(folder) | {"w99991"}  # (an item that only the orphan kit holds)
    before = check(folder, keys=keys)
    shard = ShardFile(folder / SLUG / "wiki-own.json")
    shard.doc["kits"].append([shard.item_index("w99991")] + [-1] * 21)  # (a kit that no scenario points to)
    shard.save()
    assert check(folder, keys=keys).kits == before.kits + 1
    assert f"w99991 (on the held list of items) is in kit {len(shard.doc['kits']) - 1} of {SLUG}/wiki-own.json, which no scenario uses" in refused(folder, {"w99991": "on the held list of items"}, keys)


@pytest.mark.parametrize("bad", [True, False, "3", 3.5, None, 10**6, -2], ids=repr)
def test_an_item_place_in_a_kit_that_is_not_a_whole_number_in_range_is_refused_and_not_skipped(tmp_path, bad):
    folder = results_copy(tmp_path)
    edit(folder / SLUG / "wiki-own.json", lambda d: d["kits"][3].__setitem__(5, bad))
    assert any("names the item place" in problem for problem in found(folder))


@pytest.mark.parametrize("bad", [True, False, "0", 1.0, None, 10**6, -1], ids=repr)
def test_the_kit_of_a_scenario_that_is_not_a_whole_number_in_range_is_refused_and_not_skipped(tmp_path, bad):
    folder = results_copy(tmp_path)
    edit(folder / SLUG / "strict-group.json", lambda d: d["scenarios"][2].__setitem__(4, bad))
    assert any("names kit" in problem for problem in found(folder))


def test_an_item_key_that_the_catalog_does_not_have_is_refused_in_the_item_list_of_a_shard_and_of_a_runner_up_file(tmp_path):
    keys = keys_of(results_copy(tmp_path, "keys"))
    folder = results_copy(tmp_path)
    edit(folder / SLUG / "wiki-own.json", lambda d: d["items"][4].__setitem__(0, "w88888888"))
    assert f"'w88888888' is named in {SLUG}/wiki-own.json and is no item of the catalog" in found(folder, keys=keys)
    folder = results_copy(tmp_path, "second")
    edit(folder / SLUG / "runnerups" / "tank.json", lambda d: d["items"][0].__setitem__(0, "w77777777"))
    assert f"'w77777777' is named in {SLUG}/runnerups/tank.json and is no item of the catalog" in found(folder, keys=keys)


def test_a_held_item_in_the_runner_ups_is_refused_and_so_is_a_swap_that_names_no_item(tmp_path):
    folder = results_copy(tmp_path)
    key = load(folder / SLUG / "runnerups" / "tank.json")["items"][2][0]
    assert f"{key} (on the held list of items) is in the item list of {SLUG}/runnerups/tank.json" in found(folder, {key: "on the held list of items"})
    edit(folder / SLUG / "runnerups" / "melee.json", lambda d: d["views"][0][3][0].append([10**6, -1.0]))  # (a swap that names the item 1,000,000 of a list that has dozens)
    assert any("a swap names the item place" in problem for problem in found(folder))


RUNNERUPS = f"{SLUG}/runnerups/melee.json"


@pytest.mark.parametrize(
    ("change", "text"),
    [
        (lambda d: d["views"].__setitem__(0, 123), "a view is not [tier, race, setup, places]"),
        (lambda d: d["views"].__setitem__(0, [0, "HUM", "1h-shield"]), "a view is not [tier, race, setup, places]"),
        (lambda d: d["views"][0].append("more"), "a view is not [tier, race, setup, places]"),
        (lambda d: d["views"][0].__setitem__(3, {"HEAD": [[1, -1.0]]}), "a view does not have one list of swaps for each of the 22 places of the file"),
        (lambda d: d["views"][0].__setitem__(3, d["views"][0][3][:-1]), "a view does not have one list of swaps for each of the 22 places of the file"),
        (lambda d: d["views"][0].__setitem__(3, [*d["views"][0][3], []]), "a view does not have one list of swaps for each of the 22 places of the file"),
        (lambda d: d["views"][0][3].__setitem__(0, None), "a place of a view is not a list of swaps"),
        (lambda d: d["views"][0][3].__setitem__(0, True), "a place of a view is not a list of swaps"),
        (lambda d: d["views"][0][3].__setitem__(0, -1), "a place of a view is not a list of swaps"),
        (lambda d: d["views"][0][3].__setitem__(0, "w178"), "a place of a view is not a list of swaps"),
        (lambda d: d["views"][0][3].__setitem__(0, [[-1, -1.0]]), "a swap names the item place -1"),
        (lambda d: d.__delitem__("places"), "has no list of places"),
        (lambda d: d["views"][0].__setitem__(0, "0"), "a view's tier, race or setup is not of the form the writer gives"),
        (lambda d: d["views"][0].__setitem__(0, True), "a view's tier, race or setup is not of the form the writer gives"),
        (lambda d: d["views"][0].__setitem__(0, 1.0), "a view's tier, race or setup is not of the form the writer gives"),
        (lambda d: d["views"][0].__setitem__(0, None), "a view's tier, race or setup is not of the form the writer gives"),
        (lambda d: d["views"][0].__setitem__(0, -1), "a view's tier, race or setup is not of the form the writer gives"),
        (lambda d: d["views"][0].__setitem__(0, -(10**6)), "a view's tier, race or setup is not of the form the writer gives"),
        (lambda d: d["views"][0].__setitem__(1, 7), "a view's tier, race or setup is not of the form the writer gives"),
        (lambda d: d["views"][0].__setitem__(1, None), "a view's tier, race or setup is not of the form the writer gives"),
        (lambda d: d["views"][0].__setitem__(1, ["HUM"]), "a view's tier, race or setup is not of the form the writer gives"),
        (lambda d: d["views"][0].__setitem__(2, 3), "a view's tier, race or setup is not of the form the writer gives"),
        (lambda d: d["views"][0].__setitem__(2, None), "a view's tier, race or setup is not of the form the writer gives"),
        (lambda d: d["views"][0].__setitem__(2, {"setup": "x"}), "a view's tier, race or setup is not of the form the writer gives"),
    ],
    ids=[
        "not a list", "too short", "too long", "places an object", "a place short", "a place more", "slot None", "slot True", "slot -1", "slot text", "swap -1", "no places in the file",
        "tier text", "tier True", "tier a float", "tier None", "tier -1", "tier very negative", "race a number", "race None", "race a list", "setup a number", "setup None", "setup an object",
    ],
)
def test_a_runner_up_view_that_is_not_in_the_form_the_writer_gives_it_is_refused_and_not_skipped(tmp_path, change, text):
    """A view is ``[tier, race, setup, places]`` (a tier is a whole number of at least 0) with one list of swaps for each place of the file; an empty place is ``[]`` and never ``-1``."""
    folder = results_copy(tmp_path)
    assert found(folder) == [] and load(folder / RUNNERUPS)["views"][0][3].count([]) >= 1  # (the clean file has views, and an empty place in one)
    edit(folder / RUNNERUPS, change)
    assert any(f"{RUNNERUPS}" in problem and text in problem for problem in found(folder)), found(folder)


def with_procs(folder: Path, change) -> None:
    """The first shard of the trio with a proc table of one row (a donor that the catalog has) and ``at`` as the writer writes it: one entry for each scenario, here all 0; ``change`` edits ``at`` and the table."""
    key, _ = a_kit_item(folder)

    def put(doc):
        procs = {"rows": [[["P", "A Proc", key, "n", 1.0]]], "at": [0] * len(doc["scenarios"])}
        change(procs)
        doc["procs"] = procs

    edit(folder / SLUG / "wiki-own.json", put)


@pytest.mark.parametrize(
    "change",
    [
        lambda procs: procs["at"].__setitem__(0, True),
        lambda procs: procs["at"].__setitem__(0, False),
        lambda procs: procs["at"].__setitem__(1, 999999),
        lambda procs: procs["at"].__setitem__(2, -2),
        lambda procs: procs["at"].__setitem__(3, "0"),
        lambda procs: procs["at"].__setitem__(3, 0.0),
        lambda procs: procs["at"].__setitem__(4, None),
        lambda procs: procs["at"].__setitem__(5, 1),  # (the table has one row: 0)
        lambda procs: procs.__delitem__("at"),
        lambda procs: procs.__setitem__("at", {}),
        lambda procs: procs["at"].pop(),
        lambda procs: procs["at"].append(0),
    ],
    ids=["True", "False", "out of range", "-2", "text", "a float", "None", "one past the rows", "no at", "at an object", "one entry short", "one entry more"],
)
def test_the_proc_table_of_a_shard_has_one_whole_number_for_each_scenario_in_range_and_anything_else_is_refused(tmp_path, change):
    """``procs["at"]`` names, for each scenario, the row of ``procs["rows"]`` that its kit's weapon procs are (or -1 for none): a list of the scenarios' length of whole numbers (not booleans) from -1 to the
    number of rows less one. A shard that has no ``procs`` has none of this (1,190 of the 2,240 shards of the real release)."""
    folder = results_copy(tmp_path)
    with_procs(folder, lambda procs: procs["at"].__setitem__(0, -1))  # (the control: -1 and 0 are entries)
    assert found(folder) == []
    with_procs(folder, change)
    assert any(f"{SLUG}/wiki-own.json" in problem and ("proc table" in problem or "proc row" in problem) for problem in found(folder)), found(folder)


def test_a_held_item_a_proc_row_names_is_refused(tmp_path):
    folder = results_copy(tmp_path)
    keys = keys_of(folder) | {"w99992"}  # (a donor that only the proc table names)
    edit(folder / SLUG / "wiki-own.json", lambda d: d.__setitem__("procs", {"rows": [[["P", "A Proc", "w99992", "n", 1.0]]], "at": [0] * len(d["scenarios"])}))
    assert f"w99992 (on the held list of items) is named in the proc rows of {SLUG}/wiki-own.json" in found(folder, {"w99992": "on the held list of items"}, keys)
    edit(folder / SLUG / "wiki-own.json", lambda d: d.__setitem__("procs", {"rows": [[["P", "A Proc"]]], "at": [0] * len(d["scenarios"])}))
    assert any("proc row" in problem for problem in found(folder))  # (a row that is not in the form: refused, not skipped)


# ---- the files that name an item, read by the fields that name one ---------------------------------------------------------------------------------------


RENAMED_DONOR = "rlt-shadow-cloak"


def a_donor_of(folder: Path) -> str:
    """A donor that a row of the trio's effects file names."""
    return next(row["d"] for entry in load(folder / SLUG / "exalt.json")["roles"].values() for part in effects_files.LISTS for row in entry[part])


@pytest.fixture(scope="module")
def effects_worlds(tmp_path_factory):
    """The effects layer made by its real writer from the frozen catalog, in the two shapes an item key has: the key of a wiki page (``w`` and a number), and the key of an item from the EQ Legends Tools
    (``rlt-`` and a name: a donor that the trio's file names is given that key in the catalog before the layer is made). Each shape is ``(the keys of the catalog, the layer)``."""
    catalog = json.loads(frozen.CATALOG.read_text(encoding="utf-8"))
    spells, judgment = frozen.spell_book(), frozen.judgment()
    first = effects_files.build(catalog, spells, judgment, frozen.RULES_VERSION)
    probe = tmp_path_factory.mktemp("probe") / "results"
    shutil.copytree(REPO / "fixtures" / "site" / "results", probe)
    effects_files.write_release(probe, [SLUG], first)
    donor = a_donor_of(probe)
    renamed = copy.deepcopy(catalog)
    for record in renamed["items"]:
        if record["key"] == donor:
            record["key"] = RENAMED_DONOR
    second = effects_files.build(renamed, spells, judgment, frozen.RULES_VERSION)
    return {"w": ({record["key"] for record in catalog["items"]}, first), "rlt": ({record["key"] for record in renamed["items"]}, second)}


def with_effects(tmp_path: Path, shape: str, effects_worlds, name: str = "results") -> tuple[Path, str, set[str]]:
    """A copy of the fixture results with the effects files that the real writer makes in this shape, a donor that the trio's file names, and the keys of the catalog (the fixture's own among them)."""
    keys, built = effects_worlds[shape]
    folder = results_copy(tmp_path, name)
    effects_files.write_release(folder, [SLUG], built)
    donor = RENAMED_DONOR if shape == "rlt" else a_donor_of(folder)
    assert f'"{donor}"' in (folder / SLUG / "exalt.json").read_text(encoding="utf-8")
    assert f'"{donor}"' in (folder / "effects.json").read_text(encoding="utf-8")
    return folder, donor, keys | keys_of(folder)


@pytest.mark.parametrize("shape", ["w", "rlt"])
def test_a_held_donor_is_refused_in_both_effects_files_whatever_shape_its_key_has(tmp_path, effects_worlds, shape):
    """The files are written by the real writer. ``effects.json`` names a donor in ``effects[].d[][0]`` and a trio's ``exalt.json`` in ``roles.<role>.<kind>[].d`` and ``.o[]``."""
    folder, donor, keys = with_effects(tmp_path, shape, effects_worlds)
    assert check(folder, {}, keys).files > 0 and found(folder, {}, keys) == []  # (the clean copy: the files are read and nothing is found)
    problems = found(folder, {donor: "on the held list of items"}, keys)
    assert f"{donor} (on the held list of items) is named in effects.json" in problems
    assert f"{donor} (on the held list of items) is named in {SLUG}/exalt.json" in problems


@pytest.mark.parametrize("shape", ["w", "rlt"])
def test_a_donor_that_the_catalog_does_not_have_is_refused_in_every_key_field_whatever_shape_its_key_has(tmp_path, effects_worlds, shape):
    unknown = "rlt-unknown-item" if shape == "rlt" else "w88888888"
    edits = {
        "effects.json": lambda doc: doc["effects"][0]["d"][0].__setitem__(0, unknown),
        f"{SLUG}/exalt.json": lambda doc: next(entry for entry in doc["roles"].values() if entry["focus"])["focus"][0].__setitem__("d", unknown),
    }
    for where, change in edits.items():
        folder, _, keys = with_effects(tmp_path, shape, effects_worlds, where.replace("/", "-"))
        edit(folder / where, change)
        assert f"'{unknown}' is named in {where} and is no item of the catalog" in found(folder, {}, keys), where
    folder, _, keys = with_effects(tmp_path, shape, effects_worlds, "others")
    edit(folder / SLUG / "exalt.json", lambda doc: next(entry for entry in doc["roles"].values() if entry["focus"])["focus"][0]["o"].append(unknown))
    assert f"'{unknown}' is named in {SLUG}/exalt.json and is no item of the catalog" in found(folder, {}, keys)
    plan = {"k": "focus", "e": None, "d": None, "p": "HEAD", "h": None, "c": 1, "u": 1}  # (a row of the plan: its donor and its host are item keys)
    for field in ("d", "h"):
        folder, donor, keys = with_effects(tmp_path, shape, effects_worlds, f"plan-{field}")
        doc = load(folder / SLUG / "exalt.json")
        entry = next(entry for entry in doc["roles"].values() if entry["focus"])
        entry["plan"].append({**plan, "e": entry["focus"][0]["e"], "d": donor, "h": donor})
        save(folder / SLUG / "exalt.json", doc)
        assert found(folder, {}, keys) == [], field  # (a plan with real donors and hosts: nothing found)
        assert f"{donor} (on the held list of items) is named in {SLUG}/exalt.json" in found(folder, {donor: "on the held list of items"}, keys)
        entry["plan"][-1][field] = unknown
        save(folder / SLUG / "exalt.json", doc)
        assert f"'{unknown}' is named in {SLUG}/exalt.json and is no item of the catalog" in found(folder, {}, keys), field


@pytest.mark.parametrize("key", ["w178", "rlt-shadow-cloak", "r42"])
def test_a_key_of_any_shape_in_the_defaults_and_the_bundle_is_read_in_its_field(tmp_path, key):
    """``defaults.json`` names an item in ``why.places[].key`` (a null place is an empty place) and the bundle in ``procs.donors[][1]``. A key of the catalog that no held list holds passes; a held key and a key
    that the catalog does not have are refused."""
    folder = results_copy(tmp_path)
    keys = keys_of(folder) | {key}
    edit(folder / SLUG / "defaults.json", lambda d: d["why"]["places"].__setitem__(1, {"key": key, "loss": 1.5}))
    edit(folder / SLUG / "engine-l50.json", lambda d: d.__setitem__("procs", {"donors": [["P", key, [], [], 0, 0]], "effects": [], "socket_tier": 1}))
    assert found(folder, {}, keys) == []
    problems = found(folder, {key: "on the held list of items"}, keys)
    assert f"{key} (on the held list of items) is named in {SLUG}/defaults.json" in problems and f"{key} (on the held list of items) is named in {SLUG}/engine-l50.json" in problems
    problems = found(folder, {}, keys_of(folder))
    assert f"'{key}' is named in {SLUG}/defaults.json and is no item of the catalog" in problems and f"'{key}' is named in {SLUG}/engine-l50.json and is no item of the catalog" in problems


@pytest.mark.parametrize("key", ["w34712", "w53148"])
def test_the_arrow_and_the_quiver_of_the_rules_that_a_bundle_names_are_read_in_their_field(tmp_path, key):
    """A bundle made under the rules ``archery.arrow`` and ``archery.quiver`` names the item of each in ``weapon_rules`` (the page words its note from them): an item of the catalog passes there, a held key and a key
    that the catalog does not have are refused, and the key stands nowhere else (the backstop would refuse it outside the key fields)."""
    folder = results_copy(tmp_path)
    keys = keys_of(folder) | {key}
    part = "arrow" if key == "w34712" else "quiver"
    edit(folder / SLUG / "engine-l50.json", lambda d: d["weapon_rules"].__setitem__(part, {"item": key, "name": "A Thing"}))
    assert found(folder, {}, keys) == []
    assert f"{key} (on the held list of items) is named in {SLUG}/engine-l50.json" in found(folder, {key: "on the held list of items"}, keys)
    assert f"'{key}' is named in {SLUG}/engine-l50.json and is no item of the catalog" in found(folder, {}, keys_of(folder))
    edit(folder / SLUG / "engine-l50.json", lambda d: d.__setitem__("note", key))
    assert f"{key} is named in {SLUG}/engine-l50.json outside the fields that name items" in found(folder, {}, keys)


@pytest.mark.parametrize(
    ("where", "change", "text"),
    [
        ("defaults.json", lambda d: d.__delitem__("why"), "{where} has no list of places in its why"),
        ("defaults.json", lambda d: d["why"].__setitem__("places", {}), "{where} has no list of places in its why"),
        ("defaults.json", lambda d: d["why"]["places"].__setitem__(0, 3), "{where} has a place that is neither empty nor an object"),
        ("defaults.json", lambda d: d["why"]["places"].__setitem__(0, {"loss": 1.0}), "None is named in {where} and is no item of the catalog"),
        ("engine-l50.json", lambda d: d.__delitem__("procs"), "{where} has no procs (a table of weapon procs, or null)"),
        ("engine-l50.json", lambda d: d.__setitem__("procs", 3), "{where} has procs with no list of donors"),
        ("engine-l50.json", lambda d: d.__setitem__("procs", {"donors": {}}), "{where} has procs with no list of donors"),
        ("engine-l50.json", lambda d: d.__setitem__("procs", {"donors": [["P"]]}), "{where} has a proc donor that is no row of the form"),
    ],
    ids=["no why", "places not a list", "a place that is a number", "a place with no key", "no procs", "procs a number", "donors not a list", "a donor row too short"],
)
def test_a_container_of_a_key_field_that_is_absent_or_of_another_type_is_refused(tmp_path, where, change, text):
    folder = results_copy(tmp_path)
    edit(folder / SLUG / where, change)
    assert text.format(where=f"{SLUG}/{where}") in found(folder)


def test_a_null_place_of_the_defaults_and_a_null_table_of_procs_are_not_refusals(tmp_path):
    """The writer writes null for an empty place (three of the 560 trios of the real release have one) and null for the weapon procs of a trio that has none."""
    folder = results_copy(tmp_path)
    assert load(folder / SLUG / "defaults.json")["why"]["places"].count(None) >= 1 and load(folder / SLUG / "engine-l50.json")["procs"] is None
    assert found(folder) == []


#: where a string can stand in a JSON file: as a value, as the key of an object, nested in lists, nested in objects
PLACINGS = {
    "a value": lambda text: {"a_note": text},
    "a value in a list": lambda text: {"a_note": ["x", text]},
    "an object key": lambda text: {"a_note": {text: 1}},
    "a value in nested lists": lambda text: {"a_note": {"deep": [[["x", text]]]}},
    "an object key in nested objects": lambda text: {"a_note": [{"deep": {text: [1]}}]},
}
#: the two shapes of an item key of the catalog's schema: ``w`` and the number of a page, and ``rlt-`` and a slug (items that only the tools site has)
KEY_SHAPES = {"w": ("w178", "w179"), "rlt": ("rlt-shadow-cloak", "rlt-sunken-ring")}


@pytest.mark.parametrize("where", ["robust.json", "runnerups/index.json", "defaults.json", "engine-l50.json"])
@pytest.mark.parametrize("shape", sorted(KEY_SHAPES))
def test_the_backstop_refuses_a_held_key_anywhere_in_a_file_and_a_key_of_the_catalog_outside_the_fields_that_name_items(tmp_path, where, shape):
    """Every string of a file, an object's keys too, is compared whole (but for the case and the space around it), with no pattern, whatever shape the key has (``w178`` or ``rlt-shadow-cloak``). A held key
    is refused wherever it stands, as a value or as the key of an object, nested in lists or in objects; a key of the catalog that stands outside the key fields is refused; a string that has the form of a key
    and is no key of the catalog is none of the check's business, and the words that the key pattern of the schema would match (race, roles, robust, regen, ranged) pass."""
    folder = results_copy(tmp_path)
    key, other = KEY_SHAPES[shape]
    keys = keys_of(folder) | {key, other}
    path = folder / SLUG / where
    edit(path, lambda d: d.__setitem__("a_note", {"race": "roles", "robust": ["regen", "ranged", "w0", "rlt-no-such-item", "r", key, other]}))
    assert found(folder, {}, keys_of(folder)) == []  # (none of those is a held key or a key of the catalog)
    for how, place in PLACINGS.items():
        edit(path, lambda d: d.__setitem__("a_note", place(key)["a_note"]))
        assert found(folder, {key: "on the held list of items"}, keys) == [f"{key} (on the held list of items) is named in {SLUG}/{where}"], how
        assert found(folder, {other: "on the held list of items"}, keys) == [f"{key} is named in {SLUG}/{where} outside the fields that name items"], how  # (not held: a key of the catalog outside the key fields)
        assert found(folder, {}, keys_of(folder)) == [], how  # (and a string that is no key of the catalog is nothing)


#: how a key is written by a hand or a tool that does not keep to the pattern: the case changed, the string padded
SPELLINGS = {"w178": ["W178", " w178"], "rlt-shadow-cloak": ["RLT-SHADOW-CLOAK", " rlt-shadow-cloak "]}


@pytest.mark.parametrize("where", ["robust.json", "runnerups/index.json"])
@pytest.mark.parametrize("key", sorted(SPELLINGS))
def test_the_backstop_reads_a_key_in_any_case_and_with_any_padding_as_the_key(tmp_path, where, key):
    """These two files have no field that names an item, so the backstop alone reads them, and a key written in another case or with spaces around it is the key to a reader that folds them. A held key in any
    spelling is refused, as a value and as the key of an object; so is a key of the catalog that is no held key; a string that spells no key of the catalog is none of the check's business."""
    folder = results_copy(tmp_path)
    path = folder / SLUG / where
    keys = keys_of(folder) | {key}
    for spelled in SPELLINGS[key]:
        for how, place in PLACINGS.items():
            edit(path, lambda d: d.__setitem__("a_note", place(spelled)["a_note"]))
            assert found(folder, {key: "on the held list of items"}, keys) == [f"{key} (on the held list of items) is named in {SLUG}/{where}"], (spelled, how)
            assert found(folder, {}, keys) == [f"{key} is named in {SLUG}/{where} outside the fields that name items"], (spelled, how)
            assert found(folder, {}, keys_of(folder)) == [], (spelled, how)  # (the control: the key is not the catalog's, so the string is no key)


@pytest.mark.parametrize("key", sorted(SPELLINGS))
def test_a_key_field_keeps_exact_equality_so_a_key_in_another_spelling_is_refused_as_unknown(tmp_path, key):
    """The key fields are read as the readers of the files read them: by the exact string. A spelling of a key of the catalog in one is no item, and is refused once, whether the key is held or not."""
    folder = results_copy(tmp_path)
    keys = keys_of(folder) | {key}
    for spelled in SPELLINGS[key]:
        edit(folder / SLUG / "defaults.json", lambda d: d["why"]["places"].__setitem__(1, {"key": spelled, "loss": 1.5}))
        problems = [problem for problem in found(folder, {}, keys) if "defaults.json" in problem]
        assert problems == [f"{spelled!r} is named in {SLUG}/defaults.json and is no item of the catalog"], spelled
        problems = [problem for problem in found(folder, {key: "on the held list of items"}, keys) if "defaults.json" in problem]
        assert f"{spelled!r} is named in {SLUG}/defaults.json and is no item of the catalog" in problems and f"{key} (on the held list of items) is named in {SLUG}/defaults.json" in problems, spelled


#: the key fields of the files of a trio, each with the way a test puts a string in it: the item list of a shard and of a runner-up file (the first of a row), the places of the defaults, the donors of the procs
KEY_FIELDS = {
    "the item list of a shard": ("wiki-own.json", lambda d, text: d["items"][0].__setitem__(0, text)),
    "the item list of a runner-up file": ("runnerups/melee.json", lambda d, text: d["items"][0].__setitem__(0, text)),
    "the places of the defaults": ("defaults.json", lambda d, text: d["why"]["places"].__setitem__(1, {"key": text, "loss": 1.5})),
    "the donors of the procs": ("engine-l50.json", lambda d, text: d.__setitem__("procs", {"donors": [["P", text, [], [], 0, 0]], "effects": [], "socket_tier": 1})),
}


@pytest.mark.parametrize("field", sorted(KEY_FIELDS))
@pytest.mark.parametrize("key", sorted(SPELLINGS))
def test_every_key_field_is_read_by_the_exact_string_whatever_the_backstop_counts_for_it(tmp_path, field, key):
    """The backstop counts a key field's string under the key it folds to, so that a key is not named twice for one string; the field itself is still read by equality. A key field that holds a key of the catalog
    in another case or with space around it (``W178``, `` w178``) is refused as no item of the catalog, whether the key is held or not, in every key field of a trio; and the same key written exactly outside the fields
    is one more string than the fields account for, so it is refused as well (the field's own spelling does not pay for it)."""
    where, put = KEY_FIELDS[field]
    file, folder = f"{SLUG}/{where}", results_copy(tmp_path)
    keys = keys_of(folder) | {key}

    def problems_of(held):
        return [problem for problem in found(folder, held, keys) if file in problem]

    for spelled in SPELLINGS[key]:
        unknown = f"{spelled!r} is named in {file} and is no item of the catalog"
        edit(folder / SLUG / where, lambda d: put(d, spelled))
        assert problems_of({}) == [unknown], (spelled, field)
        problems = problems_of({key: "on the held list of items"})
        assert unknown in problems and f"{key} (on the held list of items) is named in {file}" in problems, (spelled, field)
        edit(folder / SLUG / where, lambda d: d.__setitem__("a_note", key))  # (the key written exactly, outside the fields, beside the spelling in the field)
        assert sorted(problems_of({})) == sorted([unknown, f"{key} is named in {file} outside the fields that name items"]), (spelled, field)
        edit(folder / SLUG / where, lambda d: d.__delitem__("a_note"))


def test_the_item_table_is_read_for_the_level_of_a_held_item_and_for_a_record_the_catalog_does_not_have(tmp_path):
    folder = results_copy(tmp_path)
    table = load(folder / "items.json")
    record = next(r for r in table["items"] if r["evidence"]["level"] in ("strict", "wiki"))
    key = record.get("key") or f"w{record['id']}"
    assert f"{key} (on the held list of items) is {record['evidence']['level']} in the item table" in found(folder, {key: "on the held list of items"})
    items = ItemTable(folder / "items.json")
    items.add({"id": 88888888, "name": "Invented", "slots": ["HEAD"], "stats": {}, "weight10": 1, "tier_rule": "drop", "evidence": {"level": "wiki"}})
    items.save()
    assert "'w88888888' is named in items.json and is no item of the catalog" in found(folder, keys=keys_of(results_copy(tmp_path, "keys")))


def test_a_file_that_cannot_be_read_is_refused_naming_it(tmp_path):
    folder = results_copy(tmp_path)
    (folder / SLUG / "defaults.json").write_text("{", encoding="utf-8")
    assert f"{SLUG}/defaults.json cannot be read (JSONDecodeError)" in found(folder)


# ---- the build runs the check before it packs -------------------------------------------------------------------------------------------------------


def build_the_copy(world, tmp_path, copy, monkeypatch, **over):  # noqa: F811
    """Build in the very copy that the test edited, and show that the build was given that root: a test of a refusal that built another copy would pass for the wrong reason."""
    roots: list[Path] = []
    real = release.build_release

    def spy(**kw):
        roots.append(Path(kw["root"]))
        return real(**kw)

    monkeypatch.setattr(release, "build_release", spy)
    try:
        return build(world, tmp_path, name=copy.root.name, **over)
    finally:
        assert roots == [copy.root]


def test_a_release_whose_catalog_has_a_held_item_at_wiki_level_is_refused_before_any_hour_is_spent(world, tmp_path, monkeypatch):  # noqa: F811
    copy = clone(world, tmp_path)
    shard = ShardFile(copy.results / TRIOS[0] / "wiki-own.json")
    key = next(key for key in shard.kit(shard.doc["scenarios"][0]) if key is not None)
    (copy.root / "rules").mkdir(exist_ok=True)
    (copy.root / "rules" / "held.json").write_text(json.dumps({"version": "2026-12-04", "zones": [], "items": [{**ENTRY, "key": key, "name": "Invented"}]}), encoding="utf-8")
    with pytest.raises(ReleaseRefused, match=rf"the public catalog has 1 item at wiki or strict level that the held list keeps out of every kit .*: {key} \(on the held list of items\) is wiki"):
        build_the_copy(world, tmp_path, copy, monkeypatch)
    nothing_left(copy.root)


def test_a_release_whose_kit_holds_an_item_of_the_list_is_refused_and_nothing_is_packed(world, tmp_path, monkeypatch):  # noqa: F811
    """The check of the kits stands on its own: the catalog check, which would refuse this world first (the item is at wiki level in it), is switched off to reach it."""
    monkeypatch.setattr(release, "check_held_items_hidden", lambda document, held: len(document["items"]))
    copy = clone(world, tmp_path)
    shard = ShardFile(copy.results / TRIOS[0] / "wiki-own.json")
    key = next(key for key in shard.kit(shard.doc["scenarios"][0]) if key is not None)
    (copy.root / "rules").mkdir(exist_ok=True)
    (copy.root / "rules" / "held.json").write_text(json.dumps({"version": "2026-12-04", "zones": [], "items": [{**ENTRY, "key": key, "name": "Invented"}]}), encoding="utf-8")
    with pytest.raises(ReleaseRefused, match=rf"names an item that the held list keeps out of every kit, or one that the catalog does not have \(\d+ found, one for each item and file\): {key} \(on the held list of items\) is in a kit of {TRIOS[0]}/"):
        build_the_copy(world, tmp_path, copy, monkeypatch)
    nothing_left(copy.root)


def test_a_checkout_with_no_held_list_cannot_make_a_release_and_nothing_is_packed(world, tmp_path, monkeypatch):  # noqa: F811
    copy = clone(world, tmp_path)
    (copy.root / "rules" / "held.json").unlink()
    with pytest.raises(ReleaseRefused, match=r"the checkout has no rules/held\.json"):
        build_the_copy(world, tmp_path, copy, monkeypatch)
    nothing_left(copy.root)


def test_a_release_whose_kits_hold_none_of_the_list_is_built_and_says_how_many_kits_it_read(world, tmp_path):  # noqa: F811
    copy = clone(world, tmp_path)
    (copy.root / "rules").mkdir(exist_ok=True)
    (copy.root / "rules" / "held.json").write_text(json.dumps({"version": "2026-12-04", "zones": [], "items": [{**ENTRY, "key": "w9017", "name": "Test Rho Mask"}]}), encoding="utf-8")  # (an item of the catalog that is hidden in it and in no kit)
    _copy, result, lines = build(world, tmp_path)
    assert result.trios == 2 and any(re.search(r"check: [\d,]+ kits and [\d,]+ files read, none names one of the 1 items the held list keeps out of every kit or an item the catalog does not have", line) for line in lines)


# ---- the real catalog ----------------------------------------------------------------------------------------------------------------------------


def test_the_catalog_gives_the_same_items_to_the_release_check_as_to_the_ladder_in_both_directions(catalog, held, ladder, base_rules, base_derived, tmp_path):
    """The release refuses a kit with an item that ``release.held_items`` names, read from the sources of the catalog with the ladder's own functions; the ladder judges the items one by one. With
    the patched table and the era tags read as in era (the checkout's hand lists, here a copy with the tags moved, are the era the release reads) they must agree. (a) Every wearable that is at wiki
    or strict level with the zones off the list and is not with the list on is named (with the keys off as well, the keys). (b) No item that is named is at wiki or strict level with the list on."""
    flagged = flagged_of(PATCHED_TABLE)
    live = release.held_items(base_rules, base_derived, {"items": catalog})  # (the rules of the base: the tags out of era, and the client table of today)
    assert live and not [key for key in live if next(i for i in catalog if i["key"] == key)["evidence"]["level"] in ("strict", "wiki")]  # (b, the committed catalog)
    for name, eras in (("K", EXPANSION_ERAS), ("K+E", EXPANSION_ERAS + EPIC_ERAS), ("K+E+C", EXPANSION_ERAS + EPIC_ERAS + CHARDOK_ERAS)):
        rules = rules_at_the_base(tmp_path / name / "rules")
        (rules / "hand-lists.json").write_text(json.dumps(hand_data_with(ladder, era_in=eras)), encoding="utf-8")
        named = release.held_items(rules, base_derived, {"items": catalog})
        by_zones = {key for key, why in named.items() if why.startswith("held by its zones")}
        by_era = {key for key, why in named.items() if "by its era tag" in why}
        assert by_zones and by_era and set(named) - by_zones - by_era <= set(held.items)
        hand = hand_with(ladder, era_in=eras)
        context = context_of(catalog, ladder, flagged=flagged, hand=hand, held=held)  # (the ladder's own context: the patched table has every held id flagged, as the release check counts them)
        assert by_era == {item["key"] for item in catalog if ev.held_by_era(item, context)}, name  # (both ways: the release names every item that the ladder holds by its era tag, and no other)
        assert by_zones == {item["key"] for item in catalog if ev.held_by_zones(item, context)}, name  # (and by its zones)
        with_the_list = classified(catalog, ladder, flagged=flagged, hand=hand, held=held)
        zones_off = classified(catalog, ladder, flagged=flagged, hand=hand, held=ev.HeldLists(items=held.items))
        all_off = classified(catalog, ladder, flagged=flagged, hand=hand, held=ev.HeldLists())
        out_by_zones = wiki_wearables(catalog, zones_off) - wiki_wearables(catalog, with_the_list)
        out_by_the_list = wiki_wearables(catalog, all_off) - wiki_wearables(catalog, with_the_list)
        assert len(out_by_zones) > 100 and out_by_zones <= by_zones, (name, sorted(out_by_zones - by_zones)[:10])  # (a)
        assert out_by_zones < out_by_the_list <= set(named), (name, sorted(out_by_the_list - set(named))[:10])
        assert [key for key in named if with_the_list[key]["level"] in ("strict", "wiki")] == [], name  # (b)
        print(f"[{name}] named by the zones {len(by_zones)}, with the keys {len(named)}; wearables out by the zones {len(out_by_zones)}, by the whole list {len(out_by_the_list)}")


LISTED_ERAS = ("Kunark Era", "Chardok Era", "Chardok Revamp Era")
#: by era set: the items the release names, the items with a listed tag that it does not name (those have an open source), and how many of those a lift raises (all of them); a fact about the live files
PINNED_LIFTS = {"K": (1683, 74, 74), "K+E": (1647, 96, 96), "K+E+C": (1647, 96, 96)}


@pytest.mark.parametrize(
    ("name", "eras"),
    [("K", EXPANSION_ERAS), ("K+E", EXPANSION_ERAS + EPIC_ERAS), ("K+E+C", EXPANSION_ERAS + EPIC_ERAS + CHARDOK_ERAS)],
)
def test_a_report_a_seen_key_and_a_listing_on_every_item_the_release_names_leave_none_out_of_hidden_and_a_lift_raises_only_an_item_with_an_open_source(catalog, ladder, held, base_derived, tmp_path, name, eras):
    """The release names the items that no kit may hold; the ladder must keep each of them hidden under every kind of lift, in each era set. The items that carry a tag of the list's eras and are
    not named are the ones with an open source: a lift may raise those, and only those."""
    rules = rules_at_the_base(tmp_path / "rules")
    (rules / "hand-lists.json").write_text(json.dumps(hand_data_with(ladder, era_in=eras)), encoding="utf-8")
    named = release.held_items(rules, base_derived, {"items": catalog})
    hand, flagged, everything = hand_with(ladder, era_in=eras), flagged_of(PATCHED_TABLE), {item["key"] for item in catalog}
    listed = {ev.era_key(tag) for tag in LISTED_ERAS}
    tagged = [item for item in catalog if listed & {ev.era_key(tag) for tag in item["era_tags"]} and item["key"] not in named]
    assert (len(named), len(tagged)) == PINNED_LIFTS[name][:2], name  # (the items that the release names and the items with a listed tag that it does not: a count that moves says so)
    for lift in ("community_keys", "seen_keys", "catalog_keys_allowed"):
        results = classified(catalog, ladder, flagged=flagged, hand=hand, held=held, **{lift: everything})
        assert [key for key in named if results[key]["level"] != "hidden"] == [], (name, lift)  # (an item that was out already keeps the reasons it had: only the level is asked)
        context = context_of(catalog, ladder, flagged=flagged, hand=hand, held=held, **{lift: everything})
        raised = [item for item in tagged if results[item["key"]]["level"] != "hidden"]
        assert [item["key"] for item in raised if not any(code.startswith("live-source:") for code in ev._signals(item, context, None)[1])] == [], (name, lift)
        assert len(raised) == PINNED_LIFTS[name][2], (name, lift)  # (a lift raises these, all of them with an open source: a test that finds none would pass on an empty list)
        print(f"[{name}] {lift}: {len(named)} named, all hidden; {len(raised)} of {len(tagged)} other items with a listed tag are raised, each with an open source")


def test_the_readers_of_the_catalogs_provenance_take_the_record_of_the_held_list_with_its_content_hash(held, tmp_path):
    """The release check reads the provenance of the public catalog for the list of reports and for the pages of EQ Legends Tools, and the results diff and the release pointer go by the catalog file's own hash.
    The record of the held list is none of those: it holds the hash of what the list holds, a note of what that is and the list's version, and every reader accepts it. A guard: the readers never read it."""
    document = load_strict(REPO / "derived" / "catalog.json")
    record = {"file": "rules/held.json", "sha256": held_content_sha256(held), "hash_of": HELD_HASH_OF, "date": "2026-12-04"}
    named = {each["file"] for each in document["provenance"]["inputs"]}
    pages = [{"file": eqlegendstools.zone_url(zone), "sha256": "00" * 32, "date": "2026-12-11"} for zone in eqlegendstools.ZONES if eqlegendstools.zone_url(zone) not in named]  # (the zone pages that the committed catalog does not name yet: the check wants every one)
    inputs = sorted([*document["provenance"]["inputs"], record, *pages], key=lambda each: each["file"])
    with_the_record = {**document, "provenance": {**document["provenance"], "inputs": inputs}}
    rules = tmp_path / "rules"
    shutil.copytree(REPO / "rules", rules)
    release.check_eqlegendstools_source(rules, with_the_record)
    assert release.read_community(rules, with_the_record) == {"reports": [], "retracted": []}
    assert release.held_items(rules, REPO / "derived", with_the_record) == release.held_items(rules, REPO / "derived", document)
