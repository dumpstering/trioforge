"""Who drops an item: the rule that every place which says where a drop is shares (branch mob-names).

After a zone, the creatures that drop the item there when they are one or two and their names fit (``Plane of Hate (Innoruuk)``), ``various`` when more than two do or two names are too long
(``Plane of Fear (various)``), and the zone alone when the catalog names no creature (or one that does not fit). The rule is decided once, in Python (``precompute.shards.zone_mobs``), and carried in
the data: the Source column of a kit, the summary of the item table (``source.mobs``) and the page of an item are made from it, and the browser (``ui/source-text.js``, for the rows the optimizer and the
Upgrade section make) only draws what the table says. A test here holds the three to one text for every zone of every item of the committed catalog. Wiki notes in a creature list ("?", "Various (50+)")
are told from names by one small predicate (``is_creature_name``).

The creatures are invented here (the fixtures' own), except in the tests that read ``derived/catalog.json``, which pick items by their shape.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest
from test_site_build import need_node

from trioforge import rules as rules_module
from trioforge.export import browser
from trioforge.precompute import shards
from trioforge.site import build, content, view

REPO = Path(__file__).resolve().parents[2]
RULES = REPO / "rules" / "rules.json"
CATALOG = REPO / "derived" / "catalog.json"
STATIC = REPO / "pipeline" / "trioforge" / "site" / "static"


def item(drops, **sources):
    return {"sources": {"drops": drops, "sold_by": [], "quests": [], "crafted": [], **sources}, "evidence": {"level": "wiki", "reasons": []}}


def drop(zone, *npcs):
    return {"zone": zone, "npcs": list(npcs)}


def committed_catalog():
    if not CATALOG.is_file():
        pytest.skip("derived/catalog.json is not here")
    return json.loads(CATALOG.read_text(encoding="utf-8"))


# ---- what is a creature name ----------------------------------------------------------------------------------------------------------------------

SHORT = "Plane of Hate"  # (13 characters: the 44 of the brackets fit in the column after it)
EMOJI = chr(0x1F600)  # (one code point, two UTF-16 units: the browser counts units, so the rule does)
FORTY = "a" + EMOJI * 19 + "b"  # (40 units, 21 code points: a name that begins with a letter, between the two counts)
FORTY_TWO = "a" + EMOJI * 20 + "b"  # (42 units, 22 code points: over the 40, though it would pass a count of code points)


@pytest.mark.parametrize("text", ["Innoruuk", "a ghoul lord", "Dragoon V`Lask", "`Lord Nagafen", "3rd guard", "x" * 40, "Sir Anya", "a Teir'Dal ranger", "Bloodneedle", FORTY])
def test_a_creature_name_begins_with_a_letter_a_digit_or_a_backtick_and_is_short_and_plain(text):
    assert shards.is_creature_name(text)


@pytest.mark.parametrize(
    "text",
    [
        "", " ", " a ghoul", "?", "- 2 spawns, Confirmed", ", room past trap, west wing.", "Various (50+)", "May drop off of any mob in The Hole.", "x" * 41, "a ghoul lord, the frenzied ghoul",
        "Newbie mobs.", "Unconfirmed:", "which mobs?", "Bloodneedle (not classic?)", "Dr. Seuss", "random mobs", "any mob", "Random drop from any level ~34 mob", "Hurry! Run", "a; b",
        "Unknown", "Ground Spawn", "Drops from low-level humanoids", "almost every NPC", "Rare drop from most mobs", "Newbie Mobs", "other kobolds", "Many skeleton types", FORTY_TWO,
    ],
)
def test_a_wiki_note_is_no_creature_name(text):
    assert not shards.is_creature_name(text)


def test_the_length_of_a_name_and_of_the_names_together_is_counted_in_utf16_units_as_the_browser_counts_it():
    assert len(FORTY) == 21 and len(FORTY.encode("utf-16-le")) // 2 == 40 and len(FORTY_TWO) == 22 and len(FORTY_TWO.encode("utf-16-le")) // 2 == 42  # (names that sit between the two counts)
    assert shards.utf16_len(EMOJI) == 2 and shards.utf16_len("abc") == 3 and shards.utf16_len("") == 0
    assert shards.is_creature_name(FORTY) and not shards.is_creature_name(FORTY_TWO)  # (40 units are the most; 22 code points would have passed)
    zone = "Plane of Hate"
    twenty_two, twenty = "a" + EMOJI * 10 + "b", "a" + EMOJI * 9 + "b"  # (22 and 20 units)
    assert shards.zone_mobs(zone, [twenty_two, twenty]) == [twenty_two, twenty]  # (22 + 2 + 20 = 44 units, 25 code points)
    other_twenty_two = "c" + EMOJI * 10 + "d"
    assert shards.zone_mobs(zone, [twenty_two, other_twenty_two]) == 1  # (46 units, 26 code points)
    assert shards.zone_mobs(zone, [FORTY_TWO]) == 0
    assert shards.read_creature(FORTY_TWO) == (None, False) and shards.read_creature(FORTY) == (FORTY, False)


# what the rule makes of an entry of the catalog's list of creatures: (the name it keeps or None, whether the entry says that many drop it). Every entry is one the committed catalog has (tested below).
REAL_ENTRIES = [
    ("Innoruuk", ("Innoruuk", False)),
    ("Chetari?", ("Chetari", False)),  # (a doubt mark is not part of the name)
    ("a Chetari?", ("a Chetari", False)),
    ("First Mate Morgan (?)", ("First Mate Morgan", False)),
    ("First Mate Morgan ?", ("First Mate Morgan", False)),
    ("An Iksar Trustee (?)", ("An Iksar Trustee", False)),
    ("Dragoon M`Nyl (Classic?)", ("Dragoon M`Nyl", False)),  # (a bracket at the end is a remark, not part of the name)
    ("Bloodneedle (not classic?)", ("Bloodneedle", False)),
    ("an undead sprite spook (Event mob)", ("an undead sprite spook", False)),
    ("goblins (basement)", ("goblins", False)),
    ("Newbie Mobs", (None, True)),  # (a note that says many: the zone is various)
    ("Level Appropriate Mobs", (None, True)),
    ("almost every NPC", (None, True)),
    ("Rare drop from most mobs", (None, True)),
    ("Various Other Mobs", (None, True)),
    ("Various (50+)", (None, True)),
    ("Most (all?) Guards", (None, True)),
    ("other mobs", (None, True)),
    ("Many skeleton types", (None, True)),
    ("Random drop from any level ~34 mob (also dropping from lv28/29 mobs, range might be 28-34?)", (None, True)),
    ("May drop off of any mob in The Hole.", (None, True)),
    ("Drops from low-level humanoids", (None, False)),  # (a note that says nothing of many is left out)
    ("Common drop from low-level humanoids", (None, False)),
    ("Unknown", (None, False)),
    ("Ground Spawn", (None, False)),
    ("Ground Spawn - Azia", (None, False)),
    ("A ground spawn at -526, +2287", (None, False)),
    ("- 2 spawns, Confirmed", (None, False)),
    (", room past trap, west wing.", (None, False)),
    ("1st floor, Shadow Beast?", (None, False)),
    ("Others?", (None, False)),
    ("Somewhere?", (None, False)),
    ("other kobolds", (None, False)),
    ("which mobs?", (None, True)),
    ("?", (None, False)),
]
#: entries the catalog does not have, for the corners of the cleaning
CORNER_ENTRIES = [
    ("(almost every NPC)", (None, True)),  # (the whole entry is a remark)
    ("(Unknown)", (None, False)),
    ("a ghoul (Rare drop from most mobs)", ("a ghoul", True)),  # (the remark says many: the zone is various, the name is kept)
    ("a ghoul (Drops from humanoids)", ("a ghoul", False)),
    ("a ghoul (Newbie Mobs)", ("a ghoul", False)),
    ("a ghoul (a) (b)", ("a ghoul", False)),  # (every remark at the end)
    ("a ghoul (any level) ?", ("a ghoul", True)),
    ("a ghoul?? ", ("a ghoul", False)),
    ("a (b) ghoul", ("a (b) ghoul", False)),  # (a bracket in the middle stays)
]


@pytest.mark.parametrize(("entry", "expected"), REAL_ENTRIES + CORNER_ENTRIES)
def test_an_entry_of_the_list_of_creatures_is_cleaned_to_a_name_or_is_a_note_that_says_many_or_nothing(entry, expected):
    assert shards.read_creature(entry) == expected


def test_the_entries_the_cleaning_is_held_to_are_in_the_committed_catalog():
    catalog = committed_catalog()
    present = {name for entry in catalog["items"] for drop_ in entry["sources"]["drops"] for name in drop_["npcs"]}
    assert [entry for entry, _ in REAL_ENTRIES if entry not in present] == []


def test_the_names_equal_but_for_their_case_are_one_name_and_the_first_spelling_is_kept():
    assert shards.zone_mobs(SHORT, ["A hill giant", "a hill giant", "A HILL GIANT"]) == ["A hill giant"]
    assert shards.zone_mobs(SHORT, ["a keeper", "A Keeper", "a warden"]) == ["a keeper", "a warden"]
    assert shards.zone_mobs(SHORT, ["a keeper", "A Keeper", "a warden", "a wraith"]) == 1
    assert shards.zone_mobs(SHORT, ["Chetari?", "chetari"]) == ["Chetari"]


def test_a_note_that_says_many_makes_the_zone_various_after_the_cleaning_and_one_that_says_nothing_is_left_out():
    assert shards.zone_mobs(SHORT, ["Innoruuk", "Newbie Mobs"]) == 1
    assert shards.zone_mobs(SHORT, ["Innoruuk", "Unknown"]) == ["Innoruuk"]
    assert shards.zone_mobs(SHORT, ["Chetari?", "First Mate Morgan (?)"]) == ["Chetari", "First Mate Morgan"]
    assert shards.zone_mobs(SHORT, ["a ghoul (Rare drop from most mobs)"]) == 1
    assert shards.zone_mobs(SHORT, ["Unknown", "Ground Spawn", "Drops from low-level humanoids"]) == 0
    assert shards.zone_text("Howling Stones", ["Ground Spawn"]) == "Howling Stones"
    assert shards.zone_text("Various Zones", ["Newbie Mobs"]) == "Various Zones (various)"


def test_the_rule_of_a_name_is_what_the_constants_say():
    assert (shards.NAME_MOST, shards.MOBS_NAMED, shards.MOBS_BRACKET, shards.VARIOUS) == (40, 2, 44, "various")


# ---- the rule -----------------------------------------------------------------------------------------------------------------------------------



@pytest.mark.parametrize(
    ("raw", "mark"),
    [
        ([], 0),
        (["Innoruuk"], ["Innoruuk"]),
        (["a ghoul lord", "the frenzied ghoul"], ["a ghoul lord", "the frenzied ghoul"]),
        (["a ghoul lord", "the frenzied ghoul", "a ghoul"], 1),
        ([f"mob {n}" for n in range(40)], 1),
        (["Innoruuk", "Innoruuk"], ["Innoruuk"]),  # (a creature twice in a list is one)
        (["a" * 22, "b" * 20], ["a" * 22, "b" * 20]),  # (22 + 2 + 20 = 44: named)
        (["a" * 22, "b" * 21], 1),  # (45: two names that are too long together are various)
        (["a" * 40], ["a" * 40]),
        (["Innoruuk", "Various (50+)"], 1),  # (a note that says various makes the zone various, though a name is given)
        (["a ghoul lord", "May drop off of any mob in The Hole."], 1),
        (["Random drop from any level ~34 mob"], 1),
        (["random mobs"], 1),
        (["a ghoul lord", "?"], ["a ghoul lord"]),  # (a note that says nothing of many is left out)
        (["?", "- 2 spawns, Confirmed", ", room past trap"], 0),
        (["a ghoul lord", "a, b"], ["a ghoul lord"]),
    ],
)
def test_one_or_two_creatures_that_fit_are_named_more_or_two_too_long_are_various_and_none_leaves_the_zone_alone(raw, mark):
    assert shards.zone_mobs(SHORT, raw) == mark


def test_the_words_after_a_zone_follow_the_mark():
    assert shards.mob_words(["a ghoul lord", "the frenzied ghoul"]) == "a ghoul lord, the frenzied ghoul"
    assert shards.mob_words(["Innoruuk"]) == "Innoruuk"
    assert shards.mob_words(1) == "various"
    assert shards.mob_words(0) == ""


def test_a_zone_is_followed_by_its_creatures_in_brackets_and_stands_alone_when_the_catalog_names_none():
    assert shards.zone_text("Plane of Hate", ["Innoruuk"]) == "Plane of Hate (Innoruuk)"
    assert shards.zone_text("Lower Guk", ["a ghoul lord", "the frenzied ghoul"]) == "Lower Guk (a ghoul lord, the frenzied ghoul)"
    assert shards.zone_text("Plane of Fear", ["a", "b", "c"]) == "Plane of Fear (various)"
    assert shards.zone_text("Plane of Sky", []) == "Plane of Sky"
    assert shards.zone_text("The Overthere", ["Dragoon V`Lask", "a Kunark rhino"]) == "The Overthere (Dragoon V`Lask, a Kunark rhino)"  # (the catalog's own spelling)


def test_the_column_is_sixty_wide_so_the_names_get_what_the_zone_leaves_up_to_forty_four_and_no_name_is_ever_cut():
    zone = "Z" * 20  # (20 + 3 leaves 37 of the 60)
    assert shards.zone_mobs(zone, ["a" * 18, "b" * 17]) == ["a" * 18, "b" * 17]  # (37)
    assert shards.zone_mobs(zone, ["a" * 18, "b" * 18]) == 1  # (38: two that do not fit are various)
    assert shards.zone_mobs(zone, ["a" * 38]) == 0  # (one that does not fit leaves the zone alone)
    assert shards.zone_mobs(zone, ["a" * 37]) == ["a" * 37]
    assert shards.zone_text(zone, ["a" * 38]) == zone
    long = "L" * 52  # (52 + 3 leaves 5: not even "various" fits)
    assert shards.zone_mobs(long, ["a", "b", "c"]) == 0 and shards.zone_text(long, ["a", "b", "c"]) == long
    assert shards.zone_mobs("L" * 50, ["a", "b", "c"]) == 1  # (50 + 3 + 7 = 60)


@pytest.mark.parametrize("zone_size", [1, 13, 20, 30, 40, 50, 51, 57, 60])
def test_no_zone_text_of_sixty_characters_or_less_is_cut_and_the_zone_alone_is_the_only_text_the_column_cuts(zone_size):
    zone = "Z" * zone_size
    for raw in ([], ["a"], ["a" * 40], ["a" * 22, "b" * 22], ["a" * 10, "b" * 10], ["a", "b", "c"], ["Various"], ["a" * 30, "b" * 30]):
        text = shards.zone_text(zone, raw)
        assert len(text) <= shards.SOURCE_LIMIT, (zone_size, raw)
        assert shards._drop_text(zone, raw) == text  # (the column's words are the rule's)


def test_a_zone_longer_than_the_column_is_cut_with_its_dots_as_every_text_of_the_column_always_was_and_names_none():
    zone = "L" * 70
    assert shards.zone_text(zone, ["x", "y"]) == zone
    found = [text for _, text in shards.source_texts(item([drop(zone, "x", "y")]), set())]
    assert found == [zone[: shards.SOURCE_LIMIT - 3] + "..."]


# ---- the Source column of a kit (precompute.shards) ---------------------------------------------------------------------------------------------


def texts(entry, live=None):
    return [text for _, text in shards.source_texts(entry, live if live is not None else set())]


def test_a_zone_the_catalog_lists_twice_is_one_zone_with_its_creatures_joined_in_the_order_they_come():
    drops = [drop("Old Sebilis", "froglok bok shaman"), drop("Plane of Hate", "Innoruuk"), drop("Old Sebilis", "froglok bok shaman", "a sepsis scarab"), drop(None, "a stray")]
    assert shards.drop_zones(drops) == [("Old Sebilis", ["froglok bok shaman", "a sepsis scarab"]), ("Plane of Hate", ["Innoruuk"]), ("", ["a stray"])]
    assert shards.drop_zones([]) == []
    assert shards.drop_zones([drop("A")]) == [("A", [])]


def test_the_source_column_names_one_or_two_creatures_says_various_for_more_and_names_none_when_the_catalog_names_none():
    assert texts(item([drop("Plane of Hate", "Innoruuk")])) == ["Plane of Hate (Innoruuk)"]
    assert texts(item([drop("Lower Guk", "a ghoul lord", "the frenzied ghoul")])) == ["Lower Guk (a ghoul lord, the frenzied ghoul)"]
    assert texts(item([drop("Plane of Fear", "a boogeyman", "a glare lord", "a nightmare")])) == ["Plane of Fear (various)"]
    assert texts(item([drop("Plane of Sky")])) == ["Plane of Sky"]
    assert texts(item([drop(None, "a stray")])) == ["a drop (a stray)"]
    assert shards.source_summary(item([drop("Plane of Fear", "a", "b", "c")]), set()) == "Plane of Fear (various)"  # (it names no first creature of many any more)
    assert texts(item([drop("Plane of Fear", "Various (50+)", "a wraith")])) == ["Plane of Fear (various)"]  # (a note that says various)
    assert texts(item([drop("Plane of Fear", "?", "a wraith")])) == ["Plane of Fear (a wraith)"]  # (a note that says nothing else is left out)


def test_the_first_creature_of_many_is_not_named_but_a_live_zone_still_comes_first_and_a_zone_is_one_text():
    found = item([drop("Cabilis East", "a fixture gnoll"), drop("Hollow Vale", "x", "y", "z"), drop("Cabilis East", "a second gnoll")])
    assert texts(found) == ["Cabilis East (a fixture gnoll, a second gnoll)", "Hollow Vale (various)"]  # (the zone listed twice is one text, in the place of its first entry)
    assert texts(found, {"Hollow Vale"}) == ["Hollow Vale (various)", "Cabilis East (a fixture gnoll, a second gnoll)"]
    three = item([drop("Cabilis East", "a fixture gnoll"), drop("Cabilis East", "b"), drop("Cabilis East", "c")])
    assert texts(three) == ["Cabilis East (various)"]  # (the creatures of the entries together are the zone's: three of them)


def test_the_other_kinds_of_source_say_what_they_said():
    found = item([drop("Zone A", "a one", "a two", "a three")], quests=["Q1"], sold_by=[{"npc": "a vendor", "zone": "Freeport"}], crafted=[{"container": "Forge"}])
    assert [text for _, text in shards.source_texts(found, set())] == ["Zone A (various)", "quest: Q1", "vendor: Freeport", "crafted: Forge"]


# ---- the words of the releases before the rule ------------------------------------------------------------------------------------------------


def test_the_wording_of_the_earlier_releases_is_the_zone_and_the_first_creature_of_each_catalog_entry_cut_at_sixty():
    old = shards.source_summary_of_earlier_releases
    assert old(item([drop("Plane of Fear", "a boogeyman", "a glare lord", "a nightmare")]), set()) == "Plane of Fear (a boogeyman)"
    assert old(item([drop("Lower Guk", "a ghoul lord", "the frenzied ghoul")]), set()) == "Lower Guk (a ghoul lord)"
    assert old(item([drop("Plane of Sky")]), set()) == "Plane of Sky"
    assert old(item([drop(None, "a stray")]), set()) == "a drop (a stray)"
    assert old(item([drop("Plane of Fear", "Various (50+)")]), set()) == "Plane of Fear (Various (50+))"  # (it never told a note from a name)
    assert old(item([drop("Hollow Vale", "x"), drop("Cabilis East", "y")]), {"Cabilis East"}) == "Cabilis East (y)"  # (a live zone first, as ever)
    assert old(item([drop("Old Sebilis", "x"), drop("Old Sebilis", "y")]), set()) == "Old Sebilis (x)"  # (the first entry of a zone listed twice)
    zone = "Z" * 30
    assert old(item([drop(zone, "a" * 40)]), set()) == (f"{zone} ({'a' * 40})")[: shards.SOURCE_LIMIT - 3] + "..."
    assert old(item([], quests=["Q"]), set()) == "quest: Q" and old(item([]), set()) == ""


# ---- the summary of the item table (export.browser) -----------------------------------------------------------------------------------------------


def test_the_summary_of_the_table_has_for_each_zone_it_keeps_the_mark_of_the_rule():
    summary = browser._source(item([drop("A", "x"), drop("B", "x", "y"), drop("C", "1", "2", "3"), drop("D"), drop("A", "z")])["sources"])
    assert summary == {"drops": ["A", "B", "C"], "mobs": [["x", "z"], ["x", "y"], 1], "more": {"drops": 1}}
    assert browser.SOURCE_MOBS == shards.MOBS_NAMED == 2 and browser.SOURCE_MOB_NAME == shards.NAME_MOST and browser.SOURCE_MOB_WORDS == shards.MOBS_BRACKET
    assert browser._source(item([drop("A", "Various (50+)"), drop("B", "?"), drop("C", "a" * 22, "b" * 23)])["sources"]) == {"drops": ["A", "B", "C"], "mobs": [1, 0, 1]}
    assert browser._source(item([drop("Z" * 25, "a" * 34)])["sources"]) == {"drops": ["Z" * 25]}  # (the zone leaves 32 of the column, so a name of 34 is left out: the zone alone)
    assert browser._source(item([drop("Z" * 25, "a" * 32)])["sources"]) == {"drops": ["Z" * 25], "mobs": [["a" * 32]]}


def test_the_summary_has_no_mobs_when_no_kept_zone_names_anyone_or_says_various_and_none_for_a_zone_that_did_not_fit():
    assert browser._source(item([drop("A"), drop("B")])["sources"]) == {"drops": ["A", "B"]}
    assert browser._source(item([drop("A", "?"), drop("B", "- Confirmed")])["sources"]) == {"drops": ["A", "B"]}  # (all notes: nothing to say)
    assert browser._source(item([drop("A"), drop("B"), drop("C"), drop("D", "never kept")])["sources"]) == {"drops": ["A", "B", "C"], "more": {"drops": 1}}
    assert browser._source(item([drop("A", "x")], sold_by=[{"npc": "n", "zone": "S"}], quests=["Q"])["sources"]) == {"drops": ["A"], "mobs": [["x"]], "sold": ["S"], "quests": ["Q"]}
    assert browser._source(item([drop(None, "stray")])["sources"]) == {}  # (a drop with no zone is not in the summary, nor are its creatures)


# ---- the page of an item (site.view) ------------------------------------------------------------------------------------------------------------------


def lines(source, mobs=None):
    return [(line.label, line.text) for line in view._sources(source, mobs)]


def test_the_page_of_an_item_names_the_creatures_after_each_zone_it_lists_by_the_rule_and_counts_the_zones_that_did_not_fit():
    source = {"drops": ["Plane of Fear", "Lower Guk", "Plane of Hate"], "more": {"drops": 4}, "quests": ["A quest"]}
    mobs = {"Plane of Fear": ["a", "b", "c"], "Lower Guk": ["a ghoul lord", "the frenzied ghoul"], "Plane of Hate": ["Innoruuk"]}
    assert lines(source, mobs) == [
        ("Drops in", "Plane of Fear (various), Lower Guk (a ghoul lord, the frenzied ghoul), Plane of Hate (Innoruuk) and 4 more"),
        ("Quests", "A quest"),
    ]
    assert lines(source, {"Lower Guk": ["x"]})[0][1] == "Plane of Fear, Lower Guk (x), Plane of Hate and 4 more"  # (a zone the catalog names no creature for stands alone)
    assert lines(source) == lines(source, {}) == [("Drops in", "Plane of Fear, Lower Guk, Plane of Hate and 4 more"), ("Quests", "A quest")]  # (a build without the catalog says the zones alone)
    assert lines({"sold": ["Freeport"]}, {"Freeport": ["a vendor"]}) == [("Vendors in", "Freeport")]  # (only a drop has a creature)
    assert lines({"drops": ["Plane of Fear"]}, {"Plane of Fear": ["Various (50+)", "?"]}) == [("Drops in", "Plane of Fear (various)")]
    assert lines({"drops": ["Plane of Fear"]}, {"Plane of Fear": ["?", "- Confirmed"]}) == [("Drops in", "Plane of Fear")]


def test_a_creature_the_page_names_is_escaped_in_the_html():
    source = {"drops": ["Plane of <Fear>"]}
    names = ['Tom "the" & Jerry', "a <i>warden</i> & Co"]  # (names to the rule: they begin with a letter and are short; the model keeps the catalog's text, the template's autoescape does the rest)
    assert lines(source, {"Plane of <Fear>": names}) == [("Drops in", 'Plane of <Fear> (Tom "the" & Jerry, a <i>warden</i> & Co)')]
    template = build.make_env().from_string("{% for line in sources %}<li>{{ line.text }}</li>{% endfor %}")
    html = template.render(sources=view._sources(source, {"Plane of <Fear>": names}))
    assert "<i>" not in html and "&lt;i&gt;warden&lt;/i&gt;" in html and "Tom &#34;the&#34; &amp; Jerry" in html and "Plane of &lt;Fear&gt;" in html
    assert lines(source, {"Plane of <Fear>": ["<b>x</b>"]}) == [("Drops in", "Plane of <Fear>")]  # (a text that begins with "<" is no name)


def test_the_build_reads_the_creatures_of_each_zone_from_the_catalog_for_the_zones_the_table_keeps():
    catalog = {
        "w1": {"sources": {"drops": [drop("A", "x"), drop("B", "1", "2", "3"), drop("C"), drop("A", "y"), drop(None, "stray")]}},
        "w2": {"sources": {"drops": [drop("D")], "quests": ["Q"]}},
        "w3": {"sources": {"drops": []}},
    }
    table = {"items": [{"id": 1, "source": {"drops": ["A", "B", "C"]}}, {"id": 2, "source": {"drops": ["D"]}}, {"id": 3}]}
    assert build.drop_mobs(table, catalog) == {"w1": {"A": ["x", "y"], "B": ["1", "2", "3"]}}  # (a zone with no creature, and an item with none, are left out)


# ---- the check of the donors against the Source column --------------------------------------------------------------------------------------------


def rows(*pairs):
    return [type("Row", (), {"key": key, "source": text})() for key, text in pairs]


def test_a_source_column_passes_only_if_it_is_the_text_of_the_rule_or_the_text_of_the_earlier_releases_from_the_same_catalog():
    present = {"w1": ["Plane of Fear (various)", "quest: Q"]}
    earlier = {"w1": "Plane of Fear (a boogeyman)"}
    build.check_source_column(present, rows(("w1", "Plane of Fear (various)")), {"w1"}, earlier)  # (the wording of the rule)
    build.check_source_column(present, rows(("w1", "quest: Q")), {"w1"}, earlier)  # (another of the item's sources, as before)
    build.check_source_column(present, rows(("w1", "Plane of Fear (a boogeyman)")), {"w1"}, earlier)  # (the wording of the releases before it)


@pytest.mark.parametrize(
    ("catalog_texts", "earlier", "said"),
    [
        (["vendor: Freeport (East)"], "vendor: Freeport (East)", "vendor: Freeport (North)"),
        (["quest: Brain Bite (Evil)"], "quest: Brain Bite (Evil)", "quest: Brain Bite (Good)"),
        (["Plane of Fear (various)"], "Plane of Fear (a boogeyman)", "Plane of Fear (a wrong mob)"),
        (["Plane of Fear (a boogeyman)"], "Plane of Fear (a boogeyman)", "Plane of Fear (a glare lord)"),
        (["Plane of Fear (various)"], "Plane of Fear (a boogeyman)", "Plane of Fear"),  # (not the text of either rule)
        (["Plane of Fear (various)"], "Plane of Fear (a boogeyman)", "Plane of Hate (various)"),
        (["Plane of Fear (various)"], "Plane of Fear (a boogeyman)", "Plane of Fear (various) "),
        ([], "", "Plane of Fear (various)"),
    ],
)
def test_a_source_column_that_is_neither_wording_is_refused_whatever_the_brackets_say(catalog_texts, earlier, said):
    with pytest.raises(build.BuildError, match="w1"):
        build.check_source_column({"w1": catalog_texts}, rows(("w1", said)), {"w1"}, {"w1": earlier})


def test_without_the_earlier_wording_only_the_wording_of_the_rule_passes():
    build.check_source_column({"w1": ["Plane of Fear (various)"]}, rows(("w1", "Plane of Fear (various)")), {"w1"})
    with pytest.raises(build.BuildError, match="w1"):
        build.check_source_column({"w1": ["Plane of Fear (various)"]}, rows(("w1", "Plane of Fear (a boogeyman)")), {"w1"})


# ---- the same text on every surface, held on the whole catalog ---------------------------------------------------------------------------------------


def expected_text(source, found):
    """What the browser says of a record of the table for its drops: the zones the table keeps, each with the words of the rule from the catalog's creatures (``found``: zone to creatures), then what did not fit."""
    names = [shards.zone_text(zone, found.get(zone, [])) for zone in source["drops"]]
    more = source.get("more", {}).get("drops", 0)
    return ", ".join(names) + (f" and {more} more" if more else "")


