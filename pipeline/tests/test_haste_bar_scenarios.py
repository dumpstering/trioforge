"""Situations of the rule ``haste.wear_best``, each a small pool made by hand: the tier that changes the order of two haste items, a hard condition of the request that keeps the best haste item out of every kit, a smaller or another program of one scenario
(each has a bar of its own and a kit), the evidence level that takes the top item out of the pool, and the pruning that keeps the items that wear the bar when haste weighs nothing.

Each case keeps its pool and its answer as literals: H*, the room the spell haste leaves under the cap, the bar, the kit, and its value above the naked character's (HP + 3 x the worn haste counted, unless a case says another weight), with the arithmetic in a comment.
:data:`SITUATIONS` lists every situation the rule is held to, in this file and in ``test_haste_bar.py``, ``test_haste_entry_points.py``, ``test_haste_runnerups.py`` and ``test_haste_upgrade_shown.py``, with the test that holds it (a test checks that each named test exists).
"""

from __future__ import annotations

import dataclasses
import re
from pathlib import Path

import pytest

from haste_bar_helpers import OFF, ON, Build, agree, delta, keys_of, oracle, profile, solve_with
from solver_helpers import make_buff, make_buffset, make_item
from trioforge.model.items import WeaponVec
from trioforge.solver import model as model_module
from trioforge.solver import prune as prune_module
from trioforge.solver.prune import prune, prune_report

