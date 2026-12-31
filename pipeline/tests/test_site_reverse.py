"""What the published best kits say of each item: the reverse index of the results (``trioforge.site.reverse``), its sentences and its files.

A kit is one trio's best kit in one build at one tier, for the race the trio's page opens on. The tests here make trios by hand (invented items, kits and runner-ups) so that every count and every gap
can be worked out on paper, and then hold the index to the synthetic fixture trio, the way the build reads it. Every name is invented.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import frozen
import pytest

from trioforge.site import data, reverse, view

REPO = Path(__file__).resolve().parents[2]
RESULTS = REPO / "fixtures" / "site" / "results"
CREDIT = data.Credit("data-2026-01-01", "CC BY-SA 4.0", "invented")
LABELS = view.ROLE_LABELS
TOTALS = data.Totals(0, 0, 0, 0, 0, 0, (0, 0, 0, 0, 0), (0, 0, 0))


def item(key: str, deity=None) -> data.Item:
    return data.Item(key, f"Item {key}", ("HEAD",), "drop", 4, "Somewhere", "wiki", deity)


def scenario(race: str, role: str, tier: int, setup: str, keys: list[str | None], value: float = 1000.0) -> data.Scenario:
    kit = tuple(None if key is None else item(key) for key in keys) + (None,) * (data.KIT_SIZE - len(keys))
    return data.Scenario(race, role, tier, setup, kit, value, 0.0, TOTALS, (), 0)


def trio(slug, kits, runners=None, race="OGR", roles=("tank", "melee"), tiers=(0, 4, 10, 11), evidence="wiki", setup="dw", extra_races=()):
    """A trio with a kit for each build and tier: ``kits[(role, tier)]`` are the keys the kit wears (a list, place by place), ``runners[(role, tier)]`` the swaps of each place as ``[(key, delta), ...]`` lists."""
    runners = runners or {}
    scenarios = [scenario(race, role, tier, setup, kits.get((role, tier), [])) for role in roles for tier in tiers]
    for other in extra_races:  # a race the page does not open on, whose kits no count may read
        scenarios += [scenario(other, role, tier, setup, ["zzz"]) for role in roles for tier in tiers]
    shard = data.Shard(evidence, "own", (), tuple(scenarios))
    views = []
    for role in roles:
        for tier in tiers:
            places = tuple(tuple(data.Swap(item(key), delta) for key, delta in swaps) for swaps in runners.get((role, tier), [])) + ((),) * data.KIT_SIZE
            views.append(data.RunnerUpView(race, role, tier, setup, places[: data.KIT_SIZE]))
    ups = data.RunnerUps((), tuple(views), ())
    classes = tuple(code.upper() for code in slug.split("-"))
    return SimpleNamespace(
        meta=SimpleNamespace(slug=slug, trio=classes),
        defaults=SimpleNamespace(race=race, evidence=evidence),
        shards={(evidence, "own"): shard},
        runnerups=ups,
        tiers=tuple(tiers),
    )


# ---- the kits of a trio ------------------------------------------------------------------------------------------------------------------------------


def test_a_kit_is_the_best_kit_of_the_race_the_page_opens_on_in_each_build_and_tier_and_no_other_race_is_read():
    one = trio("war-clr-pal", {("tank", 11): ["a", "b"], ("melee", 11): ["a"]}, extra_races=("TRL",))
    kits = reverse.trio_kits(one, (0, 4, 10, 11))
    assert [(kit.role, kit.tier) for kit in kits] == [(role, tier) for role in ("tank", "melee") for tier in (0, 4, 10, 11)]
    assert {(kit.role, kit.tier): kit.worn for kit in kits if kit.worn} == {("tank", 11): frozenset("ab"), ("melee", 11): frozenset("a")}
    assert all("zzz" not in kit.worn for kit in kits)  # (the kits of the other race wear it, and no count reads them)


def test_an_item_worn_in_two_places_of_one_kit_counts_once():
    one = trio("war-clr-pal", {("tank", 11): ["ring", "ring", "helm"]})
    (kit,) = [kit for kit in reverse.trio_kits(one, (11,)) if kit.role == "tank"]
    assert kit.worn == frozenset({"ring", "helm"})
    index = reverse.build_index([one], (11,))
    assert index.of("ring").worn == {("tank", 11): ["war-clr-pal"]}


def test_a_runner_up_is_how_far_behind_the_pick_it_is_in_tenths_of_a_percent_of_the_kit_value_and_the_smallest_gap_of_its_places_is_kept():
    swaps = [[("x", -12.0), ("y", -5.0)], [("x", -30.0)], [("z", -0.4)]]  # (a value of 1000: x is 1.2% behind in one place and 3% in another, y 0.5%, z 0.04%)
    one = trio("war-clr-pal", {("tank", 11): ["a", "b", "c"]}, {("tank", 11): swaps})
    (kit,) = [kit for kit in reverse.trio_kits(one, (11,)) if kit.role == "tank"]
    assert dict(kit.behind) == {"x": 12, "y": 5, "z": 0}


def test_a_gap_is_rounded_to_the_nearest_tenth_halves_up_and_never_above_a_hundred_percent_or_below_nothing():
    assert reverse.gap_tenths(-0.5, 1000) == 1  # (0.05%: the half goes up)
    assert reverse.gap_tenths(-0.49, 1000) == 0
    assert reverse.gap_tenths(-1.5, 1000) == 2
    assert reverse.gap_tenths(-12.34, 1000) == 12
    assert reverse.gap_tenths(-5000.0, 1000) == reverse.GAP_MOST == 1000
    assert reverse.gap_tenths(0.0, 1000) == 0 and reverse.gap_tenths(1e-12, 1000) == 0  # (a swap that is worth the same, or by the noise of a float more: no gap)
    assert reverse.gap_tenths(-1.0, 0) == reverse.GAP_MOST  # (a kit worth nothing says nothing of a gap)


def test_a_swap_that_beats_the_pick_has_a_negative_gap_of_at_least_a_tenth_and_at_most_a_hundred_percent():
    """An item that needs a deity can be better than the kit's pick (data.Swap): it is ahead, and the gap says so with its sign (the size of it, in tenths of a percent, as for a swap that is behind)."""
    assert reverse.gap_tenths(3.0, 1000) == -3  # (0.3% ahead)
    assert reverse.gap_tenths(0.2, 1000) == -1  # (ahead by less than a tenth is still ahead: -1, never 0, which is a tie)
    assert reverse.gap_tenths(6.75, 1000) == -7 and reverse.gap_tenths(5000.0, 1000) == -reverse.GAP_MOST