def run_browser_text(records):
    script = (
        "import { sourceText } from %s;\n"
        "const records = JSON.parse(await new Promise((done) => { let text = ''; process.stdin.on('data', (chunk) => { text += chunk; }); process.stdin.on('end', () => done(text)); }));\n"
        "process.stdout.write(JSON.stringify(records.map((record) => sourceText(record))));\n"
    ) % json.dumps((STATIC / "ui" / "source-text.js").as_uri())
    ran = subprocess.run(["node", "--input-type=module", "-e", script], input=json.dumps(records), capture_output=True, text=True, timeout=180, check=True, cwd=REPO)
    return json.loads(ran.stdout)


def test_the_source_column_the_item_page_and_the_browser_say_the_same_for_every_zone_of_every_item_of_the_committed_catalog():
    """For each zone the table keeps of each item that drops somewhere: the Source column's text of the zone (``source_texts``, with the cut of the column), the text of the page of the item (``view._sources``,
    from the creatures the build reads from the catalog) and the text the browser draws from the exported record (``ui/source-text.js``, in Node) are one text. The column cuts a text only for a zone longer
    than itself."""
    need_node()
    catalog = committed_catalog()
    table = browser.items(catalog, rules_module.load(RULES))
    by_key = {entry["key"]: entry for entry in catalog["items"]}
    asked, zones = [], []
    for record in table["items"]:
        source = record.get("source", {})
        if "drops" not in source:
            continue
        key = browser.record_key(record)
        mobs = build.drop_mobs({"items": [record]}, by_key)
        for n, zone in enumerate(source["drops"]):
            asked.append({"source": {"drops": [zone], **({"mobs": [source["mobs"][n]]} if "mobs" in source else {})}})
            zones.append((key, zone, mobs.get(key, {}).get(zone, [])))
    assert len(asked) > 2000
    drawn = run_browser_text(asked)
    kinds = {"zone alone": 0, "named": 0, "various": 0}
    for (key, zone, raw), browser_says in zip(zones, drawn, strict=True):
        page = lines({"drops": [zone]}, {zone: raw})[0][1]
        column = shards._cut(shards._drop_text(zone, raw))
        assert browser_says == page == column, (key, zone)
        assert len(page) <= shards.SOURCE_LIMIT or len(zone) > shards.SOURCE_LIMIT, (key, zone)
        kinds["zone alone" if page == zone else "various" if page.endswith("(various)") else "named"] += 1
    assert all(kinds.values()), kinds


