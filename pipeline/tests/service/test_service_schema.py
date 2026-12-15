"""The request of the best-kit service and its limits: the same the browser's protocol has (``engine/protocol.js``), refused with a stable code and never with a traceback.

Every limit has a row below: the value that is just out of it, and the code the refusal has. A request that is inside all of them parses into one frozen record, and an answer is a record of the fields the service
publishes. Nothing here solves anything.
"""

from __future__ import annotations

import json

import pytest

from trioforge.service import schema
from trioforge.service.schema import RequestError, parse_body, parse_request

VALID = {
    "trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4,
    "evidence": "wiki", "buffs": "group+haste", "reincarnations": 0, "backstab": None,
    "weights": {"multipliers": {"AC": 2}, "custom": {"ATK": 3}, "regenT": None},
    "budget_ms": 60000, "expect_release": "data-2026-11-24",
}  # fmt: skip
ROGUE = {**VALID, "trio": "war-mnk-rog", "backstab": "any"}
MINIMAL = {key: VALID[key] for key in ("trio", "level", "race", "role", "setup", "tier", "evidence", "buffs")}


def refused(document, code, **more):
    with pytest.raises(RequestError) as caught:
        parse_request({**document, **more} if isinstance(document, dict) else document)
    assert caught.value.code == code, caught.value
    return caught.value


# ---- what is accepted -------------------------------------------------------------------------------------------------------


def test_a_request_inside_every_limit_is_one_frozen_record():
    request = parse_request(VALID)
    assert (request.trio, request.level, request.race, request.role, request.setup, request.tier) == ("pal-mnk-ber", 50, "OGR", "tank", "dw", 4)
    assert (request.evidence, request.buffs, request.reincarnations, request.backstab, request.deity) == ("wiki", "group+haste", 0, None, None)
    assert (request.budget_ms, request.expect_release) == (60000, "data-2026-11-24")
    assert dict(request.weights.multipliers) == {"AC": 2} and dict(request.weights.custom) == {"ATK": 3} and request.weights.regen_t is None
    with pytest.raises(AttributeError):
        request.tier = 5
    assert parse_request(VALID) == request


def test_what_a_request_may_leave_out_has_a_default():
    request = parse_request(MINIMAL)
    assert (request.reincarnations, request.backstab, request.deity, request.weights, request.budget_ms, request.expect_release) == (0, None, None, None, 60000, None)


def test_a_whole_number_may_be_written_with_a_point_as_the_browser_reads_it_and_a_bool_is_no_number():
    assert parse_request({**VALID, "level": 50.0, "tier": 4.0, "reincarnations": 3.0, "budget_ms": 1000.0}).tier == 4
    refused(VALID, "bad-tier", tier=True)
    refused(VALID, "bad-level", level=True)


@pytest.mark.parametrize("buffs", ["own", "group", "group+enchanter", "raid", "own+haste", "group+haste", "group+enchanter+haste", "raid+haste"])
def test_the_eight_buff_keys_are_accepted(buffs):
    assert parse_request({**VALID, "buffs": buffs}).buffs == buffs


def test_the_most_a_request_may_ask_is_accepted():
    request = parse_request({**ROGUE, "tier": 10, "reincarnations": 49, "budget_ms": 60000, "deity": "x" * 40, "level": 100})
    assert (request.tier, request.reincarnations, request.deity, request.level) == (10, 49, "x" * 40, 100)
    assert parse_request({**MINIMAL, "tier": 0, "budget_ms": 1, "reincarnations": 0}).budget_ms == 1


def test_a_request_is_written_as_the_document_it_was_read_from():
    for document in (VALID, ROGUE, MINIMAL, {**VALID, "deity": "The Tribunal", "reincarnations": 7, "weights": {"regenT": 5}}):
        request = parse_request(document)
        assert parse_request(request.to_document()) == request
        assert json.loads(json.dumps(request.to_document())) == request.to_document()
    assert parse_request(MINIMAL).to_document()["weights"] is None


