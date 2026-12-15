"""The spoiler filter's set of new items: which catalog items count as new, and the one small file that gives the browser their keys.

The definition is ``pipeline/trioforge/site/new_content.json`` (committed, in the site layer: the build reads it and no fixture). An item is new when a place it has (a drop, a foraging place, a vendor, the zone of
the giver of a quest that gives it) is in a zone of a group, or has one of the group's wiki zone names, when its key is one a group lists, or when it carries a wiki era tag a group names. The tests here use small
invented catalogs; the last ones read the live catalog and say so.
"""

from __future__ import annotations

import gzip
import json
from collections import Counter
from pathlib import Path

import pytest

import test_evidence

from trioforge.data import evidence
from trioforge.site import data, newitems

REPO = Path(__file__).resolve().parents[2]
HELD_FIXTURE = REPO / "fixtures" / "held-zones" / "held-2026-12-04.json"
DEFINITION = REPO / "pipeline" / "trioforge" / "site" / "new_content.json"


def item(key: str, *, drops=(), sold=(), quests=(), foraged=(), eras=(), name: str | None = None, labels=()) -> dict:
    return {
        "key": key,
        "name": name or f"Item {key}",
        "era_tags": list(eras),
        "sources": {
            "drops": [{"zone": zone, "npcs": []} for zone in drops],
            "foraged": [{"zone": zone} for zone in foraged],
            "sold_by": [{"zone": zone, "npc": "a merchant"} for zone in sold],
            "quests": list(quests),
            "quest_labels": [{"title": title, "label": label} for title, label in labels],
            "crafted": [],
        },
    }


ALIASES = {  # (the keys are the normalized wiki names: no leading "the")
    "field of bone": (78,),
    "cabilis": (82, 106),
    "kaesora": (88,),
    "nektropos castle": (28,),
    "overthere": (93,),
    "befallen": (36,),
}


def quest_table() -> evidence.QuestTable:
    return evidence.QuestTable(
        [
            evidence.Quest(title="A Kaesora Errand", giver="a clerk", zone="Kaesora", era="Kunark Era", rewards=("Clerk's Token",)),
            evidence.Quest(title="A Befallen Errand", giver="a ghoul", zone="Befallen", era="Classic Era", rewards=("Ghoul Token",)),
        ]
    )


def made(items: list[dict], definition: newitems.Definition | None = None):
    return newitems.new_items(items, definition or newitems.load_definition(), ALIASES, quest_table())


# ---- the definition ---------------------------------------------------------------------------------------------------------------------------------


def test_the_definition_holds_the_zones_and_keys_of_the_held_list():
    fixture = json.loads(HELD_FIXTURE.read_text(encoding="utf-8"))
    group = newitems.load_definition().group("Rulers of Kunark")
    assert [(z["id"], z["name"]) for z in json.loads(DEFINITION.read_text(encoding="utf-8"))["groups"][0]["zones"]] == [(z["id"], z["name"]) for z in fixture["zones"]]
    assert group.zone_ids == frozenset(z["id"] for z in fixture["zones"])
    assert len(group.zone_ids) == 27
    assert group.keys == frozenset(i["key"] for i in fixture["items"])
    assert len(group.keys) == 69


def test_the_definition_names_the_expansion_its_date_and_the_epic_tags():
    group = newitems.load_definition().group("Rulers of Kunark")
    assert group.date == "2026-12-08"
    assert group.era_tags == frozenset({"Epics Era", "EpicQuests Era"})
    # the era tags of the held list (Kunark Era and its two revamps) are not the definition's: an old-world item with only that tag is not new
    assert "Kunark Era" not in group.era_tags


def test_the_definition_has_nektropos_castle_as_a_group_of_its_own():
    definition = newitems.load_definition()
    assert [group.name for group in definition.groups] == ["Rulers of Kunark", "Nektropos Castle"]
    nek = definition.group("Nektropos Castle")
    assert nek.zone_ids == frozenset({28})
    assert nek.zone_names == frozenset({evidence.zkey("Nektropos Undercrofts")})
    assert nek.keys == frozenset() and nek.era_tags == frozenset()


