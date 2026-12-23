"""How every rule depends on the level (free, per-level, carried, display), and the two ways a rules document is read.

``rules/levels.json`` holds one row for each rule id; ``trioforge.rules`` refuses any document with an id that has no row. A document that carries ``strict_levels`` is read strictly (a per-level rule is read at a
named level and nothing falls back); a document without it, the frozen level-50 one, is read as it always was. The documents of these tests are made in memory from the frozen rules (level 50) or the live
rules, so that no file is written.
"""

from __future__ import annotations

import ast
import copy
import json
import re
import sys
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

import frozen
import levels
import trioforge.model.items as items_module
import trioforge.rules as rules_module
from trioforge.rules import Rules, RulesError, RulesLevelError

REPO = Path(__file__).resolve().parents[2]
LEVELS_PATH = REPO / "rules" / "levels.json"
LEVELS_SCHEMA = REPO / "rules" / "levels.schema.json"
PACKAGE = REPO / "pipeline" / "trioforge"
CLASSES = ("free", "per-level", "carried", "display")


def live_data():
    return json.loads((REPO / "rules" / "rules.json").read_text(encoding="utf-8"))


def frozen_data():
    return json.loads(frozen.RULES_FILE.read_text(encoding="utf-8"))


def table():
    return {row["id"]: row for row in json.loads(LEVELS_PATH.read_text(encoding="utf-8"))["classes"]}


def rule_of(data, rule_id):
    return next(rule for rule in data["rules"] if rule["id"] == rule_id)


def strict(data, level=None):
    """A copy of ``data`` that carries the strict field, at ``level`` when one is given (the rules that say a value for the level are the caller's to change). A strict document holds ``weapons.listed_bonus``,
    so a frozen document made strict is given the live rule, and it holds no alternative of a per-level rule (the loader refuses one: it would have to say its level)."""
    data = levels.make_strict(data)
    if level is not None:
        rule_of(data, "level.current")["value"] = level
        rule_of(data, "level.spell_knowledge")["value"] = min(rule_of(live_data(), "level.spell_knowledge")["value"], level)  # (the live learn limit, or the level when that is lower: a limit above the level is refused)
    return data


def flipped(data):
    """A strict copy of ``data`` for level 55 as the flip makes it: the level-55 value is the value and no rule keeps an entry for 50 (the Monk curve, the dual-wield factor)."""
    data = strict(data, 55)
    curve = rule_of(data, "monk.weight_curve")
    curve["value"] = curve.pop("levels")["55"]
    rule_of(data, "weapons.dual_wield_factor")["value"] = {"with_monk": 0.83, "without_monk": 0.76}
    return data


def ids_of_class(name):
    return sorted(row_id for row_id, row in table().items() if row["class"] == name)


# ---- the table: one row for each id, held to a schema of its own ---------------------------------------------------------------------------------------


def test_the_table_is_valid_by_its_schema_and_every_class_is_one_of_the_four():
    document = json.loads(LEVELS_PATH.read_text(encoding="utf-8"))
    schema = json.loads(LEVELS_SCHEMA.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    assert not list(Draft202012Validator(schema).iter_errors(document))
    assert {row["class"] for row in document["classes"]} <= set(CLASSES)
    assert all("\n" not in row["reason"] and row["reason"].strip() for row in document["classes"])  # (one line of reason)


def test_the_table_has_one_row_for_each_id_of_the_live_and_the_frozen_document_and_no_other():
    rows = [row["id"] for row in json.loads(LEVELS_PATH.read_text(encoding="utf-8"))["classes"]]
    assert len(rows) == len(set(rows))
    held = {rule["id"] for data in (live_data(), frozen_data()) for rule in data["rules"]}
    assert sorted(set(rows) - held) == [], "a row names an id that neither the live nor the frozen document holds"
    assert sorted(held - set(rows)) == [], "an id of a document has no row"


def test_the_loader_refuses_a_second_row_for_an_id_and_a_table_that_breaks_its_schema(tmp_path):
    rows = json.loads(LEVELS_PATH.read_text(encoding="utf-8"))["classes"]
    twice = tmp_path / "twice.json"
    twice.write_text(json.dumps({"classes": [*rows, dict(rows[0], **{"class": "carried"})]}), encoding="utf-8")
    with pytest.raises(RulesError, match=re.escape(rows[0]["id"])) as error:
        rules_module.load_classes(twice)
    assert "twice" in str(error.value)
    other = tmp_path / "other.json"
    other.write_text(json.dumps({"classes": [dict(rows[0], **{"class": "sometimes"})]}), encoding="utf-8")
    with pytest.raises(RulesError):
        rules_module.load_classes(other)
    blank = tmp_path / "blank.json"
    blank.write_text(json.dumps({"classes": [dict(rows[0], reason=" ")]}), encoding="utf-8")
    with pytest.raises(RulesError):
        rules_module.load_classes(blank)
    assert rules_module.load_classes()[rows[0]["id"]] == rows[0]["class"]  # (the table of the code's own checkout is what is read with no path)


def test_the_counts_of_the_classes_are_the_ones_the_table_documents():
    counts = {name: len(ids_of_class(name)) for name in CLASSES}
    assert counts == {"free": 32, "per-level": 2, "carried": 45, "display": 21}
    assert ids_of_class("per-level") == ["monk.weight_curve", "weapons.dual_wield_factor"]


# ---- loading a document: every id has a class ----------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("make", [frozen_data, lambda: strict(frozen_data())])
def test_a_document_with_an_id_that_has_no_row_is_refused_strict_or_not(make):
    data = make()
    extra = copy.deepcopy(rule_of(data, "stats.hard_cap"))
    extra["id"] = "invented.rule"
    data["rules"].append(extra)
    with pytest.raises(RulesError) as error:
        Rules(data)
    assert "invented.rule" in str(error.value) and "levels.json" in str(error.value)


def test_the_class_table_is_not_a_choice_of_the_caller_in_production_code():
    # the loader takes a table only for the tests of the loader itself: nothing of the package passes one
    for path in PACKAGE.rglob("*.py"):
        if "static" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, (ast.Attribute, ast.Name)):
                name = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
                if name in ("Rules", "load") and any(keyword.arg == "classes" for keyword in node.keywords):
                    pytest.fail(f"{path.relative_to(PACKAGE).as_posix()}:{node.lineno} gives the loader a class table of its own")


# ---- the frozen document reads as it always did --------------------------------------------------------------------------------------------------------


