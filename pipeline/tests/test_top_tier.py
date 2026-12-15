"""The top tier of an item in the Python code: every place takes the world's top from its rules (``trioforge.rules.top_tier``).

The live rules say 11 (the tier that the Kunark release opens, with the Amplification), and the frozen level-50 world has no rule, so it answers 10 and keeps its tiers 0 to 10, its grid and its fixtures byte for byte. These
tests hold both readings of each place: the numbers at +11 are the game client's table, the frozen world still stops at +10, and the syntax of a request or a file takes the ceiling of the format (11) while the data of the world
says what it holds.
"""

from __future__ import annotations

import dataclasses
import json
import os
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import frozen
import pytest

from trioforge import motes, scope
from trioforge import rules as rules_module
from trioforge.export import browser, milp_json
from trioforge.model import items as item_model
from trioforge.model import tiers as tiers_model
from trioforge.model.items import SLOT_INSTANCES, at_tier
from trioforge.model.tables import load as load_tables
from trioforge.precompute import grid
from trioforge.service import engine as engine_module
from trioforge.site import build, data, view

LIVE = rules_module.load(rules_module.RULES_PATH)  # (the rules of the live level: the top tier is 11)
FROZEN = frozen.rules()  # (the frozen level-50 rules: no rule, so the top is 10)


def record(**fields):
    base = {
        "key": "w1", "name": "Test Piece", "slots": ["CHEST"], "classes": ["ALL"], "deity": None, "flags": [], "stats": {"STR": 20, "STA": 40, "HP": 5, "ATK": 7, "AGI": -20}, "sv": {"FIRE": 10},
        "weight": 2.0, "weapon": None,
    }  # fmt: skip
    return {**base, **fields}


# ---- the world's top ---------------------------------------------------------------------------------------------------------


def test_the_two_worlds_have_their_tops():
    assert (rules_module.top_tier(LIVE), rules_module.top_tier(FROZEN)) == (11, 10)
    assert scope.DEFAULT_TOP == rules_module.DEFAULT_TOP_TIER and scope.TIER_CEILING == rules_module.TOP_TIER_CEILING


# ---- the item at a tier ------------------------------------------------------------------------------------------------------


def test_an_item_at_the_top_tier_has_the_client_table_numbers():
    # the game client's table at +11: base 20 -> 42, 40 -> 84 (base + max(n, base * n // 10)); a negative stat moves toward zero by the same, never past it
    vec = at_tier(record(), 11, LIVE)
    assert vec.stats["STR"] == 42 and vec.stats["STA"] == 84 and vec.stats["HP"] == 5 + 11 + 1 and vec.stats["ATK"] == 7 and "AGI" not in vec.stats  # (HP and the resists also gain a fifth of their untiered value at +11: 5 // 5 = 1)
    assert vec.tier == 11 and vec.sv["FIRE"] == 10 + 11 + 2
    assert at_tier(record(), 10, LIVE).stats["STR"] == 40


def test_an_item_above_the_top_of_its_world_is_refused():
    with pytest.raises(ValueError, match="0 to 11"):
        at_tier(record(), 12, LIVE)
    with pytest.raises(ValueError, match="0 to 10"):
        at_tier(record(), 11, FROZEN)
    with pytest.raises(TypeError, match="0 to 11"):
        at_tier(record(), 11.0, LIVE)
    assert at_tier(record(), 10, FROZEN).stats["STR"] == 40


def test_the_item_model_keeps_ten_as_the_top_of_a_document_that_does_not_say():
    assert item_model.MAX_TIER == tiers_model.MAX_TIER == rules_module.DEFAULT_TOP_TIER == 10


def test_a_weapon_at_the_top_tier_takes_the_weapon_rate_to_eleven_tiers():
    weapon = record(slots=["PRIMARY"], weapon={"skill": "1H Slashing", "dmg": 22, "delay": 26, "bonus": None})
    assert at_tier(weapon, 11, LIVE).weapon.dmg == 22 + 22 * 11 * 10 // 100 + 4  # (and the fifth of the untiered damage, 22 / 5 = 4.4, which the Amplification adds at +11)
    assert at_tier(weapon, 11, LIVE, weapon_pct=5).weapon.dmg == 22 + 22 * 11 * 5 // 100 + 4


