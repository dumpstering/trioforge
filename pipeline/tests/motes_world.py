"""The steps of one small mote order, for the test that ties the rule of the void mote to the code (``tier.void_mote``: one whole tier for each mote)."""

from __future__ import annotations

import frozen
import solver_helpers as H
from trioforge import motes
from trioforge.model.items import SLOT_INSTANCES, at_tier

RECORD = {
    "key": "w1", "name": "Invented w1", "slots": ["CHEST"], "classes": ["ALL"], "races": ["ALL"], "deity": None, "flags": [], "stats": {"HP": 100}, "sv": {}, "weight": 1.0, "item_type": None,
    "weapon": None, "tier_rule": "drop",
}  # fmt: skip


def steps():
    """The steps of the order of three motes on one item of 100 hit points at tier 0, with hit points as the only weight (frozen world: level 50)."""
    rules = frozen.rules()
    profile = H.make_profile(("PAL", "MNK", "BER"), "OGR", {"HP": 1}, level=50)
    kit = [None] * len(SLOT_INSTANCES)
    kit[SLOT_INSTANCES.index("CHEST")] = at_tier(RECORD, 0, rules)
    result = motes.mote_order(profile, kit, {"w1": RECORD}, rules, "stick", motes=3)
    assert result.steps
    return result.steps
