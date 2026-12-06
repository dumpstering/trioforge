"""The Upgrade answers on request: ``engine.upgrade(request)``, a generator of parts (Equip now as step 0, then the parts of the mode, then ``done``).

Held to every file of expected Upgrade answers the repository has:

* ``fixtures/site/weighted.json``: ten sessions of the invented catalog under drawn weights and the three tier modes, each with Equip now, a farm path of three steps and why it stopped, the best 2 and 3 sets and
  Every slot (what the browser's worker is held to), all four answers of each;
* ``fixtures/site/equip-now.json``: five sessions with Equip now alone, each as the first part of a request;
* ``fixtures/site/upgrade-view.json``: the view and the gear of the page's own Upgrade test, Equip now and a farm path of three steps;
* ``fixtures/parity/upgrade/*.json``: eight sessions of real items (and four invented ones that pin Every slot) with the profile, the pool, the buff set and the candidates they were made with, the first steps of
  the path with what each costs, the best 2 and 3 sets and Every slot: they are not catalog requests (a session names its own candidates, some at mixed tiers), so they go through ``engine.upgrade_parts``, the function
  that ``upgrade`` is made of.

The farm path takes the plain solve, as the browser's does, so a step the fixtures made with the tie stage is held to the plain one: the fixtures are made of sessions in which the two give one answer.
"""

from __future__ import annotations

import json
from fractions import Fraction

import pytest
from service_helpers import REPO, RULES, exact, read, request_of  # noqa: F401

from trioforge.export import browser
from trioforge.export import fixture_cases as cases
from trioforge.export import fixtures as exporter
from trioforge.model.profile import Profile
from trioforge.service import engine as engine_module
from trioforge.service import schema
from trioforge.service.schema import RequestError

SITE = REPO / "fixtures" / "site"
WEIGHTED = read(SITE / "weighted.json")["cases"]
EQUIP_NOW = read(SITE / "equip-now.json")["cases"]
UPGRADE_VIEW = read(SITE / "upgrade-view.json")
PARITY = sorted((REPO / "fixtures" / "parity" / "upgrade").glob("upgrade-*.json"))
TRIO = "pal-mnk-ber"


def scenario_of(source):
    return {key: source[key] for key in ("race", "role", "buffs", "evidence", "setup", "deity") if source.get(key) is not None}


def document(mode, scenario, owned, tier_mode, **more):
    return {"mode": mode, "trio": TRIO, "level": 50, "scenario": scenario_of(scenario), "owned": owned, "tier_mode": tier_mode, **{k: v for k, v in more.items() if v is not None}}


def parts_of(engine, doc):
    return list(engine.upgrade(doc))


def fields(part, *names):
    return {name: part[name] for name in names}


def same_step(part, want):
    """A step of the stream held to a step of ``weighted.json``/``upgrade-view.json`` (the browser's names, written as the service writes them)."""
    assert part["type"] == "step" and part["found"] is True and (part["status"], part["proven"], part["label"]) == ("optimal", True, None)
    assert (part["ident"], part["kind"], part["source_tier"]) == (want["ident"], want["kind"], want["sourceTier"])
    assert (part["F"], part["value"], part["gain"], part["gain_value"]) == (want["F"], want["value"], want["gain"], want["gainValue"])
    assert (part["kit"], part["buffs"], part["haste_assumed"]) == (want["kit"], want["buffs"], want["hasteAssumed"])


def same_equip(part, want):
    assert part["type"] == "step" and part["index"] == 0 and (part["status"], part["proven"], part["label"]) == ("optimal", True, None)
    assert (part["F"], part["value"], part["kit"], part["buffs"], part["haste_assumed"]) == (want["F"], want["value"], want["kit"], want["buffs"], want["hasteAssumed"])


# ---- the sessions of weighted.json ---------------------------------------------------------------------------------------------


def test_the_fixture_has_the_sessions_it_promises():
    assert len(WEIGHTED) >= 10 and {case["tierMode"]["mode"] for case in WEIGHTED} == {"ready4", "arrives", "fixed"}
    assert all(case["weights"] is not None for case in WEIGHTED) and any("deity" in case["scenario"] for case in WEIGHTED)
    assert len(EQUIP_NOW) == 5 and len(PARITY) == 8