def test_the_frozen_document_is_not_strict_and_reads_by_the_earlier_rule_in_every_detail():
    rules = frozen.rules()
    assert rules.strict is False
    curve55 = rule_of(frozen_data(), "monk.weight_curve")["levels"]["55"]
    assert rules.get("monk.weight_curve", 55) == curve55
    assert rules.get("monk.weight_curve", 50) == rules.get("monk.weight_curve") == rule_of(frozen_data(), "monk.weight_curve")["value"]
    assert rules.get("monk.weight_curve", 60) == rules.get("monk.weight_curve")  # (a level without an entry falls back to value)
    assert rules.get("mana.base_l50", 55) == 900  # (the earlier rule: a level-55 read of a rule with no entry is the level-50 value)
    assert rules.get("weapons.dual_wield_factor") == rules.get("weapons.dual_wield_factor", 55) == {"with_monk": 0.83, "without_monk": 0.69}
    assert rules.get("level.current") == 50


def test_the_frozen_document_has_no_spell_knowledge_and_a_document_that_is_not_strict_without_it_has_the_learn_limit_of_its_level():
    rules = frozen.rules()
    assert not rules.has("level.spell_knowledge")
    with pytest.raises(KeyError):
        rules.get("level.spell_knowledge")
    assert rules_module.learn_limit(rules) == 50
    assert rules_module.learn_limit(rules, 40) == 40
    held = frozen_data()
    held["rules"].append(copy.deepcopy(rule_of(live_data(), "level.spell_knowledge")))
    with pytest.raises(RulesError, match="above the level 50"):
        Rules(held)  # (the live limit is the live level, 55: a document of level 50 cannot hold it)
    rule_of(held, "level.spell_knowledge")["value"] = 50
    assert rules_module.learn_limit(Rules(held)) == 50  # (a document that is not strict may hold it: the lesser of the rule and the level)
    rule_of(held, "level.spell_knowledge")["value"] = 40
    assert rules_module.learn_limit(Rules(held)) == 40


def test_a_strict_document_without_the_spell_knowledge_rule_is_refused_where_it_used_to_have_the_learn_limit_of_its_level():
    data = flipped(frozen_data())  # (strict, level 55, and holding the rule: the helper adds it)
    assert rules_module.learn_limit(Rules(data)) == 55
    with pytest.raises(RulesError, match=r"level\.spell_knowledge"):
        Rules(without(data, "level.spell_knowledge"))  # (it used to load, and have the learn limit 55)


def test_the_learn_limit_of_a_strict_document_never_falls_back_to_the_level():
    rules = Rules(live_data())
    assert rules_module.learn_limit(rules) == 55
    del rules._by_id["level.spell_knowledge"]  # (a loaded strict document cannot lack it: this is what the answer would be if one did)
    with pytest.raises(KeyError):
        rules_module.learn_limit(rules)


def test_a_document_that_is_not_strict_must_be_for_level_50():
    data = frozen_data()
    rule_of(data, "level.current")["value"] = 55
    with pytest.raises(RulesError, match="level 50"):
        Rules(data)
    assert Rules(flipped(frozen_data())).strict is True  # (strict at 55 is allowed)


@pytest.mark.parametrize("value", [55.0, "55", True], ids=["float", "text", "bool"])
def test_the_level_of_a_document_that_is_not_strict_is_a_whole_number_too(value):
    data = frozen_data()
    rule_of(data, "level.current")["value"] = value  # (55.0 in a document that is not strict passed the refusal of levels above 50 and was read as no level at all)
    with pytest.raises(RulesError, match="level.current") as error:
        Rules(data)
    assert any(problem.startswith(f"level.current is {value!r}: the level a document is for is a whole number") for problem in error.value.problems), error.value.problems


@pytest.mark.parametrize("value", [55.0, "55", True], ids=["float", "text", "bool"])
def test_the_level_of_a_strict_document_is_a_whole_number(value):
    data = live_data()
    rule_of(data, "level.current")["value"] = value
    with pytest.raises(RulesError, match="level.current") as error:
        Rules(data)
    # the text of the problem of every document (a strict one is told too, by an older message, that it must say its level, in words that hold "level.current" and "whole number" as well: those words do not tell the two apart)
    assert any(problem.startswith(f"level.current is {value!r}: the level a document is for is a whole number") for problem in error.value.problems), error.value.problems
    assert any(problem.startswith("a strict document is for a level, and says which in level.current") for problem in error.value.problems)


def test_a_whole_number_level_is_read_in_both_kinds_of_document():
    assert Rules(frozen_data()).get("level.current") == 50 and Rules(live_data()).get("level.current") == 55


# ---- a strict document ---------------------------------------------------------------------------------------------------------------------------------


def test_a_per_level_rule_of_a_strict_document_is_read_at_a_named_level_and_nothing_falls_back():
    data = strict(frozen_data())  # level 50, monk.weight_curve has an entry for 55, weapons.dual_wield_factor has none
    rules = Rules(data)
    assert rules.strict is True
    curve = rule_of(data, "monk.weight_curve")
    assert rules.get("monk.weight_curve", 50) == curve["value"]  # (the value is the value at the document's own level)
    assert rules.get("monk.weight_curve", 55) == curve["levels"]["55"]  # (an entry is the value at the level it names)
    for level in (1, 49, 54, 56, 60):
        with pytest.raises(RulesLevelError, match="monk.weight_curve"):
            rules.get("monk.weight_curve", level)
    with pytest.raises(RulesLevelError, match="level"):
        rules.get("monk.weight_curve")  # (a read with no level raises)
    assert rules.get("weapons.dual_wield_factor", 50) == {"with_monk": 0.83, "without_monk": 0.69}
    with pytest.raises(RulesLevelError):
        rules.get("weapons.dual_wield_factor", 55)  # (no entry for 55: not the level-50 value)
    with pytest.raises(RulesLevelError):
        rules.get("weapons.dual_wield_factor")


def test_a_free_or_a_carried_rule_of_a_strict_document_answers_the_same_with_or_without_a_level():
    data = flipped(frozen_data())
    rules = Rules(data)
    for rule_id in ("stats.hard_cap", "hp.natural_durability_pct", "effects.focus_value", "roles.templates", "tier.socket_open", "level.current"):
        value = rule_of(data, rule_id)["value"]
        assert rules.get(rule_id) == value
        assert rules.get(rule_id, 50) == value == rules.get(rule_id, 55) == rules.get(rule_id, 12)
    assert rules.get("level.current") == 55


def test_a_level_that_is_no_integer_is_still_refused_in_a_strict_document():
    rules = Rules(strict(frozen_data()))
    for level in (55.0, "55", True, None):
        with pytest.raises(TypeError):
            rules.get("monk.weight_curve", level)
        with pytest.raises(TypeError):
            rules.get("stats.hard_cap", level)
    with pytest.raises(ValueError):
        rules.get("stats.hard_cap", -1)


def test_a_strict_document_after_the_flip_holds_level_55_values_and_no_entry_for_level_50():
    rules = Rules(flipped(frozen_data()))
    assert rules.get("monk.weight_curve", 55)["full_bonus_ac"] == 80
    assert rules.get("weapons.dual_wield_factor", 55) == {"with_monk": 0.83, "without_monk": 0.76}
    for rule_id in ("monk.weight_curve", "weapons.dual_wield_factor"):
        with pytest.raises(RulesLevelError):
            rules.get(rule_id, 50)  # (a level left at 50 anywhere raises at the first run instead of answering)


