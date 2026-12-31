"""The assumed arrow has the tier of the bow that shoots it (the rule ``archery.arrow``, ``tier`` ``bow``).

``arrow(n) = dmg + dmg * n * pct // 100`` (``pct`` is ``tier.weapon_damage_pct``; no minimum step and no Amplification term at the top tier, because the client's weapon term needs a delay and an arrow has none): Shardwing Arrow
(12) is 12, 13, 14, 15, 16, 18, 19, 20, 21, 22, 24, 25 for +0 to +11. The tier is the bow's own (``ItemVec.tier``): in a published kit the kit's tier, in the Upgrade tab and the mote list the tier of the bow in the range place, and
a bow that cannot be upgraded says the tier of the kit it is worn in. Every number here is worked out by hand from that formula and written down, never taken from the code under test.
"""

from __future__ import annotations

import copy
import dataclasses
import json
from fractions import Fraction as F
from pathlib import Path

import pytest
from test_archery import CUT, FACTOR, NAKED, POOLS, eval_profile, invented_bow, kit_of, live_data, rule_of

import frozen
from solver_helpers import make_item
from trioforge import rules as rules_module
from trioforge.model import archery, formulas as fm, weapons
from trioforge.model import tables as tables_module
from trioforge.model.formulas import EvalProfile, evaluate, evaluate_truthful
from trioforge.model.items import SLOT_INSTANCES, WeaponVec
from trioforge.model.profile import Profile, make_profile
from trioforge.rules import Rules, RulesError
from trioforge.solver.haste import solve_scenario
from trioforge.solver.model import BuildOptions, LevelPrograms, build_milp
from trioforge.solver.prune import prune
from trioforge.solver.solve import solve

REPO = Path(__file__).resolve().parents[2]
LIVE = rules_module.load()
FROZEN = frozen.rules()
SHARDWING = [12, 13, 14, 15, 16, 18, 19, 20, 21, 22, 24, 25]  # +0 to +11 (12 + 12 * n * 10 // 100)
BOW_ARROW = {"item": "w34712", "name": "Shardwing Arrow", "dmg": 12, "tier": "bow"}


def rules_with(**changes) -> Rules:
    """The live rules with the value of the arrow changed (``changes``: its terms), a document the loader reads."""
    data = live_data()
    rule_of(data, "archery.arrow")["value"] = {**BOW_ARROW, **changes}
    return Rules(data)


# ---- the rule ------------------------------------------------------------------------------------------------------------------------------------------------


def test_the_live_arrow_is_counted_at_the_tier_of_the_bow_and_its_damage_at_plus_zero_is_still_12():
    assert LIVE.get("archery.arrow") == BOW_ARROW
    assert archery.arrow_damage(LIVE) == 12 and LIVE.seal("archery.arrow") == "model"
    refs = [(entry["kind"], entry["ref"]) for entry in LIVE.sources("archery.arrow")]
    assert ("url", "https://eqlwiki.com/Shardwing_Arrow") in refs and ("url", "https://eqlwiki.com/Steel_Guardian_Arrows") in refs and ("private-player", "maintainer's private observation") in refs


def test_the_loader_takes_the_two_terms_untiered_and_bow_and_no_other():
    assert rules_with(tier="bow").get("archery.arrow")["tier"] == "bow"
    assert rules_with(tier="untiered").get("archery.arrow")["tier"] == "untiered"
    for bad in ("fixed", "+10", "", 0, None, "Bow"):
        with pytest.raises(RulesError, match="archery.arrow"):
            rules_with(tier=bad)


def test_the_note_of_a_rule_with_a_private_source_has_no_digit():
    notes = rule_of(live_data(), "archery.arrow")["notes"]
    assert not any(ch.isdigit() for ch in notes), notes  # (the loader holds a rule with a private source to it)


# ---- the number ---------------------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("tier", "damage"), list(enumerate(SHARDWING)))
def test_the_shardwing_arrow_is_the_twelve_numbers_of_the_ruling_at_each_tier(tier, damage):
    assert archery.arrow_damage_at(LIVE, tier) == damage
    assert 12 + 12 * tier * 10 // 100 == damage  # (the formula, written out)


