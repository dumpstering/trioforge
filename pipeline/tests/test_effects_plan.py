"""Tests for the exalt plan: effects matched onto the items of a kit under the rules of the wiki's Exaltations page.

The effects, donors and hosts are small and made up here, so each rule has a case of its own; the plan of real kits is in test_effects_files.py."""

import dataclasses
import json
from pathlib import Path

import frozen

import pytest

from trioforge.effects import judgment, plan
from trioforge.effects import spells as sp
from trioforge.effects.layer import Context

J = frozen.judgment()  # (the numbers of this file are written for level 50: the judgment of the frozen rules, whatever the live rules' level is)
CLASSES = ("PAL", "MNK", "BER")


def donor(key, slots, classes=("ALL",), two_hand=False, arrival=4, access=3):
    return {"key": key, "slots": list(slots), "classes": list(classes), "two_hand": two_hand, "arrival": arrival, "access": access, "eligible": True}


def effect(eid, kind, donors, category=None, magnitude=100, focus_kind="spell_haste"):
    record = {"id": eid, "kind": kind, "name": eid, "items": donors, "category": category or ("focus_" + focus_kind if kind == "focus" else "damage"), "magnitude": magnitude}
    if kind == "focus":
        record["focus"] = {"kind": focus_kind, "family": eid, "tier": 2, "spa": 127, "min_pct": magnitude, "max_pct": magnitude, "limits": {}}
    return record


def context(effects, shares=None, classes=CLASSES):
    shares = shares or {c: 1.0 for c in classes}
    cov = {e["id"]: {c: {"share": shares.get(c, 0.0), "n": 1, "of": 1} for c in classes} for e in effects if e["kind"] == "focus"}
    return Context(
        J, effects, {e["id"]: e for e in effects}, cov, {c: {} for c in classes}, {c: {} for c in classes}, {c: 1.0 for c in classes}, {}, 1.0,
        {c: False for c in classes}, {}, sp.SpellBook([], 50),
    )  # fmt: skip


def option(eid, score=1.0, member="PAL"):
    return {"effect": eid, "score": score, "member": member, "donor": "-", "others": []}


def host(slots, classes=("ALL",), **more):
    return {"slots": list(slots), "classes": list(classes), **more}


def weapon(skill="1H Slashing", dmg=10, delay=20):
    return {"skill": skill, "dmg": dmg, "delay": delay}


def place(options, kit, hosts, effects, tier=4, classes=CLASSES, role="tank", shares=None, setup="dw"):
    return plan.plan_kit(options, kit, hosts, context(effects, shares, classes), classes, role, tier, setup)


def rows(result):
    return {(r["k"], r["e"]): (r["p"], r["h"]) for r in result["rows"]}


def noroom(result):
    return {(r["k"], r["e"]): r["w"] for r in result["noroom"]}


# ---- like item, classes, tier -------------------------------------------------------------------------------------------------


def test_an_effect_is_placed_on_a_like_slot_host_that_a_class_of_the_trio_can_use_with_the_donor():
    e = effect("e1", "focus", [donor("d1", ["CHEST"], ["PAL", "CLR"])])
    hosts = {"head": host(["HEAD"]), "chest": host(["CHEST"], ["PAL", "WAR"])}
    result = place({"focus": [option("e1")]}, [("HEAD", "head"), ("CHEST", "chest")], hosts, [e])
    assert rows(result) == {("focus", "e1"): ("CHEST", "chest")}
    assert result["rows"][0]["d"] == "d1" and result["rows"][0]["c"] == ["PAL"]  # the host's classes narrow to the overlap
    assert result["noroom"] == []


def test_no_host_with_a_class_in_common_is_no_room_for_class():
    e = effect("e1", "focus", [donor("d1", ["CHEST"], ["PAL"])])
    result = place({"focus": [option("e1")]}, [("CHEST", "chest")], {"chest": host(["CHEST"], ["MNK"])}, [e])
    assert noroom(result) == {("focus", "e1"): "class"} and result["rows"] == []


def test_no_like_item_in_the_kit_is_no_room_for_slot():
    e = effect("e1", "focus", [donor("d1", ["CHEST"])])
    result = place({"focus": [option("e1")]}, [("HEAD", "head")], {"head": host(["HEAD"])}, [e])
    assert noroom(result) == {("focus", "e1"): "slot"}


def test_a_class_outside_the_trio_does_not_count_for_the_overlap():
    e = effect("e1", "focus", [donor("d1", ["CHEST"], ["WIZ"])])
    result = place({"focus": [option("e1")]}, [("CHEST", "chest")], {"chest": host(["CHEST"], ["WIZ"])}, [e])
    assert noroom(result) == {("focus", "e1"): "donor"}  # (no copy of the effect the trio can wear: not a matter of slots)
    assert result["rows"] == []


def test_the_fit_rules_in_the_order_they_are_checked():
    d = donor("d", ["CHEST"], ["PAL", "CLR"])
    assert plan._fit(d, host(["CHEST"], ["PAL"]), CLASSES, "CHEST") == (None, ["PAL"])
    assert plan._fit(d, host(["CHEST"], ["ALL"]), CLASSES, "ANY1") == (None, ["PAL"])  # (the trio's classes that the donor allows; where the host is worn does not matter)
    assert plan._fit(d, host(["CHEST"], ["MNK"]), CLASSES, "CHEST") == ("class", [])
    assert plan._fit(d, host(["HEAD"], ["PAL"]), CLASSES, "HEAD") == ("slot", [])
    assert plan._fit(donor("t", ["PRIMARY"], two_hand=True), host(["SECONDARY"]), CLASSES, "SECONDARY") == ("primary", [])  # (the primary rule is checked before the slot)


