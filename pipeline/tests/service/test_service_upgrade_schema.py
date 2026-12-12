"""The request of the Upgrade answers (``POST /v1/upgrade``): the farm path, the best sets and Every slot, with the limits of the browser's protocol (``engine/protocol.js``).

A request names a ``mode``, the ``trio`` and ``level``, the ``scenario`` (a race, a role, a buff set, an evidence level, a weapon setup and perhaps a deity and a number of reincarnations; never a tier or a backstab weapon:
the best kit has them), what the visitor owns (``owned``: at most 1,000 entries ``[ident, count]``, an ident being ``key@tier``, a count from 1 to 99), a ``tier_mode`` and what the mode needs: ``steps`` (1 to 8) for the farm
path, ``k`` (2 or 3) for the best sets, and for Every slot the ``limit`` of swaps for a place (1 to 10, 3 unless it is given) and, together, a ``kit`` of 22 places and the ``buffs`` it is valued with (both left out: the kit of
Equip now). Every limit is refused with its stable code, and nothing of the request is repeated in the refusal.
"""

from __future__ import annotations

import json

import pytest

from trioforge.service import schema
from trioforge.service.schema import RequestError, parse_upgrade_body, parse_upgrade_request

SCENARIO = {"race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki", "setup": "dw"}
OWNED = [["w80158@0", 1], ["w90003@4", 2], ["r12-ab@10", 99]]
FARM = {"mode": "farm-path", "trio": "pal-mnk-ber", "level": 50, "scenario": SCENARIO, "owned": OWNED, "tier_mode": {"mode": "ready4"}, "steps": 8, "weights": {"multipliers": {"AC": 2}}, "budget_ms": 30000}
SETS = {"mode": "best-sets", "trio": "pal-mnk-ber", "level": 50, "scenario": SCENARIO, "owned": OWNED, "tier_mode": {"mode": "arrives", "D": 3}, "k": 3}
KIT = [None, "w90003@4", "w90003@4", *([None] * 19)]
SLOTS = {"mode": "every-slot", "trio": "pal-mnk-ber", "level": 50, "scenario": SCENARIO, "owned": OWNED, "tier_mode": {"mode": "fixed", "N": 6}, "limit": 5, "kit": KIT, "buffs": [3, 19, 1453]}


def refused(document, code, **more):
    with pytest.raises(RequestError) as caught:
        parse_upgrade_request({**document, **more} if isinstance(document, dict) else document)
    assert caught.value.code == code, caught.value
    return caught.value


def without(document, *names):
    return {key: value for key, value in document.items() if key not in names}


# ---- what is accepted ---------------------------------------------------------------------------------------------------------


def test_a_request_of_each_mode_inside_every_limit_is_one_frozen_record():
    farm = parse_upgrade_request(FARM)
    assert (farm.mode, farm.trio, farm.level, farm.race, farm.role, farm.buffs, farm.evidence, farm.setup, farm.steps, farm.k) == ("farm-path", "pal-mnk-ber", 50, "OGR", "tank", "own", "wiki", "dw", 8, None)
    assert farm.owned == (("w80158@0", 1), ("w90003@4", 2), ("r12-ab@10", 99)) and dict(farm.tier_mode) == {"mode": "ready4"}
    assert dict(farm.weights.multipliers) == {"AC": 2} and farm.budget_ms == 30000 and (farm.deity, farm.reincarnations, farm.expect_release) == (None, 0, None)
    sets = parse_upgrade_request(SETS)
    assert (sets.mode, sets.k, sets.steps, dict(sets.tier_mode)) == ("best-sets", 3, None, {"mode": "arrives", "D": 3}) and sets.budget_ms == 60000
    slots = parse_upgrade_request(SLOTS)
    assert (slots.limit, slots.kit, slots.kit_buffs, dict(slots.tier_mode)) == (5, tuple(KIT), (3, 19, 1453), {"mode": "fixed", "N": 6})
    with pytest.raises(AttributeError):
        farm.steps = 3


