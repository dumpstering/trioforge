"""The default view opens at the top tier of its world: +11 where the rules say the world has eleven tiers, +4 in a world of ten.

The precompute makes ``defaults.json`` (the best race, the lines of what a place loses, the flip notes), the seals of ``robust.json`` and the plan of Effects to exalt at the tier of
the default view, and the page reads that tier from the file. Two small runs on an invented catalog show it: one in the checkout's world (the top tier is 11) and one in the frozen
level-50 world (ten tiers, which does not move). Every item is invented (``test_precompute.make_item``).
"""

from __future__ import annotations

import json
from pathlib import Path

import frozen
import pytest
from test_precompute import CATALOG, small_world, write_catalog

from trioforge import precompute as pc
from trioforge import scope
from trioforge.precompute import kitwhy
from trioforge.site import data

SLUG = "pal-mnk-ber"
NARROW = {"races": ("OGR", "TRL"), "roles": ("tank",)}
TIERS_11 = (0, 4, 10, 11)  # the scope of a trio of the grid in a world of eleven tiers (the run takes the tiers it is given as its scope)
TIERS_10 = (0, 4, 10)


def read(folder: Path, name: str):
    return json.loads((folder / name).read_text(encoding="utf-8"))


# ---- the function --------------------------------------------------------------------------------------------------------------------


def test_the_default_tier_of_a_world_is_its_top_tier_above_ten_and_four_otherwise():
    assert scope.default_tier(10) == 4 and scope.default_tier() == 4
    assert scope.default_tier(11) == 11
    assert pc.DEFAULT_TIER == 4  # (what the constant always said: the default tier of a world of ten tiers)
    for bad in (9, 12, 10.0, True, None):
        with pytest.raises(ValueError):
            scope.default_tier(bad)


def test_every_scope_of_a_world_holds_its_default_tier():
    for top in (10, 11):
        for trio in ("war-clr-wiz", "pal-mnk-ber"):
            assert scope.default_tier(top) in scope.default_tiers(trio, top)


def test_the_robustness_tiers_are_four_and_ten_and_the_default_tier_of_the_world():
    assert pc.robust_tiers(10) == (4, 10)
    assert pc.robust_tiers(11) == (4, 10, 11)
    assert pc.ROBUST_TIERS == (4, 10)


# ---- a world of eleven tiers ---------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def eleven(tmp_path_factory):
    """A narrow run in the checkout's world (top tier 11): two races, the Tank, the tiers of a trio of the grid, the seals and the flip check on."""
    root = tmp_path_factory.mktemp("eleven")
    catalog = write_catalog(root / "catalog.json", CATALOG)
    world = small_world(root / "world")
    out = root / "results"
    summary = pc.run(SLUG, out, catalog=catalog, tables_root=world, processes=1, tiers=TIERS_11, **NARROW)
    assert not summary.violations, summary.violations
    return out / SLUG, summary


def test_a_world_of_eleven_tiers_opens_its_default_view_at_plus_eleven(eleven):
    folder, summary = eleven
    assert summary.tiers == (0, 4, 10, 11)
    defaults = read(folder, "defaults.json")
    assert defaults["view"]["tier"] == 11 and defaults["view"]["role"] == "tank"
    assert defaults["robustness"] == "done"
    results = data.load_trio(folder, rules_version=defaults["rules_version"])
    assert results.defaults.tier == 11 and results.defaults.value == read(folder, "defaults.json")["F"]
    assert results.shards[(results.defaults.evidence, results.defaults.buffs)].scenario(results.defaults.race, "tank", 11, results.defaults.setup).value == results.defaults.value


def test_a_world_of_eleven_tiers_has_seals_at_four_ten_and_eleven(eleven):
    folder, _ = eleven
    robust = read(folder, "robust.json")
    assert robust["tiers"] == [4, 10, 11]
    assert sorted(map(int, robust["roles"]["tank"])) == [4, 10, 11]
    defaults = read(folder, "defaults.json")
    results = data.load_trio(folder, rules_version=defaults["rules_version"])
    labels = results.robust.labels_for(defaults["race"], "tank", 11, defaults["setup"], defaults["view"]["evidence"], defaults["view"]["buffs"])
    assert labels is not None and len(labels) == 22  # (the page bakes the seals in for the view it opens on)


def test_the_why_of_the_default_kit_is_made_at_plus_eleven_and_names_the_heroic_stats(eleven):
    folder, _ = eleven
    defaults = read(folder, "defaults.json")
    terms = {term for place in defaults["why"]["places"] if place is not None for term, _, _ in place["loss"]}
    assert terms & {f"HEROIC_{key}" for key in ("STR", "STA", "AGI", "DEX", "WIS", "INT")}, terms


def test_a_run_of_a_world_of_eleven_tiers_that_leaves_out_plus_eleven_is_refused(tmp_path):
    catalog = write_catalog(tmp_path / "catalog.json", CATALOG)
    world = small_world(tmp_path / "world")
    for tiers in ((0, 4, 10), (0, 4), (4,)):
        with pytest.raises(pc.PrecomputeError) as caught:
            pc.run(SLUG, tmp_path / "results", catalog=catalog, tables_root=world, processes=1, tiers=tiers, robustness=False, **NARROW)
        assert "leave out +11, the tier of the default view" in str(caught.value) and "\n" not in str(caught.value)
    assert not (tmp_path / "results" / SLUG / "defaults.json").exists()


# ---- a world of ten tiers does not move ------------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def ten(tmp_path_factory):
    """The same narrow run in the frozen level-50 world (ten tiers)."""
    root = tmp_path_factory.mktemp("ten")
    catalog = write_catalog(root / "catalog.json", CATALOG)
    world = small_world(root / "world", source=frozen.ROOT)
    out = root / "results"
    summary = pc.run(SLUG, out, catalog=catalog, tables_root=world, processes=1, tiers=TIERS_10, **NARROW)
    assert not summary.violations, summary.violations
    return out / SLUG, summary