def test_a_two_hand_or_primary_only_donor_needs_the_host_in_the_primary_hand_itself():
    sword = host(["PRIMARY", "SECONDARY"])  # an item that could go in either hand
    for d in (donor("t", ["PRIMARY"], two_hand=True), donor("p", ["PRIMARY"])):
        assert plan._fit(d, sword, CLASSES, "PRIMARY") == (None, ["PAL", "MNK", "BER"])
        assert plan._fit(d, sword, CLASSES, "SECONDARY") == ("primary", [])
        assert plan._fit(d, sword, CLASSES, "ANY1") == ("primary", [])
    both = donor("w", ["PRIMARY", "SECONDARY"])  # a one-hander's effect is not primary-only: any hand and any Any place will do
    assert plan._fit(both, sword, CLASSES, "ANY1") == (None, ["PAL", "MNK", "BER"])


@pytest.mark.parametrize(("kind", "opens"), [("focus", 1), ("click", 2), ("worn", 3), ("proc", 4)])
def test_the_host_must_have_reached_the_tier_the_socket_opens_at(kind, opens):
    slot = "PRIMARY" if kind == "proc" else "CHEST"  # (a proc sits on a weapon in a hand that swings)
    e = effect("e1", kind, [donor("d1", [slot])])
    hosts = {"chest": host([slot], weapon=weapon())}
    below = place({kind: [option("e1")]}, [(slot, "chest")], hosts, [e], tier=opens - 1)
    assert noroom(below) == {(kind, "e1"): "tier"} and below["rows"] == []
    at = place({kind: [option("e1")]}, [(slot, "chest")], hosts, [e], tier=opens)
    assert rows(at) == {(kind, "e1"): (slot, "chest")}


def test_a_donor_that_arrives_below_the_socket_tier_has_to_be_upgraded():
    quest = effect("q", "click", [donor("dq", ["BACK"], arrival=0)])
    drop = effect("d", "click", [donor("dd", ["BACK"], arrival=4)])
    result = place(
        {"click": [option("q", 2.0), option("d", 1.0)]}, [("BACK", "back1"), ("ANY1", "back2")], {"back1": host(["BACK"]), "back2": host(["BACK"])}, [quest, drop]
    )
    assert {r["e"]: r["u"] for r in result["rows"]} == {"q": 1, "d": 0}


# ---- a 2H or primary-only donor needs a primary host -------------------------------------------------------------------------------


def test_a_two_hand_donor_gets_a_primary_host():
    e = effect("bash", "worn", [donor("2h", ["PRIMARY"], two_hand=True)], category="melee_skill")
    hosts = {"shield": host(["SECONDARY"]), "sword": host(["PRIMARY", "SECONDARY"]), "chest": host(["CHEST"])}
    result = place({"worn": [option("bash")]}, [("SECONDARY", "shield"), ("PRIMARY", "sword"), ("CHEST", "chest")], hosts, [e])
    assert rows(result) == {("worn", "bash"): ("PRIMARY", "sword")}


def test_without_a_primary_host_a_two_hand_donor_is_no_room_for_primary():
    e = effect("bash", "worn", [donor("2h", ["PRIMARY"], two_hand=True)], category="melee_skill")
    hosts = {"shield": host(["SECONDARY"]), "chest": host(["CHEST"])}
    result = place({"worn": [option("bash")]}, [("SECONDARY", "shield"), ("CHEST", "chest")], hosts, [e])
    assert noroom(result) == {("worn", "bash"): "primary"}


def test_a_donor_whose_only_slot_is_primary_needs_a_primary_host_even_when_it_is_not_a_two_hander():
    assert plan.needs_primary(donor("p", ["PRIMARY"])) and plan.needs_primary(donor("t", ["PRIMARY", "SECONDARY"], two_hand=True))
    assert not plan.needs_primary(donor("w", ["PRIMARY", "SECONDARY"]))
    e = effect("proc", "proc", [donor("p", ["PRIMARY"])])
    result = place({"proc": [option("proc")]}, [("SECONDARY", "off")], {"off": host(["SECONDARY"])}, [e])
    assert noroom(result) == {("proc", "proc"): "primary"}


# ---- an item in an Any place hosts like any item of its slot type ------------------------------------------------------------------------


def test_an_item_in_an_any_place_hosts_by_its_own_slot_type():
    shield_effect = effect("sh", "click", [donor("aegis", ["BACK", "SECONDARY"])])
    hosts = {"axe": host(["PRIMARY", "SECONDARY"]), "shield": host(["SECONDARY"])}
    # no shield is worn in a SECONDARY place: the weapon in ANY1 is the only item that can carry a SECONDARY-slot effect
    result = place({"click": [option("sh")]}, [("PRIMARY", "shield"), ("ANY1", "axe")], {"axe": hosts["axe"], "shield": host(["CHEST"])}, [shield_effect])
    assert rows(result) == {("click", "sh"): ("ANY1", "axe")}


