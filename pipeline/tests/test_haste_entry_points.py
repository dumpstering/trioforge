"""The entry points of the rule ``haste.wear_best``: for each one that answers "which kit is best", a scenario of the sample where the rule changes the kit, asked through that entry point, wears the bar; for each that values a GIVEN kit, a kit below the bar
valued without complaint; and the three kinds that need care: a path whose end is worth less than its start (Upgrade), a check that claims no better kit exists (the swaps of the runner-ups), and the pruning.

The scenario is the Human of the Warrior, Shaman and Rogue trio, Tank, two-hander, +10, wiki items, own buffs, on the live files (level 55, the rule on). Without the rule its kit wears Ragebringer, a weapon of 50 haste, and a girdle with better stats; with it the kit
wears the Belt of the Four Winds of 51 (the highest worn haste of the pool: the rule costs 0.009 percent of the value). The same entry point on a root whose rules say ``haste.wear_best`` false is the rule off.

The entry points, each on or off and why (every one is asked below):

====================================  ======  ==========================================================================================================================================================================
``precompute/grid.py`` solve_chunk    on      the rows of the precompute: each solve is ``solve_scenario`` under the options of the run, with the H* of its own program; the kit is checked against the evaluator's own count of worn haste
``precompute/grid.py`` audit_race     on      the unpruned solve of a race, which must equal the pruned one: both are held, each with its own H* (the pruning keeps H*)
``precompute/grid.py`` empty_value    on      the naked character's solve (an empty pool: no haste item, no bar, no cost)
``precompute/grid.py`` runnerup_chunk check   a swap that counts less worn haste than the kit and is worth more is the kit the rule rules out (left out, no violation), one of an item anyone can wear that counts more is a violation; the rest is judged as before
``precompute/seals.py``, ``solver/robust.py``   on   the variants solve again under the same options, each with its own H* (the weights do not change what is feasible)
``precompute/release.py`` spot check  on      the unpruned solve of one scenario of each trio under the options of the run (covered by the release tests of the spot check at the live level)
``service/engine.py`` best kit        on      the view's options are the context's
``service/engine.py`` Upgrade         on      Equip now, each step and each set are held to the H* of their own program (the owned items, and at most one addition or k additions); the look for an earlier equal addition, the solve of the earlier addition alone and the question "does a kit that adds nothing come as close?" are held to the bar of the step's program and work out none of their own (see the module docstring of ``upgrade.py``)
``service/engine.py`` kit value, motes, ``kitvalue.py``, ``motes.py``   off   a given kit is valued as it is; a kit link below the bar is valued without complaint
``upgrade.every_slot``                off   the swaps of a given kit are valued, never solved
``checks/``                           off   every check values a kit of a results folder (the evaluator) and none solves a program (a test scans the imports)
``bench.py``                          off   it times the plain program (``build_milp`` and ``prune`` with their default options: the weapon term and the levels are not part of it), and no answer of it is a kit
``export/`` (fixtures, brute force)   off   invented level-50 instances for the frozen browser engine, whose options are the default ones
``solver/compat.py``                  off   the private legacy objective: no role, no weapon term
====================================  ======  ==========================================================================================================================================================================
"""

from __future__ import annotations

import ast
import dataclasses
import json
import re
from collections import Counter
from fractions import Fraction as F
from pathlib import Path

import pytest

import levels
from trioforge import rules as rules_module
from trioforge import upgrade
from trioforge.model import formulas as fm
from trioforge.model import tables as tables_module
from trioforge.precompute import grid, seals
from trioforge.service.engine import Engine, Settings
from trioforge.solver.model import best_worn_haste, held_to_best_haste, ident

REPO = Path(__file__).resolve().parents[2]
PACKAGE = REPO / "pipeline" / "trioforge"
CATALOG = REPO / "derived" / "catalog.json"
TRIO = ("WAR", "SHM", "ROG")
SLUG = grid.trio_slug(grid.parse_trio("war-shm-rog"))
RACE, ROLE, SETUP, TIER, EVIDENCE, BUFFS = "HUM", "tank", "2h", 10, "wiki", "own"
KEY = grid.ChunkKey(EVIDENCE, BUFFS, ROLE, SETUP, TIER)
BOW = grid.ChunkKey(EVIDENCE, BUFFS, ROLE, "ranged", TIER)  # (the Tank with the Bow setup: a view where a single swap of the waist beats the kit of the rule, so the runner-ups must know it)


class World:
    """The live files with the rule on, and a copy of the same files with the rule off: a context, a chunk, the options, an engine each."""

    def __init__(self, tables, ctx, tmp_path):
        self.tables, self.on_ctx, self.tmp = tables, ctx, tmp_path
        off_data = levels.data_at_55()
        next(rule for rule in off_data["rules"] if rule["id"] == "haste.wear_best")["value"] = False
        self.off_root = levels.root_at_55(tmp_path / "off", rules=off_data)
        self.off_tables = tables_module.load(self.off_root)
        config, _ = grid.load_inputs(TRIO, catalog_path=CATALOG, tables_root=self.off_root, procs=True, tables=self.off_tables)
        self.off_ctx = grid.Context(config, tables=self.off_tables)
        self._chunks = {}

    def chunk(self, which, key=None):
        key = key or KEY
        if (which, key) not in self._chunks:
            ctx = self.on_ctx if which == "on" else self.off_ctx
            self._chunks[(which, key)] = grid.solve_chunk(ctx, key, [RACE])
        return self._chunks[(which, key)]

    def row(self, which, key=None):
        return self.chunk(which, key)["rows"][0]

    def kit(self, which):
        vecs = self.on_ctx.vecs(TIER)
        return [vecs[k] if k is not None else None for k in self.row(which)["kit"]]


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    tables = tables_module.load(REPO)
    config, _ = grid.load_inputs(TRIO, catalog_path=CATALOG, tables_root=REPO, procs=True, tables=tables)
    return World(tables, grid.Context(config, tables=tables), tmp_path_factory.mktemp("rule-off"))