# ---- every limit, refused with its code ---------------------------------------------------------------------------------------

LIMITS = [
    ("trio", "PAL-MNK-BER"), ("trio", "pal-mnk"), ("trio", "pal_mnk_ber"), ("trio", "pal-mnk-ber\n"), ("trio", 3), ("trio", None), ("trio", ""), ("trio", "pal-mnk-ber-war"),
    ("level", 0), ("level", 101), ("level", 50.5), ("level", "50"), ("level", None), ("level", -1), ("level", float("nan")), ("level", float("inf")),
    ("race", 5), ("race", ""), ("race", "x" * 41), ("race", "../etc"), ("race", " OGR"), ("race", "OGR;"), ("race", None),
    ("role", "wizard"), ("role", 3), ("role", None), ("role", "TANK"), ("role", ""),
    ("setup", "bow"), ("setup", "best"), ("setup", "1h"), ("setup", 2), ("setup", None),
    ("tier", -1), ("tier", 12), ("tier", 4.5), ("tier", "4"), ("tier", None), ("tier", float("nan")),
    ("evidence", "all"), ("evidence", "Wiki"), ("evidence", None), ("evidence", 1),
    ("buffs", "party"), ("buffs", "own+haste+haste"), ("buffs", "OWN"), ("buffs", "own "), ("buffs", ""), ("buffs", None), ("buffs", ["own"]),
    ("reincarnations", -1), ("reincarnations", 50), ("reincarnations", 1.5), ("reincarnations", True), ("reincarnations", "1"), ("reincarnations", None),
    ("backstab", "off"), ("backstab", "ANY"), ("backstab", 1), ("backstab", True), ("backstab", ""),
    ("deity", ""), ("deity", 5), ("deity", "x" * 41), ("deity", "a/b"), ("deity", " Marr"), ("deity", "http://x"),
    ("budget_ms", 0), ("budget_ms", 60001), ("budget_ms", -5), ("budget_ms", 1.5), ("budget_ms", True), ("budget_ms", "1000"), ("budget_ms", None), ("budget_ms", 300000),
    ("expect_release", "data-2026-1-1"), ("expect_release", 5), ("expect_release", "x"), ("expect_release", "data-2026-11-24 "), ("expect_release", ""),
]  # fmt: skip


@pytest.mark.parametrize(("field", "value"), LIMITS, ids=[f"{field}={value!r}"[:40] for field, value in LIMITS])
def test_a_value_outside_a_limit_is_refused_with_the_code_of_its_field(field, value):
    error = refused(VALID, "bad-" + field.replace("_ms", "").replace("_", "-"), **{field: value})
    assert error.field == field and error.status == 400


def test_the_reincarnations_done_at_level_55_are_a_second_count_with_the_limits_of_the_first_and_its_own_field():
    """A developer's statement: a reincarnation at level 55 gives 11 points of cap, one at level 50 gives 10, so the request has two counts. Left out it is 0, and a request with both at 0 is the request it was."""
    request = parse_request({**VALID, "reincarnations": 2, "reincarnations_55": 1})
    assert (request.reincarnations, request.reincarnations_55) == (2, 1) and parse_request(request.to_document()) == request
    assert parse_request(VALID).reincarnations_55 == 0 and parse_request({**VALID, "reincarnations_55": 0}) == parse_request(VALID)
    for bad in (-1, 50, 1.5, True, "1", None):
        error = refused(VALID, "bad-reincarnations", reincarnations_55=bad)
        assert error.field == "reincarnations_55" and error.status == 400


@pytest.mark.parametrize("field", ["trio", "level", "race", "role", "setup", "tier", "evidence", "buffs"])
def test_a_choice_that_is_missing_is_refused_with_the_code_of_its_field(field):
    document = {key: value for key, value in VALID.items() if key != field}
    with pytest.raises(RequestError) as caught:
        parse_request(document)
    assert caught.value.code == f"bad-{field}" and "no " + field in caught.value.message


