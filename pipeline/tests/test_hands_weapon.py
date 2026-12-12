"""A HANDS item that carries a weapon record scores no weapon.

The class epic of the Monk, the Celestial Fists, is a plain item of the HANDS slot (gloves with stats and a click) and its page lists weapon numbers (damage and delay). The weapon term of the model reads only the
items worn in the hand places (the main hand, the off hand and, for a bow, the range place), so a weapon record on an item that fits HANDS alone adds nothing to the weapon part, in any setup, whatever the numbers
are; its stats count as the stats of any worn piece. What is NOT modelled, and stays out: the Fists used as the weapon with both hands empty (a Monk with no weapon in the primary hand fights with them; the hand-to-hand
baseline of the client is not in the model). These tests are the gate for letting the Fists into the kits as a plain item: if one fails, the item is held by its key again (``rules/held.json``).
"""

from __future__ import annotations

import haste_bar_helpers as hb
import pytest
from solver_helpers import make_item
from test_formulas import kit_of, profile, vec

from trioforge.model.formulas import evaluate
from trioforge.model.items import WeaponVec

#: the numbers that the page of the Celestial Fists lists (damage 22, delay 26), as a weapon record of the model
FISTS = WeaponVec("Hand to Hand", 22, 26, None, False)
SETUPS = (None, "stick", "1h-shield", "2h", "dw", "ranged")


@pytest.mark.parametrize("setup", SETUPS, ids=str)
def test_a_hands_item_with_a_weapon_record_adds_nothing_to_the_weapon_part_and_its_stats_count(setup):
    fists = vec("fists", stats={"STR": 20}, weapon=FISTS, slots=("HANDS",))
    plain = vec("fists", stats={"STR": 20}, slots=("HANDS",))
    weights = {"DMG": 10, "ATK": 1}
    empty = evaluate(profile(weights=weights), kit_of(), setup=setup, haste_assumed=50)
    worn = evaluate(profile(weights=weights), kit_of(("HANDS", fists)), setup=setup, haste_assumed=50)
    without = evaluate(profile(weights=weights), kit_of(("HANDS", plain)), setup=setup, haste_assumed=50)
    assert worn.parts["WEAPON"] == 0 == empty.parts["WEAPON"]
    assert worn.parts == without.parts and worn.totals["attributes"]["STR"] == empty.totals["attributes"]["STR"] + 20  # (the record changes nothing: the item is the same item without it)


def test_the_same_record_on_an_item_of_the_main_hand_scores_where_the_hands_item_does_not():
    """The control: the weapon term is alive in these setups, so the zero above is the slot's and not the weights'."""
    on_a_hand = vec("fists", weapon=FISTS, slots=("PRIMARY",))
    scores = evaluate(profile(weights={"DMG": 10}), kit_of(("PRIMARY", on_a_hand)), setup="1h-shield", haste_assumed=50)
    assert scores.parts["WEAPON"] > 0


def test_a_solve_wears_the_hands_item_for_its_stats_and_the_weapon_part_is_the_main_hand_weapons_alone():
    """The solver builds no weapon column for the HANDS group: with a sword in the pool the weapon part of the best kit is the sword's, the same as when the gloves carry no weapon record at all, and with no sword
    in the pool it is nothing."""
    prof = hb.profile(weights={"HP": 1, "DMG": 10})
    sword = make_item("sword", {"PRIMARY"}, weapon=WeaponVec("1H Slashing", 20, 30, None, False))
    fists = make_item("fists", {"HANDS"}, stats={"HP": 100}, weapon=FISTS)
    plain = make_item("fists", {"HANDS"}, stats={"HP": 100})
    for setup in ("1h-shield", "dw", "stick"):
        with_record = hb.solve_with(prof, [fists, sword], setup=setup).solution
        without_record = hb.solve_with(prof, [plain, sword], setup=setup).solution
        assert hb.worn(with_record, "HANDS") == ["fists"] and hb.worn(without_record, "HANDS") == ["fists"], setup
        assert with_record.breakdown.parts == without_record.breakdown.parts, setup
        assert (with_record.breakdown.parts["WEAPON"] > 0) == (setup != "stick"), setup
    alone = hb.solve_with(prof, [fists], setup="dw").solution
    assert hb.worn(alone, "HANDS") == ["fists"] and alone.breakdown.parts["WEAPON"] == 0 and alone.breakdown.parts["HP"] > 0