def test_the_definition_json_has_the_keys_in_the_order_of_the_fixture():
    fixture = json.loads(HELD_FIXTURE.read_text(encoding="utf-8"))
    assert json.loads(DEFINITION.read_text(encoding="utf-8"))["groups"][0]["keys"] == [i["key"] for i in fixture["items"]]


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda d: d.update(groups=[]), "groups"),
        (lambda d: d["groups"][0].update(name=""), "name"),
        (lambda d: d["groups"][1].update(name=d["groups"][0]["name"]), "twice"),
        (lambda d: d["groups"][0].update(date="12/08/2026"), "date"),
        (lambda d: d["groups"][0]["zones"].append({"id": "x", "name": "y"}), "zone"),
        (lambda d: d["groups"][0]["zones"].append(d["groups"][0]["zones"][0]), "twice"),
        (lambda d: d["groups"][0]["keys"].append("Not A Key"), "key"),
        (lambda d: d["groups"][0]["keys"].append(d["groups"][0]["keys"][0]), "twice"),
        (lambda d: d["groups"][0].update(era_tags=["", "Epics Era"]), "era"),
        (lambda d: d["groups"][0].update(unknown=1), "unknown"),
    ],
)
def test_a_definition_that_is_not_in_shape_is_refused(tmp_path, change, message):
    document = json.loads(DEFINITION.read_text(encoding="utf-8"))
    change(document)
    path = tmp_path / "new_content.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(newitems.NewItemsError, match=message):
        newitems.load_definition(path)


# ---- which items are new ----------------------------------------------------------------------------------------------------------------------------


def test_a_drop_in_a_zone_of_the_expansion_makes_an_item_new():
    found = made([item("w1", drops=["The Field of Bone"]), item("w2", drops=["Befallen"])])
    assert set(found) == {"w1"}
    assert found["w1"] == (newitems.Reason("Rulers of Kunark", "zone"),)


def test_a_vendor_and_a_foraging_place_in_those_zones_count_as_places():
    found = made([item("w1", sold=["Kaesora"]), item("w2", foraged=["The Overthere"])])
    assert set(found) == {"w1", "w2"}


def test_a_name_is_matched_after_the_shared_normalization_and_by_any_of_its_ids():
    found = made([item("w1", drops=["  the FIELD of bone "]), item("w2", drops=["Cabilis"])])
    assert set(found) == {"w1", "w2"}  # (Cabilis is zones 82 and 106 at once, and 82 is Cabilis West of the expansion)


def test_the_zone_of_the_giver_of_a_quest_that_gives_the_item_makes_it_new():
    found = made([item("w1", quests=["A Kaesora Errand"]), item("w2", quests=["A Befallen Errand"])])
    assert set(found) == {"w1"}
    assert set(made([item("w3", name="Clerk's Token")])) == {"w3"}  # (a quest that rewards the item, by its name)
    assert set(made([item("w4", name="Ghoul Token")])) == set()


def test_a_quest_link_label_finds_the_quest_as_the_ladder_does():
    assert set(made([item("w1", labels=[("Elsewhere", "A Kaesora Errand")])])) == {"w1"}


def test_a_name_that_two_items_have_never_finds_a_quest_by_reward():
    twin = [item("w1", name="Clerk's Token"), item("w2", name="Clerk's Token")]
    assert made(twin) == {}


def test_a_place_that_is_in_no_zone_of_a_group_does_not_count():
    assert made([item("w1", drops=["Befallen"], sold=["Nowhere At All"])]) == {}


# an item that can also be had in an older zone was there before the release: it stays shown. A place the zone table does not know is no older zone.


def test_an_item_that_is_dropped_in_the_zones_of_the_expansion_alone_is_new():
    found = made([item("w1", drops=["Kaesora", "The Overthere"], sold=["The Field of Bone"])])
    assert found == {"w1": (newitems.Reason("Rulers of Kunark", "zone"),)}


def test_an_item_that_is_also_had_in_an_older_zone_stays_shown():
    mixed = [
        item("w1", drops=["Kaesora", "Befallen"]),  # (a drop in each)
        item("w2", drops=["Kaesora"], sold=["Befallen"]),  # (a vendor in an older zone)
        item("w3", drops=["Kaesora"], foraged=["Befallen"]),
        item("w4", drops=["Kaesora"], quests=["A Befallen Errand"]),  # (the giver of a quest that gives it is in an older zone)
        item("w5", quests=["A Kaesora Errand"], sold=["Befallen"]),
    ]
    assert made(mixed) == {}


def test_a_place_that_the_zone_table_does_not_know_is_ignored_and_neither_hides_nor_shows():
    found = made([item("w1", drops=["Kaesora", "these comments"]), item("w2", drops=["these comments"]), item("w3", drops=["Befallen", "these comments"])])
    assert set(found) == {"w1"}  # (w1 has a place in the zones and no place in an older zone; w2 has no place in the zones; w3 has an older one)


def test_the_definition_names_the_places_that_say_anywhere():
    assert newitems.load_definition().anywhere == frozenset({"various", "various zones"})


