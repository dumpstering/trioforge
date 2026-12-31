"""The arrow and the quiver of a bow shot.

A kit has no ammunition place, and arrows are not used up in this game, so every kit that shoots a bow is taken to shoot one assumed arrow (the rule ``archery.arrow``: the arrow of the highest
damage that has a live source, counted at +0) from a quiver that cuts the bow's delay (the rule ``archery.quiver``: the client's swing timer, after the haste and its cap). A bow in the range place of the Bow setup scores

    (the damage of the bow at its tier + the damage of the arrow) / delay x (1 + haste / 100) x 1 / (1 - the quiver's cut of the delay) x weapons.ranged_factor

and nothing else scores differently: not a thrown weapon, not a hand, not another setup. A rules document that holds neither rule (the frozen level-50 one) and a call that is given no rules score a bow as
they always did. The live rules and the live catalog are read where a test says so; the invented items of the others are named for what they are.
"""

from __future__ import annotations

import copy
import dataclasses
import functools
import json
from fractions import Fraction as F
from pathlib import Path

import pytest

import frozen
import levels
from solver_helpers import make_buff, make_buffset, make_item
from trioforge import rules as rules_module
from trioforge.classes import CLASS_CODES
from trioforge.model import archery, formulas as fm, weapons
from trioforge.model import tables as tables_module
from trioforge.model.formulas import EvalProfile, PoolSpec, evaluate, evaluate_truthful
from trioforge.model.items import SLOT_INSTANCES, WeaponVec, at_tier
from trioforge.model.profile import Profile, make_profile
from trioforge.rules import Rules, RulesError
from trioforge.solver.haste import solve_scenario
from trioforge.solver.model import BuildOptions, build_milp
from trioforge.solver.prune import prune
from trioforge.solver.solve import solve

REPO = Path(__file__).resolve().parents[2]
LIVE = rules_module.load()  # (the live rules: strict, level 55)
FROZEN = frozen.rules()
ARROW = {"item": "w34712", "name": "Shardwing Arrow", "dmg": 12, "tier": "bow"}
SHARDWING = [12, 13, 14, 15, 16, 18, 19, 20, 21, 22, 24, 25]  # the damage of that arrow at +0 to +11 (12 + 12 * n * 10 // 100): test_arrow_tier.py holds the rule
QUIVER = {"item": "w53148", "name": "Fleeting Quiver", "weight_reduction_pct": 60, "delay_cut_per_pct": "1/400"}
CUT = F(3, 20)  # 60 percent of weight reduction at a 400th of the delay for each percent
FACTOR = F(20, 17)  # 1 / (1 - 3/20): what the quiver multiplies a bow shot by
WINDSTRIKER, WIND_SABER = "w16244", "w34639"
POOLS = {
    "HP": (PoolSpec("RNG", 1500, 5.0), PoolSpec("CLR", 1320, 4.4), PoolSpec("ENC", 1200, 4.0)),
    "MANA": (PoolSpec("CLR", 900, 4.5, "WIS"), PoolSpec("ENC", 900, 4.5, "INT")),
    "END": (PoolSpec("RNG", 900, 4.5), PoolSpec("CLR", 456, 3.25), PoolSpec("ENC", 260, 1.25)),
}
NAKED = {k: 100 for k in "STR STA AGI DEX WIS INT CHA".split()}


@functools.cache
def catalog() -> dict[str, dict]:
    """The live catalog by key (a fact about the live catalog is read from the live one)."""
    document = json.loads((REPO / "derived" / "catalog.json").read_text(encoding="utf-8"))
    return {item["key"]: item for item in document["items"]}


def live_data() -> dict:
    return json.loads((REPO / "rules" / "rules.json").read_text(encoding="utf-8"))


def rule_of(data: dict, rule_id: str) -> dict:
    return next(rule for rule in data["rules"] if rule["id"] == rule_id)


def bow_vec(key: str, tier: int):
    """A live bow at a tier, as the model sees it."""
    return at_tier(catalog()[key], tier, LIVE)


def eval_profile(**changes) -> EvalProfile:
    base = dict(level=55, naked=NAKED, weights={"HP": 1, "DMG": 600}, pools=POOLS)
    base.update(changes)
    return EvalProfile(**base)


def kit_of(**places):
    kit = [None] * len(SLOT_INSTANCES)
    for place, item in places.items():
        kit[SLOT_INSTANCES.index(place.upper())] = item
    return kit


def invented_bow(key, dmg, delay, *, stats=None):
    return make_item(key, ("RANGE",), stats=stats, classes=("RNG",), weapon=WeaponVec("Archery", dmg, delay, None, False))


# ---- the rules ------------------------------------------------------------------------------------------------------------------------------------------------


def test_the_live_rules_name_one_assumed_arrow_by_its_catalog_key():
    rule = rule_of(live_data(), "archery.arrow")
    assert rule["value"] == ARROW
    assert rule["seal"] == "model" and rule["status"] == "active" and rule["date"] == "2026-12-19"
    assert rule["source"] == [
        {"kind": "url", "ref": "https://eqlwiki.com/Shardwing_Arrow"},
        {"kind": "url", "ref": "https://eqlwiki.com/Steel_Guardian_Arrows"},
        {"kind": "private-player", "ref": "maintainer's private observation"},
    ]
    assert LIVE.get("archery.arrow") == ARROW and LIVE.seal("archery.arrow") == "model"
    assert LIVE.class_of("archery.arrow") == "carried"
    notes = rule["notes"]
    assert "judgment" in notes and "first tier" in notes and "ammunition" in notes  # what it is, what the damage is counted at (said without a digit: a rule with a private source has digit-free notes), and why one arrow is assumed