def test_a_field_that_is_not_in_the_protocol_is_refused_and_its_name_is_not_repeated_unless_it_is_plain():
    error = refused(VALID, "bad-request", nonsense=1)
    assert "nonsense" in error.message
    odd = refused(VALID, "bad-request", **{"x‮<script>": 1})
    assert "<script>" not in odd.message and "?" in odd.message
    refused(VALID, "bad-request", scenario={})
    refused(VALID, "bad-request", mode="best-kit")


@pytest.mark.parametrize("document", [None, [], "a", 3, [VALID], True])
def test_a_request_that_is_not_an_object_is_refused(document):
    refused(document, "bad-request")


def test_a_backstab_weapon_can_only_be_asked_for_a_trio_with_a_rogue():
    assert parse_request(ROGUE).backstab == "any" and parse_request({**ROGUE, "backstab": "main"}).backstab == "main"
    assert parse_request({**VALID, "trio": "war-mnk-rog", "backstab": None}).backstab is None
    refused(VALID, "bad-backstab", backstab="any")
    refused(VALID, "bad-backstab", backstab="main")


# ---- the weights ------------------------------------------------------------------------------------------------------------

WEIGHTS = [
    [], 3, "x", True, {"extra": 1}, {"multiplier": {"AC": 2}}, {"multipliers": []}, {"multipliers": 3}, {"custom": "x"},
    {"multipliers": {"NOPE": 2}}, {"multipliers": {"ac": 2}}, {"multipliers": {"AC": 3}}, {"multipliers": {"AC": 0}}, {"multipliers": {"AC": 1.5}},
    {"multipliers": {"AC": "2"}}, {"multipliers": {"AC": True}}, {"multipliers": {"AC": None}}, {"multipliers": {"AC": float("nan")}},
    {"multipliers": {"AC": 2.0000001}}, {"multipliers": {"__proto__": 2}}, {"multipliers": {"A" * 41: 2}},
    {"custom": {"XYZ": 1}}, {"custom": {"HP": -1}}, {"custom": {"HP": 1001}}, {"custom": {"HP": "3"}}, {"custom": {"HP": True}}, {"custom": {"HP": None}},
    {"custom": {"HP": float("inf")}}, {"custom": {"HP": float("nan")}}, {"custom": {"HP": 1.2345678}}, {"custom": {"HP": 1e-7}}, {"custom": {"HP": 5e-324}},
    {"custom": {"hp": 1}}, {"custom": {"SV_ACID": 1}}, {"custom": {"constructor": 1}},
    {"regenT": 61}, {"regenT": -1}, {"regenT": "5"}, {"regenT": True}, {"regenT": float("nan")}, {"regenT": float("inf")}, {"regenT": 1e-100}, {"regenT": 5.5555555},
    {"multipliers": {f"G{n}": 2 for n in range(33)}}, {"custom": {f"C{n}": 1 for n in range(33)}},
]  # fmt: skip


@pytest.mark.parametrize("weights", WEIGHTS, ids=[json.dumps(w, default=str)[:50] for w in WEIGHTS])
def test_weights_outside_the_limits_of_the_protocol_and_the_rules_are_refused(weights):
    error = refused(VALID, "bad-weights", weights=weights)
    assert error.field == "weights" and error.status == 400


@pytest.mark.parametrize(
    "weights",
    [
        {}, {"multipliers": {}}, {"multipliers": {"AC": 1}}, {"multipliers": {"AC": 0.5, "MANA": 2, "ATK+HASTE": 2, "SV": 0.5, "regen": 1}},
        {"custom": {"HP": 0, "ATK": 1e-6, "DEX": 1000, "SV": 3, "SV_FIRE": 0.25, "CHA": 123.456}}, {"regenT": 0}, {"regenT": 60}, {"regenT": 59.5}, {"regenT": None},
        {"multipliers": {"AC": 2}, "custom": {"HP": 3}, "regenT": 10},
    ],
)  # fmt: skip
def test_weights_inside_the_limits_are_accepted(weights):
    assert parse_request({**VALID, "weights": weights}).weights is not None


