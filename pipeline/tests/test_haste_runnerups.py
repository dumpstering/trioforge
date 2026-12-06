"""The runner-ups of a kit that the rule ``haste.wear_best`` holds to the highest worn haste it can use, on a small pool made by hand.

The runner-ups of a place are the swaps of one item for the kit's, each valued as the kit is (its delta is the change of the value of the kit if only that place were swapped). The check that stops the run is the claim "the kit is the best there is". With the
rule, the kit is the best of the kits that count at least ``min(H*, room)`` of worn haste, so a swap that counts less is not a better kit, and one that counts more shows that the kit is below the highest worn haste a legal kit counts. Every case here says its
pool, its kit and its answer as literals, with the arithmetic in a comment. The values use the weights HP 1 and HASTE 3 (the value of a kit is the HP of its items plus 3 for each percent of worn haste it counts), the cap 85 and no buffs unless a case says
another, so a belt of 51 haste and 0 HP is worth 153 and a belt of 0 haste and 200 HP is worth 200.
"""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import pytest

import haste_bar_helpers as hb
from solver_helpers import make_buff, make_buffset, make_item
from trioforge.model.items import SLOT_INSTANCES
from trioforge.precompute import grid

WAIST, BACK = SLOT_INSTANCES.index("WAIST"), SLOT_INSTANCES.index("BACK")
ANY1, ANY2 = (index for index, place in enumerate(SLOT_INSTANCES) if place == "ANY")
TIER, SETUP, RACE = 4, "stick", "HUM"
TRIO = ("WAR", "CLR", "ENC")


def belt(key, haste, hp, **more):
    return make_item(key, {"WAIST"}, haste=haste, stats={"HP": hp}, **more)


STAT_CLOAK = make_item("StatCloak", {"BACK"}, stats={"HP": 100})
# the two ANY places of a kit hold an item each (two fillers of 1000 HP that nothing else in a pool comes near, so that no swap of the cases fills them better and every swap into them is worth about -1000)
FILLERS = [make_item("FillA", {"ANY"}, stats={"HP": 1000}), make_item("FillB", {"ANY"}, stats={"HP": 1000})]


def world(candidates, *, held=True, role="melee", always=(), any_rule="explicit"):
    """A context made by hand with the few things ``runnerup_chunk`` asks of one: the options, the profile of the build (its role and its evaluator's profile), the pool of the swaps, the items by key, the buff set and the trio."""
    options = dataclasses.replace(hb.ON if held else hb.OFF, any_rule=any_rule)
    buffset = make_buffset(always=[make_buff(900 + n, haste=h) for n, h in enumerate(always)])
    prof = hb.profile(buff_totals={"HASTE": max(always, default=0)})
    candidates = [*candidates, *FILLERS]
    items = {item.key: item for item in candidates}
    return SimpleNamespace(
        options=options, trio=TRIO, config=SimpleNamespace(default_evidence="wiki"), buffsets={"own": buffset}, vecs=lambda tier: items, candidates=lambda evidence, tier: list(candidates),
        profile=lambda race, build, buffs, evidence: SimpleNamespace(role=build, eval_profile=prof),
    ), role


def kit_of(waist, back="StatCloak"):
    kit = [None] * len(SLOT_INSTANCES)
    kit[WAIST], kit[BACK], kit[ANY1], kit[ANY2] = waist, back, "FillA", "FillB"
    return tuple(kit)


def ask(items, waist, *, held=True, role="melee", always=(), back="StatCloak", any_rule="explicit"):
    ctx, role = world(items, held=held, role=role, always=always, any_rule=any_rule)
    return grid.runnerup_chunk(ctx, role, TIER, [grid.RunnerupInput(RACE, SETUP, kit_of(waist, back), (), 0)])


def waist_list(doc):
    return doc["views"][0]["places"][WAIST]


# ---- a kit the rule did not change has the lists it had with the rule off ----------------------------------------------------------------------------------------------


def pool_of_an_unchanged_kit():
    # WAIST: PegBelt (51, HP 40): 40 + 3 x 51 = 193. BeltB (46, HP 50): 50 + 138 = 188. BeltD (41, HP 20): 20 + 123 = 143. BeltC (0, HP 100): 100.
    # The kit wears PegBelt: it is the best kit with the rule off (193 is the most), so the rule changes nothing and H* = 51 is what the kit counts.
    # Deltas of the swaps of the waist: BeltB 188 - 193 = -5, BeltD 143 - 193 = -50, BeltC 100 - 193 = -93. Each counts less worn haste than the kit (46, 41 and 0 against 51).
    return [belt("PegBelt", 51, 40), belt("BeltB", 46, 50), belt("BeltD", 41, 20), belt("BeltC", 0, 100), STAT_CLOAK]