def test_the_live_rules_hold_the_quiver_as_the_clients_calculation_and_say_what_it_leaves_out():
    rule = rule_of(live_data(), "archery.quiver")
    assert rule["value"] == QUIVER
    assert rule["seal"] == "measured" and rule["status"] == "active" and rule["date"] == "2026-12-14"
    assert rule["source"] == [{"kind": "game-client", "ref": "EverQuest Legends client, build of 2026-11-17: the client's own calculation"}]
    assert rule["source"] == rule_of(live_data(), "tier.amplification")["source"]  # (cited as that rule cites the client)
    assert LIVE.get("archery.quiver") == QUIVER and LIVE.class_of("archery.quiver") == "free" and LIVE.seal("archery.quiver") == "measured"
    notes = rule["notes"]
    for said in ("swing timer", "After the haste and its cap", "outside the cap", "one millisecond", "0.7 seconds", "which is not modelled", "holds for every bow", "top-level inventory slot", "first quiver in slot order counts, not the best one", "20 / 17"):
        assert said in notes, said
    assert "20 percent bow haste" in notes and "not from the wiki" in notes  # (the wiki's figure is not what the client does)
    assert "archery.quiver_haste_pct" not in json.dumps(live_data())


def test_the_quiver_multiplies_the_shot_by_one_over_one_minus_its_cut_and_that_is_twenty_seventeenths():
    assert archery.quiver_cut(LIVE) == CUT == F(60) * F(1, 400) and archery.quiver_factor(archery.quiver_cut(LIVE)) == FACTOR == 1 / (1 - F(60, 400))
    assert archery.quiver_cut(FROZEN) == 0 and archery.quiver_cut(None) == 0 and archery.quiver_factor(0) == 1


def test_the_version_of_the_rules_stays_the_unreleased_one():
    assert LIVE.version == "2026-12-19"


def test_the_note_of_the_bow_factor_no_longer_says_that_arrows_are_not_counted():
    notes = rule_of(live_data(), "weapons.ranged_factor")["notes"]
    assert "Arrow damage is not counted" not in notes and "arrow damage is not counted" not in notes.lower()
    assert "Assumed arrow" in notes and "Quiver delay cut" in notes  # (the rules that count them, by their titles)


def test_the_frozen_rules_hold_neither_rule_and_read_as_no_arrow_and_no_quiver():
    for rule_id in ("archery.arrow", "archery.quiver"):
        assert not FROZEN.has(rule_id)
    assert archery.arrow(FROZEN) is None and archery.quiver(FROZEN) is None
    assert archery.arrow_damage(FROZEN) == 0 and archery.quiver_cut(FROZEN) == 0
    assert archery.arrow_damage(None) == 0 and archery.quiver_cut(None) == 0  # (a call with no rules)
    assert archery.arrow_damage(LIVE) == 12 and archery.quiver_cut(LIVE) == CUT


@pytest.mark.parametrize(
    "bad",
    [
        None, 12, "w34712", [],
        {"item": "w34712", "name": "Shardwing Arrow", "dmg": 12},  # no tier
        {**ARROW, "extra": 1},
        {**ARROW, "item": ""}, {**ARROW, "item": 34712}, {**ARROW, "name": " "}, {**ARROW, "name": None},
        {**ARROW, "dmg": True}, {**ARROW, "dmg": -1}, {**ARROW, "dmg": 12.5}, {**ARROW, "dmg": "12"},
        {**ARROW, "tier": 0}, {**ARROW, "tier": "+10"},
    ],
)
def test_the_loader_refuses_an_arrow_of_another_shape(bad):
    data = live_data()
    rule_of(data, "archery.arrow")["value"] = bad
    with pytest.raises(RulesError, match="archery.arrow"):
        Rules(data)


@pytest.mark.parametrize(
    "bad",
    [
        None, 20, "w53148", [],
        {"item": "w53148", "name": "Fleeting Quiver", "weight_reduction_pct": 60},  # no cut
        {"item": "w53148", "name": "Fleeting Quiver", "delay_cut_per_pct": "1/400"},  # no weight reduction
        {"item": "w53148", "name": "Fleeting Quiver", "pct": 20},  # (the first reading of the rule: a haste)
        {**QUIVER, "extra": 1},
        {**QUIVER, "item": ""}, {**QUIVER, "item": None}, {**QUIVER, "name": ""}, {**QUIVER, "name": 5},
        {**QUIVER, "weight_reduction_pct": True}, {**QUIVER, "weight_reduction_pct": 0}, {**QUIVER, "weight_reduction_pct": 101}, {**QUIVER, "weight_reduction_pct": -1},
        {**QUIVER, "weight_reduction_pct": 60.0}, {**QUIVER, "weight_reduction_pct": "60"}, {**QUIVER, "weight_reduction_pct": None},
        {**QUIVER, "delay_cut_per_pct": 0.0025}, {**QUIVER, "delay_cut_per_pct": "0.0025"}, {**QUIVER, "delay_cut_per_pct": "1/0"}, {**QUIVER, "delay_cut_per_pct": "-1/400"},
        {**QUIVER, "delay_cut_per_pct": "0/400"}, {**QUIVER, "delay_cut_per_pct": " 1/400"}, {**QUIVER, "delay_cut_per_pct": "1/3"}, {**QUIVER, "delay_cut_per_pct": "1/60"},
        {**QUIVER, "delay_cut_per_pct": None},
        {**QUIVER, "delay_cut_per_pct": "2/800"},  # (not in lowest terms: the bundle carries the text as it is, and the browser reads a reduced fraction only)
        {**QUIVER, "delay_cut_per_pct": "1/1125899906842624"},  # (a terminating decimal, but not one that a profile carries exactly: no float reads back to it)
        {**QUIVER, "delay_cut_per_pct": "3/1"},  # (60 percent at three delays for each percent: more than the whole delay)
        {**QUIVER, "weight_reduction_pct": 100, "delay_cut_per_pct": "1/100"},  # (exactly the whole delay)
    ],
)
def test_the_loader_refuses_a_quiver_of_another_shape(bad):
    data = live_data()
    rule_of(data, "archery.quiver")["value"] = bad
    with pytest.raises(RulesError, match="archery.quiver"):
        Rules(data)