# ---- the tier rules of the Upgrade tab ----------------------------------------------------------------------------------------


def test_a_tier_mode_names_a_tier_up_to_the_top_it_is_given():
    assert tiers_model.tier_for_mode("drop", "fixed", 4, 11, top=11) == 11
    assert tiers_model.tier_for_mode("drop", "fixed", 4, 10, top=11) == 10
    with pytest.raises(ValueError):
        tiers_model.tier_for_mode("drop", "fixed", 4, 11)  # (the default is the top of a world that does not say: 10)
    with pytest.raises(ValueError):
        tiers_model.tier_for_mode("drop", "fixed", 4, 11, top=10)
    with pytest.raises(ValueError):
        tiers_model.tier_for_mode("drop", "fixed", 4, 12, top=11)
    assert tiers_model.tier_for_mode("drop", "ready4", 4) == 4


def test_the_step_into_the_top_tier_needs_one_void_fragment_and_no_other_step_does():
    into = tiers_model.cost_to_reach("drop", 10, 11, 4, top=11)
    assert into["fragments"] == 1 and into["exp"] == 1024 and into["potentials"] == 1
    assert into["copies_at_arrival"] == 64  # (1,023 of the experience come from copies of D4, 16 each; the last point is the Fragment's)
    whole = tiers_model.cost_to_reach("fixed0", 0, 11, top=11)
    assert whole["fragments"] == 1 and whole["exp"] == 2047 and whole["copies_at_arrival"] == 2046 and whole["potentials"] == 11
    for start, stop in ((0, 10), (4, 10), (10, 10), (0, 0), (11, 11)):
        assert "fragments" not in tiers_model.cost_to_reach("drop", start, stop, 4, top=11), (start, stop)
    assert tiers_model.cost_to_reach("drop", 4, 10, 4) == {"exp": 1008, "copies_at_arrival": 63, "potentials": 6}  # (the cost of a world of ten tiers, as it was)


