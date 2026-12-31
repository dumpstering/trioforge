"""The DEX at which the rate of procs is read (the rule ``effects.proc_reference_dex``): 255 in the live rules, 200 in the frozen level-50 document.

The rate of a proc is ``(D / 170 + 1/2) x (1 + rate / 100)`` procs a minute, ``D`` the one fixed DEX. At 255 that is 2 a minute for an effect with no Rate line, where 200 gave 57/34 (about 1.676): every proc is worth
68/57 of what it was, 19.3 percent more against swings. Only the point the formula is read at moves; the formula, the landing and every other number of a proc are as they were. The frozen document is a world of its
own and keeps 200, so the tests written for level 50 (``frozen.judgment()``) read the old rate.
"""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path

import frozen
import levels
from trioforge.effects import value
from trioforge.effects.judgment import Judgment

REPO = Path(__file__).resolve().parents[2]
RULES = json.loads((REPO / "rules" / "rules.json").read_text(encoding="utf-8"))
LEVELS = json.loads((REPO / "rules" / "levels.json").read_text(encoding="utf-8"))


def rule_of(rule_id, document=RULES):
    return next(rule for rule in document["rules"] if rule["id"] == rule_id)


def test_the_live_rule_reads_the_rate_at_255():
    rule = rule_of("effects.proc_reference_dex")
    assert rule["value"] == 255 and rule["unit"] == "DEX" and rule["seal"] == "model" and rule["status"] == "active"
    assert rule["source"] == [{"kind": "public-text", "ref": "TrioForge judgment"}]
    assert rule["date"] == "2026-12-19"
    assert rule["notes"] == (
        "A judgment: one fixed DEX for every scenario. 255 is where players measured the rate to stop rising, and nine of ten weapon kits at +10 and +11 reach it with gear and base DEX; "
        "at low tiers it overstates procs somewhat."
    )


def test_the_note_of_the_rate_says_what_players_measured_and_no_longer_that_nothing_is_known_of_it():
    notes = rule_of("effects.proc_per_minute")["notes"]
    assert "how the rate depends on DEX is not measured" not in notes
    assert "players measured the rate as flat from a DEX of 255" in notes
    assert rule_of("effects.proc_per_minute")["value"] == {"dex_divisor": 170, "base": 0.5}  # (the formula is the model's own: only the point it is read at moves)


def test_the_frozen_document_keeps_200_and_the_live_one_makes_2_procs_a_minute_where_200_made_57_over_34():
    frozen_j = frozen.judgment()
    live_j = Judgment.from_rules(levels.rules_at_55())
    assert (frozen_j.proc_dex, live_j.proc_dex) == (200, 255)
    assert value.proc_per_minute(frozen_j) == Fraction(57, 34)
    assert value.proc_per_minute(live_j) == 2
    assert value.proc_per_minute(live_j, 50) == 3  # (the Rate line still multiplies, once)
    assert value.proc_per_minute(live_j, -75) == Fraction(1, 2)
    assert value.proc_per_minute(live_j) / value.proc_per_minute(frozen_j) == Fraction(68, 57)  # (19.3 percent more, for every proc)


def test_the_live_rule_differs_from_the_frozen_one_in_its_value_only():
    live, old = rule_of("effects.proc_reference_dex"), rule_of("effects.proc_reference_dex", json.loads((REPO / "fixtures" / "frozen-level-50" / "rules" / "rules.json").read_text(encoding="utf-8")))
    assert old["value"] == 200
    assert {key: live[key] for key in ("id", "title", "unit", "seal", "status")} == {key: old[key] for key in ("id", "title", "unit", "seal", "status")}


def test_the_levels_file_says_why_the_value_moved_and_keeps_the_rule_as_a_carried_one():
    row = next(row for row in LEVELS["classes"] if row["id"] == "effects.proc_reference_dex")
    assert row["class"] == "carried"
    assert row["reason"] == "the Dexterity the proc rates are read at, moved to where players measured the rate to stop rising"


def test_the_changelog_says_it():
    log = (REPO / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "Procs are now read at a DEX of 255, where players measured the rate to stop rising, not 200: every proc is worth 19.3 percent more against swings" in log