@pytest.mark.parametrize("value", [{**QUIVER, "weight_reduction_pct": 1}, {**QUIVER, "weight_reduction_pct": 100}, {**QUIVER, "delay_cut_per_pct": "1/800"}, {**QUIVER, "delay_cut_per_pct": "3/2000"}])
def test_the_loader_takes_a_quiver_that_cuts_part_of_the_delay_by_a_terminating_decimal(value):
    data = live_data()
    rule_of(data, "archery.quiver")["value"] = value
    cut = archery.quiver_cut(Rules(data))
    assert 0 < cut < 1 and float(cut) == float(str(float(cut)))  # (the decimal a profile carries it as is the number itself)


def test_a_rule_of_the_two_has_no_values_by_level_in_a_document_that_is_not_strict():
    data = copy.deepcopy(json.loads(frozen.RULES_FILE.read_text(encoding="utf-8")))
    data["rules"].append(copy.deepcopy(rule_of(live_data(), "archery.arrow")) | {"levels": {"55": ARROW}})
    with pytest.raises(RulesError, match="levels"):
        Rules(data)


def test_a_document_that_is_not_strict_may_hold_the_rules_and_one_that_is_strict_must():
    data = copy.deepcopy(json.loads(frozen.RULES_FILE.read_text(encoding="utf-8")))
    assert not Rules(data).has("archery.arrow")
    for rule_id in ("archery.arrow", "archery.quiver"):
        data["rules"].append(copy.deepcopy(rule_of(live_data(), rule_id)))
    assert archery.arrow_damage(Rules(data)) == 12 and archery.quiver_cut(Rules(data)) == CUT
    gone = live_data()
    gone["rules"] = [rule for rule in gone["rules"] if rule["id"] != "archery.arrow"]
    with pytest.raises(RulesError, match="archery.arrow"):
        Rules(gone)


def test_the_strict_documents_the_tests_make_from_the_frozen_one_hold_the_two_rules():
    assert {"archery.arrow", "archery.quiver"} <= set(levels.FROZEN_LACKS)
    made = Rules(levels.make_strict(json.loads(frozen.RULES_FILE.read_text(encoding="utf-8"))))
    assert made.strict and archery.arrow_damage(made) == 12


# ---- the rules and the catalog ----------------------------------------------------------------------------------------------------------------------------------


def test_the_live_rules_agree_with_the_live_catalog():
    archery.check(LIVE, catalog().values())  # (raises, and says what is wrong)
    arrow, quiver = catalog()[ARROW["item"]], catalog()[QUIVER["item"]]
    assert arrow["name"] == ARROW["name"] and arrow["slots"] == ["AMMO"] and arrow["weapon"]["dmg"] == ARROW["dmg"]
    assert quiver["name"] == QUIVER["name"] and quiver["evidence"]["level"] != "hidden"


def altered(key: str, **changes):
    """The live catalog with the item ``key`` changed (a copy)."""
    items = [copy.deepcopy(item) for item in catalog().values()]
    for item in items:
        if item["key"] == key:
            item.update(changes)
    return items


def test_the_check_refuses_an_arrow_that_is_not_in_the_catalog():
    items = [item for item in catalog().values() if item["key"] != ARROW["item"]]
    with pytest.raises(ValueError, match="w34712.*not in the catalog"):
        archery.check(LIVE, items)


@pytest.mark.parametrize("slots", [["RANGE", "AMMO"], ["RANGE"], ["PRIMARY"], []])
def test_the_check_refuses_an_arrow_that_is_not_an_ammunition_only_item(slots):
    with pytest.raises(ValueError, match="ammunition"):
        archery.check(LIVE, altered(ARROW["item"], slots=slots))


def test_the_check_refuses_an_arrow_whose_damage_or_name_differs_from_the_catalogs():
    weapon = {**catalog()[ARROW["item"]]["weapon"], "dmg": 13}
    with pytest.raises(ValueError, match="damage"):
        archery.check(LIVE, altered(ARROW["item"], weapon=weapon))
    with pytest.raises(ValueError, match="damage"):
        archery.check(LIVE, altered(ARROW["item"], weapon=None))
    with pytest.raises(ValueError, match="name"):
        archery.check(LIVE, altered(ARROW["item"], name="Shardwing Arrows"))


def test_the_check_refuses_an_arrow_with_no_live_source():
    hidden = {**catalog()[ARROW["item"]]["evidence"], "level": "hidden"}
    with pytest.raises(ValueError, match="live source"):
        archery.check(LIVE, altered(ARROW["item"], evidence=hidden))


def test_the_check_refuses_a_quiver_that_is_not_in_the_catalog_or_has_no_live_source_or_another_name():
    items = [item for item in catalog().values() if item["key"] != QUIVER["item"]]
    with pytest.raises(ValueError, match="w53148.*not in the catalog"):
        archery.check(LIVE, items)
    hidden = {**catalog()[QUIVER["item"]]["evidence"], "level": "hidden"}
    with pytest.raises(ValueError, match="live source"):
        archery.check(LIVE, altered(QUIVER["item"], evidence=hidden))
    with pytest.raises(ValueError, match="name"):
        archery.check(LIVE, altered(QUIVER["item"], name="Fleeting Quivers"))


def test_the_check_is_for_a_document_that_has_the_rules_and_passes_one_that_has_not():
    archery.check(FROZEN, [])  # (nothing to hold to the catalog)
    archery.check(None, [])