def test_the_table_holds_the_damage_of_every_tier_up_to_the_top_tier_of_the_document():
    assert archery.arrow_table(LIVE) == tuple(SHARDWING) and len(SHARDWING) == rules_module.top_tier(LIVE) + 1


def test_an_arrow_of_base_11_is_22_at_plus_10_and_23_at_plus_11_and_takes_no_fifth():
    """Mithril Champion Arrow, as the game reads it: 11 + 11 * 10 * 10 // 100 = 22 and 11 + 11 * 11 * 10 // 100 = 23. With the Amplification's weapon term it would be 25."""
    other = rules_with(dmg=11)
    assert (archery.arrow_damage_at(other, 10), archery.arrow_damage_at(other, 11)) == (22, 23)
    assert archery.arrow_table(other) == (11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 22, 23)  # (11 + 11 * n * 10 // 100)


def test_the_robustness_run_with_the_other_weapon_damage_rate_counts_the_arrow_at_that_rate():
    """Shardwing at +11 is 12 + 12 * 11 * 5 // 100 = 18 at five percent."""
    assert archery.arrow_damage_at(LIVE, 11, weapon_pct=5) == 18
    assert archery.arrow_table(LIVE, weapon_pct=5) == (12, 12, 13, 13, 14, 15, 15, 16, 16, 17, 18, 18)
    assert archery.arrow_damage_at(LIVE, 11, weapon_pct=10) == 25


def test_an_untiered_document_counts_the_same_arrow_at_every_tier_and_a_document_with_no_arrow_counts_none():
    untiered = rules_with(tier="untiered")
    assert {archery.arrow_damage_at(untiered, tier) for tier in range(12)} == {12}
    assert archery.arrow_table(untiered) == (12,) * 12
    assert {archery.arrow_damage_at(FROZEN, tier) for tier in range(11)} == {0} and archery.arrow_table(FROZEN) == (0,) * 11
    assert archery.arrow_damage_at(None, 5) == 0 and archery.arrow_table(None) == ()


def test_a_tier_that_is_no_tier_is_refused():
    for bad in (-1, 1.5, True, "4"):
        with pytest.raises(ValueError, match="tier"):
            archery.arrow_damage_at(LIVE, bad)


def test_the_check_refuses_an_arrow_whose_tier_rule_is_never():
    live_item = {"key": "w34712", "name": "Shardwing Arrow", "slots": ["AMMO"], "weapon": {"dmg": 12}, "evidence": {"level": "wiki"}}
    quiver = {"key": "w53148", "name": "Fleeting Quiver", "evidence": {"level": "wiki"}}
    archery.check(LIVE, [{**live_item, "tier_rule": "drop"}, quiver])
    archery.check(LIVE, [live_item, quiver])  # (a catalog item with no tier rule says nothing against it)
    with pytest.raises(ValueError, match="cannot be upgraded"):
        archery.check(LIVE, [{**live_item, "tier_rule": "never"}, quiver])
    archery.check(rules_with(tier="untiered"), [{**live_item, "tier_rule": "never"}, quiver])  # (an untiered arrow is counted at +0, upgradable or not)


# ---- the shot of a bow -------------------------------------------------------------------------------------------------------------------------------------


def shot(bow_damage, delay, arrow, haste=0, swing=1):
    """The shot worked out by hand: (damage + arrow) over the timer (delay x (1 - 3/20) / (haste x swing), never under 7), with the quiver's factor in the timer."""
    timer = F(delay) * (1 - CUT) / ((1 + F(haste, 100)) * swing)
    return (F(bow_damage) + arrow) / max(timer, 7)


