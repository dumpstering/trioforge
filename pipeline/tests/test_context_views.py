"""The views of a context: the eight buff sets a request can name, and the profile, pool and pruned pool of a view with a deity, a count of reincarnations, the weights of a request and the backstab requirement.

``Context`` is the one place the precompute reads the tables, the buff sets and the item vectors of a trio from. Until now it made the buff sets ``own`` and ``group`` and the profile of the default view alone; a
kit asked for on request needs the other six buff sets (the Enchanter's haste, the raid, and the twin of each that keeps the haste of the spells), the deity's items, the profile of a player who has
reincarnated, the weights of a request and the backstab requirement, and :meth:`Context.view` puts them together as the precompute puts the default view together. Everything is solved here on the invented catalog of the site fixture.
"""

from __future__ import annotations

import dataclasses

import frozen
import pytest
from invented_catalog import inputs, write

from trioforge.model import buffs as buffs_module
from trioforge.model.profile import make_profile, with_weights
from trioforge.precompute import grid
from trioforge.solver.model import NoPiercerError, build_milp
from trioforge.solver.prune import prune

PMB = ("PAL", "MNK", "BER")
WMR = ("WAR", "MNK", "ROG")


@pytest.fixture(scope="module")
def catalog_file(tmp_path_factory):
    return write(tmp_path_factory.mktemp("catalog"))


@pytest.fixture(scope="module")
def config(catalog_file):
    return inputs(PMB, catalog_file)[0]


@pytest.fixture(scope="module")
def ctx(config):
    return grid.Context(config, buff_sets=grid.ALL_BUFFS)


@pytest.fixture(scope="module")
def rogue_ctx(catalog_file):
    return grid.Context(inputs(WMR, catalog_file)[0])


# ---- the buff sets ----------------------------------------------------------------------------------------------------------


def test_a_context_makes_the_two_buff_sets_of_the_precompute_unless_it_is_told_more(config):
    assert tuple(grid.Context(config).buffsets) == grid.BUFFS == ("own", "group")


def test_all_eight_buff_sets_are_the_four_and_their_twins_that_keep_the_haste_of_the_spells(ctx, config):
    assert tuple(ctx.buffsets) == grid.ALL_BUFFS == ("own", "group", "group+enchanter", "raid", "own+haste", "group+haste", "group+enchanter+haste", "raid+haste")
    assert grid.ALL_BUFFS == buffs_module.ALL_BUFF_SETS and buffs_module.HASTE_SUFFIX == "+haste"
    plain = buffs_module.buffsets(PMB, config.level, config.spells, ctx.rules, buffs_module.BUFF_SETS)
    twins = buffs_module.buffsets(PMB, config.level, config.spells, ctx.rules, buffs_module.BUFF_SETS, spell_haste=True)
    for key in buffs_module.BUFF_SETS:
        assert ctx.buffsets[key] == plain[key] and ctx.buffsets[f"{key}+haste"] == twins[key]


def test_a_twin_keeps_a_haste_spell_where_the_set_it_is_the_twin_of_has_none(ctx):
    def best_haste(buffset):
        return max((buff.haste for buff in (*buffset.always_on, *buffset.optional)), default=0)

    if buffs_module.assumes_spell_haste(ctx.rules):  # (the rule haste.assume_spell: while it is false the plain sets have no spell haste)
        pytest.skip("the rules assume the haste of the spells: the twins are the sets themselves")
    assert best_haste(ctx.buffsets["group"]) == 0
    assert best_haste(ctx.buffsets["group+haste"]) > 0


@pytest.mark.parametrize("key", ["party", "own+haste+haste", "+haste", "", "OWN"])
def test_a_buff_set_that_is_not_one_of_the_eight_is_refused(config, key):
    with pytest.raises(ValueError, match="buff set"):
        grid.Context(config, buff_sets=(key,))


# ---- the pool of a view -----------------------------------------------------------------------------------------------------


