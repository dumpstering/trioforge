"""What the LIVE held list (``rules/held.json``) and the live era lists hold since the expansion counts.

The tests of the mechanism (``test_held_data.py`` and the others that read ``held_helpers.py``) are about the list as it was from 2026-12-04 to 2026-12-11, a committed copy with the 27 zones and the 69 keys. These
tests are the other half: each states a fact about the files as they are. The live list holds no zone and no era tag and two keys, ``w41`` (the old warrior epic blade) and ``w42`` (the druid epic scimitar), because no
number for either is confirmed since the expansion; and the hand lists read the tags of Rulers of Kunark and of the class epics as in era. The ladder is run in memory over the items of the committed catalog: the
catalog is made again on the day of a release, so its recorded evidence is no fact about these rules.
"""

from __future__ import annotations

import frozen
import pytest
from held_helpers import (
    CHARDOK_ERAS,
    EPIC_ERAS,
    EXPANSION_ERAS,
    EXPANSION_ZONES,
    HELD_AT_THE_BASE,
    REPO,
    catalog,  # noqa: F401 (the fixtures)
    classified,
    flagged_of,
    live_catalog,  # noqa: F401 (the fixtures)
    table,  # noqa: F401
)
from held_notes import LiveWorld, kept_note_problems

from trioforge.data import evidence as ev
from trioforge.data.catalog import held_content_sha256
from trioforge.data.jsonio import load_strict

LIVE = REPO / "rules" / "held.json"
KEPT = ("w41", "w42")
VEESHANS_PEAK = 108  # (the client's zone id)
FIVE_TAGS = EXPANSION_ERAS + EPIC_ERAS + CHARDOK_ERAS


@pytest.fixture(scope="module")
def live_held(table):  # noqa: F811
    return ev.load_held_lists(LIVE, zone_ids=[zone["id"] for zone in table])


@pytest.fixture(scope="module")
def live_ladder(table):  # noqa: F811
    """What the ladder reads besides the items and the flags, from the live files: the alias table, the hand lists and the quest table."""
    return {
        "aliases": ev.load_aliases(REPO / "rules" / "zone-aliases.json", zone_ids=[zone["id"] for zone in table]),
        "hand": load_strict(REPO / "rules" / "hand-lists.json"),
        "quests": ev.QuestTable.from_data(load_strict(REPO / "derived" / "quests.json"), "quests.json"),
    }


@pytest.fixture(scope="module")
def live_world(live_catalog, live_ladder, live_held, table):  # noqa: F811
    return LiveWorld(live_catalog, live_ladder, frozenset(zone["id"] for zone in table if zone["flagged"]), live_held)


# ---- what the list holds -----------------------------------------------------------------------------------------------------------------------


def test_the_live_list_holds_no_zone_and_no_era_tag_and_the_two_keys_that_stay_held(live_held):
    document = load_strict(LIVE)
    assert document["zones"] == [] and document["eras"] == [] and live_held.zones == {} and live_held.eras == frozenset()
    assert list(live_held.items) == list(KEPT) and [entry["name"] for entry in live_held.items.values()] == ["Jagged Blade of War", "Nature Walkers Scimitar"]
    assert all(entry["seal"] == "model" and entry["note"].strip() and entry["source"] for entry in live_held.items.values())


def test_the_version_of_the_live_list_and_the_hash_of_what_it_holds_move_together(live_held):
    """The version is the day a zone id, an era tag, an item key or a seal last changed (the same rule as for the list of the base, whose pin is in ``test_held_data.py``)."""
    assert (load_strict(LIVE)["version"], held_content_sha256(live_held)) == ("2026-12-12", "be53bd007ac8359e320d59078f0d36ddd6a225d19d7cb10cdf230485030ed7f7")
    assert all("2026-12-04" <= entry["date"] <= "2026-12-12" for entry in live_held.items.values())  # (the day a key went on the list: both went on with the list)


def test_the_notes_say_the_mechanism_stays_for_the_next_expansion_and_where_the_list_of_the_first_one_is_kept():
    notes = load_strict(LIVE)["notes"]
    assert "the mechanism stays for the next expansion" in notes[0] and "fixtures/held-zones/held-2026-12-04.json" in notes[0]
    assert HELD_AT_THE_BASE.is_file() and HELD_AT_THE_BASE.name == "held-2026-12-04.json"
    assert {note.split(":")[0] for note in notes[1:] if ":" in note.split(".")[0]} >= {"version", "zones", "eras", "items"}


def test_every_key_of_the_live_list_is_an_item_of_the_catalog_under_the_name_the_list_gives(live_held, live_catalog):  # noqa: F811
    names = {item["key"]: ev.title_key(item["name"]) for item in live_catalog}
    assert [key for key, entry in live_held.items.items() if names.get(key) != ev.title_key(entry["name"])] == []


