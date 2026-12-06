"""Level 55, worked out by hand: hit points, mana, endurance, the armor-class softcap, the haste cap, the Monk bonus, the damage bonus and the dual-wield factor of three characters, on the live files.

The tests that work a level-50 character out by hand (``test_formulas.py``, ``test_profile.py``) have these as their twins at level 55. Nothing here asks the code under test for an expected number: each number is
worked out below from the client's own tables (``derived/client/basedata.json``, ``acmitigation.json``, ``skillcaps.json`` and the race table, read straight from their files) and from the formulas of the game, as
written out again in this file, and the arithmetic is in the comment above each. The numbers are then compared with what the code gives. Every one of them can be redone by hand.

Three characters, each a Human, naked and then in one fixed kit (the gear below, added to the attributes and to the pools):

    melee   Berserker, Warrior, Rogue           (no Monk, no mana class)
    caster  Wizard, Magician, Enchanter         (a pure caster trio)
    monk    Paladin, Monk, Berserker            (a trio with a Monk)

Human base attributes are 75 each; each class adds its modifiers (``rules/races.json``). The fixed kit adds STR 30, STA 40, AGI 25, DEX 20, WIS 35, INT 15 to the attributes and 220 HP, 180 mana and 90 endurance
to the pools.

The formulas written out here (the game client's, as the engine reads them): the hit points of a class are ``5 + base_hp + hp_fac x STA'`` with STA' the stat counted in full to 255 and by half to 510, the two
largest of the trio's classes counted, plus the flat points; mana is ``base_mana + mana_fac x conv(WIS or INT)`` with ``conv`` 1 a point to 100, 2.5 to 200, 1.25 to 510 (the stat a class casts with), the two largest
pools counted; endurance is ``base_end + end_fac x conv_end(A)`` with A the average of STR, STA, DEX and AGI (each counted to 510) and ``conv_end`` 1 a point to 100, 2.5 to 201 and 1.25 after, the two largest pools
counted. The softcap is the larger of 350 and the best class cap of the table, the rate past it the larger of 0.3 and the best class rate. The haste cap is 85 at level 55 (``max(level, 30) + 25`` up to level 50, which is
75, then 85 for levels 51 to 59), and 10 more with a Monk (Unbound Alacrity). The Monk bonus is ``int(4 x temp / 3)`` for ``temp = (level + 5)`` faded by ``(weight - soft) x 6.66667`` percent above the soft stones
and a penalty past the hard stones, as the game client has it. The damage bonus of a main hand that lists none is ``level / 100 x max(damage, level) x f x min(delay, 50) / 40`` with f 0.8 for a one-hander and 1.1 for a
two-hander. The dual-wield factor is ``min(1, best Dual Wield skill / 400 x 1.32)`` rounded to two places.
"""

from __future__ import annotations

import json
from fractions import Fraction as F
from pathlib import Path

import pytest

import levels
from trioforge.model import formulas as fm
from trioforge.model import roles, weapons
from trioforge.model import tables as tables_module
from trioforge.model.profile import make_profile

REPO = Path(__file__).resolve().parents[2]
LEVEL = 55
CLIENT = REPO / "derived" / "client"

TRIOS = {"melee": ("BER", "WAR", "ROG"), "caster": ("WIZ", "MAG", "ENC"), "monk": ("PAL", "MNK", "BER")}
GEAR = {"STR": 30, "STA": 40, "AGI": 25, "DEX": 20, "WIS": 35, "INT": 15, "HP": 220, "MANA": 180, "END": 90}

# ---- the client's tables, read straight from their files ---------------------------------------------------------------------------------------------

BASEDATA = json.loads((CLIENT / "basedata.json").read_text(encoding="utf-8"))["rows"]
MITIGATION = json.loads((CLIENT / "acmitigation.json").read_text(encoding="utf-8"))["rows"]
SKILLS = json.loads((CLIENT / "skillcaps.json").read_text(encoding="utf-8"))
RACES = json.loads((REPO / "rules" / "races.json").read_text(encoding="utf-8"))
CLASS_ID = {entry["code"]: entry["id"] for entry in RACES["classes"]}
CLASS_MODS = {entry["code"]: entry["mods"] for entry in RACES["classes"]}
HUMAN = next(race for race in RACES["races"] if race["code"] == "HUM")["base"]
MANA_STAT = {"CLR": "WIS", "DRU": "WIS", "SHM": "WIS", "PAL": "WIS", "RNG": "WIS", "BST": "WIS", "SHD": "INT", "BRD": "INT", "NEC": "INT", "WIZ": "INT", "MAG": "INT", "ENC": "INT"}