def test_a_weapon_in_an_any_place_carries_a_second_exaltation_of_a_weapon_slot_effect():
    bash = [effect("b1", "worn", [donor("t1", ["PRIMARY", "SECONDARY"])]), effect("b2", "worn", [donor("t2", ["PRIMARY", "SECONDARY"])])]
    hosts = {"main": host(["PRIMARY", "SECONDARY"]), "spare": host(["PRIMARY", "SECONDARY"])}
    result = place({"worn": [option("b1", 2.0), option("b2", 1.0)]}, [("PRIMARY", "main"), ("ANY2", "spare")], hosts, bash)
    assert sorted(r["p"] for r in result["rows"]) == ["ANY2", "PRIMARY"] and result["noroom"] == []


def test_a_primary_only_effect_is_not_placed_on_a_weapon_in_an_any_place_or_the_secondary_hand():
    bash = [effect("b1", "worn", [donor("t1", ["PRIMARY"], two_hand=True)]), effect("b2", "worn", [donor("t2", ["PRIMARY"], two_hand=True)])]
    hosts = {"main": host(["PRIMARY", "SECONDARY"]), "spare": host(["PRIMARY", "SECONDARY"]), "off": host(["PRIMARY", "SECONDARY"])}
    result = place({"worn": [option("b1", 2.0), option("b2", 1.0)]}, [("PRIMARY", "main"), ("SECONDARY", "off"), ("ANY2", "spare")], hosts, bash)
    assert rows(result) == {("worn", "b1"): ("PRIMARY", "main")}
    assert noroom(result) == {("worn", "b2"): "taken"}  # the one primary host is taken; the other two weapons cannot take it
    only_secondary = place({"worn": [option("b1")]}, [("SECONDARY", "off"), ("ANY2", "spare")], hosts, bash)
    assert noroom(only_secondary) == {("worn", "b1"): "primary"}


def test_an_item_worn_in_an_any_place_hosts_a_like_slot_effect_by_its_own_catalog_slots():
    e = effect("e1", "focus", [donor("d1", ["FINGER"])])
    result = place({"focus": [option("e1")]}, [("HEAD", "cap"), ("ANY1", "ring")], {"cap": host(["HEAD"]), "ring": host(["FINGER"])}, [e])
    assert rows(result) == {("focus", "e1"): ("ANY1", "ring")}


def test_a_kit_below_the_socket_tier_says_tier_whatever_else_is_wrong_and_a_donorless_option_says_donor():
    e = effect("e1", "proc", [donor("d1", ["PRIMARY"])])
    elsewhere = place({"proc": [option("e1")]}, [("CHEST", "chest")], {"chest": host(["CHEST"])}, [e], tier=3)
    assert noroom(elsewhere) == {("proc", "e1"): "tier"}  # not "slot": no host would help
    nobody = effect("e2", "click", [donor("d2", ["BACK"], ["WIZ"])])
    assert noroom(place({"click": [option("e2")]}, [("BACK", "b")], {"b": host(["BACK"])}, [nobody])) == {("click", "e2"): "donor"}
    assert noroom(place({"click": [option("e2")]}, [("BACK", "b")], {"b": host(["BACK"])}, [nobody], tier=1)) == {("click", "e2"): "tier"}


# ---- one effect of a kind for each host, the best total ------------------------------------------------------------------------------------


def test_no_host_carries_two_effects_of_one_kind():
    a, b = effect("a", "focus", [donor("da", ["CHEST"])]), effect("b", "focus", [donor("db", ["CHEST"])], focus_kind="improved_damage")
    result = place({"focus": [option("a", 2.0), option("b", 1.0)]}, [("CHEST", "chest")], {"chest": host(["CHEST"])}, [a, b])
    assert rows(result) == {("focus", "a"): ("CHEST", "chest")}  # the better one
    assert noroom(result) == {("focus", "b"): "taken"}


def test_effects_of_different_kinds_share_a_host():
    a, b = effect("a", "focus", [donor("da", ["PRIMARY"])]), effect("b", "proc", [donor("db", ["PRIMARY"])])
    result = place({"focus": [option("a")], "proc": [option("b")]}, [("PRIMARY", "sword")], {"sword": host(["PRIMARY"], weapon=weapon())}, [a, b])
    assert rows(result) == {("focus", "a"): ("PRIMARY", "sword"), ("proc", "b"): ("PRIMARY", "sword")}


def test_the_plan_is_the_placement_of_the_greatest_total_not_a_first_come_first_served_one():
    a = effect("a", "focus", [donor("da", ["CHEST", "HEAD"])])
    b = effect("b", "focus", [donor("db", ["CHEST"])], focus_kind="improved_damage")
    hosts = {"chest": host(["CHEST"]), "head": host(["HEAD"])}
    result = place({"focus": [option("a", 2.0), option("b", 1.0)]}, [("CHEST", "chest"), ("HEAD", "head")], hosts, [a, b])
    assert rows(result) == {("focus", "a"): ("HEAD", "head"), ("focus", "b"): ("CHEST", "chest")}  # a first-come placement would leave b with no room