def test_the_page_and_the_browser_say_the_same_for_every_whole_record_of_the_committed_catalog_with_its_several_zones_and_its_and_n_more():
    """The whole record of the table, as the browser draws it (``sourceText``, in Node), is the line "Drops in" of the page of the item: the zones the table keeps, each with its creatures, then what did not fit."""
    need_node()
    catalog = committed_catalog()
    table = browser.items(catalog, rules_module.load(RULES))
    by_key = {entry["key"]: entry for entry in catalog["items"]}
    records = [record for record in table["items"] if record.get("source", {}).get("drops")]
    drawn = run_browser_text(records)
    shapes = {"one zone": 0, "several zones": 0, "and n more": 0, "a zone alone among others": 0}
    for record, browser_says in zip(records, drawn, strict=True):
        source = record["source"]
        mobs = build.drop_mobs({"items": [record]}, by_key).get(browser.record_key(record), {})
        page = next(text for label, text in lines(source, mobs) if label == "Drops in")
        assert browser_says == page == expected_text(source, mobs), browser.record_key(record)
        shapes["several zones" if len(source["drops"]) > 1 else "one zone"] += 1
        shapes["and n more"] += "more" in source
        shapes["a zone alone among others"] += len(source["drops"]) > 1 and 0 in source.get("mobs", []) and any(source.get("mobs", []))
    assert all(shapes.values()), shapes