@pytest.mark.parametrize("tier", range(12))
def test_a_bow_at_a_tier_is_paid_the_arrow_of_that_tier_by_every_index(tier):
    table = archery.arrow_table(LIVE)
    bow = make_item("bow", {"RANGE"}, classes=("RNG",), weapon=WeaponVec("Archery", 40, 60, None, False), tier=tier)
    expected = shot(40, 60, SHARDWING[tier])
    assert weapons.damage_index_exact(bow, "range", "ranged", 0, LIVE) == expected
    assert weapons.damage_index_exact(bow, "range", "ranged", 0, ranged_factor=1, arrow_dmg=12, arrow_tiers=table, quiver_cut=CUT) == expected
    assert weapons.damage_index(bow, "range", "ranged", 0, LIVE) == float(expected)
    assert fm.weapon_index(bow.weapon, "RANGE", "ranged", 0, 1, 1, 55, arrow_dmg=12, arrow_tiers=table, quiver_cut=CUT, tier=tier) == expected


def test_a_given_arrow_without_a_table_is_the_one_number_at_every_tier_as_it_was():
    bow = make_item("bow", {"RANGE"}, classes=("RNG",), weapon=WeaponVec("Archery", 40, 60, None, False), tier=11)
    assert weapons.damage_index_exact(bow, "range", "ranged", 0, ranged_factor=1, arrow_dmg=12, quiver_cut=CUT) == shot(40, 60, 12)
    assert weapons.damage_index_exact(bow, "range", "ranged", 0, ranged_factor=1, arrow_dmg=0, quiver_cut=CUT) == shot(40, 60, 0)


def test_a_mixed_kit_scores_the_arrow_of_the_bow_it_has_the_bow_at_plus_6_has_19_and_at_plus_7_has_20():
    """The Upgrade tab and the mote list value a kit whose items are at different tiers: the arrow is the bow's, whatever the rest are."""
    profile = eval_profile(arrow_dmg=12, arrow_tiers=tuple(SHARDWING), quiver_cut=CUT)
    low = make_item("bow", {"RANGE"}, classes=("RNG",), weapon=WeaponVec("Archery", 30, 22, None, False), tier=6)
    high = dataclasses.replace(low, tier=7)
    for bow, arrow in ((low, 19), (high, 20)):
        parts = evaluate(profile, kit_of(range=bow), setup="ranged", haste_assumed=0).parts["WEAPON"]
        assert parts == 600 * F(30 + arrow) / (F(22) * (1 - CUT)), (bow.tier, arrow)  # (the timer 18.7 is over the floor of 7)
    other = evaluate(profile, kit_of(range=low, head=make_item("cap", {"HEAD"}, tier=11)), setup="ranged", haste_assumed=0).parts["WEAPON"]
    assert other == 600 * F(30 + 19) / (F(22) * (1 - CUT))  # (a cap at +11 in the kit changes nothing about the bow's arrow)


def test_a_bow_that_cannot_be_upgraded_has_the_tier_of_the_kit_it_is_worn_in_and_so_the_arrow_of_it():
    """At +11 the arrow is 25, whatever tier the bow's own numbers are at (its numbers are its +0 ones: ``ItemVec.tier`` is the kit's)."""
    from trioforge.model.items import at_tier

    record = {
        "key": "wnever", "name": "Invented Fixed Bow", "slots": ["RANGE"], "classes": ["RNG"], "races": ["ALL"], "deity": None, "flags": [], "stats": {}, "sv": {}, "weight": 1.0,
        "item_type": None, "weapon": {"skill": "Archery", "dmg": 30, "delay": 22, "bonus": None}, "tier_rule": "never",
    }  # fmt: skip
    bow = at_tier(record, 11, LIVE)
    assert (bow.tier, bow.weapon.dmg) == (11, 30)  # (the +0 damage, in a kit of +11)
    assert weapons.damage_index_exact(bow, "range", "ranged", 0, LIVE) == shot(30, 22, 25)