def test_a_host_that_is_its_own_donor_wins_a_tie():
    e = effect("e1", "focus", [donor("self", ["CHEST"]), donor("other", ["CHEST"])])
    hosts = {"a": host(["CHEST"]), "self": host(["CHEST"])}
    result = place({"focus": [option("e1")]}, [("CHEST", "a"), ("ANY1", "self")], hosts, [e])
    assert rows(result) == {("focus", "e1"): ("ANY1", "self")} and result["rows"][0]["d"] == "self"


def test_rows_come_in_the_order_the_sockets_open_and_the_plan_is_the_same_every_time():
    effects = [effect("p", "proc", [donor("dp", ["PRIMARY"])]), effect("f", "focus", [donor("df", ["CHEST"])]), effect("c", "click", [donor("dc", ["CHEST"])])]
    options = {"proc": [option("p")], "focus": [option("f")], "click": [option("c")]}
    hosts = {"chest": host(["CHEST"]), "sword": host(["PRIMARY"], weapon=weapon())}
    kit = [("CHEST", "chest"), ("PRIMARY", "sword")]
    first = place(options, kit, hosts, effects)
    assert [r["k"] for r in first["rows"]] == ["focus", "click", "proc"]
    assert place(options, kit, hosts, effects) == first


def test_places_without_a_known_item_and_an_empty_kit_make_an_empty_plan():
    e = effect("e1", "focus", [donor("d1", ["CHEST"])])
    assert place({"focus": [option("e1")]}, [("CHEST", "unknown")], {}, [e]) == {"rows": [], "noroom": [{"k": "focus", "e": "e1", "w": "slot"}]}
    assert place({}, [], {}, []) == {"rows": [], "noroom": []}


# ---- a host has to be useful ----------------------------------------------------------------------------------------------------------------------


def test_a_focus_is_not_put_on_an_item_that_only_a_class_that_gains_nothing_can_wear():
    e = effect("e1", "focus", [donor("d1", ["BACK"])])
    hosts = {"monk_cloak": host(["BACK"], ["MNK"]), "pal_cloak": host(["BACK"], ["PAL"])}
    shares = {"PAL": 0.5}  # only the Paladin casts
    only_monk = place({"focus": [option("e1")]}, [("BACK", "monk_cloak")], hosts, [e], shares=shares)
    assert noroom(only_monk) == {("focus", "e1"): "class"}
    both = place({"focus": [option("e1")]}, [("BACK", "monk_cloak"), ("ANY1", "pal_cloak")], hosts, [e], shares=shares)
    assert rows(both) == {("focus", "e1"): ("ANY1", "pal_cloak")}


def test_a_proc_needs_a_melee_class_among_the_classes_that_can_use_the_host():
    e = effect("p", "proc", [donor("dp", ["PRIMARY"])])
    caster_weapon = host(["PRIMARY"], ["CLR"], weapon=weapon())
    melee_weapon = host(["PRIMARY"], ["WAR", "CLR"], weapon=weapon())
    classes = ("CLR", "WAR", "ENC")
    assert noroom(place({"proc": [option("p")]}, [("PRIMARY", "c")], {"c": caster_weapon}, [e], classes=classes)) == {("proc", "p"): "class"}
    assert rows(place({"proc": [option("p")]}, [("PRIMARY", "m")], {"m": melee_weapon}, [e], classes=classes)) == {("proc", "p"): ("PRIMARY", "m")}


def test_a_mana_click_needs_a_class_that_casts():
    e = effect("m", "click", [donor("dm", ["NECK"])], category="mana")
    ctx = context([e], classes=("WAR", "MNK", "BER"))
    ctx.mass.update({"WAR": 0.0, "MNK": 0.0, "BER": 0.0})
    result = plan.plan_kit({"click": [option("m")]}, [("NECK", "n")], {"n": host(["NECK"])}, ctx, ("WAR", "MNK", "BER"), "tank", 4, "dw")
    assert noroom(result) == {("click", "m"): "class"}


# ---- the assignment --------------------------------------------------------------------------------------------------------------------------------


def test_the_assignment_gives_the_greatest_total_weight_and_leaves_out_a_row_with_no_weight():
    assert plan._assign([]) == []
    assert plan._assign([[5, 0], [0, 0]]) == [0, None]
    assert plan._assign([[3, 2], [3, 0]]) == [1, 0]  # the first row takes the second column so that the second row has a place
    assert plan._assign([[4, 3, 0], [0, 0, 0], [2, 9, 0]]) == [0, None, 1]
    assert plan._assign([[1], [2]]) == [None, 0]


def test_every_no_room_reason_is_explained():
    assert set(plan.REASONS) == {"donor", "primary", "slot", "place", "never", "swing", "class", "tier", "taken"}
    assert all(plan.REASONS.values())


# ---- where the host is worn: its slots are those of the item ANDed with those of every exaltation it carries ----------------------------------------------------------------


GEM = ["NECK", "PRIMARY", "SECONDARY"]  # (an item that can be worn at the neck or in either hand)


