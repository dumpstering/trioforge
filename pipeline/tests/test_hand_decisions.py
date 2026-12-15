"""The three hand lists of decisions about single items (``rules/hand-lists.json``): ``kept_quest_items``, ``in_era_items`` and ``source_overrides``.

Each is a list in the style of ``shields``: an entry has a key, the name of the item (for the reader, and the builder refuses an entry whose name is not the item's), a note, a seal, a source and a day.
``kept_quest_items`` says that an item a quest asks for is kept and worn all the same, so the ladder leaves out the ``not-for-bis`` mark that the quest table gives it. ``in_era_items`` says that an item
the wiki tags with an out-of-era period is in the game: the tag is no reason to dispute it (the other reasons stay). ``source_overrides`` replaces the sources of an item, which the wiki has wrong.
The three apply to the item named and to no other, and an entry that no longer changes anything is reported by the build.

Every item below is invented, except in the last tests, which read the committed lists and the committed catalog.
"""

import copy
import json
from pathlib import Path

import pytest
from test_evidence import ctx, hand_data, make_item, problems_of

from trioforge.data import catalog as catalog_module
from trioforge.data.catalog import BuildError
from trioforge.data.evidence import HandLists, classify, load_hand_lists, out_of_era_names, title_key

REPO = Path(__file__).resolve().parents[2]
SECTIONS = ("kept_quest_items", "in_era_items", "source_overrides", "duplicate_rows")
PLAYER_REPORT = [{"kind": "private-player", "ref": "maintainer's private observation"}]  # (what the rules file cites for a thing that players report and nobody has measured)
SOURCES = {"drops": [{"zone": "Zorblax Hollow", "npcs": []}], "sold_by": [], "quests": [], "crafted": []}


def entry(section, key="w1", name="Zorblax Token", **changes):
    found = {
        "key": key,
        "name": name,
        "note": "The maintainer saw it in the game, so the list says so.",
        "seal": "player",
        "source": PLAYER_REPORT,
        "date": "2026-12-14",
    }
    if section == "source_overrides":
        found["sources"] = copy.deepcopy(SOURCES)
    if section == "duplicate_rows":
        found["of"] = "w9"
    found.update(changes)
    return found


def with_entries(**sections):
    return ctx(hand=HandLists.from_data(hand_data(**sections)))


def codes_of(item, context):
    result = classify(item, context)
    return result["level"], [reason["code"] for reason in result["reasons"]]


# ---- the lists are read like the shield lists ---------------------------------------------------------------------------------------


def test_hand_lists_without_the_three_sections_still_load():
    hand = HandLists.from_data(hand_data())
    assert [dict(getattr(hand, section)) for section in SECTIONS] == [{}, {}, {}, {}]


def test_the_four_sections_are_read_by_item_key():
    hand = HandLists.from_data(
        hand_data(
            kept_quest_items=[entry("kept_quest_items", "w1", "Zorblax Token")],
            in_era_items=[entry("in_era_items", "w2", "Zorblax Ring"), entry("in_era_items", "w3", "Quuxen Ring")],
            source_overrides=[entry("source_overrides", "w4", "Zorblax Cord")],
            duplicate_rows=[entry("duplicate_rows", "w5", "Zorblax Loop")],
        )
    )
    assert list(hand.kept_quest_items) == ["w1"] and list(hand.in_era_items) == ["w2", "w3"] and list(hand.source_overrides) == ["w4"]
    assert list(hand.duplicate_rows) == ["w5"] and hand.duplicate_rows["w5"]["of"] == "w9"
    assert hand.in_era_items["w3"]["name"] == "Quuxen Ring" and hand.source_overrides["w4"]["sources"] == SOURCES and hand.kept_quest_items["w1"]["seal"] == "player"
    assert [dict(getattr(HandLists.from_data(hand_data(**{section: []})), section)) for section in SECTIONS] == [{}, {}, {}, {}]