@pytest.mark.parametrize("case", WEIGHTED, ids=[case["name"][:70] for case in WEIGHTED])
def test_the_farm_path_is_the_fixtures_equip_now_then_its_steps_in_order_and_done(engine, case):
    path = case["farmPath"]
    parts = parts_of(engine, document("farm-path", case["scenario"], case["owned"], case["tierMode"], steps=path["steps"], weights=case["weights"]))
    assert [part["type"] for part in parts] == ["step"] * (1 + len(path["path"])) + ["done"], "the order of the parts, and done last"
    assert [part["index"] for part in parts[:-1]] == list(range(1 + len(path["path"])))
    same_equip(parts[0], case["equipNow"])
    assert parts[0]["versions"] == engine.versions() and all("versions" not in part for part in parts[1:])
    for part, want in zip(parts[1:-1], path["path"], strict=True):
        same_step(part, want)
        assert part["cost"] is None or set(part["cost"]) == {"exp", "copies_at_arrival", "potentials"}
    done = parts[-1]
    assert (done["stopped"], done["steps"]) == (path["stopped"], len(path["path"])) and isinstance(done["elapsed_ms"], int)


@pytest.mark.parametrize("case", WEIGHTED, ids=[case["name"][:70] for case in WEIGHTED])
def test_the_best_sets_are_the_fixtures_best_2_and_3_sets(engine, case):
    for want in case["bestSets"]:
        parts = parts_of(engine, document("best-sets", case["scenario"], case["owned"], case["tierMode"], k=want["k"], weights=case["weights"]))
        assert [part["type"] for part in parts] == ["step", "set", "done"]
        same_equip(parts[0], case["equipNow"])
        got = parts[1]
        assert (got["k"], got["F"], got["value"], got["gain"], got["gain_value"]) == (want["k"], want["F"], want["value"], want["gain"], want["gainValue"])
        assert [(a["ident"], a["kind"], a["source_tier"]) for a in got["acquired"]] == [(a["ident"], a["kind"], a["sourceTier"]) for a in want["acquired"]]
        assert (got["kit"], got["buffs"], got["haste_assumed"], got["baseline"]) == (want["kit"], want["buffs"], want["hasteAssumed"], want["baseline"])
        assert (got["status"], got["proven"], got["label"]) == ("optimal", True, None) and parts[2]["stopped"] == "finished"


@pytest.mark.parametrize("case", WEIGHTED, ids=[case["name"][:70] for case in WEIGHTED])
def test_every_slot_is_the_fixtures_rows_for_the_kit_of_equip_now_and_for_the_kit_asked_with(engine, case):
    slots = case["everySlot"]
    for more in ({}, {"kit": slots["kit"], "buffs": slots["buffs"]}):
        parts = parts_of(engine, document("every-slot", case["scenario"], case["owned"], case["tierMode"], limit=slots["limit"], weights=case["weights"], **more))
        assert [part["type"] for part in parts] == ["step", "slots", "done"] and parts[2]["stopped"] == "finished"
        same_equip(parts[0], case["equipNow"])
        rows = parts[1]["rows"]
        assert parts[1]["limit"] == slots["limit"] and len(rows) == 22
        for got, want in zip(rows, slots["rows"], strict=True):
            assert (got["place"], got["index"], got["current"]) == (want["place"], want["index"], want["current"])
            assert got["swaps"] == [{"ident": s["ident"], "delta": s["delta"], "delta_value": s["deltaValue"]} for s in want["swaps"]]


# ---- the other fixtures --------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("case", EQUIP_NOW, ids=[case["name"][:70] for case in EQUIP_NOW])
def test_equip_now_is_the_first_part_of_every_mode_and_the_fixtures_answer(engine, case):
    parts = parts_of(engine, document("farm-path", case["scenario"], case["owned"], {"mode": "ready4"}, steps=1))
    same_equip(parts[0], case)
    assert parts[-1]["type"] == "done"


def test_the_page_own_upgrade_session_is_the_fixtures_path(engine):
    view = UPGRADE_VIEW
    parts = parts_of(engine, document("farm-path", view["scenario"], view["owned"], view["tierMode"], steps=len(view["path"])))
    same_equip(parts[0], view["equipNow"])
    for part, want in zip(parts[1:-1], view["path"], strict=True):
        same_step(part, want)
    assert (parts[-1]["stopped"], parts[-1]["steps"]) == ("limit", len(view["path"]))


# ---- the sessions of the parity files, through the function the stream is made of ----------------------------------------------