def test_a_runner_up_that_beats_the_pick_is_ahead_in_the_kit_and_is_not_counted_as_a_close_second():
    one = trio("war-clr-pal", {("tank", 11): ["a"], ("tank", 10): ["a"], ("melee", 11): ["a"]}, {("tank", 11): [[("crown", 50.0)]], ("tank", 10): [[("crown", -4.0)]], ("melee", 11): [[("crown", 8.0), ("crown", -2.0)]]})
    kits = {(kit.role, kit.tier): kit for kit in reverse.trio_kits(one, (10, 11))}
    assert dict(kits[("tank", 11)].behind) == {"crown": -50} and dict(kits[("tank", 10)].behind) == {"crown": 4}
    assert dict(kits[("melee", 11)].behind) == {"crown": -8}  # (the place where it is most ahead is the one that is kept: the smallest, signed)
    assert kits[("tank", 11)].close == frozenset() and kits[("tank", 10)].close == frozenset({"crown"})
    index = reverse.build_index([one], (10, 11))
    use = index.of("crown")
    assert use.close == 1 and sorted(use.gaps()) == [-50, -8, 4]
    assert words(index, "crown") == (
        "Never the best choice, but a close second in 1 kit (within 1% of the best). In 2 other kits it needs a deity, and with that deity it is ahead of the best choice (by up to 5.0%)."
    )


def test_an_item_that_is_only_ahead_of_the_pick_says_what_it_needs_and_not_that_it_is_behind_or_a_close_second():
    one = trio("war-clr-pal", {}, {("tank", 11): [[("crown", 8.0)]], ("tank", 10): [[("crown", 60.0)]]})
    text = words(reverse.build_index([one]), "crown")
    assert text == "No published kit wears this. It needs a deity, and with that deity it is ahead of the best choice in 2 kits (by up to 6.0%)."
    assert "behind" not in text and "close second" not in text
    far = trio("war-clr-pal", {}, {("tank", 11): [[("crown", 8.0)]], ("tank", 10): [[("crown", -50.0)]]})
    assert words(reverse.build_index([far]), "crown") == (
        "No published kit wears this. It is a runner-up in 1 kit, but never within 1% of the best choice (typically 5.0% behind). In 1 other kit it needs a deity, and with that deity it is ahead of the best choice (by up to 0.8%)."
    )


