"""The select "Reincarnations" of the Buffs assumption on the trio page, and the words of the rule it links.

The page is made for a player who has not reincarnated (the shards answer that, and only that); the select is the one switch that asks the visitor's browser to work a kit out for another stat cap. The numbers
it carries (``data-cap``, ``data-step``, ``data-limit``) are the rule's own, from ``trioforge.model.reincarnation`` and the hard cap of ``formulas``, and the page code holds no copy of them. The browser code
(``trio.js``) draws the cap of a count from them, and writes ``reinc`` in the address (``tests-js/reincarnation-page.test.mjs``).
"""

from __future__ import annotations

import json

import frozen
import pytest
from site_helpers import parse
from test_site_content import render_trio

from trioforge import rules as rules_module
from trioforge.export import browser
from trioforge.model import formulas, reincarnation
from trioforge.model.tables import REPO
from trioforge.site import build, content, data, view

RESULTS = REPO / "fixtures" / "site" / "results"
RULES = frozen.RULES_FILE  # (the fixture results were made with the frozen rules)
CONTRACT = REPO / "fixtures" / "site" / "contract" / "trio-main.html"


class World:
    pass


@pytest.fixture(scope="module")
def world():
    w = World()
    w.results = frozen.load_trio(RESULTS / "pal-mnk-ber")
    table = json.loads((RESULTS / "items.json").read_text(encoding="utf-8"))
    w.rules = rules_module.load(RULES)
    w.vecs = view.tier_vecs({browser.record_key(r): r for r in table["items"]}, table["defaults"], w.rules)
    w.book = content.load_rulebook(RULES)
    w.pages = frozenset(build.item_page_keys(table))
    caps = view.trio_caps(w.results.meta.trio, w.results.meta.level, w.rules, frozen.ROOT)
    w.page = frozen.trio_page(w.results, w.book, caps, w.pages, w.vecs)
    w.html = render_trio(w.page, w.book)
    return w


def box(world):
    return parse(world.html).by_id("sw-reinc")


def test_the_page_has_a_select_with_a_label_of_its_own_under_the_buffs_beside_the_haste_box(world):
    root = parse(world.html)
    select = root.by_id("sw-reinc")
    assert select.tag == "select" and select.get("name") == "reinc" and select.has("disabled")  # (disabled until the page code has started, as every switch of the page is)
    labels = [label for label in root.find_all("label") if label.get("for") == "sw-reinc"]
    assert len(labels) == 1 and labels[0].text() == "Reincarnations at level 50"
    second = root.by_id("sw-reinc55")  # (the ones done at level 55 give 11 points of cap where the others give 10: a second small number, with its own label)
    assert second.tag == "select" and second.get("name") == "reinc55" and second.has("disabled") and select.get("data-step55") == str(reincarnation.CAP_PER_REINCARNATION_AT_55) == "11"
    assert [label.text() for label in root.find_all("label") if label.get("for") == "sw-reinc55"] == ["at level 55"]
    fieldset = root.by_id("assume-buffs").find("fieldset")
    assert fieldset.find("legend").text() == "Buffs"
    ids = [node.get("id") for node in fieldset.find_all("input")] + ["sw-reinc"]
    assert "buffs-haste" in ids and select.parent.parent is fieldset  # (inside the same fieldset, after the haste box)
    inside = [c for c in fieldset.children if not isinstance(c, str)]
    assert inside.index(select.parent) > max(i for i, c in enumerate(inside) if c.find_all("input") and c.find_all("input")[0].get("id") == "buffs-haste")


def test_the_select_is_described_by_the_line_under_it(world):
    """A screen reader says the line (what a count does) with the select: the select names the line by ``aria-describedby``, and the line is the element of that id."""
    root = parse(world.html)
    select = root.by_id("sw-reinc")
    assert select.get("aria-describedby") == "reinc-note"
    assert root.by_id("reinc-note").tag == "p"