def is_live(item: dict) -> bool:
    """An item with a live source that a default kit may hold: its evidence level is not hidden, and no reason of it says it is no item for a kit (a temporary one, a quest hand-in) or is deity-locked."""
    codes = {reason["code"] for reason in item["evidence"]["reasons"]}
    return item["evidence"]["level"] != "hidden" and not codes & {"not-for-bis", "not-for-default-kits"}


def test_no_ammunition_only_item_with_a_live_source_has_more_damage_than_the_assumed_arrow():
    """A fact about the live catalog: the rule names the arrow of the highest damage, and this holds it to that when an arrow with a live source and more damage comes in."""
    arrows = [item for item in catalog().values() if item["slots"] == ["AMMO"] and is_live(item) and (item.get("weapon") or {}).get("dmg") is not None]
    assert len(arrows) > 30 and ARROW["item"] in {item["key"] for item in arrows}
    best = max(item["weapon"]["dmg"] for item in arrows)
    assert best == ARROW["dmg"], [item["key"] for item in arrows if item["weapon"]["dmg"] > ARROW["dmg"]]


def classes_of(item: dict) -> set[str]:
    return set(CLASS_CODES) if "ALL" in item["classes"] else set(item["classes"])


def test_every_class_that_can_use_a_live_bow_can_use_the_assumed_arrow():
    """A fact about the live catalog: a kit of a trio is given the arrow whichever class shoots, so the arrow must fit every class that can equip a bow."""
    bows = [
        item for item in catalog().values()
        if ((item.get("weapon") or {}).get("skill") or "").casefold() == weapons.BOW_SKILL.casefold() and "RANGE" in item["slots"] and is_live(item)
    ]  # fmt: skip
    shooters = set().union(*(classes_of(item) for item in bows))
    assert "RNG" in shooters and len(bows) > 10
    assert shooters <= classes_of(catalog()[ARROW["item"]]), sorted(shooters - classes_of(catalog()[ARROW["item"]]))


# ---- the score of a bow ---------------------------------------------------------------------------------------------------------------------------------------


# (the bow's damage at the tier by the model's own tier rules: +10 is the damage plus a tenth of it for each of ten tiers, +11 that at tier 11 and a fifth of the untiered damage as well)
@pytest.mark.parametrize(
    ("key", "tier", "damage", "delay"),
    [
        (WINDSTRIKER, 0, 45, 60), (WINDSTRIKER, 10, 90, 60), (WINDSTRIKER, 11, 103, 60),
        (WIND_SABER, 0, 13, 22), (WIND_SABER, 10, 26, 22), (WIND_SABER, 11, 30, 22),
    ],
)  # fmt: skip
def test_a_bow_shot_counts_the_arrow_and_the_quiver_at_every_tier(key, tier, damage, delay):
    vec = bow_vec(key, tier)
    assert vec.weapon.dmg == damage and vec.weapon.delay == delay  # the numbers of the pins, by the model's own tier rule
    expected = F(damage + 12, delay) * FACTOR  # at haste 0 and a factor of 1
    assert weapons.damage_index_exact(vec, "range", "ranged", 0, ranged_factor=1, arrow_dmg=12, quiver_cut=CUT) == expected
    at_the_tier = F(damage + SHARDWING[tier], delay) * FACTOR  # (the arrow has the tier of the bow: 12 at +0, 24 at +10, 25 at +11)
    assert weapons.damage_index_exact(vec, "range", "ranged", 0, LIVE) == at_the_tier  # (read from the rules)
    assert weapons.damage_index(vec, "range", "ranged", 0, LIVE) == float(at_the_tier)
    assert fm.weapon_index(vec.weapon, "RANGE", "ranged", 0, 1, 1, 55, arrow_dmg=12, quiver_cut=CUT) == expected


def test_the_pins_of_the_two_bows():
    expect = {(WINDSTRIKER, 0): F(19, 17), (WINDSTRIKER, 10): F(2), (WINDSTRIKER, 11): F(115, 51), (WIND_SABER, 10): F(380, 187), (WIND_SABER, 11): F(420, 187)}
    for (key, tier), value in expect.items():  # (an arrow of 12 at every tier, which a profile of an untiered arrow gives: the pins as they were)
        assert weapons.damage_index_exact(bow_vec(key, tier), "range", "ranged", 0, LIVE, arrow_dmg=12) == value, (key, tier)
    tiered = {(WINDSTRIKER, 0): F(19, 17), (WINDSTRIKER, 10): F(38, 17), (WINDSTRIKER, 11): F(128, 51), (WIND_SABER, 10): F(500, 187), (WIND_SABER, 11): F(50, 17)}  # (the arrow of the bow's tier: 24 at +10, 25 at +11)
    for (key, tier), value in tiered.items():
        assert weapons.damage_index_exact(bow_vec(key, tier), "range", "ranged", 0, LIVE) == value, (key, tier)
    assert F(57, 60) * F(20, 17) == F(19, 17) and F(102, 60) * F(20, 17) == 2 and F(115, 60) * F(20, 17) == F(115, 51)  # (the arithmetic of the pins: the damage at the tier plus 12, over the delay, over 17 twentieths)
    assert F(38, 22) * F(20, 17) == F(380, 187) and F(42, 22) * F(20, 17) == F(420, 187)


