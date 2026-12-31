"""Zone pages: the zones the sources of the items name, grouped by creature, vendor, quest and foraging (``trioforge.site.zones``), and the address parts of the pages (``trioforge.site.slugs``).

Every zone, creature, vendor and item here is invented. The catalog items are made by hand in the catalog's own form, and the quests are the quest table's own form.
"""

from __future__ import annotations

import random
import re
from pathlib import Path

import pytest

from trioforge.data import evidence
from trioforge.site import newitems, slugs, zones
from trioforge.site.slugs import creature_anchor, zone_slug

REPO = Path(__file__).resolve().parents[2]


def catalog_item(key, *, drops=(), sold_by=(), quests=(), crafted=(), foraged=(), labels=(), name=None):
    sources = {
        "drops": [{"zone": zone, "npcs": list(npcs)} for zone, npcs in drops],
        "sold_by": [{"zone": zone, "npc": npc} for zone, npc in sold_by],
        "quests": list(quests),
        "crafted": [{"container": container, "ingredients": list(ingredients)} for container, ingredients in crafted],
        "quest_labels": [{"title": title, "label": label} for title, label in labels],
    }
    if foraged:
        sources["foraged"] = [{"zone": zone} for zone in foraged]
    return {"key": key, "name": name or f"Item {key}", "sources": sources}


QUESTS = evidence.QuestTable.from_data(
    {
        "quests": [
            {"title": "Fetch the Banner", "giver": "Captain Quill", "zone": "Pinewatch", "era": None, "rewards": ["Item w3"], "wants": [], "wiki_title": None},
            {"title": "A Quest Without a Place", "giver": None, "zone": None, "era": None, "rewards": [], "wants": [], "wiki_title": None},
        ]
    }
)


# ---- the address parts -------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Plane of Hate", "plane-of-hate"),
        ("Veeshan's Peak", "veeshan-s-peak"),
        ("The Ruins of Sebilis", "the-ruins-of-sebilis"),
        ("Cazic-Thule", "cazic-thule"),
        ("  Lower   Guk  ", "lower-guk"),
        ("Ak`Anon", "ak-anon"),
        ("Plane of Sky (Level 2)", "plane-of-sky-level-2"),
        ("???", ""),
        ("", ""),
    ],
)
def test_the_address_of_a_zone_is_its_name_in_lower_case_with_each_run_of_other_characters_one_hyphen(name, slug):
    assert zone_slug(name) == slug


def test_the_anchor_of_a_creature_is_c_and_the_same_rule_on_its_name():
    assert creature_anchor("Innoruuk") == "c-innoruuk"
    assert creature_anchor("a ghoul lord") == "c-a-ghoul-lord"
    assert creature_anchor("Dragoon V`Lask") == "c-dragoon-v-lask"
    assert creature_anchor("???") == "c-"


def test_the_two_functions_are_the_ones_the_other_features_share_and_say_so():
    assert slugs.__all__ == ["creature_anchor", "zone_slug"]
    text = (REPO / "pipeline" / "trioforge" / "site" / "slugs.py").read_text(encoding="utf-8")
    assert 're.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")' in text
    assert 'return "c-" + zone_slug(name)' in text


# ---- the sources of an item ---------------------------------------------------------------------------------------------------------------------------


def test_the_sources_of_a_catalog_item_are_every_zone_creature_vendor_quest_recipe_and_foraging_place():
    item = catalog_item(
        "w3",
        drops=[("Lower Guk", ["a ghoul lord", "the frenzied ghoul"]), ("Plane of Hate", ["Innoruuk"]), ("Lower Guk", ["a ghoul lord", "A Ghoul Lord", "a shade"])],
        sold_by=[("Freeport", "Merchant Aila"), ("Freeport", "Merchant Aila"), (None, "A Wanderer")],
        quests=["Fetch the Banner", "A Quest Without a Place"],
        labels=[("Fetch the Banner", "The Banner Quest")],
        crafted=[("Forge", ["Iron Rod", "Hammer"])],
        foraged=["Misty Thicket", "Misty Thicket"],
        name="Item w3",
    )
    sources = zones.sources_of(item, QUESTS, evidence.ambiguous_names([item]))
    assert [(place.zone, place.creatures, place.various) for place in sources.drops] == [("Lower Guk", ("a ghoul lord", "the frenzied ghoul", "a shade"), False), ("Plane of Hate", ("Innoruuk",), False)]  # (a zone the catalog lists twice is one, a creature once whatever its case)
    assert sources.vendors == (zones.Vendor("Freeport", "Merchant Aila"), zones.Vendor(None, "A Wanderer"))
    assert [(quest.title, quest.shown, quest.giver, quest.zone) for quest in sources.quests] == [
        ("Fetch the Banner", "The Banner Quest", "Captain Quill", "Pinewatch"),
        ("A Quest Without a Place", "A Quest Without a Place", None, None),
    ]
    assert sources.recipes == (zones.Recipe("Forge", ("Iron Rod", "Hammer")),)
    assert sources.foraged == ("Misty Thicket",)
    assert sources.full and sources.zones() == ["Lower Guk", "Plane of Hate", "Freeport", "Pinewatch", "Misty Thicket"]