def test_what_a_request_may_leave_out_has_a_default():
    slots = parse_upgrade_request(without(SLOTS, "limit", "kit", "buffs"))
    assert (slots.limit, slots.kit, slots.kit_buffs) == (3, None, None)
    assert parse_upgrade_request({**FARM, "owned": []}).owned == ()
    assert parse_upgrade_request(without(FARM, "weights", "budget_ms")).weights is None


def test_the_scenario_may_name_a_deity_and_reincarnations_as_the_browsers_does():
    request = parse_upgrade_request({**FARM, "scenario": {**SCENARIO, "deity": "The Tribunal", "reincarnations": 7}})
    assert (request.deity, request.reincarnations) == ("The Tribunal", 7)


@pytest.mark.parametrize("document", [FARM, SETS, SLOTS, {**FARM, "scenario": {**SCENARIO, "deity": "x", "reincarnations": 49}}, without(SLOTS, "kit", "buffs", "limit")])
def test_a_request_is_written_as_the_document_it_was_read_from(document):
    request = parse_upgrade_request(document)
    assert parse_upgrade_request(request.to_document()) == request
    assert json.loads(json.dumps(request.to_document())) == request.to_document()


# ---- every limit, refused with its code ---------------------------------------------------------------------------------------

BAD_MODES = [None, "", "best-kit", "equip-now", "Farm-Path", "farm_path", 3, ["farm-path"]]
BAD_OWNED = [
    ("a list of 1,001 entries", [[f"w{n + 1}@0", 1] for n in range(1001)]),
    ("not a list", "w1@0"), ("not a list", {"w1@0": 1}), ("an entry that is no pair", [["w1@0"]]), ("an entry of three", [["w1@0", 1, 2]]), ("an entry that is a text", ["w1@0"]),
    ("no tier", [["w1", 1]]), ("a tier above 11", [["w1@12", 1]]), ("a tier below 0", [["w1@-1", 1]]), ("a tier written with a zero", [["w1@04", 1]]), ("a key with a leading zero", [["w01@0", 1]]),
    ("a key that is nothing", [["@0", 1]]), ("a key of the wrong shape", [["x1@0", 1]]), ("two keys", [["w1@w2@0", 1]]), ("an ident that is long", [["r" + "a" * 120 + "@0", 1]]),
    ("a number for an ident", [[5, 1]]), ("a null ident", [[None, 1]]), ("a bad character", [["w1@0 ", 1]]), ("a newline", [["w1@0\n", 1]]),
    ("a count of 0", [["w1@0", 0]]), ("a count of 100", [["w1@0", 100]]), ("a negative count", [["w1@0", -1]]), ("a count with a fraction", [["w1@0", 1.5]]), ("a count that is text", [["w1@0", "1"]]), ("a bool count", [["w1@0", True]]),
    ("a null count", [["w1@0", None]]), ("an ident twice", [["w1@0", 1], ["w1@0", 2]]), ("a NaN count", [["w1@0", float("nan")]]),
]  # fmt: skip


@pytest.mark.parametrize("mode", BAD_MODES, ids=[repr(mode) for mode in BAD_MODES])
def test_a_mode_that_is_none_of_the_three_is_refused(mode):
    refused(FARM, "bad-mode", mode=mode)


def test_a_request_with_no_mode_is_refused_as_such():
    error = refused(without(FARM, "mode"), "bad-mode")
    assert error.field == "mode" and error.status == 400


@pytest.mark.parametrize(("what", "owned"), BAD_OWNED, ids=[what for what, _ in BAD_OWNED])
def test_an_owned_set_outside_the_limits_of_the_protocol_is_refused_with_bad_owned(what, owned):
    error = refused(FARM, "bad-owned", owned=owned)
    assert error.field == "owned" and error.status == 400