def test_the_pool_of_a_view_with_a_deity_has_the_items_locked_to_that_deity_and_no_other_lock(ctx, config):
    locked = {item["key"]: item["deity"] for item in config.items if item["deity"]}
    assert any("The Tribunal" in deity for deity in locked.values())
    plain = ctx.pool("wiki", 4)
    assert not {item.key for item in plain} & set(locked)
    asked = ctx.pool("wiki", 4, deity="The Tribunal")
    assert [item.key for item in asked] == sorted([*(item.key for item in plain), *(key for key, deity in locked.items() if "The Tribunal" in deity and config.levels[key] in ("strict", "wiki"))])
    assert {item.key for item in asked} - {item.key for item in plain} == {key for key, deity in locked.items() if "The Tribunal" in deity}
    assert ctx.pool("wiki", 4, deity="A god nobody follows") == plain
    assert ctx.pool("strict", 4, deity="The Tribunal") == [item for item in asked if config.levels[item.key] == "strict"]
    assert all(item.tier == 4 for item in asked)


# ---- a view -----------------------------------------------------------------------------------------------------------------


def test_a_view_is_the_profile_the_pool_and_the_pruned_pool_the_precompute_makes_for_it(ctx, config):
    view = ctx.view("OGR", "tank", "own", "wiki", 4, "dw")
    assert view.profile == ctx.profile("OGR", "tank", "own", "wiki")
    assert view.buffset is ctx.buffsets["own"] and view.options is ctx.options
    assert view.pool == ctx.pool("wiki", 4)
    assert view.pruned == prune(view.pool, view.profile, 4, "dw", view.buffset, ctx.options)
    assert 0 < len(view.pruned) < len(view.pool)


def test_a_view_has_the_deity_the_reincarnations_and_the_weights_of_the_request(ctx):
    view = ctx.view("TRL", "tank", "group+haste", "wiki", 4, "1h-shield", deity="The Tribunal", reincarnations=5, multipliers={"AC": 2}, custom={"HP": 3}, regen_T=10)
    reference = make_profile(
        "TRL", PMB, 50, "tank", ctx.buffsets["group+haste"], None, ctx.tables, evidence="wiki", deity="The Tribunal", items=ctx.pool("wiki", 0), reincarnations=5
    )
    assert view.profile == with_weights(reference, {"AC": 2}, {"HP": 3}, 10)
    assert view.profile.deity == "The Tribunal" and view.profile.reincarnations == 5 and view.profile.weights["HP"] != reference.weights["HP"]
    assert view.pool == ctx.pool("wiki", 4, deity="The Tribunal")
    assert view.buffset is ctx.buffsets["group+haste"]


def test_a_view_of_a_setup_the_role_does_not_play_is_refused(ctx):
    with pytest.raises(ValueError, match="setup"):
        ctx.view("OGR", "tank", "own", "wiki", 4, "stick")
    with pytest.raises(ValueError, match="setup"):
        ctx.view("OGR", "melee", "own", "wiki", 4, "1h-shield")


def test_a_view_profile_with_no_setup_is_the_profile_of_the_race_in_the_role_and_is_not_held_to_the_roles_setups(ctx):
    """The value of a kit that is given (the browser's ``valueOfKit``) reads the weapon setup from the kit's hands, so the profile it is valued under has no setup of its own to check."""
    assert ctx.view_profile("OGR", "tank", "group", "wiki", None) == ctx.view_profile("OGR", "tank", "group", "wiki", "dw")
    assert ctx.view_profile("OGR", "melee", "own", "strict", None, deity="The Tribunal", reincarnations=7).reincarnations == 7
    with pytest.raises(ValueError, match="role"):
        ctx.view_profile("OGR", "caster", "own", "wiki", None)  # (the role is still one the trio is offered)


def test_a_context_says_whether_the_pool_of_an_evidence_level_offers_a_bow_to_a_race(ctx, catalog_file):
    """The page's test of the marker of the Bow setup: some role plays the bow at the evidence level (a class of the trio shoots, and the pool has a bow the race can use)."""
    assert ctx.offers_bow("OGR", "wiki") is True and ctx.offers_bow("OGR", "strict") is True
    assert grid.Context(inputs(("BRD", "NEC", "BER"), catalog_file)[0]).offers_bow("HUM", "wiki") is False  # (no class of this trio shoots)
    assert all(("ranged" in ctx.view_profile("OGR", role, "own", "wiki", None).setups) == ctx.offers_bow("OGR", "wiki") for role in ("tank", "melee"))


