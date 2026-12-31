"""The profile of a player who has reincarnated, and the profile with the weights of a request: the two ways a view differs from the role's own.

``Profile.reincarnations`` is a field (the evaluator and the builder read it), left out of the profile's JSON when it is 0, so that the text and the hash of every profile that has none are what they
were. ``make_profile`` takes the count, and ``with_weights`` composes the sliders, the custom weights and the regen window of a request on the profile's own weights, as the browser's engine does.

Every name here is invented; the races, classes and trios are public game terms.
"""

import dataclasses
import json
from pathlib import Path

import pytest

import frozen
from trioforge.model import formulas as fm
from trioforge.model import roles
from trioforge.model.items import SLOT_INSTANCES
from trioforge.model.profile import Profile, make_profile, with_weights

REPO = Path(__file__).resolve().parents[2]
TABLES = frozen.tables()  # (these tests state facts of level 50: the frozen world's tables)
TRIO = ("PAL", "MNK", "BER")
BRUTE = REPO / "fixtures" / "parity" / "brute"


def made(**more):
    return make_profile("OGR", TRIO, 50, "tank", None, None, TABLES, **more)


# ---- reincarnations ---------------------------------------------------------------------------------------------------------


def test_a_profile_has_no_reincarnation_unless_it_is_given_some():
    assert made().reincarnations == 0
    assert made(reincarnations=0) == made()
    assert made(reincarnations=7).reincarnations == 7
    assert "reincarnations" in {field.name for field in dataclasses.fields(Profile)}
    assert [field.name for field in dataclasses.fields(Profile)[-2:]] == ["reincarnations", "reincarnations_55"], "the two counts come last, with a default of 0 (the second is the ones done at level 55)"
    assert made(reincarnations_55=2).reincarnations_55 == 2 and made(reincarnations_55=0) == made()


def test_the_json_of_a_profile_with_none_is_what_it_always_was_and_a_count_is_in_it_when_there_is_one():
    plain = made()
    assert "reincarnations" not in plain.to_dict() and "reincarnations" not in json.loads(plain.to_json())
    raised = made(reincarnations=3)
    assert raised.to_dict()["reincarnations"] == 3 and list(raised.to_dict())[-1] == "reincarnations"
    assert raised.to_json() != plain.to_json() and hash(raised) != hash(plain)
    assert Profile.from_json(raised.to_json()) == raised and Profile.from_dict(raised.to_dict()) == raised
    assert Profile.from_dict(plain.to_dict()) == plain and Profile.from_dict(plain.to_dict()).reincarnations == 0


@pytest.mark.parametrize("name", ["brute-000", "brute-014", "brute-026", "brute-1000"])
def test_the_text_and_the_hash_of_a_committed_profile_are_unchanged(name):
    """The profiles of the committed parity fixtures were written before the field was there: read and written again they are the same text, and so the same hash."""
    document = json.loads((BRUTE / f"{name}.json").read_text(encoding="utf-8"))["inputs"]["profile"]
    profile = Profile.from_dict(document)
    assert profile.to_json() == json.dumps(document, separators=(",", ":"))
    assert profile.reincarnations == 0


@pytest.mark.parametrize("bad", [-1, 1.5, True, None, "1"])
def test_a_count_that_is_not_a_whole_number_from_0_is_refused(bad):
    with pytest.raises(ValueError, match="reincarnations"):
        made(reincarnations=bad)
    with pytest.raises(ValueError, match="reincarnations"):
        dataclasses.replace(made(), reincarnations=bad)


def test_the_evaluator_and_the_builder_read_the_count_of_the_profile():
    profile = made(reincarnations=16)
    assert profile.eval_profile.reincarnations == 16
    assert dataclasses.replace(made(), reincarnations=16) == profile
    assert fm.compile_profile(made()).reincarnations == 0
    worn = [None] * len(SLOT_INSTANCES)
    raised = dataclasses.replace(made(), naked={**made().naked, "STR": 600})
    soft = dataclasses.replace(raised, reincarnations=16)
    assert fm.evaluate(soft.eval_profile, worn, {}).totals["attributes"]["STR"] == 600
    assert fm.evaluate(soft.eval_profile, worn, {}).F > fm.evaluate(raised.eval_profile, worn, {}).F, "a stat past 510 counts a fifth of what is past it once the player has reincarnated"


# ---- the weights of a request -----------------------------------------------------------------------------------------------


def test_no_weights_and_the_roles_own_weights_are_the_profile_itself():
    base = made()
    assert with_weights(base) is base
    assert with_weights(base, {}, {}, None) is base
    assert with_weights(base, {group: 1 for group in roles.WEIGHT_GROUPS}) is base


def test_with_weights_composes_what_weights_override_makes_on_the_weights_of_the_profile():
    base = made()
    got = with_weights(base, {"AC": 2, "SV": 0.5}, {"ATK": 3}, 10)
    want = roles.weights_override(base.weights, {"AC": 2, "SV": 0.5}, {"ATK": 3}, 10, mana_reachable=bool(base.pools["MANA"]))
    assert dict(got.weights) == {key: want[key] for key in want} and got.weights != base.weights
    assert dataclasses.replace(got, weights=base.weights) == base, "nothing but the weights moves"
    assert Profile.from_json(got.to_json()) == got


def test_a_trio_with_no_mana_pool_has_no_weight_on_mana_whatever_the_request_says():
    caster_free = make_profile("OGR", ("WAR", "ROG", "BER"), 50, "tank", None, None, TABLES)
    assert not caster_free.pools["MANA"]
    got = with_weights(caster_free, {"MANA": 2}, {"MANA": 40})
    assert got.weights["MANA"] == 0 and got.weights["MANAREG"] == 0


@pytest.mark.parametrize(
    ("args", "word"),
    [
        (({"NOPE": 2},), "slider group"),
        (({"AC": 3},), "multiplier"),
        (({"AC": 1, "mana": 2},), "slider group"),
        (({}, {"NOPE": 1}), "custom weight"),
        (({}, {"ATK": -1}), "custom weight"),
        (({}, {"ATK": 1001}), "custom weight"),
        (({}, {}, 61), "regen_T"),
        (({}, {}, -1), "regen_T"),
    ],
)
def test_weights_the_rules_do_not_have_are_refused_even_at_the_roles_own_position(args, word):
    with pytest.raises(ValueError, match=word):
        with_weights(made(), *args)
