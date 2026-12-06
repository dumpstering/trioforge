"""The held list (``rules/held.json``): the zones and items kept out of every kit until their numbers are real, in a synthetic world (invented zones, ids and names: Zorblax and friends).

A held zone acts only on a zone the client flags: while the client does not flag it, nothing about an item changes, whatever the item is (the first section holds that item for item). Once the client
flags it, a source in the zone is not a live source and the zone is ``unreleased``, whatever the era tag says; an item that has a source in such a zone and no open source is held by its zones: it ends
``hidden`` with the reason ``held-until-real`` whatever put it in (a report of players, a sighting, a quest link), and one that was out already keeps its reasons, gains that one and loses ``zone-unreleased``
(unless the hand lists say a zone of it is unreleased). A held item is out of every kit whatever its sources say, but only when the ladder
would have let it in; one that was out already keeps the reasons it had. The data of the real list, and the real catalog, are in ``test_held_data.py``.
"""

from __future__ import annotations

import pytest

from trioforge.data.evidence import (
    Context,
    EvidenceError,
    HandLists,
    HeldLists,
    Quest,
    QuestTable,
    classify,
    context_for,
    held_by_era,
    held_by_zones,
    load_held_lists,
)
from trioforge.site import view

SOURCE = [{"kind": "public-text", "ref": "a note of the developers"}]
HAND_DATA = {
    "version": "2026-10-14",
    "removed": [],
    "research_removals": [],
    "unreleased_zones": [{"names": ["Rujarkian Hills"], "ids": [3], "seal": "developer", "source": SOURCE, "date": "2026-09-17"}],
    "exists_unflagged_zones": [],
    "eql_only_zones": [],
    "cultural_containers": ["Oggok Forge"],
    "in_era_tags": ["Classic Era", "Blarg Era"],
    "out_of_era_tags": ["Quuxen Era"],
}
HAND = HandLists.from_data(HAND_DATA)
EXISTS_HAND = HandLists.from_data(
    {
        "version": "2026-10-14",
        "removed": [],
        "research_removals": [],
        "unreleased_zones": [],
        "exists_unflagged_zones": [
            {"names": ["Blarg Hideout"], "ids": [], "seal": "developer", "source": SOURCE, "date": "2026-09-17"},
            {"names": [], "ids": [7], "seal": "developer", "source": SOURCE, "date": "2026-09-17"},
        ],
        "eql_only_zones": [],
        "cultural_containers": ["Oggok Forge"],
        "in_era_tags": ["Classic Era", "Blarg Era"],
        "out_of_era_tags": ["Quuxen Era"],
    }
)
ALIASES = {
    "zorblax hollow": [1],
    "plane of hate": [2],
    "rujarkian hills": [3],
    "blarg marsh": [7],
    "quuxen heights": [8],
    "twin keep": [7, 1],  # a name of two ids, one held and one open
    "split keep": [7, 8],  # a name of two ids, both held
    "open keep": [9],  # flagged below, never held
    "mixed keep": [7, 10],  # a name of a held id and of an id that is not held and that the client does not flag (the patched table has such a name: Tomar's Terrorfields)
    "blarg hideout": [7],  # a name on the exists list that reaches a held id
}
#: the client flags 1, 2, 3, 7 and 9: 7 (Blarg Marsh) is held and flagged, 8 (Quuxen Heights) is held and not flagged, 9 is flagged and not held
FLAGGED = frozenset({1, 2, 3, 7, 9})
ZONES = {7: "Blarg Marsh", 8: "Quuxen Heights"}
ENTRY = {"key": "w90", "name": "Held Ring", "note": "kept out by its key", "seal": "model", "source": SOURCE, "date": "2026-12-04"}
HELD = HeldLists(zones=ZONES, items={"w90": ENTRY})
HELD_ZONES = HeldLists(zones=ZONES)
NO_HELD = HeldLists()


def quest(title, zone, era="Classic Era"):
    return Quest(title=title, giver="Old Zorb", zone=zone, era=era)


def ctx(*, held=HELD, flagged=FLAGGED, quests=(), aliases=ALIASES, **more):
    return Context(flagged=flagged, aliases=aliases, hand=HAND, quests=QuestTable(quests), held=held, **more)


def make_item(key="w1", name="Zorblax Ring", *, drops=(), sold_by=(), quests=(), crafted=(), foraged=(), era_tags=(), flags=()):
    return {
        "key": key,
        "name": name,
        "wiki": {"pageid": int(key[1:]), "revid": 1, "title": name},
        "slots": ["EAR"],
        "classes": ["ALL"],
        "races": ["ALL"],
        "deity": None,
        "flags": list(flags),
        "sources": {
            "drops": [{"zone": zone, "npcs": []} for zone in drops],
            "sold_by": [{"zone": zone, "npc": "A Merchant"} for zone in sold_by],
            "quests": list(quests),
            "crafted": [{"container": container, "ingredients": []} for container in crafted],
            "foraged": [{"zone": zone} for zone in foraged],
        },
        "era_tags": list(era_tags),
    }


def verdict(item, context=None):
    result = classify(item, context or ctx())
    return result["level"], [reason["code"] for reason in result["reasons"]]


# ---- a held zone acts only on a zone the client flags ------------------------------------------------------------------------------------------