# ---- each note is true of its item ---------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("key", KEPT)
def test_the_note_of_a_kept_key_is_true_of_its_item(live_world, live_held, key):
    """The note is held to the live ladder (``held_notes.kept_note_problems`` says how a note is read): the quest, the giver, the blades the quest also gives, that the item would be in the default kits without its key and
    is out with it, the revision of its page and that EQ Legends Tools does not list it."""
    assert kept_note_problems(live_world, key, live_held.items[key]["note"]) == []


#: notes as they would be if a claim were false, each with the fault that the test must find
FALSE_KEPT_NOTES = [
    ("w41", "Reward of the Warrior Epic Quest. Without its key it would be in the default kits with the numbers of its page, and no number for it is confirmed since the expansion: its wiki page is at revision 162950, an edit of July, and EQ Legends Tools does not list it.", "the revision is another"),
    ("w41", "Reward of the Druid Epic Quest. Without its key it would be in the default kits with the numbers of its page, and no number for it is confirmed since the expansion: its wiki page is at revision 210918, an edit of 2026-12-18, and EQ Legends Tools does not list it.", "the item is no reward of that quest"),
    ("w41", "Reward of the Warrior Epic Quest, which also gives Blade of Tactics and Jagged Blade of War. Without its key it would be in the default kits with the numbers of its page, and no number for it is confirmed since the expansion: its wiki page is at revision 210918, an edit of 2026-12-18, and EQ Legends Tools does not list it.", "the second blade is the held item itself, not a newer page"),
    ("w41", "Reward of the Warrior Epic Quest, which also gives Blade of Tactics and Blade of Memory. Without its key it would be in the default kits with the numbers of its page, and no number for it is confirmed since the expansion: its wiki page is at revision 210918, an edit of 2026-12-18, and EQ Legends Tools does not list it.", "the quest table does not list that blade"),
    ("w42", "Reward of the Druid Epic Quest, whose giver stands in Erudin. Without its key it would be in the default kits with the numbers of its page, and no number for it is confirmed since the expansion: its wiki page is at revision 210919, an edit of 2026-12-18, and EQ Legends Tools does not list it.", "the giver stands in another zone"),
    ("w42", "Reward of the Druid Epic Quest, whose giver stands in Burning Woods. No number for it is confirmed since the expansion: its wiki page is at revision 210919, an edit of 2026-12-18, and EQ Legends Tools does not list it.", "it says nothing the ladder can hold it to"),
    ("w42", "Reward of the Druid Epic Quest, whose giver stands in Burning Woods. Without its key it would be in the default kits with the numbers of its page, and no number for it is confirmed since the expansion: its wiki page is at revision 210919, an edit of 2026-12-18.", "it names no word on EQ Legends Tools"),
    ("w42", "Reward of the Druid Epic Quest, whose giver stands in Burning Woods. Without its key it would be in the default kits with the numbers of its page, and no number for it is confirmed since the expansion: EQ Legends Tools does not list it.", "it names no revision"),
    ("w41", "Reward of the Warrior Epic Quest. Without its key it would be in the default kits with the numbers of its page, and no number for it is confirmed since the expansion: its wiki page is at revision 210918, an edit of 2026-12-18 that only changed how its flags are written (its numbers are those of revision 162950, an edit of July), and EQ Legends Tools does not list it.", "the base recorded another revision for the numbers"),
    ("w42", "Reward of the Druid Epic Quest, whose giver stands in Burning Woods. Without its key it would be in the default kits with the numbers of its page, and no number for it is confirmed since the expansion: its wiki page is at revision 210919, an edit of 2026-12-18 that only changed how its flags are written (its numbers are those of revision 162951, an edit of July), and EQ Legends Tools does not list it.", "the base recorded another revision, that of the other item"),
]


@pytest.mark.parametrize(("key", "note", "why"), FALSE_KEPT_NOTES)
def test_a_note_that_the_ladder_and_the_catalog_do_not_bear_out_is_found(live_world, key, note, why):
    assert kept_note_problems(live_world, key, note), why


def test_a_note_that_names_the_revision_of_the_numbers_is_held_to_the_catalog_of_the_base_and_the_blades_to_that_revision(live_world, live_held):
    """The wiki rewrote the flags of every page on 2026-12-18, so the page of a kept key is a newer revision than the reworked blades that its quest also gives, with the numbers of July: the note says the revision of the numbers
    (``its numbers are those of revision N``), the catalog of the base must have recorded that revision for the item, and the blades are compared to it."""
    note = live_held.items["w41"]["note"]
    assert "its numbers are those of revision 162951" in note and kept_note_problems(live_world, "w41", note) == []
    wrong = kept_note_problems(live_world, "w41", note.replace("those of revision 162951", "those of revision 162950"))
    assert any("the numbers are those of revision 162950" in problem and "the base has 162951" in problem for problem in wrong), wrong
    other = kept_note_problems(live_world, "w41", note.replace("those of revision 162951", "those of revision 162935"))
    assert any("the base has 162951" in problem for problem in other), other  # (the revision of the other kept item)
    bare = kept_note_problems(live_world, "w41", note.replace(" (its numbers are those of revision 162951, an edit of July)", ""))
    assert any("a reworked blade" in problem for problem in bare), bare  # (without it the blades are compared to the page's own revision, which the wiki's rewrite of the flags made the newest)