def test_the_page_has_the_option_0_only_and_the_browser_makes_the_others_up_to_the_count_that_reaches_the_limit(world):
    """The page is made with the count 0 and nothing else (the 49 others are 1 KB of markup the page has no room for); ``trio.js`` makes 1 to the count at which the cap reaches its limit."""
    options = parse(world.html).by_id("sw-reinc").find_all("option")
    assert [o.text() for o in options] == ["0"] and not options[0].has("selected")
    select = parse(world.html).by_id("sw-reinc")
    most = -(-(int(select.get("data-limit")) - int(select.get("data-cap"))) // int(select.get("data-step")))
    assert most == reincarnation.MOST_ON_THE_PAGE == 49


def test_the_select_carries_the_numbers_of_the_rule_and_the_page_code_works_the_cap_out_from_them(world):
    select = box(world)
    assert (select.get("data-cap"), select.get("data-step"), select.get("data-limit")) == (str(formulas.STAT_CAP), str(reincarnation.CAP_PER_REINCARNATION), str(reincarnation.CAP_LIMIT)) == ("510", "10", "1000")
    assert [formulas.stat_cap_at(n) for n in (0, 1, 16, 49)] == [510, 520, 670, 1000]


def test_the_one_line_under_it_says_the_rule_and_links_no_rule_of_the_rules_file(world):
    """The rule of the reincarnations is not in ``rules/rules.json`` yet (it enters with the next data release: a change of that file under the released version is not allowed, and another
    version refuses the released results), so the line says the rule in words and links nothing: not the rule of the hard cap, which is the cap of a character with none."""
    note = parse(world.html).by_id("reinc-note")
    assert not note.has("data-rules")
    assert note.text().startswith(view.REINCARNATION_HINT) and "by ten" in note.text() and "level fifty" in note.text() and "a fifth" in note.text()
    assert reincarnation.CAP_PER_REINCARNATION == 10 and (reincarnation.PAST_CAP_SHARE.numerator, reincarnation.PAST_CAP_SHARE.denominator) == (1, 5) and not any(character.isdigit() for character in note.text())  # (the words say the numbers of the rule: the page links no rule that would carry digits)
    # it names the attributes whose caps rise, so that nobody reads it as the caps of the resists (which do not move)
    assert "attribute" in note.text() and "every stat cap" not in note.text()
    assert "(STR, STA, AGI, DEX, WIS, INT, CHA)" in note.text() and list(formulas.ATTRIBUTES) == "STR STA AGI DEX WIS INT CHA".split()
    assert "resist" not in note.text().lower()
    assert not note.find_all("a") and not note.find_all("span", cls="seal")
    cap = [s for s in note.find_all("span") if s.get("data-f") == "reinc-cap"]
    assert len(cap) == 1 and cap[0].has("hidden") and cap[0].text() == ""  # (the cap of a count is said here by the page code, and for none nothing is said)


def test_a_page_with_no_select_has_no_note(world):
    import dataclasses

    html = render_trio(dataclasses.replace(world.page, reinc=None), world.book)
    assert "sw-reinc" not in html and "reinc-note" not in html


def test_the_markup_is_small_for_a_page_that_has_to_stay_under_its_limit(world):
    """The largest trio page of the release was within 2 KB of its limit (66 KB) when the select came: the select, its label and its line are some 900 bytes."""
    start = world.html.index('<div class="reinc">')
    end = world.html.index("</p>", world.html.index('id="reinc-note"')) + len("</p>")
    assert end - start < 1000, end - start
    assert build.LIMITS["trio_html"] == 76 * 1024  # (the limit of the release: the select is some 900 bytes of it, and it was not raised for the select)


def test_the_contract_copy_of_the_page_has_the_select_the_browser_tests_run_against():
    text = CONTRACT.read_text(encoding="utf-8")
    assert '<select id="sw-reinc" name="reinc" aria-describedby="reinc-note" data-cap="510" data-step="10" data-step55="11" data-limit="1000" disabled>' in text
    assert '<select id="sw-reinc55" name="reinc55" aria-describedby="reinc-note" disabled>' in text
    assert text.count("<option>") == 2


def test_the_rules_file_is_what_it_was_when_the_version_was_released():
    """The version 2026-11-19 of ``rules/rules.json`` was released with the data of 2026-11-24 (``releases/data-2026-11-24.json``), so its content is not changed under that version: the
    reincarnations have no rule in it, and the hard cap is the rule of a character with none."""
    document = json.loads(RULES.read_text(encoding="utf-8"))
    assert document["version"] == "2026-11-19"
    rule = next(r for r in document["rules"] if r["id"] == "stats.hard_cap")
    assert rule["value"] == formulas.STAT_CAP == 510 and "notes" not in rule
    assert not any("reincarnat" in json.dumps(r).lower() for r in document["rules"])