def test_a_strict_document_refuses_levels_on_a_rule_that_is_not_per_level_and_a_level_entry_for_its_own_level():
    data = strict(frozen_data())
    rule_of(data, "stats.hard_cap")["levels"] = {"55": 600}
    with pytest.raises(RulesError, match="stats.hard_cap"):
        Rules(data)
    data = strict(frozen_data())
    rule_of(data, "monk.weight_curve")["levels"]["50"] = rule_of(data, "monk.weight_curve")["value"]
    with pytest.raises(RulesError, match="monk.weight_curve"):
        Rules(data)
    data = strict(frozen_data())
    del data["rules"][0]  # (a strict document is for a level: it must say which)
    with pytest.raises(RulesError, match="level.current"):
        Rules(data)


def test_the_strict_field_is_true_or_absent():
    data = frozen_data()
    data["strict_levels"] = False
    with pytest.raises(RulesError):
        Rules(data)


# ---- a strict document holds a rule for every row of the class table -----------------------------------------------------------------------------------


def without(data, *ids):
    """``data`` less the rules of these ids."""
    data = copy.deepcopy(data)
    data["rules"] = [rule for rule in data["rules"] if rule["id"] not in ids]
    return data


def test_a_strict_copy_of_the_live_document_without_the_spell_knowledge_rule_is_refused():
    with pytest.raises(RulesError, match=r"level\.spell_knowledge"):
        Rules(without(live_data(), "level.spell_knowledge"))


def test_a_strict_copy_of_the_live_document_without_the_dual_wield_factor_is_refused():
    with pytest.raises(RulesError, match=r"weapons\.dual_wield_factor"):
        Rules(without(live_data(), "weapons.dual_wield_factor"))


def test_the_strict_live_document_without_any_id_of_the_class_table_is_refused_and_the_problem_names_it():
    assert Rules(live_data()).strict and set(table()) == {rule["id"] for rule in live_data()["rules"]}  # (the live document holds every row)
    for rule_id in table():
        with pytest.raises(RulesError) as error:
            Rules(without(live_data(), rule_id))
        named = [problem for problem in error.value.problems if "rules/levels.json" in problem and f"{rule_id}" in problem]
        assert named, f"no problem names {rule_id}: {error.value.problems}"


def test_the_problem_names_every_missing_id_once_and_only_those():
    gone = ("level.spell_knowledge", "weapons.dual_wield_factor", "stats.hard_cap")
    with pytest.raises(RulesError) as error:
        Rules(without(live_data(), *gone))
    [problem] = [problem for problem in error.value.problems if "rules/levels.json" in problem]
    assert all(rule_id in problem for rule_id in gone)
    assert "3" in problem and "strict" in problem
    assert not any(rule_id in problem for rule_id in table() if rule_id not in gone)


def test_a_rule_that_is_superseded_is_a_rule_of_the_document_and_reading_it_raises():
    data = live_data()
    rule_of(data, "level.spell_knowledge")["status"] = "superseded"  # (a retired rule is in the document: the id is not missing, and nothing answers for it)
    rules = Rules(data)
    with pytest.raises(KeyError):
        rules_module.learn_limit(rules)


def test_a_document_that_is_not_strict_is_not_held_to_it_and_the_frozen_document_still_loads():
    frozen = Rules(frozen_data())
    assert frozen.strict is False
    assert {"level.spell_knowledge", "level.spell_expansions", "weapons.listed_bonus", "haste.wear_best", "tier.top", "tier.amplification", "tier.negatives_grow", "archery.arrow", "archery.quiver"} == set(table()) - {rule["id"] for rule in frozen_data()["rules"]}  # (the nine rules added since)
    assert Rules(without(frozen_data(), "stats.hard_cap", "mana.base_l50")).strict is False  # (no strict field: any row may be missing)


def test_the_helper_that_makes_a_frozen_document_strict_adds_the_rules_the_frozen_file_lacks_and_nothing_else():
    made = levels.make_strict(frozen_data())
    assert {rule["id"] for rule in made["rules"]} == set(table())
    assert [rule["id"] for rule in made["rules"][: len(frozen_data()["rules"])]] == [rule["id"] for rule in frozen_data()["rules"]]
    assert {rule["id"] for rule in made["rules"][len(frozen_data()["rules"]) :]} == {"weapons.listed_bonus", "level.spell_knowledge", "level.spell_expansions", "haste.wear_best", "tier.top", "tier.amplification", "tier.negatives_grow", "archery.arrow", "archery.quiver"}
    assert Rules(made).strict is True
    for rule in made["rules"][len(frozen_data()["rules"]) :]:
        live = rule_of(live_data(), rule["id"])
        assert rule == (live | {"value": 50} if rule["id"] == "level.spell_knowledge" else live)  # (the learn limit is the level of the document, 50, where the live one, 55, is above it)


# ---- the live document ---------------------------------------------------------------------------------------------------------------------------------


def test_the_live_document_is_read_strictly_and_gives_each_per_level_rule_a_value_for_its_own_level():
    data = live_data()
    assert data.get("strict_levels") is True
    rules = Rules(data)
    level = rules.get("level.current")
    for rule_id in ids_of_class("per-level"):
        assert rules.get(rule_id, level) == rule_of(data, rule_id)["value"]
        with pytest.raises(RulesLevelError):
            rules.get(rule_id)
        assert set(rule_of(data, rule_id).get("levels", {})) <= {"55"} and str(level) not in rule_of(data, rule_id).get("levels", {})


def test_the_live_document_holds_a_learn_limit_that_the_live_spell_file_was_made_for():
    rules = Rules(live_data())
    assert rules.has("level.spell_knowledge") and rules.get("level.spell_knowledge") == 55
    assert rules_module.learn_limit(rules) == 55
    assert json.loads((REPO / "derived" / "client" / "effect-spells.json").read_text(encoding="utf-8"))["cap"] == 55


def test_the_learn_limit_is_never_above_the_level():
    data = live_data()
    rule_of(data, "level.spell_knowledge")["value"] = rule_of(data, "level.current")["value"] + 1
    with pytest.raises(RulesError, match="spell_knowledge"):
        Rules(data)


# ---- the top tier of an item and the slot it opens --------------------------------------------------------------------------------------------------------

TOP = "tier.top"
AMPLIFICATION = "tier.amplification"
LIVE_AMPLIFICATION = {
    "tier": 11, "divisor": 5, "stats": ["STR", "STA", "AGI", "DEX", "WIS", "INT"], "haste": 5, "damage": 5,
    "plain": ["AC", "HP", "MANA", "END", "CHA", "FIRE", "COLD", "MAGIC", "POISON", "DISEASE", "CORRUPTION"],
}  # fmt: skip
#: the five terms every document holds; ``plain`` is the one that a document of an earlier release may lack
REQUIRED_AMPLIFICATION_TERMS = ("tier", "divisor", "stats", "haste", "damage")


