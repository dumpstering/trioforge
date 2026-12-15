"""Where the heroic stats of the Amplification show: the rows of Wear this, the table of tiers of an item page, the totals of a shard and the stats of a reincarnated player; and that a world with no
``tier.amplification`` (the frozen level-50 one) shows none of it.

Items are invented; the numbers are written out by hand from the client's table for +11 (20 -> 42, 40 -> 84) and the fifth of the untiered stat.
"""

import dataclasses
import json
import math

import frozen
import solver_helpers as H
from trioforge import rules as rules_module
from trioforge.model import formulas as fm
from trioforge.model.formulas import evaluate
from trioforge.model.items import SLOT_INSTANCES, at_tier
from trioforge.precompute import grid, shards
from trioforge.service import engine
from trioforge.site import content, view

REPO = frozen.REPO
LIVE = rules_module.load()
FROZEN = frozen.rules()


def record(stats, **changes):
    base = {
        "key": "w9102", "name": "Ring of Invented Tests", "slots": ["FINGER"], "classes": ["ALL"], "races": ["ALL"], "deity": None, "flags": [],
        "stats": dict(stats), "sv": {}, "weight": 0.1, "item_type": None, "weapon": None,
    }
    base.update(changes)
    return base


# ---- the row of Wear this -------------------------------------------------------------------------------------------------------------


def test_a_row_of_wear_this_names_the_heroic_stats_after_the_plain_ones():
    vec = at_tier(record({"AC": 10, "STR": 20, "STA": 40}), 11, LIVE)
    assert view.item_stat_text(vec) == "AC +23, STR +42, STA +84, Heroic STR +4, Heroic STA +8, Weight 0.1"  # (AC 10: 21 by the tier rule and a fifth of 10, 2)


def test_the_heroic_stats_come_in_the_order_of_the_model_and_before_the_haste_and_the_resists():
    vec = at_tier(record({"INT": 30, "WIS": 10, "AGI": 25, "HASTE": 20}, sv={"FIRE": 10}), 11, LIVE)
    assert view.item_stat_text(vec).split(", ") == ["AGI +52", "WIS +21", "INT +63", "Heroic AGI +5", "Heroic WIS +2", "Heroic INT +6", f"Haste +{vec.haste}%", "FR +23", "Weight 0.1"]  # (FR 10: 21 and a fifth, 2)


def test_a_row_below_the_top_tier_and_a_row_of_the_frozen_world_has_no_heroic_figure():
    assert "Heroic" not in view.item_stat_text(at_tier(record({"STR": 20, "STA": 40}), 10, LIVE))
    assert view.item_stat_text(at_tier(record({"STR": 20, "STA": 40}), 10, FROZEN)) == view.item_stat_text(at_tier(record({"STR": 20, "STA": 40}), 10, LIVE))


def test_a_negative_heroic_point_is_written_with_its_sign():
    vec = at_tier(record({"STR": -9, "STA": 10}), 11, LIVE)
    assert vec.heroic == {"STR": -1, "STA": 2}
    assert "Heroic STR " in view.item_stat_text(vec) and view.item_stat_text(vec).split(", ")[-3:-1] == ["Heroic STR " + view.fmt_signed(-1), "Heroic STA +2"]


# ---- the table of tiers of an item page ------------------------------------------------------------------------------------------------


def tiers_to_11(stats, rules=LIVE):
    return [at_tier(record(stats), tier, rules) for tier in range(12)]


def test_the_table_of_tiers_has_a_row_for_each_heroic_stat_with_a_figure_at_the_top_tier_only():
    rows = {row.key: row for row in view._rows(tiers_to_11({"STR": 20, "STA": 40, "CHA": 10}))}
    assert list(rows) == ["STR", "STA", "CHA", "HEROIC_STR", "HEROIC_STA", "WEIGHT"]
    assert rows["HEROIC_STR"].cells == ("0",) * 11 + ("4",) and rows["HEROIC_STA"].cells == ("0",) * 11 + ("8",)
    assert rows["HEROIC_STR"].label == "Heroic strength" and rows["HEROIC_STA"].label == "Heroic stamina"
    assert rows["STR"].cells[-1] == "42" and rows["STA"].cells[-1] == "84"


