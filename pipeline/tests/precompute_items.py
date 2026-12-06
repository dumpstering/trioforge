"""Invented catalog items, for the tests of the precompute and for the generators of the fixtures (``engine_fixture.py``, ``kit_reference_fixture.py``).

This module reads no table and no rules: a generator that makes a fixture from the frozen world (``fixtures/frozen-level-50``) imports it without reading the checkout's live files, which
``test_precompute.py`` does at import (it holds the live tables for its own numbers).
"""

from __future__ import annotations

ZONE = "Test Zone"


def make_item(
    key, name, slots, *, classes=("ALL",), stats=None, sv=None, weight=1.0, weapon=None, item_type=None, flags=(),
    deity=None, level="wiki", more_reasons=(), tier_rule="drop", sources=None, races=("ALL",),
):
    """A catalog item in the shape of ``catalog-item.schema.json`` (with the ``evidence`` the builder adds)."""
    if level in ("strict", "wiki"):
        reasons = [{"code": f"live-source:{ZONE}", "seal": "client", "text": "A source in a live test zone."}]
    elif level == "disputed":
        reasons = [{"code": "out-of-era-tag-live-zone", "seal": "player", "text": "An out-of-era tag in a live zone."}]
    else:
        reasons = [{"code": "zones-not-in-eql", "seal": "client", "text": "No drop zone is part of EQL."}]
    reasons += [{"code": code, "seal": "model", "text": "A reason."} for code in more_reasons]
    if deity:
        reasons.append({"code": "not-for-default-kits", "seal": "model", "text": "Deity-locked."})
    return {
        "key": key, "name": name, "wiki": {"pageid": int(key[1:]), "revid": 1, "title": name}, "slots": list(slots),
        "classes": list(classes), "races": list(races), "deity": deity, "flags": list(flags), "stats": dict(stats or {}),
        "sv": dict(sv or {}), "weight": weight, "size": "SMALL", "item_type": item_type,
        "item_type_source": "statsblock" if item_type else None, "weapon": weapon,
        "container_capacity": None, "instrument_mods": {}, "effects": [], "required_level": None,
        "recommended_level": None,
        "sources": sources or {"drops": [{"zone": ZONE, "npcs": [f"a {name} keeper"]}], "sold_by": [], "quests": [], "crafted": []},
        "categories": [], "era_tags": [], "lucy_img_id": None, "tier_rule": tier_rule, "parse_warnings": [],
        "parse_warnings_overflow": 0, "evidence": {"level": level, "reasons": reasons},
    }  # fmt: skip


def weapon(skill, dmg, delay, bonus=None):
    return {"skill": skill, "dmg": dmg, "delay": delay, "bonus": bonus}