def test_a_section_that_is_not_one_of_the_three_is_refused():
    assert any("kept_items" in problem for problem in problems_of(hand_data(kept_items=[])))


@pytest.mark.parametrize("section", SECTIONS)
@pytest.mark.parametrize(
    ("edit", "mention"),
    [
        (lambda e: e.update(key="x1"), "key"),
        (lambda e: e.update(key="w1 "), "key"),
        (lambda e: e.update(key=1), "key"),
        (lambda e: e.pop("key"), "key"),
        (lambda e: e.update(name="  "), "name"),
        (lambda e: e.pop("name"), "name"),
        (lambda e: e.update(note=""), "note"),
        (lambda e: e.pop("note"), "note"),
        (lambda e: e.update(seal="judgment"), "seal"),
        (lambda e: e.update(date="2026-02-30"), "date"),
        (lambda e: e.update(source=[]), "source"),
        (lambda e: e.update(source=[{"kind": "private-player", "ref": "a number of sightings"}]), "source"),
        (lambda e: e.update(extra=1), "extra"),
    ],
)
def test_a_bad_entry_of_a_decision_list_is_refused_with_the_problem_named(section, edit, mention):
    data = hand_data(**{section: [entry(section)]})
    edit(data[section][0])
    found = problems_of(data)
    assert any(problem.startswith(f"{section}[0]") and mention in problem for problem in found), found


@pytest.mark.parametrize("section", SECTIONS)
@pytest.mark.parametrize("value", [{}, "w1", None, ["w1"], [["w1"]], 5])
def test_a_decision_section_must_be_a_list_of_objects(section, value):
    assert any(problem.startswith(section) for problem in problems_of(hand_data(**{section: value})))


@pytest.mark.parametrize("section", SECTIONS)
def test_a_key_listed_twice_in_a_decision_section_is_refused(section):
    data = hand_data(**{section: [entry(section, "w1"), entry(section, "w1", "Quuxen Ring")]})
    assert any("twice" in problem and problem.startswith(f"{section}[1]") for problem in problems_of(data))


def test_the_sections_may_name_the_same_item():
    HandLists.from_data(hand_data(kept_quest_items=[entry("kept_quest_items")], in_era_items=[entry("in_era_items")]))


@pytest.mark.parametrize(
    "sources",
    [
        None,
        [],
        {"drops": []},  # the four lists are all there
        {**SOURCES, "extra": []},
        {**SOURCES, "drops": "Chardok"},
        {**SOURCES, "drops": [{"zone": "Chardok"}]},  # the creatures are a list, empty when none is named
        {**SOURCES, "drops": [{"zone": "Chardok", "npcs": "a thing"}]},
        {**SOURCES, "drops": [{"zone": "Chardok", "npcs": [""]}]},
        {**SOURCES, "drops": [{"zone": "", "npcs": []}]},
        {**SOURCES, "drops": [{"zone": "Chardok", "npcs": [], "extra": 1}]},
        {**SOURCES, "quests": [""]},
        {**SOURCES, "quests": "A Quest"},
        {**SOURCES, "sold_by": [{"zone": "Chardok", "npc": "a vendor"}]},  # an override names drops and quests only
        {**SOURCES, "crafted": [{"container": "Forge", "ingredients": []}]},
    ],
)
def test_the_sources_of_an_override_are_the_four_lists_of_the_catalog_and_a_bad_one_is_refused(sources):
    data = hand_data(source_overrides=[entry("source_overrides", sources=sources)])
    found = problems_of(data)
    assert any(problem.startswith("source_overrides[0]") and "sources" in problem for problem in found), found


def test_the_sources_of_an_override_may_name_no_creature_a_creature_and_a_quest():
    for sources in (
        {**SOURCES, "drops": [{"zone": "Chardok", "npcs": []}]},
        {**SOURCES, "drops": [{"zone": "Chardok", "npcs": ["a creature", "another"]}, {"zone": None, "npcs": []}]},
        {**SOURCES, "drops": [], "quests": ["A Quest"]},
        {"drops": [], "sold_by": [], "quests": [], "crafted": []},
    ):
        HandLists.from_data(hand_data(source_overrides=[entry("source_overrides", sources=sources)]))