def test_the_table_that_ships_has_for_each_kept_zone_the_mark_of_the_rule_on_the_whole_catalog():
    catalog = committed_catalog()
    table = browser.items(catalog, rules_module.load(RULES))
    by_key = {entry["key"]: entry for entry in catalog["items"]}
    shown = 0
    for record in table["items"]:
        source = record.get("source", {})
        found = dict(shards.drop_zones(by_key[browser.record_key(record)]["sources"]["drops"])) if "drops" in source else {}
        if "mobs" not in source:
            assert not any(shards.zone_mobs(zone, found[zone]) for zone in source.get("drops", ())), browser.record_key(record)  # (nothing is left out that the rule would say)
            continue
        shown += 1
        assert len(source["mobs"]) == len(source["drops"]) and any(source["mobs"])
        for zone, mark in zip(source["drops"], source["mobs"], strict=True):
            assert mark == shards.zone_mobs(zone, found[zone]), (browser.record_key(record), zone)
            if isinstance(mark, list):
                assert 1 <= len(mark) <= 2 and len(", ".join(mark)) <= shards.MOBS_BRACKET and all(shards.is_creature_name(name) for name in mark)
    assert shown > 1500


def test_the_cleaning_on_the_real_catalog_leaves_only_names_in_the_marks_and_each_branch_has_entries():
    catalog = committed_catalog()
    seen = {"name": set(), "said many": set(), "ignored": set(), "cleaned": set()}
    for entry in catalog["items"]:
        for zone, raw in shards.drop_zones(entry["sources"]["drops"]):
            for text in raw:
                name, many = shards.read_creature(text)
                seen["name" if name else "said many" if many else "ignored"].add(text)
                if name and name != text:
                    seen["cleaned"].add(text)
    assert len(seen["name"]) > 4000 and len(seen["said many"]) > 50 and len(seen["ignored"]) > 20 and len(seen["cleaned"]) >= 8
    assert {"Chetari?", "First Mate Morgan (?)"} <= seen["cleaned"] and {"Newbie Mobs", "almost every NPC"} <= seen["said many"] and {"Unknown", "Ground Spawn"} <= seen["ignored"]