def test_weights_that_are_the_roles_own_are_told_so():
    own = [{}, {"multipliers": {"AC": 1, "SV": 1}}, {"regenT": None}, {"multipliers": {}, "custom": {}, "regenT": None}]
    assert all(parse_request({**VALID, "weights": w}).weights.is_own for w in own)
    assert not any(parse_request({**VALID, "weights": w}).weights.is_own for w in ({"multipliers": {"AC": 2}}, {"custom": {"HP": 0}}, {"regenT": 0}))


# ---- the body ---------------------------------------------------------------------------------------------------------------


def test_a_body_of_json_is_read_as_the_document_it_holds():
    assert parse_body(json.dumps(VALID).encode()) == parse_request(VALID)
    assert parse_body(json.dumps({**VALID, "deity": "The Tribunal"}, ensure_ascii=False).encode("utf-8")).deity == "The Tribunal"


@pytest.mark.parametrize(
    "body",
    [b"", b"{", b"not json", b"\xff\xfe", b'{"trio": "pal-mnk-ber", "trio": "pal-mnk-ber"}', b"[" * 15000, b'{"a":' * 3000, b"\x00"],
    ids=["empty", "open", "text", "not-utf8", "duplicate-key", "deep-list", "deep-object", "nul"],
)
def test_a_body_that_is_not_json_is_refused_as_such(body):
    with pytest.raises(RequestError) as caught:
        parse_body(body)
    assert caught.value.code == "bad-json" and caught.value.status == 400


def test_a_body_past_the_limit_is_refused_before_it_is_read():
    with pytest.raises(RequestError) as caught:
        parse_body(b" " * (schema.MAX_BODY_BYTES + 1))
    assert caught.value.code == "too-large" and caught.value.status == 413
    assert parse_body(json.dumps(VALID).encode() + b" " * 1000) == parse_request(VALID)


def test_the_constants_of_json_that_are_no_numbers_read_as_numbers_that_a_field_refuses():
    body = json.dumps(VALID).replace('"tier": 4', '"tier": NaN').encode()
    with pytest.raises(RequestError) as caught:
        parse_body(body)
    assert caught.value.code == "bad-tier"
    body = json.dumps(VALID).replace('"AC": 2', '"AC": Infinity').encode()
    with pytest.raises(RequestError) as caught:
        parse_body(body)
    assert caught.value.code == "bad-weights"


def test_a_refusal_never_repeats_what_the_request_held():
    for field, value in (("race", "SECRET-RACE;drop"), ("deity", "SECRET DEITY/x"), ("expect_release", "SECRET"), ("buffs", "SECRET-buffs"), ("role", "SECRET-role")):
        error = refused(VALID, "bad-" + field.replace("_", "-"), **{field: value})
        assert "SECRET" not in error.message and "SECRET" not in str(error) and "SECRET" not in repr(error)
    error = refused(VALID, "bad-weights", weights={"multipliers": {"SECRET": 2}})
    assert "SECRET" not in error.message and "SECRET" not in repr(error)


# ---- the codes ----------------------------------------------------------------------------------------------------------------


def test_every_code_has_a_status_and_a_words_and_the_two_are_stable():
    assert schema.STATUS["bad-json"] == schema.STATUS["bad-tier"] == 400
    assert schema.STATUS["unknown-trio"] == 404 and schema.STATUS["release-changed"] == 409 and schema.STATUS["busy"] == 503 and schema.STATUS["no-piercer"] == 422
    assert schema.STATUS["too-large"] == 413 and schema.STATUS["internal"] == 500
    assert set(schema.STATUS) == set(schema.CODES)
    assert all(code == code.lower() and " " not in code for code in schema.CODES)
    for field in ("trio", "level", "race", "role", "setup", "tier", "evidence", "buffs", "reincarnations", "backstab", "deity", "weights", "budget", "expect-release"):
        assert f"bad-{field}" in schema.CODES, field