# ---- what each list does to the item it names ---------------------------------------------------------------------------------------


def test_a_quest_item_is_marked_not_for_bis_and_a_kept_quest_item_is_not():
    token = make_item("w1", "Zorblax Token", drops=[("Zorblax Hollow", ["a"])])
    assert codes_of(token, ctx()) == ("wiki", ["live-source:Zorblax Hollow", "not-for-bis"])  # "Handin Quest" wants a Zorblax Token
    kept = with_entries(kept_quest_items=[entry("kept_quest_items", "w1", "Zorblax Token")])
    assert codes_of(token, kept) == ("wiki", ["live-source:Zorblax Hollow"])
    other = make_item("w5", "Zorblax Token", drops=[("Zorblax Hollow", ["a"])])  # (the list is the item's key and no other: a page of the same name is as it was)
    assert "not-for-bis" in codes_of(other, kept)[1]


def test_a_kept_quest_item_is_still_not_for_bis_for_the_other_reasons_and_the_text_stops_naming_the_quest():
    temporary = make_item("w1", "Zorblax Token", drops=[("Zorblax Hollow", ["a"])], flags=["temporary"])
    kept = with_entries(kept_quest_items=[entry("kept_quest_items", "w1", "Zorblax Token")])
    result = classify(temporary, kept)
    note = next(reason for reason in result["reasons"] if reason["code"] == "not-for-bis")
    assert "Temporary" in note["text"] and "hand-in" not in note["text"]


def test_an_item_tagged_out_of_era_is_disputed_and_an_in_era_item_is_not_disputed_for_the_tag():
    ring = make_item("w1", "Zorblax Ring", drops=[("Plane of Hate", ["a"])], era_tags=["Kunark Era"])
    assert codes_of(ring, ctx()) == ("disputed", ["live-source:Plane of Hate", "out-of-era-tag-live-zone"])
    listed = with_entries(in_era_items=[entry("in_era_items", "w1", "Zorblax Ring")])
    assert codes_of(ring, listed) == ("wiki", ["live-source:Plane of Hate"])
    both = make_item("w1", "Zorblax Ring", drops=[("Plane of Hate", ["a"])], era_tags=["Kunark Era", "Classic Era"])
    assert codes_of(both, ctx())[0] == "disputed" and codes_of(both, listed) == ("wiki", ["live-source:Plane of Hate"])  # (a page with both kinds of tag is disputed for the same tag)


def test_an_in_era_item_leaves_the_other_items_of_the_tag_disputed():
    other = make_item("w2", "Quuxen Ring", drops=[("Plane of Hate", ["a"])], era_tags=["Kunark Era"])
    listed = with_entries(in_era_items=[entry("in_era_items", "w1", "Zorblax Ring")])
    assert codes_of(other, listed) == ("disputed", ["live-source:Plane of Hate", "out-of-era-tag-live-zone"])


def test_an_in_era_item_without_a_live_source_is_hidden_for_that_and_not_for_the_tag():
    ring = make_item("w1", "Zorblax Ring", drops=[("Quuxen Hills", ["a"])], era_tags=["Kunark Era"])
    level, found = codes_of(ring, ctx())
    assert level == "hidden" and "out-of-era" in found
    listed = with_entries(in_era_items=[entry("in_era_items", "w1", "Zorblax Ring")])
    level, found = codes_of(ring, listed)
    assert level == "hidden" and "out-of-era" not in found and found  # (the zone that is not flagged still hides it)