def test_a_note_is_found_false_of_an_item_that_the_pool_leaves_out_whether_or_not_its_key_is_on_the_list(live_world, live_catalog):  # noqa: F811
    """The claim that the key is what keeps the item out is held to the ladder: an item with a deity is at the level wiki without a key and the production pool never takes it, so "without its key it would be in the
    default kits" is false of it."""
    deity = next(item for item in live_catalog if item["evidence"]["level"] == "wiki" and item.get("deity") and not item.get("origin"))
    entry = {"key": deity["key"], "name": deity["name"], "note": "x", "seal": "model", "source": [{"kind": "public-text", "ref": "a test"}], "date": "2026-12-12"}
    world = LiveWorld(live_catalog, live_world.ladder, live_world.flagged, ev.HeldLists(items={deity["key"]: entry}))
    words = f"Without its key it would be in the default kits with the numbers of its page, and no number for it is confirmed since the expansion: its wiki page is at revision {deity['wiki']['revid']}, an edit of July, and EQ Legends Tools does not list it."
    problems = kept_note_problems(world, deity["key"], words)
    assert any("the pool leaves it out" in problem for problem in problems), problems


# ---- the live era lists --------------------------------------------------------------------------------------------------------------------------


def test_the_live_hand_lists_read_the_tags_of_the_expansion_and_of_the_class_epics_as_in_era(live_catalog, catalog):  # noqa: F811
    """The five tags are in era and none is out of era. Their spelling is the page parser's: the frozen catalog of 2026-12-09 carries each of the five exactly so (a tag that no page carries would be a spelling that
    reads nothing), and the live catalog, whatever pull it was made from, carries at least one of them. (A later pull may carry no item with a Chardok tag: the wiki retags its pages, so nothing here asks the live catalog
    for any one tag but the pool of the five.)"""
    hand = ev.load_hand_lists(REPO / "rules" / "hand-lists.json")
    for tag in FIVE_TAGS:
        assert ev.era_key(tag) in hand.in_era and ev.era_key(tag) not in hand.out_of_era, tag
    assert set(FIVE_TAGS) <= {tag for item in catalog for tag in item["era_tags"]}
    assert {ev.era_key(tag) for tag in FIVE_TAGS} & {ev.era_key(tag) for item in live_catalog for tag in item["era_tags"]}
    data = load_strict(REPO / "rules" / "hand-lists.json")
    assert set(FIVE_TAGS) <= set(data["in_era_tags"])  # (written as the page parser writes them)
    assert data["out_of_era_tags"] == ["Fearhaterevamp Era", "Luclin Era", "Velious Era"] and data["eql_only_zones"] == [99, 900, 901]


# ---- what the live rules make of the items --------------------------------------------------------------------------------------------------------


def test_the_live_rules_offer_the_expansion_and_hold_only_the_two_keys(live_world, live_catalog):  # noqa: F811
    """The ladder run in memory over the items of the committed catalog with the live client table, alias table, hand lists, quest table and held list (the evidence that a catalog made again under them records): the items of
    the expansion are offered like any other, and the two kept keys are the only items that the list holds. (The committed catalog is made again on the day of a release, so these are held to the rules, and not to the
    evidence that the committed catalog records.)"""
    given = classified(live_catalog, live_world.ladder, flagged=live_world.flagged, hand=ev.HandLists.from_data(live_world.ladder["hand"], "the live hand lists"), held=live_world.held)
    levels = {level: sum(1 for evidence in given.values() if evidence["level"] == level) for level in ("strict", "wiki", "disputed", "hidden")}
    assert levels["strict"] == 0 and levels["wiki"] > 6000  # (5,335 at the level wiki on the catalog of 2026-12-09 when the expansion was held)
    assert sorted(key for key, evidence in given.items() if any(reason["code"] == "held-until-real" for reason in evidence["reasons"])) == list(KEPT)
    assert {given[key]["level"] for key in KEPT} == {"hidden"}
    assert live_world.flagged >= flagged_of(frozen.ROOT / "derived" / "client" / "zones.json") | (set(EXPANSION_ZONES) - {VEESHANS_PEAK})  # (the client flags the zones of the expansion but Veeshan's Peak: the client of 2026-12-14 reads 0 and 0 for it)
    assert VEESHANS_PEAK not in live_world.flagged and VEESHANS_PEAK in ev.HandLists.from_data(live_world.ladder["hand"], "the live hand lists").exists_unflagged_ids  # (it is open all the same, and the hand lists say so)
