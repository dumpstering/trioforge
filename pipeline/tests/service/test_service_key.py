"""The key between the site's worker and the service.

The service's address is public, so anyone could call it past the worker and the limits there. When the setting ``TRIOFORGE_SERVICE_PROXY_KEY`` is set the service refuses, with a 403 and a fixed sentence, every
request whose ``X-TrioForge-Proxy`` header is not that value (``GET /v1/meta`` and a path it has not included), before it reads any of the body, and without a line in the log that holds anything of the request. The
value is compared in constant time and is never written to a file, a log or an answer. Unset, the service is as it was: a local run and the tests need no key.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
import re
import threading
import time
from pathlib import Path

import frozen
import pytest
from service_helpers import InlinePool

pytest.importorskip("fastapi", reason="the HTTP layer needs the packages of requirements-service.txt")
httpx = pytest.importorskip("httpx")
uvicorn = pytest.importorskip("uvicorn")

from fastapi.testclient import TestClient  # noqa: E402

from trioforge.service import app as app_module  # noqa: E402
from trioforge.service import engine as engine_module  # noqa: E402
from trioforge.service import schema  # noqa: E402
from trioforge.service.app import ServiceSettings, create_app  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
KEY = "the-key-between-0123456789-abcdefghij"
HEADER = "X-TrioForge-Proxy"
BASE = {"trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4, "evidence": "wiki", "buffs": "own"}
ROUTES = [("GET", "/v1/meta"), ("POST", "/v1/best-kit"), ("POST", "/v1/upgrade"), ("POST", "/v1/kit/value"), ("POST", "/v1/kit/motes")]
SENTENCE = "This call did not come through the site."


@pytest.fixture()
def inline(engine, monkeypatch):
    monkeypatch.setattr(engine_module, "_WORKER", engine)
    pool = InlinePool()
    yield pool
    pool.close()


def keyed(engine, inline, key=KEY):
    return TestClient(create_app(ServiceSettings(proxy_key=key), pool=inline, engine=engine))


# ---- the setting ------------------------------------------------------------------------------------------------------------


def test_the_setting_is_read_from_the_environment_and_empty_or_absent_is_none(monkeypatch):
    monkeypatch.delenv("TRIOFORGE_SERVICE_PROXY_KEY", raising=False)
    assert ServiceSettings.from_env().proxy_key is None
    monkeypatch.setenv("TRIOFORGE_SERVICE_PROXY_KEY", "")
    assert ServiceSettings.from_env().proxy_key is None
    monkeypatch.setenv("TRIOFORGE_SERVICE_PROXY_KEY", KEY)
    assert ServiceSettings.from_env().proxy_key == KEY


def test_the_value_is_in_no_representation_of_the_settings_and_a_bad_one_is_refused_without_being_repeated():
    settings = ServiceSettings(proxy_key=KEY)
    assert KEY not in repr(settings) and KEY not in str(settings) and KEY not in repr(app_module.create_app(settings, pool=object()).state.service.settings)
    for bad in ("has space", "new\nline", "ünï", "x" * 201, 5, b"bytes"):
        with pytest.raises(ValueError) as caught:
            ServiceSettings(proxy_key=bad)
        assert str(bad) not in str(caught.value) or len(str(bad)) < 3, "the message does not repeat the value"


# ---- the refusal ------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(("method", "path"), [*ROUTES, ("GET", "/v1/nothing"), ("POST", "/v1/meta"), ("OPTIONS", "/v1/best-kit"), ("GET", "/"), ("GET", "/docs")])
def test_a_request_without_the_key_is_a_403_with_a_fixed_sentence_on_every_path_and_method(engine, inline, method, path):
    with keyed(engine, inline) as client:
        reply = client.request(method, path, content=json.dumps(BASE) if method == "POST" else None, headers={"content-type": "application/json"})
        assert reply.status_code == 403
        assert reply.json() == {"error": {"code": "forbidden", "message": SENTENCE}}
        assert reply.headers["content-type"] == "application/json" and reply.headers["cache-control"] == "no-store"
        assert KEY not in reply.text and KEY not in str(reply.headers)


def test_the_sentence_and_the_code_are_the_services_own(engine, inline):
    assert schema.STATUS["forbidden"] == 403 and schema.WORDS["forbidden"] == SENTENCE
    assert "forbidden" in schema.CODES


@pytest.mark.parametrize("sent", ["", "wrong", KEY[:-1], KEY + "x", KEY.upper(), KEY[:10] + " " + KEY[10:], " wrong ", "\t"])
def test_a_wrong_value_is_a_403_too_whatever_it_is_like_the_key(engine, inline, sent):
    with keyed(engine, inline) as client:
        reply = client.get("/v1/meta", headers={HEADER: sent})
        assert reply.status_code == 403 and reply.json()["error"]["code"] == "forbidden"


@pytest.mark.parametrize("padding", [" ", "  ", "\t", " \t ", "\t\t "])
def test_white_space_around_the_value_is_no_part_of_it_as_http_has_it_so_a_padded_right_key_is_the_right_key(engine, inline, padding):
    """The value of a header field has no space or tab at either end (HTTP's rule: the white space around it is not part of it, and a server drops it before an application sees the field); the gate holds to the
    same, so that the key it reads is the key the proxy sent whether or not the server it runs behind has dropped the padding already. White space inside the value is part of it."""
    with keyed(engine, inline) as client:
        reply = client.get("/v1/meta", headers={HEADER: padding + KEY + padding})
        assert reply.status_code == 200 and reply.json()["versions"] == engine.versions()
        assert client.get("/v1/meta", headers={HEADER: padding + KEY[:-1] + padding}).status_code == 403
    app = create_app(ServiceSettings(proxy_key=KEY), pool=inline, engine=engine)
    assert asyncio.run(call(app, [(b"x-trioforge-proxy", padding.encode() + KEY.encode() + padding.encode())], path="/v1/meta", method="GET"))["status"] == 200
    assert asyncio.run(call(app, [(b"x-trioforge-proxy", padding.encode() + b"wrong" + padding.encode())], path="/v1/meta", method="GET"))["status"] == 403
    assert asyncio.run(call(app, [(b"x-trioforge-proxy", padding.encode() + b"")], path="/v1/meta", method="GET"))["status"] == 403


def test_a_header_with_bytes_that_are_not_ascii_is_a_403_and_no_exception():
    app = create_app(ServiceSettings(proxy_key=KEY), pool=object(), engine=object())
    answered = asyncio.run(call(app, [(b"x-trioforge-proxy", b"\xff\xfe\x80" + KEY.encode())]))
    assert answered["status"] == 403


def test_two_headers_of_the_name_are_not_the_key(engine, inline):
    app = create_app(ServiceSettings(proxy_key=KEY), pool=inline, engine=engine)
    assert asyncio.run(call(app, [(b"x-trioforge-proxy", b"wrong"), (b"x-trioforge-proxy", KEY.encode())]))["status"] == 403
    assert asyncio.run(call(app, [(b"x-trioforge-proxy", KEY.encode()), (b"x-trioforge-proxy", b"wrong")]))["status"] == 403


def test_the_right_key_is_the_service_as_it_is_on_every_route(engine, inline):
    with keyed(engine, inline) as client:
        meta = client.get("/v1/meta", headers={HEADER: KEY})
        assert meta.status_code == 200 and meta.json()["versions"] == engine.versions()
        best = client.post("/v1/best-kit", content=json.dumps(BASE), headers={"content-type": "application/json", HEADER: KEY})
        assert best.status_code == 200 and best.json()["status"] == "optimal"
        for route in ("/v1/kit/value", "/v1/kit/motes", "/v1/upgrade"):
            refusal = client.post(route, content=b"{", headers={"content-type": "application/json", HEADER: KEY})
            assert refusal.status_code == 400 and refusal.json()["error"]["code"] == "bad-json", route  # (the service's own answer: past the gate, not a 403)
        assert client.get("/v1/nothing", headers={HEADER: KEY}).status_code == 404


def test_unset_it_is_as_it_was_and_a_header_that_nobody_asked_for_is_no_harm(engine, inline):
    with TestClient(create_app(ServiceSettings(), pool=inline, engine=engine)) as client:
        assert client.get("/v1/meta").status_code == 200
        assert client.get("/v1/meta", headers={HEADER: "anything"}).status_code == 200
        assert client.get("/v1/nothing").status_code == 404


# ---- before the body, and nothing of the request in the log ------------------------------------------------------------------------


async def call(app, headers, body_chunks=(b"{}",), path="/v1/best-kit", method="POST"):
    """Drive the application directly: the headers, and the body that is read when (and only when) the application asks for it. ``reads`` counts the times it did."""
    sent: list[dict] = []
    chunks = list(body_chunks)
    reads = {"count": 0}

    async def receive():
        reads["count"] += 1
        if chunks:
            return {"type": "http.request", "body": chunks.pop(0), "more_body": bool(chunks)}
        await asyncio.sleep(3600)
        return {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "scheme": "http", "path": path, "raw_path": path.encode(), "query_string": b"", "headers": headers,
        "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 8080), "root_path": "",
    }  # fmt: skip
    await asyncio.wait_for(app(scope, receive, send), 30)
    start = next(message for message in sent if message["type"] == "http.response.start")
    body = b"".join(message.get("body", b"") for message in sent if message["type"] == "http.response.body")
    return {"status": start["status"], "headers": dict(start["headers"]), "body": body, "reads": reads["count"]}


def test_the_body_is_not_read_at_all_before_the_key_is_checked(engine, inline):
    app = create_app(ServiceSettings(proxy_key=KEY), pool=inline, engine=engine)
    for headers in ([], [(b"x-trioforge-proxy", b"wrong")], [(b"content-length", b"999999999"), (b"x-trioforge-proxy", b"")]):
        answered = asyncio.run(call(app, headers, body_chunks=(b"x" * 20000,)))
        assert answered["status"] == 403 and answered["reads"] == 0, "the service asked for the body of a request that has no key"
    allowed = asyncio.run(call(app, [(b"x-trioforge-proxy", KEY.encode())], body_chunks=(b"{",)))
    assert allowed["status"] == 400 and allowed["reads"] >= 1


def test_nothing_of_the_request_is_in_any_line_the_service_logs(engine, inline, caplog):
    secret_path, secret_body, secret_header = "/v1/path-with-MARKER-PATH", "MARKER-BODY-" * 40, "MARKER-HEADER"
    app = create_app(ServiceSettings(proxy_key=KEY), pool=inline, engine=engine)
    with caplog.at_level(logging.DEBUG):
        for headers in ([], [(b"x-trioforge-proxy", b"MARKER-WRONG-KEY")], [(b"x-marker", secret_header.encode())]):
            asyncio.run(call(app, headers, body_chunks=(secret_body.encode(),), path=secret_path))
    text = "\n".join(f"{record.name} {record.getMessage()} {record.exc_text or ''}" for record in caplog.records)
    for marker in ("MARKER", KEY, "wrong", "x-trioforge"):
        assert marker not in text, marker


def test_the_value_is_compared_in_constant_time_by_the_function_made_for_it(engine, inline, monkeypatch):
    seen: list[tuple[bytes, bytes]] = []
    real = hmac.compare_digest

    def spy(a, b):
        seen.append((a, b))
        return real(a, b)

    monkeypatch.setattr(app_module.hmac, "compare_digest", spy)
    app = create_app(ServiceSettings(proxy_key=KEY), pool=inline, engine=engine)
    asyncio.run(call(app, [(b"x-trioforge-proxy", b"wrong")]))
    asyncio.run(call(app, [(b"x-trioforge-proxy", KEY.encode())]))
    assert [pair[1] for pair in seen] == [KEY.encode()] * 2 and all(isinstance(pair[0], bytes) for pair in seen), "bytes, so that no character of a header can make the comparison raise"


def test_the_value_is_written_nowhere_the_service_writes(engine, inline, caplog, capsys, tmp_path):
    app = create_app(ServiceSettings(proxy_key=KEY), pool=inline, engine=engine)
    with caplog.at_level(logging.DEBUG):
        asyncio.run(call(app, [(b"x-trioforge-proxy", KEY.encode())], path="/v1/meta", method="GET"))
        asyncio.run(call(app, [(b"x-trioforge-proxy", b"wrong")], path="/v1/meta", method="GET"))
    seen = capsys.readouterr()
    assert KEY not in "\n".join(record.getMessage() for record in caplog.records) + seen.out + seen.err
    for source in (REPO / "pipeline" / "trioforge" / "service").glob("*.py"):
        assert KEY not in source.read_text(encoding="utf-8")
    assert not [name for name in (REPO / "deploy").rglob("*") if name.is_file() and KEY in name.read_text(encoding="utf-8")]


# ---- the worker of the site is the other side of it ---------------------------------------------------------------------------------


def test_the_worker_of_the_site_names_what_the_service_does():
    worker = (REPO / "pipeline" / "trioforge" / "site" / "worker" / "proxy.js").read_text(encoding="utf-8")
    source = Path(app_module.__file__).read_text(encoding="utf-8")
    assert "env?.SERVICE_KEY" in worker and 'KEY_HEADER = "X-TrioForge-Proxy"' in worker
    assert HEADER.lower() in source.lower()
    assert "TRIOFORGE_SERVICE_PROXY_KEY" in source
    assert "TRIOFORGE_SERVICE_PROXY_KEY" in (REPO / "deploy" / "deploy.sh").read_text(encoding="utf-8")


# ---- the smoke check, with the key and without it ----------------------------------------------------------------------------------


def test_the_smoke_check_passes_through_the_key_and_fails_every_check_without_it(tmp_path, monkeypatch, capsys):
    import importlib.util
    import socket
    import sys

    from invented_catalog import write

    from trioforge.service.engine import Settings

    spec = importlib.util.spec_from_file_location("service_smoke_key", REPO / "scripts" / "service-smoke.py")
    smoke = importlib.util.module_from_spec(spec)
    sys.modules["service_smoke_key"] = smoke
    spec.loader.exec_module(smoke)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    settings = ServiceSettings(engine=Settings(catalog_path=str(write(tmp_path)), tables_root=str(frozen.ROOT), max_trios=2), workers=1, queue=4, proxy_key=KEY)
    server = uvicorn.Server(uvicorn.Config(create_app(settings), host="127.0.0.1", port=port, log_level="error", lifespan="on"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    until = time.time() + 60
    while not server.started and time.time() < until:
        time.sleep(0.05)
    assert server.started
    try:
        monkeypatch.setenv("SMOKE_KEY_TEST", KEY)
        assert smoke.main([f"http://127.0.0.1:{port}", "--proxy-key-env", "SMOKE_KEY_TEST"]) == 0
        passed = capsys.readouterr().out
        assert KEY not in passed and "9 of 9 checks passed" in passed
        assert smoke.main([f"http://127.0.0.1:{port}", "--timeout", "30"]) == 1
        failed = capsys.readouterr().out
        assert "0 of 9 checks passed" in failed and KEY not in failed
    finally:
        server.should_exit = True
        thread.join(30)