def test_an_in_era_item_is_no_out_of_era_ingredient():
    ring = make_item("w1", "Zorblax Ring", era_tags=["Kunark Era"])
    assert out_of_era_names([ring], HandLists.from_data(hand_data())) == frozenset({title_key("Zorblax Ring")})  # (a recipe that needs it has an out-of-era ingredient)
    assert out_of_era_names([ring], HandLists.from_data(hand_data(in_era_items=[entry("in_era_items", "w1", "Zorblax Ring")]))) == frozenset()


# ---- the build: the names are the items', and the sources are replaced ---------------------------------------------------------------------


def pull():
    return [make_item("w1", "Zorblax Token"), make_item("w2", "Zorblax Ring", quests=["Zorblax Quest"]), make_item("w4", "Zorblax Cord", quests=["Zorblax Quest"])]


def hand_with(**sections):
    return HandLists.from_data(hand_data(**sections))


def test_the_build_refuses_an_entry_whose_key_is_on_no_page_or_whose_name_is_not_the_items():
    catalog_module.check_hand_decisions(pull(), hand_with(kept_quest_items=[entry("kept_quest_items", "w1", "Zorblax Token")]))
    catalog_module.check_hand_decisions(pull(), hand_with(in_era_items=[entry("in_era_items", "w2", "ZORBLAX  ring")]))  # (names are compared as the ladder compares titles)
    with pytest.raises(BuildError, match=r"kept_quest_items.*w9.*no page"):
        catalog_module.check_hand_decisions(pull(), hand_with(kept_quest_items=[entry("kept_quest_items", "w9", "Zorblax Token")]))
    with pytest.raises(BuildError, match=r"in_era_items.*w2.*Zorblax Ring.*Quuxen Ring"):
        catalog_module.check_hand_decisions(pull(), hand_with(in_era_items=[entry("in_era_items", "w2", "Quuxen Ring")]))
    with pytest.raises(BuildError, match=r"source_overrides.*w4"):
        catalog_module.check_hand_decisions(pull(), hand_with(source_overrides=[entry("source_overrides", "w4", "Zorblax Belt")]))
    with pytest.raises(BuildError, match="2 problem"):
        catalog_module.check_hand_decisions(
            pull(), hand_with(kept_quest_items=[entry("kept_quest_items", "w9", "Zorblax Token")], in_era_items=[entry("in_era_items", "w2", "Quuxen Ring")])
        )


def test_a_source_override_replaces_the_sources_of_its_item_and_of_no_other_and_the_ladder_reads_the_new_ones():
    items = pull()
    hand = hand_with(source_overrides=[entry("source_overrides", "w4", "Zorblax Cord")])
    before = copy.deepcopy(items)
    idle = catalog_module.apply_source_overrides(items, hand)
    assert idle == [] and items[2]["sources"] == SOURCES and items[0] == before[0] and items[1] == before[1]
    assert items[2]["sources"] is not hand.source_overrides["w4"]["sources"]  # (a copy: the list is never changed by the build)
    context = ctx()
    assert codes_of(before[2], context) == ("wiki", ["live-source:quest"])  # (a quest of the table gave it)
    assert codes_of(items[2], context) == ("wiki", ["live-source:Zorblax Hollow"])  # (a drop in a live zone, with no creature named)


def test_a_duplicate_row_is_hidden_as_a_repeat_and_the_row_it_repeats_is_as_it_was():
    """The same item can stand in the catalog twice, under two spellings of its name (the wiki's page and the page of EQ Legends Tools): a kit could wear a Lore item once from each row. The list
    ``duplicate_rows`` names the row that repeats another (``of``): the ladder hides it with ``duplicate-row``, and the row it repeats keeps its own level."""
    loop = make_item("w1", "Zorblax Loop", drops=[("Zorblax Hollow", ["a"])])
    hoop = make_item("w9", "Zorblax Hoop", drops=[("Zorblax Hollow", ["a"])])
    listed = with_entries(duplicate_rows=[entry("duplicate_rows", "w1", "Zorblax Loop")])
    assert codes_of(loop, ctx()) == ("wiki", ["live-source:Zorblax Hollow"])
    assert codes_of(loop, listed) == ("hidden", ["duplicate-row"])
    assert codes_of(hoop, listed) == ("wiki", ["live-source:Zorblax Hollow"])
    other = make_item("w5", "Zorblax Loop", drops=[("Zorblax Hollow", ["a"])])  # (the list is the item's key and no other)
    assert codes_of(other, listed)[0] == "wiki"


