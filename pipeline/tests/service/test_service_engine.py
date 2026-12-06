"""The best kit on request, as a pure function: ``engine.best_kit(request) -> answer``.

The answer is held to everything the repository already knows about the best kit of a view:

* **the parity fixtures of the browser's engine**: every case of ``fixtures/site/best-kit.json`` (sliders, custom weights, regen windows, the eight buff keys, a deity, with and without the weights), and the instances
  of ``fixtures/backstab`` and ``fixtures/reincarnation`` (a solve of an invented instance: the profile, the pool, the buff set and the options go to the function that solves a view);
* **the rows a precompute published**: the exact value of the answer is the value of the row, to the two decimals the shard keeps (the kit may differ among kits of equal value: the published rows have the tie stage, the answer has not);
* **the refusals**: an unknown trio, a role the trio is not offered, no piercer where the requirement counts one, a release that is not the one expected, a budget that is gone before the solve is.

Everything is solved on the invented catalog of the site fixture.
"""

from __future__ import annotations

import dataclasses
import json

import pytest
from service_helpers import (
    BACKSTAB,
    REINCARNATION,
    backstab_instance,
    best_kit_cases,
    exact,
    read,
    reincarnation_instance,
    request_of,
    solved_rows,
)

from trioforge.model import formulas as fm
from trioforge.model.items import SLOT_INSTANCES
from trioforge.service import engine as engine_module
from trioforge.service import schema
from trioforge.service.engine import Engine, solve_view
from trioforge.service.schema import RequestError

