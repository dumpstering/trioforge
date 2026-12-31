"""What the trio page says of the arrow and the quiver of a bow shot.

A page made from results whose bundle holds the arrow and the quiver (``weapon_rules`` of a bundle made under the live rules) names them in the note of the Bow setup, in one short sentence with a link to each rule (the arrow with its
damage, the quiver with the part of the delay it cuts), the seal of the weaker of the two, and one tip about the quiver. A page made from results that do not (every committed fixture: the frozen level-50 world) says what it always said.
The page code (trio.js) makes the same note when a visitor first picks the bow, from the words the build writes as data on the weapons section.
"""

from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path

import pytest
from site_helpers import parse
from test_site_build import PAGES, followed_by_a_seal, need_node, page, run_build

from trioforge.site import content
from trioforge.site import view as view_module

REPO = Path(__file__).resolve().parents[2]
SCRIPT = (REPO / "pipeline" / "trioforge" / "site" / "static" / "trio.js").read_text(encoding="utf-8")
WEAPON_RULES = {
    "arrow": {"item": "w34712", "name": "Shardwing Arrow", "dmg": "12/1", "tier": "untiered"},
    "quiver": {"item": "w53148", "name": "Fleeting Quiver", "weight_reduction_pct": "60/1", "delay_cut_per_pct": "1/400", "delay_cut": "3/20"},
}


def book():
    return content.load_rulebook(REPO / "rules" / "rules.json")


def test_the_words_of_the_note_come_from_the_bundle_and_are_none_for_a_bundle_without_them():
    words = view_module.bow_words({"weapon_rules": WEAPON_RULES}, book())
    assert words.arrow == "Shardwing Arrow, 12 damage" and words.quiver == "Fleeting Quiver, cuts the bow's delay by 15%"
    assert (words.arrow_data, words.quiver_data) == ("Shardwing Arrow|12", "Fleeting Quiver|15")
    assert (words.arrow_rule.id, words.quiver_rule.id) == ("archery.arrow", "archery.quiver")
    assert view_module.bow_words({"weapon_rules": {"setups": []}}, book()) is None  # (a bundle of the frozen world)
    assert view_module.bow_words({"weapon_rules": {"arrow": WEAPON_RULES["arrow"]}}, book()) is None  # (the sentence names both or neither)


def test_a_cut_that_is_not_a_whole_percent_is_said_as_the_number_it_is():
    rules = {"arrow": WEAPON_RULES["arrow"], "quiver": {**WEAPON_RULES["quiver"], "delay_cut": "3/40"}}
    assert view_module.bow_words({"weapon_rules": rules}, book()).quiver == "Fleeting Quiver, cuts the bow's delay by 7.5%"


def test_the_seal_the_page_code_borrows_is_the_one_of_the_group_of_the_two_rules_and_of_the_weapons_rule():
    """trio.js makes the note when the visitor picks the bow and takes the seal of the line above it ("How weapons are scored"): the weaker of the arrow's and the quiver's must be that seal."""
    words = view_module.bow_words({"weapon_rules": WEAPON_RULES}, book())
    weapons = view_module.rule_ref(book(), "weapons.damage_weight")
    assert (words.arrow_rule.seal, words.quiver_rule.seal) == ("model", "measured")
    assert (words.seal.seal, words.seal.seal_icon, words.seal.seal_label) == (weapons.seal, weapons.seal_icon, weapons.seal_label)


def test_the_page_code_has_the_words_of_the_generator():
    for name in ("BOW_NOTE", "BOW_NOTE_SHOT", "BOW_COUNTS", "BOW_TIP"):
        assert f'const {name} = "{getattr(view_module, name)}";' in SCRIPT, name
    assert "never" not in view_module.BOW_TIP and view_module.BOW_TIP == "Keep it in your first bag slot: only the first quiver counts."


def with_the_words(monkeypatch, *, opening_on_the_bow, attrs=False):
    real = view_module.trio_page

    def patched(*args, **kwargs):
        made = real(*args, **kwargs)
        words = view_module.bow_words({"weapon_rules": WEAPON_RULES}, book())
        changes = {"bow_words": words, "bow_note": view_module.BOW_NOTE_SHOT, "bow_attrs": attrs}
        if opening_on_the_bow:
            changes["default"] = {**made.default, "setup": "ranged"}
        return dataclasses.replace(made, **changes)

    monkeypatch.setattr(view_module, "trio_page", patched)