def test_a_quest_reached_by_a_recorded_redirect_title_shows_its_giver_and_its_zone():
    """An item whose link names a redirect page of the wiki (``redirects`` of the quest) is a quest of that table: the ladder and the places of the item already say so (``newitems``), and the source line of the page says the same."""
    table = evidence.QuestTable.from_data(
        {
            "quests": [
                {"title": "Fetch the Banner", "giver": "Captain Quill", "zone": "Pinewatch", "era": None, "rewards": [], "wants": [], "wiki_title": None, "redirects": ["Banner Errand", "banner_fetching"]},
                {"title": "A Quest Without a Place", "giver": None, "zone": None, "era": None, "rewards": [], "wants": [], "wiki_title": None},
            ]
        }
    )
    item = catalog_item("w9", quests=["Banner Errand", "Banner Fetching", "A Quest Without a Place", "Not A Quest"], name="Item w9")
    assert newitems.places(item, table, evidence.ambiguous_names([item])) == ["Pinewatch"]  # (what the ladder's side already did)
    sources = zones.sources_of(item, table, evidence.ambiguous_names([item]))
    assert [(quest.title, quest.giver, quest.zone) for quest in sources.quests] == [
        ("Banner Errand", "Captain Quill", "Pinewatch"),
        ("Banner Fetching", "Captain Quill", "Pinewatch"),
        ("A Quest Without a Place", None, None),
        ("Not A Quest", None, None),
    ]
    assert sources.zones() == ["Pinewatch"]


def test_a_note_in_the_list_of_creatures_is_no_creature_and_one_that_says_many_makes_the_zone_various():
    item = catalog_item("w1", drops=[("A", ["?", "- 2 spawns, Confirmed"]), ("B", ["Various (50+)", "x"]), ("C", [])])
    places = {place.zone: place for place in zones.sources_of(item).drops}
    assert (places["A"].creatures, places["A"].various) == ((), False)
    assert (places["B"].creatures, places["B"].various) == (("x",), True)
    assert (places["C"].creatures, places["C"].various) == ((), False)


def test_a_drop_with_no_zone_has_no_page_to_be_on_and_is_left_out():
    item = catalog_item("w1", drops=[(None, ["stray"]), ("", ["stray"]), ("Real Zone", ["a keeper"])])
    assert [place.zone for place in zones.sources_of(item).drops] == ["Real Zone"]


def test_the_sources_of_a_build_without_the_catalog_are_the_summary_of_the_item_table():
    record = {"drops": ["Plane of Fear", "Lower Guk"], "mobs": [1, ["a ghoul lord", "the frenzied ghoul"]], "sold": ["Freeport"], "quests": ["Q one"], "crafted": 2, "forage": ["Misty Thicket"], "more": {"drops": 4}}
    sources = zones.sources_of_record(record)
    assert not sources.full
    assert [(p.zone, p.creatures, p.various) for p in sources.drops] == [("Plane of Fear", (), True), ("Lower Guk", ("a ghoul lord", "the frenzied ghoul"), False)]
    assert sources.vendors == (zones.Vendor("Freeport"),) and [q.title for q in sources.quests] == ["Q one"] and len(sources.recipes) == 2 and sources.more == {"drops": 4}
    assert zones.sources_of_record(None).empty() and zones.sources_of_record({}).empty()