def test_the_floor_of_seven_tenths_still_holds_the_shot_after_the_arrow_of_the_tier():
    """Wind Saber at +11 (30/22, haste 57, the Berserker's 21/10): the timer 22 x 17/20 / (157/100 x 21/10) is 5.67 tenths, so the floor of 7 holds it: (30 + 25) / 7 = 55/7."""
    bow = make_item("saber", {"RANGE"}, classes=("RNG",), weapon=WeaponVec("Archery", 30, 22, None, False), tier=11)
    assert weapons.damage_index_exact(bow, "range", "ranged", 57, LIVE, swing_factor=F(21, 10), ranged_factor=1) == F(55, 7)


# ---- the table of the ruling: the stance, the quiver and the arrow of +11 ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("dmg", "delay", "haste", "swing", "expected"),
    [
        (30, 22, 0, 1, F(50, 17)),  # Wind Saber at +11, no haste, no stance: (30 + 25) / (22 x 17/20) = 55 / 18.7 = 2.941, which is 50/17
        (103, 60, 0, 1, F(128, 51)),
        (117, 70, 0, 1, F(284, 119)),
        (30, 22, 57, 1, F(157, 34)),
        (103, 60, 57, 1, F(5024, 1275)),
        (117, 70, 57, 1, F(11147, 2975)),
        (30, 22, 57, F(21, 10), F(55, 7)),  # on the floor
        (103, 60, 57, F(21, 10), F(17584, 2125)),
        (117, 70, 57, F(21, 10), F(33441, 4250)),
        (30, 22, 85, F(21, 10), F(55, 7)),
        (103, 60, 85, F(21, 10), F(4144, 425)),
        (117, 70, 85, F(21, 10), F(7881, 850)),
    ],
)
def test_the_table_of_the_ruling_for_the_three_bows_at_plus_11_with_the_arrow_of_plus_11(dmg, delay, haste, swing, expected):
    """The values of the ruling's table (with a ranged factor of 1): the arrow is 25 at +11, the quiver cuts 3/20 of the delay, the floor is 7 tenths."""
    bow = make_item("b", {"RANGE"}, classes=("RNG",), weapon=WeaponVec("Archery", dmg, delay, None, False), tier=11)
    assert weapons.damage_index_exact(bow, "range", "ranged", haste, LIVE, swing_factor=swing, ranged_factor=1) == expected


# ---- the profile -----------------------------------------------------------------------------------------------------------------------------------------------


def a_profile(tables, role="ranged"):
    bow = make_item("it-bow", {"RANGE"}, classes=("RNG",), weapon=WeaponVec("Archery", 20, 40, None, False))
    return make_profile("HUM", ("RNG", "WAR", "CLR"), tables.rules.get("level.current"), role, None, None, tables, items=[bow])


def test_a_profile_made_under_the_live_rules_carries_the_table_and_reads_back():
    live = a_profile(tables_module.load())
    assert live.arrow_dmg == 12 and live.arrow_tiers == tuple(SHARDWING)
    assert live.to_dict()["arrow_tiers"] == SHARDWING
    assert Profile.from_json(live.to_json()) == live and Profile.from_json(live.to_json()).arrow_tiers == tuple(SHARDWING)
    assert live.eval_profile.arrow_tiers == tuple(SHARDWING)
    names = list(live.to_dict())
    assert names.index("arrow_tiers") == names.index("arrow_dmg") + 1 and names[-1] == "quiver_cut"


def test_a_profile_under_the_frozen_rules_has_no_table_and_its_text_is_what_it_was():
    old = a_profile(frozen.tables())
    assert old.arrow_tiers == () and "arrow_tiers" not in old.to_dict() and "arrow_tiers" not in old.to_json()
    assert Profile.from_json(old.to_json()) == old


def test_a_profile_without_the_table_is_read_as_before_and_a_table_is_held_to_its_shape():
    live = a_profile(tables_module.load())
    plain = {key: value for key, value in live.to_dict().items() if key != "arrow_tiers"}
    assert Profile.from_dict(plain).arrow_tiers == ()
    for bad in ([12, -1], [12, 1.5], [12, True], "12", [[12]], [12, "13"]):
        with pytest.raises(ValueError, match="arrow_tiers"):
            Profile.from_dict({**live.to_dict(), "arrow_tiers": bad})


