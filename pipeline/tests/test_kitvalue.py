"""The value of a kit that is given, with the best buffs it can have, what is left out and why, and the rates (``trioforge.kitvalue``): the parts of it that can be checked without the browser.

The browser's own code answers the same questions (``static/engine/kitvalue.js``) and Python is held to its answers in ``test_kit_reference.py``. What is checked here is what that cannot say: that the search for the
buffs is exact (it is held to a count of every legal choice), that it stops where it says it does, the hands, the reasons and the rates one by one on small kits, and the limits of what is given.
"""

from __future__ import annotations

import itertools
from fractions import Fraction

import pytest
from invented_catalog import inputs, write
from kit_reference_fixture import catalog as reference_catalog

from trioforge import kitvalue
from trioforge.kitvalue import BUFF_SEARCH_LIMIT, best_buffs, hands_of, rates_of, reason_of, value_kit
from trioforge.model import formulas as fm
from trioforge.model.buffs import COMPONENTS, Buff, BuffSet
from trioforge.model.items import SLOT_INSTANCES, at_tier
from trioforge.precompute import grid
from trioforge.solver.model import eval_buff_totals

PRIMARY, SECONDARY, RANGE = (SLOT_INSTANCES.index(name) for name in ("PRIMARY", "SECONDARY", "RANGE"))
PMB = ("PAL", "MNK", "BER")


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    """The reference catalog's items, and a context of PAL/MNK/BER over it that makes the eight buff sets."""
    import json

    from trioforge import upgrade

    path = write(tmp_path_factory.mktemp("kit-catalog"))
    path.write_bytes(json.dumps(reference_catalog(), sort_keys=True, separators=(",", ":")).encode("utf-8"))
    config = inputs(PMB, path)[0]
    ctx = grid.Context(config, buff_sets=grid.ALL_BUFFS)
    index = upgrade.catalog_index(json.loads(path.read_text(encoding="utf-8"))["items"])
    return ctx, index


def item(world, ident):
    ctx, index = world
    key, _, tier = ident.partition("@")
    return at_tier(dict(index[key]), int(tier), ctx.rules)


def kit(world, *worn):
    """The 22 places of a kit from ``(index of the place, ident)`` pairs."""
    made = [None] * len(SLOT_INSTANCES)
    for place, ident in worn:
        made[place] = item(world, ident)
    return made


def profile_of(world, race="OGR", role="tank", buffs="group", evidence="wiki", **more):
    return world[0].view_profile(race, role, buffs, evidence, None, **more)


# ---- the hands ---------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("main", "off", "setup", "refused"),
    [
        (None, None, "dw", ()),  # (nothing in the hands: dual wield, whose value is the same as any)
        ("w80988@4", None, "dw", ()),
        ("w80988@4", "w80113@0", "dw", ()),
        ("w80988@4", "w80583@4", "1h-shield", ()),
        ("w80524@4", None, "2h", ()),
        ("w80524@4", "w80583@4", "2h", (SECONDARY,)),  # (a two-hander leaves the off hand empty, a shield too)
        ("w80524@4", "w80113@0", "2h", (SECONDARY,)),
        ("w91201@4", None, "stick", ()),  # (an orb is no weapon: a hand that holds one makes it a stat stick)
        ("w80988@4", "w91201@4", "stick", ()),
        ("w91201@4", "w80583@4", "stick", ()),
        ("w91202@4", "w80113@0", "dw", (PRIMARY,)),  # (a thrown weapon is in no hand, in any setup: two settle at one refusal, and the earlier is dual wield)
        ("w91202@4", None, "dw", (PRIMARY,)),
    ],
)
def test_the_setup_is_read_from_the_hands_and_what_the_rules_refuse_there_is_named(world, main, off, setup, refused):
    worn = [(PRIMARY, main)] * (main is not None) + [(SECONDARY, off)] * (off is not None)
    assert hands_of(kit(world, *worn)) == (setup, refused)