# ---- the zones ----------------------------------------------------------------------------------------------------------------------------------------


def make_sources():
    return {
        "w1": zones.sources_of(catalog_item("w1", drops=[("Lower Guk", ["a ghoul lord", "Innoruuk"]), ("Plane of Hate", ["Innoruuk"])])),
        "w2": zones.sources_of(catalog_item("w2", drops=[("Lower Guk", ["a ghoul lord"])], sold_by=[("Freeport", "Merchant Aila")])),
        "w3": zones.sources_of(catalog_item("w3", quests=["Fetch the Banner"], foraged=["Misty Thicket"], drops=[("Lower Guk", ["Various (50+)"])]), QUESTS),
        "w4": zones.sources_of(catalog_item("w4", drops=[("Lower Guk", [])], sold_by=[("Freeport", "Merchant Aila"), ("Freeport", "Merchant Bram")])),
    }


def test_an_item_with_several_sources_is_on_the_page_of_each_zone_and_under_each_creature_that_gives_it():
    table = zones.build_zones(make_sources())
    assert sorted(table.zones) == ["freeport", "lower-guk", "misty-thicket", "pinewatch", "plane-of-hate"]
    guk = table.zones["lower-guk"]
    assert {group.name: group.keys for group in guk.creatures} == {"Innoruuk": ["w1"], "a ghoul lord": ["w1", "w2"]}  # (w1 is under two creatures of the zone; the creature of two zones is on both pages)
    assert guk.various == ["w3"] and guk.unknown == ["w4"]
    assert [group.keys for group in table.zones["plane-of-hate"].creatures] == [["w1"]]
    assert {group.name: group.keys for group in table.zones["freeport"].vendors} == {"Merchant Aila": ["w2", "w4"], "Merchant Bram": ["w4"]}
    assert [(group.name, group.keys, group.detail) for group in table.zones["pinewatch"].quests] == [("Fetch the Banner", ["w3"], "Captain Quill")]  # (a quest is on the zone of its giver)
    assert table.zones["misty-thicket"].foraged == ["w3"]
    assert sorted(guk.keys()) == ["w1", "w2", "w3", "w4"] and len(guk.keys()) == 4  # (every item once)


def test_a_creature_has_its_anchor_on_the_page_and_every_section_has_one_that_no_creature_can_have():
    table = zones.build_zones(make_sources())
    assert {group.anchor for group in table.zones["lower-guk"].creatures} == {"c-innoruuk", "c-a-ghoul-lord"}
    anchors = {zones.UNKNOWN_ANCHOR, zones.VARIOUS_ANCHOR, zones.VENDORS_ANCHOR, zones.QUESTS_ANCHOR, zones.FORAGED_ANCHOR}
    assert not [anchor for anchor in anchors if anchor.startswith("c-")]


def test_a_name_gives_the_address_of_its_zone_and_the_link_of_a_creature_exists_only_where_the_page_has_it():
    table = zones.build_zones(make_sources())
    assert table.link("Lower Guk") == "/zone/lower-guk/" and table.link("Nowhere") is None
    assert table.creature_link("Lower Guk", "Innoruuk") == "/zone/lower-guk/#c-innoruuk"
    assert table.creature_link("Plane of Hate", "a ghoul lord") is None and table.creature_link("Nowhere", "Innoruuk") is None


def test_two_names_of_a_zone_that_give_one_address_are_one_page_named_by_the_spelling_of_the_most_items_and_the_other_is_listed():
    """The collision is resolved, not refused: the pages are one, so no item is lost and no two zones share an address; the choice is the same for the same data."""
    sources = {
        "w1": zones.sources_of(catalog_item("w1", drops=[("Cazic Thule", ["a"])])),
        "w2": zones.sources_of(catalog_item("w2", drops=[("Cazic-Thule", ["b"])])),
        "w3": zones.sources_of(catalog_item("w3", drops=[("Cazic Thule", ["c"])])),
    }
    table = zones.build_zones(sources)
    assert list(table.zones) == ["cazic-thule"]
    zone = table.zones["cazic-thule"]
    assert zone.name == "Cazic Thule" and zone.also == ("Cazic-Thule",)  # (two items spell it with a space, one with a hyphen)
    assert table.slug_of == {"Cazic Thule": "cazic-thule", "Cazic-Thule": "cazic-thule"}
    assert zone.keys() == ["w1", "w2", "w3"]
    tied = zones.build_zones({"w1": sources["w1"], "w2": sources["w2"]})
    assert tied.zones["cazic-thule"].name == "Cazic Thule"  # (equal counts: the first in the order of the letters, whatever order the items came in)
    assert zones.build_zones({"w2": sources["w2"], "w1": sources["w1"]}).zones["cazic-thule"].name == "Cazic Thule"