def test_a_host_worn_at_the_neck_is_not_given_an_effect_whose_donor_cannot_be_worn_there():
    e = effect("e1", "worn", [donor("d1", ["PRIMARY", "SECONDARY"])], category="melee_skill")
    hosts = {"gem": host(GEM)}
    at_neck = place({"worn": [option("e1")]}, [("NECK", "gem")], hosts, [e])
    assert noroom(at_neck) == {("worn", "e1"): "place"} and at_neck["rows"] == []
    for where in ("ANY1", "ANY2", "PRIMARY", "SECONDARY"):  # (an Any place takes whatever slot is left; a hand is a slot the donor has)
        got = place({"worn": [option("e1")]}, [(where, "gem")], hosts, [e])
        assert rows(got) == {("worn", "e1"): (where, "gem")}, where


def test_a_donor_that_has_the_slot_of_the_place_keeps_the_host_in_it():
    e = effect("e1", "focus", [donor("d1", ["NECK", "PRIMARY"])])
    got = place({"focus": [option("e1")]}, [("NECK", "gem")], {"gem": host(GEM)}, [e])
    assert rows(got) == {("focus", "e1"): ("NECK", "gem")}


def test_the_place_rule_is_checked_after_the_slot_and_the_primary_rule_and_before_the_class_rule():
    d = donor("d", ["PRIMARY", "SECONDARY"], ["PAL"])
    assert plan._fit(d, host(GEM, ["PAL"]), CLASSES, "NECK") == ("place", [])
    assert plan._fit(d, host(GEM, ["MNK"]), CLASSES, "NECK") == ("place", [])  # (before the class rule: the item would not stay where it is)
    assert plan._fit(d, host(["HEAD"], ["PAL"]), CLASSES, "HEAD") == ("slot", [])  # (no slot in common is the earlier reason)
    assert plan._fit(donor("t", ["PRIMARY"], two_hand=True), host(GEM), CLASSES, "NECK") == ("primary", [])
    assert plan._fit(d, host(GEM, ["PAL"]), CLASSES, "PRIMARY") == (None, ["PAL"])
    assert plan._fit(d, host(GEM, ["MNK"]), CLASSES, "PRIMARY") == ("class", [])


def test_a_place_of_two_is_the_slot_of_its_pair_and_the_two_any_places_are_no_slot():
    ear = host(["EAR", "FINGER"])
    for name, slot in (("EAR1", "EAR"), ("EAR2", "EAR"), ("WRIST1", "WRIST"), ("WRIST2", "WRIST"), ("FINGER1", "FINGER"), ("FINGER2", "FINGER"), ("HEAD", "HEAD"), ("PRIMARY", "PRIMARY")):
        assert plan.PLACE_SLOT[name] == slot
    assert plan.PLACE_SLOT["ANY1"] == plan.PLACE_SLOT["ANY2"] == "ANY" and len(plan.PLACE_SLOT) == 22
    assert plan._fit(donor("d", ["EAR", "FINGER"]), ear, CLASSES, "EAR2") == (None, ["PAL", "MNK", "BER"])
    assert plan._fit(donor("d", ["FINGER"]), ear, CLASSES, "EAR2") == ("place", [])
    assert plan._fit(donor("d", ["EAR"]), ear, CLASSES, "FINGER1") == ("place", [])
    assert plan._fit(donor("d", ["FINGER"]), ear, CLASSES, "ANY2") == (None, ["PAL", "MNK", "BER"])
    assert plan._fit(donor("d", ["FINGER"]), ear, CLASSES, "FINGER2") == (None, ["PAL", "MNK", "BER"])


def test_a_host_must_also_have_the_slot_of_its_place_and_an_unknown_place_is_refused():
    assert plan._fit(donor("d", ["NECK", "HEAD"]), host(["HEAD"]), CLASSES, "NECK") == ("place", [])  # (the item is not worn where its own slots allow)
    e = effect("e1", "focus", [donor("d1", ["CHEST"])])
    with pytest.raises(ValueError, match="BELT"):
        place({"focus": [option("e1")]}, [("BELT", "x")], {"x": host(["CHEST"])}, [e])


def test_an_effect_goes_to_the_item_in_a_place_that_fits_and_the_one_at_the_neck_is_left_out():
    e = effect("e1", "focus", [donor("d1", ["PRIMARY", "SECONDARY"])])
    hosts = {"gem": host(GEM), "axe": host(["PRIMARY", "SECONDARY"])}
    got = place({"focus": [option("e1")]}, [("NECK", "gem"), ("PRIMARY", "axe")], hosts, [e])
    assert rows(got) == {("focus", "e1"): ("PRIMARY", "axe")}
    assert noroom(place({"focus": [option("e1")]}, [("NECK", "gem")], hosts, [e])) == {("focus", "e1"): "place"}


# ---- an item that cannot be upgraded is neither a host nor a donor ----------------------------------------------------------------------------------------------------------


def test_a_kit_that_wears_an_item_that_cannot_be_upgraded_is_below_the_socket_until_its_tier_and_names_the_rule_from_it_at_every_tier_of_the_kit():
    """The answer the browser's plan gives for the same kit (tests-js/exalt-plan.test.mjs holds the same table): a kit below the tier a socket opens at has no room for any effect of the kind, whatever it wears,
    and from that tier on an item that cannot be upgraded is said to be one. The tiers the sockets open at: a focus 1, a click 2, a worn effect 3, a proc 4."""
    hosts = {"chest": host(["CHEST"], tier_rule="never")}
    for kind, needs in (("focus", 1), ("click", 2), ("worn", 3), ("proc", 4)):
        e = effect("e1", kind, [donor("d1", ["CHEST"])])
        for tier in range(0, 5):
            got = noroom(place({kind: [option("e1")]}, [("CHEST", "chest")], hosts, [e], tier=tier))
            assert got == {(kind, "e1"): "tier" if tier < needs else "never"}, (kind, tier)