def test_the_two_files_carry_the_sign_of_a_gap_so_that_a_page_can_say_ahead():
    one = trio("war-clr-pal", {("tank", 11): ["a"]}, {("melee", 11): [[("crown", 50.0)]], ("melee", 10): [[("crown", -20.0)]]})
    index = reverse.build_index([one], (10, 11))
    file = json.loads(reverse.item_use_json("crown", index.of("crown"), index, CREDIT))
    assert file["trios"] == [["war-clr-pal", [], [[index.cell("melee", 10), 20], [index.cell("melee", 11), -50]]]]
    assert json.loads(reverse.trio_marks_json("war-clr-pal", index, CREDIT))["items"]["crown"] == [[], [[index.cell("melee", 10), 20], [index.cell("melee", 11), -50]]]


def test_within_one_percent_is_the_unrounded_share_and_a_gap_that_rounds_to_one_percent_but_is_more_is_not_close():
    just_in = trio("war-clr-pal", {}, {("tank", 11): [[("fob", -10.0)]]})  # (exactly 1.0%: close)
    just_out = trio("war-clr-pal", {}, {("tank", 11): [[("fob", -10.4)]]})  # (1.04%: it is said as 1.0%, and it is not within 1%)
    assert words(reverse.build_index([just_in]), "fob") == "Never the best choice, but a close second in 1 kit (within 1% of the best)."
    assert words(reverse.build_index([just_out]), "fob") == "No published kit wears this. It is a runner-up in 1 kit, but never within 1% of the best choice (typically 1.0% behind)."
    assert reverse.build_index([just_out]).of("fob").close == 0 and reverse.build_index([just_in]).of("fob").close == 1


def test_an_item_the_kit_wears_is_no_runner_up_of_that_kit_even_where_a_place_lists_it():
    one = trio("war-clr-pal", {("tank", 11): ["a", "b"]}, {("tank", 11): [[("b", -10.0), ("c", -10.0)]]})
    (kit,) = [kit for kit in reverse.trio_kits(one, (11,)) if kit.role == "tank"]
    assert dict(kit.behind) == {"c": 10}


def test_a_view_the_results_lack_is_an_error_that_names_the_trio_and_not_a_count_that_is_quietly_lower():
    one = trio("war-clr-pal", {})
    one.runnerups = data.RunnerUps((), tuple(v for v in one.runnerups.views if not (v.role == "tank" and v.tier == 10)), ())
    with pytest.raises(ValueError, match="war-clr-pal.*tank.*\\+10"):
        reverse.trio_kits(one, (0, 4, 10, 11))
    two = trio("war-clr-pal", {}, tiers=(0, 4))
    with pytest.raises(ValueError, match="war-clr-pal.*\\+10"):
        reverse.trio_kits(two, (0, 4, 10, 11))


def test_the_tiers_that_are_counted_are_the_tiers_every_trio_has():
    many = trio("pal-mnk-ber", {}, tiers=tuple(range(12)))
    four = trio("war-clr-pal", {})
    assert reverse.standard_tiers([many, four]) == (0, 4, 10, 11)
    assert reverse.standard_tiers([many]) == tuple(range(12))
    assert reverse.standard_tiers([]) == ()
    index = reverse.build_index([many, four])
    assert index.tiers == (0, 4, 10, 11)
    assert index.totals[("tank", 4)] == 2 and ("tank", 5) not in index.totals  # (the extra tiers of the trio that has them are not counted: every trio weighs the same)


# ---- the index ----------------------------------------------------------------------------------------------------------------------------------------


def sample_index():
    first = trio("war-clr-pal", {("tank", 11): ["helm", "ring"], ("tank", 10): ["helm"], ("melee", 11): ["helm"], ("tank", 0): ["ring"]}, {("tank", 11): [[("belt", -5.0)]], ("melee", 11): [[("belt", -30.0), ("ring", -2.0)]]})
    second = trio("war-shd-mnk", {("tank", 11): ["helm"], ("melee", 11): ["ring"]}, {("tank", 11): [[("ring", -1.0)]], ("melee", 10): [[("belt", -2.0)]]})
    return reverse.build_index([second, first])  # (given in another order than the slugs: the index sorts them)