def test_two_creatures_of_a_zone_that_give_one_anchor_are_one_group_named_by_the_spelling_of_the_most_items():
    sources = {
        "w1": zones.sources_of(catalog_item("w1", drops=[("Z", ["Lord Nagafen"])])),
        "w2": zones.sources_of(catalog_item("w2", drops=[("Z", ["Lord  Nagafen"])])),
        "w3": zones.sources_of(catalog_item("w3", drops=[("Z", ["Lord Nagafen"])])),
    }
    (group,) = zones.build_zones(sources).zones["z"].creatures
    assert (group.name, group.anchor, group.keys) == ("Lord Nagafen", "c-lord-nagafen", ["w1", "w2", "w3"])


def test_a_creature_whose_name_has_no_letter_or_digit_gives_no_anchor_and_its_items_are_under_unknown_creature():
    sources = {"w1": zones.Sources(drops=(zones.DropPlace("Z", ("`", "a keeper")),)), "w2": zones.Sources(drops=(zones.DropPlace("Z", ("..",)),))}
    zone = zones.build_zones(sources).zones["z"]
    assert [group.name for group in zone.creatures] == ["a keeper"] and zone.unknown == ["w2"]


def test_a_zone_whose_name_has_no_letter_or_digit_is_refused_with_a_clear_error_and_not_left_without_a_page():
    with pytest.raises(zones.ZoneError, match=r"zone name '\?\?\?'.*no letter or digit"):
        zones.build_zones({"w1": zones.Sources(drops=(zones.DropPlace("???", ("a keeper",)),))})


def test_a_vendor_with_no_name_is_a_vendor_and_a_quest_with_no_zone_has_no_page_to_start_on():
    sources = {"w1": zones.Sources(vendors=(zones.Vendor("Freeport"), zones.Vendor("Freeport", "Merchant Aila")), quests=(zones.Quest("Q"),))}
    table = zones.build_zones(sources)
    assert [group.name for group in table.zones["freeport"].vendors] == ["A vendor", "Merchant Aila"]
    assert list(table.zones) == ["freeport"]


def test_the_same_sources_in_any_order_give_the_same_pages():
    sources = make_sources()
    first = zones.build_zones(sources)
    keys = list(sources)
    random.Random(7).shuffle(keys)
    second = zones.build_zones({key: sources[key] for key in keys})
    assert first.zones == second.zones and first.slug_of == second.slug_of


# ---- what a zone says of itself ------------------------------------------------------------------------------------------------------------------------


RAID = ["Veeshan's Peak", "Sebilis"]
DEFINITION = newitems.load_definition()
ALIASES = {"chardok": (103,), "sebilis": (89,), "ruins of sebilis": (89,), "lower guk": (65,)}


def test_a_raid_zone_is_one_the_rules_list_or_a_plane():
    assert zones.is_raid_zone("Veeshan's Peak", RAID) and zones.is_raid_zone("Plane of Hate", RAID) and zones.is_raid_zone("Plane of Sky", ())
    assert not zones.is_raid_zone("Lower Guk", RAID) and not zones.is_raid_zone("Planes of Power", RAID) and not zones.is_raid_zone("The Plane of Fear", RAID)


def test_a_zone_is_new_through_a_group_when_the_client_zone_of_its_name_is_one_of_the_groups_or_its_name_is_the_groups_own():
    marks = zones.zone_marks(["Chardok"], RAID, DEFINITION, ALIASES)
    assert marks == zones.ZoneMarks(False, ("Rulers of Kunark",))  # (client zone 103 is one of the zones of Rulers of Kunark: not a raid zone of the rules' list, whatever its fame)
    assert zones.zone_marks(["Lower Guk"], RAID, DEFINITION, ALIASES) == zones.ZoneMarks(False, ())
    assert zones.zone_marks(["Nektropos Undercrofts"], RAID, DEFINITION, ALIASES).new == ("Nektropos Castle",)  # (a place the zone table has no id for, matched by the group's own name for it)


