"""The requests for the value of a kit (``POST /v1/kit/value``) and for the order of motes (``POST /v1/kit/motes``), with the limits of the browser's protocol (``engine/protocol.js``).

A kit request names a ``want`` (``value``, ``best_buffs`` or ``rates``), the ``trio`` and ``level``, the view (``race``, ``role``, ``buffs``, ``evidence``, and perhaps a ``deity`` and a number of ``reincarnations``)
and the ``kit``: 22 places in the order of a kit, each null or an item as ``key@tier`` (a tier from 0 to 10). ``value`` reads the setup from the kit's hands and takes no ``setup`` and no ``weights``; it may carry the
marker ``made_for`` of the Bow setup. ``best_buffs`` and ``rates`` take the ``setup`` of the view (required) and its ``weights``. The order of motes takes the same, and the ``chosen`` buffs it holds fixed (null: the best
ones of the kit are searched out first) and the ``motes`` to spend (null: every one that can be). Every limit is refused with its stable code, and nothing of the request is repeated in the refusal.
"""

from __future__ import annotations

import json

import pytest

from trioforge.service import schema
from trioforge.service.schema import RequestError, parse_kit_request

VIEW = {"trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "buffs": "group", "evidence": "wiki"}
KIT = [None, "w90003@4", "w90003@4", *([None] * 17), "w80988@4", "w80113@0"]
VALUE = {"want": "value", **VIEW, "kit": KIT}
BEST = {"want": "best_buffs", **VIEW, "setup": "dw", "kit": KIT, "weights": {"multipliers": {"AC": 2}}}
RATES = {"want": "rates", **VIEW, "setup": "1h-shield", "kit": KIT}
MOTES = {**VIEW, "setup": "dw", "kit": KIT, "chosen": [3, 19, 1453], "motes": 12}


def refused(document, code, *, motes=False, field=None, **more):
    with pytest.raises(RequestError) as caught:
        parse_kit_request({**document, **more} if isinstance(document, dict) else document, motes=motes)
    assert caught.value.code == code, caught.value
    if field is not None:
        assert caught.value.field == field
    return caught.value


def without(document, *names):
    return {key: value for key, value in document.items() if key not in names}


# ---- what is accepted ---------------------------------------------------------------------------------------------------------


def test_a_request_of_each_want_inside_every_limit_is_one_frozen_record():
    value = parse_kit_request(VALUE)
    assert (value.want, value.trio, value.level, value.race, value.role, value.buffs, value.evidence, value.kit) == ("value", "pal-mnk-ber", 50, "OGR", "tank", "group", "wiki", tuple(KIT))
    assert (value.setup, value.weights, value.made_for, value.deity, value.reincarnations, value.expect_release) == (None, None, None, None, 0, None)
    best = parse_kit_request(BEST)
    assert (best.want, best.setup, dict(best.weights.multipliers)) == ("best_buffs", "dw", {"AC": 2})
    assert parse_kit_request(RATES).setup == "1h-shield"
    motes = parse_kit_request(MOTES, motes=True)
    assert (motes.want, motes.setup, motes.chosen, motes.motes, motes.weights) == ("motes", "dw", (3, 19, 1453), 12, None)
    with pytest.raises(AttributeError):
        value.want = "rates"


def test_what_a_request_may_leave_out_has_a_default_and_a_null_is_as_good_as_leaving_it_out():
    motes = parse_kit_request(without(MOTES, "chosen", "motes"), motes=True)
    assert (motes.chosen, motes.motes) == (None, None)
    assert parse_kit_request({**MOTES, "chosen": None, "motes": None}, motes=True) == motes
    assert parse_kit_request({**VALUE, "deity": None, "reincarnations": 0, "made_for": None, "expect_release": None}) == parse_kit_request(VALUE)
    assert parse_kit_request({**MOTES, "chosen": []}, motes=True).chosen == ()
    assert parse_kit_request({**MOTES, "motes": 0}, motes=True).motes == 0


def test_a_view_may_name_a_deity_reincarnations_and_a_release_as_the_best_kit_does():
    request = parse_kit_request({**BEST, "deity": "The Tribunal", "reincarnations": 49, "expect_release": "data-2026-11-24"})
    assert (request.deity, request.reincarnations, request.expect_release) == ("The Tribunal", 49, "data-2026-11-24")
    assert parse_kit_request({**VALUE, "made_for": "ranged"}).made_for == "ranged"
    assert parse_kit_request({**VALUE, "reincarnations": 4.0}).reincarnations == 4  # (a whole number may be written with a point, as the browser reads it)


@pytest.mark.parametrize("document", [VALUE, BEST, RATES, {**VALUE, "made_for": "ranged", "deity": "x", "reincarnations": 7}, {**BEST, "weights": {"custom": {"HP": 3}, "regenT": 10}}])
def test_a_kit_request_is_written_as_the_document_it_was_read_from(document):
    request = parse_kit_request(document)
    assert parse_kit_request(request.to_document()) == request
    assert json.loads(json.dumps(request.to_document())) == request.to_document()


def test_an_order_of_motes_request_is_written_as_the_document_it_was_read_from():
    for document in (MOTES, without(MOTES, "chosen", "motes"), {**MOTES, "weights": {"multipliers": {"AC": 0.5}}, "chosen": []}):
        request = parse_kit_request(document, motes=True)
        assert "want" not in request.to_document()
        assert parse_kit_request(request.to_document(), motes=True) == request


def test_the_body_is_one_json_object_inside_the_limit():
    assert parse_kit_request(json.loads(json.dumps(VALUE))) == parse_kit_request(VALUE)
    assert schema.parse_kit_body(json.dumps(VALUE).encode()) == parse_kit_request(VALUE)
    assert schema.parse_kit_body(json.dumps(MOTES).encode(), motes=True) == parse_kit_request(MOTES, motes=True)
    for body in (b"{", b'{"a":1,"a":2}', b"\xff"):
        with pytest.raises(RequestError) as caught:
            schema.parse_kit_body(body)
        assert caught.value.code == "bad-json"
    for body in (b"[]", b"3", b"null", b'"value"', b"NaN"):
        with pytest.raises(RequestError) as caught:
            schema.parse_kit_body(body)
        assert caught.value.code == "bad-request"
    with pytest.raises(RequestError) as caught:
        schema.parse_kit_body(b" " * (schema.MAX_BODY_BYTES + 1))
    assert caught.value.code == "too-large"


# ---- every limit, refused with its code ---------------------------------------------------------------------------------------

BAD_KITS = [
    ("not a list", "w1@0"), ("not a list", {"0": "w1@0"}), ("a list of 21", [None] * 21), ("a list of 23", [None] * 23), ("an empty list", []),
    ("an ident that is no text", [5, *([None] * 21)]), ("a bool", [True, *([None] * 21)]), ("no tier", ["w1", *([None] * 21)]), ("a tier above 10", ["w1@11", *([None] * 21)]),
    ("a tier below 0", ["w1@-1", *([None] * 21)]), ("a tier with a zero in front", ["w1@04", *([None] * 21)]), ("a key with a zero in front", ["w01@0", *([None] * 21)]),
    ("a key of the wrong shape", ["x1@0", *([None] * 21)]), ("an ident that is long", ["r" + "a" * 120 + "@0", *([None] * 21)]), ("a newline", ["w1@0\n", *([None] * 21)]), ("an empty text", ["", *([None] * 21)]),
    ("a place that is an object", [{"key": "w1", "tier": 0}, *([None] * 21)]), ("a place that is a pair", [["w1", 0], *([None] * 21)]),
]  # fmt: skip


@pytest.mark.parametrize(("why", "kit"), BAD_KITS, ids=[why for why, _ in BAD_KITS])
def test_a_kit_that_is_not_22_places_of_null_or_an_ident_is_refused(why, kit):
    for document, motes in ((VALUE, False), (BEST, False), (MOTES, True)):
        refused(document, "bad-kit", motes=motes, field="kit", kit=kit)


def test_a_request_with_no_kit_is_refused_and_a_kit_of_nothing_is_not():
    refused(without(VALUE, "kit"), "bad-kit", field="kit")
    refused({**VALUE, "kit": None}, "bad-kit", field="kit")
    assert parse_kit_request({**VALUE, "kit": [None] * 22}).kit == (None,) * 22


@pytest.mark.parametrize("want", [None, "", "motes", "Value", "best-buffs", "rate", 3, ["value"], "value "])
def test_a_want_that_is_not_one_of_the_three_is_refused(want):
    refused(VALUE, "bad-want", field="want", want=want)
    refused(without(VALUE, "want"), "bad-want", field="want")


def test_the_order_of_motes_has_no_want_of_its_own_to_give():
    refused({**MOTES, "want": "motes"}, "bad-request", motes=True)


def test_each_want_takes_the_fields_it_reads_and_no_others():
    refused({**VALUE, "setup": "dw"}, "bad-request")  # (the value of a kit reads its setup from its hands, and takes no weights, no buffs to hold and no motes)
    refused({**VALUE, "weights": {"multipliers": {"AC": 2}}}, "bad-request")
    refused({**VALUE, "chosen": [1]}, "bad-request")
    refused({**VALUE, "motes": 3}, "bad-request")
    refused({**BEST, "made_for": "ranged"}, "bad-request")
    refused({**RATES, "chosen": [1]}, "bad-request")
    refused({**RATES, "motes": 3}, "bad-request")
    refused({**MOTES, "made_for": "ranged"}, "bad-request", motes=True)
    refused({**VALUE, "budget_ms": 1000}, "bad-request")  # (a kit is quick: it has no budget)
    refused({**VALUE, "tier": 4}, "bad-request")
    refused({**VALUE, "backstab": "any"}, "bad-request")
    refused({**VALUE, "owned": []}, "bad-request")


def test_a_refusal_for_a_field_that_is_not_allowed_names_nothing_of_it_but_a_plain_word():
    assert refused({**VALUE, "zzz": 1}, "bad-request").message.endswith("(zzz).")
    for name in ("<script>alert(1)</script>", "x" * 40, "a b"):
        assert refused({**VALUE, name: 1}, "bad-request").message.endswith("(?).")


def test_a_view_is_held_to_the_limits_of_the_best_kit():
    refused(VALUE, "bad-trio", field="trio", trio="PAL-MNK-BER")
    refused(VALUE, "bad-level", field="level", level=0)
    refused(VALUE, "bad-level", field="level", level=101)
    refused(VALUE, "bad-race", field="race", race="<b>x</b>")
    refused(VALUE, "bad-role", field="role", role="wizard")
    refused(VALUE, "bad-evidence", field="evidence", evidence="loose")
    refused(VALUE, "bad-buffs", field="buffs", buffs="party")
    refused(VALUE, "bad-deity", field="deity", deity="a;b")
    refused(VALUE, "bad-reincarnations", field="reincarnations", reincarnations=50)
    refused(VALUE, "bad-reincarnations", field="reincarnations", reincarnations=True)
    refused(VALUE, "bad-expect-release", field="expect_release", expect_release="2026-11-24")
    for name in ("trio", "level", "race", "role", "buffs", "evidence"):
        refused(without(VALUE, name), f"bad-{name}", field=name)


def test_a_setup_is_required_where_the_view_has_one_and_is_one_of_the_five():
    refused(without(BEST, "setup"), "bad-setup", field="setup")
    refused(without(RATES, "setup"), "bad-setup", field="setup")
    refused(without(MOTES, "setup"), "bad-setup", field="setup", motes=True)
    for bad in ("best", "DW", None, 2, ""):
        refused(BEST, "bad-setup", field="setup", setup=bad)


def test_the_weights_are_held_to_the_limits_of_the_best_kit():
    refused(BEST, "bad-weights", field="weights", weights={"multipliers": {"AC": 3}})
    refused(BEST, "bad-weights", field="weights", weights={"custom": {"HP": 1001}})
    refused(BEST, "bad-weights", field="weights", weights={"regenT": 61})
    refused(BEST, "bad-weights", field="weights", weights="own")
    refused(MOTES, "bad-weights", field="weights", motes=True, weights={"nope": 1})
    assert parse_kit_request({**BEST, "weights": None}).weights is None


@pytest.mark.parametrize("marker", ["dw", "Ranged", "", 3, True, ["ranged"], "ranged "])
def test_the_marker_of_the_bow_setup_is_ranged_or_nothing(marker):
    refused(VALUE, "bad-made-for", field="made_for", made_for=marker)


@pytest.mark.parametrize(
    "chosen",
    ["1453", {"1": 1}, [1, 1], [2, 1], [-1], [1.5], [True], ["1"], [None], [2**53], list(range(1001)), [1, [2]]],
    ids=["text", "object", "twice", "falling", "negative", "fraction", "bool", "text id", "null id", "above 2^53 - 1", "1,001 ids", "nested"],
)
def test_the_buffs_held_fixed_are_at_most_a_thousand_whole_ids_that_rise(chosen):
    refused(MOTES, "bad-chosen", field="chosen", motes=True, chosen=chosen)


def test_the_buffs_held_fixed_may_be_a_thousand_ids_and_the_largest_the_browser_holds_exactly():
    assert len(parse_kit_request({**MOTES, "chosen": list(range(1000))}, motes=True).chosen) == 1000
    assert parse_kit_request({**MOTES, "chosen": [2**53 - 1]}, motes=True).chosen == (2**53 - 1,)
    assert parse_kit_request({**MOTES, "chosen": [3.0, 19.0]}, motes=True).chosen == (3, 19)


@pytest.mark.parametrize("motes", [-1, 1.5, "3", True, [3], 2**53, float("inf"), float("nan")])
def test_the_motes_to_spend_are_a_whole_number_from_nothing(motes):
    refused({**MOTES, "motes": motes}, "bad-motes", field="motes", motes=True)


def test_the_new_codes_are_stable_words_with_a_status():
    for code in ("bad-want", "bad-made-for", "bad-chosen", "bad-motes", "timeout"):
        assert code in schema.CODES and schema.STATUS[code] in (400, 504) and schema.WORDS[code].endswith(".")
    assert schema.STATUS["timeout"] == 504
    assert set(schema.WORDS) == set(schema.STATUS)