def test_the_index_counts_the_kits_that_wear_an_item_by_build_and_tier_with_the_trios_in_the_order_of_their_slugs():
    index = sample_index()
    assert index.roles == ("tank", "melee") and index.tiers == (0, 4, 10, 11) and index.kit_count == 2 * 2 * 4
    helm = index.of("helm")
    assert helm.worn == {("tank", 10): ["war-clr-pal"], ("tank", 11): ["war-clr-pal", "war-shd-mnk"], ("melee", 11): ["war-clr-pal"]}
    assert (helm.worn_count(), helm.worn_count(11), helm.worn_count(10), helm.worn_count(0)) == (4, 3, 1, 0)
    ring = index.of("ring")
    assert ring.worn == {("tank", 0): ["war-clr-pal"], ("tank", 11): ["war-clr-pal"], ("melee", 11): ["war-shd-mnk"]}
    assert ring.runner == {("tank", 11): [("war-shd-mnk", 1)], ("melee", 11): [("war-clr-pal", 2)]}  # (the ring is a runner-up where it is not worn)


def test_the_index_has_the_runner_ups_of_an_item_that_no_kit_wears_with_their_gaps():
    belt = sample_index().of("belt")
    assert belt.worn == {} and belt.worn_count() == 0
    assert belt.runner == {("tank", 11): [("war-clr-pal", 5)], ("melee", 11): [("war-clr-pal", 30)], ("melee", 10): [("war-shd-mnk", 2)]}
    assert sorted(belt.gaps()) == [2, 5, 30]
    assert sample_index().of("unheard-of").worn == {} and sample_index().of("unheard-of").runner == {}


def test_a_cell_is_the_place_of_its_build_times_the_number_of_tiers_plus_the_place_of_its_tier():
    index = sample_index()
    assert [index.cell(role, tier) for role in index.roles for tier in index.tiers] == list(range(8))
    assert index.cell("melee", 10) == 6


# ---- the words ----------------------------------------------------------------------------------------------------------------------------------------


def words(index, key):
    return reverse.verdict(index.of(key), index, LABELS)


def test_the_sentence_of_an_item_that_kits_wear_names_the_kits_at_the_top_tier_and_the_builds_and_trios_that_are_most_of_them():
    index = sample_index()
    assert words(index, "helm") == (
        "Best in slot for 3 kits at +11 (Tank and Melee damage builds of trios with a Warrior). It is also best in slot for 1 kit at +10."
    )
    # the builds and the trios named carry all of the kits (two of two), so no "mostly"
    assert words(index, "ring").startswith("Best in slot for 2 kits at +11 (Tank and Melee damage builds of trios with a Warrior). It is also best in slot for 1 kit at +0.")


def test_a_single_kit_is_named_by_its_build_and_its_trio():
    one = trio("pal-mnk-ber", {("caster", 11): ["rod"]}, roles=("caster",))
    index = reverse.build_index([one])
    assert words(index, "rod") == "Best in slot for 1 kit at +11 (a Caster build of the Paladin / Monk / Berserker trio)."
    two = trio("pal-mnk-ber", {("tank", 11): ["helm"]}, roles=("tank",))
    assert words(reverse.build_index([two]), "helm") == "Best in slot for 1 kit at +11 (a Tank build of the Paladin / Monk / Berserker trio)."


def test_an_item_that_is_worn_in_every_kit_says_so_and_names_no_builds_or_classes_when_three_do_not_carry_three_quarters_of_them():
    trios = [trio(slug, {("tank", 11): ["belt"], ("melee", 11): ["belt"]}) for slug in ("war-clr-pal", "rng-shd-dru", "mnk-brd-rog", "shm-nec-wiz", "mag-enc-bst", "ber-war-rng", "clr-pal-rng")]
    text = words(reverse.build_index(trios), "belt")
    assert text.startswith("Best in slot in all 14 kits at +11")
    assert "trios with" not in text  # (seven trios of sixteen classes: three classes do not reach 75% of them)