def test_a_world_of_ten_tiers_keeps_its_default_view_at_plus_four(ten):
    folder, summary = ten
    assert summary.tiers == (0, 4, 10)
    defaults = read(folder, "defaults.json")
    assert defaults["view"]["tier"] == 4 and defaults["robustness"] == "done"
    robust = read(folder, "robust.json")
    assert robust["tiers"] == [4, 10] and sorted(map(int, robust["roles"]["tank"])) == [4, 10]


def test_a_run_of_a_world_of_ten_tiers_that_leaves_out_plus_four_is_still_refused(tmp_path):
    catalog = write_catalog(tmp_path / "catalog.json", CATALOG)
    world = small_world(tmp_path / "world", source=frozen.ROOT)
    with pytest.raises(pc.PrecomputeError, match=r"leave out \+4, the tier of the default view"):
        pc.run(SLUG, tmp_path / "results", catalog=catalog, tables_root=world, processes=1, tiers=(0, 10), robustness=False, **NARROW)


# ---- the terms of the why ---------------------------------------------------------------------------------------------------------------------


def test_the_heroic_terms_of_the_why_are_those_of_the_model_and_the_reader_knows_them():
    from trioforge.model.items import HEROIC_KEYS

    assert [term for term in kitwhy.TERMS if term.startswith("HEROIC_")] == [f"HEROIC_{key}" for key in HEROIC_KEYS]
    assert tuple(data.WHY_TERMS) == tuple(term for term in kitwhy.TERMS if term != "CORRUPTION")


def test_a_heroic_term_loses_what_the_kit_is_worth_without_those_heroic_points_of_that_item():
    import solver_helpers as H

    from trioforge.model import formulas as fm
    from trioforge.model.items import SLOT_INSTANCES

    profile = H.make_profile(("CLR", "WIZ", "ENC"), "ERU", {"HP": 1, "MANA": 1})
    head = SLOT_INSTANCES.index("HEAD")
    item = H.make_item("a", {"HEAD"}, stats={"STA": 40, "WIS": 30}, heroic={"STA": 5, "WIS": 4, "STR": 3})
    kit = [None] * len(SLOT_INSTANCES)
    kit[head] = item
    compiled = fm.compile_profile(profile)
    base = fm.evaluate_truthful(compiled, kit, None, setup=None).F
    place = kitwhy.why_places(profile, kit, None, None)[head]
    losses = {term: (loss, reason) for term, loss, reason in place["loss"]}
    assert {"STA", "WIS", "HEROIC_STA", "HEROIC_WIS", "HEROIC_STR"} <= set(losses)
    for key in ("STA", "WIS", "STR"):
        trial = list(kit)
        trial[head] = H.make_item("a", {"HEAD"}, stats={"STA": 40, "WIS": 30}, heroic={k: v for k, v in item.heroic.items() if k != key})
        assert losses[f"HEROIC_{key}"][0] == float(base - fm.evaluate_truthful(compiled, trial, None, setup=None).F)
    assert losses["HEROIC_STA"][0] > 0 and losses["HEROIC_WIS"][0] > 0  # (10 hit points a point of heroic stamina, 10 mana a point of heroic wisdom)
    assert losses["HEROIC_STR"] == (0.0, None)  # (no weight scores what a heroic point of strength gives)
    assert [loss for _, loss, _ in place["loss"]] == sorted((loss for _, loss, _ in place["loss"]), reverse=True)  # (the largest first, as every why has it)


def test_an_item_with_no_heroic_stat_has_the_terms_it_always_had():
    import solver_helpers as H

    from trioforge.model.items import SLOT_INSTANCES

    profile = H.make_profile(("CLR", "WIZ", "ENC"), "ERU", {"HP": 1})
    kit = [None] * len(SLOT_INSTANCES)
    kit[SLOT_INSTANCES.index("HEAD")] = H.make_item("a", {"HEAD"}, stats={"STA": 40, "WIS": 30}, heroic={"STA": 0})
    assert [term for term, _, _ in kitwhy.why_places(profile, kit, None, None)[SLOT_INSTANCES.index("HEAD")]["loss"]] == ["STA", "WIS"]


# ---- a narrow run that opens at another tier of its scope -------------------------------------------------------------------------------------


def test_a_run_may_be_asked_for_the_tier_of_its_default_view_and_it_must_be_one_of_its_scope(tmp_path):
    """The narrow grid of a browser test has no +11: its run says the tier its page opens at. A release and the command line never give it."""
    catalog = write_catalog(tmp_path / "catalog.json", CATALOG)
    world = small_world(tmp_path / "world")
    common = dict(catalog=catalog, tables_root=world, processes=1, **NARROW)
    summary = pc.run(SLUG, tmp_path / "results", tiers=(0, 4), view_tier=4, **common)
    assert summary.tiers == (0, 4) and not summary.violations
    assert read(tmp_path / "results" / SLUG, "defaults.json")["view"]["tier"] == 4
    assert read(tmp_path / "results" / SLUG, "robust.json")["tiers"] == [4]
    with pytest.raises(pc.PrecomputeError, match=r"leave out \+10, the tier of the default view"):
        pc.run(SLUG, tmp_path / "other", tiers=(0, 4), view_tier=10, robustness=False, **common)
    for bad in (True, 4.0, "4"):
        with pytest.raises(pc.PrecomputeError, match="whole number"):
            pc.run(SLUG, tmp_path / "other", tiers=(0, 4), view_tier=bad, robustness=False, **common)
