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
    assert counts == {"free": 30, "per-level": 2, "carried": 41, "display": 21}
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
    assert {"level.spell_knowledge", "weapons.listed_bonus", "haste.wear_best"} == set(table()) - {rule["id"] for rule in frozen_data()["rules"]}  # (the three rules added since)
    assert Rules(without(frozen_data(), "stats.hard_cap", "mana.base_l50")).strict is False  # (no strict field: any row may be missing)


def test_the_helper_that_makes_a_frozen_document_strict_adds_the_rules_the_frozen_file_lacks_and_nothing_else():
    made = levels.make_strict(frozen_data())
    assert {rule["id"] for rule in made["rules"]} == set(table())
    assert [rule["id"] for rule in made["rules"][: len(frozen_data()["rules"])]] == [rule["id"] for rule in frozen_data()["rules"]]
    assert {rule["id"] for rule in made["rules"][len(frozen_data()["rules"]) :]} == {"weapons.listed_bonus", "level.spell_knowledge", "haste.wear_best"}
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