def test_the_builds_named_are_the_fewest_that_carry_three_quarters_of_the_kits_and_mostly_is_said_when_they_do_not_carry_all():
    trios = [
        trio(f"war-clr-{code}", {("tank", 11): ["x"], ("melee", 11): ["x"] if n < 1 else [], ("ranged", 11): ["x"] if n < 1 else []}, roles=("tank", "melee", "ranged"))
        for n, code in enumerate(("pal", "rng", "shd", "dru"))
    ]
    # Tank has 4 of the 6 kits at +11 (67%): Melee damage is needed to reach 75% (5 of 6), and the Archer kit is left out, so "mostly"
    assert "(mostly Tank and Melee damage builds of trios with a Warrior)" in words(reverse.build_index(trios), "x")
    trios = [trio(f"war-clr-{code}", {("tank", 11): ["x"], ("melee", 11): ["x"] if n < 3 else []}, roles=("tank", "melee")) for n, code in enumerate(("pal", "rng", "shd", "dru"))]
    assert "(Tank and Melee damage builds of trios with a Warrior)" in words(reverse.build_index(trios), "x")  # (4 and 3 of 7 kits: the two carry all of them)


SPREAD = ("war-clr-pal", "rng-shd-dru", "mnk-brd-rog", "shm-nec-wiz", "mag-enc-bst")  # (five trios that share no class: no three classes are in three quarters of them)


def test_mostly_is_said_only_when_a_part_that_is_named_does_not_carry_all_of_the_kits_and_a_part_that_cannot_be_named_does_not_count():
    # every one of the 14 kits is a Tank or a Melee damage kit, and no three classes are in three quarters of the trios: only the builds are named, and they are all of the kits
    seven = [trio(slug, {("tank", 11): ["belt"], ("melee", 11): ["belt"]}) for slug in (*SPREAD, "ber-war-rng", "clr-pal-rng")]
    assert words(reverse.build_index(seven), "belt") == "Best in slot in all 14 kits at +11 (Tank and Melee damage builds)."
    # five Tank kits of five trios with no class in common: the builds are all of the kits
    five = [trio(slug, {("tank", 11): ["belt"]}, roles=("tank",)) for slug in SPREAD]
    assert words(reverse.build_index(five), "belt") == "Best in slot in all 5 kits at +11 (Tank builds)."
    # five kits in five different builds (no three builds carry three quarters of them), all of trios with a Warrior: only the classes are named, and they are all of the kits
    roles = ("tank", "shield", "melee", "ranged", "castertank")
    warriors = [trio(slug, {(role, 11): ["belt"]}, roles=roles) for slug, role in zip(("war-clr-pal", "war-shd-mnk", "war-rng-ber", "war-brd-rog", "war-shm-dru"), roles, strict=True)]
    assert words(reverse.build_index(warriors), "belt") == "Best in slot for 5 kits at +11 (trios with a Warrior)."
    # a named part that does not carry all of the kits still says mostly, whether or not the other part can be named: five Tank kits and one Melee damage kit
    uneven = [trio(slug, {("tank", 11): ["belt"], ("melee", 11): ["belt"] if slug == SPREAD[0] else []}) for slug in SPREAD]
    assert words(reverse.build_index(uneven), "belt") == "Best in slot for 6 kits at +11 (mostly Tank builds)."


def test_an_item_no_kit_wears_that_is_a_runner_up_within_one_percent_is_a_close_second_and_the_others_are_counted():
    index = sample_index()
    assert words(index, "belt") == "Never the best choice, but a close second in 2 kits (within 1% of the best). It is a runner-up in 3 kits in all, typically 0.5% behind the best choice."
    close = trio("war-clr-pal", {}, {("tank", 11): [[("fob", -9.0)]], ("tank", 10): [[("fob", -3.0)]]})
    assert words(reverse.build_index([close]), "fob") == "Never the best choice, but a close second in 2 kits (within 1% of the best)."


def test_an_item_that_is_a_runner_up_only_far_behind_says_how_far_and_one_that_no_kit_names_says_it_is_not_a_close_second_anywhere():
    far = trio("war-clr-pal", {}, {("tank", 11): [[("fob", -50.0)]]})
    assert words(reverse.build_index([far]), "fob") == "No published kit wears this. It is a runner-up in 1 kit, but never within 1% of the best choice (typically 5.0% behind)."
    assert words(reverse.build_index([far]), "stranger") == "No published kit wears this, and it is not a close second anywhere."