def test_the_limits_of_a_mobs_entry_are_the_same_in_the_browsers_reader_as_in_the_rule():
    code = (STATIC / "engine" / "items.js").read_text(encoding="utf-8")
    assert int(re.search(r"const MOB_NAME_MOST = (\d+);", code).group(1)) == shards.NAME_MOST == browser.SOURCE_MOB_NAME
    assert int(re.search(r"const MOB_WORDS_MOST = (\d+);", code).group(1)) == shards.MOBS_BRACKET == browser.SOURCE_MOB_WORDS
    assert "max: 2," in code and shards.MOBS_NAMED == 2


# ---- the words of the page, held to the table and the catalog ---------------------------------------------------------------------------------


def test_the_page_reads_the_catalog_not_the_table_when_it_is_given_the_creatures():
    rules = rules_module.load(RULES)
    book = content.load_rulebook(RULES)
    record = {
        "id": 9, "name": "Far-flung Ring", "slots": ["FINGER"], "tier_rule": "drop", "evidence": {"level": "wiki"}, "weight10": 10,
        "source": {"drops": ["Plane of Fear", "Lower Guk"], "mobs": [1, ["a ghoul lord", "the frenzied ghoul"]]},
    }  # fmt: skip
    page = view.item_page(record, defaults=browser.ITEM_DEFAULTS, rules=rules, book=book, wiki=("Far-flung Ring", 1), mobs={"Plane of Fear": ["a", "b", "c"], "Lower Guk": ["a ghoul lord", "the frenzied ghoul"]})
    assert [(line.label, line.text) for line in page.sources] == [("Drops in", "Plane of Fear (various), Lower Guk (a ghoul lord, the frenzied ghoul)")]
    bare = view.item_page(record, defaults=browser.ITEM_DEFAULTS, rules=rules, book=book, wiki=("Far-flung Ring", 1))
    assert [(line.label, line.text) for line in bare.sources] == [("Drops in", "Plane of Fear, Lower Guk")]  # (no catalog: the zones alone)