def session_of(path):
    case = read(path)
    items = exporter.load_items(case, RULES)
    inputs = case["inputs"]
    records = {browser.record_key(record): record for record in case["records"]}
    options = cases.options_from_json({**case["solves"][0]["options"], "haste_assumed": None, "haste_floor": None, "haste_exact": False, "owned_caps": {}})
    return case, {
        "profile": Profile.from_dict(inputs["profile"]), "buffset": cases.buffset_from_doc(inputs["buffset"]), "setup": inputs["setup"], "options": options,
        "owned": {items[name]: count for name, count in inputs["owned"]}, "candidates": [items[name] for name in inputs["candidates"]], "tier_mode": inputs["tier_mode"], "records": records,
    }  # fmt: skip


@pytest.mark.parametrize("path", PARITY, ids=lambda path: path.stem)
def test_the_sessions_of_the_parity_files_are_what_the_stream_gives(path):
    case, session = session_of(path)
    want = case["expected"]
    raw_mode = session.pop("tier_mode")  # (the invented sessions that pin Every slot name no tier mode: their candidates are given, and what an addition costs is not asked)
    tier_mode = None if raw_mode is None else {key: value for key, value in raw_mode.items() if value is not None}

    parts = list(engine_module.upgrade_parts("farm-path", tier_mode=tier_mode, steps=case["inputs"]["steps"], **session))
    assert parts[0]["F"] == f"{Fraction(case['solves'][0]['result']['F']).numerator}/{Fraction(case['solves'][0]['result']['F']).denominator}"
    steps = [part for part in parts if part["type"] == "step" and part["index"] > 0]
    assert [(p["index"], p["ident"], p["kind"], p["source_tier"], p["F"], p["gain"], p["haste_assumed"]) for p in steps] == [
        (w["index"], w["item"], w["kind"], w["source_tier"], w["F"], w["gain"], w["haste_assumed"]) for w in want["steps"]
    ]
    for part, step in zip(steps, want["steps"], strict=True):
        cost = step["cost"]
        assert part["cost"] == (None if cost is None else {name: cost[name] for name in ("exp", "copies_at_arrival", "potentials")})
    assert parts[-1] == {"type": "done", "stopped": want["stopped"], "steps": len(want["steps"]), "elapsed_ms": parts[-1]["elapsed_ms"]}

    for entry in want["best_sets"]:
        sets = [p for p in engine_module.upgrade_parts("best-sets", tier_mode=tier_mode, k=entry["k"], **session) if p["type"] == "set"]
        assert [(s["k"], [a["ident"] for a in s["acquired"]], s["F"], s["gain"], s["haste_assumed"]) for s in sets] == [(entry["k"], entry["acquired"], entry["F"], entry["gain"], entry["haste_assumed"])]

    slots = [p for p in engine_module.upgrade_parts("every-slot", tier_mode=tier_mode, limit=3, **session) if p["type"] == "slots"][0]["rows"]
    assert [(r["place"], r["index"], r["current"], [(s["ident"], s["delta"]) for s in r["swaps"]]) for r in slots] == [
        (r["place"], r["index"], r["current"], [(s["item"], s["delta"]) for s in r["swaps"]]) for r in want["every_slot"]
    ]


# ---- an owned item outside the pool of the trio ---------------------------------------------------------------------------------


def test_an_owned_item_that_the_pool_of_the_trio_leaves_out_is_known_and_is_worn_when_the_rules_allow_it(engine):
    """``w90041`` (a helm of the Elders: AC 50, hidden: only a player may own it) and ``w90040`` (a cap that only a Wizard can wear) are in the owned sets of the fixtures' scenarios: the first is worn, the second is kept and left alone."""
    case = EQUIP_NOW[0]
    assert ["w90041", 4, 1] in [[ident.split("@")[0], int(ident.split("@")[1]), count] for ident, count in case["owned"]] or any(ident.startswith("w90041") for ident, _ in case["owned"])
    helm = parts_of(engine, document("farm-path", case["scenario"], case["owned"], {"mode": "ready4"}, steps=1))[0]
    assert any(ident and ident.startswith("w90041") for ident in helm["kit"]), "the hidden helm is worn"
    assert not any(ident and ident.startswith("w90040") for ident in helm["kit"]), "the cap of the Wizard is not"
    without = [entry for entry in case["owned"] if not entry[0].startswith("w90041")]
    bare = parts_of(engine, document("farm-path", case["scenario"], without, {"mode": "ready4"}, steps=1))[0]
    assert exact(bare["F"]) < exact(helm["F"]), "and it is worth something"