def test_a_worn_item_that_is_also_a_runner_up_elsewhere_says_how_far_behind_it_typically_is():
    one = trio("war-clr-pal", {("tank", 11): ["a"]}, {("melee", 11): [[("a", -20.0)]], ("melee", 10): [[("a", -40.0)]], ("melee", 4): [[("a", -60.0)]]})
    assert words(reverse.build_index([one]), "a").endswith("It is a runner-up in 3 kits that do not wear it, typically 4.0% behind the best choice.")


def test_a_gap_is_said_with_a_decimal_below_ten_percent_and_whole_from_ten_and_nothing_behind_is_under_a_tenth():
    assert [reverse.gap_text(n) for n in (0, 1, 8, 99, 100, 124, 1000)] == ["under 0.1%", "0.1%", "0.8%", "9.9%", "10%", "12%", "100%"]


def test_the_classes_named_are_chosen_one_at_a_time_by_how_many_kits_they_add_and_at_most_three():
    trios = [trio(slug, {("tank", 11): ["h"]}, roles=("tank",)) for slug in ("war-clr-pal", "war-shd-mnk", "war-rng-ber", "pal-mnk-ber")]
    assert words(reverse.build_index(trios), "h") == "Best in slot in all 4 kits at +11 (mostly Tank builds of trios with a Warrior)."  # (a Warrior is in three of the four: 75%)
    trios = [trio(slug, {("tank", 11): ["h"]}, roles=("tank",)) for slug in ("war-clr-pal", "shd-mnk-ber", "shd-rng-brd", "war-mnk-brd")]
    assert words(reverse.build_index(trios), "h") == "Best in slot in all 4 kits at +11 (Tank builds of trios with a Warrior or Shadow Knight)."  # (two of each: the first in the order of the classes goes first, and the two carry all four)


# ---- the files ----------------------------------------------------------------------------------------------------------------------------------------


def test_the_file_of_an_item_lists_each_trio_that_wears_it_or_has_it_as_a_runner_up_with_its_cells_and_gaps():
    index = sample_index()
    document = json.loads(reverse.item_use_json("ring", index.of("ring"), index, CREDIT))
    assert document["v"] == 1 and document["key"] == "ring" and document["release"] == "data-2026-01-01"
    assert document["roles"] == ["tank", "melee"] and document["tiers"] == [0, 4, 10, 11]
    # tank +0 is cell 0, tank +11 cell 3, melee +11 cell 7
    assert document["trios"] == [["war-clr-pal", [0, 3], [[7, 2]]], ["war-shd-mnk", [7], [[3, 1]]]]


def test_the_file_of_a_trio_lists_each_item_its_kits_wear_or_have_as_a_runner_up_by_key():
    index = sample_index()
    document = json.loads(reverse.trio_marks_json("war-shd-mnk", index, CREDIT))
    assert document["trio"] == "war-shd-mnk" and document["roles"] == ["tank", "melee"] and document["tiers"] == [0, 4, 10, 11]
    assert document["items"] == {"helm": [[3], []], "ring": [[7], [[3, 1]]], "belt": [[], [[6, 2]]]}
    assert json.loads(reverse.trio_marks_json("unknown-trio", index, CREDIT))["items"] == {}


def test_the_two_files_say_what_the_sentence_says():
    """The count of a cell in a table, in the sentence and in the files is one number."""
    index = sample_index()
    for key in ("helm", "ring", "belt"):
        use = index.of(key)
        file = json.loads(reverse.item_use_json(key, use, index, CREDIT))
        worn = sum(len(row[1]) for row in file["trios"])
        runner = sum(len(row[2]) for row in file["trios"])
        assert (worn, runner) == (use.worn_count(), use.runner_count())
        for slug in {row[0] for row in file["trios"]}:
            marks = json.loads(reverse.trio_marks_json(slug, index, CREDIT))["items"][key]
            mine = next(row for row in file["trios"] if row[0] == slug)
            assert [marks[0], marks[1]] == [mine[1], mine[2]]


# ---- the results of the fixture -----------------------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def fixture_trio():
    return frozen.load_trio(RESULTS / "pal-mnk-ber")