def test_a_zone_with_several_spellings_is_marked_when_any_of_them_is():
    marks = zones.zone_marks(["Sebilis", "The Ruins of Sebilis"], RAID, DEFINITION, ALIASES)
    assert marks.raid and marks.new == ("Rulers of Kunark",)
    assert zones.zone_marks(["The Ruins of Sebilis"], [], DEFINITION, ALIASES) == zones.ZoneMarks(False, ("Rulers of Kunark",))


def test_the_classes_of_an_item_are_all_the_names_of_up_to_four_or_how_many():
    assert zones.class_text(["ALL"]) == "All classes"
    assert zones.class_text(["PAL", "WAR"]) == "Warrior, Paladin"  # (in the order of the site's classes)
    assert zones.class_text(["WAR", "CLR", "PAL", "RNG"]) == "Warrior, Cleric, Paladin, Ranger"
    assert zones.class_text(["WAR", "CLR", "PAL", "RNG", "SHD"]) == "5 classes"
    assert zones.class_text([]) == "No class"


# ---- the page of a zone and the index ----------------------------------------------------------------------------------------------------------------


def facts_for(keys, new=()):
    return {key: zones.ItemFacts(key, f"Item {key}", f"/item/{key}/", "Head", "All classes", key in new) for key in keys}


def test_the_items_of_a_group_are_the_ones_the_kits_wear_most_first_then_the_runner_ups_then_by_name():
    table = zones.build_zones(make_sources())
    counts = {"w1": (5, 0), "w2": (0, 7), "w3": (0, 0), "w4": (9, 1)}
    page = zones.zone_page(table.zones["lower-guk"], facts_for(counts), counts, zones.ZoneMarks(False, ()))
    creatures = next(section for section in page.sections if section.ident == "creatures")
    ghoul = next(block for block in creatures.blocks if block.anchor == "c-a-ghoul-lord")
    assert [row.facts.key for row in ghoul.rows] == ["w1", "w2"]  # (worn in 5 kits before a runner-up in 7)
    assert [block.heading for block in creatures.blocks] == ["a ghoul lord", "Innoruuk", "Various creatures", "Unknown creature"]  # (both have the most worn item, w1: then by name; the two groups with no creature come last, whatever they hold)
    assert (page.total, page.kit_items) == (4, 2)


def test_a_zone_page_says_how_many_of_its_items_are_in_a_published_best_kit_in_the_words_of_the_count():
    table = zones.build_zones(make_sources())
    counts = {"w1": (5, 0), "w2": (0, 7), "w3": (0, 0), "w4": (9, 1)}
    page = zones.zone_page(table.zones["lower-guk"], facts_for(counts), counts, zones.ZoneMarks(True, ("Rulers of Kunark",)))
    assert zones.count_text(page) == "2 of the 4 items here are in a published best kit."
    assert page.raid and page.new == ("Rulers of Kunark",) and page.title.endswith(" · TrioForge") and "2 of the 4 items" in page.description
    one = zones.zone_page(table.zones["plane-of-hate"], facts_for(["w1"]), {"w1": (3, 0)}, zones.ZoneMarks(False, ()))
    assert zones.count_text(one) == "The one item here is in a published best kit."
    none = zones.zone_page(table.zones["freeport"], facts_for(["w2", "w4"]), {}, zones.ZoneMarks(False, ()))
    assert zones.count_text(none) == "None of the 2 items here is in a published best kit."
    assert zones._count_text(1, 3) == "1 of the 3 items here is in a published best kit."
    assert zones._count_text(0, 0) == "No item comes from this zone."