def number(text):
    return F(repr(text))  # (a table entry such as 5.833 is the decimal it is written as, not its binary value)


def table_row(code):
    return next(row for row in BASEDATA if row["class"] == CLASS_ID[code] and row["level"] == LEVEL)


def piecewise(x, breaks, slopes):
    """The value of x on a curve that rises by ``slopes[i]`` a point inside each band (the bands end at ``breaks``, the last one runs on)."""
    x, total, low = F(x), F(0), F(0)
    for brk, slope in zip(breaks, slopes):
        if x <= low:
            return total
        total += F(slope) * (min(x, brk) - low)
        low = F(brk)
    return total + F(slopes[-1]) * (x - low) if x > low else total


def naked(trio):
    """Human 75 each plus the class modifiers of the three classes."""
    return {stat: HUMAN[stat] + sum(CLASS_MODS[code][stat] for code in trio) for stat in ("STR", "STA", "AGI", "DEX", "WIS", "INT", "CHA")}


def kitted(trio):
    return {stat: value + GEAR.get(stat, 0) for stat, value in naked(trio).items()}


def hit_points(trio, attrs, flat):
    sta_counted = piecewise(attrs["STA"], (255, 510), (1, F(1, 2), 0))
    pools = sorted((5 + number(table_row(code)["hp"]) + number(table_row(code)["hp_fac"]) * sta_counted for code in trio), reverse=True)
    return pools[0] + pools[1] + flat


def mana(trio, attrs, flat):
    converted = {stat: piecewise(attrs[stat], (100, 200, 510), (1, F(5, 2), F(5, 4), 0)) for stat in ("WIS", "INT")}
    pools = sorted((number(table_row(code)["mana"]) + number(table_row(code)["mana_fac"]) * converted[MANA_STAT[code]] for code in trio if code in MANA_STAT and table_row(code)["mana"] > 0), reverse=True)
    return sum(pools[:2], F(0)) + flat if pools else F(0)


def endurance(trio, attrs, flat):
    average = sum(min(attrs[stat], 510) for stat in ("STR", "STA", "DEX", "AGI")) / F(4)
    converted = piecewise(average, (100, 201), (1, F(5, 2), F(5, 4)))
    pools = sorted((number(table_row(code)["end"]) + number(table_row(code)["end_fac"]) * converted for code in trio), reverse=True)
    return pools[0] + pools[1] + flat


def softcap(trio):
    rows = [next(row for row in MITIGATION if row["class"] == CLASS_ID[code] and row["level"] == LEVEL) for code in trio]
    return max(350, max(row["ac_cap"] for row in rows)), max(F(3, 10), max(number(row["past_cap_rate"]) for row in rows))


def dual_wield_skill(trio):
    names = {int(key): name for key, name in SKILLS["skill_names"].items()}
    skill = next(key for key, name in names.items() if name == "Dual Wield")
    return max((row["cap"] for row in SKILLS["rows"] if row["skill"] == skill and row["level"] == LEVEL and row["class"] in {CLASS_ID[code] for code in trio}), default=0)


@pytest.fixture(scope="module")
def tables(root55):
    return tables_module.load(root55)


@pytest.fixture(scope="module")
def rules():
    return levels.rules_at_55()


# ---- the numbers, worked out ----------------------------------------------------------------------------------------------------------------------------