def test_an_item_that_a_page_says_is_had_in_various_zones_stays_shown_with_a_place_in_the_expansion():
    found = made([item("w1", drops=["Kaesora", "Various"]), item("w2", drops=["Kaesora"], sold=["Various Zones"]), item("w3", drops=["Kaesora"]), item("w4", drops=["Various"])])
    assert set(found) == {"w3"}  # (w1 and w2 can be had anywhere: shown; w4 has no place in the zones)


def test_an_anywhere_name_is_no_unknown_name_and_a_name_that_is_not_in_the_list_still_is():
    seen: Counter[str] = Counter()
    newitems.new_items([item("w1", drops=["Kaesora", "Various"]), item("w2", drops=["Kaesora", "these comments"])], newitems.load_definition(), ALIASES, quest_table(), unknown=seen)
    assert seen == Counter({"these comments": 1})


@pytest.mark.parametrize(
    "change, message",
    [
        (lambda d: d.update(anywhere="various"), "anywhere"),
        (lambda d: d.update(anywhere=["various", ""]), "anywhere"),
        (lambda d: d.update(anywhere=["various", "Various"]), "twice"),
    ],
)
def test_a_list_of_anywhere_names_that_is_not_in_shape_is_refused(tmp_path, change, message):
    document = json.loads(DEFINITION.read_text(encoding="utf-8"))
    change(document)
    path = tmp_path / "new_content.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(newitems.NewItemsError, match=message):
        newitems.load_definition(path)


def test_nektropos_castle_with_an_older_zone_stays_shown_and_with_the_expansion_is_new_through_both():
    assert made([item("w1", drops=["Nektropos Castle", "Befallen"]), item("w2", drops=["Nektropos Undercrofts", "Befallen"])]) == {}
    found = made([item("w3", drops=["Nektropos Castle", "Kaesora"])])
    assert found == {"w3": (newitems.Reason("Rulers of Kunark", "zone"), newitems.Reason("Nektropos Castle", "zone"))}


def test_the_unknown_names_that_decided_an_item_are_counted_once_for_each_item_that_the_rule_hides():
    seen: Counter[str] = Counter()
    items = [
        item("w1", drops=["Kaesora", "these comments"]),
        item("w2", drops=["Overthere", "these comments", "Nowhere At All"]),
        item("w3", drops=["Befallen", "these comments"]),  # (shown by its older zone: the unknown name decided nothing)
        item("w4", drops=["these comments"]),  # (no place in the zones: nothing to decide)
    ]
    found = newitems.new_items(items, newitems.load_definition(), ALIASES, quest_table(), unknown=seen)
    assert set(found) == {"w1", "w2"}
    assert seen == Counter({"these comments": 2, "nowhere at all": 1})  # (by the normalized name)


def test_an_item_with_only_the_kunark_era_tag_is_not_new():
    assert made([item("w1", eras=["Kunark Era"], drops=["Befallen"]), item("w2", eras=["Kunark Era", "Chardok Era"])]) == {}


def test_the_class_epic_tags_make_an_item_new_whatever_its_places():
    found = made([item("w1", eras=["Epics Era"]), item("w2", eras=["EpicQuests Era", "Classic Era"], drops=["Befallen"])])
    assert found == {
        "w1": (newitems.Reason("Rulers of Kunark", "epic"),),
        "w2": (newitems.Reason("Rulers of Kunark", "epic"),),
    }


def test_a_listed_key_makes_an_item_new_whatever_its_places():
    key = sorted(newitems.load_definition().group("Rulers of Kunark").keys)[0]
    found = made([item(key, drops=["Befallen"])])
    assert found == {key: (newitems.Reason("Rulers of Kunark", "listed"),)}


def test_nektropos_castle_is_new_by_its_zone_id_and_the_undercrofts_by_their_wiki_name():
    found = made([item("w1", drops=["Nektropos Castle"], eras=["Classic Era"]), item("w2", drops=["Nektropos Undercrofts"], eras=["Classic Era"]), item("w3", drops=["Nektropos Hall"])])
    assert found == {
        "w1": (newitems.Reason("Nektropos Castle", "zone"),),
        "w2": (newitems.Reason("Nektropos Castle", "zone"),),
    }


def test_an_item_that_is_new_for_several_reasons_has_them_all_in_order():
    key = sorted(newitems.load_definition().group("Rulers of Kunark").keys)[0]
    found = made([item(key, drops=["The Field of Bone", "Nektropos Castle"], eras=["Epics Era"])])
    assert found[key] == (
        newitems.Reason("Rulers of Kunark", "zone"),
        newitems.Reason("Rulers of Kunark", "listed"),
        newitems.Reason("Rulers of Kunark", "epic"),
        newitems.Reason("Nektropos Castle", "zone"),
    )


