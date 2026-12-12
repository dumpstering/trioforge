"""The service takes the top tier of its world from its rules: the syntax of a request takes a tier to the ceiling of the format (11), and the engine refuses a tier above what its world holds, with the words of that top."""

from __future__ import annotations

import dataclasses
import json

import pytest

from trioforge.service import engine as engine_module
from trioforge.service import schema

BASE = {"trio": "pal-mnk-ber", "level": 55, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4, "evidence": "wiki", "buffs": "own"}
IDENT = "w1@11"
UPGRADE = {
    "mode": "farm-path", "trio": "pal-mnk-ber", "level": 55, "scenario": {"race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki", "setup": "dw"}, "owned": [[IDENT, 1]],
    "tier_mode": {"mode": "fixed", "N": 11}, "steps": 2,
}  # fmt: skip


def test_the_syntax_of_a_request_takes_a_tier_to_the_ceiling_and_no_further():
    assert schema.MAX_TIER == 11
    assert schema.parse_request({**BASE, "tier": 11}).tier == 11
    with pytest.raises(schema.RequestError) as caught:
        schema.parse_request({**BASE, "tier": 12})
    assert caught.value.code == "bad-tier"
    assert schema.ITEM_IDENT.fullmatch("w1@11") and schema.ITEM_IDENT.fullmatch("w1@10") and not schema.ITEM_IDENT.fullmatch("w1@12") and not schema.ITEM_IDENT.fullmatch("w1@110")
    assert schema.parse_upgrade_request(UPGRADE).tier_mode == {"mode": "fixed", "N": 11}


def test_a_request_above_the_top_of_the_world_is_refused_by_the_engine_with_the_words_of_that_top():
    asked = schema.parse_request({**BASE, "tier": 11})
    engine_module.check_tiers(asked, 11)
    with pytest.raises(schema.RequestError) as caught:
        engine_module.check_tiers(asked, 10)
    assert caught.value.code == "bad-tier" and caught.value.field == "tier" and "0 to 10" in caught.value.message
    asked_upgrade = schema.parse_upgrade_request(UPGRADE)
    engine_module.check_tiers(asked_upgrade, 11)
    with pytest.raises(schema.RequestError) as caught:
        engine_module.check_tiers(asked_upgrade, 10)
    assert caught.value.code == "bad-tier-mode" and caught.value.field == "tier_mode" and "0 to 10" in caught.value.message
    owned = dataclasses.replace(asked_upgrade, tier_mode={"mode": "ready4"})
    with pytest.raises(schema.RequestError) as caught:
        engine_module.check_tiers(owned, 10)
    assert caught.value.code == "bad-owned" and "0 to 10" in caught.value.message
    engine_module.check_tiers(owned, 11)
    unowned = dataclasses.replace(owned, owned=(("w1@4", 1),))
    engine_module.check_tiers(unowned, 10)
    kit = dataclasses.replace(unowned, kit=(IDENT, *([None] * 21)))
    with pytest.raises(schema.RequestError) as caught:
        engine_module.check_tiers(kit, 10)
    assert caught.value.code == "bad-kit"
    engine_module.check_tiers(kit, 11)


def test_the_limits_of_the_service_say_the_top_of_the_world(engine):
    assert engine.meta()["limits"]["tier"] == 10  # (the fixture world is the frozen one)
    assert engine.top_tier() == 10


def test_a_best_kit_request_above_the_top_of_the_fixture_world_is_refused_before_anything_is_loaded(engine):
    with pytest.raises(schema.RequestError) as caught:
        engine.validate({**BASE, "level": 50, "tier": 11})
    assert caught.value.code == "bad-tier" and "0 to 10" in caught.value.message
    engine.validate({**BASE, "level": 50, "tier": 10})


def test_the_service_of_the_live_world_says_eleven():
    live = engine_module.Engine(engine_module.Settings())
    assert live.top_tier() == 11 and live.meta()["limits"]["tier"] == 11
    live.validate({**BASE, "tier": 11})


# ---- the HTTP layer sends back the sentence of the top of the world -------------------------------------------------------------------

pytest.importorskip("fastapi", reason="the HTTP layer needs the packages of requirements-service.txt")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402
from service_helpers import InlinePool  # noqa: E402

from trioforge.service.app import ServiceSettings, create_app  # noqa: E402

FIXTURE_WORLD = {**BASE, "level": 50}


@pytest.fixture()
def client(engine, monkeypatch):
    monkeypatch.setattr(engine_module, "_WORKER", engine)
    pool = InlinePool()
    with TestClient(create_app(ServiceSettings(), pool=pool, engine=engine)) as client:
        yield client
    pool.close()


def test_a_tier_above_the_top_of_the_world_is_a_400_with_the_sentence_that_names_that_top(client):
    reply = client.post("/v1/best-kit", content=json.dumps({**FIXTURE_WORLD, "tier": 11}), headers={"content-type": "application/json"})
    assert reply.status_code == 400
    assert reply.json()["error"] == {"code": "bad-tier", "message": "The tier is a whole number from 0 to 10.", "field": "tier"}
    reply = client.post("/v1/best-kit", content=json.dumps({**FIXTURE_WORLD, "tier": 12}), headers={"content-type": "application/json"})
    assert reply.json()["error"]["code"] == "bad-tier" and reply.json()["error"]["message"] == schema.WORDS["bad-tier"]  # (the syntax names the ceiling)


def test_a_kit_with_a_place_above_the_top_of_the_world_is_refused_with_the_sentence_of_the_kit_that_names_that_top(client):
    kit = ["w1@11", *([None] * 21)]
    document = {"want": "value", "trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki", "kit": kit}
    reply = client.post("/v1/kit/value", content=json.dumps(document), headers={"content-type": "application/json"})
    assert reply.status_code == 400
    assert reply.json()["error"] == {"code": "bad-kit", "message": schema.tier_words(10)["bad-kit"], "field": "kit"}
    assert "from 0 to 10" in reply.json()["error"]["message"]