# melee, naked: the attributes are STR 100, STA 95, AGI 95, DEX 100 (75 + the three modifiers).
#   hit points: STA' = 95. Berserker 5 + 1488 + 4.958 x 95 = 1964.01; Warrior 5 + 1750 + 5.833 x 95 = 2309.135; Rogue 5 + 1488 + 4.958 x 95 = 1964.01. The two largest: 2309.135 + 1964.01 = 4273.145.
#   endurance: A = (100 + 95 + 100 + 95) / 4 = 97.5 (below 100: 1 a point), conv_end = 97.5. Berserker 1095 + 4.675 x 97.5 = 1550.8125; Warrior 1050 + 5.25 x 97.5 = 1561.875; Rogue 1050 + 5.25 x 97.5 = 1561.875.
#   the two largest: 1561.875 + 1561.875 = 3123.75.
# melee in the kit: STR 130, STA 135, AGI 120, DEX 120.
#   hit points: STA' = 135. Warrior 5 + 1750 + 5.833 x 135 = 2542.455; Berserker (and Rogue) 5 + 1488 + 4.958 x 135 = 2162.33. 2542.455 + 2162.33 + 220 = 4924.785.
#   endurance: A = (130 + 135 + 120 + 120) / 4 = 126.25; conv_end = 100 + 2.5 x 26.25 = 165.625. Warrior (and Rogue) 1050 + 5.25 x 165.625 = 1919.53125; Berserker 1095 + 4.675 x 165.625 = 1869.296875.
#   the two largest: 1919.53125 x 2 = 3839.0625, plus 90 = 3929.0625.
# caster, naked: STR 75, STA 105, AGI 75, DEX 75, WIS 75, INT 120.
#   hit points: STA' = 105. Wizard, Magician and Enchanter all have base 1400 and hp_fac 4.667: 5 + 1400 + 4.667 x 105 = 1895.035; two of them: 3790.07.
#   mana: all three cast with INT: conv(120) = 100 + 2.5 x 20 = 150. Each 1050 + 5.25 x 150 = 1837.5; two of them: 3675.
#   endurance: A = (75 + 105 + 75 + 75) / 4 = 82.5; each class 285 + 1.375 x 82.5 = 398.4375; two: 796.875.
# caster in the kit: STA 145, INT 135, STR 105, AGI 100, DEX 95.
#   hit points: 5 + 1400 + 4.667 x 145 = 2081.715; two of them 4163.43, plus 220 = 4383.43.
#   mana: conv(135) = 100 + 2.5 x 35 = 187.5 (the stat 135 is below 200); 1050 + 5.25 x 187.5 = 2034.375; two of them 4068.75, plus 180 = 4248.75.
#   endurance: A = (105 + 145 + 95 + 100) / 4 = 111.25; conv_end = 100 + 2.5 x 11.25 = 128.125; each 285 + 1.375 x 128.125 = 461.171875; two of them 922.34375, plus 90 = 1012.34375.
# monk, naked: STR 105, STA 90, AGI 85, DEX 95, WIS 80, INT 75.
#   hit points: STA' = 90. Paladin 5 + 1680 + 5.6 x 90 = 2189; Monk 5 + 1488 + 4.958 x 90 = 1939.22; Berserker the same as the Monk. 2189 + 1939.22 = 4128.22.
#   mana: only the Paladin has a mana pool (WIS): conv(80) = 80; 1050 + 5.25 x 80 = 1470.
#   endurance: A = (105 + 90 + 95 + 85) / 4 = 93.75; Paladin 717 + 3.575 x 93.75 = 1052.15625; Monk 1050 + 5.25 x 93.75 = 1542.1875; Berserker 1095 + 4.675 x 93.75 = 1533.28125. The two largest: 1542.1875 + 1533.28125 = 3075.46875.
# monk in the kit: STR 135, STA 130, AGI 110, DEX 115, WIS 115, INT 90.
#   hit points: STA' = 130. Paladin 5 + 1680 + 5.6 x 130 = 2413; Monk 5 + 1488 + 4.958 x 130 = 2137.54; 2413 + 2137.54 + 220 = 4770.54.
#   mana: conv(115) = 100 + 2.5 x 15 = 137.5; 1050 + 5.25 x 137.5 = 1771.875, plus 180 = 1951.875.
#   endurance: A = (135 + 130 + 115 + 110) / 4 = 122.5; conv_end = 100 + 2.5 x 22.5 = 156.25; Monk 1050 + 5.25 x 156.25 = 1870.3125; Berserker 1095 + 4.675 x 156.25 = 1825.46875; two of them 3695.78125, plus 90 = 3785.78125.
HAND = {
    "melee": {"naked": {"hp": F("4273.145"), "mana": F(0), "end": F("3123.75")}, "kit": {"hp": F("4924.785"), "mana": F(0), "end": F("3929.0625")}},
    "caster": {"naked": {"hp": F("3790.07"), "mana": F("3675"), "end": F("796.875")}, "kit": {"hp": F("4383.43"), "mana": F("4248.75"), "end": F("1012.34375")}},
    "monk": {"naked": {"hp": F("4128.22"), "mana": F("1470"), "end": F("3075.46875")}, "kit": {"hp": F("4770.54"), "mana": F("1951.875"), "end": F("3785.78125")}},
}