# ---- a build ------------------------------------------------------------------------------------------------------------------------------------------


def free_items(results, donors, count):
    """Items of the fixture that have a page, drop somewhere and are no donor: ``(key, zone)``."""
    table = json.loads((results / "items.json").read_text(encoding="utf-8"))
    paged = set(build.item_page_keys(table))
    free = [(browser.record_key(r), r["source"]["drops"][0]) for r in table["items"] if r.get("source", {}).get("drops") and browser.record_key(r) in paged and browser.record_key(r) not in donors]
    assert len(free) >= count
    return free[:count]


def test_a_build_made_from_the_catalog_names_who_drops_an_item_on_its_page_and_one_made_without_it_names_the_zones_alone(tmp_path):
    """The pages are made from the catalog the results were made from (the table keeps three zones and, for an old release, no creature): the zone of the table, then the creatures of the catalog by the rule, escaped."""
    from test_site_build import page
    from test_site_exalt_source import make_results, restamp, run

    need_node()
    results, catalog, donors = make_results(tmp_path)
    (two, zone_two), (many, zone_many), (none, zone_none), (note, zone_note) = free_items(results, donors, 4)
    document = json.loads(catalog.read_text(encoding="utf-8"))
    by_key = {entry["key"]: entry for entry in document["items"]}
    by_key[two]["sources"]["drops"] = [drop(zone_two, "a keeper", "Tom 'the' & Jerry"), drop(zone_two, "a keeper")]  # (a zone listed twice: two creatures)
    by_key[many]["sources"]["drops"] = [drop(zone_many, "a", "b", "c")]
    by_key[none]["sources"]["drops"] = [drop(zone_none)]
    by_key[note]["sources"]["drops"] = [drop(zone_note, "?", "- 2 spawns, Confirmed", "Various (50+)")]
    catalog.write_text(json.dumps(document), encoding="utf-8")
    restamp(results, catalog)
    out = run(tmp_path, results, catalog=catalog, without_item_catalog=False)
    said = lambda key: page(out, f"item/{key}/index.html").by_id("sources").text()  # noqa: E731
    assert said(two) == f"Drops in: {zone_two} (a keeper, Tom 'the' & Jerry)"
    assert said(many) == f"Drops in: {zone_many} (a, b, c)"  # (the page of an item names every creature of the catalog, up to six of a zone: the summary of the table, which says various for more than two, is the table's)
    assert said(none) == f"Drops in: {zone_none}"  # (the catalog names no creature for it)
    assert said(note) == f"Drops in: {zone_note} (various)"  # (a note that says various)
    raw = (out / "item" / two / "index.html").read_text(encoding="utf-8")
    assert "&amp; Jerry" in raw and " & Jerry" not in raw  # (the ampersand of a name is escaped in the page)
    bare = tmp_path / "bare"
    bare.mkdir()
    without = run(bare, results, without_item_catalog=True)
    assert page(without, f"item/{two}/index.html").by_id("sources").text() == f"Drops in: {zone_two}"  # (no catalog: the zones alone, as the pages always said them)