def battery():
    """Items with every kind of source, of every zone of the world, with and without era tags: what the list must leave alone while the client does not flag its zones."""
    zones = ["Zorblax Hollow", "Blarg Marsh", "Quuxen Heights", "Twin Keep", "Split Keep", "Open Keep", "Rujarkian Hills", "Nowhere"]
    items = []
    for number, zone in enumerate(zones):
        for tags in ((), ("Classic Era",), ("Quuxen Era",), ("Blarg Era",)):
            n = len(items)
            items.append(make_item(f"w{100 + n}", f"Drop {n}", drops=[zone], era_tags=tags))
            items.append(make_item(f"w{300 + n}", f"Sold {n}", sold_by=[zone], era_tags=tags))
            items.append(make_item(f"w{500 + n}", f"Foraged {n}", foraged=[zone], era_tags=tags))
            items.append(make_item(f"w{700 + n}", f"Quest {n}", quests=[f"Quest of {number}"], era_tags=tags))
    items.append(make_item("w900", "Made", crafted=["Oggok Forge"]))
    items.append(make_item("w901", "Two Zones", drops=["Blarg Marsh", "Zorblax Hollow"]))
    items.append(make_item("w902", "Nothing"))
    return items, [quest(f"Quest of {number}", zone) for number, zone in enumerate(["Zorblax Hollow", "Blarg Marsh", "Quuxen Heights", "Twin Keep", "Split Keep", "Open Keep", "Rujarkian Hills", "Nowhere"])]


def test_while_the_client_does_not_flag_the_held_zones_nothing_about_any_item_changes():
    items, quests = battery()
    unflagged = FLAGGED - set(ZONES)
    with_the_list, without = ctx(held=HELD_ZONES, flagged=unflagged, quests=quests), ctx(held=NO_HELD, flagged=unflagged, quests=quests)
    assert len(items) > 100
    for item in items:
        assert classify(item, with_the_list) == classify(item, without), item["name"]
    # (a control: the same battery under a client that does flag them is not the same, so the comparison can fail)
    everyone = {item["key"] for item in items}
    for more in ({"community_keys": everyone}, {"seen_keys": everyone}, {"catalog_keys_allowed": everyone}):  # (a report, a sighting or a listing on every item changes nothing either)
        with_the_list, without = ctx(held=HELD_ZONES, flagged=unflagged, quests=quests, **more), ctx(held=NO_HELD, flagged=unflagged, quests=quests, **more)
        for item in items:
            assert classify(item, with_the_list) == classify(item, without), (item["name"], more)
    flags_them = ctx(held=HELD_ZONES, flagged=FLAGGED, quests=quests), ctx(held=NO_HELD, flagged=FLAGGED, quests=quests)
    assert any(classify(item, flags_them[0]) != classify(item, flags_them[1]) for item in items)


def test_the_code_of_the_hold_is_the_one_the_site_and_the_report_of_results_read():
    from trioforge.data import evidence

    assert evidence.HELD_CODE == "held-until-real" and evidence.HELD_CODE in view.EVIDENCE_CODES  # (the ladder writes the code out too, and the test of the codes the site words reads the source for it)


def test_a_held_zone_the_client_flags_is_held_and_its_drop_is_no_live_source():
    result = classify(make_item(drops=["Blarg Marsh"]), ctx())
    assert (result["level"], [r["code"] for r in result["reasons"]]) == ("hidden", ["held-until-real"])  # (the zones are open in the game from the day of the patch: "unreleased" would be false)
    assert result["reasons"][0]["text"] == "Held out of every kit until its numbers in the new expansion are real." and result["reasons"][0]["seal"] == "model"
    assert verdict(make_item(drops=["Blarg Marsh"]), ctx(held=NO_HELD)) == ("wiki", ["live-source:Blarg Marsh"])  # (the control: without the list it is live)


def test_the_same_zone_when_the_client_does_not_flag_it_is_what_it_was_without_the_list():
    for flagged in (FLAGGED - {7}, frozenset()):
        assert verdict(make_item(drops=["Blarg Marsh"]), ctx(flagged=flagged)) == ("hidden", ["zones-not-in-eql"])
        assert verdict(make_item(drops=["Blarg Marsh"]), ctx(flagged=flagged, held=NO_HELD)) == ("hidden", ["zones-not-in-eql"])


def test_a_zone_that_is_flagged_and_not_held_is_live_as_it_was():
    assert verdict(make_item(drops=["Zorblax Hollow"])) == ("wiki", ["live-source:Zorblax Hollow"])
    assert verdict(make_item(drops=["Open Keep"])) == ("wiki", ["live-source:Open Keep"])


def test_an_item_with_a_source_in_a_held_zone_and_one_in_an_open_zone_is_live_by_the_open_one():
    result = classify(make_item(drops=["Blarg Marsh", "Zorblax Hollow"]), ctx())
    assert result["level"] == "wiki" and [r["code"] for r in result["reasons"]] == ["live-source:Zorblax Hollow"]


def test_a_name_of_two_ids_is_not_live_when_one_of_them_is_held_and_flagged_and_held_either_way():
    assert verdict(make_item(drops=["Twin Keep"])) == ("hidden", ["held-until-real"])  # (7 held and flagged, 1 open: a name with a held and flagged id is never live)
    assert verdict(make_item(drops=["Split Keep"])) == ("hidden", ["held-until-real"])  # (7 held and flagged, 8 held and not flagged)
    assert verdict(make_item(drops=["Twin Keep"]), ctx(flagged=FLAGGED - {7})) == ("wiki", ["live-source:Twin Keep"])  # (while the client does not flag 7, the open id opens the name as it did)


@pytest.mark.parametrize("tags", [(), ("Classic Era",), ("Blarg Era",), ("Quuxen Era",)])
def test_an_era_tag_does_not_open_a_held_zone_whichever_way_it_reads(tags):
    assert verdict(make_item(drops=["Blarg Marsh"], era_tags=tags)) == ("hidden", ["held-until-real"] if "Quuxen Era" not in tags else ["held-until-real", "out-of-era"])