def test_an_item_that_cannot_be_upgraded_is_no_host():
    e = effect("e1", "focus", [donor("d1", ["CHEST"])])
    frozen_chest = host(["CHEST"], tier_rule="never")
    assert plan._fit(donor("d", ["CHEST"]), frozen_chest, CLASSES, "CHEST") == ("never", [])
    assert noroom(place({"focus": [option("e1")]}, [("CHEST", "chest")], {"chest": frozen_chest}, [e])) == {("focus", "e1"): "never"}
    both = place({"focus": [option("e1")]}, [("CHEST", "chest"), ("ANY1", "plain")], {"chest": frozen_chest, "plain": host(["CHEST"], tier_rule="drop")}, [e])
    assert rows(both) == {("focus", "e1"): ("ANY1", "plain")}
    for rule in ("drop", "fixed0", "spell", None):
        assert rows(place({"focus": [option("e1")]}, [("CHEST", "chest")], {"chest": host(["CHEST"], tier_rule=rule)}, [e])) == {("focus", "e1"): ("CHEST", "chest")}


def test_an_item_that_cannot_be_upgraded_gives_up_no_effect():
    only = effect("e1", "focus", [dict(donor("d1", ["CHEST"]), tier_rule="never")])
    assert noroom(place({"focus": [option("e1")]}, [("CHEST", "chest")], {"chest": host(["CHEST"])}, [only])) == {("focus", "e1"): "donor"}
    own = effect("e2", "focus", [dict(donor("self", ["CHEST"]), tier_rule="never")])
    assert noroom(place({"focus": [option("e2")]}, [("CHEST", "self")], {"self": host(["CHEST"])}, [own])) == {("focus", "e2"): "donor"}  # (not even onto itself)
    two = effect("e3", "focus", [dict(donor("a", ["CHEST"], access=1), tier_rule="never"), donor("b", ["CHEST"], access=3)])
    got = place({"focus": [option("e3")]}, [("CHEST", "chest")], {"chest": host(["CHEST"])}, [two])
    assert got["rows"][0]["d"] == "b"  # (the easier copy cannot be moved; the other one is the donor)


# ---- a proc counts where the kit evaluator counts a weapon proc ----------------------------------------------------------------------------------------------------------------


PROC = effect("p", "proc", [donor("dp", ["PRIMARY", "SECONDARY"])])


def proc_plan(kit, hosts, setup="dw", classes=CLASSES, tier=4):
    return place({"proc": [option("p")]}, kit, hosts, [PROC], tier=tier, classes=classes, setup=setup)


def test_a_proc_is_not_placed_on_a_shield_a_weapon_in_an_any_place_or_an_item_at_the_neck_but_on_the_main_hand_weapon():
    shield = host(["SECONDARY", "CHEST"])  # (an item that is no weapon has none of the record of one)
    blade = host(["PRIMARY", "SECONDARY"], weapon=weapon())
    gem = host(GEM)  # (the Pulsating Gem: no weapon record)
    for setup in ("1h-shield", "2h", "dw"):
        assert noroom(proc_plan([("ANY1", "shield")], {"shield": shield}, setup)) == {("proc", "p"): "swing"}
        assert noroom(proc_plan([("ANY2", "blade")], {"blade": blade}, setup)) == {("proc", "p"): "swing"}  # (a weapon in an Any place scores no index and carries no proc)
        assert noroom(proc_plan([("NECK", "gem")], {"gem": gem}, setup)) == {("proc", "p"): "place"}  # (the neck is no place of the donor; and the gem is no weapon)
        assert noroom(proc_plan([("PRIMARY", "gem")], {"gem": gem}, setup)) == {("proc", "p"): "swing"}
        assert noroom(proc_plan([("SECONDARY", "shield")], {"shield": shield}, setup)) == {("proc", "p"): "swing"}  # (a shield is no weapon, in the off hand too)
    assert rows(proc_plan([("PRIMARY", "blade")], {"blade": blade}, "1h-shield")) == {("proc", "p"): ("PRIMARY", "blade")}
    together = proc_plan([("ANY1", "shield"), ("ANY2", "blade"), ("NECK", "gem"), ("PRIMARY", "blade")], {"shield": shield, "blade": blade, "gem": gem}, "dw")
    assert rows(together) == {("proc", "p"): ("PRIMARY", "blade")} and together["noroom"] == []


@pytest.mark.parametrize("setup", [None, "stick", "ranged"])
def test_no_hand_swings_under_the_stick_the_bow_or_no_setup(setup):
    blade = host(["PRIMARY", "SECONDARY"], weapon=weapon())
    assert noroom(proc_plan([("PRIMARY", "blade")], {"blade": blade}, setup)) == {("proc", "p"): "swing"}