def test_the_haste_and_the_factor_multiply_the_shot_and_the_quiver_is_a_factor_of_its_own_on_all_of_it():
    vec = bow_vec(WINDSTRIKER, 10)
    for haste in (0, 25, 75):
        index = weapons.damage_index_exact(vec, "range", "ranged", haste, ranged_factor=F(3, 4), arrow_dmg=12, quiver_cut=CUT)
        assert index == F(102, 60) * (1 + F(haste, 100)) * FACTOR * F(3, 4)
    only_the_arrow = weapons.damage_index_exact(vec, "range", "ranged", 0, ranged_factor=1, arrow_dmg=12, quiver_cut=0)
    only_the_quiver = weapons.damage_index_exact(vec, "range", "ranged", 0, ranged_factor=1, arrow_dmg=0, quiver_cut=CUT)
    assert only_the_arrow == F(102, 60) and only_the_quiver == F(90, 60) * FACTOR


def test_the_quiver_is_outside_the_haste_cap_and_independent_of_the_haste_the_kit_counts():
    bow = invented_bow("it-bow", 60, 60)
    boots = make_item("it-boots", {"FEET"}, haste=100)
    kit = kit_of(range=bow, feet=boots)
    capped = eval_profile(haste_cap=75, arrow_dmg=0, quiver_cut=CUT, weights={"DMG": 600})
    counted = evaluate_truthful(capped, kit, setup="ranged").parts["WEAPON"]
    assert counted == 600 * F(60, 60) * F(175, 100) * FACTOR  # the cap holds the haste of the boots to 75, and the quiver's cut of the delay comes after it (the client's swing timer)
    with_spell = eval_profile(haste_cap=75, arrow_dmg=0, quiver_cut=CUT, weights={"DMG": 600}, buff_totals={"HASTE": 50})
    assert evaluate_truthful(with_spell, kit, setup="ranged").parts["WEAPON"] == counted  # (50 from a spell and 100 from the boots count 75 as well: the quiver changes with neither)


STANCE = F(21, 10)  # the swing factor of the live rules' Berserker stance


@pytest.mark.parametrize(
    ("dmg", "delay", "haste", "swing", "expected"),
    [
        (60, 60, 0, 1, F(24, 17)),  # 72 / (60 x 17/20): no floor, outside the stance
        (60, 60, 0, STANCE, F(252, 85)),  # 72 / (51 / 21/10): the stance divides the timer before the quiver's cut; the timer is 24.3 tenths, above the floor
        (30, 15, 25, 1, F(70, 17)),  # 42 / (12.75 / 1.25): a quick bow at a haste of 25, the timer is 10.2, above the floor
        (30, 15, 25, STANCE, F(6)),  # the same bow in the stance: the timer would be 4.86, the floor of 7 tenths holds it, 42 / 7
        (20, 8, 100, 1, F(32, 7)),  # a bow of delay 8 at haste 100 meets the floor outside the stance as well: 3.4 tenths, held to 7 (without the floor it would score 32 / 3.4)
    ],
)
def test_a_bows_timer_takes_the_stance_before_the_quiver_and_is_never_under_seven_tenths_of_a_second(dmg, delay, haste, swing, expected):
    """The client's timer: the delay over the haste and the stance's factor, then the quiver's cut, then never under 0.7 seconds. The model of the weapons, the formula of the evaluator and the
    whole evaluation say the same; the browser's port holds the same pins (tests-js/archery.test.mjs)."""
    vec = make_item("it-pin", ("RANGE",), classes=("RNG",), weapon=WeaponVec("Archery", dmg, delay, None, False))
    assert weapons.damage_index_exact(vec, "range", "ranged", haste, ranged_factor=1, arrow_dmg=12, quiver_cut=CUT, swing_factor=swing) == expected
    assert fm.weapon_index(vec.weapon, "RANGE", "ranged", haste, 1, 1, 55, arrow_dmg=12, quiver_cut=CUT, swing_factor=swing) == expected
    stance = None if swing == 1 else {"swing_factor": swing, "agi_share": 0}
    profile = eval_profile(arrow_dmg=12, quiver_cut=CUT, weights={"DMG": 600}, stance=stance)
    assert fm.evaluate(profile, kit_of(range=vec), setup="ranged", haste_assumed=haste).parts["WEAPON"] == 600 * expected


def test_the_truthful_evaluation_holds_a_bow_to_the_floor_at_the_haste_the_kit_counts():
    """The weapon part is no longer a value at 0 haste times 1 + haste / 100 once the floor of 0.7 seconds binds: Wind Saber +10 (26 in 22, an arrow of 12) in the stance, in a kit that counts a
    haste of 51, shoots at 38 / 7 and not at 6.44, and does not beat Windstriker's 6.342 (the runner-ups of the precompute value a kit with this, and a false win aborts the run)."""
    stance = {"swing_factor": STANCE, "agi_share": 0}
    profile = eval_profile(arrow_dmg=12, quiver_cut=CUT, weights={"DMG": 600}, stance=stance, haste_cap=85)
    saber = invented_bow("it-saber", 26, 22)
    boots = make_item("it-boots", {"FEET"}, haste=51)
    kit = kit_of(range=saber, feet=boots)
    truthful = evaluate_truthful(profile, kit, setup="ranged")
    assert truthful.totals["haste"]["counted"] == 51
    assert truthful.parts["WEAPON"] == 600 * F(38, 7)  # (the timer at haste 51 is 5.9 tenths: the floor holds it to 7)
    assert truthful.parts["WEAPON"] == fm.evaluate(profile, kit, setup="ranged", haste_assumed=51).parts["WEAPON"]
    assert truthful.F == fm.evaluate(profile, kit, setup="ranged", haste_assumed=51).F
    quick = invented_bow("it-quick", 102, 60)  # (Windstriker's shot, 6.342 at this haste)
    assert evaluate_truthful(profile, kit_of(range=quick, feet=boots), setup="ranged").parts["WEAPON"] > truthful.parts["WEAPON"]