def test_a_vendor_a_foraging_zone_and_a_quest_giver_in_a_held_zone_are_no_live_source_either():
    assert verdict(make_item(sold_by=["Blarg Marsh"])) == ("hidden", ["held-until-real", "no-known-source"])  # (a vendor zone alone is no reason of its own: it was out already, and keeps the reason it had)
    assert verdict(make_item(foraged=["Blarg Marsh"])) == ("hidden", ["held-until-real"])
    assert verdict(make_item(quests=["Blarg Tests"]), ctx(quests=[quest("Blarg Tests", "Blarg Marsh")])) == ("hidden", ["held-until-real", "no-known-source"])
    assert verdict(make_item(quests=["Blarg Tests"]), ctx(held=NO_HELD, quests=[quest("Blarg Tests", "Blarg Marsh")])) == ("wiki", ["live-source:quest"])  # (the controls)
    assert verdict(make_item(sold_by=["Blarg Marsh"]), ctx(held=NO_HELD)) == ("wiki", ["live-source:vendor"])
    assert verdict(make_item(foraged=["Blarg Marsh"]), ctx(held=NO_HELD)) == ("wiki", ["live-source:foraged"])


def test_a_report_of_players_does_not_lift_an_item_of_a_held_zone():
    result = classify(make_item(drops=["Blarg Marsh"]), ctx(community_keys={"w1"}))
    assert result["level"] == "hidden" and [r["code"] for r in result["reasons"]] == ["community-report-outweighed", "held-until-real"]


LINK = [{"title": "Linked Zone", "label": "Blarg Test of Courage"}]  # (the label of a quest link to the page of a zone: it names a test, so the page puts a quest in the zone)


@pytest.mark.parametrize("more", [{"community_keys": {"w1"}}, {"seen_keys": {"w1"}}, {"catalog_keys_allowed": {"w1"}}], ids=["a report of players", "a seen key", "a listing"])
@pytest.mark.parametrize(
    ("source", "quests", "labels", "judged"),
    [
        ({"sold_by": ["Blarg Marsh"]}, (), (), False),
        ({"quests": ["Blarg Tests"]}, [quest("Blarg Tests", "Blarg Marsh")], (), False),
        ({"drops": ["Blarg Marsh"]}, (), (), True),
        ({"foraged": ["Blarg Marsh"]}, (), (), True),
        ({"quests": ["Linked Zone"]}, (), LINK, True),
    ],
    ids=["a vendor", "a quest giver", "a drop", "foraging", "a quest link"],
)
def test_a_report_a_sighting_or_a_listing_does_not_lift_an_item_that_its_zones_hold_whatever_the_source_is(more, source, quests, labels, judged):
    """A vendor or a quest giver in a held zone is no source of the ladder's statuses, so a report once made such an item strict: the hold comes last, as the hold by key does. A drop, foraging and a
    quest link are statuses (the closed zone outweighs a report, which the item records beside the hold); a sighting and a listing override them, and the hold takes the item out of strict all the same."""
    item = make_item(**source)
    item["sources"]["quest_labels"] = list(labels)
    aliases = {**ALIASES, "linked zone": [7]}
    result = classify(item, ctx(quests=quests, aliases=aliases, **more))
    outweighed = judged and "community_keys" in more  # (a report alone is outweighed by a closed zone; a sighting and a listing are not)
    assert (result["level"], [r["code"] for r in result["reasons"]]) == ("hidden", ["community-report-outweighed", "held-until-real"] if outweighed else ["held-until-real"]), (source, more)
    assert classify(item, ctx(quests=quests, aliases=aliases, held=NO_HELD, **more))["level"] == "strict"  # (the control: without the list the same evidence makes it strict)


def test_the_page_of_a_zone_that_a_quest_link_names_is_a_status_of_the_ladder_so_a_report_is_outweighed_and_the_hold_is_recorded_beside_it():
    item = make_item(quests=["Linked Zone"])
    item["sources"]["quest_labels"] = [{"title": "Linked Zone", "label": "Blarg Test of Courage"}]
    aliases = {**ALIASES, "linked zone": [7]}
    assert verdict(item, ctx(aliases=aliases, community_keys={"w1"})) == ("hidden", ["community-report-outweighed", "held-until-real"])
    assert verdict(item, ctx(aliases=aliases, seen_keys={"w1"})) == ("hidden", ["held-until-real"])  # (a sighting is strict evidence: the hold takes it out with its own reason alone)
    assert verdict(item, ctx(aliases=aliases, held=NO_HELD, seen_keys={"w1"}))[0] == "strict"


def test_an_item_that_one_open_source_lets_in_keeps_the_level_a_report_gives_it():
    item = make_item(drops=["Blarg Marsh"], sold_by=["Zorblax Hollow"])
    for more in ({}, {"community_keys": {"w1"}}, {"seen_keys": {"w1"}}):
        assert classify(item, ctx(**more))["level"] == classify(item, ctx(held=NO_HELD, **more))["level"], more
    assert classify(item, ctx(community_keys={"w1"}))["level"] == "strict" and classify(item, ctx())["level"] == "wiki"
    assert [r["code"] for r in classify(item, ctx())["reasons"]] == ["live-source:vendor"]  # (the held zone adds nothing to the reasons: its drop is no live source)


def test_an_item_that_was_out_already_keeps_its_reasons_gains_the_hold_and_loses_zone_unreleased_unless_the_hand_lists_say_so():
    assert verdict(make_item(drops=["Blarg Marsh"])) == ("hidden", ["held-until-real"])
    assert verdict(make_item(drops=["Blarg Marsh", "Rujarkian Hills"])) == ("hidden", ["held-until-real", "zone-unreleased"])  # (a zone that the hand lists say is unreleased)
    assert verdict(make_item(drops=["Blarg Marsh", "Nowhere"])) == ("hidden", ["held-until-real", "zones-not-in-eql"])  # (a zone that cannot be placed: the reason it had stays)
    assert verdict(make_item(drops=["Blarg Marsh"], flags=["wiki_banner_delete"])) == ("hidden", ["held-until-real", "wiki-marked-not-in-eql"])


