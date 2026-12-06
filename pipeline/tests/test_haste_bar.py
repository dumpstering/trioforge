"""The bar of the rule ``haste.wear_best`` in the solver: the kit of a build that swings a weapon counts at least ``min(H*, room)`` of worn haste, ``H*`` being the highest that any feasible kit of the same program counts.

Every case is made by hand: its pool, its weights, its hard conditions, and the answer it must have as literals (the highest worn haste H*, the room the spell haste leaves under the cap, the bar ``min(H*, room)``, the kit, and the value of the
kit above the naked character's) with the arithmetic in a comment. The values use the weights HP 1 and HASTE 3 unless a case says another: the value of a kit is the HP of its items plus 3 for each percent of worn haste it counts (the haste of a
spell it takes is in the naked character's value as well, so it cancels in the difference). Each case is then held to the oracle of ``haste_bar_helpers``: an enumeration of every kit of the unpruned pool that has no line of the builder in it
(its own few lines for the haste a kit counts, the room and the bar), whose best value among the kits that meet the bar is the solver's, kit for kit where the optimum is unique. The rule is on for the Melee build in these cases (the profile of the
solve says which build it is) and the same solve with the rule off is shown to differ where the case says so.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from fractions import Fraction as F
from typing import Any

import pytest

import haste_bar_helpers as hb
from haste_bar_helpers import OFF, ON, Build, agree, delta, keys_of, oracle, profile, solve_with, worn
from solver_helpers import make_buff, make_buffset, make_item
from trioforge.model.items import WeaponVec
from trioforge.solver import model as model_module
from trioforge.solver.model import BuildOptions, build_milp, ident
from trioforge.solver.solve import solve


def belt(key, haste=0, hp=0, **more):
    return make_item(key, {"WAIST"}, haste=haste, stats={"HP": hp}, **more)


def cloak(key, haste=0, hp=0, **more):
    return make_item(key, {"BACK"}, haste=haste, stats={"HP": hp}, **more)


@dataclass
class Case:
    """One case by hand: the pool and the conditions, then the answer as literals."""

    name: str
    items: list
    hstar: int
    room: int
    bar: int
    kit: list[str]
    gain: int  # the value of the kit above the naked character's (the arithmetic is in the comment of the case)
    free_kit: list[str] | None = None  # the kit of the same solve with the rule off, where it is another
    weights: dict = field(default_factory=lambda: {"HP": 1, "HASTE": 3})
    cap: int = 85
    bonus: int = 0
    always: tuple = ()  # the haste of the always-on buffs, as a tuple of haste values
    optional: tuple = ()  # the haste of the optional haste buffs (they exclude each other)
    buffs: tuple = ()  # the buffs the kit must choose
    setup: str = "stick"
    options: dict = field(default_factory=dict)
    keep: Any = None
    role: str = "melee"

    def made(self):
        always = [make_buff(900 + n, haste=h) for n, h in enumerate(self.always)]
        optional = [make_buff(1 + n, haste=h) for n, h in enumerate(self.optional)]
        buffset = make_buffset(always=always, optional=optional, conflicts=[(a.id, b.id) for i, a in enumerate(optional) for b in optional[i + 1:]]) if always or optional else None
        totals = {"HASTE": max(self.always, default=0)} if self.always else {}
        prof = profile(weights=self.weights, haste_cap=self.cap, haste_bonus=self.bonus, buff_totals=totals)
        return prof, buffset


def run(case: Case):
    prof, buffset = case.made()
    options = dataclasses.replace(ON, **case.options)
    on = solve_with(prof, case.items, role=case.role, setup=case.setup, buffset=buffset, options=options)
    off = solve_with(prof, case.items, role=case.role, setup=case.setup, buffset=buffset, options=dataclasses.replace(OFF, **case.options))
    expected = oracle(prof, case.items, setup=case.setup, buffset=buffset, keep=case.keep)
    return prof, buffset, on, off, expected


def check(case: Case):
    prof, buffset, on, off, expected = run(case)
    assert on.solution.status == "optimal" and off.solution.status == "optimal", case.name
    # the answer as the case states it
    assert on.bar == case.hstar == expected.hstar, (case.name, on.bar, expected.hstar)
    assert case.bar == min(case.hstar, case.room)
    assert keys_of(on.solution) == sorted(case.kit), (case.name, keys_of(on.solution))
    assert delta(prof, on.solution, buffset, case.setup) == case.gain, (case.name, float(delta(prof, on.solution, buffset, case.setup)))
    if case.hstar:  # the bar is met: the kit counts at least min(H*, room) of worn haste (the evaluator's own count, taken off the spell haste)
        spell = float(hb.spell_of(buffset, on.solution.buffs, prof))
        assert hb.counted_total(prof, on.solution, buffset, case.setup) - min(spell, case.cap) >= case.bar
    # the oracle: the same value, and the same kit where the optimum is one kit
    agree(on, expected, case.name)
    assert off.solution.breakdown.F == expected.free_best
    if case.free_kit is not None:
        assert keys_of(off.solution) == sorted(case.free_kit), (case.name, keys_of(off.solution))
        # where the kit of the rule off already counts the bar the kit is the same (the rule costs nothing there), and where it does not the rule loses value
        if sorted(case.free_kit) == sorted(case.kit):
            assert on.solution.breakdown.F == off.solution.breakdown.F, case.name
        else:
            assert on.solution.breakdown.F < off.solution.breakdown.F, case.name
    return on, off


# ---- the cases ---------------------------------------------------------------------------------------------------------------------------------------


def two_hander():
    return make_item("TwoHander", {"PRIMARY"}, stats={"HP": 5}, weapon=WeaponVec("2H Slashing", 40, 40, None, True))


def swift_blade():
    return make_item("SwiftBlade", {"PRIMARY", "SECONDARY"}, haste=51, weapon=WeaponVec("1H Slashing", 25, 30, None, False))


def case_highest_haste_does_not_fit_the_setup():
    # 2h setup: a one-hander fits no hand, so SwiftBlade (51) is unwearable and does not raise the bar. H* = 41 (PegBelt), room 85, bar 41.
    # kit TwoHander + PegBelt + StatCloak: HP 5 + 0 + 100, haste 3 x 41 = 123: 228. Without the rule StatBelt + TwoHander + StatCloak: 5 + 150 + 100 = 255.
    return Case("the highest haste does not fit the weapon setup", [two_hander(), swift_blade(), belt("PegBelt", 41), belt("StatBelt", 0, 150), cloak("StatCloak", 0, 100)], 41, 85, 41,
                ["PegBelt", "StatCloak", "TwoHander"], 228, ["StatBelt", "StatCloak", "TwoHander"], setup="2h")


def case_shared_place_lets_one_be_worn():
    # one WAIST place: PegBelt (51) or BeltB (46), not both. H* = 51, room 85, bar 51. kit PegBelt + StatCloak: 0 + 100 + 3 x 51 = 253.
    # Without the rule BeltB + StatCloak: 150 + 100 + 3 x 46 = 388.
    return Case("a shared place lets one of two haste items be worn", [belt("PegBelt", 51, 0), belt("BeltB", 46, 150), cloak("StatCloak", 0, 100)], 51, 85, 51, ["PegBelt", "StatCloak"], 253, ["BeltB", "StatCloak"])


def case_lore_lets_one_be_worn():
    # one Lore item at two tiers (the Lore row spans the tiers of a key), each fitting the waist and the back: only one copy is worn whatever the places allow. H* = 51 (the +10 one), room 85, bar 51.
    # kit Peg@10 (back: HP 60, haste 51) + StatBelt (waist: HP 100): 60 + 100 + 3 x 51 = 313. A kit with both copies (HP 120, and 100 more for the belt of the waist) is not legal. The kit of the rule off is the same one (the best HP and the best haste agree).
    return Case("lore lets only one of two haste items be worn",
                [make_item("Peg", {"WAIST", "BACK"}, haste=51, stats={"HP": 60}, lore=True, tier=10), make_item("Peg", {"WAIST", "BACK"}, haste=45, stats={"HP": 60}, lore=True, tier=4),
                 belt("StatBelt", 0, 100), cloak("StatCloak", 0, 10)],
                51, 85, 51, ["Peg", "StatBelt"], 313, ["Peg", "StatBelt"])


def case_two_tiers_of_one_lore_key_in_a_paired_place():
    # "Peg" is a Lore item at +4 (haste 46) and at +10 (haste 51), 60 HP each, and fits the ear only, a paired place: both copies would fit its two places, but a Lore key is worn once whatever the tier. H* = 51 (the +10 copy), room 85, bar 51.
    # The kit is the +10 copy alone: 60 + 3 x 51 = 213 (the +4 copy alone is 60 + 138 = 198; both copies would be 120 + 153 = 273, which is no kit). Without the rule the same kit: it is the best of every kit.
    return Case("two tiers of one Lore key in a paired place", [make_item("Peg", {"EAR"}, haste=51, stats={"HP": 60}, lore=True, tier=10), make_item("Peg", {"EAR"}, haste=46, stats={"HP": 60}, lore=True, tier=4)],
                51, 85, 51, ["Peg"], 213, ["Peg"])


def case_two_items_tie_at_the_top():
    # BeltA (51, HP 10) and CloakB (51, HP 30) tie at the top; any one of them gives H* = 51, room 85, bar 51 (ties are free). The best kit by value: StatBelt + CloakB: 100 + 30 + 3 x 51 = 283
    # (BeltA + StatCloak: 10 + 100 + 153 = 263; BeltA + CloakB: 10 + 30 + 153 = 193, the haste does not add). The kit of the rule off is the same one: it is the best kit and it wears the haste.
    return Case("two items tie at the top", [belt("BeltA", 51, 10), belt("StatBelt", 0, 100), cloak("CloakB", 51, 30), cloak("StatCloak", 0, 100)], 51, 85, 51, ["CloakB", "StatBelt"], 283, ["CloakB", "StatBelt"])


def case_no_haste_item():
    # no item has haste: H* = 0, room 85, bar 0, and the kit is the kit of the rule off: StatBelt + StatCloak: 150 + 100 = 250.
    return Case("a pool with no haste item", [belt("StatBelt", 0, 150), cloak("StatCloak", 0, 100)], 0, 85, 0, ["StatBelt", "StatCloak"], 250, ["StatBelt", "StatCloak"])


def case_a_spell_leaves_less_room_than_the_haste_of_the_item():
    # the always-on spell haste is 75 and the cap 85: room 10. PegBelt (51) and SmallCloak (12) both count 10: H* = 10 (counted), bar = min(10, 10) = 10.
    # kits that count 10: PegBelt + StatCloak 0 + 90 + 3 x 10 = 120 (the best), StatBelt + SmallCloak 60 + 20 + 30 = 110, PegBelt + SmallCloak 0 + 20 + 30 = 50.
    # StatBelt + StatCloak (q 0, 60 + 90 = 150) is out: it is what the rule off wears.
    return Case("a counted haste spell leaves less room than the haste of the item", [belt("PegBelt", 51, 0), belt("StatBelt", 0, 60), cloak("SmallCloak", 12, 20), cloak("StatCloak", 0, 90)], 10, 10, 10,
                ["PegBelt", "StatCloak"], 120, ["StatBelt", "StatCloak"], always=(75,))


def case_a_spell_fills_the_cap():
    # the spell haste is 85 and the cap 85: room 0. Nothing a kit wears counts: H* = 0, bar 0, the kit of the rule off: StatBelt + StatCloak: 400 + 100 = 500.
    return Case("a spell that fills the cap leaves room 0", [belt("PegBelt", 51, 0), belt("StatBelt", 0, 400), cloak("StatCloak", 0, 100)], 0, 0, 0, ["StatBelt", "StatCloak"], 500, ["StatBelt", "StatCloak"], always=(85,))


def case_worn_haste_above_the_cap():
    # MegaBelt (90) and CapBelt (85) both count 85 under the cap of 85: they tie at the top, H* = 85 (counted, not worn), room 85, bar 85. The best kit: CapBelt + StatCloak: 40 + 100 + 3 x 85 = 395
    # (MegaBelt + StatCloak: 0 + 100 + 255 = 355). Without the rule StatBelt + StatCloak: 150 + 100 = 250 is worth less than 395 anyway: the rule changes nothing here.
    return Case("an item whose worn haste is above the cap", [belt("MegaBelt", 90, 0), belt("CapBelt", 85, 40), belt("PegBelt", 51, 0), belt("StatBelt", 0, 150), cloak("StatCloak", 0, 100)], 85, 85, 85,
                ["CapBelt", "StatCloak"], 395, ["CapBelt", "StatCloak"])


def case_a_monk_in_the_trio():
    # a Monk: Unbound Alacrity counts 10 haste and the cap is 10 higher (95): the room is 95 - 10 = 85, the same as for a trio without a Monk. H* = 51, room 85, bar 51. The kit counts 10 + 51 = 61 in all.
    # kit PegBelt + StatCloak: 0 + 100 + 3 x 51 = 253 above the naked character, whose own 10 haste is in its value too.
    # Without the rule StatBelt + StatCloak: 400 + 100 = 500.
    return Case("a Monk in the trio (the higher cap)", [belt("PegBelt", 51, 0), belt("StatBelt", 0, 400), cloak("StatCloak", 0, 100)], 51, 85, 51, ["PegBelt", "StatCloak"], 253, ["StatBelt", "StatCloak"], cap=95, bonus=10)


def case_a_monk_whose_room_binds():
    # a Monk: Unbound Alacrity counts 10 haste and the cap is 95. The always-on spells count 70, so the spell haste is 70 + 10 = 80 and the room 95 - 80 = 15 (a trio with no Monk under the same spells has the cap 85 and 70: 15 too, the flat 10 cancels).
    # PegBelt (51) counts 15 of it (cut at the room), LowCloak (8) counts 8, so H* = 15 (what a kit counts), room 15, bar 15. Kits that count 15: PegBelt + StatCloak 0 + 90 + 3 x 15 = 135 (the best), PegBelt + LowCloak 0 + 80 + 45 = 125.
    # StatBelt + LowCloak (200 + 80 + 3 x 8 = 304, the kit of the rule off) counts 8 < 15: out. A room read without the flat 10 (95 - 70 = 25) asks for 25, which no kit counts under a room of 15; a room read with the flat 10 taken off the cap
    # only (85 - 80 = 5) asks for 5, which LowCloak meets: the kit would be the rule off's 304.
    return Case("a Monk in the trio whose room binds", [belt("PegBelt", 51, 0), belt("StatBelt", 0, 200), cloak("LowCloak", 8, 80), cloak("StatCloak", 0, 90)], 15, 15, 15, ["PegBelt", "StatCloak"], 135,
                ["LowCloak", "StatBelt"], cap=95, bonus=10, always=(70,))


def case_weights_that_pull_against_haste():
    # HP weighs 100 and haste 3: StatBelt (400 HP) is worth 40,000 and PegBelt (51) 153. H* = 51, bar 51: the kit is PegBelt + StatCloak: 100 x (0 + 100) + 3 x 51 = 10,153.
    # Without the rule StatBelt + StatCloak: 100 x 500 = 50,000.
    return Case("weights that pull against haste", [belt("PegBelt", 51, 0), belt("StatBelt", 0, 400), cloak("StatCloak", 0, 100)], 51, 85, 51, ["PegBelt", "StatCloak"], 10153, ["StatBelt", "StatCloak"], weights={"HP": 100, "HASTE": 3})


def case_weights_of_zero_on_haste_and_damage():
    # only HP weighs (haste and damage weigh 0): the kit still counts H* = 51, room 85, bar 51. PegBelt + StatCloak: 0 + 100 = 100. Without the rule StatBelt + StatCloak: 400 + 100 = 500.
    return Case("weights of zero on haste and damage", [belt("PegBelt", 51, 0), belt("StatBelt", 0, 400), cloak("StatCloak", 0, 100)], 51, 85, 51, ["PegBelt", "StatCloak"], 100, ["StatBelt", "StatCloak"], weights={"HP": 1})


def case_a_weight_of_zero_on_haste_with_damage_on():
    # damage weighs (the one-hander in both hands is scored) and haste weighs 0: the weapon term is on, the haste weight is not. H* = 51, bar 51: kit two Swords + PegBelt + StatCloak.
    # (the weapons are paid the haste the kit counts, but a weight of 1 on damage is next to nothing beside 150 HP: the weapon term is on and decides nothing; the value is the oracle's and not a literal here: the kit and the bar are)
    sword = make_item("Sword", {"PRIMARY", "SECONDARY"}, weapon=WeaponVec("1H Slashing", 25, 30, None, False))
    return Case("a weight of zero on haste with damage on", [sword, belt("PegBelt", 51, 0), belt("StatBelt", 0, 150), cloak("StatCloak", 0, 100)], 51, 85, 51, ["PegBelt", "StatCloak", "Sword", "Sword"], None,  # type: ignore[arg-type]
                ["StatBelt", "StatCloak", "Sword", "Sword"], weights={"HP": 1, "DMG": 1}, setup="dw")


def case_an_optional_haste_buff_takes_room():
    # a haste buff of 60 (optional) leaves room 25 of 85. H* = 51 (no buff, room 85); with the buff the need falls to min(51, 25) = 25: the kit counts 25 (PegBelt's 51 cut at 25) and the buff's 60: 3 x (60 + 25) = 255.
    # kits: no buff + PegBelt 153; no buff + StatBelt (q 0 < 51) is out; the buff + StatBelt (q 0 < 25) is out; the buff + PegBelt 255 is the best. Without the rule the buff + StatBelt: 3 x 60 + 200 = 380.
    return Case("an optional haste buff takes room, and the need falls with it", [belt("PegBelt", 51, 0), belt("StatBelt", 0, 200)], 51, 25, 25, ["PegBelt"], 255, ["StatBelt"], optional=(60,))


CASES = [
    case_highest_haste_does_not_fit_the_setup, case_shared_place_lets_one_be_worn, case_lore_lets_one_be_worn, case_two_tiers_of_one_lore_key_in_a_paired_place, case_two_items_tie_at_the_top, case_no_haste_item,
    case_a_spell_leaves_less_room_than_the_haste_of_the_item, case_a_spell_fills_the_cap, case_worn_haste_above_the_cap, case_a_monk_in_the_trio, case_a_monk_whose_room_binds,
    case_weights_that_pull_against_haste, case_weights_of_zero_on_haste_and_damage, case_an_optional_haste_buff_takes_room,
]


@pytest.mark.parametrize("make", CASES, ids=[make.__name__ for make in CASES])
def test_the_case_by_hand_has_its_bar_its_kit_and_its_value_and_the_oracle_agrees(make):
    check(make())


def test_a_weight_of_zero_on_haste_with_damage_on_wears_the_bar_and_the_oracle_agrees():
    case = case_a_weight_of_zero_on_haste_with_damage_on()
    prof, buffset, on, off, expected = run(case)
    assert on.bar == 51 == expected.hstar and keys_of(on.solution) == ["PegBelt", "StatCloak", "Sword", "Sword"] and keys_of(off.solution) == ["StatBelt", "StatCloak", "Sword", "Sword"]
    agree(on, expected, case.name)


# ---- a build with no weapon term, a pool with no haste item, the same solve with the rule off ------------------------------------------------------------


@pytest.mark.parametrize("role", ["shield", "castertank", "caster"])
def test_a_build_without_a_weapon_term_gets_the_old_answer_bit_for_bit_with_the_rule_on(role):
    case = case_weights_that_pull_against_haste()
    prof, _ = case.made()
    held = frozenset({"melee", "tank", "ranged"})  # (the builds the rules of the world name; this one is not among them)
    same = solve_with(prof, case.items, role=role, options=dataclasses.replace(ON, wear_best_haste=held))
    old = solve_with(prof, case.items, role=role, options=OFF)
    assert same.bar == 0 and keys_of(same.solution) == keys_of(old.solution) == ["StatBelt", "StatCloak"]
    assert same.solution.F == old.solution.F and same.milp.row_names == old.milp.row_names and "haste.bar" not in same.milp.row_names
    assert (same.milp.c == old.milp.c).all() and (same.milp.A.value == old.milp.A.value).all() and same.levels == old.levels


def test_a_scenario_with_no_haste_item_is_unchanged_and_costs_no_solve(monkeypatch):
    case = case_no_haste_item()
    prof, _ = case.made()
    off = solve_with(prof, case.items, options=OFF)
    calls = []
    real = model_module.run_arrays
    monkeypatch.setattr(model_module, "run_arrays", lambda *args, **kw: calls.append(1) or real(*args, **kw))
    on = solve_with(prof, case.items, options=ON)
    assert calls == [] and on.bar == 0  # (the program of H* is not even solved: no column can count a haste)
    assert keys_of(on.solution) == keys_of(off.solution) and on.milp.row_names == off.milp.row_names and (on.milp.c == off.milp.c).all()


def test_the_solve_that_works_out_the_bar_is_one_small_program_of_the_hard_rows_only():
    case = case_shared_place_lets_one_be_worn()
    prof, _ = case.made()
    pool = case.items
    program = model_module._Builder(Build(prof, "melee"), pool, "stick", None, ON)
    program._item_columns()
    program._buff_columns()
    program.haste_assumed = 0
    program._term_haste(columns_only=True)
    assert program.row_names and all(name.startswith(("group.", "haste.")) for name in program.row_names), program.row_names  # (the hard rows of the places and the rows of the worn haste, no row of any curve of the objective)
    assert program.obj == {} and program.const == 0  # no objective at all but the column haste.q, which the program adds when it is solved
    assert model_module.best_worn_haste(Build(prof, "melee"), pool, "stick", None, ON) == 51


# ---- two programs of one scenario, in both orders, and a bar that is each program's own ---------------------------------------------------------------


def test_two_programs_of_one_scenario_each_have_their_own_bar_and_a_kit_in_either_order():
    """A smaller pool after a larger one and the reverse: nothing is carried from one program to the other."""
    prof = profile()
    cloak46 = cloak("Cloak46", 46, 0)
    big = [belt("PegBelt", 51, 0), belt("StatBelt", 0, 150), cloak46, cloak("StatCloak", 0, 100)]
    small = [belt("StatBelt", 0, 150), cloak46, cloak("StatCloak", 0, 100)]  # (no PegBelt: the highest haste is 46)
    answers = {}
    for order in (("big", "small"), ("small", "big"), ("big", "small", "big"), ("small", "big", "small")):
        for name in order:
            result = solve_with(prof, {"big": big, "small": small}[name])
            answers.setdefault(name, []).append((result.bar, keys_of(result.solution), result.solution.breakdown.F))
    # big: H* 51: the cloak holds 46 only, so the kit wears the PegBelt: PegBelt + StatCloak 0 + 100 + 3 x 51 = 253
    # small: H* 46: StatBelt + Cloak46: 150 + 0 + 3 x 46 = 288
    for found in answers["big"]:
        assert found[:2] == (51, ["PegBelt", "StatCloak"]) and found[2] == answers["big"][0][2]
    for found in answers["small"]:
        assert found[:2] == (46, ["Cloak46", "StatBelt"]) and found[2] == answers["small"][0][2]
    assert answers["big"][0][2] - answers["small"][0][2] == F(253 - 288)  # (the naked character's value is in both)


# ---- the Archer: held by its build, with a weight of zero on haste -----------------------------------------------------------------------------------


def test_the_archer_wears_the_bar_though_haste_weighs_nothing_in_its_template():
    """The Archer build is held to the rule by its build (``ranged``), not by a weight: its template gives haste 0. H* = 51, room 85, bar 51. The kit holds the bow the Bow setup fills the range place with, PegBelt and StatCloak: HP 0 + 100 = 100.
    Without the rule StatBelt + StatCloak: 300 + 100 = 400."""
    bow = make_item("Bow", {"RANGE"}, weapon=WeaponVec("Archery", 30, 30, None, False))
    items = [bow, belt("PegBelt", 51, 0), belt("StatBelt", 0, 300), cloak("StatCloak", 0, 100)]
    prof = profile(weights={"HP": 1})
    options = dataclasses.replace(ON, wear_best_haste=frozenset({"ranged"}))
    on = solve_with(prof, items, role="ranged", setup="ranged", options=options)
    off = solve_with(prof, items, role="ranged", setup="ranged", options=dataclasses.replace(OFF))
    expected = oracle(prof, items, setup="ranged")
    assert on.bar == 51 == expected.hstar and keys_of(on.solution) == ["Bow", "PegBelt", "StatCloak"] and keys_of(off.solution) == ["Bow", "StatBelt", "StatCloak"]
    assert delta(prof, on.solution, None, "ranged") == 100
    agree(on, expected, "the Archer")
    melee_only = solve_with(prof, items, role="ranged", setup="ranged", options=ON)  # (the options name the Melee build alone: the Archer is not held)
    assert melee_only.bar == 0 and keys_of(melee_only.solution) == keys_of(off.solution)


# ---- two kits of exactly the same value, and a program with no kit ------------------------------------------------------------------------------------


def test_two_kits_of_exactly_equal_value_that_both_meet_the_bar_are_both_right_and_the_canonical_solve_settles_the_tie_by_key():
    """BeltX and BeltY (both WAIST, haste 51, HP 30), StatCloak (HP 100), StatBelt (HP 200) and AaaBelt (HP 183). H* = 51, room 85, bar 51. BeltX + StatCloak and BeltY + StatCloak are each worth 30 + 100 + 3 x 51 = 283 and both count 51: a tie of exactly
    equal value at the bar (the tie of ``case_two_items_tie_at_the_top`` is a tie of the highest haste only: the kits it leads to differ in value). AaaBelt + StatCloak is worth 183 + 100 = 283 too, counts no haste and so is no kit of the program, though its key
    comes first: a tie stage that forgot the bar would settle on it. Either of the two is right: the oracle lists both and ``agree`` accepts either. The solve reports the tie as it does elsewhere: the canonical solve settles it (``tie_stage`` "applied",
    ``canonical``) with the kit whose first item that differs comes first by key, BeltX; the plain solve gives one of the two. The kit of the rule off is StatBelt + StatCloak: 200 + 100 = 300."""
    prof = profile()
    items = [belt("BeltX", 51, 30), belt("BeltY", 51, 30), cloak("StatCloak", 0, 100), belt("StatBelt", 0, 200), belt("AaaBelt", 0, 183)]
    expected = oracle(prof, items)
    assert expected.hstar == 51 and sorted(keys for keys, _ in expected.pairs) == [["BeltX", "StatCloak"], ["BeltY", "StatCloak"]]
    canonical = solve_with(prof, items)
    assert canonical.bar == 51 and canonical.solution.tie_stage == "applied" and canonical.solution.canonical
    assert keys_of(canonical.solution) == ["BeltX", "StatCloak"] and delta(prof, canonical.solution) == 283
    agree(canonical, expected, "the tie, canonical")
    plain = solve_with(prof, items, solver=solve)
    assert plain.bar == 51 and plain.solution.tie_stage is None and keys_of(plain.solution) in (["BeltX", "StatCloak"], ["BeltY", "StatCloak"]) and delta(prof, plain.solution) == 283
    agree(plain, expected, "the tie, plain")
    off = solve_with(prof, items, options=OFF)
    assert keys_of(off.solution) == ["StatBelt", "StatCloak"] and delta(prof, off.solution) == 300


def test_a_program_with_no_kit_at_all_answers_as_the_rule_off_does_and_raises_nothing():
    """The Archer in the Bow setup with the only bow capped at none by the owned-item options: the range place must hold a bow, so no kit is feasible. The bar of a program with no kit is 0 (the bar is the highest worn haste of the feasible kits, and
    there are none), the solve is infeasible with no kit and no value, exactly as it is with the rule off, and nothing is raised: not by the bar, not by the solve, not by the levels."""
    bow = make_item("Bow", {"RANGE"}, weapon=WeaponVec("Archery", 30, 30, None, False))
    items = [bow, belt("PegBelt", 51, 0), belt("StatBelt", 0, 300), cloak("StatCloak", 0, 100)]
    prof = profile(weights={"HP": 1})
    capped = {ident("Bow", 0): 0}
    held = dataclasses.replace(ON, wear_best_haste=frozenset({"ranged"}), owned_caps=capped)
    free = dataclasses.replace(OFF, owned_caps=capped)
    assert model_module.best_worn_haste(Build(prof, "ranged"), items, "ranged", None, held) == 0  # (no feasible kit: a bar of 0, and no error)
    on = solve_with(prof, items, role="ranged", setup="ranged", options=held)
    off = solve_with(prof, items, role="ranged", setup="ranged", options=free)
    assert on.solution.status == off.solution.status == "infeasible" and on.solution.kit is None and off.solution.kit is None
    assert on.solution.F is None and off.solution.F is None and on.solution.buffs == off.solution.buffs == () and on.bar == 0
    assert on.levels == off.levels and on.milp.row_names == off.milp.row_names  # (nothing of the rule is in the program of a solve that has no bar: no row, no level of its own)


# ---- random instances: the solver against the oracle, the weights as they come and with weights of zero -------------------------------------------------


def random_case(seed):
    from test_p7haste import weapon_instance

    inst = weapon_instance(seed, bonus=10 if seed % 3 == 0 else 0)
    weights = dict(inst.profile.weights)
    if seed % 4 == 1:
        weights["HASTE"] = 0
    if seed % 5 == 2:
        weights["DMG"] = 0
    if seed % 8 == 3:
        weights["HASTE"], weights["DMG"] = 0, 0
    prof = dataclasses.replace(inst.profile, weights=weights)
    return inst, prof, dataclasses.replace(ON, any_rule=inst.any_rule), dataclasses.replace(OFF, any_rule=inst.any_rule)


@pytest.mark.parametrize("seed", range(32))
def test_the_solver_with_the_rule_equals_the_oracle_over_every_kit_of_a_random_instance(seed):
    inst, prof, on, off = random_case(seed)
    result = solve_with(prof, inst.items, setup=inst.setup, buffset=inst.buffset, options=on)
    expected = oracle(prof, inst.items, setup=inst.setup, buffset=inst.buffset, any_rule=inst.any_rule)
    assert result.solution.status == "optimal" and result.bar == expected.hstar, (inst.label, result.bar, expected.hstar)
    agree(result, expected, inst.label)
    # the kit counts at least min(bar, room) of worn haste by the helper's own count (the best worn piece, never the sum, cut at the room that the spell haste of its buffs leaves under the cap)
    spell, cap = hb.spell_of(inst.buffset, result.solution.buffs, prof), float(prof.haste_cap)
    worn_best = max([item.haste for item in result.solution.kit if item is not None] + [0])
    assert hb.counted_worn(worn_best, spell, cap) >= min(result.bar, max(0.0, cap - spell)), (inst.label, worn_best, spell, cap, result.bar)
    # the rule off is the old answer (the best of every feasible kit), and never worth less than the rule on
    old = solve_with(prof, inst.items, setup=inst.setup, buffset=inst.buffset, options=off)
    assert abs(old.solution.breakdown.F - expected.free_best) / max(F(1), abs(expected.free_best)) <= F(1, 10**9)
    assert result.solution.breakdown.F <= old.solution.breakdown.F + F(1, 10**6)
    # without the bound on value every level is solved: the same optimum and the same bar
    every = solve_with(prof, inst.items, setup=inst.setup, buffset=inst.buffset, options=on, bound=False)
    assert every.bar == result.bar and abs(every.solution.breakdown.F - result.solution.breakdown.F) <= F(1, 10**9) * max(F(1), abs(result.solution.breakdown.F))


@pytest.mark.parametrize("seed", range(12))
def test_pruning_keeps_the_bar_and_the_best_kit_that_meets_it_with_the_rule_on_whatever_the_weights(seed):
    from trioforge.solver.prune import prune

    inst, prof, on, off = random_case(100 + seed)
    held = Build(prof, "melee")
    kept = prune(inst.items, held, None, inst.setup, inst.buffset, on)
    assert len(kept) <= len(inst.items)
    full = solve_with(prof, inst.items, setup=inst.setup, buffset=inst.buffset, options=on)
    cut = solve_with(prof, kept, setup=inst.setup, buffset=inst.buffset, options=on)
    assert cut.bar == full.bar == model_module.best_worn_haste(held, inst.items, inst.setup, inst.buffset, on)  # (H* of the pruned pool is the full pool's)
    assert abs(cut.solution.breakdown.F - full.solution.breakdown.F) <= F(1, 10**9) * max(F(1), abs(full.solution.breakdown.F))
    agree(full, oracle(prof, inst.items, setup=inst.setup, buffset=inst.buffset, any_rule=inst.any_rule), inst.label)  # (the oracle enumerates the unpruned pool)


def test_a_bar_given_to_the_builder_that_is_above_the_room_is_cut_at_the_room():
    """``build_milp(..., bar=60)`` under a spell of 75 and a cap of 85 (room 10): the row asks for min(60, 10) = 10 of worn haste, and the program has the kit that counts 10 (PegBelt or SmallCloak), not no kit."""
    case = case_a_spell_leaves_less_room_than_the_haste_of_the_item()
    prof, buffset = case.made()
    milp = build_milp(Build(prof, "melee"), case.items, "stick", buffset, ON, bar=60)
    row = milp.row_names.index("haste.bar")
    assert milp.row_lb[row] == 10 and milp.row_ub[row] == float("inf")
    assert "haste.bar" not in build_milp(Build(prof, "melee"), case.items, "stick", buffset, ON).row_names  # (no bar, no row: the program of a solve that is not held)
    with pytest.raises(ValueError, match="whole number"):
        build_milp(Build(prof, "melee"), case.items, "stick", buffset, ON, bar=2.5)