#: every situation the rule is held to, with the test (or the case function) that holds it
SITUATIONS = {
    "the item with the highest haste does not fit the weapon setup": "test_haste_bar.py::case_highest_haste_does_not_fit_the_setup",
    "a shared place lets only one of two haste items be worn": "test_haste_bar.py::case_shared_place_lets_one_be_worn",
    "Lore lets only one of two haste items be worn (one key at two tiers)": "test_haste_bar.py::case_lore_lets_one_be_worn",
    "two items tie at the top": "test_haste_bar.py::case_two_items_tie_at_the_top",
    "a pool with no haste item": "test_haste_bar.py::case_no_haste_item",
    "a pool with no haste item costs no solve": "test_haste_bar.py::test_a_scenario_with_no_haste_item_is_unchanged_and_costs_no_solve",
    "a counted haste spell leaves less room than the haste of the item (H* is what a kit counts)": "test_haste_bar.py::case_a_spell_leaves_less_room_than_the_haste_of_the_item",
    "a Monk in the trio: the flat haste and the higher cap cancel in the room": "test_haste_bar.py::case_a_monk_in_the_trio",
    "the tier changes the order of two haste items": "test_the_order_of_two_haste_items_changes_with_the_tier",
    "weights that pull against haste, and weights of zero": "test_haste_bar.py::case_weights_that_pull_against_haste",
    "a build with no weapon term gets the old answer": "test_haste_bar.py::test_a_build_without_a_weapon_term_gets_the_old_answer_bit_for_bit_with_the_rule_on",
    "a hard condition of the request keeps the best haste item out of every kit": "test_a_required_item_that_blocks_the_best_haste_item_leaves_a_bar_of_the_next",
    "a smaller program after a larger one has a bar of its own": "test_a_smaller_program_after_a_larger_one_has_its_own_bar",
    "a counted spell in a later program leaves room for less and has a bar of its own": "test_a_spell_counted_in_a_later_program_leaves_room_for_less_and_has_its_own_bar",
    "Upgrade works out the bar of the program of each step from the items it may bring": "test_haste_entry_points.py::test_upgrade_from_the_gear_that_holds_the_kit_the_rule_replaced_shows_the_loss_as_a_loss_and_ends_below_where_it_started",
    "the value of a given kit below the bar is valued as it is": "test_haste_entry_points.py::test_a_given_kit_below_the_bar_is_valued_without_complaint",
    "the evidence level decides whether the top item is in the pool": "test_the_evidence_level_decides_whether_the_top_item_is_in_the_pool_and_so_raises_the_bar",
    "pruning keeps the items that wear the bar when haste weighs nothing": "test_pruning_keeps_the_items_that_wear_the_bar_when_haste_weighs_nothing",
    "the Archer is held by its build, with a weight of zero on haste": "test_haste_bar.py::test_the_archer_wears_the_bar_though_haste_weighs_nothing_in_its_template",
    "a spell that fills the cap leaves no room": "test_haste_bar.py::case_a_spell_fills_the_cap",
    "an item whose worn haste is above the cap": "test_haste_bar.py::case_worn_haste_above_the_cap",
    "two tiers of one Lore key in a paired place are worn once": "test_haste_bar.py::case_two_tiers_of_one_lore_key_in_a_paired_place",
    "a Monk whose room binds: a counted spell leaves 15 of the 95": "test_haste_bar.py::case_a_monk_whose_room_binds",
    "two kits of exactly equal value that both meet the bar": "test_haste_bar.py::test_two_kits_of_exactly_equal_value_that_both_meet_the_bar_are_both_right_and_the_canonical_solve_settles_the_tie_by_key",
    "a program with no kit at all (the bow capped at none)": "test_haste_bar.py::test_a_program_with_no_kit_at_all_answers_as_the_rule_off_does_and_raises_nothing",
    "runner-ups: a kit the rule did not change has the lists of the rule off": "test_haste_runnerups.py::test_a_held_kit_that_the_rule_did_not_change_lists_the_swaps_that_count_less_haste_as_it_did_with_the_rule_off",
    "runner-ups: the swap that beats the kit with less haste is neither listed nor a violation": "test_haste_runnerups.py::test_the_swap_that_beats_the_kit_with_less_haste_is_not_listed_and_is_no_violation_and_the_one_worth_less_is_listed_with_its_delta",
    "runner-ups: a swap that counts less haste and is worth exactly as much is listed": "test_haste_runnerups.py::test_a_swap_that_counts_less_haste_and_is_worth_exactly_as_much_as_the_kit_is_listed_with_a_delta_of_zero",
    "runner-ups: a kit below the highest worn haste a legal swap counts is a violation": "test_haste_runnerups.py::test_a_kit_that_wears_less_haste_than_a_legal_swap_counts_is_a_violation_whatever_the_swap_is_worth",
    "runner-ups: a locked swap that counts more haste is listed with its delta": "test_haste_runnerups.py::test_a_swap_of_an_item_locked_to_a_deity_that_counts_more_haste_is_no_violation",
    "Upgrade, a spell that fills the cap: nothing is shown": "test_haste_upgrade_shown.py::test_c1_a_spell_that_fills_the_cap_leaves_no_haste_to_wear_so_the_owned_kit_is_worth_the_best_kit_and_nothing_is_shown",
    "Upgrade, two equal haste items under a spell that fills the cap: nothing is shown": "test_haste_upgrade_shown.py::test_c2_two_equal_haste_items_under_a_spell_that_fills_the_cap_show_no_step",
    "Upgrade, an Archer whose owned ear counts the room a spell leaves: nothing is shown": "test_haste_upgrade_shown.py::test_c3_an_archer_whose_owned_ear_counts_all_the_room_a_spell_leaves_shows_no_step",
    "Upgrade, a spell that leaves room for less than the bar: the step wears what the room leaves": "test_haste_upgrade_shown.py::test_c4_the_step_is_the_cloak_with_a_gain_of_zero_and_the_spell_that_lets_it_meet_the_bar_and_the_question_has_no_kit",
    "Upgrade, a spell that costs value: the best kit that adds nothing is worth 40 less": "test_haste_upgrade_shown.py::test_c5_a_belt_that_wears_the_bar_is_the_step_when_the_best_kit_that_adds_nothing_is_worth_40_less",
    "Upgrade, a belt that ties, loses or beats the kit that adds nothing": "test_haste_upgrade_shown.py::test_c6_the_belt_is_shown_only_when_it_beats_the_best_kit_that_adds_nothing",
    "Upgrade, two belts and a cloak that wear the bar: the first by key": "test_haste_upgrade_shown.py::test_c7_of_two_belts_and_a_cloak_that_wear_the_bar_the_step_is_the_first_by_key",
    "Upgrade, no spell: the belt is a step with a gain of zero": "test_haste_upgrade_shown.py::test_c8_with_no_spell_the_belt_is_the_step_with_a_gain_of_zero_and_then_the_path_ends",
    "Upgrade, a belt that costs value is a loss, and none with the rule off": "test_haste_upgrade_shown.py::test_c9_a_belt_that_costs_value_and_brings_the_haste_is_shown_as_a_loss_and_not_at_all_with_the_rule_off",
    "Upgrade, two exclusive spells that the owned belt cannot use": "test_haste_upgrade_shown.py::test_c10_when_no_spell_lets_the_owned_belt_meet_the_bar_the_cloak_is_the_step_with_a_gain_of_zero",
    "Upgrade, a stopped solve whose incumbent loses value while the kit before meets the bar": "test_haste_upgrade_shown.py::test_c11_a_stopped_solve_whose_incumbent_loses_50_while_the_kit_before_meets_the_bar_is_not_found_in_time_with_the_rule_on_as_with_it_off",
    "Upgrade, a deadline before or inside the question of the step": "test_haste_upgrade_shown.py::test_c12_a_deadline_that_runs_out_before_or_inside_the_question_ends_the_path_with_a_step_not_found_and_raises_nothing",
    "Upgrade, a deadline before or inside the question of the set": "test_haste_upgrade_shown.py::test_c12_the_best_set_is_not_found_in_time_when_the_deadline_runs_out_before_or_inside_the_question",
    "Upgrade, a deadline inside the look for an earlier equal addition": "test_haste_upgrade_shown.py::test_a_deadline_that_runs_out_inside_the_look_for_an_earlier_equal_addition_ends_the_path_without_error_and_keeps_the_step",
    "Upgrade, a set of two additions that gain together": "test_haste_upgrade_shown.py::test_a_set_of_two_additions_that_gain_together_is_shown_with_both_and_their_total_gain",
    "Upgrade, a step that is an upgrade of an owned item and the first of two equal additions": "test_haste_upgrade_shown.py::test_a_step_that_is_an_upgrade_of_an_owned_item_and_the_first_of_two_equal_additions_is_that_upgrade_with_the_look_not_stubbed",
    "Upgrade, the rule off: a gain of exactly zero is no step and no set": "test_haste_upgrade_shown.py::test_with_the_rule_off_a_gain_of_exactly_zero_is_no_step_and_no_set",
    "Upgrade, the real path and sets from the gear of the kit the rule replaced": "test_haste_entry_points.py::test_the_real_path_and_sets_from_the_gear_of_the_kit_the_rule_replaced_are_the_same_items_and_gains_on_both_paths",
}