def test_zone_unreleased_stays_only_for_the_places_the_reason_speaks_of_a_drop_foraging_and_a_quest_link_and_not_for_a_vendor_or_a_quest_giver():
    """The reason says "every drop, foraging or quest zone is flagged but not yet released": it is kept when the hand lists say a zone of those places is unreleased. A vendor or the giver of a quest is
    no place that it speaks of, so one in such a zone does not keep it."""
    assert verdict(make_item(drops=["Blarg Marsh"], sold_by=["Rujarkian Hills"])) == ("hidden", ["held-until-real"])  # (a vendor in a zone that the hand lists say is unreleased)
    giver = ctx(quests=[quest("Rujarkian Tests", "Rujarkian Hills")])
    assert verdict(make_item(drops=["Blarg Marsh"], quests=["Rujarkian Tests"]), giver) == ("hidden", ["held-until-real"])  # (a quest whose giver stands there)
    assert verdict(make_item(drops=["Blarg Marsh"], foraged=["Rujarkian Hills"])) == ("hidden", ["held-until-real", "zone-unreleased"])  # (foraging there)
    linked = make_item(drops=["Blarg Marsh"], quests=["Rujarkian Hills"])
    linked["sources"]["quest_labels"] = [{"title": "Rujarkian Hills", "label": "Rujarkian Test of Courage"}]
    assert verdict(linked) == ("hidden", ["held-until-real", "zone-unreleased"])  # (a quest link to the page of the zone)
    assert verdict(make_item(drops=["Blarg Marsh", "Rujarkian Hills"])) == ("hidden", ["held-until-real", "zone-unreleased"])  # (a drop there)


def test_an_item_that_its_zones_hold_is_hidden_with_the_reason_alone_when_a_report_made_it_strict_and_keeps_the_notes():
    result = classify(make_item(sold_by=["Blarg Marsh"], flags=["temporary"]), ctx(community_keys={"w1"}))
    assert (result["level"], [r["code"] for r in result["reasons"]]) == ("hidden", ["held-until-real", "not-for-bis"])


def test_an_item_that_a_patch_removes_says_only_that_whatever_zone_it_is_in():
    hand = HandLists.from_data({**HAND_DATA, "removed": [{"title": "Zorblax Ring", "seal": "developer", "source": SOURCE, "date": "2026-05-22"}]})
    result = classify(make_item(drops=["Blarg Marsh"]), Context(flagged=FLAGGED, aliases=ALIASES, hand=hand, held=HELD))
    assert (result["level"], [r["code"] for r in result["reasons"]]) == ("hidden", ["removed-by-patch"])


def test_an_item_that_is_held_by_its_key_and_by_its_zones_says_it_once_with_the_seal_of_its_entry():
    item = make_item("w90", "Held Ring", sold_by=["Blarg Marsh"])
    result = classify(item, ctx(community_keys={"w90"}))
    assert (result["level"], [r["code"] for r in result["reasons"]], result["reasons"][0]["seal"]) == ("hidden", ["held-until-real"], "model")


def test_the_unreleased_list_of_the_hand_lists_still_does_what_it_did():
    assert verdict(make_item(drops=["Rujarkian Hills"])) == ("hidden", ["zone-unreleased"])
    assert verdict(make_item(drops=["Rujarkian Hills"]), ctx(held=NO_HELD)) == ("hidden", ["zone-unreleased"])


# ---- the items of the list ------------------------------------------------------------------------------------------------------------------------


def test_a_held_item_that_the_ladder_would_let_in_is_hidden_with_its_own_reason_and_the_seal_of_its_entry():
    item = make_item("w90", "Held Ring", drops=["Zorblax Hollow"])
    result = classify(item, ctx())
    assert result["level"] == "hidden" and [r["code"] for r in result["reasons"]] == ["held-until-real"] and result["reasons"][0]["seal"] == "model"
    assert verdict(item, ctx(held=HELD_ZONES)) == ("wiki", ["live-source:Zorblax Hollow"])  # (the control: without the key it is in)


def test_a_held_item_is_out_whatever_put_it_in_a_report_of_players_a_sighting_or_a_listing():
    item = make_item("w90", "Held Ring", drops=["Zorblax Hollow"])
    for more in ({"community_keys": {"w90"}}, {"seen_keys": {"w90"}}, {"catalog_keys_allowed": {"w90"}}):
        assert classify(item, ctx(**more))["level"] == "hidden", more
        assert classify(item, ctx(held=HELD_ZONES, **more))["level"] == "strict", more  # (the controls: each of them is strict evidence without the key)


def test_a_held_item_that_is_out_already_keeps_the_reasons_it_had_so_the_list_changes_nothing_until_the_item_would_be_in():
    for item in (
        make_item("w90", "Held Ring", drops=["Nowhere"]),  # (hidden: unmapped)
        make_item("w90", "Held Ring", drops=["Zorblax Hollow"], era_tags=["Quuxen Era"]),  # (disputed: a live source and an era tag that is out)
        make_item("w90", "Held Ring", drops=["Quuxen Heights"]),  # (hidden: a held zone the client does not flag)
        make_item("w90", "Held Ring"),  # (no source)
    ):
        assert classify(item, ctx()) == classify(item, ctx(held=HELD_ZONES))


def test_a_held_item_keeps_the_notes_the_ladder_adds_to_every_item():
    item = make_item("w90", "Held Ring", drops=["Zorblax Hollow"], flags=["temporary"])
    assert [r["code"] for r in classify(item, ctx())["reasons"]] == ["held-until-real", "not-for-bis"]