def test_the_most_an_owned_set_may_have_is_a_thousand_entries_and_the_biggest_idents_and_counts():
    assert len(parse_upgrade_request({**FARM, "owned": [[f"w{n + 1}@{n % 11}", 99] for n in range(1000)]}).owned) == 1000
    assert parse_upgrade_request({**FARM, "owned": [["w999999999999999@10", 1], ["r" + "a" * 99 + "@0", 1], ["r0-a@3", 99]]}).owned[0][0] == "w999999999999999@10"


@pytest.mark.parametrize("tier_mode", [None, [], "ready4", {}, {"mode": "sometimes"}, {"mode": "ready4", "D": 1}, {"mode": "arrives"}, {"mode": "arrives", "D": 5}, {"mode": "arrives", "D": -1}, {"mode": "arrives", "D": 1.5},
                                       {"mode": "arrives", "D": True}, {"mode": "arrives", "N": 1}, {"mode": "fixed"}, {"mode": "fixed", "N": 12}, {"mode": "fixed", "N": -1}, {"mode": "fixed", "N": "6"}, {"mode": "fixed", "N": 6, "D": 1}, {"mode": 4}])  # fmt: skip
def test_a_tier_mode_outside_the_limits_is_refused(tier_mode):
    error = refused(FARM, "bad-tier-mode", tier_mode=tier_mode)
    assert error.field == "tier_mode"


@pytest.mark.parametrize("tier_mode", [{"mode": "ready4"}, {"mode": "arrives", "D": 0}, {"mode": "arrives", "D": 4}, {"mode": "fixed", "N": 0}, {"mode": "fixed", "N": 10}, {"mode": "arrives", "D": 2.0}])
def test_every_tier_mode_inside_the_limits_is_accepted(tier_mode):
    assert dict(parse_upgrade_request({**FARM, "tier_mode": tier_mode}).tier_mode) == {**tier_mode, **({"D": int(tier_mode["D"])} if "D" in tier_mode else {})}


@pytest.mark.parametrize("steps", [0, 9, -1, 1.5, "8", True, None, float("nan"), 100])
def test_steps_of_a_farm_path_are_from_1_to_8(steps):
    assert refused(FARM, "bad-steps", steps=steps).field == "steps"


def test_steps_from_1_to_8_are_accepted_and_a_farm_path_has_to_have_them():
    assert [parse_upgrade_request({**FARM, "steps": steps}).steps for steps in range(1, 9)] == list(range(1, 9))
    assert refused(without(FARM, "steps"), "bad-steps").field == "steps"


@pytest.mark.parametrize("k", [1, 4, 0, -2, 2.5, "2", True, None, 3.0000001])
def test_the_size_of_a_best_set_is_2_or_3(k):
    assert refused(SETS, "bad-k", k=k).field == "k"


def test_a_size_of_2_and_3_is_accepted_and_the_best_sets_have_to_have_it():
    assert [parse_upgrade_request({**SETS, "k": k}).k for k in (2, 3, 3.0)] == [2, 3, 3]
    assert refused(without(SETS, "k"), "bad-k").field == "k"


@pytest.mark.parametrize("limit", [0, 11, -1, 1.5, "3", True, None])
def test_the_swaps_of_a_place_are_from_1_to_10(limit):
    assert refused(SLOTS, "bad-limit", limit=limit).field == "limit"


def test_the_swaps_a_place_lists_from_1_to_10_are_accepted():
    assert [parse_upgrade_request({**SLOTS, "limit": limit}).limit for limit in (1, 3, 10)] == [1, 3, 10]