def test_a_build_takes_results_that_say_the_wording_of_the_earlier_releases_or_the_rule_and_refuses_any_other_text_of_a_donor(tmp_path):
    """The Source column of a donor of the effects to exalt must be the text the catalog gives now or the text the releases before this change gave from it, and nothing else: another creature of the
    same zone stops the build."""
    from test_site_exalt_source import make_results, restamp, retext, run, shard_keys

    need_node()
    results, catalog, donors = make_results(tmp_path)
    document = json.loads(catalog.read_text(encoding="utf-8"))
    by_key = {entry["key"]: entry for entry in document["items"]}
    key = next(key for key, expected in donors.items() if expected and key in shard_keys(results))
    by_key[key]["sources"] = {"drops": [drop("Plane of Fear", "a boogeyman", "a glare lord", "a nightmare")], "sold_by": [], "quests": [], "crafted": []}
    by_key[key]["evidence"] = {"level": "wiki", "reasons": []}
    catalog.write_text(json.dumps(document), encoding="utf-8")
    restamp(results, catalog)
    assert shards.source_summary_of_earlier_releases(by_key[key]) == "Plane of Fear (a boogeyman)" and shards.source_summary(by_key[key]) == "Plane of Fear (various)"
    for name, said in (("old", "Plane of Fear (a boogeyman)"), ("new", "Plane of Fear (various)")):
        retext(results, key, said)
        folder = tmp_path / name
        folder.mkdir()
        run(folder, results, catalog=catalog, without_item_catalog=False)  # (the wording of the release of 2026-11-24, and the wording of the rule)
    retext(results, key, "Plane of Fear (a glare lord)")
    wrong = tmp_path / "wrong"
    wrong.mkdir()
    with pytest.raises(build.BuildError, match=key):
        run(wrong, results, catalog=catalog, without_item_catalog=False)