def test_a_duplicate_row_is_hidden_only_when_the_row_it_repeats_is_live_and_can_be_worn_and_an_entry_that_hides_nothing_is_idle():
    """The repeat leaves the kits so that the item stays in them once: the build refuses an entry whose original is not a row that stays (a level below wiki, or no slot), and says that an entry changes nothing
    when its row is hidden for another reason."""
    hand = hand_with(duplicate_rows=[entry("duplicate_rows", "w1", "Zorblax Token")])  # (of w9)
    live = [{"key": "w1", "name": "Zorblax Token", "slots": ["EAR"], "evidence": {"level": "hidden", "reasons": [{"code": "duplicate-row"}]}},
            {"key": "w9", "name": "Zorblax Hoop", "slots": ["EAR"], "evidence": {"level": "wiki", "reasons": [{"code": "live-source:Zorblax Hollow"}]}}]
    catalog_module.check_duplicate_originals(live, hand)
    for spoiled in ({"evidence": {"level": "disputed", "reasons": []}}, {"evidence": {"level": "hidden", "reasons": []}}, {"slots": []}):
        with pytest.raises(BuildError, match=r"duplicate_rows: w1 repeats w9"):
            catalog_module.check_duplicate_originals([live[0], {**live[1], **spoiled}], hand)
    assert catalog_module.hand_decision_report(live, ctx(hand=hand), idle_overrides=[])["duplicate_rows"] == {"entries": 1, "idle": []}
    other = [{**live[0], "evidence": {"level": "hidden", "reasons": [{"code": "removed-by-patch"}]}}, live[1]]
    assert catalog_module.hand_decision_report(other, ctx(hand=hand), idle_overrides=[])["duplicate_rows"] == {"entries": 1, "idle": ["w1"]}


def test_the_build_refuses_a_duplicate_row_whose_original_is_on_no_page_or_is_the_row_itself():
    items = pull() + [make_item("w9", "Zorblax Hoop")]
    catalog_module.check_hand_decisions(items, hand_with(duplicate_rows=[entry("duplicate_rows", "w1", "Zorblax Token")]))
    with pytest.raises(BuildError, match=r"duplicate_rows.*w1.*w7.*no page"):
        catalog_module.check_hand_decisions(items, hand_with(duplicate_rows=[entry("duplicate_rows", "w1", "Zorblax Token", of="w7")]))
    with pytest.raises(BuildError, match=r"duplicate_rows.*w1.*itself"):
        catalog_module.check_hand_decisions(items, hand_with(duplicate_rows=[entry("duplicate_rows", "w1", "Zorblax Token", of="w1")]))