def test_a_named_setup_is_taken_whatever_the_hands_hold(world):
    bow = kit(world, (PRIMARY, "w80988@4"), (SECONDARY, "w80113@0"), (RANGE, "w90038@4"))
    assert hands_of(bow, "ranged") == ("ranged", ())
    assert hands_of(kit(world, (PRIMARY, "w80524@4"), (SECONDARY, "w80583@4")), "ranged") == ("ranged", (SECONDARY,))
    assert hands_of(kit(world, (PRIMARY, "w91202@4")), "ranged") == ("ranged", (PRIMARY,))
    assert hands_of(kit(world, (PRIMARY, "w80988@4"), (SECONDARY, "w80113@0")), "2h") == ("2h", (PRIMARY, SECONDARY))  # (both hands refused, the main hand's first)


# ---- the reasons -------------------------------------------------------------------------------------------------------------


def test_the_reasons_a_place_is_left_out_come_in_the_order_slot_class_race_deity(world):
    trio = set(PMB)
    head = SLOT_INSTANCES.index("HEAD")
    assert reason_of(item(world, "w90001@4"), head, trio, "OGR", None) is None
    assert reason_of(item(world, "w90029@4"), head, trio, "OGR", None) == "slot"  # (a chest piece, in the head place)
    assert reason_of(item(world, "w90040@4"), head, trio, "OGR", None) == "class"  # (the Wizard's cap)
    assert reason_of(item(world, "w90040@4"), head, trio | {"WIZ"}, "OGR", None) is None
    feet = SLOT_INSTANCES.index("FEET")
    assert reason_of(item(world, "w90033@4"), feet, trio, "HUM", None) == "race"
    assert reason_of(item(world, "w90033@4"), feet, trio, "OGR", None) is None
    assert reason_of(item(world, "w90004@4"), head, trio, "OGR", None) == "deity"
    assert reason_of(item(world, "w90004@4"), head, trio, "OGR", "Tunare") == "deity"
    assert reason_of(item(world, "w90004@4"), head, trio, "OGR", "The Tribunal") is None
    # (an item that is wrong in several ways is told by the first: the place before the class, the class before the race, the race before the deity)
    assert reason_of(item(world, "w90040@4"), SLOT_INSTANCES.index("FEET"), trio, "OGR", None) == "slot"
    assert reason_of(item(world, "w90040@4"), head, trio, "OGR", None) == "class"


def test_an_any_place_takes_an_item_with_any_place_of_a_kit_and_a_range_item_stands_in_the_range_place(world):
    trio = set(PMB)
    for place in (SLOT_INSTANCES.index("ANY"), SLOT_INSTANCES.index("ANY") + 1):
        for ident in ("w90029@4", "w80631@4", "w80988@4", "w90038@4"):
            assert reason_of(item(world, ident), place, trio, "OGR", None) is None
    assert reason_of(item(world, "w90038@4"), RANGE, trio, "OGR", None) is None
    assert reason_of(item(world, "w90038@4"), SLOT_INSTANCES.index("HEAD"), trio, "OGR", None) == "slot"


# ---- the value of a kit ------------------------------------------------------------------------------------------------------


def places(world, *worn):
    return [(place, None if ident is None else item(world, ident)) for place, ident in worn]


def test_a_kit_is_valued_with_the_setup_of_its_hands_the_best_buffs_and_the_haste_it_counts(world):
    profile, buffset = profile_of(world), world[0].buffsets["group"]
    given = places(world, (0, "w90001@4"), (13, "w90029@4"), (PRIMARY, "w80988@4"), (SECONDARY, "w80113@0"), (2, "w90008@0"))
    found = value_kit(profile, buffset, given)
    worn = kit(world, *[(place, f"{vec.key}@{vec.tier}") for place, vec in given])
    assert (found.setup, found.counted, found.left, found.exact) == ("dw", 5, (), True)
    again = fm.evaluate_truthful(fm.compile_profile(profile), worn, eval_buff_totals(buffset.totals(found.buffs)), setup="dw")
    assert found.F == again.F and found.haste_assumed == int(again.totals["haste"]["counted"])
    assert found.buffs == tuple(sorted(found.buffs)) and found.evaluations > 1