# ---- the items whose every source is a held zone --------------------------------------------------------------------------------------------------


def test_an_item_is_held_by_its_zones_when_a_source_is_in_a_held_zone_and_no_source_is_open():
    items = [
        make_item("w1", "A", drops=["Blarg Marsh"]),  # (a held zone the client flags)
        make_item("w2", "B", drops=["Quuxen Heights"], sold_by=["Blarg Marsh"]),  # (a vendor in a flagged held zone; the other zone is held and not flagged: not a zone the list acts on)
        make_item("w3", "C", drops=["Split Keep"]),  # (a name of two held ids: one flagged)
        make_item("w4", "D", drops=["Blarg Marsh", "Zorblax Hollow"]),  # (one source is open)
        make_item("w5", "E", drops=["Twin Keep"]),  # (a name of a held id and an open one: not live, because one id is held and flagged)
        make_item("w6", "F", drops=["Blarg Marsh"], crafted=["Oggok Forge"]),  # (a recipe in a cultural container: no source that is open)
        make_item("w7", "G"),  # (no source)
        make_item("w8", "H", drops=["Nowhere"]),  # (a zone with no client id)
        make_item("w9", "I", quests=["Blarg Tests"]),  # (a quest the table places in the held zone)
        make_item("w10", "J", quests=["Zorblax Tests"]),  # (a quest the table places in an open zone)
        make_item("w11", "K", quests=["Unplaced Tests"]),  # (a quest the table does not know: nothing it can place)
        make_item("w12", "L", drops=["Blarg Marsh", "Nowhere"]),  # (a source that cannot be placed opens nothing)
        make_item("w13", "M", drops=["Blarg Marsh"], quests=["Quuxen Tests"]),  # (a quest in a zone that the client does not flag opens nothing)
        make_item("w14", "N", drops=["Blarg Marsh"], quests=["Zone-less Tests"]),  # (a quest with no zone opens nothing)
        make_item("w15", "O", drops=["Mixed Keep"]),  # (a name of a held id and of an id that is not held and not flagged)
        make_item("w16", "P", drops=["Blarg Hideout"]),  # (another name of 7)
        make_item("w17", "Q", drops=["Blarg Marsh"], crafted=["Plain Forge"]),  # (a recipe in a container that is not cultural: a live source)
        make_item("w18", "R", foraged=["Blarg Marsh"]),  # (foraging)
        make_item("w19", "S", quests=["Linked Zone"]),  # (the page links a quest that the zone page names)
    ]
    items[-1]["sources"]["quest_labels"] = [{"title": "Linked Zone", "label": "Blarg Test of Courage"}]
    quests = [quest("Blarg Tests", "Blarg Marsh"), quest("Zorblax Tests", "Zorblax Hollow"), quest("Quuxen Tests", "Quuxen Heights"), quest("Zone-less Tests", None)]
    aliases = {**ALIASES, "linked zone": [7]}
    context = ctx(quests=quests, aliases=aliases)
    found = {item["key"]: held_by_zones(item, context) for item in items}
    assert {key: zones for key, zones in found.items() if zones} == {
        "w1": ("Blarg Marsh",), "w2": ("Blarg Marsh",), "w3": ("Split Keep",), "w5": ("Twin Keep",), "w6": ("Blarg Marsh",), "w9": ("Blarg Marsh",), "w12": ("Blarg Marsh",),
        "w13": ("Blarg Marsh",), "w14": ("Blarg Marsh",), "w15": ("Mixed Keep",), "w16": ("Blarg Hideout",), "w18": ("Blarg Marsh",), "w19": ("Linked Zone",),
    }  # fmt: skip
    assert held_by_zones(items[0], ctx(held=NO_HELD)) == () and held_by_zones(items[0], ctx(flagged=FLAGGED - {7})) == ()  # (no list, or a zone that the client does not flag: nothing is held)


def test_held_items_counts_every_held_id_whether_the_client_flags_it_or_not():
    """The release check asks with the held ids put among the flagged ones: a zone that the client does not flag is held there too."""
    item = make_item("w1", "A", drops=["Quuxen Heights"])  # (8: held, and the client does not flag it)
    assert held_by_zones(item, ctx()) == () and held_by_zones(item, ctx(flagged=FLAGGED | {8})) == ("Quuxen Heights",)


def test_a_zone_on_the_exists_list_that_reaches_a_held_id_is_held_by_its_name_and_by_its_id():
    """The exists list says a zone exists although the client does not flag it, and that is the only thing that opens it while the client does not. Once the client flags a held zone the exists list says
    nothing more: the zone is held, and the item ends ``hidden`` with ``held-until-real`` among its reasons."""
    unflagged = FLAGGED - {7}  # (the client table does not flag 7, the held zone that both names reach)
    for zone in ("Blarg Hideout", "Blarg Marsh"):  # (the zone by a name of the exists list, and by the id that the list gives)
        item = make_item(drops=[zone])
        opened = f"live-source:{zone}"
        nothing_opens_it = Context(flagged=unflagged, aliases=ALIASES, hand=HAND, held=NO_HELD)
        assert verdict(item, nothing_opens_it) == ("hidden", ["zones-not-in-eql"]), zone  # (the control: with no exists list the unflagged zone opens nothing)
        assert verdict(item, Context(flagged=unflagged, aliases=ALIASES, hand=EXISTS_HAND, held=NO_HELD)) == ("wiki", [opened]), zone  # (the exists list alone opens it)
        assert verdict(item, Context(flagged=unflagged, aliases=ALIASES, hand=EXISTS_HAND, held=HELD)) == ("wiki", [opened]), zone  # (the held list acts only on a zone that the client flags)
        flagged = Context(flagged=FLAGGED, aliases=ALIASES, hand=EXISTS_HAND, held=NO_HELD)
        assert verdict(item, flagged) == ("wiki", [opened]), zone  # (the client flags it: with no held list it is open)
        assert verdict(item, Context(flagged=FLAGGED, aliases=ALIASES, hand=EXISTS_HAND, held=HELD)) == ("hidden", ["held-until-real"]), zone  # (and with the held list the exists list does not open it)
        assert "held-until-real" in {reason["code"] for reason in classify(item, Context(flagged=FLAGGED, aliases=ALIASES, hand=EXISTS_HAND, held=HELD, community_keys={"w1"}))["reasons"]}, zone


