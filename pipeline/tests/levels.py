"""The live rules at level 55, for a test that states a fact about level 55 on the live files.

Until the live document moves to level 55 the tests of level 55 cannot read it as it is, so this module makes the document the move will make, in memory: the level is 55, a rule that is per-level
holds its level-55 value as its value and keeps no entry for level 50, and the learn limit stays what the live document says. Once the live document is at level 55 the functions here return it as it is, so
a test written with them is true before and after the move.
"""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

from trioforge import rules as rules_module
from trioforge.model import tables as tables_module

REPO = Path(__file__).resolve().parents[2]
LIVE_RULES = REPO / "rules" / "rules.json"
LIVE_RACES = REPO / "rules" / "races.json"
LIVE_CLIENT = REPO / "derived" / "client"
LEVEL = 55
#: the rules the frozen document lacks, which a strict document made from it must hold (they were added after it was frozen)
FROZEN_LACKS = ("weapons.listed_bonus", "level.spell_knowledge", "level.spell_expansions", "haste.wear_best", "tier.top", "tier.amplification", "tier.negatives_grow", "archery.arrow", "archery.quiver")


def live_data() -> dict:
    return json.loads(LIVE_RULES.read_text(encoding="utf-8"))


def at_level_55(data: dict) -> dict:
    """``data`` (a strict rules document) moved to level 55 as the flip moves it: ``level.current`` 55, the level-55 value of each per-level rule is its value, no entry for another level stays."""
    data = copy.deepcopy(data)
    rule = {entry["id"]: entry for entry in data["rules"]}
    if rule["level.current"]["value"] == LEVEL:
        return data
    rule["level.current"]["value"] = LEVEL
    for rule_id, kind in rules_module.load_classes().items():
        if kind == "per-level" and rule_id in rule:
            entry = rule[rule_id]
            entry["value"] = entry.pop("levels")[str(LEVEL)]
    return data


def make_strict(data: dict, top: int | None = None) -> dict:
    """``data``, a document of the frozen world (not strict), as a strict document: it carries the strict field, holds the rules the frozen file lacks (:data:`FROZEN_LACKS`, copied from the
    live document: a strict document holds a rule for every row of the class table) and no alternative on a per-level rule (a strict document refuses one: it would have to say its level). The level and the values of the
    document are not changed, but for the learn limit, which is the live one or the document's level when that is lower. This is the one helper that adds them. ``top`` is the highest tier the document says (the
    rule ``tier.top`` and the tier of the slot it opens, ``tier.amplification``): the live one's when none is given; a document that is built over the results of the frozen world, whose bundles hold ten tiers, says 10."""
    data = copy.deepcopy(data)
    data["strict_levels"] = True
    for rule in data["rules"]:
        if rules_module.load_classes().get(rule["id"]) == "per-level":
            rule.pop("alternatives", None)
    held = {rule["id"] for rule in data["rules"]}
    level = next((rule["value"] for rule in data["rules"] if rule["id"] == "level.current"), LEVEL)
    for rule in live_data()["rules"]:
        if rule["id"] in FROZEN_LACKS and rule["id"] not in held:
            rule = copy.deepcopy(rule)
            if rule["id"] == "level.spell_knowledge":
                rule["value"] = min(rule["value"], level)  # (the learn limit is never above the level: a document of level 50 cannot hold the live limit once that is 55)
            data["rules"].append(rule)
    if top is not None:
        for rule in data["rules"]:
            if rule["id"] == "tier.top":
                rule["value"] = top
            elif rule["id"] == "tier.amplification":
                rule["value"]["tier"] = top  # (the slot is the one the top tier opens)
    return data


def data_at_55() -> dict:
    return at_level_55(live_data())


def rules_at_55() -> rules_module.Rules:
    """The live rules as a level-55 document."""
    return rules_module.Rules(data_at_55())


def root_at_55(folder: Path, *, rules: dict | None = None) -> Path:
    """A tables root in ``folder`` (a folder of the test) that holds the live rules at level 55 (or ``rules``, a document of the test), the live races and the live client tables, laid out like the checkout."""
    (folder / "rules").mkdir(parents=True, exist_ok=True)
    (folder / "rules" / "rules.json").write_text(json.dumps(data_at_55() if rules is None else rules, indent=1), encoding="utf-8")
    shutil.copyfile(LIVE_RACES, folder / "rules" / "races.json")
    shutil.copytree(LIVE_CLIENT, folder / "derived" / "client", dirs_exist_ok=True)
    return folder


def tables_at_55(folder: Path) -> tables_module.Tables:
    """The model's tables of the live files at level 55 (the live races and client tables, the rules of :func:`rules_at_55`), made in ``folder``."""
    return tables_module.load(root_at_55(folder))