def test_a_page_that_opens_on_the_bow_names_the_arrow_and_the_quiver_with_a_link_and_one_seal_for_both(tmp_path, monkeypatch):
    need_node()
    with_the_words(monkeypatch, opening_on_the_bow=True)
    run_build(tmp_path / "dist", tmp_path, noindex=True)
    note = page(tmp_path / "dist", PAGES["trio"]).find("p", cls="bow-note")
    arrow, quiver, bow = note.find_all("a")
    assert (arrow.get("href"), arrow.text()) == ("/rules/#archery.arrow", "Shardwing Arrow, 12 damage")
    assert (quiver.get("href"), quiver.text()) == ("/rules/#archery.quiver", "Fleeting Quiver, cuts the bow's delay by 15%")
    assert (bow.get("href"), bow.text()) == ("/rules/#weapons.ranged_factor", "How a bow is scored")
    assert all(followed_by_a_seal(link) for link in (arrow, quiver, bow))
    assert [seal.text() for seal in note.find_all(cls="seal")] == ["Model", "Model"]  # (one for the two links, the weaker of their seals, and one for the rule of the bow)
    text = " ".join(note.text().split())
    assert text.startswith(view_module.BOW_NOTE_SHOT + " " + view_module.BOW_COUNTS + " Shardwing Arrow, 12 damage, Fleeting Quiver, cuts the bow's delay by 15%")
    assert view_module.BOW_TIP in text and "arrow damage is not counted" not in text
    assert text.index(view_module.BOW_TIP) < text.index("How a bow is scored")


def test_a_page_that_does_not_open_on_the_bow_carries_the_words_as_data_for_the_page_code_and_no_note(tmp_path, monkeypatch):
    need_node()
    with_the_words(monkeypatch, opening_on_the_bow=False, attrs=True)
    run_build(tmp_path / "dist", tmp_path, noindex=True)
    html = page(tmp_path / "dist", PAGES["trio"])
    weapons = html.by_id("weapons")
    assert weapons.get("data-arrow") == "Shardwing Arrow|12" and weapons.get("data-quiver") == "Fleeting Quiver|15"
    assert not html.find_all("p", cls="bow-note")


def test_a_page_made_from_results_that_say_nothing_of_them_says_what_it_always_said(tmp_path, monkeypatch):
    need_node()
    real = view_module.trio_page

    def opening_on_the_bow(*args, **kwargs):
        made = real(*args, **kwargs)
        assert made.bow_words is None and made.bow_note == view_module.BOW_NOTE and made.bow_attrs is False
        return dataclasses.replace(made, default={**made.default, "setup": "ranged"})

    monkeypatch.setattr(view_module, "trio_page", opening_on_the_bow)
    run_build(tmp_path / "dist", tmp_path, noindex=True)
    html = page(tmp_path / "dist", PAGES["trio"])
    note = html.find("p", cls="bow-note")
    assert " ".join(note.text().split()).startswith(view_module.BOW_NOTE) and len(note.find_all("a")) == 1
    assert html.by_id("weapons").get("data-arrow") is None and html.by_id("weapons").get("data-quiver") is None


def test_the_words_cost_a_page_that_opens_on_the_bow_a_few_hundred_bytes_and_one_that_does_not_less(tmp_path, monkeypatch):
    need_node()
    sizes = {}
    for name, kwargs in (("base", None), ("bow", {"opening_on_the_bow": True}), ("other", {"opening_on_the_bow": False, "attrs": True})):
        with monkeypatch.context() as m:
            if kwargs is not None:
                with_the_words(m, **kwargs)
            out = tmp_path / name
            out.mkdir()
            run_build(out / "dist", out, noindex=True)
            sizes[name] = len((out / "dist" / PAGES["trio"]).read_bytes())
    assert 0 < sizes["other"] - sizes["base"] < 150, sizes  # (two short attributes)
    assert 0 < sizes["bow"] - sizes["base"] < 2000, sizes  # (the range line, the note with its three links, two seals and the tip: in a page that opens on the bow alone)