CASES = best_kit_cases()
BASE = {"trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4, "evidence": "wiki", "buffs": "own"}
ROGUE = {**BASE, "trio": "war-mnk-rog", "role": "melee", "race": "HUM", "setup": "dw"}


def fields_of(answer):
    return {"F": answer["F"], "value": answer["value"], "kit": answer["kit"], "buffs": answer["buffs"], "hasteAssumed": answer["haste_assumed"]}


def refusal(engine, document):
    with pytest.raises(RequestError) as caught:
        engine.best_kit(document)
    return caught.value


# ---- the parity fixtures of the browser's engine --------------------------------------------------------------------------


def test_the_fixture_has_the_views_it_promises():
    assert len(CASES) >= 19 and sum("weights" in case for case in CASES) >= 12
    assert {case["scenario"]["buffs"] for case in CASES} == {"own", "group", "group+enchanter", "raid", "own+haste", "group+enchanter+haste", "raid+haste"}
    assert any(case["scenario"].get("deity") for case in CASES)


@pytest.mark.parametrize("case", CASES, ids=[case["name"][:70] for case in CASES])
def test_the_best_kit_of_a_view_is_the_one_the_fixture_has(engine, case):
    answer = engine.best_kit(request_of(case))
    assert (answer["status"], answer["proven"], answer["label"], answer["source"]) == ("optimal", True, None, "solved")
    assert fields_of(answer) == {"F": case["F"], "value": case["value"], "kit": case["kit"], "buffs": case["buffs"], "hasteAssumed": case["hasteAssumed"]}
    assert len(answer["kit"]) == len(SLOT_INSTANCES) and answer["setup"] == case["scenario"]["setup"]
    assert all(ident.endswith(f"@{case['tier']}") for ident in answer["kit"] if ident is not None)
    assert answer["stats"] is None and answer["elapsed_ms"] >= 0


@pytest.mark.parametrize("case", [case for case in CASES if "weights" in case], ids=lambda case: case["name"][:70])
def test_the_same_view_at_the_roles_own_weights_is_the_own_answer_of_the_fixture_and_the_weights_move_it(engine, case):
    own = engine.best_kit(request_of(case, own=True))
    assert fields_of(own) == {"F": case["own"]["F"], "value": case["own"]["value"], "kit": case["own"]["kit"], "buffs": case["own"]["buffs"], "hasteAssumed": case["own"]["hasteAssumed"]}
    asked = engine.best_kit(request_of(case))
    assert asked["F"] != own["F"] and asked["key"] != own["key"]


def test_the_total_of_an_answer_is_what_the_shards_hold_for_the_kit(engine):
    answer = engine.best_kit(BASE)
    assert list(answer["totals"]) == ["ac", "hp", "mana", "end", "haste", "atk", "fire", "cold", "magic", "poison", "disease", "hpreg", "manareg", "endreg"]
    assert all(type(number) is int for number in answer["totals"].values()) and answer["totals"]["haste"] == answer["haste_assumed"]


# ---- the published rows ---------------------------------------------------------------------------------------------------


def test_the_exact_value_of_the_answer_is_the_value_of_a_published_row(engine):
    """Every row of the four shards of the run (112 of them, at least twenty were asked for): every race, role, tier, setup, buff set and evidence level they have, each solved without the tie stage."""
    rows = solved_rows()
    assert len(rows) >= 100
    assert {document["evidence"] for document, _ in rows} == {"strict", "wiki"} and {document["buffs"] for document, _ in rows} == {"own", "group"}
    assert len({(document["race"], document["role"], document["tier"], document["setup"]) for document, _ in rows}) >= 20
    for document, row in rows:
        answer = engine.best_kit(document)
        assert answer["status"] == "optimal" and answer["versions"]["data_release"] == row["data_release"], document
        assert round(float(exact(answer["F"])), 2) == row["F"], (document, answer["F"], row["F"])
        assert len(answer["kit"]) == len(row["kit"]) == len(SLOT_INSTANCES)


# ---- the instances of the parity files ------------------------------------------------------------------------------------

STAB_CASES = read(BACKSTAB)["cases"]
REINCARNATION_CASES = read(REINCARNATION)["cases"]


def test_the_parity_files_have_the_cases_they_promise():
    assert len(STAB_CASES) == 40 and sum("refused" in case for case in STAB_CASES) == 5
    assert len(REINCARNATION_CASES) == 18 and {case["reincarnations"] for case in REINCARNATION_CASES} == {1, 3, 16}


@pytest.mark.parametrize("case", [case for case in STAB_CASES if "refused" not in case], ids=lambda case: case["id"])
def test_a_kit_that_must_hold_a_piercer_is_the_one_the_parity_file_has(case):
    outcome = solve_view(**backstab_instance(case), budget_ms=60_000)
    assert outcome.status == "optimal" and outcome.proven and outcome.label is None
    assert outcome.F == exact(case["F"]), "the exact value of the best kit that meets the requirement, by the brute force of the fixture"
    assert outcome.F <= exact(case["free_F"])
    assert [None if item is None else [item.key, item.tier] for item in outcome.kit] == case["kit"] and sorted(outcome.buffs) == case["buffs"]


@pytest.mark.parametrize("case", [case for case in STAB_CASES if "refused" in case], ids=lambda case: case["id"])
def test_a_pool_with_no_piercer_where_the_requirement_counts_one_is_a_clean_refusal(case):
    with pytest.raises(RequestError) as caught:
        solve_view(**backstab_instance(case), budget_ms=60_000)
    assert (caught.value.code, caught.value.status) == ("no-piercer", 422)


@pytest.mark.parametrize("entry", REINCARNATION_CASES, ids=lambda entry: f"{entry['case']}+{entry['shift']}x{entry['reincarnations']}")
def test_a_kit_for_a_player_who_has_reincarnated_is_the_one_the_parity_file_has(entry):
    outcome = solve_view(**reincarnation_instance(entry), budget_ms=60_000)
    assert outcome.status == "optimal" and outcome.proven
    assert outcome.F == exact(entry["F"]) and outcome.haste_assumed == entry["haste_assumed"] and sorted(outcome.buffs) == entry["buffs"]
    assert [None if item is None else [item.key, item.tier] for item in outcome.kit] == entry["kit"]


# ---- reincarnations and the backstab weapon through a request -------------------------------------------------------------


def test_a_player_who_has_not_reincarnated_has_no_stats_line_and_one_who_has_has_the_cap_and_the_totals(engine):
    assert engine.best_kit(BASE)["stats"] is None
    stats = engine.best_kit({**BASE, "reincarnations": 16})["stats"]
    assert stats["cap"] == 670 and len(stats["totals"]) == len(stats["counted"]) == len(fm.ATTRIBUTES)
    assert all(counted == total for total, counted in zip(stats["totals"], stats["counted"], strict=True)), "nothing of this kit is past the cap"


def test_the_stats_line_counts_what_is_past_the_cap_as_the_game_does():
    """An instance whose attributes are past the raised cap (the parity file's: 600 more naked stats, 16 reincarnations)."""
    entry = next(entry for entry in REINCARNATION_CASES if (entry["case"], entry["shift"], entry["reincarnations"]) == ("brute-000", 600, 16))
    outcome = solve_view(**reincarnation_instance(entry), budget_ms=60_000)
    stats = engine_module.stats_of(outcome.breakdown, 16)
    assert stats["cap"] == 670 and any(total > stats["cap"] for total in stats["totals"])
    assert stats["counted"] == [fm.effective_stat(total, 16) for total in stats["totals"]]
    assert all(counted < total for total, counted in zip(stats["totals"], stats["counted"], strict=True) if total > stats["cap"])


def test_a_kit_that_must_hold_a_piercer_holds_one_and_costs_no_more_than_the_free_kit(engine):
    free = engine.best_kit(ROGUE)
    piercer = "w80923"  # (the invented 1H piercer: a Rogue can use it)
    places = {"any": [i for i, name in enumerate(SLOT_INSTANCES) if name in ("PRIMARY", "SECONDARY", "ANY")], "main": [SLOT_INSTANCES.index("PRIMARY")]}
    for mode in ("any", "main"):
        answer = engine.best_kit({**ROGUE, "backstab": mode})
        assert answer["status"] == "optimal"
        assert any((answer["kit"][place] or "").startswith(piercer) for place in places[mode]), (mode, answer["kit"])
        assert exact(answer["F"]) <= exact(free["F"]) and answer["key"] != free["key"]


# ---- refusals -------------------------------------------------------------------------------------------------------------


def test_no_piercer_that_fits_is_a_clean_refusal_and_not_a_traceback(engine):
    error = refusal(engine, {**ROGUE, "setup": "2h", "backstab": "main"})
    assert (error.code, error.status) == ("no-piercer", 422) and "Traceback" not in error.message


@pytest.mark.parametrize(
    ("document", "code"),
    [
        ({**BASE, "trio": "pal-pal-ber"}, "unknown-trio"),
        ({**BASE, "trio": "abc-def-ghi"}, "unknown-trio"),
        ({**BASE, "trio": "mnk-pal-ber"}, "unknown-trio"),  # (the page's slug is in class order)
        ({**BASE, "level": 49}, "unknown-level"),
        ({**BASE, "race": "XXX"}, "bad-race"),
        ({**BASE, "role": "caster"}, "bad-role"),
        ({**BASE, "role": "ranged", "setup": "ranged"}, "bad-role"),
        ({**BASE, "setup": "stick"}, "bad-setup"),
        ({**BASE, "role": "melee", "setup": "1h-shield"}, "bad-setup"),
        ({**BASE, "expect_release": "data-2020-01-01"}, "release-changed"),
        ({**BASE, "tier": 11}, "bad-tier"),
    ],
)
def test_what_the_data_does_not_have_is_refused_with_its_code(engine, document, code):
    error = refusal(engine, document)
    assert error.code == code and error.status == schema.STATUS[code]


def test_an_unknown_trio_is_a_404_and_a_release_that_changed_a_409(engine):
    assert refusal(engine, {**BASE, "trio": "abc-def-ghi"}).status == 404
    assert refusal(engine, {**BASE, "expect_release": "data-2020-01-01"}).status == 409
    release = engine.versions()["data_release"]
    assert engine.best_kit({**BASE, "expect_release": release})["versions"]["data_release"] == release


# ---- the budget -----------------------------------------------------------------------------------------------------------


def test_a_budget_that_is_gone_before_the_solve_is_gives_a_clean_answer_and_not_an_exception(engine):
    for budget in (1, 5):
        answer = engine.best_kit({**BASE, "tier": 0, "setup": "1h-shield", "budget_ms": budget})
        assert answer["status"] in ("time_limit", "optimal")
        if answer["status"] == "time_limit":
            assert answer["proven"] is False and answer["label"] in ("best found, not proven optimal", "not found in time")
            assert (answer["kit"] is None) == (answer["F"] is None) == (answer["label"] == "not found in time")
        else:
            assert answer["proven"] is True and answer["label"] is None and answer["F"] is not None
        assert answer["key"] == engine.best_kit({**BASE, "tier": 0, "setup": "1h-shield"})["key"], "the budget is not part of what the kit is"


@pytest.mark.parametrize(
    ("status", "kit", "proven", "label"),
    [
        ("optimal", True, True, None),
        ("time_limit", True, False, "best found, not proven optimal"),
        ("time_limit", False, False, "not found in time"),
        ("infeasible", False, True, None),
    ],
)
def test_the_words_of_an_answer_follow_the_status_of_the_solver_as_the_browsers_do(status, kit, proven, label):
    assert engine_module.words_of(status, kit) == (proven, label)


def test_a_time_limit_with_a_kit_found_comes_back_with_the_kit_not_proven(engine, monkeypatch):
    """The solver's own limit: a solve that is stopped has the incumbent it had, and its exact value, and says that it is not proven."""
    from trioforge.solver import solve as solver_solve

    real = solver_solve.solve

    def stopped(milp, time_limit=None, highs_options=None, *, cutoff=None):
        found = real(milp, highs_options=highs_options, cutoff=cutoff)
        return dataclasses.replace(found, status="time_limit") if found.kit is not None else found

    monkeypatch.setattr(solver_solve, "solve", stopped)
    answer = engine.best_kit({**BASE, "tier": 4})
    assert (answer["status"], answer["proven"], answer["label"]) == ("time_limit", False, "best found, not proven optimal")
    assert answer["F"] is not None and answer["kit"] is not None and exact(answer["F"]) > 0


def test_the_answer_of_a_hard_deadline_is_the_clean_answer_of_a_kit_not_found_in_time(engine):
    answer = engine.timeout_answer(BASE, elapsed_ms=65_000)
    assert (answer["status"], answer["proven"], answer["label"], answer["F"], answer["kit"], answer["totals"], answer["haste_assumed"]) == ("time_limit", False, "not found in time", None, None, None, None)
    assert answer["key"] == engine.key_for(BASE) and answer["elapsed_ms"] == 65_000 and answer["versions"] == engine.versions()


# ---- the key and the bytes ------------------------------------------------------------------------------------------------


def test_the_same_request_twice_is_the_same_key_and_the_same_answer_bytes_but_for_the_time_it_took(engine):
    document = {**BASE, "weights": {"multipliers": {"AC": 2}, "custom": {"ATK": 3}}}
    first, second = engine.best_kit(document), engine.best_kit(json.loads(json.dumps(document)))
    assert first["key"] == second["key"] == engine.key_for(document)
    for answer in (first, second):
        assert isinstance(answer["elapsed_ms"], int)
    a, b = ({**answer, "elapsed_ms": 0} for answer in (first, second))
    assert schema.encode(a) == schema.encode(b)


def test_the_key_is_the_key_of_the_view_and_of_nothing_else(engine):
    key = engine.key_for(BASE)
    assert key.startswith("k1:") and len(key) == 3 + 64
    same = [
        {**BASE, "budget_ms": 1000}, {**BASE, "expect_release": engine.versions()["data_release"]}, {**BASE, "weights": {}}, {**BASE, "weights": {"multipliers": {"AC": 1}}},
        {**BASE, "weights": {"regenT": None, "custom": {}}}, {**BASE, "reincarnations": 0}, {**BASE, "backstab": None, "deity": None},
    ]
    assert {engine.key_for(document) for document in same} == {key}
    other = [
        {**BASE, "race": "IKS"}, {**BASE, "role": "melee", "setup": "2h"}, {**BASE, "setup": "2h"}, {**BASE, "tier": 0}, {**BASE, "evidence": "strict"}, {**BASE, "buffs": "group"},
        {**BASE, "buffs": "own+haste"}, {**BASE, "reincarnations": 1}, {**BASE, "deity": "The Tribunal"}, {**BASE, "weights": {"multipliers": {"AC": 2}}}, {**BASE, "weights": {"custom": {"AC": 0}}},
        {**BASE, "weights": {"regenT": 5}}, {**ROGUE, "backstab": "any"}, {**ROGUE, "backstab": "main"}, {**ROGUE},
    ]
    keys = [engine.key_for(document) for document in other]
    assert key not in keys and len(set(keys)) == len(keys)
    assert engine.key_for({**BASE, "weights": {"multipliers": {"SV": 0.5, "AC": 2}}}) == engine.key_for({**BASE, "weights": {"multipliers": {"AC": 2, "SV": 0.5, "MANA": 1}}})


def test_the_key_is_made_from_the_text_the_browser_makes_for_the_weights(engine):
    request = schema.parse_request({**BASE, "weights": {"multipliers": {"SV": 2, "AC": 0.5}, "custom": {"HP": 3}, "regenT": 10}})
    document = schema.key_document(request, engine.versions())
    assert document["weights"] == '[[["AC",0.5],["SV",2]],[["HP",3]],10]'  # (what weightsKey of engine/bestkit.js makes, see test_service_weights_key.py)
    assert engine.key_for(request) == schema.store_key(request, engine.versions())
    assert schema.key_document(schema.parse_request(BASE), engine.versions())["weights"] is None


# ---- the versions and the hash of the engine ------------------------------------------------------------------------------


def test_the_versions_are_the_data_the_rules_the_code_and_the_solver(engine):
    versions = engine.versions()
    assert set(versions) == {"data_release", "rules_version", "engine_hash", "highs"}
    assert versions["data_release"] == "data-2026-10-14" and versions["rules_version"] == "2026-11-19"
    assert len(versions["engine_hash"]) == 64 and versions["engine_hash"] == engine_module.compute_engine_hash(engine.settings.tables_root)  # (the hash covers the tables of the root the engine reads)
    assert versions["highs"].count(".") == 2


def test_the_hash_of_the_engine_covers_the_code_of_the_chunks_the_upgrade_the_motes_and_the_service():
    names = {path.name for path in engine_module.hashed_files()}
    assert {"grid.py", "solve.py", "model.py", "profile.py", "upgrade.py", "motes.py", "schema.py", "engine.py", "app.py", "pool.py"} <= names


def test_a_change_of_a_solver_option_changes_the_hash_of_the_engine_and_the_key(settings, monkeypatch):
    from trioforge.solver import _highs

    before = Engine(settings)
    key, versions = before.key_for(BASE), before.versions()
    monkeypatch.setitem(_highs.OPTIONS, "mip_abs_gap", _highs.OPTIONS["mip_abs_gap"] * 2)
    after = Engine(settings)
    assert after.versions()["engine_hash"] != versions["engine_hash"] and after.key_for(BASE) != key
    assert {name: value for name, value in after.versions().items() if name != "engine_hash"} == {name: value for name, value in versions.items() if name != "engine_hash"}
    monkeypatch.undo()
    assert Engine(settings).key_for(BASE) == key and Engine(settings).versions() == versions


def test_a_change_of_a_hashed_file_changes_the_hash(monkeypatch):
    from pathlib import Path

    before = engine_module.compute_engine_hash()
    real = Path.read_bytes
    service = {path for path in engine_module.hashed_files() if path.name == "schema.py"}.pop()
    monkeypatch.setattr(Path, "read_bytes", lambda path: real(path) + b"# changed\n" if path == service else real(path))
    assert engine_module.compute_engine_hash() != before
    monkeypatch.undo()
    assert engine_module.compute_engine_hash() == before


# ---- the trios in memory --------------------------------------------------------------------------------------------------


def test_trios_are_loaded_on_demand_and_the_least_recently_used_goes_out_above_the_limit(settings, monkeypatch):
    from trioforge.model import tables as tables_module
    from trioforge.precompute import grid

    read_catalog, read_tables = [], []
    real_load = grid.load_strict
    monkeypatch.setattr(grid, "load_strict", lambda path, *a, **k: (read_catalog.append(str(path)) if str(path).endswith("catalog.json") else None, real_load(path, *a, **k))[1])
    real_tables = tables_module.load
    monkeypatch.setattr(tables_module, "load", lambda *a, **k: (read_tables.append(1), real_tables(*a, **k))[1])
    small = Engine(dataclasses.replace(settings, max_trios=2))
    assert small.loaded_trios() == []
    views = [BASE, ROGUE, BASE, {**BASE, "trio": "clr-shd-shm", "role": "tank", "setup": "1h-shield"}]
    seen = []
    for document in views:
        small.best_kit({**document, "tier": 0, "budget_ms": 1})
        seen.append(small.loaded_trios())
    assert seen[0] == ["pal-mnk-ber"] and seen[1] == ["pal-mnk-ber", "war-mnk-rog"]
    assert seen[2] == ["war-mnk-rog", "pal-mnk-ber"], "the trio asked for again is the most recently used"
    assert seen[3] == ["pal-mnk-ber", "clr-shd-shm"], "the least recently used trio is dropped above the limit"
    assert len(read_catalog) == 1 and len(read_tables) == 1, "the catalog and the client tables are read once and shared by the trios"


# ---- a refusal is told by where it is raised -----------------------------------------------------------------------------


def test_weights_that_the_rules_refuse_but_the_schema_let_through_are_the_refusal_bad_weights(engine, monkeypatch):
    """Whatever ``with_weights`` refuses (the schema holds the limits of the protocol, the rules may have more) is the visitor's weights, a 400, and not a fault of the service."""
    from trioforge.precompute import grid

    def refuses(*args, **kwargs):
        raise ValueError("the rules do not take these weights: a slider group the schema knew")

    monkeypatch.setattr(grid, "with_weights", refuses)
    error = refusal(engine, {**BASE, "weights": {"multipliers": {"AC": 2}}})
    assert (error.code, error.status, error.field) == ("bad-weights", 400, "weights")
    assert "slider group" not in error.message, "the message is the fixed sentence"


# ---- the widened rule: a ValueError of the view is a refusal ----------------------------------------------------------------------


def test_any_value_error_while_the_view_of_a_request_is_built_is_a_refusal_with_a_stable_400_code_and_never_a_500(engine, monkeypatch):
    from trioforge.precompute import grid

    def breaks(*args, **kwargs):
        raise ValueError("an unknown deity, a weight, a setup, a role: words that the visitor's choices share")

    for name in ("prune", "make_profile"):
        real = getattr(grid, name)
        monkeypatch.setattr(grid, name, breaks)
        error = refusal(engine, BASE)
        assert (error.code, error.status) == ("bad-view", 400) and "unknown deity" not in error.message, name
        monkeypatch.setattr(grid, name, real)
    monkeypatch.setattr(grid, "prune", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("a fault is not a refusal")))
    with pytest.raises(RuntimeError):
        engine.best_kit(BASE)