@pytest.mark.parametrize("name", TRIOS)
def test_the_hand_sums_are_what_the_tables_and_the_formulas_give(name):
    """The worked numbers above are those of the arithmetic written out in this file (so that a number of a comment cannot drift from its code)."""
    trio = TRIOS[name]
    for state, attrs, flat in (("naked", naked(trio), {"HP": 0, "MANA": 0, "END": 0}), ("kit", kitted(trio), {key: GEAR[key] for key in ("HP", "MANA", "END")})):
        assert hit_points(trio, attrs, flat["HP"]) == HAND[name][state]["hp"]
        assert mana(trio, attrs, flat["MANA"]) == HAND[name][state]["mana"]
        assert endurance(trio, attrs, flat["END"]) == HAND[name][state]["end"]


@pytest.mark.parametrize("name", TRIOS)
def test_hit_points_mana_and_endurance_at_level_55_are_the_hand_sums(name, tables):
    trio = TRIOS[name]
    for state, attrs, flat in (("naked", naked(trio), {"HP": 0, "MANA": 0, "END": 0}), ("kit", kitted(trio), {key: GEAR[key] for key in ("HP", "MANA", "END")})):
        expected = HAND[name][state]
        assert fm.hp_total(trio, LEVEL, attrs["STA"], flat["HP"], 0, tables) == expected["hp"]
        assert fm.mana_total(trio, LEVEL, attrs["WIS"], attrs["INT"], flat["MANA"], 0, tables) == expected["mana"]
        assert fm.end_total(trio, LEVEL, attrs["STR"], attrs["STA"], attrs["DEX"], attrs["AGI"], flat["END"], 0, tables) == expected["end"]


def test_the_naked_attributes_are_the_race_and_the_class_modifiers():
    assert naked(TRIOS["melee"]) == {"STR": 100, "STA": 95, "AGI": 95, "DEX": 100, "WIS": 75, "INT": 75, "CHA": 75}
    assert naked(TRIOS["caster"]) == {"STR": 75, "STA": 105, "AGI": 75, "DEX": 75, "WIS": 75, "INT": 120, "CHA": 90}
    assert naked(TRIOS["monk"]) == {"STR": 105, "STA": 90, "AGI": 85, "DEX": 95, "WIS": 80, "INT": 75, "CHA": 85}


# the softcap and its rate: the best class of the trio from the table at level 55, and the floors 350 and 0.3.
#   melee (Berserker, Warrior, Rogue): the Warrior's cap is 420 at rate 0.35 (the Berserker 356 at 0.28, the Rogue 356 at 0.28): 420 and 0.35.
#   caster (Wizard, Magician, Enchanter): the table gives 336 at 0.25 for the three: below the floors, so 350 and 0.3.
#   monk (Paladin, Monk, Berserker): the Paladin 402 at 0.33 (the Monk 368 at 0.3): 402 and 0.33.
SOFTCAP = {"melee": (420, F(7, 20)), "caster": (350, F(3, 10)), "monk": (402, F(33, 100))}


@pytest.mark.parametrize("name", TRIOS)
def test_the_softcap_at_level_55_is_the_best_class_of_the_trio_with_the_floors(name, tables):
    trio = TRIOS[name]
    assert softcap(trio) == SOFTCAP[name]
    profile = make_profile("HUM", trio, LEVEL, roles.roles_for(trio)[0], None, {"combat_stability": 0, "natural_durability": 0, "physical_enhancement": False}, tables)
    assert (profile.softcap[0], F(repr(profile.softcap[1]))) == SOFTCAP[name]
    assert profile.effective_softcap == SOFTCAP[name][0]  # (no Combat Stability and no Physical Enhancement: the softcap itself)