def test_an_ident_the_catalog_does_not_know_is_the_refusal_unknown_item_and_the_entry_is_told(engine):
    owned = [["w80158@0", 1], ["w99999@4", 1]]
    with pytest.raises(RequestError) as caught:
        parts_of(engine, document("farm-path", WEIGHTED[0]["scenario"], owned, {"mode": "ready4"}, steps=1))
    error = caught.value
    assert (error.code, error.status, error.field) == ("unknown-item", 400, "owned") and "entry 2" in error.message
    with pytest.raises(RequestError) as caught:
        parts_of(engine, document("every-slot", WEIGHTED[0]["scenario"], [["w80158@0", 1]], {"mode": "ready4"}, kit=["w99999@4"] + [None] * 21, buffs=[]))
    assert caught.value.code in ("unknown-item", "bad-kit")


# ---- refusals --------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("more", "code"),
    [
        ({"trio": "abc-def-ghi"}, "unknown-trio"), ({"level": 49}, "unknown-level"), ({"expect_release": "data-2020-01-01"}, "release-changed"),
        ({"scenario": {**scenario_of(WEIGHTED[0]["scenario"]), "race": "XXX"}}, "bad-race"), ({"scenario": {**scenario_of(WEIGHTED[0]["scenario"]), "role": "caster"}}, "bad-role"),
        ({"scenario": {**scenario_of(WEIGHTED[0]["scenario"]), "setup": "stick"}}, "bad-setup"),
    ],
)
def test_what_the_data_does_not_have_is_refused_with_its_code_and_no_part_is_made(engine, more, code):
    request = {**document("farm-path", WEIGHTED[0]["scenario"], WEIGHTED[0]["owned"], {"mode": "ready4"}, steps=1), **more}
    stream = engine.upgrade(request)
    with pytest.raises(RequestError) as caught:
        next(stream)
    assert caught.value.code == code and caught.value.status == schema.STATUS[code]


def test_the_ranged_setup_needs_a_bow_among_the_owned_items(engine):
    """A trio with a Ranger is offered the bow setup; Equip now of it wears a bow in the range place, so with none owned there is no answer, and that is a refusal with its own code and not a fault."""
    scenario = {"race": "HUM", "role": "ranged", "buffs": "own", "evidence": "wiki", "setup": "ranged"}

    def ask(owned, trio="pal-rng-mnk"):
        return {**document("farm-path", scenario, owned, {"mode": "ready4"}, steps=1), "trio": trio}

    with pytest.raises(RequestError) as caught:
        parts_of(engine, ask([["w80158@0", 1]]))
    assert (caught.value.code, caught.value.status) == ("no-bow", 422)
    parts = parts_of(engine, ask([["w80158@0", 1], ["w90038@4", 1]]))
    assert any(ident and ident.startswith("w90038") for ident in parts[0]["kit"]), "the bow is worn in the range place"
    with pytest.raises(RequestError) as caught:
        parts_of(engine, ask([["w80158@0", 1]], trio="pal-mnk-ber"))
    assert caught.value.code == "bad-role", "a trio with no class that may shoot a bow is not offered the role at all"


# ---- the same request twice, and the time -----------------------------------------------------------------------------------------


def test_the_same_request_twice_is_the_same_parts_but_for_the_times(engine):
    case = WEIGHTED[1]
    request = document("farm-path", case["scenario"], case["owned"], case["tierMode"], steps=2, weights=case["weights"])

    def stable(parts):
        return [{**part, "elapsed_ms": 0} if part["type"] == "done" else part for part in parts]

    assert schema.encode(stable(parts_of(engine, request))) == schema.encode(stable(parts_of(engine, json.loads(json.dumps(request)))))


def test_a_budget_that_is_gone_before_the_work_is_ends_the_stream_with_done_and_its_reason(engine):
    case = WEIGHTED[0]
    parts = parts_of(engine, document("farm-path", case["scenario"], case["owned"], case["tierMode"], steps=8, weights=case["weights"], budget_ms=1))
    assert parts[-1]["type"] == "done" and all(part["type"] == "step" for part in parts[:-1])
    assert parts[-1]["stopped"] == "time" and len(parts[:-1]) <= 2, "Equip now (stopped or not found) and at most a step that was not found"
    assert parts[0]["index"] == 0 and (parts[0]["proven"] is False or parts[0]["status"] == "optimal")