def test_the_floor_of_a_swing_holds_every_bow_and_the_two_copies_of_it_agree():
    assert weapons.SWING_FLOOR == fm._SWING_FLOOR == F(7)  # noqa: SLF001
    vec = make_item("it-fast", ("RANGE",), classes=("RNG",), weapon=WeaponVec("Archery", 20, 8, None, False))
    assert weapons.damage_index_exact(vec, "range", "ranged", 100) == F(20, 7)  # (no rules: no arrow, no quiver, and the floor all the same)
    assert weapons.damage_index_exact(vec, "range", "ranged", 0) == F(20, 8)


def test_the_stance_does_not_move_a_bow_in_a_hand_or_a_setup_that_is_not_the_bow():
    sword = make_item("it-sword", ("PRIMARY", "SECONDARY"), weapon=WeaponVec("1H Slashing", 20, 20, None, False))
    for hand in ("primary", "secondary"):
        plain = weapons.damage_index_exact(sword, hand, "dw", 25, ranged_factor=1, dw_factor=1)
        assert weapons.damage_index_exact(sword, hand, "dw", 25, ranged_factor=1, dw_factor=1, swing_factor=STANCE) == plain * STANCE  # (the hands keep the factor they had)


def test_a_call_with_no_rules_and_a_document_without_the_rules_score_a_bow_as_they_always_did():
    for key, tier in ((WINDSTRIKER, 0), (WINDSTRIKER, 10), (WIND_SABER, 11)):
        vec = bow_vec(key, tier)
        old = F(vec.weapon.dmg, vec.weapon.delay)
        assert weapons.damage_index_exact(vec, "range", "ranged", 0) == old
        assert weapons.damage_index_exact(vec, "range", "ranged", 0, FROZEN) == old
        assert weapons.damage_index_exact(vec, "range", "ranged", 20, ranged_factor=F(3, 2)) == old * F(6, 5) * F(3, 2)
        assert fm.weapon_index(vec.weapon, "RANGE", "ranged", 0, 1) == old
        assert fm.weapon_index(vec.weapon, "RANGE", "ranged", 0, 1, 1, 55) == old


def test_a_given_arrow_or_quiver_wins_over_the_rules():
    vec = bow_vec(WINDSTRIKER, 0)
    assert weapons.damage_index_exact(vec, "range", "ranged", 0, LIVE, arrow_dmg=0, quiver_cut=0) == F(45, 60)
    assert weapons.damage_index_exact(vec, "range", "ranged", 0, LIVE, arrow_dmg=5, quiver_cut=0) == F(50, 60)


def test_only_a_bow_in_the_range_place_of_the_bow_setup_counts_the_arrow_and_the_quiver():
    vec = bow_vec(WINDSTRIKER, 0)
    dart = make_item("it-dart", {"RANGE"}, weapon=WeaponVec("Throwing", 20, 30, None, False))
    sword = make_item("it-sword", {"PRIMARY", "SECONDARY"}, weapon=WeaponVec("1H Slashing", 20, 30, None, False))
    arrows = {"arrow_dmg": 12, "quiver_cut": CUT}
    for hand in ("primary", "secondary"):  # the hands of the bow setup score nothing, with the arrow or without
        assert weapons.damage_index_exact(vec, hand, "ranged", 10, **arrows) == 0
        assert weapons.damage_index_exact(sword, hand, "ranged", 10, **arrows) == 0
    assert weapons.damage_index_exact(dart, "range", "ranged", 10, **arrows) == 0  # a thrown weapon is no bow
    for setup in ("1h-shield", "2h", "dw", "stick"):
        assert weapons.damage_index_exact(vec, "range", setup, 10, **arrows) == 0  # the range place scores in no other setup
    for setup, hand in (("1h-shield", "primary"), ("dw", "primary"), ("dw", "secondary")):  # the hands that swing score what they did
        plain = weapons.damage_index_exact(sword, hand, setup, 10, dw_factor=F(3, 4), level=55)
        assert weapons.damage_index_exact(sword, hand, setup, 10, dw_factor=F(3, 4), level=55, **arrows) == plain != 0
    assert fm.weapon_index(dart.weapon, "RANGE", "ranged", 10, 1, 1, 55, **arrows) == 0
    assert fm.weapon_index(sword.weapon, "PRIMARY", "dw", 10, F(3, 4), 1, 55, **arrows) == fm.weapon_index(sword.weapon, "PRIMARY", "dw", 10, F(3, 4), 1, 55)


def test_the_evaluator_scores_the_shot_with_the_arrow_and_the_quiver_of_its_profile():
    bow = bow_vec(WINDSTRIKER, 10)
    kit = kit_of(range=bow)
    plain = evaluate(eval_profile(), kit, setup="ranged", haste_assumed=20).parts["WEAPON"]
    assert plain == 600 * F(90, 60) * F(6, 5)  # a profile that says nothing of them: the shot as it was
    shot = evaluate(eval_profile(arrow_dmg=12, quiver_cut=CUT), kit, setup="ranged", haste_assumed=20).parts["WEAPON"]
    assert shot == 600 * F(102, 60) * F(6, 5) * FACTOR
    assert evaluate(eval_profile(arrow_dmg=12, quiver_cut=CUT, ranged_factor=2), kit, setup="ranged", haste_assumed=20).parts["WEAPON"] == 2 * shot
    for setup in ("stick", "2h", "dw", "1h-shield"):
        assert evaluate(eval_profile(arrow_dmg=12, quiver_cut=CUT), kit, setup=setup, haste_assumed=20).parts["WEAPON"] == 0


@pytest.mark.parametrize("name", ["arrow_dmg", "quiver_cut"])
def test_an_arrow_or_a_quiver_below_zero_is_refused(name):
    with pytest.raises(ValueError, match=name):
        eval_profile(**{name: -1})