def belt(key, haste=0, hp=0, **more):
    return make_item(key, {"WAIST"}, haste=haste, stats={"HP": hp}, **more)


def cloak(key, haste=0, hp=0, **more):
    return make_item(key, {"BACK"}, haste=haste, stats={"HP": hp}, **more)


# ---- the tier changes the order of two haste items, and the answer of one tier does not leak to the other -----------------------------------------------


def tier_pools():
    """ItemX (waist) is 40 at +4 and 51 at +10; ItemY (back) is 44 at +4 and 46 at +10; StatBelt (HP 60) and StatCloak (HP 40) have no haste."""
    def pool(x, y):
        return [belt("ItemX", x, 0), cloak("ItemY", y, 0), belt("StatBelt", 0, 60), cloak("StatCloak", 0, 40)]

    return {4: pool(40, 44), 10: pool(51, 46)}


def test_the_order_of_two_haste_items_changes_with_the_tier():
    prof, pools = profile(), tier_pools()
    # +4: H* = 44 (ItemY), room 85, bar 44. StatBelt + ItemY: 60 + 0 + 3 x 44 = 192 beats ItemX + StatCloak: 0 + 40 + 3 x 40 = 160 (which counts only 40: out).
    # +10: H* = 51 (ItemX), bar 51. ItemX + StatCloak: 0 + 40 + 3 x 51 = 193, although StatBelt + ItemY scores 60 + 0 + 3 x 46 = 198 (it counts 46: out): the forced loss is 5.
    expected = {4: (44, ["ItemY", "StatBelt"], 192), 10: (51, ["ItemX", "StatCloak"], 193)}
    for order in ((4, 10), (10, 4), (4, 10, 4), (10, 4, 10)):  # a tier solved after the other, in both directions: no bar is carried
        for tier in order:
            result = solve_with(prof, pools[tier])
            bar, kit, gain = expected[tier]
            assert result.bar == bar and keys_of(result.solution) == kit and delta(prof, result.solution) == gain, (order, tier)
            agree(result, oracle(prof, pools[tier]), f"+{tier}")
    off = solve_with(prof, pools[10], options=OFF)
    assert keys_of(off.solution) == ["ItemY", "StatBelt"] and delta(prof, off.solution) == 198


# ---- a hard condition of the request keeps the best haste item out of every kit -------------------------------------------------------------------------