def test_the_parts_of_a_stream_are_plain_json_and_every_exact_value_is_a_reduced_fraction(engine):
    case = WEIGHTED[0]
    for part in parts_of(engine, document("best-sets", case["scenario"], case["owned"], case["tierMode"], k=2, weights=case["weights"])):
        text = schema.encode(part)
        assert json.loads(text) == part
        for name in ("F", "gain"):
            if part.get(name) is not None:
                numerator, _, denominator = part[name].partition("/")
                assert Fraction(int(numerator), int(denominator)) == Fraction(part[name]) and int(denominator) >= 1


# ---- a stream cut by the solver's own time limit ---------------------------------------------------------------------------------


def stopped_after(monkeypatch, calls_kept, then):
    """The plain solve of the Upgrade functions, real for its first ``calls_kept`` calls and then changed by ``then``."""
    import dataclasses

    from trioforge import upgrade as upgrade_module
    from trioforge.solver.solve import Solution

    real, seen = upgrade_module.solve, []

    def solve(milp, *args, **kwargs):
        seen.append(1)
        found = real(milp, *args, **kwargs)
        if len(seen) <= calls_kept:
            return found
        return dataclasses.replace(found, status="time_limit") if then == "stopped" else Solution("time_limit", None, None, (), None, 0)

    monkeypatch.setattr(upgrade_module, "solve", solve)


def test_a_step_the_solver_was_stopped_in_is_best_found_not_proven_and_the_stream_ends_done_with_time(engine, monkeypatch):
    case = WEIGHTED[0]
    stopped_after(monkeypatch, 1, "stopped")  # (Equip now is proven; the solve of the first step is stopped with the kit it had)
    parts = parts_of(engine, document("farm-path", case["scenario"], case["owned"], case["tierMode"], steps=8, weights=case["weights"]))
    assert [part["type"] for part in parts] == ["step", "step", "done"]
    step = parts[1]
    assert (step["found"], step["status"], step["proven"], step["label"]) == (True, "time_limit", False, "best found, not proven optimal") and step["ident"] and exact(step["gain"]) > 0
    assert (parts[2]["stopped"], parts[2]["steps"]) == ("time", 1)


def test_a_step_with_no_kit_in_its_time_is_in_the_stream_as_not_found_and_the_stream_ends_done_with_time(engine, monkeypatch):
    case = WEIGHTED[0]
    stopped_after(monkeypatch, 1, "nothing")
    parts = parts_of(engine, document("farm-path", case["scenario"], case["owned"], case["tierMode"], steps=8, weights=case["weights"]))
    assert [part["type"] for part in parts] == ["step", "step", "done"]
    step = parts[1]
    assert (step["found"], step["ident"], step["F"], step["gain"], step["kit"], step["buffs"], step["status"], step["proven"], step["label"]) == (False, None, None, None, None, [], "time_limit", False, "not found in time")
    assert parts[2]["stopped"] == "time"


def test_an_equip_now_the_solver_was_stopped_in_ends_every_mode_with_done_and_time(engine, monkeypatch):
    case = WEIGHTED[0]
    stopped_after(monkeypatch, 0, "stopped")
    for mode, more in (("farm-path", {"steps": 3}), ("best-sets", {"k": 2})):
        parts = parts_of(engine, document(mode, case["scenario"], case["owned"], case["tierMode"], weights=case["weights"], **more))
        assert parts[0]["status"] == "time_limit" and parts[0]["proven"] is False and parts[0]["label"] == "best found, not proven optimal"
        assert parts[-1]["type"] == "done" and parts[-1]["stopped"] == "time"
        if mode == "best-sets":
            assert parts[1]["type"] == "set" and (parts[1]["F"], parts[1]["gain"], parts[1]["label"]) == (None, None, "not found in time")


def test_the_buffs_of_a_kit_are_ones_of_the_buff_set_and_the_kit_is_in_the_table(engine):
    case = WEIGHTED[0]
    base = document("every-slot", case["scenario"], case["owned"], case["tierMode"], weights=case["weights"])
    with pytest.raises(RequestError) as caught:
        parts_of(engine, {**base, "kit": case["everySlot"]["kit"], "buffs": [987654321]})
    assert caught.value.code == "bad-kit"
    kit = [*case["everySlot"]["kit"]]
    kit[0] = "w99999@4"  # (an item the kit wears is an item that is owned)
    with pytest.raises(RequestError) as caught:
        parts_of(engine, {**base, "kit": kit, "buffs": case["everySlot"]["buffs"]})
    assert caught.value.code == "bad-kit"
    with pytest.raises(RequestError) as caught:
        parts_of(engine, {**base, "owned": [*case["owned"], ["w99999@4", 1]], "kit": kit, "buffs": case["everySlot"]["buffs"]})
    assert caught.value.code == "unknown-item"