def worn_haste(kit):
    return max([item.haste for item in kit if item is not None] + [0])


# ---- the rule is on in the live world and off in the other, for this build -----------------------------------------------------------------------------


def test_the_scenario_is_one_where_the_rule_changes_the_kit_and_it_costs_what_the_note_says(world):
    on, off = world.row("on"), world.row("off")
    assert held_to_best_haste(world.on_ctx.profile(RACE, ROLE, BUFFS, EVIDENCE), world.on_ctx.options) and not world.off_ctx.options.wear_best_haste
    assert (on["haste"], off["haste"]) == (51, 50) and on["kit"] != off["kit"]
    assert 0 < (off["F"] - on["F"]) / off["F"] < 0.01  # the loss, 0.009 percent
    assert worn_haste(world.kit("on")) == 51 and worn_haste(world.kit("off")) == 50


# ---- on: the precompute, the audit, the seals, the service -----------------------------------------------------------------------------------------------


def test_the_chunk_of_the_precompute_wears_the_highest_haste_of_its_pool_and_the_rows_say_the_haste_the_kit_counts(world):
    pool = world.on_ctx.pool(EVIDENCE, TIER)  # (the pool before any pruning)
    row = world.row("on")
    profile = world.on_ctx.profile(RACE, ROLE, BUFFS, EVIDENCE)
    usable = upgrade.usable_by(profile)
    # the highest haste of an item that this Human, in this trio, with the two-hander, can put on: its class, race and deity admit it and a place of its own takes it under the setup and the Any rule (the places the builder's columns offer, written once more in upgrade.py)
    top = max(item.haste for item in pool if usable(item) and any(upgrade._fits_place(item, place, SETUP, world.on_ctx.options.any_rule) for place in item.slots))
    assert top > worn_haste(world.kit("off")) and row["haste"] == worn_haste(world.kit("on")) == top  # (the kit wears the highest haste the pool offers, and the rule-off kit of 50 does not)
    assert world.chunk("on")["audit"]["race"] == RACE and world.chunk("on")["pruned"] < world.chunk("on")["pool"]


def test_the_row_of_the_precompute_is_checked_against_the_evaluators_own_count_of_worn_haste(world, monkeypatch):
    """``_solve_one`` refuses a kit that counts less worn haste than the bar of its solve: a solve that returns the rule-off kit while saying it was held (a bar of 51) is stopped, not recorded."""
    pruned = grid.prune(world.on_ctx.pool(EVIDENCE, TIER), world.on_ctx.profile(RACE, ROLE, BUFFS, EVIDENCE), TIER, SETUP, world.on_ctx.buffsets[BUFFS], world.on_ctx.options)
    real = grid.solve_scenario

    def cheat(profile, items, setup, buffset, options, **kwargs):
        found = real(profile, items, setup, buffset, dataclasses.replace(options, wear_best_haste=frozenset()), **kwargs)  # (the rule-off kit)
        return dataclasses.replace(found, bar=51)

    monkeypatch.setattr(grid, "solve_scenario", cheat)
    with pytest.raises(grid.ScenarioError, match=r"worn haste of 50%, below the bar of min\(51, 85\)"):
        grid._solve_one(world.on_ctx, KEY, RACE, pruned)


def test_a_race_solved_again_with_the_whole_pool_is_the_pruned_value_with_the_rule_on(world):
    pool = world.on_ctx.pool(EVIDENCE, TIER)
    row = world.row("on")
    assert world.chunk("on")["audit"]["race"] == RACE and abs(world.chunk("on")["audit"]["F"] - row["F"]) <= 1e-9 * row["F"]  # (solve_chunk audited it itself)
    assert grid.audit_race(world.on_ctx, KEY, RACE, pool, row["F"])["F"] == pytest.approx(row["F"], rel=1e-9)


def test_the_haste_a_row_counts_is_split_into_the_spell_haste_and_the_worn_haste_from_what_the_row_holds(world):
    """The invariants of a held build ask whether two kits count the same spell haste and the same worn haste. A row holds the total of haste its kit counts and the buffs it chose, and ``haste_split`` gives the two parts from them with the buff set
    of the context; the evaluator's own count of the kit says the same."""
    for buffs in ("own", "group"):
        key = grid.ChunkKey(EVIDENCE, buffs, ROLE, SETUP, TIER)
        row = world.row("on", key)
        spell, worn = grid.haste_split(world.on_ctx, key, row)
        vecs = world.on_ctx.vecs(TIER)
        kit = [vecs[k] if k is not None else None for k in row["kit"]]
        profile = world.on_ctx.profile(RACE, ROLE, buffs, EVIDENCE)
        totals = grid.eval_buff_totals(world.on_ctx.buffsets[buffs].totals(tuple(row["buffs"])))
        counted = fm.evaluate_truthful(profile.eval_profile, kit, totals, setup=SETUP, procs=world.on_ctx.options.procs).totals["haste"]
        assert (spell, worn) == (min(counted["spell"], profile.eval_profile.haste_cap), counted["worn_counted"]) and spell + worn == row["haste"]
    assert grid.haste_split(world.on_ctx, KEY, world.row("on")) == (0, 51)  # (own buffs take no haste spell here: the belt of 51 is all the haste)