def test_the_sections_of_a_zone_page_are_the_creatures_the_vendors_the_quests_and_the_foraging_in_that_order_and_only_those_it_has():
    table = zones.build_zones(make_sources())
    counts = {key: (0, 0) for key in make_sources()}
    guk = zones.zone_page(table.zones["lower-guk"], facts_for(counts), counts, zones.ZoneMarks(False, ()))
    assert [section.ident for section in guk.sections] == ["creatures"]
    freeport = zones.zone_page(table.zones["freeport"], facts_for(counts), counts, zones.ZoneMarks(False, ()))
    assert [(section.ident, section.heading) for section in freeport.sections] == [("vendors", "Sold by")]
    pinewatch = zones.zone_page(table.zones["pinewatch"], facts_for(counts), counts, zones.ZoneMarks(False, ()))
    assert [(section.ident, section.heading) for section in pinewatch.sections] == [("quests", "Quests that start here")]
    assert pinewatch.sections[0].blocks[0].note == "Captain Quill"
    thicket = zones.zone_page(table.zones["misty-thicket"], facts_for(counts), counts, zones.ZoneMarks(False, ()))
    assert [(section.ident, [row.facts.key for row in section.rows]) for section in thicket.sections] == [("foraged", ["w3"])]


def test_a_row_that_no_kit_names_has_no_place_for_the_mark_of_a_trio():
    assert not zones.Row(facts_for(["w1"])["w1"], 0, 0).marked
    assert zones.Row(facts_for(["w1"])["w1"], 0, 2).marked and zones.Row(facts_for(["w1"])["w1"], 1, 0).marked


def test_the_index_lists_first_the_zones_with_the_most_items_in_best_kits_then_the_raid_zones_and_the_others_in_the_order_of_the_alphabet():
    pages = []
    for name, total, kit, raid in (("The Hole", 5, 0, False), ("Chardok", 40, 12, True), ("Plane of Hate", 30, 12, True), ("Lower Guk", 20, 3, False), ("Ak'Anon", 4, 0, False)):
        pages.append(zones.ZonePage(name, zone_slug(name), "", "", (), raid, (), total, kit, ()))
    index = zones.zones_page(pages)
    assert [link.name for link in index.top] == ["Chardok", "Plane of Hate", "Lower Guk"]  # (12 and 12: by name; none of the zones with no best-kit item)
    assert [link.name for link in index.raid] == ["Chardok", "Plane of Hate"]
    assert index.total == 5 and index.raid[0].href == "/zone/chardok/"
    assert [link.name for link in index.other] == ["Ak'Anon", "The Hole", "Lower Guk"], "a leading The is not sorted on: The Hole comes between Ak'Anon and Lower Guk"


def test_the_words_of_the_pages_have_no_character_that_a_name_in_the_data_could_use_to_break_the_markup():
    """The names are printed escaped by the templates; the model keeps them as the data has them."""
    sources = {"w1": zones.Sources(drops=(zones.DropPlace("Plane <i>of</i> Hate", ("Tom \"the\" <b>Bold</b> & Jerry",)),))}
    table = zones.build_zones(sources)
    (zone,) = table.zones.values()
    assert zone.slug == "plane-i-of-i-hate" and zone.name == "Plane <i>of</i> Hate"
    assert re.fullmatch(r"c-[a-z0-9-]+", zone.creatures[0].anchor)


def test_veeshans_peak_is_a_raid_zone_and_new_content_by_the_real_rules_whatever_the_client_flags():
    """The client of 2026-12-14 lost the flag of the zone (id 108); the marks of its page and the spoiler filter read the rules' raid list, the alias table and the definition of new content, and none of them the flag."""
    import json

    from trioforge import rules as rules_module

    raid = rules_module.load().get("effects.raid_zones")
    aliases = evidence.load_aliases(REPO / "rules" / "zone-aliases.json")
    zone_table = json.loads((REPO / "derived" / "client" / "zones.json").read_text(encoding="utf-8"))["zones"]
    assert not next(zone for zone in zone_table if zone["id"] == 108)["flagged"]
    for spelling in ("Veeshan's Peak", "Veeshan`s Peak", "Veeshan\u2019s Peak", "Veeshans Peak"):
        assert zones.zone_marks([spelling], raid, DEFINITION, aliases).new == ("Rulers of Kunark",), spelling
    assert zones.zone_marks(["Veeshan's Peak"], raid, DEFINITION, aliases) == zones.ZoneMarks(True, ("Rulers of Kunark",))
    group = next(group for group in DEFINITION.groups if group.name == "Rulers of Kunark")
    assert 108 in group.zone_ids and not {508, 816} & group.zone_ids  # (the other two rows of the client table with this name are no zone of any group)