def test_what_is_left_out_is_listed_by_place_and_does_not_count(world):
    profile, buffset = profile_of(world), world[0].buffsets["group"]
    given = places(world, (0, "w90040@4"), (13, "w90029@4"), (SLOT_INSTANCES.index("FEET"), "w90033@4"), (PRIMARY, "w80524@4"), (SECONDARY, "w80583@4"))
    found = value_kit(profile_of(world, race="HUM"), buffset, given)
    assert found.left == ((0, "class"), (SLOT_INSTANCES.index("FEET"), "race"), (SECONDARY, "hands"))
    assert (found.setup, found.counted) == ("2h", 2)
    only = value_kit(profile_of(world, race="HUM"), buffset, places(world, (13, "w90029@4"), (PRIMARY, "w80524@4")))
    assert found.F == only.F


def test_an_item_the_item_table_does_not_have_is_left_out_as_unknown(world):
    found = value_kit(profile_of(world), world[0].buffsets["own"], [(0, None), (13, item(world, "w90029@4"))])
    assert found.left == ((0, "unknown"),) and found.counted == 1


def test_an_item_the_held_list_keeps_out_is_left_out_as_held_and_counts_for_nothing(world):
    profile, buffset = profile_of(world), world[0].buffsets["group"]
    given = places(world, (0, "w90001@4"), (13, "w90029@4"), (PRIMARY, "w80988@4"))
    plain = value_kit(profile, buffset, given)
    assert plain.left == () and plain.counted == 3
    found = value_kit(profile, buffset, given, held=frozenset({"w90029"}))
    assert found.left == ((13, "held"),) and found.counted == 2
    assert found.F == value_kit(profile, buffset, [pair for pair in given if pair[0] != 13]).F and found.F != plain.F
    # (the default is that nothing is held, and a key the kit does not wear changes nothing)
    assert value_kit(profile, buffset, given, held=frozenset({"w90099"})) == plain
    assert value_kit(profile, buffset, given, held=frozenset()) == plain


def test_a_held_item_is_told_as_held_whatever_else_is_wrong_with_it(world):
    profile, buffset = profile_of(world, race="HUM"), world[0].buffsets["group"]
    head = SLOT_INSTANCES.index("HEAD")
    feet = SLOT_INSTANCES.index("FEET")
    # a chest piece in the head place (slot), a Wizard's cap (class) and a boot of another race: held is the reason of each that the list holds, and the others keep theirs
    given = places(world, (head, "w90029@4"), (feet, "w90033@4"), (0, "w90040@4"))
    found = value_kit(profile, buffset, places(world, (head, "w90029@4"), (feet, "w90033@4")), held=frozenset({"w90029", "w90033"}))
    assert found.left == ((head, "held"), (feet, "held")) and found.counted == 0
    cap = value_kit(profile, buffset, places(world, (head, "w90040@4")), held=frozenset({"w90040"}))
    assert cap.left == ((head, "held"),)
    # (a held two-hander is out before the hands are read: the shield in the off hand then stands, and so does the setup it makes)
    hands = value_kit(profile, buffset, places(world, (PRIMARY, "w80524@4"), (SECONDARY, "w80583@4")), held=frozenset({"w80524"}))
    assert hands.left == ((PRIMARY, "held"),) and hands.setup == "1h-shield" and hands.counted == 1
    # (and the second copy of a Lore item that is held is out as held: the first copy does not become a second)
    ring, ring2 = SLOT_INSTANCES.index("FINGER"), SLOT_INSTANCES.index("FINGER") + 1
    lore = value_kit(profile, buffset, places(world, (ring, "w90026@4"), (ring2, "w90026@0")), held=frozenset({"w90026"}))
    assert lore.left == ((ring, "held"), (ring2, "held")) and lore.counted == 0