def test_a_required_item_that_blocks_the_best_haste_item_leaves_a_bar_of_the_next():
    """The request requires a piercer in the main hand (``backstab="main"``): the only piercer is Stiletto, so PegSword (51), which fits the main hand alone, can stand nowhere (the setup is 1H + shield, whose off hand takes a shield).
    H* = 46 (Cloak46), room 85, bar 46, not 51: a bar read off the pool (51) would leave no kit. The kit holds Stiletto, Cloak46 and the shield: HP 0 + 0 + 30 + 3 x 46 = 168. Without the rule it holds the StatCloak: 200 + 30 = 230."""
    rogue = ("ROG", "WAR")  # (a Rogue can wield it, and a class of the trio, the Warrior, can wear it)
    stiletto = make_item("Stiletto", {"PRIMARY"}, weapon=WeaponVec("1H Piercing", 20, 30, None, False), classes=rogue)
    peg_sword = make_item("PegSword", {"PRIMARY"}, haste=51, weapon=WeaponVec("1H Slashing", 25, 30, None, False), classes=("WAR",))
    shield = make_item("Shield", {"SECONDARY"}, stats={"HP": 30}, shield=True)
    items = [stiletto, peg_sword, shield, cloak("Cloak46", 46, 0), cloak("StatCloak", 0, 200)]
    prof = profile()
    options = dataclasses.replace(ON, backstab="main")
    on = solve_with(prof, items, setup="1h-shield", options=options)
    off = solve_with(prof, items, setup="1h-shield", options=dataclasses.replace(OFF, backstab="main"))
    expected = oracle(prof, items, setup="1h-shield", keep=lambda kit: any(item.key == "Stiletto" for item in kit))  # (main-hand piercer: PRIMARY is one of two items, and PegSword is not a piercer)
    assert on.solution.status == "optimal" and on.bar == 46 == expected.hstar
    assert keys_of(on.solution) == ["Cloak46", "Shield", "Stiletto"] and delta(prof, on.solution, None, "1h-shield") == 168
    assert keys_of(off.solution) == ["Shield", "StatCloak", "Stiletto"] and delta(prof, off.solution, None, "1h-shield") == 230
    agree(on, expected, "the requirement")


# ---- a program with fewer places, a program with a spell: each has its own bar -----------------------------------------------------------------------------


def test_a_smaller_program_after_a_larger_one_has_its_own_bar():
    """The whole pool: H* = 51, kit PegBelt + StatCloak: 0 + 100 + 3 x 51 = 253. Then the waist is fixed to StatBelt (the program is the pool without PegBelt, as the visitor's gear is): H* = 46 (Cloak46), room 85, bar 46, kit
    StatBelt + Cloak46: 150 + 0 + 3 x 46 = 288. Nothing of the first solve is carried: the second has a kit, and a bar of its own."""
    prof = profile()
    full = [belt("PegBelt", 51, 0), belt("StatBelt", 0, 150), cloak("Cloak46", 46, 0), cloak("StatCloak", 0, 100)]
    fixed = [item for item in full if item.key != "PegBelt"]
    one = solve_with(prof, full)
    two = solve_with(prof, fixed)
    assert (one.bar, keys_of(one.solution), delta(prof, one.solution)) == (51, ["PegBelt", "StatCloak"], 253)
    assert (two.bar, keys_of(two.solution), delta(prof, two.solution)) == (46, ["Cloak46", "StatBelt"], 288)
    agree(one, oracle(prof, full), "the whole pool")
    agree(two, oracle(prof, fixed), "the waist fixed")
    # the same with the owned-item options of Upgrade: the waist is held to StatBelt by a count of 0 on PegBelt, on the whole pool
    capped = dataclasses.replace(ON, owned_caps={model_module.ident("PegBelt", 0): 0})
    three = solve_with(prof, full, options=capped)
    assert (three.bar, keys_of(three.solution)) == (46, ["Cloak46", "StatBelt"])


def test_a_spell_counted_in_a_later_program_leaves_room_for_less_and_has_its_own_bar():
    """With no spell: H* = 51, bar 51: PegBelt + StatCloak: 0 + 100 + 153 = 253. Then the same pool with a counted haste spell of 80 under the cap of 85 (room 5): PegBelt (51) and SmallCloak (12) both count 5, so H* = 5 (counted), room 5, bar 5.
    The kits that count 5: PegBelt + StatCloak 0 + 100 + 3 x 5 = 115 (the best), StatBelt + SmallCloak 60 + 20 + 15 = 95, PegBelt + SmallCloak 35. StatBelt + SmallCloak (95) is not the best: a kit with the StatCloak is worth 100 there.
    The second program is not held to the 51 of the first (it would have no kit)."""
    pool = [belt("PegBelt", 51, 0), belt("StatBelt", 0, 60), cloak("SmallCloak", 12, 20), cloak("StatCloak", 0, 100)]
    one = solve_with(profile(), pool)
    prof2 = profile(buff_totals={"HASTE": 80})
    buffs = make_buffset(always=[make_buff(900, haste=80)])
    two = solve_with(prof2, pool, buffset=buffs)
    assert (one.bar, keys_of(one.solution), delta(profile(), one.solution)) == (51, ["PegBelt", "StatCloak"], 253)
    assert (two.bar, keys_of(two.solution), delta(prof2, two.solution, buffs)) == (5, ["PegBelt", "StatCloak"], 115)
    agree(two, oracle(prof2, pool, buffset=buffs), "with the spell")
    again = solve_with(profile(), pool)  # (and the first program again after the second: the same)
    assert (again.bar, keys_of(again.solution)) == (51, ["PegBelt", "StatCloak"])