def test_a_catalog_item_with_sources_that_are_missing_or_null_is_read_as_having_none():
    bare = {"key": "w1", "name": "Bare", "era_tags": None, "sources": None}
    nothing = {"key": "w2", "name": "Nothing"}
    assert made([bare, nothing]) == {}


def test_a_catalog_item_in_a_shape_that_cannot_be_read_is_refused_and_not_skipped():
    with pytest.raises(newitems.NewItemsError, match="w1"):
        made([{"key": "w1", "name": "Bad", "sources": {"drops": "Kaesora"}}])


# ---- the file the browser reads ---------------------------------------------------------------------------------------------------------------------


CREDIT = data.Credit(release="data-2026-12-12", license="CC BY-SA 4.0", attribution="Item data adapted from the wiki.")


def test_the_file_is_the_credit_of_every_data_file_and_the_sorted_keys():
    text = newitems.spoilers_json({"w9", "w10", "rsword"}, CREDIT)
    document = json.loads(text)
    assert list(document) == ["v", "release", "license", "attribution", "keys"]  # (the fields every data file of the site starts with)
    assert document == {"v": 1, "release": "data-2026-12-12", "license": "CC BY-SA 4.0", "attribution": "Item data adapted from the wiki.", "keys": ["rsword", "w10", "w9"]}
    assert text.endswith("\n") and ", " not in text and ": " not in text  # (compact: one small file)


def test_a_key_the_browser_would_not_read_is_refused():
    with pytest.raises(newitems.NewItemsError, match="key"):
        newitems.spoilers_json({"W 1"}, CREDIT)


# ---- the live catalog (these read derived/catalog.json, rules/zone-aliases.json and derived/quests.json) -----------------------------------------------


@pytest.fixture(scope="module")
def live():
    items = json.loads((REPO / "derived" / "catalog.json").read_text(encoding="utf-8"))["items"]
    aliases = evidence.load_aliases(REPO / "rules" / "zone-aliases.json")
    quests = evidence.QuestTable.from_data(json.loads((REPO / "derived" / "quests.json").read_text(encoding="utf-8")), "quests.json")
    hand = evidence.load_hand_lists(REPO / "rules" / "hand-lists.json")
    return items, newitems.new_items(items, newitems.load_definition(), aliases, quests, overridden=frozenset(hand.source_overrides))


def by(live, group: str, kind: str) -> set[str]:
    return {key for key, reasons in live[1].items() if newitems.Reason(group, kind) in reasons}


def test_the_live_catalog_holds_every_listed_key_and_all_four_reasons(live):
    items, found = live
    keys = {i["key"] for i in items}
    listed = newitems.load_definition().group("Rulers of Kunark").keys
    assert listed <= keys and listed <= by(live, "Rulers of Kunark", "listed")
    assert len(by(live, "Rulers of Kunark", "zone")) > 1000
    assert len(by(live, "Rulers of Kunark", "epic")) > 100
    assert len(by(live, "Nektropos Castle", "zone")) >= 60
    assert set(found) <= keys


def test_the_live_nektropos_items_carry_the_classic_tag_and_the_zone_is_what_makes_them_new(live):
    items, _ = live
    byk = {i["key"]: i for i in items}
    nek = by(live, "Nektropos Castle", "zone")
    assert nek and all("Classic Era" in byk[k]["era_tags"] for k in nek)
    assert not nek & by(live, "Rulers of Kunark", "zone")


def test_the_live_set_is_the_places_of_the_ladder_that_are_all_in_the_zones_of_the_groups(live):
    """An item is new by a zone of a group when the places the ladder gives it (evidence._place_names) include one in the group's zones and every place of a zone that the zone table knows is in a zone of some group."""
    items, found = live
    aliases = evidence.load_aliases(REPO / "rules" / "zone-aliases.json")
    quests = evidence.QuestTable.from_data(json.loads((REPO / "derived" / "quests.json").read_text(encoding="utf-8")), "quests.json")
    hand = evidence.load_hand_lists(REPO / "rules" / "hand-lists.json")  # (the live hand lists: the filter reads quests as the ladder does, source overrides included)
    ctx = evidence.context_for(items, flagged=(), aliases=aliases, hand=hand, quests=quests, held=evidence.HeldLists())
    definition = newitems.load_definition()
    every_id = set().union(*(group.zone_ids for group in definition.groups))
    every_name = set().union(*(group.zone_names for group in definition.groups))
    for group in definition.groups:
        expected = set()
        for i in items:
            names = [evidence.zkey(name) for name in evidence._place_names(i, ctx)]
            ids = {name: set(aliases.get(name, ())) for name in names}
            here = any(ids[name] & group.zone_ids or name in group.zone_names for name in names)
            elsewhere = any((ids[name] and not (ids[name] & every_id) and name not in every_name) or name in definition.anywhere for name in names)  # (a zone the table knows that no group has, or a place that says anywhere)
            if here and not elsewhere:
                expected.add(i["key"])
        assert by(live, group.name, "zone") == expected, group.name