def test_the_profile_of_an_untiered_document_has_no_table_and_one_arrow():
    tables = dataclasses.replace(tables_module.load(), rules=rules_with(tier="untiered"))
    prof = a_profile(tables)
    assert prof.arrow_dmg == 12 and prof.arrow_tiers == ()


# ---- the robustness run with the other rate --------------------------------------------------------------------------------------------------------------


def test_the_robustness_run_with_five_percent_builds_the_arrow_with_five_percent():
    from trioforge.solver import robust

    prof = a_profile(tables_module.load())
    prof = dataclasses.replace(prof, weights={**prof.weights, "DMG": 1})
    five = [run for run in robust.describe_perturbations(prof, LIVE, setup="ranged") if run.label == "Weapon damage +5%"]
    assert len(five) == 1 and five[0].item_options == {"weapon_pct": 5}
    assert five[0].profile.arrow_tiers == (12, 12, 13, 13, 14, 15, 15, 16, 16, 17, 18, 18) and five[0].profile.arrow_tiers[11] == 18
    assert five[0].profile.arrow_dmg == 12  # (the arrow at +0 is the same at any rate)


# ---- what the pages say ----------------------------------------------------------------------------------------------------------------------------------------

STATIC = REPO / "pipeline" / "trioforge" / "site" / "static"
TRIO_JS = (STATIC / "trio.js").read_text(encoding="utf-8")
ARROW_WORDS_JS = (STATIC / "ui" / "arrow-words.js").read_text(encoding="utf-8")
TIERED_RULES = {
    "arrow": {"item": "w34712", "name": "Shardwing Arrow", "dmg": "12/1", "tier": "bow"},
    "quiver": {"item": "w53148", "name": "Fleeting Quiver", "weight_reduction_pct": "60/1", "delay_cut_per_pct": "1/400", "delay_cut": "3/20"},
}
TIERED_DOCUMENT = {"weapon_rules": TIERED_RULES, "profile_common": {"arrow_dmg": 12, "arrow_tiers": SHARDWING, "quiver_cut": 0.15}}


def book():
    from trioforge.site import content

    return content.load_rulebook(REPO / "rules" / "rules.json")


def test_the_note_names_the_arrow_at_the_tier_of_the_page_with_its_damage_there_and_says_one_arrow_is_enough():
    from trioforge.site import view

    for tier, damage in ((0, 12), (4, 16), (7, 20), (10, 24), (11, 25)):
        words = view.bow_words(TIERED_DOCUMENT, book(), tier)
        assert words.arrow == f"Shardwing Arrow at the bow's tier ({damage} damage at +{tier})", tier
    words = view.bow_words(TIERED_DOCUMENT, book(), 11)
    assert words.arrow_sep == "; one arrow is enough, arrows are not used up." and words.tiered
    assert words.arrow_data == "Shardwing Arrow|12 13 14 15 16 18 19 20 21 22 24 25"  # (the damage at every tier, for the page code to read the tier of the view from)
    assert words.quiver_data == "Fleeting Quiver|15"
    assert view.bow_words(TIERED_DOCUMENT, book(), 40).arrow.startswith("Shardwing Arrow at the bow's tier (25 damage at +40")  # (a tier past the table takes the last entry: nothing of a page asks it)


def test_an_untiered_arrow_and_a_document_without_the_table_keep_the_words_they_had():
    from trioforge.site import view

    untiered = {"weapon_rules": {**TIERED_RULES, "arrow": {**TIERED_RULES["arrow"], "tier": "untiered"}}, "profile_common": TIERED_DOCUMENT["profile_common"]}
    for document in (untiered, {"weapon_rules": TIERED_RULES}, {"weapon_rules": TIERED_RULES, "profile_common": {"arrow_dmg": 12}}):
        words = view.bow_words(document, book(), 11)
        assert (words.arrow, words.arrow_data, words.arrow_sep, words.tiered) == ("Shardwing Arrow, 12 damage", "Shardwing Arrow|12", ",", False)