def test_the_naked_character_has_no_bar_and_costs_no_solve(world):
    assert world.on_ctx.empty_value(RACE, ROLE, BUFFS) == world.off_ctx.empty_value(RACE, ROLE, BUFFS)


def test_the_seals_of_the_robustness_solves_are_made_of_kits_that_wear_the_bar(world):
    row = world.row("on")
    scenario = grid.robust_scenario(world.on_ctx, RACE, ROLE, TIER, SETUP, row)
    assert scenario.options.wear_best_haste == world.on_ctx.options.wear_best_haste
    labels = seals.seal_hook(scenario)  # (it refuses a base of the robustness solve that is not the solved kit: both are held to the bar)
    assert set(labels) == set(grid.shards.PLACES)


def test_every_variant_of_the_robustness_solves_counts_the_best_worn_haste_its_room_leaves(world):
    """``seal_hook`` solves the scenario and each of its variants (``robustness_report``, canonically and with no time limit) under the options of the run. The variants change the weights, a rule of the profile or the weapon rate, never what a kit may wear,
    so each solve is held to the bar of the same pool: its kit counts, by the evaluator's own count, at least min(H*, room), H* being worked out here from the pool before any pruning under the variant's own profile and items, and ``room`` what the spell haste of
    the kit's own buffs leaves under the cap. (The scenario is one where the rule changes the kit: without it the base kit wears 50.)"""
    from trioforge.solver import robust

    scenario = grid.robust_scenario(world.on_ctx, RACE, ROLE, TIER, SETUP, world.row("on"))
    made = seals.solver_scenario(scenario)
    report = robust.robustness_report(made)
    solved = [("the base scenario", made.profile, {}, report.base)] + [(variant.label, variant.profile, variant.item_options, solution) for variant, solution in report.runs]
    assert len(solved) > 10 and any(variant.item_options for variant, _ in report.runs) and any(variant.kind == "rule" for variant, _ in report.runs)  # (the weights, a rule and the weapon rate are all solved)
    for label, profile, item_options, solution in solved:
        hstar = best_worn_haste(profile, list(made.pool(**item_options)), SETUP, made.buffset, made.options)  # (the pool of the variant before any pruning)
        totals = grid.eval_buff_totals(made.buffset.totals(tuple(solution.buffs)))
        counted = fm.evaluate_truthful(profile.eval_profile, list(solution.kit), totals, setup=SETUP, procs=made.options.procs).totals["haste"]
        room = max(0, fm.fr(profile.eval_profile.haste_cap) - fm.fr(counted["spell"]))
        assert hstar == 51 and counted["worn_counted"] >= min(hstar, room), (label, hstar, counted["worn_counted"], room)
    assert report.base.breakdown.totals["haste"]["worn_counted"] == 51  # (the kit of the rule, not the rule-off kit of 50)


def test_the_service_answers_the_best_kit_with_the_bar_on_the_live_files_and_the_old_kit_on_the_files_that_say_false(world):
    request = {"trio": SLUG, "level": 55, "race": RACE, "role": ROLE, "setup": SETUP, "tier": TIER, "evidence": EVIDENCE, "buffs": BUFFS}
    on = Engine(Settings(tables_root=str(REPO), catalog_path=str(CATALOG))).best_kit(request)
    off = Engine(Settings(tables_root=str(world.off_root), catalog_path=str(CATALOG))).best_kit(request)
    strip = lambda kit: [None if name is None else name.rpartition("@")[0] for name in kit]  # noqa: E731  (the service names an item key@tier)
    assert on["status"] == "optimal" and strip(on["kit"]) == world.row("on")["kit"] and strip(off["kit"]) == world.row("off")["kit"]
    assert on["value"] < off["value"] and on["kit"] != off["kit"]
    assert abs(on["value"] - world.row("on")["F"]) < 1e-6 * on["value"]