BAD_KITS = [
    ("a kit of 21", {"kit": KIT[:21]}), ("a kit of 23", {"kit": [*KIT, None]}), ("not a list", {"kit": "w1@0"}), ("a place that is no ident", {"kit": [*KIT[:-1], "ring"]}),
    ("a place with a tier of 12", {"kit": [*KIT[:-1], "w3@12"]}), ("a number", {"kit": [*KIT[:-1], 5]}), ("an item worn that is not owned", {"kit": [*KIT[:-1], "w42@0"]}),
    ("an item worn more often than owned", {"kit": [*(["w80158@0"] * 2), *([None] * 20)]}), ("a kit with no buffs", {"buffs": None, "kit": KIT}), ("buffs with no kit", {"kit": None}),
    ("buffs that do not rise", {"buffs": [19, 3]}), ("a buff twice", {"buffs": [3, 3]}), ("a negative buff", {"buffs": [-1, 3]}), ("a buff that is text", {"buffs": ["3"]}), ("a buff with a fraction", {"buffs": [1.5]}),
    ("buffs that are no list", {"buffs": 3}), ("a thousand and one buffs", {"buffs": list(range(1001))}), ("a bool buff", {"buffs": [True]}),
]  # fmt: skip


@pytest.mark.parametrize(("what", "more"), BAD_KITS, ids=[what for what, _ in BAD_KITS])
def test_a_kit_and_buffs_outside_the_limits_are_refused_with_bad_kit(what, more):
    error = refused(SLOTS, "bad-kit", **more)
    assert error.status == 400 and error.field in ("kit", "buffs")


def test_the_kit_and_the_buffs_come_together_or_not_at_all():
    refused(without(SLOTS, "buffs"), "bad-kit")
    refused(without(SLOTS, "kit"), "bad-kit")
    assert parse_upgrade_request({**SLOTS, "kit": [None] * 22, "buffs": []}).kit_buffs == ()
    assert len(parse_upgrade_request({**SLOTS, "buffs": list(range(1000))}).kit_buffs) == 1000


def test_an_item_the_kit_wears_may_be_worn_as_often_as_it_is_owned_and_no_more():
    wears_twice = [*(["w90003@4"] * 2), *([None] * 20)]
    assert parse_upgrade_request({**SLOTS, "kit": wears_twice}).kit[0] == "w90003@4"
    refused(SLOTS, "bad-kit", kit=[*(["w90003@4"] * 3), *([None] * 19)])


# ---- the scenario, the weights and the rest -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("race", "x" * 41, "bad-race"), ("race", 5, "bad-race"), ("role", "wizard", "bad-role"), ("setup", "bow", "bad-setup"), ("evidence", "all", "bad-evidence"), ("buffs", "party", "bad-buffs"),
        ("deity", "", "bad-deity"), ("deity", "a/b", "bad-deity"), ("reincarnations", 50, "bad-reincarnations"), ("reincarnations", -1, "bad-reincarnations"), ("reincarnations", True, "bad-reincarnations"),
    ],
)  # fmt: skip
def test_a_choice_of_the_scenario_outside_its_limit_is_refused_with_the_code_of_best_kit_and_names_the_field_in_the_scenario(field, value, code):
    error = refused(FARM, code, scenario={**SCENARIO, field: value})
    assert error.field == f"scenario.{field}"


@pytest.mark.parametrize("field", ["race", "role", "buffs", "evidence", "setup"])
def test_a_choice_of_the_scenario_that_is_missing_is_refused(field):
    error = refused(FARM, f"bad-{field}", scenario=without(SCENARIO, field))
    assert error.field == f"scenario.{field}"


@pytest.mark.parametrize("scenario", [None, [], "ogr", 3, {**SCENARIO, "tier": 4}, {**SCENARIO, "options": {}}, {**SCENARIO, "mode": "dw"}])
def test_a_scenario_that_is_not_one_is_refused(scenario):
    assert refused(FARM, "bad-scenario", scenario=scenario).field == "scenario"
    refused(without(FARM, "scenario"), "bad-scenario")


def test_a_backstab_weapon_is_the_best_kits_and_an_upgrade_cannot_ask_for_one():
    error = refused({**FARM, "trio": "war-mnk-rog"}, "bad-backstab", scenario={**SCENARIO, "backstab": "any"})
    assert "best kit" in error.message and error.field == "scenario.backstab"