def test_the_page_code_has_the_words_of_the_generator():
    from trioforge.site import view

    for name in ("BOW_ARROW_AT_TIER", "BOW_ARROW_ENOUGH"):
        assert f'const {name} = "{getattr(view, name)}";' in TRIO_JS, name
    for name, constant in (("UPGRADE_NOTE", "ARROW_UPGRADE_NOTE"), ("FRAGMENT_NOTE", "ARROW_FRAGMENT_NOTE"), ("MOTE_NOTE", "ARROW_MOTE_NOTE")):
        assert f'const {name} = "{getattr(view, constant)}";' in ARROW_WORDS_JS, name
    assert view.ARROW_MOTE_NOTE == "A step on the bow counts the arrow at the bow's new tier. The arrow is an item of its own: bring it up with the bow. Its motes are not in this list."
    assert view.ARROW_FRAGMENT_NOTE.format(below=10, before=24, after=25) == "The arrow needs its own Void Fragment for the last tier; at +10 it has 24 damage and not 25."
    assert view.ARROW_UPGRADE_NOTE.format(name="Shardwing Arrow", top=11, high=25, low=12) == (
        "The shot counts a Shardwing Arrow at the tier of your bow. If your arrow is lower, the shot is weaker than shown (at +11: 25 damage against 12 for an arrow at +0)."
    )