def test_no_two_live_rows_of_the_committed_catalog_are_one_item_with_a_lore_and_a_plain_row():
    """A Lore item counts once whichever row it comes from. A kit can wear any item twice (its own place and one of the two Any places, which take any item, and an ear, a finger or a wrist has two places of
    its own), so every slot counts: two live rows with the same slots, classes, stats, resists, weight and weapon and a name that is the other's but for a letter or two, one of them Lore and one not, are one item
    under two spellings (the wiki's page and the page of EQ Legends Tools). The list ``duplicate_rows`` hides the repeat; this holds the catalog to it. (A Shovel and Shovel, A Torch and Torch are not such a pair:
    the rows differ in slots and weight, and so are two items that share a word.)"""
    import difflib
    import re

    document = json.loads((REPO / "derived" / "catalog.json").read_text(encoding="utf-8"))
    groups: dict[str, list[dict]] = {}
    for item in document["items"]:
        if item["evidence"]["level"] in ("wiki", "strict") and item["slots"]:
            signature = json.dumps([item["slots"], item["classes"], item["stats"], item["sv"], item["weight"], item["weapon"]], sort_keys=True)
            groups.setdefault(signature, []).append(item)

    def spelled(item):
        return re.sub(r"[^a-z0-9]", "", item["name"].lower())

    found = []
    for rows in groups.values():
        for first in rows:
            for second in rows:
                if first["key"] < second["key"] and ("lore" in first["flags"]) != ("lore" in second["flags"]) and difflib.SequenceMatcher(None, spelled(first), spelled(second)).ratio() >= 0.9:
                    found.append((first["key"], first["name"], second["key"], second["name"]))
    assert found == []
    assert {"w35503", "w73769"} <= set(load_hand_lists(REPO / "rules" / "hand-lists.json").duplicate_rows)  # (the two pairs that there were, and the repeats the list hides: Loop and Thurible)
    rows = {item["name"]: item for item in document["items"]}
    for article, plain in (("A Shovel", "Shovel"), ("A Torch", "Torch")):
        assert (rows[article]["slots"], rows[article]["weight"]) != (rows[plain]["slots"], rows[plain]["weight"])  # (the junk pairs that share a word are not one item)


def test_an_override_makes_the_tier_rule_again_from_the_new_sources():
    """The wiki's parser and the merge of EQ Legends Tools work the tier rule out from the sources; the override replaces the sources, so it works the rule out again: a quest item (an item that arrives at +0)
    that the list makes a drop is a drop, and an item that cannot be upgraded stays so."""
    items = pull()
    items[2]["tier_rule"] = "fixed0"  # (a quest gave it: no drop)
    never = copy.deepcopy(items[2])
    never["key"], never["tier_rule"] = "w5", "never"
    items.append(never)
    hand = hand_with(source_overrides=[entry("source_overrides", "w4", "Zorblax Cord"), entry("source_overrides", "w5", "Zorblax Cord")])
    catalog_module.apply_source_overrides(items, hand)
    assert items[2]["sources"]["drops"] == SOURCES["drops"] and items[2]["tier_rule"] == "drop"
    assert items[3]["tier_rule"] == "never"


def test_every_item_of_the_committed_catalog_has_the_tier_rule_its_own_sources_give():
    from trioforge.data.normalize import _tier_rule

    document = json.loads((REPO / "derived" / "catalog.json").read_text(encoding="utf-8"))
    wrong = [item["key"] for item in document["items"] if item["tier_rule"] != _tier_rule(item["name"], set(item["flags"]), item["sources"], item["tier_rule"] == "never")]
    assert wrong == []


@pytest.mark.parametrize(
    "bad",
    [
        {"drops": [{"zone": "Chardok", "npcs": ["<b>a creature</b>"]}], "sold_by": [], "quests": [], "crafted": []},
        {"drops": [{"zone": "Char​dok", "npcs": []}], "sold_by": [], "quests": [], "crafted": []},
        {"drops": [{"zone": "Chardok", "npcs": [], "notes": []}], "sold_by": [], "quests": [], "crafted": []},
        {"drops": [], "sold_by": [], "quests": ["Q" * 201], "crafted": []},
    ],
)
def test_the_sources_of_an_override_are_held_to_the_schema_of_the_catalog_and_the_build_names_the_entry(bad):
    items = pull()
    hand = hand_with(source_overrides=[entry("source_overrides", "w4", "Zorblax Cord", sources=bad)])
    with pytest.raises(BuildError, match=r"source_overrides entry w4"):
        catalog_module.apply_source_overrides(items, hand)