# ---- the family with a table of procs --------------------------------------------------------------------------------------------


def test_the_sessions_with_a_table_of_procs_are_what_the_stream_gives_when_the_options_carry_the_table():
    """``fixtures/site/procs-family.json``: the four Upgrade answers for sessions whose weapons carry invented procs (the table is in the builder's options, as a trio's is in a context). It is not a catalog request
    (the effects the table is made from are not in the invented catalog), so it goes through ``engine.upgrade_parts`` with the options that carry the table."""
    import engine_fixture as ef
    from trioforge.solver.model import BuildOptions

    family = read(SITE / "procs-family.json")
    world = ef._world(family=True)
    options = BuildOptions(procs=ef.proc_table())
    records = {key: browser.item_to_catalog(record, world.table["defaults"]) for key, record in world.records.items()}
    assert len(family["cases"]) == 4
    for case in family["cases"]:
        scenario, mode = case["scenario"], case["tierMode"]
        session = {
            "profile": ef._composed(ef._profile(world, scenario), case["weights"]), "buffset": world.buffsets[scenario["buffs"]], "setup": scenario["setup"], "options": options,
            "owned": ef._owned(world, [(ident.split("@")[0], int(ident.split("@")[1]), count) for ident, count in case["owned"]]), "candidates": ef._candidates(world, scenario, mode),
            "tier_mode": mode, "records": records,
        }  # fmt: skip
        path = case["farmPath"]
        parts = list(engine_module.upgrade_parts("farm-path", steps=path["steps"], **session))
        same_equip(parts[0], case["equipNow"])
        assert case["equipNow"]["F"] != case["withoutProcs"]["F"], "the table moves Equip now"
        for part, want in zip(parts[1:-1], path["path"], strict=True):
            same_step(part, want)
        assert parts[-1]["stopped"] == path["stopped"]
        for want in case["bestSets"]:
            got = next(p for p in engine_module.upgrade_parts("best-sets", k=want["k"], **session) if p["type"] == "set")
            assert (got["F"], got["gain"], got["kit"]) == (want["F"], want["gain"], want["kit"])
        slots = case["everySlot"]
        rows = next(p for p in engine_module.upgrade_parts("every-slot", limit=slots["limit"], **session) if p["type"] == "slots")["rows"]
        assert [(r["place"], [(s["ident"], s["delta"]) for s in r["swaps"]]) for r in rows] == [(r["place"], [(s["ident"], s["delta"]) for s in r["swaps"]]) for r in slots["rows"]]


# ---- Every slot is held to the budget of the request -------------------------------------------------------------------------------


def test_every_slot_is_given_the_deadline_of_the_request_and_one_that_runs_out_of_time_ends_with_done_and_the_reason_time_and_no_places(engine, monkeypatch):
    """Every slot is the one mode that does not solve: it values each swap of each place. It is held to the budget as the others are (what is gone is told by ``done``, ``time``), not left to the hard deadline of the pool."""
    from trioforge import upgrade

    case = WEIGHTED[0]
    seen = []

    def runs_out(*args, deadline=None, clock=None, **kwargs):
        seen.append((deadline, clock))
        raise upgrade.OutOfTime

    monkeypatch.setattr(upgrade, "every_slot", runs_out)
    parts = parts_of(engine, document("every-slot", case["scenario"], case["owned"], case["tierMode"], weights=case["weights"], budget_ms=30000))
    assert [(part["type"], part.get("index")) for part in parts] == [("step", 0), ("done", None)]
    assert parts[-1]["stopped"] == "time" and parts[-1]["steps"] == 0
    (deadline, clock), = seen
    assert deadline is not None and 0 < deadline - clock() <= 30, "the deadline is of the request: its budget from the moment its data was in"


def test_every_slot_that_finishes_inside_its_budget_is_as_it_was(engine):
    case = WEIGHTED[0]
    parts = parts_of(engine, document("every-slot", case["scenario"], case["owned"], case["tierMode"], weights=case["weights"], budget_ms=60000))
    assert [part["type"] for part in parts] == ["step", "slots", "done"] and parts[-1]["stopped"] == "finished"