def test_the_changelog_says_it_in_the_words_of_the_ruling():
    log = (REPO / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    for sentence in (
        "A bow's shot now counts the arrow at the bow's tier (Shardwing Arrow: 24 damage at +10, 25 at +11, was 12).",
        "Fast bows gain most: Ranger kits that shoot now take a faster bow, and some other trios change their bow too.",  # (the spec names the bow; the changelog may not name an item the spoiler filter hides: test_site_spoilers)
    ):
        assert sentence in log, sentence


# ---- the solver takes the arrow of the bow's tier in each place that scores a bow ------------------------------------------------------------------------------------------
#
# The program of one solve (``build_milp``), the programs of the haste levels (``LevelPrograms``) and the pruning of the pool each pass the profile's table to the weapon index. A place that forgot it would score every bow with
# the arrow of +0, and the solver would value a bow of +11 at 12 where the evaluator values it at 25: nothing else in the suite sees that, because the evaluator and the solver are held to each other only where both are
# right. Two bows of one delay, the first at +0 with 40 damage and the second at +11 with 30: with the arrow of each bow's tier they shoot (40 + 12) / 25.5 = 2.04 and (30 + 25) / 25.5 = 2.16, so the second is the
# better bow; with the arrow of +0 for both it would shoot (30 + 12) / 25.5 = 1.65 and the first would be. The pruning has a pool of one tier, so it has a pair of its own. Each test below fails when its own place drops the table.


def two_bows():
    early = make_item("it-early", {"RANGE"}, classes=("RNG",), weapon=WeaponVec("Archery", 40, 30, None, False), tier=0)
    late = make_item("it-late", {"RANGE"}, classes=("RNG",), weapon=WeaponVec("Archery", 30, 30, None, False), tier=11)
    return [early, late]


def tiered_profile(**changes):
    return eval_profile(arrow_dmg=12, arrow_tiers=tuple(SHARDWING), quiver_cut=CUT, **changes)


def range_place(solution):
    return [item.key for item, place in zip(solution.kit, SLOT_INSTANCES) if item is not None and place == "RANGE"]


def test_the_two_bows_are_worth_what_the_ruling_says_to_the_evaluator():
    profile = tiered_profile()
    early, late = two_bows()
    weapon = {bow.key: evaluate(profile, kit_of(range=bow), setup="ranged", haste_assumed=0).parts["WEAPON"] for bow in (early, late)}
    assert weapon == {"it-early": 600 * F(40 + 12) / (F(30) * (1 - CUT)), "it-late": 600 * F(30 + 25) / (F(30) * (1 - CUT))}
    assert weapon["it-late"] > weapon["it-early"] > 600 * F(30 + 12) / (F(30) * (1 - CUT))  # (the late bow with the arrow of +0 would be the worse one)


def test_the_builder_of_a_program_scores_a_bow_with_the_arrow_of_its_tier():
    profile = tiered_profile()
    solution = solve(build_milp(profile, two_bows(), "ranged", None, BuildOptions(any_rule="explicit", haste_assumed=0)))
    assert range_place(solution) == ["it-late"]
    assert solution.F == pytest.approx(float(evaluate(profile, list(solution.kit), None, setup="ranged", haste_assumed=0).F), rel=1e-9)
    truthful = solve_scenario(profile, two_bows(), "ranged", None, BuildOptions(any_rule="explicit"))  # (the solve of a view: the value is the evaluator's for the kit it wears)
    assert range_place(truthful.solution) == ["it-late"]
    assert truthful.solution.F == pytest.approx(float(evaluate_truthful(profile, list(truthful.solution.kit), setup="ranged").F), rel=1e-9)


def test_the_programs_of_the_haste_levels_score_a_bow_with_the_arrow_of_its_tier():
    profile = tiered_profile()
    programs = LevelPrograms(profile, two_bows(), "ranged", None, BuildOptions(any_rule="explicit"))
    assert programs.levels
    for level in programs.levels:
        solution = solve(programs.program_for(level))
        assert range_place(solution) == ["it-late"], level
        assert solution.F == pytest.approx(float(evaluate(profile, list(solution.kit), None, setup="ranged", haste_assumed=level).F), rel=1e-9), level


def test_the_pruning_orders_two_bows_of_one_tier_by_the_arrow_of_that_tier_and_drops_the_one_the_other_beats():
    """At +11 a bow of 14 damage and delay 20 shoots (14 + 25) / 17 = 2.29 and a bow of 30 and delay 30 shoots (30 + 25) / 25.5 = 2.16: the fast one is the better bow. With the arrow of +0 it would be (14 + 12) / 17 = 1.53 against
    (30 + 12) / 25.5 = 1.65, and the slow one would beat it (a flat arrow helps the bow with the shorter delay most). The pool is at one tier, so the arrow is the same for both: the table decides which of them the pruning keeps."""
    fast = make_item("it-fast", {"RANGE"}, classes=("RNG",), weapon=WeaponVec("Archery", 14, 20, None, False), tier=11)
    slow = make_item("it-slow", {"RANGE"}, classes=("RNG",), weapon=WeaponVec("Archery", 30, 30, None, False), tier=11)
    profile = tiered_profile()
    weapon = {bow.key: evaluate(profile, kit_of(range=bow), setup="ranged", haste_assumed=0).parts["WEAPON"] for bow in (fast, slow)}
    assert weapon == {"it-fast": 600 * F(14 + 25) / (F(20) * (1 - CUT)), "it-slow": 600 * F(30 + 25) / (F(30) * (1 - CUT))} and weapon["it-fast"] > weapon["it-slow"]

    class Held(type(profile)):  # (a profile of the Melee damage build, which the rule haste.wear_best holds to one haste: the pruning compares bows at that haste, and a bow that another beats is dropped)
        role = "melee"

    held = Held(**{field.name: getattr(profile, field.name) for field in dataclasses.fields(profile) if field.init})
    kept = prune([fast, slow], held, 11, "ranged", None, BuildOptions(any_rule="explicit", haste_assumed=0, wear_best_haste=frozenset({"melee"})))
    assert [item.key for item in kept] == ["it-fast"]
    full = solve(build_milp(held, [fast, slow], "ranged", None, BuildOptions(any_rule="explicit", haste_assumed=0)))
    assert range_place(full) == ["it-fast"]
    assert solve(build_milp(held, list(kept), "ranged", None, BuildOptions(any_rule="explicit", haste_assumed=0))).F == pytest.approx(full.F, rel=1e-12)