@pytest.mark.parametrize(
    "field",
    ["tier", "k", "limit", "kit", "buffs", "options", "candidates", "owned_set", "equip", "scenario_extra"],
)
def test_a_field_the_mode_does_not_have_is_refused(field):
    error = refused(FARM, "bad-request", **{field: 1})
    assert field in error.message


def test_a_farm_path_has_no_size_and_the_best_sets_have_no_steps_and_neither_has_a_kit():
    refused(FARM, "bad-request", k=2)
    refused(SETS, "bad-request", steps=3)
    refused(SETS, "bad-request", kit=KIT, buffs=[])
    refused(SLOTS, "bad-request", steps=3)
    refused(SLOTS, "bad-request", k=2)


@pytest.mark.parametrize(
    ("more", "code"),
    [
        ({"trio": "PAL-MNK-BER"}, "bad-trio"), ({"level": 0}, "bad-level"), ({"level": 101}, "bad-level"), ({"budget_ms": 0}, "bad-budget"), ({"budget_ms": 60001}, "bad-budget"),
        ({"expect_release": "data-26"}, "bad-expect-release"), ({"weights": {"multipliers": {"AC": 3}}}, "bad-weights"), ({"weights": []}, "bad-weights"),
    ],
)  # fmt: skip
def test_the_trio_the_level_the_weights_the_budget_and_the_release_are_held_to_the_limits_of_the_best_kit(more, code):
    refused(FARM, code, **more)


@pytest.mark.parametrize("document", [None, [], "farm-path", 3, [FARM]])
def test_a_request_that_is_not_an_object_is_refused(document):
    refused(document, "bad-request")


def test_a_refusal_never_repeats_what_the_request_held():
    for more, code in (
        ({"owned": [["w1@0SECRET", 1]]}, "bad-owned"), ({"scenario": {**SCENARIO, "race": "SECRET;drop"}}, "bad-race"), ({"tier_mode": {"mode": "SECRET"}}, "bad-tier-mode"),
        ({"mode": "SECRET"}, "bad-mode"), ({"SECRET;": 1}, "bad-request"), ({"scenario": {**SCENARIO, "SECRET;": 1}}, "bad-scenario"),
    ):
        error = refused(FARM, code, **more)
        assert "SECRET" not in error.message and "SECRET" not in repr(error) and "SECRET" not in str(error.field)


# ---- the body ---------------------------------------------------------------------------------------------------------------


def test_a_body_of_json_is_read_as_the_document_it_holds_and_a_thousand_owned_items_fit_in_it():
    big = {**FARM, "owned": [[f"w{n + 1}@10", 99] for n in range(1000)]}
    body = json.dumps(big).encode()
    assert schema.MAX_BODY_BYTES < len(body) <= schema.MAX_UPGRADE_BODY_BYTES
    assert len(parse_upgrade_body(body).owned) == 1000
    assert parse_upgrade_body(json.dumps(FARM).encode()) == parse_upgrade_request(FARM)


@pytest.mark.parametrize("body", [b"", b"{", b"not json", b"\xff\xfe", b'{"mode": "farm-path", "mode": "farm-path"}', b"[" * 15000])
def test_a_body_that_is_not_json_is_refused_as_such(body):
    with pytest.raises(RequestError) as caught:
        parse_upgrade_body(body)
    assert caught.value.code == "bad-json"


def test_a_body_past_the_limit_is_refused_before_it_is_read():
    with pytest.raises(RequestError) as caught:
        parse_upgrade_body(b" " * (schema.MAX_UPGRADE_BODY_BYTES + 1))
    assert caught.value.code == "too-large" and caught.value.status == 413


def test_the_new_codes_have_a_status_and_a_sentence():
    for code in ("bad-mode", "bad-scenario", "bad-owned", "unknown-item", "bad-tier-mode", "bad-steps", "bad-k", "bad-limit", "bad-kit"):
        assert code in schema.CODES and schema.STATUS[code] == 400 and schema.WORDS[code].endswith(".")