@pytest.mark.parametrize("cut", [1, F(3, 2), 2])
def test_a_quiver_that_cuts_the_whole_delay_or_more_is_refused(cut):
    with pytest.raises(ValueError, match="quiver_cut"):
        eval_profile(quiver_cut=cut)


# ---- the profile ----------------------------------------------------------------------------------------------------------------------------------------------


def a_profile(tables, role="ranged"):
    bow = make_item("it-bow", {"RANGE"}, classes=("RNG",), weapon=WeaponVec("Archery", 20, 40, None, False))
    return make_profile("HUM", ("RNG", "WAR", "CLR"), tables.rules.get("level.current"), role, None, None, tables, items=[bow])


def test_a_profile_made_under_the_live_rules_carries_the_arrow_and_the_quiver_and_reads_back():
    live = a_profile(tables_module.load())
    assert (live.arrow_dmg, live.quiver_cut) == (12, 0.15)  # (the cut as the decimal it is: 3/20 is written 0.15, and the readers take that text for 3/20)
    assert live.to_dict()["arrow_dmg"] == 12 and live.to_dict()["quiver_cut"] == 0.15
    assert Profile.from_json(live.to_json()) == live
    assert (live.eval_profile.arrow_dmg, live.eval_profile.quiver_cut) == (12, CUT)
    names = list(live.to_dict())
    assert names.index("arrow_dmg") > names.index("ranged_factor") and names[-1] == "quiver_cut"


def test_a_profile_made_under_the_frozen_rules_has_neither_and_its_text_is_what_it_was():
    old = a_profile(frozen.tables())
    assert (old.arrow_dmg, old.quiver_cut) == (0, 0)
    assert "arrow_dmg" not in old.to_dict() and "quiver_cut" not in old.to_dict() and "arrow" not in old.to_json() and "quiver" not in old.to_json()
    assert Profile.from_json(old.to_json()) == old
    assert (old.eval_profile.arrow_dmg, old.eval_profile.quiver_cut) == (0, 0)


def test_the_two_fields_are_read_back_only_when_both_or_neither_is_there_and_are_never_negative():
    live = a_profile(tables_module.load())
    for name in ("arrow_dmg", "quiver_cut"):
        with pytest.raises(ValueError, match=name):
            Profile.from_dict({**live.to_dict(), name: -1})
    with pytest.raises(ValueError, match="quiver_cut"):
        Profile.from_dict({**live.to_dict(), "quiver_cut": 1})  # (a quiver that cuts the whole delay)
    only = {key: value for key, value in live.to_dict().items() if key != "quiver_cut"}
    assert Profile.from_dict(only).quiver_cut == 0  # (a text that has no quiver has none)


def test_the_profile_of_every_role_has_the_arrow_and_the_quiver_but_only_the_bow_setup_scores_them():
    tables = tables_module.load()
    for role in ("tank", "melee"):
        prof = a_profile(tables, role)
        assert (prof.arrow_dmg, prof.quiver_cut) == (12, 0.15) and "ranged" in prof.setups


# ---- the solver -----------------------------------------------------------------------------------------------------------------------------------------------


def best(items, prof, haste=0):
    milp = build_milp(prof, items, "ranged", None, BuildOptions(any_rule="explicit", haste_assumed=haste))
    solution = solve(milp)
    return solution, [item.key for item in solution.kit if item is not None]


def test_the_arrow_can_change_which_bow_is_best_and_the_solve_is_the_evaluators():
    windstriker, saber = bow_vec(WINDSTRIKER, 0), bow_vec(WIND_SABER, 0)
    for haste in (0, 25):
        before, kit = best([windstriker, saber], eval_profile(), haste)
        assert kit == [WINDSTRIKER]  # 45 over 60 against 13 over 22
        after, kit = best([windstriker, saber], eval_profile(arrow_dmg=12, quiver_cut=CUT), haste)
        assert kit == [WIND_SABER]  # (13 + 12) over 22 against (45 + 12) over 60
        expected = 600 * F(25, 22) * (1 + F(haste, 100)) * FACTOR
        assert after.breakdown.parts["WEAPON"] == expected
        assert abs(float(after.breakdown.F) - after.model_F) < 1e-6
        assert before.breakdown.parts["WEAPON"] == 600 * F(45, 60) * (1 + F(haste, 100))


class MeleeProfile(EvalProfile):
    """An evaluator profile of the Melee damage build: the rule ``haste.wear_best`` holds that build to one haste, and the prune asks the profile for its build."""

    role = "melee"


def melee_profile(**changes) -> EvalProfile:
    base = eval_profile(**changes)
    return MeleeProfile(**{field.name: getattr(base, field.name) for field in dataclasses.fields(base) if field.init})


HELD = BuildOptions(any_rule="explicit", haste_assumed=0, wear_best_haste=frozenset({"melee"}))


def test_the_pruning_ranks_the_bows_by_the_shot_it_scores():
    long_shot, quick_shot = invented_bow("it-long", 45, 60), invented_bow("it-quick", 13, 22)  # (the numbers of the two bows, with no stats: each is dropped by the other under one of the measures)
    kept_before = {item.key for item in prune([long_shot, quick_shot], melee_profile(), 0, "ranged", None, HELD)}
    kept_after = {item.key for item in prune([long_shot, quick_shot], melee_profile(arrow_dmg=12, quiver_cut=CUT), 0, "ranged", None, HELD)}
    assert kept_before == {"it-long"} and kept_after == {"it-quick"}