def test_a_name_of_a_held_id_and_one_that_is_not_held_is_not_live_when_the_held_id_is_flagged():
    assert verdict(make_item(drops=["Mixed Keep"]))[0] == "hidden" and verdict(make_item(drops=["Twin Keep"]))[0] == "hidden"
    assert verdict(make_item(drops=["Mixed Keep"]), ctx(flagged=FLAGGED - {7})) == ("hidden", ["zones-not-in-eql"])  # (while the client does not flag 7 it is what it was)


def test_the_context_the_catalog_build_makes_has_the_names_that_only_the_items_can_say():
    items = [make_item("w1", "Same Name"), make_item("w2", "Same Name"), make_item("w3", "Made Here", era_tags=["Quuxen Era"])]
    context = context_for(items, flagged=FLAGGED, aliases=ALIASES, hand=HAND, quests=QuestTable(()), held=HELD, community_keys={"w1"})
    assert context.ambiguous_names == {"same name"} and context.out_of_era_names == {"made here"} and context.held is HELD and context.community_keys == {"w1"}


def test_the_context_the_catalog_build_makes_cannot_be_made_without_the_held_list():
    """A caller that leaves the list out is an error and not an empty list, which would hold nothing and say nothing."""
    items = [make_item("w1", "Same Name")]
    with pytest.raises(TypeError, match="held"):
        context_for(items, flagged=FLAGGED, aliases=ALIASES, hand=HAND, quests=QuestTable(()))
    assert context_for(items, flagged=FLAGGED, aliases=ALIASES, hand=HAND, quests=QuestTable(()), held=NO_HELD).held == HeldLists()  # (an empty list is a list that was given)


# ---- the items an era tag holds ---------------------------------------------------------------------------------------------------------------------


#: the held list's eras: Blarg Era (in era by the hand lists) and Quuxen Era (out of era); Classic Era is in era and on no list of the hold
ERAS = HeldLists(zones=ZONES, eras=frozenset({"blarg era", "quuxen era"}))
BY_ERA = {"community_keys": {"w1"}}, {"seen_keys": {"w1"}}, {"catalog_keys_allowed": {"w1"}}


def era_ctx(**more):
    return ctx(held=ERAS, **more)


@pytest.mark.parametrize("more", BY_ERA, ids=["a report of players", "a seen key", "a listing"])
@pytest.mark.parametrize("tag", ["Blarg Era", "Quuxen Era", "BLARG era"])
def test_an_item_with_a_tag_of_the_list_and_no_open_source_is_hidden_whatever_lifts_it(more, tag):
    """An item of the expansion that no place lets in (here: no source at all) is lifted by a report with the numbers of the old game; the tag keeps it out, in era or out of it."""
    item = make_item(era_tags=[tag])
    result = classify(item, era_ctx(**more))
    assert (result["level"], [r["code"] for r in result["reasons"]], result["reasons"][0]["seal"]) == ("hidden", ["held-until-real"], "model")
    assert classify(item, ctx(held=NO_HELD, **more))["level"] == "strict"  # (the control: without the tag on the list the same evidence makes it strict)
    assert classify(item, ctx(held=HeldLists(zones=ZONES, eras=frozenset({"classic era"})), **more))["level"] == "strict"  # (and so does a list of other eras)


@pytest.mark.parametrize("tag", ["blarg era", "BLARG ERA", "Blarg  Era", " Blarg Era ", "Blarg Era", "bLaRg   eRa"], ids=["lower case", "upper case", "two spaces", "padded", "no-break space", "case and spacing"])
def test_a_tag_spelled_with_another_case_or_spacing_is_the_tag_of_the_list(tag):
    """The pages spell an era tag as they like (the parser collapses the spaces of a tag, but a page that it did not parse may not): the list compares tags by their era keys, which fold the case, the
    spacing and the width of the characters, and reports the tag in one spelling. Comparing with ``casefold`` alone, or with plain equality, lets such an item in."""
    item = make_item(era_tags=[tag])
    assert held_by_era(item, era_ctx()) == ("Blarg Era",)
    assert verdict(item, era_ctx(community_keys={"w1"})) == ("hidden", ["held-until-real"])
    assert verdict(item, ctx(held=NO_HELD, community_keys={"w1"}))[0] == "strict"  # (the control: with no list the report lifts it)


def test_a_list_built_directly_has_its_eras_by_their_era_keys_as_the_file_gives_them():
    """``Context`` puts the alias names in the form of the alias table when it is built directly; the list does the same for its eras, so a list made in code holds what the file would."""
    spelled = HeldLists(zones=ZONES, eras=frozenset({"Blarg Era", " QUUXEN   era "}))
    assert spelled.eras == ERAS.eras == {"blarg era", "quuxen era"}
    assert HeldLists(eras=["Blarg Era", "BLARG era"]).eras == frozenset({"blarg era"})  # (any collection of tags, each once)
    assert HeldLists(zones=ZONES, eras=ERAS.eras) == ERAS and HeldLists().eras == frozenset()
    assert verdict(make_item(era_tags=["Blarg Era"]), ctx(held=spelled, community_keys={"w1"})) == ("hidden", ["held-until-real"])
    assert verdict(make_item(era_tags=["BLARG era"]), ctx(held=HeldLists(zones=ZONES, eras=frozenset({"Blarg Era"})), community_keys={"w1"})) == ("hidden", ["held-until-real"])


