"""A page on another origin may call the service only when the service lists that origin.

The preview serves the page and passes ``/v1/`` on to the service, so the page and the service are one origin and need nothing here. For a page that is served elsewhere the service takes a list of allowed origins
(``ServiceSettings.cors_origins``, ``$TRIOFORGE_SERVICE_CORS``): empty by default, never a wildcard, each an origin of its own (a scheme, a host and perhaps a port, with no path). A listed origin is answered by name, a request
from another origin is not answered at all (the browser then refuses the page's call), and the preflight of the call a page makes (a POST of JSON) is answered for the listed origins and for nobody else.
"""

from __future__ import annotations

import json

import pytest
from service_helpers import InlinePool

pytest.importorskip("fastapi", reason="the HTTP layer needs the packages of requirements-service.txt")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from trioforge.service import engine as engine_module  # noqa: E402
from trioforge.service.app import ServiceSettings, create_app  # noqa: E402

LISTED = "http://127.0.0.1:8788"
OTHER = "https://evil.example"
BODY = {"trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4, "evidence": "wiki", "buffs": "own", "budget_ms": 20000}


def client_for(engine, monkeypatch, origins):
    monkeypatch.setattr(engine_module, "_WORKER", engine)
    pool = InlinePool()
    return TestClient(create_app(ServiceSettings(cors_origins=origins), pool=pool, engine=engine))


def allowed(reply) -> str | None:
    return reply.headers.get("access-control-allow-origin")


def test_no_origin_is_listed_by_default_and_a_page_of_another_origin_gets_no_answer_it_may_read(engine, monkeypatch):
    assert ServiceSettings().cors_origins == ()
    with client_for(engine, monkeypatch, ()) as client:
        for origin in (LISTED, OTHER):
            reply = client.get("/v1/meta", headers={"Origin": origin})
            assert reply.status_code == 200
            assert allowed(reply) is None
            assert "access-control-allow-credentials" not in reply.headers
            preflight = client.options("/v1/best-kit", headers={"Origin": origin, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"})
            assert preflight.status_code == 405 and allowed(preflight) is None


def test_a_listed_origin_is_answered_by_name_and_never_as_a_wildcard(engine, monkeypatch):
    with client_for(engine, monkeypatch, (LISTED,)) as client:
        reply = client.get("/v1/meta", headers={"Origin": LISTED})
        assert allowed(reply) == LISTED
        assert "origin" in reply.headers["vary"].lower()
        assert "access-control-allow-credentials" not in reply.headers  # (the service takes no cookie)
        answer = client.post("/v1/best-kit", content=json.dumps(BODY), headers={"content-type": "application/json", "Origin": LISTED})
        assert answer.status_code == 200 and allowed(answer) == LISTED
        refused = client.post("/v1/best-kit", content="{}", headers={"content-type": "application/json", "Origin": LISTED})
        assert refused.status_code == 400 and allowed(refused) == LISTED  # (a refusal is read by the page too)
        other = client.get("/v1/meta", headers={"Origin": OTHER})
        assert allowed(other) is None
        assert allowed(client.get("/v1/meta")) is None  # (no Origin: no header)


def test_the_preflight_of_a_post_of_json_is_answered_for_a_listed_origin_and_for_nobody_else(engine, monkeypatch):
    with client_for(engine, monkeypatch, (LISTED, "https://trioforge.example")) as client:
        asked = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type"}
        reply = client.options("/v1/upgrade", headers={"Origin": LISTED, **asked})
        assert reply.status_code == 200 and allowed(reply) == LISTED
        assert reply.headers["access-control-allow-methods"] == "POST"
        assert "content-type" in reply.headers["access-control-allow-headers"].lower()
        assert "authorization" not in reply.headers["access-control-allow-headers"].lower()
        assert int(reply.headers["access-control-max-age"]) > 0
        assert allowed(client.options("/v1/upgrade", headers={"Origin": "https://trioforge.example", **asked})) == "https://trioforge.example"
        denied = client.options("/v1/upgrade", headers={"Origin": OTHER, **asked})
        assert denied.status_code == 400 and allowed(denied) is None
        # a method or a header the page does not use is not allowed, for a listed origin either
        assert client.options("/v1/upgrade", headers={"Origin": LISTED, "Access-Control-Request-Method": "DELETE"}).status_code == 400
        assert client.options("/v1/upgrade", headers={"Origin": LISTED, "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "authorization"}).status_code == 400


def test_the_stream_of_an_upgrade_carries_the_header_too(engine, monkeypatch):
    body = {
        "mode": "best-sets", "k": 2, "trio": "pal-mnk-ber", "level": 50, "scenario": {"race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki", "setup": "dw"},
        "owned": [["w90001@4", 1], ["w90003@4", 1], ["w80988@4", 1]], "tier_mode": {"mode": "ready4"}, "budget_ms": 20000,
    }  # fmt: skip
    with client_for(engine, monkeypatch, (LISTED,)) as client:
        reply = client.post("/v1/upgrade", content=json.dumps(body), headers={"content-type": "application/json", "Origin": LISTED})
        assert reply.status_code == 200 and reply.headers["content-type"].startswith("application/x-ndjson")
        assert allowed(reply) == LISTED


@pytest.mark.parametrize(
    "origin",
    ["*", "null", "", "http://127.0.0.1:8788/", "http://127.0.0.1:8788/path", "ftp://host.example", "127.0.0.1:8788", "https://*.example", "https://user@host.example", " http://a.example", "http://a.example?x=1", "http://a.example#x", 5, None, "http://"],
)
def test_a_wildcard_and_anything_that_is_not_an_origin_is_refused_when_the_settings_are_made(origin):
    with pytest.raises(ValueError, match="origin"):
        ServiceSettings(cors_origins=(origin,))
    with pytest.raises(ValueError, match="origin"):
        ServiceSettings(cors_origins=(LISTED, origin))


def test_the_settings_are_read_from_the_environment_as_a_list_of_origins_and_are_empty_when_there_is_none(monkeypatch):
    monkeypatch.delenv("TRIOFORGE_SERVICE_CORS", raising=False)
    assert ServiceSettings.from_env().cors_origins == ()
    monkeypatch.setenv("TRIOFORGE_SERVICE_CORS", "")
    assert ServiceSettings.from_env().cors_origins == ()
    monkeypatch.setenv("TRIOFORGE_SERVICE_CORS", f" {LISTED} , https://trioforge.example ,, ")
    assert ServiceSettings.from_env().cors_origins == (LISTED, "https://trioforge.example")
    monkeypatch.setenv("TRIOFORGE_SERVICE_CORS", "*")
    with pytest.raises(ValueError, match="origin"):
        ServiceSettings.from_env()


def test_an_origin_is_listed_once_and_in_the_order_it_was_given():
    assert ServiceSettings(cors_origins=("https://b.example", "https://a.example", "https://b.example")).cors_origins == ("https://b.example", "https://a.example")
    assert ServiceSettings(cors_origins=["https://a.example"]).cors_origins == ("https://a.example",)