def test_a_held_bow_is_no_bow_in_a_kit_made_for_the_bow_setup(world):
    profile, buffset = profile_of(world), world[0].buffsets["own"]
    bow = places(world, (PRIMARY, "w80988@4"), (SECONDARY, "w80113@0"), (RANGE, "w90038@4"))
    assert value_kit(profile, buffset, bow, made_for="ranged", offers_bow=True).named
    held = value_kit(profile, buffset, bow, made_for="ranged", offers_bow=True, held=frozenset({"w90038"}))
    assert (held.setup, held.named, held.left) == ("dw", False, ((RANGE, "held"),))


def test_the_second_copy_of_a_lore_item_is_left_out_and_a_hand_that_was_refused_does_not_make_the_first_copy_a_second(world):
    ring, ring2 = SLOT_INSTANCES.index("FINGER"), SLOT_INSTANCES.index("FINGER") + 1
    found = value_kit(profile_of(world), world[0].buffsets["own"], places(world, (ring, "w90026@4"), (ring2, "w90026@0")))
    assert found.left == ((ring2, "lore"),) and found.counted == 1
    # (the Lore weapon in the off hand of a two-hander is refused by the hands, and so is not a copy that the one in the main hand has to give way to)
    two = value_kit(profile_of(world), world[0].buffsets["own"], places(world, (PRIMARY, "w91101@4"), (SECONDARY, "w91101@4")))
    assert two.left == ((SECONDARY, "lore"),)


def test_two_items_in_one_place_and_a_place_that_is_not_one_of_the_twenty_two_are_refused(world):
    profile, buffset = profile_of(world), world[0].buffsets["own"]
    with pytest.raises(ValueError, match="two items"):
        value_kit(profile, buffset, [(0, None), (0, None)])
    for bad in (-1, 22, 99):
        with pytest.raises(ValueError, match="places"):
            value_kit(profile, buffset, [(bad, None)])


@pytest.mark.parametrize("limit", [0, -3, 1.5, "9", True, None])
def test_a_search_limit_is_a_whole_number_from_one(world, limit):
    with pytest.raises(ValueError, match="search_limit"):
        value_kit(profile_of(world), world[0].buffsets["own"], [], search_limit=limit)


def test_the_marker_of_the_bow_setup_is_taken_only_when_the_trio_offers_it_and_the_kit_has_a_bow_where_a_bow_stands(world):
    profile, buffset = profile_of(world), world[0].buffsets["own"]
    bow = places(world, (PRIMARY, "w80988@4"), (SECONDARY, "w80113@0"), (RANGE, "w90038@4"))
    marked = value_kit(profile, buffset, bow, made_for="ranged", offers_bow=True)
    assert (marked.setup, marked.named) == ("ranged", True)
    for more in ({"made_for": None, "offers_bow": True}, {"made_for": "ranged", "offers_bow": False}, {"made_for": "dw", "offers_bow": True}):
        plain = value_kit(profile, buffset, bow, **more)
        assert (plain.setup, plain.named) == ("dw", False)
    no_bow = places(world, (PRIMARY, "w80988@4"), (RANGE, "w90037@4"))
    assert not value_kit(profile, buffset, no_bow, made_for="ranged", offers_bow=True).named


# ---- the search for the buffs ------------------------------------------------------------------------------------------------