def test_the_choices_that_can_be_told_apart_by_where_they_are_raised_keep_their_own_codes(engine):
    assert refusal(engine, {**BASE, "role": "caster"}).code == "bad-role"
    assert refusal(engine, {**BASE, "setup": "stick"}).code == "bad-setup"
    assert refusal(engine, {**ROGUE, "role": "ranged", "setup": "ranged"}).code == "bad-role", "a role the pool of the trio does not offer (no bow it can shoot) is a role"


def test_the_widened_rule_holds_for_the_upgrade_answers_too(engine, monkeypatch):
    from trioforge.precompute import grid

    def breaks(*args, **kwargs):
        raise ValueError("whatever")

    monkeypatch.setattr(grid, "make_profile", breaks)
    request = {"mode": "farm-path", "trio": "pal-mnk-ber", "level": 50, "scenario": {"race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki", "setup": "dw"}, "owned": [], "tier_mode": {"mode": "ready4"}, "steps": 1}
    with pytest.raises(RequestError) as caught:
        next(engine.upgrade(request))
    assert (caught.value.code, caught.value.status) == ("bad-view", 400)


def test_a_role_the_trio_is_not_offered_is_refused_before_any_trio_is_loaded(settings):
    fresh = Engine(settings)
    with pytest.raises(RequestError) as caught:
        fresh.validate({**BASE, "role": "caster"})
    assert caught.value.code == "bad-role" and fresh.loaded_trios() == []
    with pytest.raises(RequestError) as caught:
        fresh.best_kit({**BASE, "role": "castertank"})
    assert caught.value.code == "bad-role" and fresh.loaded_trios() == []
    assert fresh.validate({**BASE, "role": "melee"}).role == "melee" and fresh.loaded_trios() == []
    assert fresh.validate({**BASE, "trio": "pal-rng-mnk", "role": "ranged"}).role == "ranged", "the Archer build of a trio with a Ranger is offered (what its pool has is for the worker to say)"


def test_a_count_in_the_environment_is_ascii_digits_and_a_whole_number_above_nothing(monkeypatch):
    for text, want in (("3", 3), ("12", 12), ("0", 7), ("", 7), (" 3", 7), ("3 ", 7), ("-1", 7), ("1.5", 7), ("²", 7), ("٣", 7), ("３", 7), ("1e3", 7), ("0x3", 7)):
        monkeypatch.setenv("TRIOFORGE_TEST_COUNT", text)
        assert engine_module.count_from_env("TRIOFORGE_TEST_COUNT", 7) == want, repr(text)
    monkeypatch.delenv("TRIOFORGE_TEST_COUNT")
    assert engine_module.count_from_env("TRIOFORGE_TEST_COUNT", 7) == 7