def test_the_build_reports_an_override_that_changes_the_drops_of_an_item_that_eq_legends_tools_has_a_page_for():
    items = pull()
    hand = hand_with(source_overrides=[entry("source_overrides", "w4", "Zorblax Cord")])
    assert catalog_module.overrides_over_eqlt(items, hand) == []  # (an item of the wiki alone)
    items[2]["origin"] = {"source": "eqlegendstools", "slug": "zorblax-cord", "overrides_wiki": True}
    assert catalog_module.overrides_over_eqlt(items, hand) == ["w4"]
    items[2]["sources"] = copy.deepcopy(SOURCES)
    assert catalog_module.overrides_over_eqlt(items, hand) == []  # (the same drops: the entry changes nothing the page says)
    report = catalog_module.hand_decision_report(items, ctx(), idle_overrides=[], over_eqlt=["w4"])
    assert report["source_overrides"]["over_eqlt"] == ["w4"]
    assert report["duplicate_rows"] == {"entries": 0, "idle": []}


def test_an_item_with_an_override_is_given_no_quest_by_the_table_of_rewards_either():
    """The wiki has its quest, and so has the table (a quest that names the item as a reward): the override says the item has no quest, so the ladder does not look the item up among the rewards."""
    blade = make_item("w6", "Zorblax Blade")  # (the "Reward Quest" of the table gives a Zorblax Blade)
    assert codes_of(blade, ctx()) == ("wiki", ["live-source:quest"])
    listed = with_entries(source_overrides=[entry("source_overrides", "w6", "Zorblax Blade")])
    swapped = copy.deepcopy(blade)
    swapped["sources"] = copy.deepcopy(SOURCES)
    assert codes_of(swapped, listed) == ("wiki", ["live-source:Zorblax Hollow"])
    other = make_item("w7", "Zorblax Blade")  # (a page of the same name and another key is as it was)
    assert codes_of(other, listed) == ("wiki", ["live-source:quest"])


def test_an_override_that_changes_nothing_is_idle_and_so_are_the_other_entries_that_do_nothing():
    items = pull()
    items[2]["sources"] = copy.deepcopy(SOURCES)
    hand = hand_with(source_overrides=[entry("source_overrides", "w4", "Zorblax Cord")])
    assert catalog_module.apply_source_overrides(items, hand) == ["w4"]
    # a kept quest item that no quest asks for, and an in-era item that carries no out-of-era tag
    context = ctx(
        hand=hand_with(
            kept_quest_items=[entry("kept_quest_items", "w2", "Zorblax Ring")],
            in_era_items=[entry("in_era_items", "w2", "Zorblax Ring"), entry("in_era_items", "w5", "Quuxen Ring")],
            source_overrides=[entry("source_overrides", "w4", "Zorblax Cord")],
        )
    )
    tagged = [make_item("w2", "Zorblax Ring"), make_item("w5", "Quuxen Ring", era_tags=["Kunark Era"])]
    report = catalog_module.hand_decision_report(tagged, context, idle_overrides=["w4"])
    assert report == {
        "kept_quest_items": {"entries": 1, "idle": ["w2"]},
        "in_era_items": {"entries": 2, "idle": ["w2"]},
        "source_overrides": {"entries": 1, "idle": ["w4"], "over_eqlt": []},
        "duplicate_rows": {"entries": 0, "idle": []},
    }
    working = ctx(hand=hand_with(kept_quest_items=[entry("kept_quest_items", "w1", "Zorblax Token")]))
    assert catalog_module.hand_decision_report([make_item("w1", "Zorblax Token")], working, idle_overrides=[])["kept_quest_items"] == {"entries": 1, "idle": []}


def test_the_report_of_an_empty_build_names_the_three_lists_with_nothing_in_them():
    assert catalog_module.hand_decision_report([], ctx(), idle_overrides=[]) == {
        **{section: {"entries": 0, "idle": []} for section in (*SECTIONS[:2], "duplicate_rows")},
        "source_overrides": {"entries": 0, "idle": [], "over_eqlt": []},
    }


# ---- the committed lists and the committed catalog --------------------------------------------------------------------------------------