def synthetic_set(amounts, conflicts=(), cardinality=None):
    """A buff set of optional buffs 1.. (``amounts``: the vectors, by component name), the pairs that exclude each other and the most that may be on."""
    made = []
    for number, vec in enumerate(amounts, 1):
        row = [0] * len(COMPONENTS)
        for name, amount in vec.items():
            row[COMPONENTS.index(name)] = amount
        made.append(Buff(number, f"buff {number}", (), 0, None, True, (), (), tuple(row), False))
    return BuffSet((), tuple(made), tuple(conflicts), tuple(((pair, ("test",)) for pair in conflicts)), (), cardinality, ())


SYNTHETIC = [
    {"STA": 30, "HP": 100}, {"STR": 25}, {"AC": 40}, {"HASTE": 20}, {"HASTE": 30, "ATK": 10}, {"MANAREG": -5, "HP": 150}, {"STA": 12}, {"FIRE": 20, "COLD": 20}, {"WIS": 15, "MANA": 60},
]  # fmt: skip


@pytest.mark.parametrize(
    ("conflicts", "cardinality"),
    [((), None), ((), 3), (((1, 7), (4, 5), (2, 3)), None), (((1, 7), (4, 5), (2, 3), (6, 9)), 4), (((1, 2), (1, 3), (1, 4), (2, 3), (2, 4), (3, 4)), 2)],
)
def test_the_best_buffs_are_the_best_of_every_legal_choice_and_a_search_that_finishes_says_so(world, conflicts, cardinality):
    buffset = synthetic_set(SYNTHETIC, conflicts, cardinality)
    profile = fm.compile_profile(profile_of(world))
    worn = kit(world, (0, "w90001@4"), (13, "w90029@4"), (PRIMARY, "w80988@4"), (SECONDARY, "w80113@0"), (2, "w90008@4"))

    def worth(ids):
        return fm.evaluate_truthful(profile, worn, eval_buff_totals(buffset.totals(ids)), setup="dw").F

    legal = list(buffset.iter_legal())
    assert len(legal) > 4
    found = best_buffs(profile, worn, "dw", buffset)
    assert found.exact and found.F == max(worth(ids) for ids in legal)
    assert tuple(found.chosen) == tuple(sorted(found.chosen)) and buffset.is_legal(found.chosen) and worth(found.chosen) == found.F
    assert found.evaluations < len(legal) + len(SYNTHETIC) + 2 or len(legal) < 30  # (the bound cuts the search: it is not a count of every choice)


def test_a_buff_that_costs_something_is_taken_only_when_it_pays(world):
    profile = fm.compile_profile(profile_of(world))
    worn = kit(world, (0, "w90001@4"), (PRIMARY, "w80988@4"))
    plain = synthetic_set([{"STA": 30}, {"MANAREG": -40}])
    assert best_buffs(profile, worn, "dw", plain).chosen == (1,)
    pays = synthetic_set([{"MANAREG": -1, "HP": 5000}])
    assert best_buffs(profile, worn, "dw", pays).chosen == (1,)


def test_a_search_that_runs_out_of_calls_gives_the_best_that_was_found_and_says_it_may_not_be_the_best(world):
    buffset = world[0].buffsets["raid"]
    profile = fm.compile_profile(profile_of(world, buffs="raid"))
    worn = kit(world, (0, "w90001@4"), (13, "w90029@4"), (PRIMARY, "w80988@4"), (SECONDARY, "w80113@0"))
    whole = best_buffs(profile, worn, "dw", buffset)
    assert whole.exact and whole.evaluations < BUFF_SEARCH_LIMIT
    for limit in (1, 2, 5, 40, whole.evaluations - 1):
        short = best_buffs(profile, worn, "dw", buffset, limit)
        assert not short.exact and short.evaluations == limit and short.F <= whole.F
    assert best_buffs(profile, worn, "dw", buffset, whole.evaluations).exact
    assert best_buffs(profile, worn, "dw", buffset, 1).chosen == ()  # (the first value worked out is the kit with no optional buff)
    assert best_buffs(profile, worn, "dw", buffset, 100).F >= best_buffs(profile, worn, "dw", buffset, 30).F  # (a longer limit finds at least what a shorter one does)