def test_an_item_with_no_heroic_stat_has_no_heroic_row_and_the_rows_below_the_top_are_what_they_were():
    assert [row.key for row in view._rows(tiers_to_11({"CHA": 10, "AC": 4}))] == ["AC", "CHA", "WEIGHT"]
    ten = [at_tier(record({"STR": 20}), tier, LIVE) for tier in range(11)]
    assert [row.key for row in view._rows(ten)] == ["STR", "WEIGHT"]


def test_the_rules_of_a_table_with_heroic_rows_name_the_amplification():
    book = content.load_rulebook(REPO / "rules" / "rules.json")
    with_heroic = view._rules_of(view._rows(tiers_to_11({"STR": 20})), book)
    assert [ref.id for ref in with_heroic] == ["tier.stat_rule", "tier.amplification", "tier.weight_pct", "tier.weight_floor"]
    without = view._rules_of(view._rows(tiers_to_11({"CHA": 20})), book)
    assert "tier.amplification" not in [ref.id for ref in without]


def test_the_rules_of_a_table_name_the_amplification_for_a_number_it_changed_that_is_no_heroic_row():
    """An item with charisma or a resist only has no heroic row, and its figure at +11 is still the Amplification's (a fifth of the untiered value): the page says ``amplified`` and the rule is named."""
    book = content.load_rulebook(REPO / "rules" / "rules.json")
    vecs = tiers_to_11({"CHA": 20})
    assert [row.key for row in view._rows(vecs)] == ["CHA", "WEIGHT"] and view._amplified(vecs[11]) and not view._amplified(vecs[10])
    assert [ref.id for ref in view._rules_of(view._rows(vecs), book, amplified=True)] == ["tier.stat_rule", "tier.amplification", "tier.weight_pct", "tier.weight_floor"]
    assert "tier.amplification" not in [ref.id for ref in view._rules_of((), book, amplified=True)]  # (no row, no table to name it under)
    assert view.stat_rule_ids(True) == (view.STAT_RULES[0], view.AMPLIFICATION_RULE, *view.STAT_RULES[1:]) and view.stat_rule_ids(False) == view.STAT_RULES
    assert view._amplified(dataclasses.replace(vecs[10], heroic={"STR": 1}))  # (a vector made by hand with a heroic stat counts as well)


# ---- the totals a shard publishes -----------------------------------------------------------------------------------------------------


TRIO = ("CLR", "WIZ", "ENC")


def kit_of(**heroic):
    kit = [None] * len(SLOT_INSTANCES)
    kit[SLOT_INSTANCES.index("HEAD")] = H.make_item("a", {"HEAD"}, stats={"STA": 40, "WIS": 30}, heroic=heroic)
    return kit


def vector(kit, profile):
    breakdown = evaluate(profile, kit)
    return dict(zip(shards.TOTALS_KEYS, grid.totals_vector(TRIO, 50, H.TABLES, None, kit, {}, breakdown), strict=True))