def test_the_browser_code_holds_the_tier_constants_of_the_model():
    """The numbers that the two languages repeat: the tier whose step needs the Void Fragment (in the words, ``format.js``, and in the cost, ``engine/tiers.js``), the tier a mote stops at, and the ceiling of a tier in any
    format. The Fragment's step is the one past the motes' top."""
    if shutil.which("node") is None:
        if os.environ.get("TRIOFORGE_REQUIRE_NODE") == "1":
            pytest.fail("Node is needed (TRIOFORGE_REQUIRE_NODE is set)")
        pytest.skip("Node is needed")
    static = Path(__file__).resolve().parents[2] / "pipeline" / "trioforge" / "site" / "static"
    script = (
        f"import {{ FRAGMENT_TIER as words }} from {json.dumps((static / 'format.js').as_uri())};"
        f"import {{ FRAGMENT_TIER as cost, MOTE_TOP, TIER_CEILING }} from {json.dumps((static / 'engine' / 'tiers.js').as_uri())};"
        "console.log(JSON.stringify({ words, cost, MOTE_TOP, TIER_CEILING }));"
    )
    done = subprocess.run(["node", "--input-type=module"], input=script, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == {"words": view.FRAGMENT_TIER, "cost": tiers_model.FRAGMENT_TIER, "MOTE_TOP": motes.MOTE_TOP, "TIER_CEILING": rules_module.TOP_TIER_CEILING}
    assert motes.MOTE_TOP + 1 == tiers_model.FRAGMENT_TIER


def test_the_browser_code_counts_the_cost_of_a_step_exactly_as_the_model_does_for_every_rule_difficulty_and_tier():
    """``static/engine/tiers.js`` ``costToReach`` (which the Upgrade answer's spare-copy offer counts with) is run by Node over every tier rule, difficulty, start and stop of a world of 11 tiers, and each answer is the
    model's own, the ``fragments`` of the step into +11 included. ``tests-js/top-cost.test.mjs`` pins the same literal examples on the browser's side."""
    if shutil.which("node") is None:
        if os.environ.get("TRIOFORGE_REQUIRE_NODE") == "1":
            pytest.fail("Node is needed (TRIOFORGE_REQUIRE_NODE is set)")
        pytest.skip("Node is needed")
    tiers_js = (Path(__file__).resolve().parents[2] / "pipeline" / "trioforge" / "site" / "static" / "engine" / "tiers.js").as_uri()
    script = (
        f"import {{ costToReach }} from {json.dumps(tiers_js)};"
        "const out = [];"
        "for (const rule of ['drop', 'fixed0', 'spell']) for (let D = 0; D <= 4; D += 1) for (let from = 0; from <= 11; from += 1) for (let to = from; to <= 11; to += 1)"
        "  out.push([rule, D, from, to, costToReach(rule, from, to, { D, top: 11 })]);"
        "console.log(JSON.stringify(out));"
    )
    done = subprocess.run(["node", "--input-type=module"], input=script, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    cases = json.loads(done.stdout)
    assert len(cases) == 3 * 5 * 78
    assert [(rule, D, start, stop, said) for rule, D, start, stop, said in cases if said != tiers_model.cost_to_reach(rule, start, stop, D, top=11)] == []
    assert {tuple(said) for _, _, _, _, said in cases if "fragments" in said} == {("exp", "copies_at_arrival", "potentials", "fragments")}


def test_a_cost_to_a_tier_above_the_top_is_refused():
    with pytest.raises(ValueError):
        tiers_model.cost_to_reach("drop", 10, 11, 4)
    with pytest.raises(ValueError):
        tiers_model.cost_to_reach("drop", 10, 11, 4, top=10)
    with pytest.raises(ValueError):
        tiers_model.cost_to_reach("drop", 0, 12, 4, top=11)
    with pytest.raises(ValueError):
        tiers_model.cost_to_reach("drop", 11, 10, 4, top=11)


def test_the_motes_stop_at_plus_ten():
    assert motes.MOTE_TOP == 10


def test_the_tier_tables_of_the_exporter_follow_the_top_of_the_world():
    from trioforge.export import fixture_tables

    def made(rules):
        return fixture_tables.tier_docs(SimpleNamespace(rules=rules, data_release="data-2030-01-01", rules_version="2030-01-01"))

    live, old = made(LIVE), made(FROZEN)
    assert max(row["to"] for row in live["costs"]) == 11 and max(row["N"] for row in live["modes"] if row["N"] is not None) == 11
    assert all(("fragments" in row) == (row["to"] == 11 and row["from"] < 11) for row in live["costs"]) and any("fragments" in row for row in live["costs"])
    assert max(row["to"] for row in old["costs"]) == 10 and max(row["N"] for row in old["modes"] if row["N"] is not None) == 10
    assert not any("fragments" in row for row in old["costs"])  # (the frozen world's table is what it was)


def test_the_candidates_of_a_fixed_tier_mode_reach_the_top_of_the_world_and_no_further():
    from trioforge import upgrade

    records = [{**record(key="w1"), "tier_rule": "drop", "evidence": {"level": "wiki"}}]
    found = upgrade.scored_candidates(records, "fixed", LIVE, 4, 11)
    assert [item.tier for item in found] == [11]
    with pytest.raises(ValueError):
        upgrade.scored_candidates(records, "fixed", FROZEN, 4, 11)
    with pytest.raises(ValueError):
        upgrade.scored_candidates(records, "fixed", LIVE, 4, 12)


def test_the_cost_of_the_service_for_a_step_into_the_top_tier_counts_the_fragment():
    rec = {**record(key="w1"), "tier_rule": "drop"}
    item = at_tier(rec, 11, LIVE)
    cost = engine_module._cost_of({"w1": rec}, item, "new", None, {"mode": "fixed", "N": 11})
    assert cost == {"exp": 2032, "copies_at_arrival": 127, "potentials": 7, "fragments": 1}  # (from the +4 a D4 drop arrives at; 2,031 of the experience is from copies of 16, the last point is the Fragment's)
    upgrade_cost = engine_module._cost_of({"w1": rec}, item, "upgrade", 10, {"mode": "fixed", "N": 11})
    assert upgrade_cost == {"exp": 1024, "copies_at_arrival": 64, "potentials": 1, "fragments": 1}
    ten = engine_module._cost_of({"w1": rec}, at_tier(rec, 10, LIVE), "new", None, {"mode": "fixed", "N": 10})
    assert ten == {"exp": 1008, "copies_at_arrival": 63, "potentials": 6}  # (no step below the top has the key)


# ---- the scope of a trio -------------------------------------------------------------------------------------------------------


def test_the_scope_of_a_trio_takes_the_top_of_its_world():
    assert scope.default_tiers("war-clr-wiz", 11) == (0, 4, 10, 11)
    assert scope.default_tiers("pal-mnk-ber", 11) == tuple(range(12))
    assert scope.default_tiers("war-clr-wiz", 10) == scope.default_tiers("war-clr-wiz") == (0, 4, 10)
    assert scope.default_tiers("pal-mnk-ber") == tuple(range(11))
    assert scope.all_tiers(11) == tuple(range(12)) and scope.all_tiers() == scope.ALL_TIERS
    assert scope.grid_tiers(11) == (0, 4, 10, 11) and scope.grid_tiers(10) == scope.GRID_TIERS == (0, 4, 10)
    assert scope.TIER_CEILING == rules_module.TOP_TIER_CEILING == 11


def test_a_top_that_is_no_tier_of_the_game_is_refused_by_the_scope():
    for bad in (9, 12, 10.0, True, None):
        with pytest.raises(ValueError):
            scope.default_tiers("war-clr-wiz", bad)


# ---- the grid ------------------------------------------------------------------------------------------------------------------


def test_the_grid_runs_over_every_tier_of_the_world_of_its_rules():
    tables = frozen.tables()
    plan = grid.scenarios(("WAR", "CLR", "WIZ"), tables, FROZEN, races=["HUM"], roles=["tank"])
    assert sorted({s.tier for s in plan}) == list(range(11)) == list(grid.TIERS)
    plan = grid.scenarios(("WAR", "CLR", "WIZ"), tables, LIVE, races=["HUM"], roles=["tank"])
    assert sorted({s.tier for s in plan}) == list(range(12))
    with pytest.raises(ValueError):
        grid.scenarios(("WAR", "CLR", "WIZ"), tables, FROZEN, tiers=[11])
    only = grid.scenarios(("WAR", "CLR", "WIZ"), tables, LIVE, races=["HUM"], roles=["tank"], tiers=[11], evidence=["wiki"], buffs=["own"])
    assert only and {s.tier for s in only} == {11}


def test_a_trio_of_the_grid_has_a_third_more_chunks_with_the_fourth_tier_and_the_milestone_a_twelfth_tier_more():
    live_tables = load_tables(rules_module.RULES_PATH.parent.parent)
    non_milestone = ("WAR", "CLR", "WIZ")
    before = len(grid.chunks(grid.scenarios(non_milestone, live_tables, LIVE, tiers=scope.GRID_TIERS)))
    after = len(grid.chunks(grid.scenarios(non_milestone, live_tables, LIVE, tiers=scope.default_tiers(non_milestone, 11))))
    assert (before, after) == (before, before * 4 // 3)
    milestone_before = len(grid.chunks(grid.scenarios(scope.MILESTONE_TRIO, live_tables, LIVE, tiers=scope.all_tiers(10))))
    milestone_after = len(grid.chunks(grid.scenarios(scope.MILESTONE_TRIO, live_tables, LIVE, tiers=scope.default_tiers(scope.MILESTONE_TRIO, 11))))
    assert milestone_after * 11 == milestone_before * 12


# ---- the format of the exporter and of the files ---------------------------------------------------------------------------------


def test_the_bundle_says_the_top_tier_of_its_world():
    assert browser._tier_rules(50, FROZEN)["max_tier"] == "10/1"  # (the bundle writes a number as an exact fraction)
    assert browser._tier_rules(55, LIVE)["max_tier"] == "11/1"


def test_the_format_of_a_milp_document_takes_the_tier_of_an_item_column_to_the_top_it_is_given():
    import milp_fixtures

    cases = milp_fixtures.cases()["valid"]
    name, document = next((name, document) for name, document in cases.items() if document["item_cols"])
    top = dict(document, item_cols=[[*document["item_cols"][0][:3], 11], *document["item_cols"][1:]])
    assert milp_json.MAX_TIER == 10 and milp_json.validate(document) == [] and milp_json.validate(document, 10) == [], name  # (the browser's twin takes 0 to 10: the shared cases hold a tier 11 invalid)
    assert milp_json.validate(top) and milp_json.validate(top, 10)
    assert milp_json.validate(top, 11) == []
    assert milp_json.loads(json.dumps(top), 11) == top
    with pytest.raises(ValueError):
        milp_json.loads(json.dumps(top))


# ---- the site build ----------------------------------------------------------------------------------------------------------------


def test_the_site_reads_a_tier_to_the_ceiling_and_the_build_checks_the_scope_of_its_world():
    assert data.MAX_TIER == rules_module.TOP_TIER_CEILING == 11
    build.check_scope("war-clr-wiz", (0, 4, 10, 11), top=11)
    build.check_scope("pal-mnk-ber", tuple(range(12)), top=11)
    build.check_scope("war-clr-wiz", (0, 4, 10))  # (a world that does not say: 10)
    for slug, tiers in (("war-clr-wiz", (0, 4, 10)), ("pal-mnk-ber", tuple(range(11)))):
        with pytest.raises(build.BuildError, match=r"needs \+0"):
            build.check_scope(slug, tiers, top=11)
    with pytest.raises(build.BuildError):
        build.check_scope("war-clr-wiz", (0, 4, 10, 11))


def test_the_manifest_carries_the_top_tier_of_a_world_that_has_one_above_ten_and_says_nothing_of_one_that_has_ten():
    from test_site_build import engine_assets, engine_data

    plain = json.loads(build.render_manifest(engine_assets(), engine_data()))
    assert "top_tier" not in plain  # (a reader takes a manifest without it as 10: every build of a world of ten tiers is what it was)
    eleven = dataclasses.replace(engine_data(), top_tier=11)
    assert json.loads(build.render_manifest(engine_assets(), eleven))["top_tier"] == 11
    assert dataclasses.replace(engine_data(), top_tier=10) == engine_data()
    with pytest.raises(build.BuildError, match="top tier"):
        build.render_manifest(engine_assets(), dataclasses.replace(engine_data(), top_tier=12))


def test_the_job_of_the_check_of_the_engine_data_carries_the_top_of_a_world_that_has_one_above_ten():
    items = SimpleNamespace(name="items.json", raw=b"{}")
    trios = [SimpleNamespace(meta=SimpleNamespace(slug="pal-mnk-ber"), bundle=SimpleNamespace(name="engine-l55.json", raw=b"{}"))]
    assert "top" not in build.engine_check_job(items, trios, 10)
    job = build.engine_check_job(items, trios, 11)
    assert job["top"] == 11 and job["items"]["name"] == "items.json" and job["bundles"][0]["name"] == "pal-mnk-ber/engine-l55.json"


def test_an_item_page_shows_every_tier_to_the_top_of_its_world_and_names_the_range():
    assert view.tiers_of(LIVE) == tuple(range(12)) and view.tiers_of(FROZEN) == tuple(range(11)) == view.TIERS
    assert view.tier_label(11) == "+11"


def test_an_item_page_has_a_column_for_every_tier_of_its_world_and_the_figures_of_the_top_one():
    from trioforge.site import content

    stats = {"STR": 20, "STA": 40}
    entry = {"id": 9, "name": "Plain Helm", "slots": ["HEAD"], "stats": stats, "weight10": 20, "tier_rule": "drop", "evidence": {"level": "wiki"}}

    def page_of(rules, rules_file):
        return view.item_page(entry, defaults=browser.ITEM_DEFAULTS, rules=rules, book=content.load_rulebook(rules_file), wiki=("Plain Helm", 1))

    live = page_of(LIVE, rules_module.RULES_PATH)
    assert live.tiers == tuple(f"+{tier}" for tier in range(12)) and all(len(row.cells) == 12 for row in live.rows)
    cells = {row.key: row.cells for row in live.rows}
    assert (cells["STR"][11], cells["STA"][11]) == ("42", "84")  # (the client's table at +11)
    assert "+0 to +11" in live.description
    old = page_of(FROZEN, frozen.RULES_FILE)
    assert old.tiers == tuple(f"+{tier}" for tier in range(11)) == tuple(f"+{tier}" for tier in view.TIERS) and all(len(row.cells) == 11 for row in old.rows)
    assert "+0 to +10" in old.description


def test_an_owned_item_ident_of_the_solver_takes_a_tier_to_the_ceiling_and_no_further():
    from trioforge.solver import model as solver_model

    for tier in (0, 4, 10, 11):
        assert solver_model._parse_ident(f"w1@{tier}", "owned") == ("w1", tier)
    for bad in ("w1@12", "w1@100", "w1@04", "w1@-1", "w1@", "w1", "w1@1@1", "@4", 5, None):
        with pytest.raises(ValueError, match="from 0 to 11"):
            solver_model._parse_ident(bad, "owned")


def test_the_last_tier_of_the_trio_page_is_the_one_called_the_endgame():
    assert view.endgame_label(11, 11) == "+11 (endgame)" and view.endgame_label(10, 11) == "+10"
    assert view.endgame_label(10, 10) == "+10 (endgame)" and view.endgame_label(4, 10) == "+4"


def test_the_reach_words_say_the_fragment_for_the_step_into_the_top_tier_and_nothing_new_for_the_others():
    assert view.FRAGMENT_TIER == tiers_model.FRAGMENT_TIER == 11
    assert view.reach_text(4, 11) == "128 copies and one Void Fragment of the Beyond to reach +11"
    assert view.reach_text(0, 11) == "2,047 copies and one Void Fragment of the Beyond to reach +11"  # (the item and the 2,046 copies that arrive at +0: the Fragment gives the last point)
    assert view.reach_text(3, 11) == "256 copies and one Void Fragment of the Beyond to reach +11"
    assert view.reach_text(0, 4) == "16 copies to reach +4" and view.reach_text(4, 10) == "64 copies to reach +10" and view.reach_text(0, 10) == "1,024 copies to reach +10"
    assert view.reach_text(4, 4) == view.reach_text(4, 0) == view.reach_text(None, 11) == view.reach_text(None, 4) == ""
    assert "two a week" not in view.reach_text(4, 11)
    assert view.reach_text(10, 11) == "2 copies and one Void Fragment of the Beyond to reach +11"
    assert view.reach_text(11, 11) == ""
    assert "raid" not in view.reach_text(4, 11)  # (the rows say the Fragment; the notes of the tab say where it comes from)


@pytest.mark.parametrize("rule, difficulty", [("fixed0", 4), ("spell", 4), ("drop", 0), ("drop", 1), ("drop", 2), ("drop", 3), ("drop", 4)])
def test_the_reach_words_count_the_item_and_the_copies_that_the_model_counts_for_every_arrival_and_tier(rule, difficulty):
    """The words are the model's own count: the item itself and the ``copies_at_arrival`` of ``cost_to_reach`` from the tier it arrives at, and the Fragment when the model says ``fragments``. An item of a drop arrives at the
    difficulty, any other at +0; for the step into +11 the Fragment gives the last point of the experience, so an item that arrives at +0 is 2,047 copies, not 2,048."""
    arrival = tiers_model.arrival_tier(rule, difficulty)
    for tier in range(arrival + 1, 12):
        cost = tiers_model.cost_to_reach(rule, arrival, tier, difficulty, top=11)
        copies = f"{cost['copies_at_arrival'] + 1:,} copies"
        want = f"{copies} and one Void Fragment of the Beyond to reach +{tier}" if cost.get("fragments") == 1 else f"{copies} to reach +{tier}"
        assert view.reach_text(arrival, tier) == want, (rule, difficulty, tier)
    assert view.reach_text(arrival, arrival) == ""


def test_the_browser_code_says_the_reach_words_exactly_as_the_generator_does_for_every_arrival_and_tier():
    """``static/format.js`` ``reachText`` is run by Node over every arrival (none, +0 to +11) and every tier (+0 to +11), and each answer is the generator's own line. ``tests-js/reach-words.test.mjs`` pins the same
    examples on the browser's side."""
    if shutil.which("node") is None:
        if os.environ.get("TRIOFORGE_REQUIRE_NODE") == "1":
            pytest.fail("Node is needed (TRIOFORGE_REQUIRE_NODE is set)")
        pytest.skip("Node is needed")
    format_js = (Path(__file__).resolve().parents[2] / "pipeline" / "trioforge" / "site" / "static" / "format.js").as_uri()
    script = (
        f"import {{ reachText }} from {json.dumps(format_js)};"
        "const out = [];"
        "for (const arrival of [null, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]) for (let tier = 0; tier <= 11; tier += 1) out.push([arrival, tier, reachText(arrival, tier)]);"
        "console.log(JSON.stringify(out));"
    )
    done = subprocess.run(["node", "--input-type=module"], input=script, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    cases = json.loads(done.stdout)
    assert len(cases) == 13 * 12
    assert [(arrival, tier, said) for arrival, tier, said in cases if said != view.reach_text(arrival, tier)] == []


def test_the_picker_of_the_upgrade_tab_offers_every_tier_to_the_top_of_the_world():
    import re

    env = build.make_env()
    assert env.globals["top_tier"] == 10  # (a build sets it from its rules)
    template = env.get_template("upgrade.html.j2")
    page = SimpleNamespace(slug="pal-mnk-ber", level=55)
    for top in (10, 11):
        env.globals["top_tier"] = top
        options = re.findall(r'<option value="(\d+)">\+(\d+)</option>', template.render(page=page, engine_remote=False))
        assert options == [(str(tier), str(tier)) for tier in range(top + 1)]


def test_the_template_of_an_item_page_says_its_range_from_the_tiers_it_shows():
    text = (build.TEMPLATES / "item.html.j2").read_text(encoding="utf-8")
    assert "+0 to +10" not in text and "page.tiers[-1]" in text


# ---- the release and the recompute ------------------------------------------------------------------------------------------------


def test_the_files_of_a_release_may_hold_the_top_tier_of_their_world():
    from trioforge.precompute import assemble

    assert assemble.MAX_TIER == 11


def test_the_ceiling_of_the_parity_stride_follows_the_scope_of_its_world():
    from trioforge.precompute import release

    assert release.parity_stride_ceiling() * 4 == release.parity_stride_ceiling(11) * 3


def test_a_recompute_may_ask_for_the_top_tier():
    from trioforge import recompute

    assert recompute.parse_tiers("0,4,10,11") == (0, 4, 10, 11)
    with pytest.raises(recompute.Refused):
        recompute.parse_tiers("0,4,12")


def test_the_slots_of_a_kit_are_unchanged():
    assert len(SLOT_INSTANCES) == 22


def test_a_build_of_results_of_ten_tiers_against_rules_that_say_eleven_is_refused_by_the_check_of_the_engine_data(tmp_path):
    """The two halves of the top tier meet in the build: the Python side hands the top of the rules to ``check_engine_data.mjs`` (the job's ``top``), and the script refuses a bundle that does not say the same top. The committed
    results are the frozen world's (bundles of ten tiers), so a document that says eleven over them is two worlds in one build, and a document that says ten (``levels.make_strict(..., top=10)``) is not."""
    import shutil

    import levels
    from test_site_build import need_node, run_build

    need_node()
    for top, refused in ((11, True), (10, False)):
        root = tmp_path / f"root{top}"
        shutil.copytree(frozen.ROOT, root)
        document = json.loads(frozen.RULES_FILE.read_text(encoding="utf-8"))
        (root / "rules" / "rules.json").write_text(json.dumps(levels.make_strict(document, top=top)), encoding="utf-8")
        out = tmp_path / f"dist{top}"
        if refused:
            with pytest.raises(build.BuildError, match=r"bundle\.tier_rules\.max_tier is not the highest tier of the world of the release \(11\)"):
                run_build(out, tmp_path, rules=root / "rules" / "rules.json", engine="remote")
        else:
            run_build(out, tmp_path, rules=root / "rules" / "rules.json", engine="remote")
            assert "top_tier" not in json.loads((out / "engine-manifest.json").read_text(encoding="utf-8"))  # (a world of ten tiers writes no top)