def test_a_held_build_with_an_optional_haste_spell_is_solved_at_several_hastes_so_the_pruning_keeps_both_bows_and_loses_nothing():
    """The rule ``haste.wear_best`` holds the worn haste, not the spell: with a haste spell on offer the scenario is solved at the haste with it and at the haste without it, so the order of two bows at the
    top haste is not the order the solve needs. Held melee profile, a slow bow (100 in 30) and a quick one (30 in 8), a haste spell of 50 that excludes a spell of hit points: with the haste the slow bow
    scores more, without it the quick one does, and the hit points beside the quick one are worth more than the haste beside the slow one."""
    slow, quick = invented_bow("it-slow", 100, 30), invented_bow("it-quick", 30, 8)
    buffset = make_buffset(optional=[make_buff(1, haste=50), make_buff(2, HP=1000)], conflicts=[(1, 2)])
    options = BuildOptions(any_rule="explicit", wear_best_haste=frozenset({"melee"}))
    prof = melee_profile(weights={"HP": 1, "DMG": 600})
    pool = [slow, quick]
    kept = prune(pool, prof, 0, "ranged", buffset, options)
    assert {item.key for item in kept} == {"it-slow", "it-quick"}
    full, pruned = solve_scenario(prof, pool, "ranged", buffset, options), solve_scenario(prof, kept, "ranged", buffset, options)
    assert full.solution.F == pruned.solution.F and [item.key for item in full.solution.kit if item is not None] == ["it-quick"]  # (the pruned pool's optimum is the unpruned one)
    # with no spell on offer either, the haste of the solve is the one the best kit counts, which the pruning cannot see (it takes the best piece of the pool): both bows stay; only a haste that is fixed ranks them
    assert {item.key for item in prune(pool, prof, 0, "ranged", make_buffset(optional=[make_buff(2, HP=1000)]), options)} == {"it-slow", "it-quick"}
    fixed = dataclasses.replace(options, haste_assumed=50)
    assert len({item.key for item in prune(pool, prof, 0, "ranged", make_buffset(optional=[make_buff(2, HP=1000)]), fixed)}) == 1


def test_a_haste_that_no_kit_can_wear_does_not_decide_the_order_of_the_bows():
    """The prune ranks the bows at the haste it can see in the pool, and a piece that no kit can wear (a non-piercer that fits only the main hand, where the requirement of a piercer there holds) raises it to a
    haste that is not the one the solve counts: the Wind Saber (26 in 22) is dropped for the Windstriker (90 in 60) at the 85 the piece brings, and wins at the 25 the kit can count. With no haste fixed the solve
    works out its own, so no bow replaces another."""
    stance = {"swing_factor": STANCE, "agi_share": 0}
    prof = melee_profile(arrow_dmg=12, quiver_cut=CUT, stance=stance, haste_cap=85, weights={"HP": 1, "DMG": 600})
    saber, striker = invented_bow("it-saber", 26, 22), invented_bow("it-striker", 90, 60)
    dagger = make_item("it-dagger", {"PRIMARY"}, weapon=WeaponVec("1H Piercing", 10, 30, None, False), haste=25)
    club = make_item("it-club", {"PRIMARY"}, weapon=WeaponVec("1H Blunt", 10, 30, None, False), haste=85)  # (a non-piercer that fits the main hand only: no kit wears it with the requirement)
    options = BuildOptions(any_rule="explicit", wear_best_haste=frozenset({"melee"}), backstab="main")
    kept = {item.key for item in prune([saber, striker, dagger, club], prof, 0, "ranged", None, options)}
    assert {"it-saber", "it-striker"} <= kept

def test_the_order_of_two_bows_depends_on_the_haste_once_the_floor_binds_so_pruning_is_exact_only_for_a_build_held_to_one_haste():
    """The timer of a shot is the delay over the haste, never under 7 tenths of a second, so a quick bow that the floor holds beats a slow one at a low haste and loses to it at a high one: the order of two bows is not
    the same at every haste. A build held to the rule ``haste.wear_best`` that is given its haste (``options.haste_assumed``) is solved at that one haste, so the ranks taken at it are the order the solve scores
    and the pruning is exact; any other scenario counts a haste of its own (a program works it out, and an optional haste spell changes it), and keeps every bow."""
    slow, quick = invented_bow("it-slow", 100, 100), invented_bow("it-quick", 20, 10)
    for haste, better in ((0, quick), (200, slow)):
        index = {item.key: weapons.damage_index_exact(item, "range", "ranged", haste) for item in (slow, quick)}
        assert index[better.key] == max(index.values()) and len(set(index.values())) == 2, haste  # (the order flips: 1 against 2 at haste 0, 3 against 20/7 at haste 200)
    not_held = BuildOptions(any_rule="explicit", haste_assumed=200)
    for haste, expected in ((0, {"it-quick"}), (200, {"it-slow"})):
        held = dataclasses.replace(HELD, haste_assumed=haste)
        assert {item.key for item in prune([slow, quick], melee_profile(), 0, "ranged", None, held)} == expected  # (a held build: the ranks at its one haste decide)
    assert {item.key for item in prune([slow, quick], eval_profile(), 0, "ranged", None, not_held)} == {"it-slow", "it-quick"}  # (not held: no bow replaces another)
    assert {item.key for item in prune([slow], eval_profile(), 0, "ranged", None, not_held)} == {"it-slow"}


# ---- the report of what changed between two releases ------------------------------------------------------------------------------------------------------------


def test_a_change_of_the_arrow_or_the_quiver_explains_a_pick_of_the_bow_setup_alone():
    from trioforge.reports import results_diff

    classes = frozenset({"RNG", "WAR", "CLR"})
    for rule in ("archery.arrow", "archery.quiver"):
        assert results_diff.rule_in_pick(rule, results_diff.Scope(classes, "HUM", 10, "ranged"))
        assert results_diff.rule_in_pick(rule, results_diff.Scope(classes))  # (a record that does not say its setup may be one of the bow's)
        for setup in ("1h-shield", "2h", "dw", "stick"):
            assert not results_diff.rule_in_pick(rule, results_diff.Scope(classes, "HUM", 10, setup)), (rule, setup)