def test_with_a_haste_spell_counted_the_service_asks_only_for_the_room_under_the_cap(world):
    """The buff set that keeps the haste of the spells ("I have a haste spell"): the kit may take a haste buff, and then only the room it leaves under the cap of the level is needed (and none if it fills the cap). The kit counts at least
    min(H*, room) of worn haste, by the evaluator's own count, whatever buffs it takes, and asks for no more than that: where the kit of the rule off already counts it, the kit is that kit, at the same value."""
    request = {"trio": SLUG, "level": 55, "race": RACE, "role": ROLE, "setup": SETUP, "tier": TIER, "evidence": EVIDENCE, "buffs": "own+haste"}
    on_engine = Engine(Settings(tables_root=str(REPO), catalog_path=str(CATALOG)))
    off_engine = Engine(Settings(tables_root=str(world.off_root), catalog_path=str(CATALOG)))
    on, off = on_engine.best_kit(request), off_engine.best_kit(request)
    assert on["status"] == off["status"] == "optimal" and on["value"] <= off["value"] + 1e-6
    ctx = on_engine._context(on_engine.validate({**request, "setup": SETUP}))
    profile = ctx.profile(RACE, ROLE, "own+haste", EVIDENCE)
    vecs = ctx.vecs(TIER)
    kit = [None if name is None else vecs[name.rpartition("@")[0]] for name in on["kit"]]
    totals = grid.eval_buff_totals(ctx.buffsets["own+haste"].totals(tuple(on["buffs"])))
    counted = fm.evaluate_truthful(profile.eval_profile, kit, totals, setup=SETUP, procs=ctx.options.procs).totals["haste"]
    pool = ctx.pool(EVIDENCE, TIER)  # (H* of the pool before any pruning: the service solved a pruned pool, whose H* is the same, which the bar of its own solve already says)
    hstar = best_worn_haste(profile, pool, SETUP, ctx.buffsets["own+haste"], ctx.options)
    room = max(0, fm.fr(profile.eval_profile.haste_cap) - fm.fr(counted["spell"]))
    assert counted["spell"] > 0 and counted["worn_counted"] >= min(hstar, room) and hstar == 45  # (the kit does take a haste spell, so the room it leaves is what the rule asks for; at 30 buff places the spell is always on, so H* is itself the room it leaves, 45, where the pool's belt of 51 counted at 15)
    # The other side: the kit asks for no more than the room. The spell counts 40, which leaves 85 - 40 = 45, and the kit wears Ragebringer of 50, which counts 45: exactly the room, and below the 51 that the pool has. A solver that asked for the full 51 under that spell would
    # give another kit (the belt of 51, with the spell or without it) worth less, so the kit must be the rule-off kit, which already counts min(H*, room), at the same value.
    assert (counted["spell"], room, counted["worn_counted"]) == (40, 45, 45) and counted["worn_counted"] == min(hstar, room)
    off_kit = [None if name is None else vecs[name.rpartition("@")[0]] for name in off["kit"]]
    off_totals = grid.eval_buff_totals(ctx.buffsets["own+haste"].totals(tuple(off["buffs"])))
    off_counted = fm.evaluate_truthful(profile.eval_profile, off_kit, off_totals, setup=SETUP, procs=ctx.options.procs).totals["haste"]
    off_room = max(0, fm.fr(profile.eval_profile.haste_cap) - fm.fr(off_counted["spell"]))
    assert off_counted["worn_counted"] >= min(hstar, off_room)  # (the kit of the rule off meets the bar of the room it leaves, so the rule changes nothing here)
    assert on["kit"] == off["kit"] and on["buffs"] == off["buffs"] and on["value"] == off["value"]


@pytest.mark.parametrize(("custom", "rule_matters"), [({"HASTE": 0}, True), ({"ATK": 0}, False), ({"HASTE": 0, "ATK": 0}, True)], ids=["haste", "damage", "both"])
def test_a_request_that_gives_haste_or_damage_a_weight_of_zero_is_held_to_the_rule_all_the_same(world, custom, rule_matters):
    """The rule is the build's, not the visitor's weights: a weight of zero on haste (so the weapons alone pay for it), on attack (so the damage weight, which follows it, is zero too) or on both gives a kit that wears the 51."""
    request = {"trio": SLUG, "level": 55, "race": RACE, "role": ROLE, "setup": SETUP, "tier": TIER, "evidence": EVIDENCE, "buffs": BUFFS, "weights": {"custom": custom}}
    on = Engine(Settings(tables_root=str(REPO), catalog_path=str(CATALOG))).best_kit(request)
    off = Engine(Settings(tables_root=str(world.off_root), catalog_path=str(CATALOG))).best_kit(request)
    assert on["status"] == "optimal" and on["totals"]["haste"] == 51
    if rule_matters:
        assert off["totals"]["haste"] < 51 and on["value"] < off["value"]  # (the same request on the files that say false wears less haste and is worth more)
    else:  # (a weight of zero on attack alone: the weapon of 50 haste is not paid for either, so the kit of this build wears the 51 with or without the rule)
        assert off["totals"]["haste"] == 51 and on["value"] == off["value"] and on["kit"] == off["kit"]


def test_the_spot_check_of_the_release_solves_the_unpruned_pool_under_the_options_of_the_run(world, monkeypatch, tmp_path):
    """The release's pruning spot check solves one shipped scenario again with the whole pool and holds it to the shipped value. It reads the options of the run from the tables it is given: the live files hold the build to the bar and agree with the
    row the precompute shipped (the kit that wears the belt of 51); the files that say false give the other kit, and the check refuses the shipped value."""
    from trioforge.precompute import release

    row = world.row("on")
    draw = (EVIDENCE, BUFFS, RACE, ROLE, TIER, SETUP, round(row["F"], 2))
    monkeypatch.setattr(release, "_spot_draw", lambda folder, slug, seed: draw)
    spec = {"slug": SLUG, "folder": str(tmp_path), "seed": 1, "catalog": str(CATALOG), "chunk_code": None}
    held = release._spot_task({**spec, "tables_root": str(REPO)})
    free = release._spot_task({**spec, "tables_root": str(world.off_root)})
    assert held.ok and abs(held.solved - draw[-1]) <= release.SPOT_TOLERANCE
    assert not free.ok and free.solved > draw[-1]  # (the unpruned optimum without the rule is worth more than the kit the rule ships)