def not_strict_with_the_tier_rules(top=11, **amplification):
    """The frozen document (not strict, level 50) given the two rules of the top tier from the live one; ``top`` is the value of ``tier.top`` and the keywords change the value of ``tier.amplification`` (its tier follows ``top``)."""
    data = frozen_data()
    for rule_id in (TOP, AMPLIFICATION):
        data["rules"].append(copy.deepcopy(rule_of(live_data(), rule_id)))
    rule_of(data, TOP)["value"] = top
    rule_of(data, AMPLIFICATION)["value"] = {**LIVE_AMPLIFICATION, "tier": top, **amplification}
    return data


def strict_with_the_tier_rules(top=11, **amplification):
    """The live document (strict) with ``tier.top`` set to ``top`` and the value of ``tier.amplification`` changed by the keywords (its tier follows ``top``)."""
    data = live_data()
    rule_of(data, TOP)["value"] = top
    rule_of(data, AMPLIFICATION)["value"] = {**LIVE_AMPLIFICATION, "tier": top, **amplification}
    return data


DOCUMENTS = {"strict": strict_with_the_tier_rules, "not strict": not_strict_with_the_tier_rules}


def test_the_live_document_holds_the_top_tier_and_the_amplification_and_the_readers_give_them():
    rules = Rules(live_data())
    assert rules_module.top_tier(rules) == 11
    assert rules_module.amplification(rules) == LIVE_AMPLIFICATION
    assert rules.get(TOP) == 11 and rules.get(AMPLIFICATION) == LIVE_AMPLIFICATION  # (carried rules: read at any level, with no level named)
    assert (rules.seal(TOP), rules.seal(AMPLIFICATION)) == ("developer", "measured")  # (the client's own calculation, which the readings of players agree with)
    assert (table()[TOP]["class"], table()[AMPLIFICATION]["class"]) == ("carried", "carried")
    assert rules_module.amplification(rules)["tier"] == rules_module.top_tier(rules)


def test_the_reason_of_the_amplification_row_says_why_the_rule_is_carried():
    reason = table()[AMPLIFICATION]["reason"]
    assert "haste" in reason and "damage" in reason and "top tier" in reason  # (the terms that follow the client and have been read in the game, and the tier that follows the top)


def test_the_amplification_is_a_copy_the_caller_may_change():
    rules = Rules(live_data())
    value = rules_module.amplification(rules)
    value["stats"].append("CHA")
    value["divisor"] = 1
    assert rules_module.amplification(rules) == LIVE_AMPLIFICATION


def test_the_ceiling_is_11_the_default_top_is_the_one_of_the_item_model_and_the_stats_are_the_six_heroic_attributes():
    assert rules_module.TOP_TIER_CEILING == 11
    assert rules_module.DEFAULT_TOP_TIER == items_module.MAX_TIER == 10  # (the top of a document that does not say, and the constant of the item model that stays 10)
    assert tuple(rules_module.AMPLIFICATION_STAT_KEYS) == tuple(items_module.HEROIC_KEYS)  # (the item model has a heroic form for those six and no other stat, so the loader allows no other)
    assert set(LIVE_AMPLIFICATION["stats"]) <= set(rules_module.AMPLIFICATION_STAT_KEYS)
    assert tuple(rules_module.AMPLIFICATION_PLAIN_KEYS) == (*items_module.PLAIN_STAT_KEYS, *items_module.SV_KEYS)  # (the stats and the resists that the item model adds a fifth of: no other, attack and the regens among them)
    assert set(LIVE_AMPLIFICATION["plain"]) <= set(rules_module.AMPLIFICATION_PLAIN_KEYS)
    assert set(LIVE_AMPLIFICATION["plain"]).isdisjoint(items_module.HEROIC_KEYS) and "ATK" not in rules_module.AMPLIFICATION_PLAIN_KEYS


def test_a_document_that_is_not_strict_and_holds_neither_rule_tops_out_at_10_and_has_no_amplification():
    rules = frozen.rules()
    assert not rules.strict and not rules.has(TOP) and not rules.has(AMPLIFICATION)
    assert rules_module.top_tier(rules) == 10
    assert rules_module.amplification(rules) is None
    with pytest.raises(KeyError):
        rules.get(TOP)


def test_a_document_that_is_not_strict_may_hold_the_rules_and_is_read_by_them():
    rules = Rules(not_strict_with_the_tier_rules())
    assert rules.strict is False
    assert rules_module.top_tier(rules) == 11 and rules_module.amplification(rules) == LIVE_AMPLIFICATION
    ten = Rules(not_strict_with_the_tier_rules(top=10, haste=7, damage=4))
    assert rules_module.top_tier(ten) == 10
    assert rules_module.amplification(ten) == {**LIVE_AMPLIFICATION, "tier": 10, "haste": 7, "damage": 4}  # (the haste term of the live document is 5 and its damage term 5; a document may hold others)


def test_a_strict_document_holds_the_top_tier_and_the_amplification_and_the_loader_names_the_one_it_lacks():
    for rule_id in (TOP, AMPLIFICATION):
        with pytest.raises(RulesError, match=rule_id.replace(".", r"\.")) as error:
            Rules(without(live_data(), rule_id))
        assert any("rules/levels.json" in problem and rule_id in problem for problem in error.value.problems)


def test_a_strict_document_never_falls_back_to_a_top_of_10_and_a_retired_rule_is_not_answered_for():
    rules = Rules(live_data())
    del rules._by_id[TOP]  # (a loaded strict document cannot lack it: this is what the answer would be if one did)
    with pytest.raises(KeyError):
        rules_module.top_tier(rules)
    data = live_data()
    rule_of(data, TOP)["status"] = "superseded"
    with pytest.raises(KeyError):
        rules_module.top_tier(Rules(data))  # (retired: the same, and nothing falls back to 10)
    rule_of(data, TOP)["status"] = "active"
    rule_of(data, AMPLIFICATION)["status"] = "superseded"
    assert rules_module.amplification(Rules(data)) is None  # (a retired amplification is no slot)


def test_a_retired_top_tier_of_a_document_that_is_not_strict_is_not_read_and_it_tops_out_at_10():
    data = not_strict_with_the_tier_rules()
    rule_of(data, TOP)["status"] = "superseded"
    rule_of(data, TOP)["value"] = 9  # (history: a retired rule keeps whatever it said)
    rule_of(data, AMPLIFICATION)["value"]["tier"] = 10
    rules = Rules(data)
    assert rules_module.top_tier(rules) == 10
    assert rules_module.amplification(rules)["tier"] == 10