def test_the_index_of_the_fixture_trio_is_what_its_shard_and_runner_ups_say_worked_out_again_from_the_raw_rows(fixture_trio):
    index = reverse.build_index([fixture_trio])
    defaults = fixture_trio.defaults
    shard = fixture_trio.shards[(defaults.evidence, "own")]
    assert index.tiers == shard.tiers == (0, 4, 10)
    assert set(index.roles) == set(shard.roles)
    expected_worn: dict[str, set[tuple[str, int]]] = {}
    expected_gap: dict[str, dict[tuple[str, int], int]] = {}
    for role in shard.roles:
        for tier in shard.tiers:
            ups = fixture_trio.runnerups.view(defaults.race, role, tier)
            kit = next(s for s in shard.scenarios if (s.race, s.role, s.tier, s.setup) == (defaults.race, role, tier, ups.setup))
            worn = {i.key for i in kit.kit if i is not None}
            for key in worn:
                expected_worn.setdefault(key, set()).add((role, tier))
            for swaps in ups.slots:
                for swap in swaps:
                    if swap.item.key in worn:
                        continue
                    if swap.delta > data.BEAT_TOLERANCE:  # (an item that needs a deity and beats the pick: ahead, a negative gap of at least a tenth)
                        gap = -max(1, int(swap.delta / kit.value * 1000 + 0.5))
                    else:
                        gap = max(0, int(-swap.delta / kit.value * 1000 + 0.5)) if swap.delta < 0 else 0
                    cell = expected_gap.setdefault(swap.item.key, {})
                    cell[(role, tier)] = min(gap, cell.get((role, tier), 10**6))
    assert {key: {c for c, slugs in use.worn.items() if slugs} for key, use in index.use.items() if use.worn} == expected_worn
    assert {key: {c: rows[0][1] for c, rows in use.runner.items()} for key, use in index.use.items() if use.runner} == expected_gap
    assert index.kit_count == len(shard.roles) * len(shard.tiers)


def test_every_item_the_default_answer_wears_is_worn_in_a_kit_of_the_index(fixture_trio):
    """The default answer is one of the kits (its build, its tier, its race), so what the page of an item has always said (the trios whose default answer wears it) is a part of what the index says."""
    index = reverse.build_index([fixture_trio])
    defaults = fixture_trio.defaults
    assert defaults.buffs == "own"
    for key in view.default_kit_keys(fixture_trio):
        assert (defaults.role, defaults.tier) in index.of(key).worn


def test_an_item_worn_in_every_kit_of_a_tier_says_all_of_them():
    both = [trio(slug, {("tank", 11): ["belt"], ("tank", 10): ["belt"] if slug.startswith("war") else []}, roles=("tank",)) for slug in ("war-clr-pal", "shd-mnk-ber")]
    text = words(reverse.build_index(both), "belt")
    assert text.startswith("Best in slot in all 2 kits at +11"), text
    assert "It is also best in slot for 1 kit at +10." in text  # (one of two at +10: not all)
    one = [trio("war-clr-pal", {("tank", 11): ["belt"]}, roles=("tank",))]
    assert words(reverse.build_index(one), "belt").startswith("Best in slot for 1 kit at +11"), "a single kit is not all of them"


# ---- the words the browser code repeats ----------------------------------------------------------------------------------------------------------------

STATIC = REPO / "pipeline" / "trioforge" / "site" / "static"


def test_the_names_of_the_builds_and_of_the_classes_in_the_code_of_the_zone_and_item_pages_are_the_pages_own():
    """``static/ui/my-trio.js`` says the builds and the classes in the same words as the pages do (``view.ROLE_LABELS``, ``classes.CLASS_NAMES``), in the order of the site's classes."""
    import re

    from trioforge.classes import CLASS_NAMES

    code = (STATIC / "ui" / "my-trio.js").read_text(encoding="utf-8")
    roles = re.search(r"export const ROLE_LABELS = \{(.*?)\};", code, re.S).group(1)
    assert dict(re.findall(r'(\w+): "([^"]+)"', roles)) == view.ROLE_LABELS
    classes = re.search(r"export const CLASS_NAMES = \{(.*?)\};", code, re.S).group(1)
    assert list(re.findall(r'(\w+): "([^"]+)"', classes)) == list(CLASS_NAMES.items())
    assert reverse.CLOSE_TENTHS == 10 and "under 0.1%" in code  # (the words of a gap: the same list of cases is held by tests-js/browse-pages.test.mjs)