def test_a_held_kit_that_the_rule_did_not_change_lists_the_swaps_that_count_less_haste_as_it_did_with_the_rule_off():
    items = pool_of_an_unchanged_kit()
    held, free = ask(items, "PegBelt"), ask(items, "PegBelt", held=False)
    assert waist_list(held) == [["BeltB", -5.0], ["BeltD", -50.0], ["BeltC", -93.0]]
    assert held["violations"] == [] and held["views"] == free["views"] and free["violations"] == []  # the same lists, place for place, entry for entry


def test_a_swap_that_counts_less_haste_and_is_worth_exactly_as_much_as_the_kit_is_listed_with_a_delta_of_zero():
    # The boundary is "no more than the kit": PegBelt (51, HP 0): 153. EvenBelt (41, HP 30): 30 + 3 x 41 = 153, a delta of exactly 0 (counts 41 < 51). It is listed, with the rule on as with it off. UpBelt (41, HP 31): 154 is worth more than the kit
    # with less haste: the kit the rule rules out, not listed and no violation.
    items = [belt("PegBelt", 51, 0), belt("EvenBelt", 41, 30), STAT_CLOAK]
    held, free = ask(items, "PegBelt"), ask(items, "PegBelt", held=False)
    assert waist_list(held) == [["EvenBelt", 0.0]] == waist_list(free) and held["violations"] == []
    more = ask([*items, belt("UpBelt", 41, 31)], "PegBelt")
    assert waist_list(more) == [["EvenBelt", 0.0]] and more["violations"] == []


# ---- a kit the rule changed: the swap back is not listed and is no violation ---------------------------------------------------------------------------------------------


def pool_of_a_changed_kit():
    # WAIST: PegBelt (51, HP 0): 153. StatBelt (0, HP 200): 200. LowBelt (46, HP 10): 10 + 138 = 148.
    # The kit of the rule off wears StatBelt (200); the rule needs 51, so the kit is PegBelt (153), the only kit that counts 51.
    # Swaps from the kit PegBelt: StatBelt 200 - 153 = +47 (counts 0 < 51: the kit the rule rules out); LowBelt 148 - 153 = -5 (counts 46 < 51, worth less: a runner-up).
    return [belt("PegBelt", 51, 0), belt("StatBelt", 0, 200), belt("LowBelt", 46, 10), STAT_CLOAK]


def test_the_swap_that_beats_the_kit_with_less_haste_is_not_listed_and_is_no_violation_and_the_one_worth_less_is_listed_with_its_delta():
    held = ask(pool_of_a_changed_kit(), "PegBelt")
    assert held["violations"] == []
    assert waist_list(held) == [["LowBelt", -5.0]]  # StatBelt (+47) is the kit the rule rules out: neither listed nor a violation


def test_the_same_kit_asked_by_a_check_that_does_not_know_the_rule_is_a_violation():
    free = ask(pool_of_a_changed_kit(), "PegBelt", held=False)
    assert len(free["violations"]) == 1 and "the swap of WAIST to StatBelt beats the kit by 47.0" in free["violations"][0]
    assert waist_list(free) == [["StatBelt", 47.0], ["LowBelt", -5.0]]


# ---- a kit made to wear less than the best legal haste -----------------------------------------------------------------------------------------------------------------


def test_a_kit_that_wears_less_haste_than_a_legal_swap_counts_is_a_violation_whatever_the_swap_is_worth():
    # WAIST: MidBelt (46, HP 100): 100 + 138 = 238. PegBelt (51, HP 0): 153. The kit wears MidBelt, which counts 46; PegBelt is a legal kit that counts 51, so no kit of the rule can wear 46.
    # The swap is worth 153 - 238 = -85 (less than the kit), so nothing else is wrong with the kit: the violation is that the highest worn haste a legal kit counts is above the kit's.
    items = [belt("MidBelt", 46, 100), belt("PegBelt", 51, 0), STAT_CLOAK]
    doc = ask(items, "MidBelt")
    assert len(doc["violations"]) == 1
    text = doc["violations"][0]
    assert "WAIST" in text and "PegBelt" in text and "worn haste" in text and "below the highest" in text and "beats the kit" not in text
    assert "51" in text and "46" in text  # the swap counts 51, the kit 46
    # a build that is not held is judged as before: the swap is worth less, so it is a runner-up and there is no violation
    free = ask(items, "MidBelt", held=False)
    assert free["violations"] == [] and waist_list(free) == [["PegBelt", -85.0]]


def test_a_swap_of_an_item_locked_to_a_deity_that_counts_more_haste_is_no_violation():
    # the locked belt counts 60 where the kit counts 51, but a wearer of another deity cannot put it on: it is no legal kit of the kit's wearer, and only a swap anyone can wear says anything about the kit.
    # PegBelt (51, HP 0): 153. GodBelt (60, HP 0, locked): 180, a swap worth +27 that counts 60 > 51: listed with its delta, as a locked swap always is (and badged on the page), and no violation.
    items = [belt("PegBelt", 51, 0), belt("GodBelt", 60, 0, deity={"Rallos Zek"}), STAT_CLOAK]
    doc = ask(items, "PegBelt")
    assert doc["violations"] == [] and waist_list(doc) == [["GodBelt", 27.0]]