@pytest.mark.parametrize("top", [10, 11])
@pytest.mark.parametrize("kind", sorted(DOCUMENTS))
def test_a_top_tier_from_10_to_the_ceiling_is_loaded(kind, top):
    assert rules_module.top_tier(Rules(DOCUMENTS[kind](top=top))) == top


@pytest.mark.parametrize("value", [9, 12, 0, -1, 100, 10.0, 11.0, 10.5, "11", True, False, [11], {"top": 11}], ids=repr)
@pytest.mark.parametrize("kind", sorted(DOCUMENTS))
def test_a_top_tier_that_is_not_a_whole_number_from_10_to_the_ceiling_is_refused(kind, value):
    data = DOCUMENTS[kind]()
    rule_of(data, TOP)["value"] = value
    with pytest.raises(RulesError, match=r"tier\.top"):
        Rules(data)


@pytest.mark.parametrize("kind", sorted(DOCUMENTS))
def test_a_top_tier_above_the_ceiling_is_refused_by_the_ceiling_the_module_names(kind):
    data = DOCUMENTS[kind]()
    rule_of(data, TOP)["value"] = rules_module.TOP_TIER_CEILING + 1
    with pytest.raises(RulesError, match=r"tier\.top is 12.*10 to 11"):
        Rules(data)


@pytest.mark.parametrize("kind", sorted(DOCUMENTS))
def test_a_top_tier_that_waits_for_a_value_is_refused(kind):
    data = DOCUMENTS[kind]()
    rule_of(data, TOP).update({"value": None, "status": "open", "test": "B4"})  # (an open rule may hold null: the top tier may not)
    with pytest.raises(RulesError, match=r"tier\.top"):
        Rules(data)
    rule_of(data, TOP).update({"value": None, "status": "active"})
    with pytest.raises(RulesError, match=r"tier\.top"):
        Rules(data)  # (and the schema refuses a null on a rule that is not open)


@pytest.mark.parametrize("rule_id", [TOP, AMPLIFICATION])
@pytest.mark.parametrize("kind", sorted(DOCUMENTS))
def test_the_top_tier_and_the_amplification_have_no_values_by_level(kind, rule_id):
    data = DOCUMENTS[kind]()
    rule = rule_of(data, rule_id)
    rule["levels"] = {"50": copy.deepcopy(rule["value"])}  # (a read of a document that is not strict with no level means level 50, and would take this: nothing could hold it to the checks of the value)
    with pytest.raises(RulesError, match=rf"{rule_id.replace('.', r'[.]')}.*levels"):
        Rules(data)


#: a change to the value of the amplification for each way it can be malformed, by the name of the defect
MALFORMED_AMPLIFICATIONS = {
    "tier below the top": {"tier": 10},
    "tier above the top": {"tier": 12},
    "tier a float": {"tier": 11.0},
    "tier a text": {"tier": "11"},
    "tier a truth value": {"tier": True},
    "divisor zero": {"divisor": 0},
    "divisor negative": {"divisor": -5},
    "divisor a float": {"divisor": 5.0},
    "divisor a text": {"divisor": "5"},
    "divisor a truth value": {"divisor": True},
    "stats a text": {"stats": "STR"},
    "stats an object": {"stats": {"STR": 1}},
    "stats a key the model does not have": {"stats": ["STR", "LUCK"]},
    "stats with charisma": {"stats": ["STR", "CHA"]},
    "stats with armor class": {"stats": ["STR", "AC"]},
    "stats with hit points": {"stats": ["STR", "HP"]},
    "stats with mana": {"stats": ["STR", "MANA"]},
    "stats with endurance": {"stats": ["STR", "END"]},
    "stats with attack": {"stats": ["STR", "ATK"]},
    "stats a key in lower case": {"stats": ["str"]},
    "stats a member that is no text": {"stats": ["STR", 5]},
    "stats a key twice": {"stats": ["STR", "STR"]},
    "haste negative": {"haste": -1},
    "haste a float": {"haste": 1.5},
    "haste a whole float": {"haste": 5.0},
    "haste a text": {"haste": "5"},
    "haste a truth value": {"haste": True},
    "damage negative": {"damage": -1},
    "damage a float": {"damage": 0.5},
    "damage a text": {"damage": "4"},
    "damage a truth value": {"damage": False},
    "plain a text": {"plain": "CHA"},
    "plain an object": {"plain": {"CHA": 1}},
    "plain with attack": {"plain": ["CHA", "ATK"]},
    "plain with an attribute": {"plain": ["CHA", "STR"]},
    "plain with a regen": {"plain": ["HPREG"]},
    "plain with haste": {"plain": ["HASTE"]},
    "plain a key the model does not have": {"plain": ["CHA", "LUCK"]},
    "plain a key in lower case": {"plain": ["cha"]},
    "plain a member that is no text": {"plain": ["CHA", 5]},
    "plain a key twice": {"plain": ["CHA", "CHA"]},
    "plain null": {"plain": None},
}


@pytest.mark.parametrize("defect", sorted(MALFORMED_AMPLIFICATIONS))
@pytest.mark.parametrize("kind", sorted(DOCUMENTS))
def test_a_malformed_amplification_is_refused(kind, defect):
    data = DOCUMENTS[kind]()
    rule_of(data, AMPLIFICATION)["value"].update(MALFORMED_AMPLIFICATIONS[defect])
    with pytest.raises(RulesError, match=r"tier\.amplification"):
        Rules(data)


@pytest.mark.parametrize("kind", sorted(DOCUMENTS))
def test_an_amplification_with_a_key_missing_or_one_more_or_that_is_no_object_is_refused(kind):
    for key in REQUIRED_AMPLIFICATION_TERMS:  # (``plain`` may be missing: see the test below)
        data = DOCUMENTS[kind]()
        del rule_of(data, AMPLIFICATION)["value"][key]
        with pytest.raises(RulesError, match=rf"tier\.amplification.*{key}"):
            Rules(data)
    data = DOCUMENTS[kind]()
    rule_of(data, AMPLIFICATION)["value"]["hast"] = 5  # (a misspelled term would be dropped without a word)
    with pytest.raises(RulesError, match=r"tier\.amplification.*hast"):
        Rules(data)
    for value in ([], [11], 5, "11", True, {}):
        data = DOCUMENTS[kind]()
        rule_of(data, AMPLIFICATION)["value"] = value
        with pytest.raises(RulesError, match=r"tier\.amplification"):
            Rules(data)
    data = DOCUMENTS[kind]()
    rule_of(data, AMPLIFICATION).update({"value": None, "status": "open", "test": "B4"})
    with pytest.raises(RulesError, match=r"tier\.amplification"):
        Rules(data)