# ---- check: the swaps of the runner-ups ------------------------------------------------------------------------------------------------------------------


def test_a_swap_that_drops_the_best_haste_is_no_better_kit_with_the_rule_and_is_one_without_it(world):
    """The runner-ups value every swap of an item for the kit's, and stop the run on a swap that beats the kit (the kit would not be the best). With the rule, a swap that counts less worn haste than the kit and is worth more is the kit the rule rules
    out: not listed, not a violation; one that is worth less is listed with its delta, as it is with the rule off. The same kit asked of the same check with the rule off gives a violation (the belt of 51 for a stat belt, in the waist): the check had
    to know. The bar is worked out here: H* of the whole pool of the view under its setup (every legal kit), the room the spell haste of the kit's buffs leaves under the cap, and the kit counts exactly their least."""
    row = world.row("on", BOW)
    entry = grid.RunnerupInput(RACE, "ranged", tuple(row["kit"]), tuple(row["buffs"]), row["haste"])
    held = grid.runnerup_chunk(world.on_ctx, ROLE, TIER, [entry])
    free = grid.runnerup_chunk(world.off_ctx, ROLE, TIER, [entry])  # (the same kit, a check that does not know the rule)
    assert held["violations"] == [] and len(free["violations"]) == 1
    vecs = world.on_ctx.vecs(TIER)
    kit = [vecs[k] if k is not None else None for k in row["kit"]]
    # the item of the kit that counts the bar of worn haste (a belt of 51 or a pair of boots of 51: the two tie at +10, and which one the kit wears is the solver's choice): the swap that beats the kit is the one of its place
    haste_place = next(index for index, item in enumerate(kit) if item is not None and item.haste == 51 and "PRIMARY" not in item.slots)
    assert f"the swap of {grid.SLOT_INSTANCES[haste_place]} to" in free["violations"][0] and "beats the kit" in free["violations"][0]
    profile = world.on_ctx.profile(RACE, ROLE, BUFFS, EVIDENCE)
    ep = profile.eval_profile
    totals = grid.eval_buff_totals(world.on_ctx.buffsets[BUFFS].totals(entry.buffs))
    base = fm.evaluate_truthful(ep, kit, totals, setup="ranged", procs=world.on_ctx.options.procs)
    hstar = best_worn_haste(profile, world.on_ctx.pool(EVIDENCE, TIER), "ranged", world.on_ctx.buffsets[BUFFS], world.on_ctx.options)  # (the whole pool of the view, before any pruning)
    room = max(0, fm.fr(ep.haste_cap) - fm.fr(base.totals["haste"]["spell"]))
    bar = min(hstar, room)
    assert bar == 51 and base.totals["haste"]["worn_counted"] == bar  # the kit of the rule counts exactly the bar
    on_places, off_places = held["views"][0]["places"], free["views"][0]["places"]
    listed_swaps = below = 0
    for index, listed in enumerate(on_places):
        for name, delta in listed:
            trial = list(kit)
            trial[index] = vecs[name]
            swapped = fm.evaluate_truthful(ep, trial, totals, setup="ranged", procs=world.on_ctx.options.procs)
            assert swapped.totals["haste"]["worn_counted"] <= bar, (index, name)  # (no swap counts above the bar: that would be the new violation)
            assert delta <= 0.0001  # (and no listed swap beats the kit)
            listed_swaps += 1
            below += swapped.totals["haste"]["worn_counted"] < bar
    assert listed_swaps > 20 and below > 0  # (swaps that count less haste are listed: the page does not say "no close alternatives" under a belt that has many)
    waist = haste_place
    assert len(on_places[waist]) >= 1 and all(delta <= 0.0001 for _, delta in on_places[waist])
    assert [entry for entry in off_places[waist] if entry[1] <= 0.0001] == on_places[waist][: len([entry for entry in off_places[waist] if entry[1] <= 0.0001])]  # (what is left of the lists of the rule off, in the same order)


# ---- Upgrade: a path whose end is worth less than its start --------------------------------------------------------------------------------------------


def owned_of(world, which):
    vecs = world.on_ctx.vecs(TIER)
    return {vecs[key]: count for key, count in Counter(k for k in world.row(which)["kit"] if k is not None).items()}


def candidates_of(world):
    return upgrade.mode_candidates(world.on_ctx.config.items, world.on_ctx.config.levels, EVIDENCE, {"mode": "fixed", "N": TIER}, world.on_ctx.rules)