def test_weights_the_rules_do_not_have_and_a_buff_set_the_context_lacks_are_refused(ctx, config):
    with pytest.raises(ValueError, match="slider group"):
        ctx.view("OGR", "tank", "own", "wiki", 4, "dw", multipliers={"NOPE": 2})
    with pytest.raises(ValueError, match="buff set"):
        grid.Context(config).view("OGR", "tank", "own+haste", "wiki", 4, "dw")


# ---- the backstab requirement -----------------------------------------------------------------------------------------------


def test_a_view_with_no_requirement_has_the_options_of_the_context_and_one_with_it_has_them_with_the_requirement(rogue_ctx):
    free = rogue_ctx.view("HUM", "melee", "own", "wiki", 4, "dw")
    assert free.options is rogue_ctx.options and free.options.backstab is None
    for mode in ("any", "main"):
        view = rogue_ctx.view("HUM", "melee", "own", "wiki", 4, "dw", backstab=mode)
        assert view.options == dataclasses.replace(rogue_ctx.options, backstab=mode)
        assert view.pruned == prune(view.pool, view.profile, 4, "dw", view.buffset, view.options)


def test_the_pruning_of_a_view_keeps_a_piercer_the_requirement_needs(rogue_ctx):
    piercers = {item.key for item in rogue_ctx.pool("wiki", 4) if item.weapon is not None and item.weapon.skill in ("Piercing", "1H Piercing") and "ROG" in item.classes}
    assert piercers
    view = rogue_ctx.view("HUM", "melee", "own", "wiki", 4, "dw", backstab="main")
    assert piercers & {item.key for item in view.pruned}


def test_a_pool_with_no_piercer_that_can_stand_where_the_requirement_counts_one_has_no_model(rogue_ctx):
    """The two-hander setup has no off hand and a main hand for two-handers only: nothing pierces there, and the builder says so (a clean refusal, as a pool with no bow is for the bow setup)."""
    view = rogue_ctx.view("HUM", "melee", "own", "wiki", 4, "2h", backstab="main")
    with pytest.raises(NoPiercerError, match="no piercing weapon"):
        build_milp(view.profile, view.pruned, "2h", view.buffset, dataclasses.replace(view.options, haste_assumed=0))
    assert isinstance(NoPiercerError("x"), ValueError)


def test_a_requirement_that_is_not_a_word_of_the_builder_is_refused(rogue_ctx):
    with pytest.raises(ValueError, match="backstab"):
        rogue_ctx.view("HUM", "melee", "own", "wiki", 4, "dw", backstab="off")


# ---- what is read once and shared -------------------------------------------------------------------------------------------


def test_the_catalog_and_the_tables_that_are_given_are_not_read_again(catalog_file, config, monkeypatch):
    """A process that serves many trios reads the catalog and the client tables once: ``load_inputs`` takes them as they are, and gives the same inputs as when it reads them."""
    from trioforge.data.jsonio import load_strict
    from trioforge.model import tables as tables_module

    document, tables = load_strict(catalog_file), tables_module.load(frozen.ROOT)  # (the config of the fixture is made from the frozen world's tables)
    read = []
    real = grid.load_strict
    monkeypatch.setattr(grid, "load_strict", lambda path, *a, **k: (read.append(str(path)), real(path, *a, **k))[1])
    monkeypatch.setattr(tables_module, "load", lambda *a, **k: pytest.fail("the tables were read again"))
    again, meta = grid.load_inputs(PMB, catalog_path=catalog_file, canonical=False, document=document, tables=tables, tables_root=frozen.ROOT)
    assert again == config and meta.data_release == "data-2026-10-14"
    assert not any(name.endswith("catalog.json") for name in read), read
    assert grid.Context(again, tables=tables).tables is tables


def test_a_document_that_is_not_a_catalog_is_refused_as_a_file_that_is_not_one_is(catalog_file):
    with pytest.raises(ValueError, match="not a catalog"):
        grid.load_inputs(PMB, catalog_path=catalog_file, document={"items": []})
