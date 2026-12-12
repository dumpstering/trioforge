"""The invariants across scenarios (``shards.check_invariants``) under the rule ``haste.wear_best``.

"Strict is never worth more than wiki" no longer follows for a build the rule holds to the highest worn haste it can use: the wiki pool can hold a higher haste item than the strict pool, which raises the bar of its program and can lower its best kit. For a held
build the claim is made only where it still follows, which is where the two kits count the same spell haste and the same worn haste (then the strict kit meets the wiki program's bar and is one of its kits). The other claims (one tier lower, own against group
buffs, never below the empty kit) are made as before. A build that is not held is judged as before. What a caller gives: ``held`` (the builds the rule holds) and ``counted`` (the pair ``(spell haste counted, worn haste counted)`` of the kit of each scenario).

The first pair here is made by hand and solved for real: the strict pool has no haste item and the wiki pool has the belt of 51, so the wiki program is held to a bar of 51 and its best kit is worth less than the strict one. Every number is a literal with
the arithmetic in a comment.
"""

from __future__ import annotations

import pytest
from release_helpers import edit
from test_release_build import TRIOS, made_with_the_rule_off, set_value, shipped, value_of, world  # noqa: F401 (world is a fixture)

import haste_bar_helpers as hb
from release_helpers import load
from solver_helpers import make_item
from trioforge.precompute import release, shards
from trioforge.precompute.assemble import ReleaseRefused

STRICT = ("strict", "own", "melee", "dw", 4, "OGR")
WIKI = ("wiki", "own", "melee", "dw", 4, "OGR")


def key6(evidence="wiki", buffs="own", role="melee", setup="dw", tier=4, race="OGR"):
    return (evidence, buffs, role, setup, tier, race)


HELD = frozenset({"melee", "tank", "ranged"})


def counted_of(solution, prof):
    """The pair a caller gives: the spell haste and the worn haste the kit counts, by the evaluator's own count."""
    haste = solution.breakdown.totals["haste"]
    return (int(min(haste["spell"], prof.haste_cap)), int(haste["worn_counted"]))


# ---- a pair where the wiki value is below the strict one because its bar is higher ----------------------------------------------------------------------------------------


def test_a_wiki_pool_with_a_higher_haste_item_is_worth_less_than_the_strict_pool_and_the_invariant_does_not_claim_otherwise_for_a_held_build():
    """Weights HP 1 and HASTE 3, cap 85. The strict pool: a stat belt of 400 HP and a cloak of 100 HP, no haste item: H* = 0, and the kit is both items, worth 400 + 100 = 500 above the naked character's. The wiki pool has also the belt of 51 (0 HP): H* = 51, the
    kit counts 51: the belt of 51 and the cloak, 0 + 100 + 3 x 51 = 253. The strict kit is worth more than the wiki kit, and nothing is wrong: the strict kit is no kit of the wiki program."""
    prof = hb.profile()
    stat_belt, cloak = make_item("StatBelt", {"WAIST"}, stats={"HP": 400}), make_item("StatCloak", {"BACK"}, stats={"HP": 100})
    peg = make_item("PegBelt", {"WAIST"}, haste=51)
    strict = hb.solve_with(prof, [stat_belt, cloak]).solution
    wiki = hb.solve_with(prof, [stat_belt, cloak, peg]).solution
    values = {STRICT: float(hb.delta(prof, strict)), WIKI: float(hb.delta(prof, wiki))}
    assert values == {STRICT: 500.0, WIKI: 253.0}
    counted = {STRICT: counted_of(strict, prof), WIKI: counted_of(wiki, prof)}
    assert counted == {STRICT: (0, 0), WIKI: (0, 51)}
    assert shards.check_invariants(values, {}, held=HELD, counted=counted) == []
    # the same values, with a caller that has no pairs: no claim for a held build either
    assert shards.check_invariants(values, {}, held=HELD) == []
    # a build that is not held is judged as before: the same values are a violation, whatever the pairs say
    assert any("strict above wiki" in text for text in shards.check_invariants(values, {}, held=frozenset({"tank"}), counted=counted))
    assert any("strict above wiki" in text for text in shards.check_invariants(values, {}))


def test_a_pair_that_counts_the_same_haste_where_strict_is_worth_more_is_a_violation_as_before():
    values = {STRICT: 101.0, WIKI: 100.0}
    same = {STRICT: (0, 51), WIKI: (0, 51)}
    assert any("strict above wiki" in text for text in shards.check_invariants(values, {}, held=HELD, counted=same))
    assert shards.check_invariants({STRICT: 100.0, WIKI: 100.0}, {}, held=HELD, counted=same) == []
    assert shards.check_invariants({STRICT: 99.0, WIKI: 100.0}, {}, held=HELD, counted=same) == []


