"""The pages of the site for an item that cannot be upgraded (the tier rule ``never``): its row on a trio page, its own page and the catalog's reason.

The items are the fixture's invented ones with their record changed to say that the item cannot be upgraded; no name here is a real item's.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from types import SimpleNamespace

import frozen
import pytest

from trioforge import rules as rules_module
from trioforge.export import browser
from trioforge.model.items import at_tier
from trioforge.site import build, content, view

REPO = Path(__file__).resolve().parents[2]
RESULTS = REPO / "fixtures" / "site" / "results"
RULES = REPO / "rules" / "rules.json"
KEY = "w90040"  # (an invented cap of the fixture)


@pytest.fixture(scope="module")
def world():
    table = json.loads((RESULTS / "items.json").read_text(encoding="utf-8"))
    return SimpleNamespace(rules=rules_module.load(RULES), book=content.load_rulebook(RULES), table=table, records={browser.record_key(r): r for r in table["items"]})


def page_of(world, rule="never", reason="eqlegendstools", **changes):
    record = {**world.records[KEY], "tier_rule": rule, **changes}
    return view.item_page(record, defaults=world.table["defaults"], rules=world.rules, book=world.book, wiki=("A wiki page", 4242), no_upgrade=reason)


# ---- the row of a trio page ----------------------------------------------------------------------------------------------


def test_the_row_of_an_item_that_cannot_be_upgraded_has_no_tier_and_no_arrival_and_no_reach():
    results = frozen.load_trio(RESULTS / "pal-mnk-ber")
    scenario = results.shards[("strict", "own")].scenario("OGR", "tank", 4, "dw")
    stuck = dataclasses.replace(scenario.kit[0], tier_rule="never", arrival=0)
    rows = view.kit_rows(dataclasses.replace(scenario, kit=(stuck, *scenario.kit[1:])))
    first, second = rows[0], rows[1]
    assert (first.tier, first.arrival, first.reach) == (view.DASH, view.NO_UPGRADE_ARRIVAL, "")
    assert "+" not in first.arrival and "Arrives" not in first.arrival
    assert second.tier == "+4" and second.arrival.startswith("+")  # (the other rows are as they were)


# ---- the page of the item ---------------------------------------------------------------------------------------------


def test_the_page_of_an_item_that_cannot_be_upgraded_has_the_plus_zero_column_only_and_says_so_in_a_sentence(world):
    page = page_of(world)
    assert page.tiers == ("+0",) and all(len(row.cells) == 1 for row in page.rows)
    assert page.no_upgrade == "Cannot be upgraded: it stays at +0."
    assert page.no_upgrade_why == "EQ Legends Tools says so on its page of the item."
    plain = at_tier(browser.item_to_catalog(world.records[KEY], world.table["defaults"]), 0, world.rules)
    shown = {row.key: row.cells[0] for row in page.rows}
    assert plain.stats and {key: view.fmt_int(value) for key, value in plain.stats.items()} == {key: shown[key] for key in plain.stats}  # (the +0 figures, as the table of any item writes its +0 column)
    assert page.rules == () and "+11" not in page.description and "+10" not in page.description


@pytest.mark.parametrize(
    ("reason", "words"),
    [
        ("eqlegendstools", "EQ Legends Tools says so on its page of the item."),
        ("wiki", "The wiki says so on its page of the item."),
        ("hand-list", "A list this site keeps says so."),
        (None, None),
    ],
)
def test_the_page_says_why_in_the_words_of_the_source(world, reason, words):
    page = page_of(world, reason=reason)
    assert page.no_upgrade == "Cannot be upgraded: it stays at +0." and page.no_upgrade_why == words


def test_an_item_that_can_be_upgraded_has_every_tier_and_no_sentence(world):
    page = page_of(world, rule="drop", reason=None)
    assert len(page.tiers) == rules_module.top_tier(world.rules) + 1 and page.no_upgrade is None and page.no_upgrade_why is None


def test_a_reason_for_an_item_that_can_be_upgraded_is_refused(world):
    with pytest.raises(ValueError, match="cannot be upgraded"):
        page_of(world, rule="drop", reason="wiki")


def test_the_template_prints_the_sentence_and_its_reason_and_no_table_of_tiers_past_plus_zero(world):
    page = page_of(world)
    env = build.make_env()
    text = env.get_template("item.html.j2").render(
        page_title="t", page_description="d", canonical="https://x/", noindex=False, favicon="data:,", assets=SimpleNamespace(css="/a.css", boot="/b.js", app="/c.js"), nav=[],
        meta=SimpleNamespace(data_date="2026-10-14", game_patch="2026-09-22", level=50), disclaimer="x", attribution="y", attribution_parts=(("y", None),), licence_sentence="z",
        level_rule=view.rule_ref(world.book, "level.current"), partial=False, reports_not_open="n", report_url="https://x/", page=page, licence_url="https://l/", licence_name="L",
        analytics_token=None, engine_remote=False, remote_privacy="p",
    )  # fmt: skip
    assert "Cannot be upgraded: it stays at +0." in text and "EQ Legends Tools says so on its page of the item." in text
    assert "<th scope=\"col\">+0</th>" in text and "<th scope=\"col\">+1</th>" not in text
    assert "An item's stats and weight change gradually" not in text


# ---- the reason, from the catalog ----------------------------------------------------------------------------------------------


def test_the_build_reads_who_says_it_from_the_catalog_for_the_items_of_the_table_that_have_one(world):
    listed = {key: {"key": key} for key in world.records}
    listed[KEY] = {"key": KEY, "tier_rule": "never", "no_upgrade_source": "wiki"}
    listed["w90041"] = {"key": "w90041", "no_upgrade_source": "hand-list"}  # (a hidden item of the table: the table is the one that is asked)
    assert build.no_upgrade_sources(world.table, listed) == {KEY: "wiki", "w90041": "hand-list"}
    assert build.no_upgrade_sources(world.table, {key: {"key": key} for key in world.records}) == {}


def test_a_reason_for_an_item_whose_record_says_it_can_be_upgraded_stops_the_build_page(world):
    with pytest.raises(ValueError, match="cannot be upgraded"):
        view.item_page(world.records[KEY], defaults=world.table["defaults"], rules=world.rules, book=world.book, wiki=("A wiki page", 4242), no_upgrade="wiki")
    with pytest.raises(ValueError, match="not one the page knows"):
        page_of(world, reason="rumour")