@pytest.mark.parametrize("kind", sorted(DOCUMENTS))
def test_the_amplification_tier_must_be_the_top_tier_of_the_same_document(kind):
    for top in (10, 11):
        for tier in (10, 11):
            data = DOCUMENTS[kind](top=top)
            rule_of(data, AMPLIFICATION)["value"]["tier"] = tier
            if tier == top:
                assert rules_module.amplification(Rules(data))["tier"] == top
            else:
                with pytest.raises(RulesError, match=rf"tier\.amplification.*{tier}.*top.*{top}"):
                    Rules(data)


def test_the_amplification_of_a_document_that_is_not_strict_without_a_top_tier_rule_is_held_to_the_default_top_of_10():
    data = not_strict_with_the_tier_rules(top=10)
    data["rules"] = [rule for rule in data["rules"] if rule["id"] != TOP]
    assert rules_module.amplification(Rules(data))["tier"] == 10 and rules_module.top_tier(Rules(data)) == 10
    rule_of(data, AMPLIFICATION)["value"]["tier"] = 11
    with pytest.raises(RulesError, match=r"tier\.amplification.*11.*top.*10"):
        Rules(data)


@pytest.mark.parametrize("kind", sorted(DOCUMENTS))
def test_an_amplification_with_other_terms_that_are_well_formed_is_loaded(kind):
    value = rules_module.amplification(Rules(DOCUMENTS[kind](haste=3, damage=4, divisor=10, stats=["STR", "STA"])))
    assert value == {"tier": 11, "divisor": 10, "stats": ["STR", "STA"], "haste": 3, "damage": 4, "plain": LIVE_AMPLIFICATION["plain"]}


@pytest.mark.parametrize("kind", sorted(DOCUMENTS))
def test_an_amplification_without_a_plain_term_is_loaded_as_it_is_and_an_empty_or_reordered_plain_list_too(kind):
    """A document of an earlier release holds the five terms and no ``plain``: it loads, and the reader gives it as it is (no term added), so that the item model adds no plain fifth for it."""
    data = DOCUMENTS[kind]()
    del rule_of(data, AMPLIFICATION)["value"]["plain"]
    value = rules_module.amplification(Rules(data))
    assert value == {key: LIVE_AMPLIFICATION[key] for key in REQUIRED_AMPLIFICATION_TERMS}
    assert rules_module.amplification(Rules(DOCUMENTS[kind](plain=[])))["plain"] == []
    assert rules_module.amplification(Rules(DOCUMENTS[kind](plain=["CORRUPTION", "AC"])))["plain"] == ["CORRUPTION", "AC"]  # (any order, and any resist of the model)


def test_the_plain_term_is_a_copy_the_caller_may_change():
    rules = Rules(live_data())
    rules_module.amplification(rules)["plain"].append("STR")
    assert rules_module.amplification(rules) == LIVE_AMPLIFICATION


def test_a_retired_amplification_is_not_held_to_the_top_tier_it_was_made_for():
    data = strict_with_the_tier_rules(top=11)
    rule_of(data, AMPLIFICATION)["status"] = "superseded"
    rule_of(data, AMPLIFICATION)["value"] = {"tier": 10, "divisor": 5, "stats": ["STR"], "haste": 0, "damage": 0}  # (history: the rule of an earlier top)
    assert rules_module.amplification(Rules(data)) is None


def test_the_error_names_every_problem_of_the_two_rules_at_once():
    data = strict_with_the_tier_rules(top=12, divisor=0, haste=-1)
    with pytest.raises(RulesError) as error:
        Rules(data)
    text = "\n".join(error.value.problems)
    assert "tier.top" in text and "divisor" in text and "haste" in text


# ---- every read of a per-level rule names the level; a display rule is read by nothing in the engine ----------------------------------------------------


READ_METHODS = ("get", "has", "alternatives")


def reads(directory=PACKAGE):
    """Every read of a rule through a rules object in the package: ``(path, line, function, id or None, whether a level is passed, method)``. An id that is no literal is None.

    A read is known by its id: a call of ``get``, ``has`` or ``alternatives`` whose first argument is a string that is a rule id of the class table, on any receiver. A read by a variable id, or by a string that is no
    rule of the table, is known by the receiver being named ``rules`` or ``rulebook`` (``get`` only), and a bare ``get(`` of a string is kept as it always was."""
    ids = set(table())
    found = []
    for path in sorted(directory.rglob("*.py")):
        if "static" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        names = {}
        for function in [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            for node in ast.walk(function):
                names.setdefault(id(node), function.name)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            function = node.func
            first = node.args[0]
            literal = first.value if isinstance(first, ast.Constant) and isinstance(first.value, str) else None
            if isinstance(function, ast.Attribute):
                receiver = ast.unparse(function.value)
                by_id = function.attr in READ_METHODS and literal in ids
                by_receiver = function.attr == "get" and re.search(r"(?:^|\.)(?:rules|rulebook)$", receiver)
                if not (by_id or by_receiver):
                    continue
                method = function.attr
            elif isinstance(function, ast.Name) and function.id == "get" and literal is not None:
                method = "get"  # (a bare get(...) of a string; one of something else is skipped)
            else:
                continue
            has_level = len(node.args) >= 2 or any(keyword.arg == "level" for keyword in node.keywords)
            found.append((path.relative_to(directory).as_posix(), node.lineno, names.get(id(node), "<module>"), literal, has_level, method))
    return found


#: the reads whose id is no literal, by (file, function): the ids each may read are the strings of its own tuple (checked below)
VARIABLE_READS = {
    ("model/profile.py", "_placement"): "the placement text of the Monk bonus and of the Iksar bonus (free rules), parsed into a place",
    ("model/profile.py", "_haste_cap"): "the two haste texts (display rules), compared with the text the code implements; nothing of them enters a number",
}
#: display rules that the code reads for their TEXT and nothing else: a guard that a document describes the formula the code has
DISPLAY_TEXT_GUARDS = {"haste.cap_pct", "haste.cap_pct_with_monk"}


def test_every_read_of_a_per_level_rule_names_the_level():
    per_level = set(ids_of_class("per-level"))
    bare = [(path, line, rule_id) for path, line, _, rule_id, has_level, method in reads() if method == "get" and rule_id in per_level and not has_level]
    assert bare == []


def test_the_reads_of_a_rule_by_a_variable_id_are_the_two_known_ones():
    variable = {(path, function) for path, _, function, rule_id, _, _ in reads() if rule_id is None}
    assert variable == set(VARIABLE_READS)
    rules = table()
    for path, function in VARIABLE_READS:
        tree = ast.parse((PACKAGE / path).read_text(encoding="utf-8"))
        body = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == function)
        named = {node.value for node in ast.walk(body) if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in rules}
        displayed = {rule_id for rule_id in named if rules[rule_id]["class"] == "display"}
        assert displayed <= DISPLAY_TEXT_GUARDS