@pytest.mark.parametrize(
    "strict_pair, wiki_pair, claimed",
    [
        ((0, 51), (0, 51), True),      # the same spell haste and the same worn haste
        ((0, 46), (0, 51), False),     # the same spell haste, the strict kit wears less
        ((0, 51), (0, 46), False),     # (a wiki kit below a strict one that wears more: no claim either, the kits are not one another's)
        ((10, 41), (0, 51), False),    # the same total of 51 counted, with a spell haste in one and not in the other
        ((10, 10), (10, 10), True),    # a spell of 10 and a worn haste of 10 under both
    ],
)
def test_the_claim_is_made_for_a_held_build_only_where_both_kits_count_the_same_spell_haste_and_worn_haste(strict_pair, wiki_pair, claimed):
    values = {STRICT: 105.0, WIKI: 100.0}
    found = shards.check_invariants(values, {}, held=HELD, counted={STRICT: strict_pair, WIKI: wiki_pair})
    if claimed:
        assert len(found) == 1 and "strict above wiki" in found[0]  # (the claim that is made is this one, and it names itself)
    else:
        assert found == []


def test_a_held_build_with_the_pair_of_one_scenario_only_makes_no_claim():
    values = {STRICT: 105.0, WIKI: 100.0}
    assert shards.check_invariants(values, {}, held=HELD, counted={STRICT: (0, 51)}) == []
    assert shards.check_invariants(values, {}, held=HELD, counted={WIKI: (0, 51)}) == []
    assert shards.check_invariants(values, {}, held=HELD, counted={}) == []


def test_the_other_claims_are_made_for_a_held_build_as_before():
    base = {("OGR", "melee", "own"): 50.0, ("OGR", "melee", "group"): 55.0}
    good = {key6(tier=0): 100.0, key6(tier=1): 110.0, key6(buffs="group", tier=0): 105.0}
    pairs = {key: (0, 51) for key in good}
    assert shards.check_invariants(good, base, held=HELD, counted=pairs) == []
    assert any("tier" in text for text in shards.check_invariants({**good, key6(tier=1): 99.0}, base, held=HELD, counted=pairs))
    assert any("group" in text for text in shards.check_invariants({**good, key6(buffs="group", tier=0): 99.0}, base, held=HELD, counted=pairs))
    assert any("empty kit" in text for text in shards.check_invariants({**good, key6(tier=0): 40.0, key6(tier=1): 41.0}, base, held=HELD, counted=pairs))


def test_a_build_that_is_not_held_is_judged_as_before_whatever_is_given():
    base = {("OGR", "caster", "own"): 50.0}
    low, high = key6(role="caster", evidence="strict"), key6(role="caster")
    for kwargs in ({}, {"held": HELD}, {"held": HELD, "counted": {low: (0, 46), high: (0, 51)}}):
        assert any("strict above wiki" in text for text in shards.check_invariants({low: 101.0, high: 100.0}, base, **kwargs))
        assert shards.check_invariants({low: 99.0, high: 100.0}, base, **kwargs) == []


# ---- the shipped shards: the builds the rule holds are read from them -------------------------------------------------------------------------------------------------------


def hold(folder, builds=("melee",)):
    """Make the shards of a copy of the results say that the rule held these builds (``build_options.wear_best_haste``)."""
    for slug in TRIOS:
        for name in shards.SHARD_NAMES:

            def change(document):
                document["build_options"]["wear_best_haste"] = list(builds)

            edit(folder / slug / name, change)


def test_the_release_does_not_claim_strict_below_wiki_for_a_build_its_shards_say_was_held(world, tmp_path):
    folder = shipped(world, tmp_path)
    made_with_the_rule_off(folder)
    for buffs in ("own", "group"):  # (the strict shards of this world hold the naked-plus-buffs kits: bring them up to wiki's values, so that only this claim is tried)
        for tier in (0, 4, 10, 11):
            set_value(folder, f"strict-{buffs}", "OGR", tier, value_of(folder, f"wiki-{buffs}", "OGR", tier))
    wiki = value_of(folder, "wiki-own", "OGR", 4)
    set_value(folder, "wiki-own", "OGR", 4, round(wiki - 0.05, 2))  # strict is worth 5 hundredths more than wiki
    with pytest.raises(ReleaseRefused, match="strict above wiki"):  # (the shards of a run with the rule off: the claim is made)
        release.check_invariants(folder, TRIOS)
    hold(folder)
    assert release.check_invariants(folder, TRIOS) == len(TRIOS)  # (the shards say the Melee build was held: a shard has no spell haste or worn haste to compare, so the claim is not made)


def test_the_release_still_claims_the_other_invariants_for_a_held_build(world, tmp_path):
    folder = shipped(world, tmp_path)
    hold(folder)
    set_value(folder, "wiki-own", "TRL", 0, value_of(folder, "wiki-group", "TRL", 0) + 5.0)
    with pytest.raises(ReleaseRefused, match="own above group"):
        release.check_invariants(folder, TRIOS)


def test_the_release_claims_strict_below_wiki_for_a_build_that_is_not_in_the_list_of_the_held_builds(world, tmp_path):
    folder = shipped(world, tmp_path)
    hold(folder, builds=("tank",))  # (the shards of this world hold the Melee build alone: it is not in this list)
    set_value(folder, "strict-own", "OGR", 4, value_of(folder, "wiki-own", "OGR", 4) + 5.0)
    with pytest.raises(ReleaseRefused, match="strict above wiki"):
        release.check_invariants(folder, TRIOS)
    assert load(folder / TRIOS[0] / "wiki-own.json")["build_options"]["wear_best_haste"] == ["tank"]