def test_upgrade_from_the_gear_that_holds_the_kit_the_rule_replaced_shows_the_loss_as_a_loss_and_ends_below_where_it_started(world):
    """The visitor owns the kit of the rule off (Ragebringer of 50, the stat girdle). Equip now is that kit: it is the best of what is owned and wears the best owned haste (50), so it is the kit it was. The program of step 1 may add the belt of 51, so its H* is
    51 and its best kit wears the belt: it is worth LESS than Equip now (a loss, -70.8032). Before this step the path ended there (``gain <= 0``) or, in a set, gave Equip now's kit as the answer; now the step is a step with a negative gain, the path goes on
    from the value it has (the next step gains 47.7, which is a gain), and the second step is the best kit of the owned items and the two it adds; the path ends below the start. (Until the catalog of 2026-12-19 the path had a third step, a gain of 2.0; none gained after the second until the rule Negative stats that grow: the owned kit wears the Bracer of the Witless, whose negative stats grow with the tier, so it is counted lower and a third addition, the Earring of Cleansing, now gains 0.5891.)"""
    profile = world.on_ctx.profile(RACE, ROLE, BUFFS, EVIDENCE)
    buffset = world.on_ctx.buffsets[BUFFS]
    owned = owned_of(world, "off")
    options = world.on_ctx.options
    candidates = candidates_of(world)
    start = upgrade.equip_now(profile, owned, SETUP, buffset, options, canonical=False)
    assert start.breakdown.F == upgrade.equip_now(profile, owned, SETUP, buffset, world.off_ctx.options, canonical=False).breakdown.F  # (what is owned is the best kit of what is owned, held or not)
    assert start.breakdown.totals["haste"]["counted"] == 50
    steps = list(upgrade.farm_steps(profile, owned, candidates, SETUP, buffset, 3, options, canonical=False, baseline=start))
    gains = [step.gain for step in steps]
    assert len(steps) == 3 and gains[0] < 0 < gains[1] and 0 < gains[2] < 1  # a loss is a negative gain, never a gain, and never dropped (the path has three steps: the loss of the belt, one gain, and the small gain of the earring that the growing negatives of the owned bracer make)
    assert steps[0].haste_assumed == 51 and all(step.haste_assumed == 51 for step in steps)
    assert steps[0].F - start.breakdown.F == gains[0]  # (the gain is the exact difference of the values)
    assert steps[1].F == upgrade.best_sets(profile, owned, candidates, 2, SETUP, buffset, options, canonical=False).F  # (the second step is the best kit of the owned items and the two it adds; the third is a greedy step after it, and a set of three that is not that path is worth a little more)
    assert steps[-1].F < start.breakdown.F  # the end is worth less than the start: 28454.3 against 28476.8
    # the link from Upgrade to the optimum the precompute shipped: with the items of the kit of the rule among the owned ones, Equip now is that kit, at the value of the row
    both = dict(owned)
    for item, count in owned_of(world, "on").items():
        both[item] = max(both.get(item, 0), count)
    assert abs(float(upgrade.equip_now(profile, both, SETUP, buffset, options, canonical=False).breakdown.F) - world.row("on")["F"]) < 1e-6
    # with the rule off the same path has no step (the owned kit is the best kit there is: no addition improves it)
    assert list(upgrade.farm_steps(profile, owned, candidates, SETUP, buffset, 3, world.off_ctx.options, canonical=False)) == []
    # the best set of one addition is the loss, not Equip now's kit (which does not meet its bar); of none that improves, with the rule off, Equip now's
    best = upgrade.best_sets(profile, owned, candidates, 1, SETUP, buffset, options, canonical=False, baseline=start)
    assert [a.item.key for a in best.acquisitions] == [steps[0].item.key] and best.gain == gains[0] < 0 and best.F == steps[0].F
    assert worn_haste(best.solution.kit) == 51
    free = upgrade.best_sets(profile, owned, candidates, 1, SETUP, buffset, world.off_ctx.options, canonical=False)
    assert free.acquisitions == () and free.gain == 0 and free.F == start.breakdown.F


@pytest.mark.parametrize("canonical", [False, True], ids=["plain", "canonical"])
def test_the_real_path_and_sets_from_the_gear_of_the_kit_the_rule_replaced_are_the_same_items_and_gains_on_both_paths(world, canonical):
    """The visitor owns the kit of the rule off. The steps are the belt of the rule at a loss (w16338, -70.8032), then one gain (w307, +47.6881; the catalog of 2026-12-19 gave the kits new earrings, bracers and a shield, so the earlier second and third steps, w34607 and w576, are gone), then the small gain of an earring (w227, +0.5891: the owned bracer's negative stats grow with the tier), and the sets of one and two additions are -70.8032 and -23.115 (gains to four decimals,
    as the service gives them). A step is shown when no kit of its program that adds nothing is worth as much as the best kit: here every kit of the owned items lacks the bar of the step, so the question has no kit and each step is shown."""
    profile = world.on_ctx.profile(RACE, ROLE, BUFFS, EVIDENCE)
    buffset = world.on_ctx.buffsets[BUFFS]
    owned, options, candidates = owned_of(world, "off"), world.on_ctx.options, candidates_of(world)
    steps = list(upgrade.farm_steps(profile, owned, candidates, SETUP, buffset, 3, options, canonical=canonical))
    assert [(step.item.key, round(float(step.gain), 4)) for step in steps] == [("w16338", -70.8032), ("w307", 47.6881), ("w227", 0.5891)]
    sets = [upgrade.best_sets(profile, owned, candidates, k, SETUP, buffset, options, canonical=canonical) for k in (1, 2)]
    assert [round(float(best.gain), 4) for best in sets] == [-70.8032, -23.115] and sets[0].acquisitions[0].item.key == "w16338" and len(sets[1].acquisitions) == 2