# ---- the evidence level of the pool ------------------------------------------------------------------------------------------------------------------


def test_the_evidence_level_decides_whether_the_top_item_is_in_the_pool_and_so_raises_the_bar():
    """The wiki pool holds PegBelt (51, wiki only); the strict pool leaves it out and holds Cloak46 (46). Wiki: H* = 51, kit PegBelt + StatCloak 0 + 100 + 153 = 253. Strict: H* = 46, kit StatBelt + Cloak46 150 + 0 + 138 = 288."""
    prof = profile()
    wiki = [belt("PegBelt", 51, 0), cloak("Cloak46", 46, 0), belt("StatBelt", 0, 150), cloak("StatCloak", 0, 100)]
    strict = [item for item in wiki if item.key != "PegBelt"]
    a, b = solve_with(prof, wiki), solve_with(prof, strict)
    assert (a.bar, keys_of(a.solution), delta(prof, a.solution)) == (51, ["PegBelt", "StatCloak"], 253)
    assert (b.bar, keys_of(b.solution), delta(prof, b.solution)) == (46, ["Cloak46", "StatBelt"], 288)
    agree(a, oracle(prof, wiki), "wiki")
    agree(b, oracle(prof, strict), "strict")


# ---- pruning -----------------------------------------------------------------------------------------------------------------------------------------


def test_pruning_keeps_the_items_that_wear_the_bar_when_haste_weighs_nothing():
    """PegBelt (51, HP 0) is dominated by PegBelt2 (51, HP 50) and by StatBelt (0, HP 150) when haste is not compared. With the rule on haste is a dimension whatever the weights are: PegBelt2 survives (it is as good as PegBelt and has 50 HP),
    StatBelt does not drop it, and H* is 51 of the pruned pool as of the full one. The kit PegBelt2 + StatCloak: 50 + 100 = 150 (HP weighs 1, haste and damage 0). The oracle enumerates the unpruned pool and agrees."""
    prof = profile(weights={"HP": 1})
    pool = [belt("PegBelt", 51, 0), belt("PegBelt2", 51, 50), belt("StatBelt", 0, 150), cloak("StatCloak", 0, 100)]
    held = Build(prof, "melee")
    off_kept = {item.key for item in prune(pool, held, None, "stick", None, OFF)}
    on_kept = {item.key for item in prune(pool, held, None, "stick", None, ON)}
    assert off_kept == {"StatBelt", "StatCloak"}  # (the haste is not scored: the belts with no HP worth are dropped, the best belt by HP stays)
    assert on_kept == {"PegBelt2", "StatBelt", "StatCloak"} and "HASTE" in prune_report(pool, held, None, "stick", None, ON).compared
    assert "HASTE" not in prune_report(pool, held, None, "stick", None, OFF).compared
    kept = [item for item in pool if item.key in on_kept]
    assert model_module.best_worn_haste(held, kept, "stick", None, ON) == model_module.best_worn_haste(held, pool, "stick", None, ON) == 51
    cut, full = solve_with(prof, kept), solve_with(prof, pool)
    assert keys_of(cut.solution) == keys_of(full.solution) == ["PegBelt2", "StatCloak"] and delta(prof, full.solution) == 150
    agree(full, oracle(prof, pool), "unpruned")
    # a pruning that ignores haste (the test hook) drops the belt that wears the bar and the answer is not the full pool's
    saved = prune_module._MUTATION
    prune_module._MUTATION = "ignore_haste"
    try:
        broken = [item for item in pool if item.key in {i.key for i in prune(pool, held, None, "stick", None, ON)}]
    finally:
        prune_module._MUTATION = saved
    lost = solve_with(prof, broken)
    assert lost.bar == 0 and keys_of(lost.solution) != keys_of(full.solution)  # (what the HASTE dimension is for: without it the pool has no haste item and no bar)


def test_every_situation_is_held_by_a_test_that_exists():
    """Each situation names the test (or the case function) that holds it, in this file or in the file it names; the name is a function of that file."""
    here = Path(__file__).parent
    assert len(SITUATIONS) == 48
    for situation, holder in SITUATIONS.items():
        file, _, name = holder.rpartition("::")
        text = (here / (file or Path(__file__).name)).read_text(encoding="utf-8")
        assert re.search(rf"^def {re.escape(name)}\(", text, re.M), (situation, holder)
