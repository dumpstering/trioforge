"""The buff slot limit (the rule ``buffs.max_slots``): 30 in the live rules, 15 in the frozen level-50 document.

A character holds up to 30 buffs, as players report it, and the client's buff window has 30 places; no developer has said it, so the rule stays open at its test (B16) and its seal is the players'.
The limit is reported by :func:`trioforge.model.buffs.resolve` only where it can bind: a set whose buffs can never all stand together beyond the limit has none, and the buffs that cost nothing are
always on. Only the value, the seal, the sources and the notes of the rule move; the code of the buff engine is as it was.
"""

from __future__ import annotations

import json
from pathlib import Path

import frozen
from test_buffs import buff

from trioforge.model.buffs import resolve
from trioforge.rules import load as load_rules

REPO = Path(__file__).resolve().parents[2]
RULES_DOCUMENT = json.loads((REPO / "rules" / "rules.json").read_text(encoding="utf-8"))
RULES = load_rules()


def rule_of(rule_id, document=RULES_DOCUMENT):
    return next(rule for rule in document["rules"] if rule["id"] == rule_id)


def test_the_live_rule_says_30_buffs_as_players_report_it_with_the_clients_window_and_stays_open_at_its_test():
    rule = rule_of("buffs.max_slots")
    assert rule["value"] == 30 and rule["unit"] == "buffs" and rule["title"] == "Buff slot limit"
    assert rule["seal"] == "player" and rule["status"] == "open" and rule["test"] == "B16"
    assert rule["source"] == [
        {"kind": "private-player", "ref": "maintainer's private observation"},
        {"kind": "game-client", "ref": "EverQuest Legends client, build of 2026-11-17: the client's own calculation"},  # (the one text the loader allows a game-client source; the window's 30 places are said in the notes)
    ]
    assert rule["date"] == "2026-12-19"
    assert RULES.get("buffs.max_slots") == 30 and RULES.seal("buffs.max_slots") == "player"


def test_the_notes_say_what_the_page_says_without_a_digit_because_a_private_observation_is_a_source():
    notes = rule_of("buffs.max_slots")["notes"]
    assert not any(character.isnumeric() for character in notes)
    assert notes == (
        "A character holds up to this many buffs. Players report the limit, and the game's buff window has as many places; it is not confirmed by a developer. "
        "Debuffs take places too, which the planner does not count."
    )


def test_the_frozen_document_keeps_15_and_the_live_one_binds_the_limit_only_above_30_buffs():
    assert frozen.rules().get("buffs.max_slots") == 15
    stacking = [buff(i, f"Buff {i}", [(i, "STR", 5)]) for i in range(1, 32)]  # 31 buffs that all stack
    assert resolve(stacking, RULES).cardinality == 30
    assert resolve(stacking[:30], RULES).cardinality is None  # (30 fit under the limit: it never cuts)
    assert resolve(stacking[:17], RULES).cardinality is None  # (what bound at 15 does not bind now)
    assert resolve(stacking[:17], frozen.rules()).cardinality == 15


def test_the_levels_file_says_the_number_is_the_players_and_the_windows_and_keeps_it_carried():
    classes = json.loads((REPO / "rules" / "levels.json").read_text(encoding="utf-8"))["classes"]
    row = next(row for row in classes if row["id"] == "buffs.max_slots")
    assert row["class"] == "carried"
    assert row["reason"] == "the number of buff places a character holds, as players report it and the client's buff window shows; changes if the game's count changes"


def test_the_changelog_says_it():
    log = (REPO / "docs" / "CHANGELOG.md").read_text(encoding="utf-8")
    assert "A character now holds up to 30 buffs, not 15, as players report it and the game's window shows; no developer has confirmed it." in log