@pytest.mark.parametrize(
    "eras",
    [[1], [None], [["Blarg Era"]], [b"Blarg Era"], ["Blarg Era", 7], [{"era": "Blarg Era"}], 5, None, "Blarg Era", b"Blarg Era"],
    ids=["a number", "None", "a list", "bytes", "a tag and a number", "an object", "not a collection (a number)", "not a collection (None)", "one text", "one bytes"],
)
def test_a_list_built_directly_with_eras_that_are_not_a_collection_of_text_is_refused_with_a_clear_error(eras):
    """The eras are any collection of tags, each text. A tag that is not text, and a collection that is no collection (a bare text would be read letter by letter, and a number cannot be read at all), are
    refused as a list in a file is, naming the section, and never crash inside the comparison of tags."""
    with pytest.raises(EvidenceError, match=r"eras: .*(era name|collection of era tags)") as raised:
        HeldLists(zones=ZONES, eras=eras)
    assert raised.value.problems and all(problem.startswith("eras: ") for problem in raised.value.problems)


def test_an_item_held_by_its_era_is_held_whether_or_not_the_client_flags_a_zone():
    item = make_item(era_tags=["Blarg Era"])
    for flagged in (FLAGGED, FLAGGED - set(ZONES), frozenset()):
        assert verdict(item, era_ctx(flagged=flagged, community_keys={"w1"})) == ("hidden", ["held-until-real"]), flagged


def test_a_recipe_in_a_cultural_container_with_a_tag_of_the_list_is_held_and_the_same_recipe_in_an_open_container_is_not():
    cultural, open_ = make_item("w2", "Cultural", crafted=["Oggok Forge"], era_tags=["Blarg Era"]), make_item("w3", "Plain", crafted=["Plain Forge"], era_tags=["Blarg Era"])
    assert verdict(cultural, era_ctx(community_keys={"w2"})) == ("hidden", ["held-until-real"])
    assert verdict(cultural, ctx(held=NO_HELD, community_keys={"w2"}))[0] == "strict"
    assert verdict(open_, era_ctx()) == ("wiki", ["live-source:craft"]) and verdict(open_, era_ctx(community_keys={"w3"}))[0] == "strict"  # (a live source: untouched)


@pytest.mark.parametrize("more", BY_ERA, ids=["a report of players", "a seen key", "a listing"])
def test_an_item_with_an_open_source_or_with_a_tag_that_is_not_on_the_list_is_untouched(more):
    """An open source is a live source of the ladder (a drop, a vendor, foraging, a quest, a recipe in a container that is not cultural); a tag that the list does not hold holds nothing."""
    items = [
        make_item(drops=["Zorblax Hollow"], era_tags=["Blarg Era"]),
        make_item(sold_by=["Zorblax Hollow"], era_tags=["Quuxen Era"]),
        make_item(foraged=["Open Keep"], era_tags=["Blarg Era"]),
        make_item(quests=["Zorblax Tests"], era_tags=["Blarg Era"]),
        make_item(era_tags=["Classic Era"]),
        make_item(era_tags=[]),
        make_item(era_tags=["Unheard Era"]),
    ]
    quests = [quest("Zorblax Tests", "Zorblax Hollow")]
    for item in items:
        held_by_era_list = classify(item, era_ctx(quests=quests, **more))
        assert held_by_era_list == classify(item, ctx(held=NO_HELD, quests=quests, **more)), item["sources"]  # (the control is a context that holds nothing: no zone, no key, no era)
        assert "held-until-real" not in [reason["code"] for reason in held_by_era_list["reasons"]], item["sources"]
    assert classify(items[0], era_ctx(quests=quests, **more))["level"] != "hidden" and classify(items[0], ctx(held=NO_HELD, quests=quests, **more))["level"] != "hidden"  # (an item that is open stays open)


def test_an_item_that_was_out_already_keeps_its_reasons_and_gains_none_from_its_era_tag():
    for item in (
        make_item(era_tags=["Quuxen Era"]),  # (out of era: out-of-era)
        make_item(era_tags=["Blarg Era"]),  # (no source)
        make_item(era_tags=["Blarg Era"], flags=["wiki_banner_delete"]),  # (the page says it is gone)
        make_item(era_tags=["Blarg Era"], crafted=["Oggok Forge"]),  # (cultural)
        make_item(era_tags=["Blarg Era"], drops=["Rujarkian Hills"]),  # (unreleased by the hand lists)
    ):
        assert classify(item, era_ctx()) == classify(item, ctx(held=NO_HELD)), item["sources"]
    assert verdict(make_item(era_tags=["Quuxen Era"]), era_ctx()) == ("hidden", ["out-of-era"])
    assert verdict(make_item(era_tags=["Blarg Era"], flags=["wiki_banner_delete"]), era_ctx(community_keys={"w1"})) == ("hidden", ["community-report-outweighed", "wiki-marked-not-in-eql"])


