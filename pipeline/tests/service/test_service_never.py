"""An owned item that cannot be upgraded in the kit of a request of Every slot: owned at +0 whatever tier is written, so the kit it wears is at +0 too, and the answer names the kit as the request did."""

from __future__ import annotations

import json

import frozen
import pytest
from invented_catalog import write
from service_helpers import REPO, read

from trioforge.model.items import SLOT_INSTANCES
from trioforge.service.engine import Engine, Settings
from trioforge.service.schema import RequestError

VIEW = read(REPO / "fixtures" / "site" / "upgrade-view.json")
OWNED = [list(entry) for entry in VIEW["owned"]]
NEVER = "w90001"  # (an owned item of the view, made one that cannot be upgraded in a copy of the catalog)


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    path = write(tmp_path_factory.mktemp("never"))
    document = json.loads(path.read_text(encoding="utf-8"))
    by_key = {row["key"]: row for row in document["items"]}
    by_key[NEVER]["tier_rule"] = "never"
    path.write_bytes(json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return Engine(Settings(catalog_path=str(path), tables_root=str(frozen.ROOT), max_trios=2)), by_key


def place_of(row):
    return next(slot for slot in SLOT_INSTANCES if slot in row["slots"])


def every_slot(engine, owned, kit):
    request = {"mode": "every-slot", "trio": "pal-mnk-ber", "level": 50, "scenario": VIEW["scenario"], "owned": owned, "tier_mode": {"mode": "ready4"}, "kit": kit, "buffs": []}
    return next(part for part in engine.upgrade(request) if part["type"] == "slots")["rows"]


def test_every_slot_names_the_worn_item_that_cannot_be_upgraded_as_the_request_did_and_holds_it_at_plus_zero(world):
    engine, by_key = world
    place = place_of(by_key[NEVER])
    for owned_as, worn_as in ((4, 4), (4, 0), (0, 4), (0, 0)):  # (equip-now returns the item at +0 where the page owns it at +4: the request may write the tier of the owned item or of the kit either way)
        owned = [entry for entry in OWNED if not entry[0].startswith(NEVER)] + [[f"{NEVER}@{owned_as}", 1]]
        rows = every_slot(engine, owned, [f"{NEVER}@{worn_as}" if slot == place else None for slot in SLOT_INSTANCES])
        worn = next(row for row in rows if row["place"] == place)
        assert worn["current"] == f"{NEVER}@{worn_as}", (owned_as, worn_as)  # (the page checks the answer against the request it sent)
        assert all(swap["ident"] != f"{NEVER}@0" for swap in worn["swaps"]), (owned_as, worn_as)  # (and it is not offered as a swap for itself)


def test_a_kit_that_wears_an_item_at_a_tier_it_is_not_owned_at_is_still_refused_for_an_item_that_can_be_upgraded(world):
    engine, by_key = world
    name = next(name for name, _ in OWNED if name.endswith("@4") and by_key[name.partition("@")[0]]["tier_rule"] != "never")
    key = name.partition("@")[0]
    kit = [f"{key}@0" if slot == place_of(by_key[key]) else None for slot in SLOT_INSTANCES]
    with pytest.raises(RequestError) as caught:
        every_slot(engine, [list(entry) for entry in OWNED], kit)
    assert (caught.value.code, caught.value.field) == ("bad-kit", "kit")