def test_the_totals_of_a_shard_have_the_heroic_points_in_the_hit_points_the_mana_and_the_endurance_the_window_prints():
    """The window prints the heroic points through the stamina, the bands and the average that the pools read, and the flat ten a point (the numbers of a real kit, worked out by hand, are in ``test_heroic_formulas``)."""
    profile = H.make_profile(TRIO, "ERU", {"HP": 1, "MANA": 1, "END": 1})
    plain, heroic = vector(kit_of(), profile), vector(kit_of(STA=6, WIS=3, INT=2, STR=4, AGI=1, DEX=3), profile)
    assert heroic["hp"] - plain["hp"] > 10 * 6  # (the flat points, and the stamina the pools read: 6 more of it)
    assert heroic["mana"] - plain["mana"] > 10 * (3 + 2 + 2)  # (a Cleric on WIS, a Wizard and an Enchanter on INT, and the bands)
    assert heroic["end"] - plain["end"] > 3 * 10 * ((4 + 6 + 1 + 3) // 4)  # (the window divides the sum by 4 as a whole number, then 10 for each of the three classes, and the average reads the points too)
    others = ("hp", "mana", "end", "atk", "ac")
    assert {key: heroic[key] for key in heroic if key not in others} == {key: plain[key] for key in plain if key not in others}
    assert heroic["atk"] == math.floor(evaluate(profile, kit_of(STA=6, WIS=3, INT=2, STR=4, AGI=1, DEX=3)).totals["atk"]) and heroic["atk"] > plain["atk"]  # (a point of heroic strength is a point of strength for the attack)


def test_the_totals_of_a_kit_with_no_heroic_stat_are_what_they_were():
    profile = H.make_profile(TRIO, "ERU", {"HP": 1, "MANA": 1, "END": 1})
    kit = kit_of()
    breakdown = evaluate(profile, kit)
    gear = {key: 0 for key in ("HP", "MANA", "END")}
    window = fm.stat_window(TRIO, 50, breakdown.totals["attributes"], gear, {}, H.TABLES, None)
    assert vector(kit, profile)["hp"] == window["HP"] and vector(kit, profile)["mana"] == window["MANA"] and vector(kit, profile)["end"] == window["END"]


# ---- the stats of a player who has reincarnated ------------------------------------------------------------------------------------------


def test_the_stats_of_a_reincarnated_player_are_the_three_of_the_cap_rule_and_the_heroic_points_are_not_in_them():
    """The line of the page says "Attribute cap 520. Past it: STR 525 counts as 521.": the total without the heroic points (the game's "current" label is the total minus them), the cap without them, and what the total counts
    as under that cap. The heroic points are outside of the cap and count in full on top, in the rows of the kit and the value; they would make the line say what the cap rule does not do."""
    profile = H.make_profile(TRIO, "ERU", {"HP": 1}, reincarnations=1)
    kit = [None] * len(SLOT_INSTANCES)
    kit[SLOT_INSTANCES.index("HEAD")] = H.make_item("a", {"HEAD"}, stats={"STA": 700, "STR": 100}, heroic={"STA": 6, "STR": 2})
    bare = [None] * len(SLOT_INSTANCES)
    bare[SLOT_INSTANCES.index("HEAD")] = H.make_item("a", {"HEAD"}, stats={"STA": 700, "STR": 100})
    body = engine.stats_of(evaluate(profile, kit), 1)
    assert body == engine.stats_of(evaluate(profile, bare), 1)  # (heroic points move none of the three)
    names = list(fm.ATTRIBUTES)
    sta = names.index("STA")
    total = evaluate(profile, kit).totals["attributes"]
    assert body["cap"] == 520 and body["totals"][sta] == total["STA"] and body["counted"][sta] == 520 + (total["STA"] - 520) // 5  # (the cap, and a fifth of what is past it)
    assert all(counted <= max(body["cap"], 520 + (value - 520) // 5) for counted, value in zip(body["counted"], body["totals"]))


def test_the_why_of_a_kit_with_a_heroic_stat_has_a_term_for_it_and_a_kit_without_one_has_none():
    from trioforge.precompute import kitwhy

    profile = H.make_profile(TRIO, "ERU", {"HP": 1})
    plain = H.make_item("a", {"HEAD"}, stats={"STA": 40})
    head = SLOT_INSTANCES.index("HEAD")
    kit = [None] * len(SLOT_INSTANCES)
    kit[head] = plain
    assert [term for term, _, _ in kitwhy.why_places(profile, kit, None, None)[head]["loss"]] == ["STA"]
    kit[head] = dataclasses.replace(plain, heroic={"STA": 5})
    place = kitwhy.why_places(profile, kit, None, None)[head]
    assert place["key"] == "a" and sorted(term for term, _, _ in place["loss"]) == ["HEROIC_STA", "STA"]
    assert all(loss > 0 for _, loss, _ in place["loss"])  # (10 hit points a point of heroic stamina, besides the stamina the point counts as)
    kit[head] = dataclasses.replace(plain, heroic={"STA": 0})  # (a zero entry is no heroic stat)
    assert [term for term, _, _ in kitwhy.why_places(profile, kit, None, None)[head]["loss"]] == ["STA"]


# ---- a world with no amplification --------------------------------------------------------------------------------------------------------


def test_no_item_of_the_frozen_world_has_a_heroic_stat_at_any_tier_and_no_kit_of_it_has_the_key_in_its_totals():
    path = frozen.CATALOG
    items = json.loads(path.read_text(encoding="utf-8"))["items"]
    step = max(1, len(items) // 400)
    for item in items[::step]:
        if not item.get("slots"):
            continue
        for tier in (0, 4, 10):
            assert at_tier(item, tier, FROZEN).heroic == {}, (item["key"], tier)
    profile = H.make_profile(TRIO, "ERU", {"HP": 1})
    assert "heroic" not in evaluate(profile, [None] * len(SLOT_INSTANCES)).totals
