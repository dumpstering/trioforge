"""The value of a kit, its best buffs, its exchange rates and the order of motes on request: ``engine.kit(request)`` and ``engine.motes(request)``.

Held to the reference answers of the browser's own code (``fixtures/site/kit-reference.json``): each case that a request can say (not a search limit, and not the table of procs that only a bundle of the browser's can carry
here) is asked of the engine as the page's request would be, and the answer is compared, as a document, with the browser's, once the names of the service are turned back into the browser's. What is checked beside it
is what only the service has: the refusals, an item that is in the catalog but outside the trio's pool, the buffs held fixed that cannot be on, and that a kit of a visitor is not kept.
"""

from __future__ import annotations

import json
from fractions import Fraction

import frozen
import pytest
from kit_reference_fixture import FIXTURE
from kit_reference_fixture import catalog as reference_catalog

from trioforge.model.items import SLOT_INSTANCES
from trioforge.service import schema
from trioforge.service.engine import Engine, Settings
from trioforge.service.schema import RequestError

CASES = [case for case in json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"] if case["world"] == "plain" and case["searchLimit"] is None]
VIEW = {"trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "buffs": "group", "evidence": "wiki"}


@pytest.fixture(scope="module")
def kit_engine(tmp_path_factory):
    path = tmp_path_factory.mktemp("kit-service") / "catalog.json"
    path.write_bytes(json.dumps(reference_catalog(), sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return Engine(Settings(catalog_path=str(path), tables_root=str(frozen.ROOT), max_trios=8))


def kit_of(**worn):
    """The 22 places of a kit from ``p<index>=ident`` keywords."""
    made = [None] * len(SLOT_INSTANCES)
    for name, ident in worn.items():
        made[int(name[1:])] = ident
    return made


def without(document, *names):
    return {key: value for key, value in document.items() if key not in names}


def request_of(case):
    """The request that asks what a case of the reference asks: the view, the kit and what the function that the case names is given."""
    view = {"trio": case["trio"], "level": 50, **{name: case["view"][name] for name in ("race", "role", "buffs", "evidence")}, "kit": case["kit"]}
    for name in ("deity", "reincarnations"):
        if case["view"][name]:
            view[name] = case["view"][name]
    if case["ask"] == "value":
        return {"want": "value", **view, **({"made_for": case["madeFor"]} if case["madeFor"] else {})}
    document = {**view, "setup": case["setup"], **({"weights": case["weights"]} if case["weights"] else {})}
    if case["ask"] != "motes":
        return {"want": case["ask"], **document}
    return {**document, "chosen": case["chosen"], "motes": case["motes"]}


def browser_shaped(answer):
    """An answer of the service in the shape of the browser's: its names, its places by index, and its numbers as it writes them."""
    if answer["want"] == "value":
        shown = {
            "value": answer["value"], "F": answer["F"], "buffs": answer["buffs"], "counted": answer["counted"], "left": [{"slotIndex": left["index"], "reason": left["reason"]} for left in answer["left"]],
            "setup": answer["setup"], "hasteAssumed": answer["haste_assumed"], "exact": answer["exact"], "evaluations": answer["evaluations"],
        }  # fmt: skip
        return {**shown, "named": True} if answer["named"] else shown
    if answer["want"] == "best_buffs":
        return {"buffs": answer["buffs"], "exact": answer["exact"], "F": answer["F"]}
    if answer["want"] == "rates":
        return {"F": answer["F"], "exact": answer["exact"], "rates": answer["rates"]}
    steps = [{name: step[name] for name in ("key", "from", "to", "motes", "spent", "gain", "F", "moved")} | {"index": step["line"], "place": step["index"]} for step in answer["steps"]]
    return {
        "buffs": answer["buffs"], "exact": answer["exact"], "start": answer["start"], "steps": steps, "ending": answer["ending"], "left": answer["left"], "spent": answer["spent"],
        "nextRun": answer["next_run"],
    }  # fmt: skip


def ask(engine, document):
    return engine.motes(document) if "chosen" in document else engine.kit(document)


@pytest.mark.parametrize("case", CASES, ids=[f"{number:03d} {case['ask']} {case['name'][:60]}" for number, case in enumerate(CASES)])
def test_the_service_answers_what_the_browser_answers(kit_engine, case):
    answer = ask(kit_engine, request_of(case))
    assert answer["want"] == case["ask"] and answer["versions"] == kit_engine.versions()
    assert browser_shaped(answer) == case["browser"]


# ---- what a visitor's kit may hold ---------------------------------------------------------------------------------------------


def test_an_item_outside_the_trios_pool_is_worn_and_one_the_catalog_has_not_is_told_apart_from_an_item_that_does_not_fit(kit_engine):
    """A visitor may own any wearable item of the catalog: a hidden one, one of another class, one that needs a deity, none of them in the pool of the trio's solve (``select_items``)."""
    answer = kit_engine.kit({"want": "value", **VIEW, "kit": kit_of(p0="w90041@4", p2="w99999@4", p3="w90042@4", p13="w90029@4")})
    assert [(left["index"], left["place"], left["reason"]) for left in answer["left"]] == [(2, "EAR", "unknown"), (3, "EAR", "unknown")]
    assert answer["counted"] == 2  # (the hidden relic helm of the head place and the chest piece: both are worn)
    answer = kit_engine.kit({"want": "value", **VIEW, "kit": kit_of(p0="w90040@4", p13="w90029@4")})
    assert [(left["index"], left["place"], left["reason"]) for left in answer["left"]] == [(0, "HEAD", "class")]
    answer = kit_engine.kit({"want": "value", **VIEW, "kit": kit_of(p0="w90004@4")})
    assert [left["reason"] for left in answer["left"]] == ["deity"]
    assert kit_engine.kit({"want": "value", **VIEW, "deity": "The Tribunal", "kit": kit_of(p0="w90004@4")})["left"] == []


def test_a_place_is_told_by_its_name_and_its_index_in_the_order_of_a_kit(kit_engine):
    answer = kit_engine.kit({"want": "value", **VIEW, "kit": kit_of(p0="w90029@4", p13="w90001@4", p20="w80583@4", p21="w80988@4")})
    assert [(left["index"], left["place"], left["reason"]) for left in answer["left"]] == [(0, "HEAD", "slot"), (13, "CHEST", "slot"), (20, "PRIMARY", "slot"), (21, "SECONDARY", "slot")]
    assert [left["place"] for left in answer["left"]] == [SLOT_INSTANCES[left["index"]] for left in answer["left"]]


def test_a_request_may_be_the_parsed_record_or_the_document_and_the_answer_says_how_long_it_took(kit_engine):
    document = {"want": "value", **VIEW, "kit": kit_of(p0="w90001@4", p13="w90029@4")}
    first, second = kit_engine.kit(document), kit_engine.kit(schema.parse_kit_request(document))
    assert {**first, "elapsed_ms": 0} == {**second, "elapsed_ms": 0}
    assert isinstance(first["elapsed_ms"], int) and first["elapsed_ms"] >= 0
    assert float(Fraction(first["F"])) == first["value"] and first["F"].count("/") == 1
    assert json.loads(json.dumps(first)) == first


def test_the_service_keeps_nothing_of_a_kit(kit_engine):
    kit_engine.kit({"want": "value", **VIEW, "kit": kit_of(p0="w90001@4")})
    before, trios = set(vars(kit_engine)), kit_engine.loaded_trios()
    kit_engine.kit({"want": "value", **VIEW, "kit": kit_of(p0="w90002@4", p20="w80988@4")})
    kit_engine.motes({**VIEW, "setup": "dw", "kit": kit_of(p0="w90001@4"), "motes": 2})
    assert set(vars(kit_engine)) == before and kit_engine.loaded_trios() == trios


# ---- the held list --------------------------------------------------------------------------------------------------------------

HELD_WORDS = "An item of the kit is held until its numbers in the new expansion are known."
HELD_KEY = "w90029"  # (a chest piece of the reference catalog)


@pytest.fixture(scope="module")
def held_engine(tmp_path_factory):
    """The same engine, told that the chest piece is on the held list (a set that is given is not checked against the catalog's levels)."""
    path = tmp_path_factory.mktemp("kit-service-held") / "catalog.json"
    path.write_bytes(json.dumps(reference_catalog(), sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return Engine(Settings(catalog_path=str(path), tables_root=str(frozen.ROOT), max_trios=8, held_keys=(HELD_KEY,)))


def test_a_shared_link_kit_that_holds_a_held_item_is_valued_without_it_and_says_so(kit_engine, held_engine):
    """The kit of a shared link is a visitor's own, and may name any item of the page's table: a held item is left out of it, with the reason ``held``, and the value is that of the kit without it."""
    document = {"want": "value", **VIEW, "kit": kit_of(p0="w90001@4", p13=f"{HELD_KEY}@4")}
    without_it = {"want": "value", **VIEW, "kit": kit_of(p0="w90001@4")}
    old = kit_engine.kit(document)
    assert old["left"] == [] and old["counted"] == 2, "(an engine that holds nothing counts it, as the service did)"
    answer = held_engine.kit(document)
    assert [(left["index"], left["place"], left["reason"]) for left in answer["left"]] == [(13, "CHEST", "held")]
    assert answer["counted"] == 1 and answer["F"] != old["F"]
    plain = held_engine.kit(without_it)
    assert plain["left"] == [] and answer["F"] == plain["F"] and answer["value"] == plain["value"] and answer["buffs"] == plain["buffs"] and answer["setup"] == plain["setup"]
    assert answer["haste_assumed"] == plain["haste_assumed"] and answer["exact"] == plain["exact"]


def test_a_kit_with_no_held_item_is_answered_as_it_was_by_an_engine_that_holds_a_list(kit_engine, held_engine):
    values = [request_of(case) for case in CASES if case["ask"] == "value" and not any(name is not None and name.startswith(f"{HELD_KEY}@") for name in case["kit"])][:8]
    assert len(values) == 8
    for document in values:
        assert {**held_engine.kit(document), "elapsed_ms": 0} == {**kit_engine.kit(document), "elapsed_ms": 0}


@pytest.mark.parametrize("want", ["best_buffs", "rates"])
def test_where_the_kit_is_taken_as_it_is_a_held_item_is_a_refusal_in_words_that_say_why(held_engine, want):
    """The kits of the other endpoints are the ones the page shows (its best buffs, its rates, its order of motes), which are never built of a held item; one that holds one is refused, as an item the catalog lacks is."""
    document = {"want": want, **VIEW, "setup": "dw", "kit": kit_of(p0="w90001@4", p13=f"{HELD_KEY}@4")}
    error = refused(held_engine.kit, document, "bad-kit", "kit")
    assert error.message == HELD_WORDS
    held_engine.kit({**document, "kit": kit_of(p0="w90001@4")})  # (the same kit without it is answered)
    assert refused(held_engine.motes, without(document, "want"), "bad-kit", "kit").message == HELD_WORDS


def test_a_held_item_that_is_also_not_in_the_catalog_is_still_an_unknown_item(held_engine):
    document = {"want": "rates", **VIEW, "setup": "dw", "kit": kit_of(p0="w99999@4", p13=f"{HELD_KEY}@4")}
    refused(held_engine.kit, document, "unknown-item", "kit")


# ---- what is refused ------------------------------------------------------------------------------------------------------------


def refused(call, document, code, field=None):
    with pytest.raises(RequestError) as caught:
        call(document)
    assert caught.value.code == code, caught.value
    if field is not None:
        assert caught.value.field == field
    return caught.value


@pytest.mark.parametrize("want", ["best_buffs", "rates"])
def test_an_item_the_catalog_has_not_is_a_refusal_where_the_kit_is_taken_as_it_is(kit_engine, want):
    document = {"want": want, **VIEW, "setup": "dw", "kit": kit_of(p0="w90001@4", p1="w99999@4")}
    refused(kit_engine.kit, document, "unknown-item", "kit")
    refused(kit_engine.kit, {**document, "kit": kit_of(p0="w90001@4", p1="w90042@4")}, "unknown-item", "kit")  # (ammunition has no place of a kit: it is not in the item table)
    refused(kit_engine.motes, without(document, "want"), "unknown-item", "kit")


def test_a_view_the_data_refuses_is_a_refusal_with_its_own_code(kit_engine):
    base = {"want": "rates", **VIEW, "setup": "dw", "kit": kit_of(p0="w90001@4")}
    refused(kit_engine.kit, {**base, "trio": "abc-def-ghi"}, "unknown-trio")
    refused(kit_engine.kit, {**base, "trio": "pal-mnk-zzz"}, "unknown-trio")
    refused(kit_engine.kit, {**base, "level": 49}, "unknown-level")
    refused(kit_engine.kit, {**base, "race": "XXX"}, "bad-race")
    refused(kit_engine.kit, {**base, "role": "caster"}, "bad-role")
    refused(kit_engine.kit, {**base, "setup": "stick"}, "bad-setup")
    refused(kit_engine.kit, {**base, "weights": {"custom": {"HP": 1000}, "multipliers": {"NOPE": 2}}}, "bad-weights", "weights")
    refused(kit_engine.kit, {**base, "expect_release": "data-1999-01-01"}, "release-changed")
    refused(kit_engine.kit, {**base, "deity": "x" * 300}, "bad-deity")
    refused(kit_engine.motes, without({**base, "role": "caster"}, "want"), "bad-role")


def test_any_value_error_while_the_view_of_a_kit_is_built_is_a_refusal_and_never_a_fault(kit_engine, monkeypatch):
    """What the rules and the data refuse of the visitor's choices is a 400 with a code that is stable, as it is for the best kit: the weights have their own, anything else is ``bad-view``."""
    from trioforge.precompute import grid

    def breaks(*args, **kwargs):
        raise ValueError("words that the visitor's choices share")

    base = {"want": "best_buffs", **VIEW, "setup": "dw", "kit": kit_of(p0="w90001@4")}
    with monkeypatch.context() as patch:
        patch.setattr(grid, "make_profile", breaks)
        for document, call in ((base, kit_engine.kit), (without(base, "want"), kit_engine.motes), ({"want": "value", **VIEW, "kit": base["kit"]}, kit_engine.kit)):
            error = refused(call, document, "bad-view")
            assert error.status == 400 and "words" not in error.message
    with monkeypatch.context() as patch:
        patch.setattr(grid, "with_weights", breaks)
        error = refused(kit_engine.kit, {**base, "weights": {"multipliers": {"AC": 2}}}, "bad-weights", "weights")
        assert "words" not in error.message
    with monkeypatch.context() as patch:
        patch.setattr(grid, "make_profile", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("a fault is not a refusal")))
        with pytest.raises(RuntimeError):
            kit_engine.kit(base)


def test_the_value_of_a_kit_takes_a_role_the_trio_is_offered_and_no_setup_to_check(kit_engine):
    answer = kit_engine.kit({"want": "value", **VIEW, "role": "melee", "kit": kit_of(p0="w90001@4", p20="w80524@4")})
    assert answer["setup"] == "2h"
    refused(kit_engine.kit, {"want": "value", **VIEW, "role": "caster", "kit": kit_of()}, "bad-role")


def test_buffs_held_fixed_that_cannot_be_on_are_refused_as_the_evaluator_refuses_them(kit_engine):
    base = {**VIEW, "buffs": "raid", "setup": "dw", "kit": kit_of(p0="w90001@4", p20="w80988@4"), "motes": 1}  # (the raid set has buffs that exclude each other, and at most fifteen may be on)
    buffset = kit_engine._context(schema.parse_kit_request({"want": "value", **VIEW, "kit": kit_of()})).buffsets["raid"]
    rivals = sorted(next(iter(buffset.conflicts)))
    refused(kit_engine.motes, {**base, "chosen": [987654321]}, "bad-chosen", "chosen")  # (not a buff of the set)
    refused(kit_engine.motes, {**base, "chosen": rivals}, "bad-chosen", "chosen")  # (two that exclude each other)
    free = [buff.id for buff in buffset.optional if not any(buff.id in pair for pair in buffset.conflicts)]
    assert buffset.cardinality is not None and len(free) > buffset.cardinality
    refused(kit_engine.motes, {**base, "chosen": sorted(free[: buffset.cardinality + 1])}, "bad-chosen", "chosen")  # (more than the set allows)
    assert kit_engine.motes({**base, "chosen": [free[0]]})["buffs"] == [free[0]]
    assert kit_engine.motes({**base, "chosen": sorted(free[: buffset.cardinality])})["buffs"] == sorted(free[: buffset.cardinality])


def test_the_order_of_motes_searches_the_best_buffs_when_none_are_held_and_says_whether_they_are_the_best(kit_engine):
    kit = kit_of(p0="w90001@4", p20="w80988@4")
    answer = kit_engine.motes({**VIEW, "setup": "dw", "kit": kit, "motes": 2})
    assert answer["exact"] is True and answer["buffs"] == kit_engine.kit({"want": "best_buffs", **VIEW, "setup": "dw", "kit": kit})["buffs"]
    held = kit_engine.motes({**VIEW, "setup": "dw", "kit": kit, "motes": 2, "chosen": answer["buffs"]})
    assert held["exact"] is None and held["steps"] == answer["steps"]


def test_a_buff_that_is_always_on_among_the_buffs_held_is_let_be_as_the_evaluator_lets_it(kit_engine):
    view = {**VIEW, "buffs": "own", "setup": "dw", "kit": kit_of(p0="w90001@4", p20="w80988@4"), "motes": 3}
    buffset = kit_engine._context(schema.parse_kit_request({"want": "value", **VIEW, "kit": kit_of()})).buffsets["own"]
    fixed = buffset.always_on[0].id
    assert fixed not in {buff.id for buff in buffset.optional}
    assert kit_engine.motes({**view, "chosen": [fixed]})["steps"] == kit_engine.motes({**view, "chosen": []})["steps"]


def test_the_hash_of_the_engine_covers_the_kit_math_so_that_an_answer_says_which_code_made_it():
    from trioforge.service import engine as engine_module

    names = {path.name for path in engine_module.hashed_files()}
    assert {"kitvalue.py", "motes.py", "engine.py"} <= names