def test_the_service_streams_the_loss_with_its_sign_and_the_steps_that_follow(world):
    owned = [[ident(key, TIER), count] for key, count in Counter(k for k in world.row("off")["kit"] if k is not None).items()]
    document = {"mode": "farm-path", "trio": SLUG, "level": 55, "scenario": {"race": RACE, "buffs": BUFFS, "evidence": EVIDENCE, "role": ROLE, "setup": SETUP}, "owned": owned, "tier_mode": {"mode": "fixed", "N": TIER}, "steps": 3}
    parts = list(Engine(Settings(tables_root=str(REPO), catalog_path=str(CATALOG))).upgrade(document))
    steps = [part for part in parts if part["type"] == "step"]
    assert [part["index"] for part in steps] == [0, 1, 2, 3] and steps[1]["found"] is True
    assert steps[1]["gain"].startswith("-") and steps[1]["gain_value"] < 0 and steps[2]["gain_value"] > 0
    assert parts[-1]["type"] == "done" and parts[-1]["stopped"] == "limit"  # (the path has the loss of the belt, one gain and the small gain of the earring, and ends at the three steps asked for)
    assert steps[2]["value"] < steps[0]["value"]


def test_upgrade_from_gear_that_holds_a_haste_item_equip_now_wears_it(world):
    """Equip now is the best kit of the owned items under the bar of the owned items: a visitor who owns the belt of 51 and the stat belt is held to the 51."""
    profile = world.on_ctx.profile(RACE, ROLE, BUFFS, EVIDENCE)
    buffset = world.on_ctx.buffsets[BUFFS]
    owned = dict(owned_of(world, "off"))
    vecs = world.on_ctx.vecs(TIER)
    belt = next(item for item in world.kit("on") if item is not None and item.haste == 51)
    owned[belt] = 1
    held = upgrade.equip_now(profile, owned, SETUP, buffset, world.on_ctx.options, canonical=False)
    free = upgrade.equip_now(profile, owned, SETUP, buffset, world.off_ctx.options, canonical=False)
    assert held.breakdown.totals["haste"]["counted"] == 51 and held.breakdown.F <= free.breakdown.F
    assert free.breakdown.totals["haste"]["counted"] == 50 or held.breakdown.F == free.breakdown.F
    del vecs


# ---- off: a given kit is valued as it is ------------------------------------------------------------------------------------------------------------------


def test_a_given_kit_below_the_bar_is_valued_without_complaint(world):
    """The kit of the rule off wears 50 where the rule asks 51. It is valued as it is by the evaluator, by the service's value of a kit and by every_slot (its swaps), and none of them says a word about the bar."""
    request = {"trio": SLUG, "level": 55, "race": RACE, "role": ROLE, "evidence": EVIDENCE, "buffs": BUFFS, "want": "value", "kit": [None if k is None else ident(k, TIER) for k in world.row("off")["kit"]]}
    kit = world.kit("off")
    profile = world.on_ctx.profile(RACE, ROLE, BUFFS, EVIDENCE)
    totals = grid.eval_buff_totals(world.on_ctx.buffsets[BUFFS].totals(tuple(world.row("off")["buffs"])))
    value = float(fm.evaluate_truthful(profile.eval_profile, kit, totals, setup=SETUP, procs=world.on_ctx.options.procs).F)
    assert value == pytest.approx(world.row("off")["F"], rel=1e-9)  # (valued as it is, 28549.12: the value the rule-off solve gave it)
    answer = Engine(Settings(tables_root=str(REPO), catalog_path=str(CATALOG))).kit(request)
    assert "error" not in answer and answer["value"] == pytest.approx(value, rel=1e-9)
    candidates = upgrade.mode_candidates(world.on_ctx.config.items, world.on_ctx.config.levels, EVIDENCE, {"mode": "fixed", "N": TIER}, world.on_ctx.rules)
    rows = upgrade.every_slot(profile, kit, candidates, SETUP, world.on_ctx.buffsets[BUFFS], world.on_ctx.options, buffs=tuple(world.row("off")["buffs"]), limit=3)
    assert len(rows) == 22 and [row.current for row in rows] == kit and any(row.swaps for row in rows)  # (the swaps of the kit as it is are valued: the kit is the best there is without the rule, so none gains, and none is refused for the bar)
    assert all(swap.delta <= 0 for row in rows for swap in row.swaps)
    # The given kit wears Ragebringer of 50. The belt of 51 that the kit of the rule wears is a swap of the waist like any other: it is listed (the best of the waist, as it is in the call above, which asks for three; ten are asked for here), at the change of value that
    # the evaluator gives the swapped kit (the loss of 70.8032 that the first step of Upgrade shows for the same belt), with no word about the bar that the swapped kit now meets and the given kit does not.
    belt = next(item for item in world.kit("on") if item is not None and item.haste == 51)
    ten = upgrade.every_slot(profile, kit, candidates, SETUP, world.on_ctx.buffsets[BUFFS], world.on_ctx.options, buffs=tuple(world.row("off")["buffs"]), limit=10)
    waist = next(row for row in ten if row.place == "WAIST")
    listed = {swap.item.key: swap.delta for swap in waist.swaps}
    assert belt.key in listed and worn_haste(kit) == 50 and belt.haste == 51
    swapped = list(kit)
    swapped[waist.index] = belt
    assert listed[belt.key] == fm.evaluate_truthful(profile.eval_profile, swapped, totals, setup=SETUP, procs=world.on_ctx.options.procs).F - fm.evaluate_truthful(profile.eval_profile, kit, totals, setup=SETUP, procs=world.on_ctx.options.procs).F
    assert round(float(listed[belt.key]), 4) == -70.8032