def test_a_display_rule_is_read_by_nothing_of_the_engine():
    """The class ``display`` says the engine never reads the value: it describes a formula that lives in the code, or repeats a number the code or the client's tables hold. A rule of that class that is read through
    the rules object anywhere in the package, but the site's pages and the reports (which show a rule), would quietly become a number the engine uses."""
    display = set(ids_of_class("display"))
    offenders = [
        (path, line, rule_id)
        for path, line, _, rule_id, _, _ in reads()
        if rule_id in display and not path.startswith(("site/", "reports/"))
    ]
    assert offenders == []


def test_the_scan_sees_a_read_of_a_display_rule_when_there_is_one(tmp_path):
    folder = tmp_path / "trioforge"
    folder.mkdir()
    (folder / "bad.py").write_text('def f(rules):\n    return rules.get("hp.pools_counted")\n', encoding="utf-8")
    found = [(path, rule_id) for path, _, _, rule_id, _, _ in reads(folder)]
    assert found == [("bad.py", "hp.pools_counted")]


def test_a_read_is_known_by_its_id_whatever_the_receiver_is_called(tmp_path):
    """A call of ``get``, ``has`` or ``alternatives`` whose first argument is the id of a rule of the class table is a read of that rule on any receiver (a rules object kept as ``self._doc``, ``r``, ``tables.book``); a read
    by a variable id is still known by a receiver named ``rules`` or ``rulebook`` and a ``get``, as before; a string that is no rule id on a receiver that is no rules object is no read."""
    folder = tmp_path / "trioforge"
    folder.mkdir()
    lines = [
        "def f(doc, name):",
        '    a = doc.get("hp.pools_counted")',
        '    b = self._tables.book.has("level.spell_knowledge")',
        '    c = x.y.alternatives("tier.weapon_damage_pct")',
        '    d = cache.get("not a rule id")',
        "    e = cache.get(name)",
        "    return rules.get(name)",
    ]
    (folder / "any.py").write_text("\n".join(lines) + "\n", encoding="utf-8")
    found = [(rule_id, method) for _, _, _, rule_id, _, method in reads(folder)]
    assert found == [("hp.pools_counted", "get"), ("level.spell_knowledge", "has"), ("tier.weapon_damage_pct", "alternatives"), (None, "get")]


def test_the_class_table_has_the_reads_it_says():
    """A rule of the classes the engine reads (free, per-level, carried) is read by the package somewhere, except the few that are named: a rule of those classes that nothing reads is a rule that
    should be display, or a row that is wrong."""
    read = {rule_id for _, _, _, rule_id, _, _ in reads() if rule_id}
    read |= {rule_id for rule_id in table() if any(rule_id == name for names in VARIABLE_NAMES.values() for name in names)}
    unread = sorted(rule_id for rule_id, row in table().items() if row["class"] != "display" and rule_id not in read)
    assert unread == sorted(UNREAD_ON_PURPOSE), unread


VARIABLE_NAMES = {
    "placements": ("monk.bonus_placement", "race.iksar_ac_placement"),
}
#: rules of an engine class that nothing reads through the rules object: the first release that keeps the spell knowledge reads the new one in the code, and so on
UNREAD_ON_PURPOSE: list[str] = []


# ---- a display rule that states a number: the number is tied to what the code or the client's table gives ----------------------------------------------


LIVE_CLIENT = REPO / "derived" / "client"
#: the ties that read the client's tables, and so are given the folder of the world the document belongs to (the live files for the live document, the frozen root's for the frozen one)
CLIENT_TIES = ("mana.base_l50", "mana.per_stat_l50")


def client_rows(name, client=None):
    """The rows of one of the client's tables in ``client`` (None: the live ``derived/client``)."""
    return json.loads(((LIVE_CLIENT if client is None else Path(client)) / name).read_text(encoding="utf-8"))["rows"]


def tie_pools_counted(rule):
    from trioforge.model import formulas

    return rule == formulas.POOLS_COUNTED


def tie_sta_curve(rule):
    from trioforge.model import formulas

    return (list(formulas.STA_CURVE[0]), [float(slope) for slope in formulas.STA_CURVE[1]]) == (rule["breaks"], rule["slopes"])


def tie_mana_base_l50(rule, client=None):
    """The client's table: every class that has a mana pool at level 50 has 900 mana (the engine takes it from the table by level)."""
    rows = [row for row in client_rows("basedata.json", client) if row["level"] == 50 and row["mana"] > 0]
    return len(rows) > 0 and all(row["mana"] == rule for row in rows)


def tie_mana_per_stat_l50(rule, client=None):
    rows = [row for row in client_rows("basedata.json", client) if row["level"] == 50 and row["mana"] > 0]
    return len(rows) > 0 and all(row["mana_fac"] == rule for row in rows)


def tie_item_mult(rule):
    from fractions import Fraction

    from trioforge.model import formulas

    return abs(Fraction(repr(rule)) - formulas.SHEET_ITEM_MULT) < Fraction(1, 10**9)


def tie_constant(name):
    def tie(rule):
        from fractions import Fraction

        from trioforge.model import formulas

        return Fraction(repr(rule)) == Fraction(getattr(formulas, name))

    return tie


def tie_fallback_bonus(rule):
    from fractions import Fraction

    from trioforge.model import weapons

    return rule == {
        "from_level": weapons.BONUS_FROM_LEVEL, "one_handed": float(weapons.BONUS_ONE_HANDED), "two_handed": float(weapons.BONUS_TWO_HANDED), "delay_cap": weapons.BONUS_DELAY_CAP,
    } and Fraction(repr(rule["one_handed"])) == weapons.BONUS_ONE_HANDED


def tie_void_mote(rule):
    """A void-touched mote raises an item by this many whole tiers: a step of the mote order that spends n motes goes up n times this."""
    import motes_world

    return all(step.to_tier - step.from_tier == step.motes * rule for step in motes_world.steps())


def tie_packrat(rule):
    """The rule says the engine counts nothing for the Packrat ability: the profile has no field for it."""
    import dataclasses

    from trioforge.model.profile import Profile

    return rule == 0 and not any("packrat" in field.name.lower() for field in dataclasses.fields(Profile))


def tie_haste_text(rule_id):
    def tie(rule):
        from trioforge.model import formulas, profile

        text = {"haste.cap_pct": profile.HASTE_CAP_TEXT, "haste.cap_pct_with_monk": profile.HASTE_CAP_MONK_TEXT}[rule_id]
        if rule != text:
            return False
        caps = {level: formulas.haste_cap_at(level) for level in (20, 30, 50, 51, 59, 60, 70)}  # the numbers the text says, from the function that makes them
        return caps[20] == caps[30] == 55 and caps[50] == 75 and caps[51] == caps[59] == 85 and caps[60] == caps[70] == 100 and profile.UNBOUND_ALACRITY_HASTE == 10

    return tie