def test_a_swap_of_an_item_locked_to_a_deity_worth_more_with_less_haste_is_listed_as_it_was_with_the_rule_off():
    # PegBelt (51, HP 40): 193. GodBelt (0, HP 300, locked): 300, a swap worth +107 that counts 0 < 51. A locked item is badged on the page and never stops a run: the list is the one of the rule off.
    items = [belt("PegBelt", 51, 40), belt("GodBelt", 0, 300, deity={"Rallos Zek"}), STAT_CLOAK]
    held, free = ask(items, "PegBelt"), ask(items, "PegBelt", held=False)
    assert waist_list(held) == [["GodBelt", 107.0]] == waist_list(free)
    assert held["violations"] == [] == free["violations"]


# ---- a swap that counts as much haste as the kit is judged as before ---------------------------------------------------------------------------------------------------


def test_a_swap_that_counts_as_much_worn_haste_as_the_kit_and_beats_it_is_a_violation_as_before():
    # the kit wears PegBelt (51, HP 0): 153. TwinBelt (51, HP 20): 173 counts the same haste and beats the kit by 20: the kit is not the best of the kits that count 51.
    items = [belt("PegBelt", 51, 0), belt("TwinBelt", 51, 20), STAT_CLOAK]
    doc = ask(items, "PegBelt")
    assert len(doc["violations"]) == 1 and "the swap of WAIST to TwinBelt beats the kit by 20.0" in doc["violations"][0]


def test_the_haste_a_swap_counts_is_the_haste_under_the_room_the_spell_leaves():
    # an always-on spell of 75 haste leaves 85 - 75 = 10 of room: the kit wears BeltD (41) and counts 10, and PegBelt (51) counts 10 too, as much as the kit: no violation of the new kind.
    # BeltD: 20 + 3 x 10 = 50. PegBelt: 0 + 30 = 30 (a runner-up, -20). BeltC (0, HP 100): 100 counts 0 < 10 and beats the kit (+50): the kit the rule rules out, neither listed nor a violation.
    items = [belt("BeltD", 41, 20), belt("PegBelt", 51, 0), belt("BeltC", 0, 100), STAT_CLOAK]
    doc = ask(items, "BeltD", always=(75,))
    assert doc["violations"] == [] and waist_list(doc) == [["PegBelt", -20.0]]


def test_a_build_that_is_not_held_is_judged_as_before_with_every_swap_listed_or_a_violation():
    """The options hold the Tank only: the Melee build of this profile is not held, so the swap back to the stat belt (+47) is a violation, as it was."""
    ctx, role = world(pool_of_a_changed_kit())
    ctx.options = dataclasses.replace(hb.ON, wear_best_haste=frozenset({"tank"}))
    other = grid.runnerup_chunk(ctx, "melee", TIER, [grid.RunnerupInput(RACE, SETUP, kit_of("PegBelt"), (), 0)])
    assert len(other["violations"]) == 1 and "the swap of WAIST to StatBelt beats the kit by 47.0" in other["violations"][0]
    assert waist_list(other) == [["StatBelt", 47.0], ["LowBelt", -5.0]]


# ---- the Any places take what the Any rule of the run lets into them -----------------------------------------------------------------------------------------------------------------------


def pool_with_a_waist_belt_that_beats_the_fillers():
    # The kit wears the belt BigBelt (waist only, 5000 HP) in the waist and the fillers (1000 HP each, listed for Any) in the two Any places. A second BigBelt in an Any place would be worth 5000 - 1000 = +4000 over a filler.
    # Under the rule "all" a belt may stand in an Any place (that is the model's rule), so the swap is a kit the solve could have made and beats the kit: a violation. Under the rule "explicit" only an item that lists Any fits an Any place,
    # so the belt is not offered there: no swap, and the lists of the Any places hold only the fillers.
    return [belt("BigBelt", 0, 5000), STAT_CLOAK]


def test_under_the_explicit_any_rule_only_an_item_that_lists_any_is_a_swap_for_an_any_place():
    doc = ask(pool_with_a_waist_belt_that_beats_the_fillers(), "BigBelt", any_rule="explicit")
    assert doc["violations"] == []
    places = doc["views"][0]["places"]
    assert places[ANY1] == [["FillB", 0.0]] and places[ANY2] == [["FillA", 0.0]]  # (the other filler, worth the same: the belt is not offered)


def test_under_the_all_rule_an_item_of_any_place_is_a_swap_for_an_any_place_as_before():
    doc = ask(pool_with_a_waist_belt_that_beats_the_fillers(), "BigBelt", any_rule="all")
    assert len(doc["violations"]) == 2 and all("to BigBelt beats the kit by 4000.0" in text for text in doc["violations"])  # (one for each Any place)
    assert doc["views"][0]["places"][ANY1] == [["BigBelt", 4000.0], ["FillB", 0.0], ["StatCloak", -900.0]]