def test_an_item_held_by_its_zones_and_its_era_says_the_hold_once_and_a_patch_removal_says_only_the_removal():
    item = make_item(drops=["Blarg Marsh"], era_tags=["Blarg Era"])
    assert verdict(item, era_ctx(community_keys={"w1"})) == ("hidden", ["community-report-outweighed", "held-until-real"])  # (the zones decide, as they did: the era adds nothing)
    assert verdict(item, era_ctx()) == ("hidden", ["held-until-real"]) and verdict(make_item(sold_by=["Blarg Marsh"], era_tags=["Blarg Era"]), era_ctx(community_keys={"w1"})) == ("hidden", ["held-until-real"])
    hand = HandLists.from_data({**HAND_DATA, "removed": [{"title": "Zorblax Ring", "seal": "developer", "source": SOURCE, "date": "2026-05-22"}]})
    removed = classify(make_item(era_tags=["Blarg Era"]), Context(flagged=FLAGGED, aliases=ALIASES, hand=hand, held=ERAS))
    assert [r["code"] for r in removed["reasons"]] == ["removed-by-patch"]


def test_held_by_era_names_the_tags_that_hold_an_item_and_asks_the_ladder_whether_a_source_is_open():
    from trioforge.data import evidence

    both = make_item(era_tags=["Quuxen Era", "Blarg Era", "Classic Era"])
    assert evidence.held_by_era(both, era_ctx()) == ("Blarg Era", "Quuxen Era")  # (sorted, in the spelling of the reports)
    assert evidence.held_by_era(make_item(drops=["Zorblax Hollow"], era_tags=["Blarg Era"]), era_ctx()) == ()
    assert evidence.held_by_era(both, ctx(held=NO_HELD)) == () and evidence.held_by_era(make_item(era_tags=["Classic Era"]), era_ctx()) == ()


# ---- the file ---------------------------------------------------------------------------------------------------------------------------------------


def document(**over):
    base = {"version": "2026-12-04", "zones": [{"id": 7, "name": "Blarg Marsh"}], "items": [ENTRY]}
    base.update(over)
    return {key: value for key, value in base.items() if value is not None}


def test_a_list_of_zones_and_items_is_read_and_a_zone_is_held_by_its_id():
    held = HeldLists.from_data(document(zones=[{"id": 7, "name": "Blarg Marsh"}, {"id": 8, "name": "Quuxen Heights"}]))
    assert held.zone_ids == {7, 8} and held.zones[7] == "Blarg Marsh" and set(held.items) == {"w90"}
    assert HeldLists.from_data(document(zones=[], items=[])) == HeldLists()


@pytest.mark.parametrize(
    ("problem", "bad"),
    [
        ("items: missing", document(items=None)),
        ("zones: missing", document(zones=None)),
        ("unknown key", document(extra=1)),
        ("version: must be a calendar date", document(version="2026-02-30")),
        ("must be a list", document(zones={})),
        ("must be an object", document(zones=[7])),
        ("unknown key 'ids'", document(zones=[{"id": 7, "name": "A", "ids": []}])),
        ("missing 'name'", document(zones=[{"id": 7}])),
        ("missing 'id'", document(zones=[{"name": "A"}])),
        ("id must be a whole number", document(zones=[{"id": "7", "name": "A"}])),
        ("id must be a whole number", document(zones=[{"id": True, "name": "A"}])),
        ("id must be a whole number", document(zones=[{"id": -1, "name": "A"}])),
        ("name must be non-blank text", document(zones=[{"id": 7, "name": " "}])),
        ("listed twice", document(zones=[{"id": 7, "name": "A"}, {"id": 7, "name": "B"}])),
        ("listed twice", document(items=[ENTRY, ENTRY])),
        ("key must be a catalog item key", document(items=[{**ENTRY, "key": "A ring"}])),
        ("seal must be one of", document(items=[{**ENTRY, "seal": "me"}])),
        ("source", document(items=[{**ENTRY, "source": []}])),
        ("missing 'note'", document(items=[{k: v for k, v in ENTRY.items() if k != "note"}])),
    ],
)
def test_a_list_that_is_not_in_the_form_is_refused_with_every_problem(problem, bad):
    with pytest.raises(EvidenceError) as raised:
        HeldLists.from_data(bad)
    assert any(problem in line for line in raised.value.problems), raised.value.problems


def test_with_the_ids_of_the_clients_table_every_held_zone_must_be_one_of_them():
    HeldLists.from_data(document(), zone_ids=[1, 7, 9])
    with pytest.raises(EvidenceError, match="not a zone id of the client's table"):
        HeldLists.from_data(document(), zone_ids=[1, 9])


def test_a_file_is_read_by_its_path_and_a_file_that_is_not_json_is_refused(tmp_path):
    path = tmp_path / "held.json"
    path.write_text('{"version": "2026-12-04", "zones": [], "items": []}', encoding="utf-8")
    assert load_held_lists(path) == HeldLists()
    path.write_text("{", encoding="utf-8")
    with pytest.raises(EvidenceError):
        load_held_lists(path)


# ---- the eras of the file --------------------------------------------------------------------------------------------------------------------------


def test_the_eras_of_a_list_are_read_by_their_era_keys_and_the_section_is_optional():
    assert HeldLists.from_data(document(eras=["Blarg Era", "FearHateRevamp Era"])).eras == {"blarg era", "fearhaterevamp era"}
    assert HeldLists.from_data(document()).eras == frozenset() and HeldLists.from_data(document(eras=[])).eras == frozenset()


@pytest.mark.parametrize(
    ("problem", "bad"),
    [
        ("eras: must be a list", document(eras="Blarg Era")),
        ("must be an era name ending in 'Era'", document(eras=["Blarg"])),
        ("must be an era name ending in 'Era'", document(eras=[" "])),
        ("must be an era name ending in 'Era'", document(eras=["Era"])),
        ("must be an era name ending in 'Era'", document(eras=[7])),
        ("is listed twice", document(eras=["Blarg Era", "BLARG era"])),
    ],
)
def test_eras_that_are_not_era_tags_are_refused_with_every_problem(problem, bad):
    with pytest.raises(EvidenceError) as raised:
        HeldLists.from_data(bad)
    assert any(problem in line for line in raised.value.problems), raised.value.problems