DECIDED = {  # section -> (key, name)
    "kept_quest_items": ("w16557", "Will of Innoruuk"),
    "in_era_items": ("w32826", "Greenmist Boots"),
    "source_overrides": ("w17295", "Spirit Wracked Cord"),
}


@pytest.fixture(scope="module")
def real_hand():
    return load_hand_lists(REPO / "rules" / "hand-lists.json")


def test_the_committed_lists_hold_the_three_decisions_and_say_what_they_are(real_hand):
    for section, (key, name) in DECIDED.items():
        found = dict(getattr(real_hand, section))
        assert list(found) == [key] and found[key]["name"] == name, section
        assert found[key]["seal"] == "player" and found[key]["source"] == PLAYER_REPORT and found[key]["date"] == ("2026-12-15" if section == "source_overrides" else "2026-12-14"), section  # (the entry of the cord was made the day after the other two)
        assert not any(character.isdigit() for character in found[key]["note"]), section  # (a private source gives no count, value or date)
    assert real_hand.source_overrides["w17295"]["sources"] == {"drops": [{"zone": "Chardok", "npcs": ["Grand Lorekeeper Kino Shai`din"]}], "sold_by": [], "quests": [], "crafted": []}  # (the drop of the page of EQ Legends Tools, creature and all, and no quest: the quest is not in the game)


@pytest.fixture(scope="module")
def committed():
    document = json.loads((REPO / "derived" / "catalog.json").read_text(encoding="utf-8"))
    return {item["key"]: item for item in document["items"]}


def reason_codes(item):
    return [reason["code"] for reason in item["evidence"]["reasons"]]


def test_the_items_of_the_committed_catalog_are_as_the_lists_say(committed):
    will, boots = committed["w16557"], committed["w32826"]
    assert will["evidence"]["level"] == "wiki" and "not-for-bis" not in reason_codes(will) and reason_codes(will) == ["live-source:quest"]
    assert boots["evidence"]["level"] == "wiki" and reason_codes(boots) == ["live-source:Plane of Fear"]


def test_the_spirit_wracked_cord_is_a_drop_as_eq_legends_tools_says_with_the_creature_it_names_and_no_quest(committed):
    """The page of the tools of 14 December names the creature, and the entry of the list keeps it and drops the quests the wiki gives (the quest is not in the game), so the drop is the one source that counts.
    Every reason of the item is pinned."""
    cord = committed["w17295"]
    assert cord["sources"] == {"drops": [{"zone": "Chardok", "npcs": ["Grand Lorekeeper Kino Shai`din"]}], "sold_by": [], "quests": [], "crafted": []}
    assert cord["evidence"]["level"] == "wiki" and reason_codes(cord) == ["live-source:Chardok", "source-eql-tools", "wiki-marked-revamped"]
    assert cord["origin"]["source"] == "eqlegendstools" and cord["tier_rule"] == "drop"
    ring = committed["w17294"]  # (the wiki's quest takes the ring on hand-in, and the cord's quest is that quest: it stays marked, and is no decision of these lists)
    assert "not-for-bis" in reason_codes(ring)


def test_the_other_items_of_the_tag_of_the_boots_are_still_disputed(committed):
    tagged = [item for item in committed.values() if "FearHateRevamp Era" in (item.get("era_tags") or ())]
    assert len(tagged) == 52 and sum(1 for item in tagged if item["evidence"]["level"] == "disputed") == 51
    assert [item["key"] for item in tagged if item["evidence"]["level"] != "disputed"] == ["w32826"]


def test_the_summary_counts_the_entries_and_every_entry_changes_something(committed):
    summary = json.loads((REPO / "derived" / "catalog-summary.json").read_text(encoding="utf-8"))
    assert summary["hand_decisions"] == {
        "kept_quest_items": {"entries": 1, "idle": []},
        "in_era_items": {"entries": 1, "idle": []},
        "source_overrides": {"entries": 1, "idle": [], "over_eqlt": []},
        "duplicate_rows": {"entries": 2, "idle": []},
    }