SOLVERS = {"solve_scenario", "build_milp", "LevelPrograms", "solve_canonical", "solve_milp", "prune"}
SOLVER_MODULES = {"trioforge.solver.haste", "trioforge.solver.solve", "trioforge.solver.prune", "trioforge.solver.robust"}
#: the item-table writers: a function of a module that also holds code that solves (the engine's bundle), so the function is scanned and the module is not
WRITERS = {"export/browser.py": "items", "precompute/engine.py": "write_items"}


def solving(tree, where):
    """What in ``tree`` (a module, or the body of a function) builds or solves a program: ``[(line, what)]``. An import of a solver module (from or plain, ``import trioforge.solver.haste as h``), of one of the names of :data:`SOLVERS` or of the package that holds
    them (``from trioforge.solver import haste``); a name or an attribute that is one of them, called or not (``f = model.build_milp``); a string that is one (``getattr(model, "build_milp")``)."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names, module = {alias.name for alias in node.names}, node.module or ""
            if names & SOLVERS or module in SOLVER_MODULES or (module == "trioforge.solver" and names & {"haste", "solve", "prune", "robust"}):
                found.append((node.lineno, f"imports {sorted(names)} from {module}"))
        elif isinstance(node, ast.Import):
            found.extend((node.lineno, f"imports {alias.name}") for alias in node.names if alias.name in SOLVER_MODULES or alias.name == "trioforge.solver")
        elif isinstance(node, ast.Name) and node.id in SOLVERS:
            found.append((node.lineno, f"names {node.id}"))
        elif isinstance(node, ast.Attribute) and node.attr in SOLVERS:
            found.append((node.lineno, f"takes {node.attr}"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in SOLVERS:
            found.append((node.lineno, f"has the string {node.value}"))
    return [(where, line, what) for line, what in sorted(found)]


def modules_that_value_a_given_kit():
    """The files the test below names, and what is scanned in each: the whole file of a module of the first list, the function of a writer."""
    return {path: None for path in sorted((PACKAGE / "checks").glob("*.py")) + [PACKAGE / "kitvalue.py", PACKAGE / "motes.py", PACKAGE / "precompute" / "kitwhy.py"]} | {PACKAGE / path: name for path, name in WRITERS.items()}


def scanned(path, function):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    if function is not None:
        tree = next(node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == function)
    return solving(tree, f"{path.relative_to(PACKAGE).as_posix()}{'' if function is None else '::' + function}")


def test_the_modules_that_value_a_given_kit_never_solve_a_program():
    """Off, and why: ``checks/``, ``kitvalue.py``, ``motes.py``, ``precompute/kitwhy.py`` and the item-table writers (the functions ``items`` of ``export/browser.py`` and ``write_items`` of ``precompute/engine.py``) import and name nothing that builds or
    solves a model, so none of them can claim that no better kit exists. Every file the docstring names is read."""
    named = set(re.findall(r"``([^`]+)``", test_the_modules_that_value_a_given_kit_never_solve_a_program.__doc__))
    assert {"checks/", "kitvalue.py", "motes.py", "precompute/kitwhy.py", "export/browser.py", "precompute/engine.py"} <= named
    read = {path.relative_to(PACKAGE).as_posix() for path in modules_that_value_a_given_kit()}
    assert all(any(file == name or file.startswith(name) for file in read) for name in named if name.endswith((".py", "/"))), (named, read)  # (every file or folder the docstring names is scanned)
    assert len([path for path in modules_that_value_a_given_kit() if path.parent == PACKAGE / "checks"]) >= 5
    offenders = [row for path, function in modules_that_value_a_given_kit().items() for row in scanned(path, function)]
    assert offenders == []


SNEAKY_MODULES = [
    ("import trioforge.solver.haste as haste\n", "imports trioforge.solver.haste"),
    ("import trioforge.solver.solve\n", "imports trioforge.solver.solve"),
    ("from trioforge.solver import haste\n", "imports ['haste'] from trioforge.solver"),
    ("from trioforge.solver.haste import solve_scenario\n", "imports ['solve_scenario'] from trioforge.solver.haste"),
    ("from trioforge.solver.model import eval_buff_totals as e, build_milp as b\n", "imports ['build_milp', 'eval_buff_totals'] from trioforge.solver.model"),
    ("import trioforge.solver.model as m\nrun = m.build_milp\n", "takes build_milp"),
    ("from trioforge.solver import model\nrun = getattr(model, 'solve_canonical')\n", "has the string solve_canonical"),
]


@pytest.mark.parametrize("source, what", SNEAKY_MODULES, ids=["import as", "plain import", "package import", "from import", "alias import", "value", "string"])
def test_the_scan_of_the_modules_that_value_a_given_kit_sees_every_way_in(source, what):
    assert [found for _, _, found in solving(ast.parse(source), "x.py")] == [what]
    assert solving(ast.parse("from trioforge.solver.model import eval_buff_totals\nimport json\nimport trioforge.solver.model\n"), "x.py") == []  # (what the modules do import)