# the haste cap: 85 at level 55 (the client's calculation: 75 at level 50, 85 for 51 to 59), and 95 for a trio with a Monk (the 10 of Unbound Alacrity).
@pytest.mark.parametrize("name, cap", [("melee", 85), ("caster", 85), ("monk", 95)])
def test_the_haste_cap_at_level_55(name, cap, tables):
    trio = TRIOS[name]
    assert fm.haste_cap_at(LEVEL) == 85
    profile = make_profile("HUM", trio, LEVEL, roles.roles_for(trio)[0], None, None, tables)
    assert profile.haste_cap == cap


# the Monk bonus at level 55: the curve is 20 soft stones, 40 hard stones, the full bonus int(4 x (55 + 5) / 3) = 80 (the rule's value at level 55, an unmeasured reading).
#   10 stones (at or under the soft stones): temp = 60, int(4 x 60 / 3) = 80.
#   25 stones: the fade is (25 - 20) x 6.66667 = 33.33335 percent, temp = 60 x (100 - 33.33335) / 100 = 39.99999, int(4 x 39.99999 / 3) = int(53.33332) = 53.
#   35 stones: the fade is 15 x 6.66667 = 100.00005, capped at 100 percent: temp = 0, the bonus 0.
#   45 stones (past the hard stones + 1): temp = 4 x 60 / 3 = 80; multiplier = (45 - (40 - 10)) / 100 = 0.15; the penalty -int(80 x 0.15) = -12.
MONK_BONUS = {10: 80, 25: 53, 35: 0, 45: -12}


@pytest.mark.parametrize("stones", MONK_BONUS)
def test_the_monk_bonus_at_level_55(stones, rules):
    curve = fm.monk_curve(rules, LEVEL)
    assert (curve["softcap_stones"], curve["hardcap_stones"], curve["full_bonus_ac"]) == (20, 40, 80)
    assert fm.monk_bonus(LEVEL, stones * 10, curve) == MONK_BONUS[stones]


# the damage bonus of a main hand that lists none, at level 55 (level / 100 = 0.55):
#   a one-hander of damage 15 and delay 24: 0.55 x max(15, 55) x 0.8 x 24 / 40 = 0.55 x 55 x 0.8 x 0.6 = 14.52 (the client shows 14).
#   a two-hander of damage 30 and delay 44: 0.55 x 55 x 1.1 x 44 / 40 = 36.6025 (the client shows 36).
#   a two-hander of damage 60 and delay 60: 0.55 x 60 x 1.1 x 50 / 40 = 45.375 (the delay counts to 50 only).
@pytest.mark.parametrize("damage, delay, two_handed, expected", [(15, 24, False, F("14.52")), (30, 44, True, F("36.6025")), (60, 60, True, F("45.375"))])
def test_the_damage_bonus_at_level_55(damage, delay, two_handed, expected):
    assert weapons.fallback_bonus(damage, delay, two_handed, LEVEL) == expected == fm.fallback_bonus(damage, delay, two_handed, LEVEL)


# the dual-wield factor: min(1, best Dual Wield skill of the trio's classes at level 55 / 400 x 1.32), to two places.
#   melee: the Warrior and the Rogue have 230 (the Berserker none): 230 / 400 x 1.32 = 0.759, 0.76.
#   caster: no class dual wields (skill 0): 0 (the rule keeps the value of a trio without a Monk, 0.76; nothing is dual wielded).
#   monk: the Monk's 252: 252 / 400 x 1.32 = 0.8316, 0.83.
@pytest.mark.parametrize("name, skill, factor", [("melee", 230, F("0.76")), ("monk", 252, F("0.83"))])
def test_the_dual_wield_factor_at_level_55(name, skill, factor, rules):
    trio = TRIOS[name]
    assert dual_wield_skill(trio) == skill
    assert round(min(F(1), F(skill) / 400 * F("1.32")), 2) == factor
    assert F(repr(weapons.dual_wield_factor_for(trio, rules, LEVEL))) == factor


def test_no_class_of_the_caster_trio_dual_wields_at_level_55():
    assert dual_wield_skill(TRIOS["caster"]) == 0