def test_a_kit_with_nothing_to_choose_from_is_valued_once(world):
    profile = fm.compile_profile(profile_of(world))
    found = best_buffs(profile, kit(world, (0, "w90001@4")), "dw", synthetic_set([]))
    assert (found.chosen, found.exact, found.evaluations) == ((), True, 1)


# ---- the rates ---------------------------------------------------------------------------------------------------------------


def test_the_rates_are_what_one_more_point_on_the_first_worn_item_that_is_no_weapon_and_no_shield_is_worth(world):
    buffset = world[0].buffsets["group"]
    profile = fm.compile_profile(profile_of(world))
    worn = kit(world, (SLOT_INSTANCES.index("FINGER"), "w80631@4"), (13, "w90029@4"), (PRIMARY, "w80988@4"), (SECONDARY, "w80583@4"))
    rates = rates_of(profile, worn, "1h-shield", buffset)
    base = best_buffs(profile, worn, "1h-shield", buffset)
    assert rates.F == base.F and rates.exact is True
    totals = eval_buff_totals(buffset.totals(base.chosen))
    carrier = SLOT_INSTANCES.index("FINGER")

    def more(field, name):
        trial = list(worn)
        item_ = worn[carrier]
        trial[carrier] = type(item_)(**{**item_.__dict__, field: {**getattr(item_, field), name: getattr(item_, field).get(name, 0) + 1}})
        return fm.evaluate_truthful(profile, trial, totals, setup="1h-shield").F - base.F

    for name in ("STA", "STR", "WIS", "INT", "AC", "DEX", "MANA", "END"):
        assert rates.rates[name] == more("stats", name), name
    for school in ("FIRE", "COLD", "MAGIC", "POISON", "DISEASE"):
        assert rates.rates["schools"][school] == more("sv", school), school
    assert rates.rates["resist"] == max(rates.rates["schools"].values())
    assert list(rates.rates) == ["STA", "STR", "WIS", "INT", "AC", "DEX", "MANA", "END", "HASTE", "schools", "resist"]


def test_a_point_of_haste_goes_to_the_piece_with_the_most_haste_and_a_kit_with_no_carrier_has_no_rates(world):
    buffset = world[0].buffsets["own"]
    profile = fm.compile_profile(profile_of(world))
    worn = kit(world, (2, "w90008@0"), (3, "w90008@10"), (13, "w90029@4"), (PRIMARY, "w80988@4"))
    plus = rates_of(profile, worn, "dw", buffset).rates["HASTE"]
    assert plus >= 0
    assert rates_of(profile, kit(world, (PRIMARY, "w80988@4"), (SECONDARY, "w80583@4")), "1h-shield", buffset).rates is None
    assert rates_of(profile, [None] * len(SLOT_INSTANCES), "dw", buffset).rates is None


def test_the_rate_of_a_stat_the_weights_give_no_value_is_nothing(world):
    from trioforge.model.profile import with_weights

    profile = with_weights(profile_of(world), None, {"AC": 0}, None)
    worn = kit(world, (13, "w90029@4"), (PRIMARY, "w80988@4"))
    assert rates_of(profile, worn, "dw", world[0].buffsets["group"]).rates["AC"] == 0
    assert isinstance(rates_of(profile, worn, "dw", world[0].buffsets["group"]).rates["STA"], Fraction)


def test_the_module_has_what_the_service_reads():
    assert kitvalue.__all__ == ["BUFF_SEARCH_LIMIT", "BuffSearch", "KitValue", "Rates", "best_buffs", "hands_of", "rates_of", "reason_of", "value_kit"]
    assert BUFF_SEARCH_LIMIT == 6000
    assert {name for name in itertools.chain(kitvalue.LEFT_REASONS)} == {"unknown", "held", "slot", "class", "race", "deity", "hands", "lore"}