def test_the_off_hand_swings_only_in_dual_wield_a_two_hander_only_in_the_main_hand_under_the_two_hand_setup():
    one = host(["PRIMARY", "SECONDARY"], weapon=weapon())
    two = host(["PRIMARY"], weapon=weapon("2H Slashing", 30, 40))
    assert rows(proc_plan([("SECONDARY", "one")], {"one": one}, "dw")) == {("proc", "p"): ("SECONDARY", "one")}
    assert noroom(proc_plan([("SECONDARY", "one")], {"one": one}, "1h-shield")) == {("proc", "p"): "swing"}
    assert noroom(proc_plan([("SECONDARY", "one")], {"one": one}, "2h")) == {("proc", "p"): "swing"}
    assert noroom(proc_plan([("PRIMARY", "one")], {"one": one}, "2h")) == {("proc", "p"): "swing"}  # (the two-hand setup takes a two-hander only)
    assert noroom(proc_plan([("PRIMARY", "two")], {"two": two}, "dw")) == {("proc", "p"): "swing"}
    assert noroom(proc_plan([("PRIMARY", "two")], {"two": two}, "1h-shield")) == {("proc", "p"): "swing"}
    assert rows(proc_plan([("PRIMARY", "two")], {"two": two}, "2h")) == {("proc", "p"): ("PRIMARY", "two")}


def test_a_bow_a_thrown_weapon_and_a_weapon_with_no_damage_or_delay_swing_nowhere():
    for odd in (weapon("Archery"), weapon("Throwing"), weapon("Throwingv2"), weapon(dmg=0), weapon(delay=0)):
        blade = host(["PRIMARY", "SECONDARY"], weapon=odd)
        for setup in ("1h-shield", "2h", "dw", "ranged"):
            assert noroom(proc_plan([("PRIMARY", "blade")], {"blade": blade}, setup)) == {("proc", "p"): "swing"}, (odd, setup)


def test_only_a_proc_has_to_swing_a_focus_a_click_and_a_worn_effect_may_sit_on_any_item():
    shield = host(["SECONDARY"])
    for kind in ("focus", "click", "worn"):
        e = effect("e1", kind, [donor("d1", ["SECONDARY"])])
        got = place({kind: [option("e1")]}, [("ANY1", "shield")], {"shield": shield}, [e], setup="stick")
        assert rows(got) == {(kind, "e1"): ("ANY1", "shield")}


def test_the_setup_must_be_one_the_evaluator_knows_and_must_be_given():
    with pytest.raises(ValueError, match="setup"):
        proc_plan([("PRIMARY", "b")], {"b": host(["PRIMARY"], weapon=weapon())}, "bow")
    with pytest.raises(TypeError):
        plan.plan_kit({}, [], {}, context([]), CLASSES, "tank", 4)  # (no setup: the plan does not guess it from the hands)


@pytest.mark.parametrize("setup", [None, "1h-shield", "2h", "dw", "stick", "ranged"])
@pytest.mark.parametrize("skill", ["1H Slashing", "2H Blunt", "Two Hand Slashing", "Archery", "Throwingv1", "Hand to Hand", None])
@pytest.mark.parametrize("where", ["PRIMARY", "SECONDARY", "RANGE", "ANY1", "NECK"])
def test_a_host_swings_exactly_where_the_evaluator_scores_a_weapon_index_in_a_hand(skill, where, setup):
    """The rule of :func:`trioforge.effects.plan.swings` is that of the evaluator: a hand swings (and carries a proc) when ``weapon_index`` is not zero in it, and the places that are no hand never do."""
    from trioforge.model import formulas
    from trioforge.model.items import WeaponVec, _two_handed

    raw = weapon(skill)
    vec = WeaponVec(skill, raw["dmg"], raw["delay"], None, _two_handed(skill))
    expected = where in ("PRIMARY", "SECONDARY") and formulas.weapon_index(vec, where, setup, 0, 1, level=J.level) != 0
    assert plan.swings(host(["PRIMARY", "SECONDARY"], weapon=raw), where, setup) is expected
    assert plan.swings(host(["PRIMARY", "SECONDARY"]), where, setup) is False  # (an item with no weapon record swings nowhere)


# ---- a host that cannot be upgraded ----------------------------------------------------------------------------------------------------------------


def test_an_item_that_cannot_be_upgraded_is_no_host_of_an_exaltation_for_it_stays_at_plus_zero_whatever_the_tier_of_the_kit_is():
    e = effect("f", "focus", [donor("d1", ["NECK", "EAR"])])
    stuck = {**host(["NECK"]), "tier_rule": "never"}
    assert rows(place({"focus": [option("f")]}, [("NECK", "n")], {"n": host(["NECK"])}, [e], tier=11)) == {("focus", "f"): ("NECK", "n")}  # (an item that can be upgraded is a host)
    alone = place({"focus": [option("f")]}, [("NECK", "n")], {"n": stuck}, [e], tier=11)
    assert rows(alone) == {} and noroom(alone) == {("focus", "f"): "never"}  # (the one place of the kit has an item that cannot take it: no place, and the plan names the rule the item breaks)
    both = place({"focus": [option("f")]}, [("NECK", "n"), ("EAR1", "m")], {"n": stuck, "m": host(["EAR"])}, [e], tier=11)
    assert rows(both) == {("focus", "f"): ("EAR1", "m")}  # (the exaltation goes to the host that can be upgraded)