DISPLAY_TIES = {
    "hp.pools_counted": tie_pools_counted,
    "mana.pools_counted": tie_pools_counted,
    "hp.sta_curve": tie_sta_curve,
    "mana.base_l50": tie_mana_base_l50,
    "mana.per_stat_l50": tie_mana_per_stat_l50,
    "ac.sheet.item_mult": tie_item_mult,
    "ac.sheet.defense_div": tie_constant("SHEET_DEFENSE_DIV"),
    "ac.sheet.spell_ac_div": tie_constant("SHEET_SPELL_AC_DIV"),
    "ac.sheet.agi_div": tie_constant("SHEET_AGI_DIV"),
    "stats.str_to_atk": tie_constant("STR_TO_ATK"),
    "stats.agi_to_ac": tie_constant("AGI_TO_AC"),
    "stats.dex_post255_slope": tie_constant("DEX_PAST_KNEE"),
    "weapons.fallback_bonus": tie_fallback_bonus,
    "tier.void_mote": tie_void_mote,
    "packrat.pct_per_rank": tie_packrat,
    "haste.cap_pct": tie_haste_text("haste.cap_pct"),
    "haste.cap_pct_with_monk": tie_haste_text("haste.cap_pct_with_monk"),
}


def states_a_number(value):
    return any(character.isdigit() for character in json.dumps(value))


def test_every_display_rule_that_states_a_number_has_a_tie_and_only_display_rules_have_one():
    numeric = {rule_id for rule_id in ids_of_class("display") if states_a_number(rule_of(live_data(), rule_id)["value"])}
    assert numeric == set(DISPLAY_TIES)
    # and the rules of the class that state no number (the words of a formula that lives in the code) say none
    for rule_id in set(ids_of_class("display")) - numeric:
        assert not states_a_number(rule_of(live_data(), rule_id)["value"]), rule_id


@pytest.mark.parametrize("rule_id", sorted(DISPLAY_TIES))
def test_the_number_of_a_display_rule_is_what_the_code_or_the_clients_table_gives(rule_id):
    for data, client in ((live_data(), LIVE_CLIENT), (frozen_data(), frozen.CLIENT)):  # (the two documents state the same numbers: the frozen one is the live one of the day it was frozen, and is tied to the tables of its own root)
        extra = (client,) if rule_id in CLIENT_TIES else ()
        assert DISPLAY_TIES[rule_id](rule_of(data, rule_id)["value"], *extra), (rule_id, data["version"])


def test_the_frozen_document_is_tied_to_the_frozen_roots_client_tables_whatever_the_live_ones_say(tmp_path, monkeypatch):
    live = tmp_path / "client"
    live.mkdir()
    table = json.loads((LIVE_CLIENT / "basedata.json").read_text(encoding="utf-8"))
    for row in table["rows"]:
        if row["mana"] > 0:  # (a patch of the live tables that moved the mana and its factor of every caster)
            row["mana"] += 1
            row["mana_fac"] += 1
    (live / "basedata.json").write_text(json.dumps(table), encoding="utf-8")
    monkeypatch.setattr(sys.modules[__name__], "LIVE_CLIENT", live)
    for rule_id in CLIENT_TIES:
        assert not DISPLAY_TIES[rule_id](rule_of(live_data(), rule_id)["value"]), rule_id  # (the live document sees the drift of the live tables)
        assert DISPLAY_TIES[rule_id](rule_of(frozen_data(), rule_id)["value"], frozen.CLIENT), rule_id  # (the frozen one reads its own root's)


def test_a_tie_sees_a_number_that_drifted():
    assert not tie_pools_counted(3) and not tie_mana_base_l50(901) and not tie_mana_per_stat_l50(4.6) and not tie_fallback_bonus({"from_level": 29, "one_handed": 0.8, "two_handed": 1.1, "delay_cap": 50})
    assert not tie_constant("SHEET_AGI_DIV")(21) and not tie_item_mult(1.3)


# ---- every read of the alternatives of a per-level rule is a known one ---------------------------------------------------------------------------------------------------------------------------------------------


def alternative_reads(directory=PACKAGE):
    """Every ``<rules>.alternatives("<id>")`` of the package: ``(path, function, id or None)``."""
    found = set()
    for path in sorted(directory.rglob("*.py")):
        if "static" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        owner = {}
        for function in [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]:
            for node in ast.walk(function):
                owner.setdefault(id(node), function.name)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "alternatives" and node.args:
                first = node.args[0]
                literal = first.value if isinstance(first, ast.Constant) and isinstance(first.value, str) else None
                found.add((path.relative_to(directory).as_posix(), owner.get(id(node), "<module>"), literal))
    return found


#: the reads of the alternatives of a per-level rule: the loader refuses such an alternative in a strict document, so the read answers the frozen reading and is empty under any strict one
KNOWN_READS_OF_PER_LEVEL_ALTERNATIVES = {
    ("export/browser.py", "monk_bins", "monk.weight_curve"): "the bins of the other curves of the bundle: none in a strict document",
    ("solver/robust.py", "describe_perturbations", "monk.weight_curve"): "the Monk curve variants of a robustness run: none in a strict document",
}


#: the reads whose id is no literal: the placement of the Iksar bonus is read from ``race.iksar_ac_placement`` or, with none, from ``monk.bonus_placement`` (both free rules)
KNOWN_VARIABLE_READS = {("solver/robust.py", "describe_perturbations", None)}


def test_every_read_of_the_alternatives_of_a_per_level_rule_is_a_known_one():
    per_level = {rule_id for rule_id, kind in rules_module.load_classes().items() if kind == "per-level"}
    reads = alternative_reads()
    assert any(read[2] is not None for read in reads)  # (the scan sees reads at all)
    assert {read for read in reads if read[2] is None} == KNOWN_VARIABLE_READS, "an alternatives() read with an id that is no literal escapes the scan"
    assert {read for read in reads if read[2] in per_level} == set(KNOWN_READS_OF_PER_LEVEL_ALTERNATIVES)
    source = (PACKAGE / "solver" / "robust.py").read_text(encoding="utf-8")
    assert 'source = "race.iksar_ac_placement" if rules.alternatives("race.iksar_ac_placement") else "monk.bonus_placement"' in source  # (the two ids the variable can have, both free)
    assert {rule_id for rule_id in ("race.iksar_ac_placement", "monk.bonus_placement") if rules_module.load_classes()[rule_id] == "free"} == {"race.iksar_ac_placement", "monk.bonus_placement"}


def test_the_scan_sees_a_new_read_of_the_alternatives_of_a_per_level_rule(tmp_path):
    folder = tmp_path / "trioforge"
    folder.mkdir()
    (folder / "bad.py").write_text('def f(rules):\n    return rules.alternatives("weapons.dual_wield_factor")\n', encoding="utf-8")
    assert alternative_reads(folder) == {("bad.py", "f", "weapons.dual_wield_factor")}
    assert copy.deepcopy(KNOWN_READS_OF_PER_LEVEL_ALTERNATIVES).keys().isdisjoint({("bad.py", "f", "weapons.dual_wield_factor")})
