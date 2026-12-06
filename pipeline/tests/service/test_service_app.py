"""The HTTP layer of the best-kit service: ``GET /v1/meta`` and ``POST /v1/best-kit``, over the engine and a pool of worker processes.

It is thin: it reads the body (never past its limit, never logged), refuses what the limits refuse before a worker is asked, joins identical requests that are in flight at once into one solve, hands the rest to the
pool (a full queue is a 503 that says when to ask again) and sends back what the worker made: the answer as the engine writes it, or a refusal with its stable code. A worker that does not answer by its deadline
gives the clean answer of a kit not found in time. These tests use FastAPI's own client; the ones with a pool of real processes are the slowest.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time

import pool_helpers
import pytest
from service_helpers import GatedPool, InlinePool, best_kit_cases, exact, request_of, solved_rows

pytest.importorskip("fastapi", reason="the HTTP layer needs the packages of requirements-service.txt")
httpx = pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from trioforge.service import engine as engine_module  # noqa: E402
from trioforge.service import schema  # noqa: E402
from trioforge.service.app import ServiceSettings, create_app  # noqa: E402
from trioforge.service.pool import WorkerPool  # noqa: E402

BASE = {"trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4, "evidence": "wiki", "buffs": "own"}
ROGUE = {**BASE, "trio": "war-mnk-rog", "role": "melee", "race": "HUM"}
CASES = best_kit_cases()


def post(client, document, **more):
    return client.post("/v1/best-kit", content=json.dumps(document), headers={"content-type": "application/json"}, **more)


def wait_for(condition, seconds=60):
    deadline = time.time() + seconds
    while not condition() and time.time() < deadline:
        time.sleep(0.02)
    assert condition()


def without_time(answer):
    return {**answer, "elapsed_ms": 0}


@pytest.fixture()
def inline(engine, monkeypatch):
    monkeypatch.setattr(engine_module, "_WORKER", engine)
    pool = InlinePool()
    yield pool
    pool.close()


@pytest.fixture()
def client(engine, inline):
    with TestClient(create_app(ServiceSettings(), pool=inline, engine=engine)) as client:
        yield client


# ---- meta -----------------------------------------------------------------------------------------------------------------


def test_meta_says_what_the_service_has(client, engine):
    reply = client.get("/v1/meta")
    assert reply.status_code == 200 and reply.headers["content-type"].startswith("application/json")
    meta = reply.json()
    assert meta["versions"] == engine.versions() and meta["levels"] == [50]
    assert len(meta["trios"]) == 560 and "pal-mnk-ber" in meta["trios"] and len(set(meta["trios"])) == 560
    assert "OGR" in meta["races"] and "tank" in meta["builds"] and "dw" in meta["setups"] and len(meta["buffs"]) == 8
    assert meta["limits"]["tier"] == 10 and meta["limits"]["reincarnations"] == 49 and meta["limits"]["budget_ms"] == 60000


def test_a_method_the_service_does_not_have_is_refused_by_the_framework_and_not_by_a_traceback(client):
    assert client.get("/v1/best-kit").status_code == 405
    assert client.post("/v1/meta").status_code == 405
    assert client.get("/v1/nothing").status_code == 404


# ---- the answer -----------------------------------------------------------------------------------------------------------


def test_a_request_gets_the_answer_of_the_engine_as_json(client, engine):
    reply = post(client, BASE)
    assert reply.status_code == 200 and reply.headers["content-type"].startswith("application/json") and reply.headers["cache-control"] == "no-store"
    answer = reply.json()
    assert without_time(answer) == without_time(engine.best_kit(BASE))
    assert list(answer) == ["versions", "key", "source", "status", "proven", "label", "setup", "F", "value", "kit", "buffs", "haste_assumed", "totals", "stats", "elapsed_ms"]
    assert reply.content == schema.encode(answer), "the bytes are the compact JSON of the answer"


def test_the_same_request_twice_is_the_same_key_and_the_same_bytes_but_for_the_time_it_took(client):
    document = {**BASE, "weights": {"multipliers": {"AC": 2}, "custom": {"ATK": 3}}, "budget_ms": 30000}
    first, second = post(client, document).json(), post(client, document).json()
    assert first["key"] == second["key"] and schema.encode(without_time(first)) == schema.encode(without_time(second))


# ---- refusals, with their codes ---------------------------------------------------------------------------------------------

REFUSALS = [
    (b"{", 400, "bad-json"), (b"[]", 400, "bad-request"), (b'{"trio": "pal-mnk-ber"}', 400, "bad-level"), (json.dumps({**BASE, "tier": 11}).encode(), 400, "bad-tier"),
    (json.dumps({**BASE, "weights": {"multipliers": {"AC": 3}}}).encode(), 400, "bad-weights"), (json.dumps({**BASE, "extra": 1}).encode(), 400, "bad-request"),
    (json.dumps({**BASE, "trio": "abc-def-ghi"}).encode(), 404, "unknown-trio"), (json.dumps({**BASE, "level": 51}).encode(), 404, "unknown-level"),
    (json.dumps({**BASE, "race": "XXX"}).encode(), 400, "bad-race"), (json.dumps({**BASE, "expect_release": "data-2020-01-01"}).encode(), 409, "release-changed"),
    (json.dumps({**BASE, "role": "caster"}).encode(), 400, "bad-role"), (json.dumps({**BASE, "setup": "stick"}).encode(), 400, "bad-setup"),
    (json.dumps({**ROGUE, "setup": "2h", "backstab": "main"}).encode(), 422, "no-piercer"), (b" " * (schema.MAX_BODY_BYTES + 1), 413, "too-large"),
]  # fmt: skip


@pytest.mark.parametrize(("body", "status", "code"), REFUSALS, ids=[code + str(n) for n, (_, _, code) in enumerate(REFUSALS)])
def test_every_refusal_has_its_status_and_its_stable_code_and_no_traceback(client, body, status, code):
    reply = client.post("/v1/best-kit", content=body, headers={"content-type": "application/json"})
    assert reply.status_code == status
    error = reply.json()["error"]
    assert error["code"] == code and isinstance(error["message"], str) and error["message"]
    assert set(error) <= {"code", "message", "field"} and "Traceback" not in reply.text and "File " not in reply.text


def test_a_request_the_limits_refuse_never_takes_a_place_in_the_pool(engine):
    pool = GatedPool()
    with TestClient(create_app(ServiceSettings(), pool=pool, engine=engine)) as client:
        for body, status, code in REFUSALS:
            if code in ("bad-role", "bad-setup", "no-piercer"):
                continue  # (what only the data of the trio can tell is asked of a worker)
            assert client.post("/v1/best-kit", content=body).status_code == status
    assert pool.jobs == []


def test_a_word_the_worker_refuses_with_comes_back_with_its_status(engine):
    pool = GatedPool()
    with TestClient(create_app(ServiceSettings(), pool=pool, engine=engine)) as client:
        sent = threading.Thread(target=lambda: results.append(post(client, {**BASE, "setup": "stick"})))  # (the setups a role plays depend on the pool of the trio: a worker says so; a role the trio is not offered is refused before it)
        results: list = []
        sent.start()
        deadline = time.time() + 20
        while not pool.jobs and time.time() < deadline:
            time.sleep(0.01)
        pool.release(0, {"ok": False, "code": "bad-setup", "message": schema.WORDS["bad-setup"]})
        sent.join(20)
    assert results[0].status_code == 400 and results[0].json()["error"] == {"code": "bad-setup", "message": schema.WORDS["bad-setup"]}


def test_a_worker_that_failed_is_a_500_that_says_nothing_of_how(engine):
    pool = GatedPool()
    with TestClient(create_app(ServiceSettings(), pool=pool, engine=engine)) as client:
        results: list = []
        sent = threading.Thread(target=lambda: results.append(post(client, BASE)))
        sent.start()
        while not pool.jobs:
            time.sleep(0.01)
        pool.release(0, {"ok": False, "code": "internal", "message": "boom: the body was SECRET"})
        sent.join(20)
    assert results[0].status_code == 500 and results[0].json() == {"error": {"code": "internal", "message": schema.WORDS["internal"]}}


# ---- nothing of a request is logged -----------------------------------------------------------------------------------------


def test_the_body_of_a_request_is_never_logged_and_never_sent_back(client, caplog):
    caplog.set_level(logging.DEBUG)
    secret = {**BASE, "deity": "SecretDeityName", "race": "SecretRaceName"}
    for document in (secret, {**BASE, "deity": "SecretDeityName"}, {**BASE, "deity": "SecretDeityName", "tier": 11}, {**BASE, "deity": "SecretDeityName", "weights": {"custom": {"HP": 1.2345678}}}):
        reply = post(client, document)
        assert "Secret" not in reply.text
    reply = client.post("/v1/best-kit", content=b'{"deity": "SecretDeityName"')
    assert "Secret" not in reply.text
    text = "\n".join(f"{record.name} {record.getMessage()} {record.args}" for record in caplog.records)
    assert "Secret" not in text and "pal-mnk-ber" not in text and "OGR" not in text


# ---- one solve for identical requests in flight ------------------------------------------------------------------------------


def run_concurrently(app, documents):
    async def go():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://service") as http:
            return await asyncio.gather(*(http.post("/v1/best-kit", content=json.dumps(document)) for document in documents))

    return asyncio.run(go())


@pytest.fixture()
def counted(monkeypatch):
    """The solve of a view, counted and slowed down a little so that requests overlap."""
    calls = []
    real = engine_module.solve_view

    def solve_view(*args, **kwargs):
        calls.append(kwargs.get("budget_ms"))
        time.sleep(0.4)
        return real(*args, **kwargs)

    monkeypatch.setattr(engine_module, "solve_view", solve_view)
    return calls


def test_identical_requests_in_flight_at_the_same_time_cost_one_solve_and_get_the_same_answer(engine, inline, counted):
    app = create_app(ServiceSettings(), pool=inline, engine=engine)
    replies = run_concurrently(app, [BASE, BASE, {**BASE, "weights": {}}, json.loads(json.dumps(BASE))])
    assert [reply.status_code for reply in replies] == [200] * 4
    assert len(counted) == 1 and len(inline.jobs) == 1
    assert len({reply.content for reply in replies}) == 1, "the others wait for the solve and get the very answer"
    assert replies[0].json()["status"] == "optimal"


def test_a_request_that_is_not_identical_costs_a_solve_of_its_own_and_one_that_comes_after_costs_another(engine, inline, counted):
    app = create_app(ServiceSettings(), pool=inline, engine=engine)
    replies = run_concurrently(app, [BASE, BASE, {**BASE, "tier": 0}, {**BASE, "budget_ms": 30000}])
    assert [reply.status_code for reply in replies] == [200] * 4
    assert len(counted) == 3, "a view of another tier, and the same view with another budget, are two more solves"
    assert replies[0].content == replies[1].content and replies[0].json()["key"] == replies[3].json()["key"] != replies[2].json()["key"]
    run_concurrently(app, [BASE])
    assert len(counted) == 4, "nothing is kept of an answer once it is sent"


def test_a_client_that_goes_away_does_not_stop_the_solve_the_others_wait_for(engine, inline, counted):
    app = create_app(ServiceSettings(), pool=inline, engine=engine)

    async def go():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://service") as http:
            first = asyncio.ensure_future(http.post("/v1/best-kit", content=json.dumps(BASE)))
            await asyncio.sleep(0.1)
            second = asyncio.ensure_future(http.post("/v1/best-kit", content=json.dumps(BASE)))
            await asyncio.sleep(0.1)
            first.cancel()
            return await second

    reply = asyncio.run(go())
    assert reply.status_code == 200 and reply.json()["status"] == "optimal" and len(counted) == 1


# ---- a full queue ---------------------------------------------------------------------------------------------------------


def test_a_full_queue_is_a_503_that_says_when_to_ask_again(engine):
    pool = WorkerPool(1, 0, function=pool_helpers.slow_job, retry_after_s=7)
    try:
        with TestClient(create_app(ServiceSettings(), pool=pool, engine=engine)) as client:
            held: list = []
            sent = threading.Thread(target=lambda: held.append(post(client, BASE)))
            sent.start()
            deadline = time.time() + 60
            while pool.pending < 1 and time.time() < deadline:
                time.sleep(0.01)
            refused = post(client, {**BASE, "tier": 0})
            assert refused.status_code == 503
            assert refused.json() == {"error": {"code": "busy", "message": schema.WORDS["busy"], "retry_after": 7}} and refused.headers["retry-after"] == "7"
            sent.join(60)
            assert held[0].status_code == 200, "the request that held the place is answered"
            assert post(client, {**BASE, "tier": 0}).status_code == 200, "and the place is free again"
    finally:
        pool.close()


# ---- the hard deadline ----------------------------------------------------------------------------------------------------


def test_a_worker_that_does_not_answer_gives_the_clean_answer_of_a_kit_not_found_in_time_and_is_replaced(engine):
    pool = WorkerPool(1, 0, function=pool_helpers.hang_job, hard_extra_s=0.3)
    try:
        with TestClient(create_app(ServiceSettings(), pool=pool, engine=engine)) as client:
            wait_for(lambda: pool.processes())
            first_worker = pool.processes()[0]
            began = time.perf_counter()
            reply = post(client, {**BASE, "budget_ms": 200})
            assert time.perf_counter() - began < 30
            answer = reply.json()
            assert reply.status_code == 200
            assert (answer["status"], answer["proven"], answer["label"], answer["F"], answer["kit"]) == ("time_limit", False, "not found in time", None, None)
            assert answer["key"] == engine.key_for({**BASE, "budget_ms": 200}) and answer["versions"] == engine.versions()
            first_worker.join(10)
            assert not first_worker.is_alive()
            wait_for(lambda: pool.processes())
            assert pool.processes()[0].pid != first_worker.pid, "another worker is in its place"
            assert post(client, {**BASE, "budget_ms": 200}).json()["label"] == "not found in time", "and it is held to the same deadline"
    finally:
        pool.close()


# ---- the real thing: worker processes with the real engine ---------------------------------------------------------------


@pytest.fixture(scope="module")
def real(settings):
    """The service as it is run: a pool of worker processes with an engine each, over the invented catalog."""
    app = create_app(ServiceSettings(engine=settings, workers=1, queue=4))
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize("case", CASES[::3], ids=lambda case: case["name"][:60])
def test_over_http_the_best_kit_of_a_fixture_view_is_the_fixture_answer(real, case):
    reply = post(real, request_of(case))
    answer = reply.json()
    assert reply.status_code == 200 and (answer["status"], answer["proven"]) == ("optimal", True)
    assert (answer["F"], answer["value"], answer["kit"], answer["buffs"], answer["haste_assumed"]) == (case["F"], case["value"], case["kit"], case["buffs"], case["hasteAssumed"])


def test_over_http_the_exact_value_is_the_value_of_a_published_row(real):
    rows = solved_rows()[::7]
    assert len(rows) >= 16
    for document, row in rows:
        answer = post(real, document).json()
        assert round(float(exact(answer["F"])), 2) == row["F"], (document, answer["F"], row["F"])


def test_over_http_a_view_that_needs_a_piercer_has_one_and_a_pool_with_none_is_refused(real):
    answer = post(real, {**ROGUE, "backstab": "any"}).json()
    assert answer["status"] == "optimal" and any((ident or "").startswith("w80923") for ident in answer["kit"])
    refused = post(real, {**ROGUE, "setup": "2h", "backstab": "main"})
    assert refused.status_code == 422 and refused.json()["error"]["code"] == "no-piercer"
    assert post(real, {**BASE, "role": "caster"}).json()["error"]["code"] == "bad-role"


def test_over_http_a_budget_that_is_gone_before_the_solve_is_gives_a_clean_answer(real):
    reply = post(real, {**BASE, "tier": 0, "setup": "1h-shield", "budget_ms": 1})
    answer = reply.json()
    assert reply.status_code == 200 and answer["status"] in ("time_limit", "optimal") and answer["proven"] == (answer["status"] != "time_limit")


def test_over_http_the_same_request_twice_is_the_same_answer_bytes_but_for_the_time(real):
    document = {**BASE, "weights": {"multipliers": {"SV": 2}}, "reincarnations": 3}
    first, second = post(real, document).json(), post(real, document).json()
    assert first["key"] == second["key"] and schema.encode(without_time(first)) == schema.encode(without_time(second))
    assert first["stats"]["cap"] == 540 and first["versions"] == real.get("/v1/meta").json()["versions"]


def test_weights_the_rules_refuse_that_the_schema_let_through_are_a_400_bad_weights_and_not_a_500(client, monkeypatch):
    from trioforge.precompute import grid

    def refuses(*args, **kwargs):
        raise ValueError("the rules do not take these weights")

    monkeypatch.setattr(grid, "with_weights", refuses)
    reply = post(client, {**BASE, "weights": {"multipliers": {"AC": 2}}})
    assert reply.status_code == 400 and reply.json()["error"]["code"] == "bad-weights"
    assert "rules do not take" not in reply.text


# ---- reading the body is bounded in time, the environment is read as ASCII digits, and a refusal of a worker keeps its field ----------


def test_the_settings_of_the_environment_are_ascii_digits_above_nothing_and_anything_else_is_the_default(monkeypatch):
    defaults = ServiceSettings.from_env()
    for text, want in (("3", 3), ("²", defaults.workers), ("٣", defaults.workers), ("0", defaults.workers), ("", defaults.workers), ("-1", defaults.workers), (" 3", defaults.workers)):
        monkeypatch.setenv("TRIOFORGE_SERVICE_WORKERS", text)
        assert ServiceSettings.from_env().workers == want, repr(text)
    monkeypatch.delenv("TRIOFORGE_SERVICE_WORKERS")
    for text, want in (("5", 5), ("²", defaults.queue), ("٥", defaults.queue)):
        monkeypatch.setenv("TRIOFORGE_SERVICE_QUEUE", text)
        assert ServiceSettings.from_env().queue == want, repr(text)
    monkeypatch.delenv("TRIOFORGE_SERVICE_QUEUE")
    for text, want in (("2", 2), ("³", defaults.engine.max_trios)):
        monkeypatch.setenv("TRIOFORGE_SERVICE_TRIOS", text)
        assert ServiceSettings.from_env().engine.max_trios == want, repr(text)


def test_a_refusal_that_comes_back_from_a_worker_keeps_the_field_it_is_about(engine):
    gated = GatedPool()
    with TestClient(create_app(ServiceSettings(), pool=gated, engine=engine)) as client:
        results = []
        sender = threading.Thread(target=lambda: results.append(post(client, BASE)))
        sender.start()
        wait_for(lambda: gated.jobs)
        gated.release(0, {"ok": False, "code": "bad-weights", "message": schema.WORDS["bad-weights"], "field": "weights"})
        sender.join(30)
    assert results[0].status_code == 400
    assert results[0].json() == {"error": {"code": "bad-weights", "message": schema.WORDS["bad-weights"], "field": "weights"}}


def raw_request(port, head, body=b"", then=b"", wait=0.0):
    """What a client does by hand: connect, send the head of a request and some of its body, send more after a while, and read what comes back."""
    import socket

    with socket.create_connection(("127.0.0.1", port), timeout=30) as connection:
        connection.sendall(head + body)
        if wait:
            time.sleep(wait)
        if then:
            try:
                connection.sendall(then)
            except OSError:
                pass
        connection.settimeout(30)
        received = b""
        while True:
            try:
                chunk = connection.recv(65536)
            except OSError:
                break
            if not chunk:
                break
            received += chunk
            if b"\r\n\r\n" in received and received.count(b"}") >= 1 and received.rstrip().endswith(b"}"):
                break
    return received


@pytest.mark.parametrize("path", ["/v1/best-kit", "/v1/upgrade"])
def test_a_client_that_sends_its_body_too_slowly_is_refused_with_slow_body_when_the_time_to_read_it_is_gone(engine, path):
    from uvicorn import Config, Server

    app = create_app(ServiceSettings(read_timeout_s=0.6), pool=GatedPool(), engine=engine)
    server = Server(Config(app, host="127.0.0.1", port=0, log_level="warning", lifespan="on"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        wait_for(lambda: server.started)
        port = server.servers[0].sockets[0].getsockname()[1]
        head = f"POST {path} HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: 500\r\n\r\n".encode()
        began = time.perf_counter()
        received = raw_request(port, head, b"{", then=b" ", wait=1.5)  # (a byte now and then: the handler is held open as long as the client likes, if the read has no end)
        assert time.perf_counter() - began < 10
        assert received.startswith(b"HTTP/1.1 408") and b'"code":"slow-body"' in received and b"Traceback" not in received
    finally:
        server.should_exit = True
        thread.join(30)


def test_the_time_to_read_a_body_is_ten_seconds_and_a_body_that_arrives_whole_is_not_held_to_it():
    assert ServiceSettings().read_timeout_s == 10.0
    assert schema.STATUS["slow-body"] == 408 and "slow-body" in schema.CODES