def test_the_plan_and_the_model_read_the_same_rule_of_the_real_items_of_the_catalog_that_cannot_be_upgraded():
    """The tier rule ``never`` of the committed catalog is what the model reads (the vector of the item says ``no_upgrade`` at any tier, with the numbers of +0) and what the plan reads of a host: the three real items of the
    catalog that cannot be upgraded are no host of an exaltation, at the tier of the kit as at any other, and the same item of the catalog with the rule of an item that can be upgraded is a host."""
    from trioforge import rules as rules_module
    from trioforge.model.items import at_tier

    document = json.loads((Path(__file__).resolve().parents[2] / "derived" / "catalog.json").read_text(encoding="utf-8"))
    never = {item["key"]: item for item in document["items"] if item["tier_rule"] == "never"}
    assert set(never) == {"rlt-thurnible-of-efficacy", "w73757", "w73769", "w73785"}  # (the three the tools' pages say, and the wiki's row of the same ring under its other spelling, Thurible, whose note reads "Cannot add motes to level")
    rules = rules_module.load(Path(__file__).resolve().parents[2] / "rules" / "rules.json")
    real = never["w73785"]  # (the neck item, which a focus of the neck can sit on if it can be upgraded)
    vec = at_tier(real, 11, rules)
    assert vec.no_upgrade and vec.heroic == {} and vec.stats == at_tier(real, 0, rules).stats  # (the model: +0 at +11, and no Amplification)
    e = effect("f", "focus", [donor("d1", ["NECK", "EAR"])])  # (the classes of the host are all in these hosts: the trio of the plan can use it, so the rule is the only reason)
    for tier in (4, 11):
        hosts = {real["key"]: {"classes": ["ALL"], "slots": real["slots"], "name": real["name"], "tier_rule": real["tier_rule"]}}
        alone = place({"focus": [option("f")]}, [("NECK", real["key"])], hosts, [e], tier=tier)
        assert rows(alone) == {} and noroom(alone) == {("focus", "f"): "never"}, tier  # (the plan reads the rule: no host, whatever the tier of the kit is)
    ordinary = {real["key"]: {"classes": ["ALL"], "slots": real["slots"], "name": real["name"], "tier_rule": "drop"}}
    assert rows(place({"focus": [option("f")]}, [("NECK", real["key"])], ordinary, [e], tier=4)) == {("focus", "f"): ("NECK", real["key"])}



# ---- the proc that a hand is given is the proc that the kit's value counts for it ---------------------------------------------------------------------------


def test_the_plan_gives_a_swinging_hand_the_proc_that_the_kit_value_counts_for_it_among_procs_of_one_score():
    """A proc worth a full proc or more has the score 1, so the ties went to the effect that has the smaller id: with one swinging hand the plan showed Blaze (420.375) and the evaluator counted a proc worth
    up to twice as much. Real catalog, real rules and the real spell text: the proc that the plan puts on the main hand of a Warrior-Ranger-Rogue Tank kit is the proc that the evaluator's table
    counts for that hand, at every tier from the socket's and in both roles that swing, and no proc that fits the hand is worth more than the one it is given."""
    from fractions import Fraction

    from solver_helpers import make_item

    from trioforge.effects import fixtures as effect_fixtures
    from trioforge.effects.layer import layer as layer_options
    from trioforge.effects.score import proc_table
    from trioforge.effects.value import effect_value

    repo = Path(__file__).resolve().parents[2]
    document = json.loads((repo / "derived" / "catalog.json").read_text(encoding="utf-8"))
    built = effect_fixtures.built_from_root(document, repo, "test")
    classes = ["WAR", "RNG", "ROG"]
    by_name = {item["name"]: item for item in document["items"] if item["evidence"]["level"] == "wiki"}
    main = by_name["Ragebringer"]
    table = proc_table([e for e in built.effects], built.ctx, built.ctx.book, built.j, classes)
    assert table is not None
    for role, setup in (("tank", "1h-shield"), ("melee", "dw")):
        options = layer_options(classes, role, built.ctx)
        for tier in (4, 11):
            placed = plan.plan_kit(options, [("PRIMARY", main["key"])], built.items, built.ctx, classes, role, tier, setup)
            given = [row for row in placed["rows"] if row["k"] == "proc"]
            assert [row["p"] for row in given] == ["PRIMARY"], (role, tier, given)
            value_of = {e["id"]: effect_value(e, built.ctx, built.ctx.book, built.j, classes) for e in built.effects if e["id"] in {o["effect"] for o in options["proc"]}}
            worn = dataclasses.replace(make_item(main["key"], main["slots"], tier=tier), classes=frozenset(main["classes"]))  # (the classes the page lists: make_item reads none as every class)
            counted = table.entries(worn, "PRIMARY")[0]
            assert value_of[given[0]["e"]] == Fraction(counted.value), (role, tier, given[0]["e"], counted.effect)
            fitting = [
                o for o in options["proc"]
                if any(plan._fit(d, built.items[main["key"]], classes, "PRIMARY", "proc", setup)[0] is None for d in next(e for e in built.effects if e["id"] == o["effect"])["items"])  # noqa: SLF001
            ]
            assert all(value_of[o["effect"]] <= value_of[given[0]["e"]] for o in fitting), (role, tier)