def test_no_live_item_with_a_drop_a_vendor_or_a_foraging_place_in_an_older_zone_is_new_by_a_zone(live):
    items, _ = live
    aliases = evidence.load_aliases(REPO / "rules" / "zone-aliases.json")
    every_id = set().union(*(group.zone_ids for group in newitems.load_definition().groups))
    byk = {i["key"]: i for i in items}
    wrong = []
    for key in by(live, "Rulers of Kunark", "zone") | by(live, "Nektropos Castle", "zone"):
        for kind in ("drops", "foraged", "sold_by"):
            for entry in byk[key]["sources"].get(kind) or ():
                ids = set(aliases.get(evidence.zkey(entry.get("zone") or ""), ()))
                if ids and not ids & every_id:
                    wrong.append((key, entry["zone"]))
    assert not wrong, wrong[:5]
    # the items that were had in the old world and in a zone of the expansion as well (a torch, a short sword, a leather belt...) are shown
    old_and_new = [i for i in items if i["name"] in ("Torch", "Short Sword", "Small Lantern", "Leather Belt", "Bronze Breastplate", "Silver Earring", "Copper Amulet")]
    assert old_and_new and not any(newitems.Reason("Rulers of Kunark", "zone") in live[1].get(i["key"], ()) and any(
        set(aliases.get(evidence.zkey(e.get("zone") or ""), ())) and not set(aliases.get(evidence.zkey(e.get("zone") or ""), ())) & every_id for k in ("drops", "sold_by", "foraged") for e in i["sources"].get(k) or ()
    ) for i in old_and_new)


def test_the_changelog_names_no_new_item(live):
    """The changelog is a page of the site that the filter leaves alone (it has no marks), so it may not name an item that the filter hides: it says "the monk's epic", not the name."""
    import re

    items, found = live
    text = (REPO / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    names = sorted({i["name"] for i in items if i["key"] in found and len(i["name"]) > 5})
    named = [name for name in names if re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text)]
    assert named == []


def test_the_file_of_the_live_set_stays_small(live):
    _, found = live
    text = newitems.spoilers_json(set(found), CREDIT)
    assert len(text.encode()) < 32 * 1024
    assert len(gzip.compress(text.encode())) < 12 * 1024


def test_the_quests_of_an_item_with_a_source_override_are_found_as_the_ladder_finds_them():
    """The ladder gives an item with an entry in ``source_overrides`` no quest by reward (the entry gives its sources whole), and the filter's copy of the lookup does the same: with a quest that names the item as a
    reward in East Commonlands and an entry that makes it a drop in Chardok, the item is a place in Chardok and no other, for the ladder and for the filter."""
    quests = evidence.QuestTable([evidence.Quest(title="A Commons Errand", giver="a clerk", zone="East Commonlands", era="Classic Era", rewards=("Zorblax Cord",))])
    plain = {"key": "w4", "name": "Zorblax Cord", "sources": {"drops": [{"zone": "Chardok", "npcs": []}], "sold_by": [], "quests": [], "crafted": []}}
    hand = evidence.HandLists.from_data(
        {**test_evidence.hand_data(), "source_overrides": [{"key": "w4", "name": "Zorblax Cord", "note": "x", "seal": "player", "source": [{"kind": "private-player", "ref": "maintainer's private observation"}], "date": "2026-12-14", "sources": plain["sources"]}]}
    )
    context = evidence.context_for([plain], flagged=(), aliases={}, hand=hand, quests=quests, held=evidence.HeldLists())
    ambiguous = evidence.ambiguous_names([plain])
    assert evidence._place_names(plain, context) == ["Chardok"]  # noqa: SLF001 (the ladder)
    assert newitems.places(plain, quests, ambiguous, frozenset(hand.source_overrides)) == ["Chardok"]
    assert newitems.places(plain, quests, ambiguous) == ["Chardok", "East Commonlands"]  # (an item with no entry has the quest that names it as a reward)
    other = {**plain, "key": "w5"}
    assert newitems.places(other, quests, ambiguous, frozenset(hand.source_overrides)) == ["Chardok", "East Commonlands"]  # (an entry is for its own item)
