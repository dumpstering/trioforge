"""``POST /v1/upgrade``: the Upgrade answers streamed, one JSON object a line, as the parts are made.

The response is ``application/x-ndjson``: a line for Equip now, a line for each step (or the one line of the best set, or of Every slot), and ``done``, always the last. What the limits and the data refuse is refused
before a line is sent, with the status of its code (and a full pool is a 503 before any line). A client that goes away ends the job: its worker is ended and replaced and its place in the pool is free again within a few
seconds, since nobody else waits for it (no single flight, and nothing of the request is kept). A worker that has not finished by the budget and five seconds more is ended, and the stream ends with a ``done`` that says
``time``. Nothing of the body is logged. The streaming is tested over a real server (uvicorn, in a thread), since a test client holds a response until it is whole.
"""

from __future__ import annotations

import json
import logging
import threading
import time

import pool_helpers
import pytest
from service_helpers import REPO, GatedPool, InlinePool, read

pytest.importorskip("fastapi", reason="the HTTP layer needs the packages of requirements-service.txt")
httpx = pytest.importorskip("httpx")
uvicorn = pytest.importorskip("uvicorn")

from fastapi.testclient import TestClient  # noqa: E402

from trioforge.service import engine as engine_module  # noqa: E402
from trioforge.service import schema  # noqa: E402
from trioforge.service.app import ServiceSettings, create_app  # noqa: E402
from trioforge.service.pool import WorkerPool  # noqa: E402

WEIGHTED = read(REPO / "fixtures" / "site" / "weighted.json")["cases"]
SCENARIO = {"race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki", "setup": "dw"}
BASE = {"mode": "farm-path", "trio": "pal-mnk-ber", "level": 50, "scenario": SCENARIO, "owned": [["w80158@0", 1]], "tier_mode": {"mode": "ready4"}, "steps": 3}


def lines_of(text):
    return [json.loads(line) for line in text.splitlines() if line]


def post(client, document, **more):
    return client.post("/v1/upgrade", content=json.dumps(document), headers={"content-type": "application/json"}, **more)


def wait_for(condition, seconds=60):
    deadline = time.time() + seconds
    while not condition() and time.time() < deadline:
        time.sleep(0.02)
    assert condition()


class Served:
    """An application served by uvicorn in a thread of this process: what a test needs to see a response arrive line by line, and a connection closed from the client's end."""

    def __init__(self, app):
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning", lifespan="on"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self):
        self.thread.start()
        wait_for(lambda: self.server.started)
        port = self.server.servers[0].sockets[0].getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        return self

    def __exit__(self, *exc):
        self.server.should_exit = True
        self.thread.join(30)


def request_of(owned_entries, steps):
    """A request that the stand-in worker (``pool_helpers.parts_job``) answers: it sends a part every tenth of a second for each owned entry."""
    return {**BASE, "owned": [[f"w{n + 1}@0", 1] for n in range(owned_entries)], "steps": steps}


@pytest.fixture()
def pool():
    made = WorkerPool(1, 0, function=pool_helpers.parts_job, retry_after_s=7)
    yield made
    made.close()


@pytest.fixture()
def app(engine, pool):
    return create_app(ServiceSettings(), pool=pool, engine=engine)


# ---- the stream -------------------------------------------------------------------------------------------------------------


def test_the_stream_is_ndjson_one_part_a_line_in_order_and_done_is_last(app):
    with TestClient(app) as client:
        reply = post(client, request_of(2, 3))
    assert reply.status_code == 200 and reply.headers["content-type"].startswith("application/x-ndjson") and reply.headers["cache-control"] == "no-store"
    assert reply.text.endswith("\n")
    parts = lines_of(reply.text)
    assert [part["type"] for part in parts] == ["step"] * 4 + ["done"] and [part["index"] for part in parts[:-1]] == [0, 1, 2, 3]
    assert parts[-1] == {"type": "done", "stopped": "limit", "steps": 3, "elapsed_ms": 0}
    assert all(line == schema.encode(json.loads(line)).decode() for line in reply.text.splitlines()), "each line is the compact JSON of its part"


def test_the_lines_arrive_as_the_parts_are_made_and_not_all_at_the_end(app):
    with Served(app) as server, httpx.Client(timeout=60) as client:
        began, arrivals = time.perf_counter(), []
        with client.stream("POST", server.url + "/v1/upgrade", content=json.dumps(request_of(5, 4))) as reply:
            assert reply.status_code == 200
            for line in reply.iter_lines():
                arrivals.append((time.perf_counter() - began, json.loads(line)["type"]))
    assert [kind for _, kind in arrivals] == ["step"] * 5 + ["done"]
    assert arrivals[-1][0] - arrivals[0][0] > 1.5, "the first line came well before the last: " + str(arrivals)
    assert all(later - earlier > 0.2 for (earlier, _), (later, _) in zip(arrivals[:4], arrivals[1:5]))


# ---- a client that goes away ----------------------------------------------------------------------------------------------------


def test_a_client_that_disconnects_frees_the_worker_and_its_place_within_a_few_seconds(app, pool):
    wait_for(lambda: pool.processes())
    first = pool.processes()[0]
    with Served(app) as server, httpx.Client(timeout=60) as client:
        with client.stream("POST", server.url + "/v1/upgrade", content=json.dumps(request_of(10, 8))) as reply:  # (a part every second, for eight seconds and more)
            lines = reply.iter_lines()
            assert json.loads(next(lines))["index"] == 0
            wait_for(lambda: pool.pending == 1)
        gone = time.perf_counter()  # (the connection is closed here, with the stream half read)
        wait_for(lambda: pool.pending == 0, 15)
        assert time.perf_counter() - gone < 6, "the pool has its place back within a few seconds"
        first.join(10)
        assert not first.is_alive(), "and the worker of the job was ended"
        wait_for(lambda: pool.processes() and pool.processes()[0].pid != first.pid)
        with client.stream("POST", server.url + "/v1/upgrade", content=json.dumps(request_of(1, 1))) as reply:
            assert [json.loads(line)["type"] for line in reply.iter_lines()] == ["step", "step", "done"], "another job runs in the pool, on the new worker"


def test_identical_requests_are_two_jobs_and_nothing_is_joined_or_kept(engine):
    gated = GatedPool()
    with TestClient(create_app(ServiceSettings(), pool=gated, engine=engine)) as client:
        results = []
        senders = [threading.Thread(target=lambda: results.append(post(client, request_of(1, 1)))) for _ in range(2)]
        for sender in senders:
            sender.start()
        wait_for(lambda: len(gated.jobs) == 2)
        for number in range(2):
            gated.part(number, {"type": "step", "index": 0})
            gated.part(number, {"type": "done", "stopped": "limit", "steps": 0, "elapsed_ms": 0})
            gated.release(number, {"ok": True})
        for sender in senders:
            sender.join(30)
    assert [reply.status_code for reply in results] == [200, 200] and len(gated.jobs) == 2
    assert gated.jobs[0]["kind"] == "upgrade" and gated.jobs[0]["request"]["owned"] == [["w1@0", 1]], "the job is the request, as the worker reads it"


# ---- a full pool and the refusals, before any line ---------------------------------------------------------------------------------


def test_a_full_pool_is_a_503_before_any_line_and_says_when_to_ask_again(app, pool):
    with Served(app) as server, httpx.Client(timeout=60) as client:
        with client.stream("POST", server.url + "/v1/upgrade", content=json.dumps(request_of(3, 3))) as held:
            lines = held.iter_lines()
            assert json.loads(next(lines))["index"] == 0
            refused = client.post(server.url + "/v1/upgrade", content=json.dumps(request_of(1, 1)))
            assert refused.status_code == 503 and refused.headers["retry-after"] == "7" and refused.headers["content-type"].startswith("application/json")
            assert refused.json() == {"error": {"code": "busy", "message": schema.WORDS["busy"], "retry_after": 7}}
            assert [json.loads(line)["type"] for line in lines] == ["step", "step", "step", "done"], "the stream that held the place goes on to its end"


REFUSALS = [
    (b"{", 400, "bad-json"), (b"[]", 400, "bad-request"), (json.dumps({**BASE, "mode": "best-kit"}).encode(), 400, "bad-mode"), (json.dumps({**BASE, "steps": 0}).encode(), 400, "bad-steps"),
    (json.dumps({**BASE, "steps": 9}).encode(), 400, "bad-steps"), (json.dumps({**{name: value for name, value in BASE.items() if name != "steps"}, "mode": "best-sets", "k": 4}).encode(), 400, "bad-k"),
    (json.dumps({**BASE, "owned": [[f"w{n + 1}@0", 1] for n in range(1001)]}).encode(), 400, "bad-owned"), (json.dumps({**BASE, "owned": [["w1", 1]]}).encode(), 400, "bad-owned"),
    (json.dumps({**BASE, "owned": [["w1@0", 100]]}).encode(), 400, "bad-owned"), (json.dumps({**BASE, "tier_mode": {"mode": "fixed", "N": 11}}).encode(), 400, "bad-tier-mode"),
    (json.dumps({**BASE, "trio": "abc-def-ghi"}).encode(), 404, "unknown-trio"), (json.dumps({**BASE, "level": 51}).encode(), 404, "unknown-level"),
    (json.dumps({**BASE, "expect_release": "data-2020-01-01"}).encode(), 409, "release-changed"), (json.dumps({**BASE, "scenario": {**SCENARIO, "race": "XXX"}}).encode(), 400, "bad-race"),
    (b" " * (schema.MAX_UPGRADE_BODY_BYTES + 1), 413, "too-large"),
]  # fmt: skip


@pytest.mark.parametrize(("body", "status", "code"), REFUSALS, ids=[code + str(n) for n, (_, _, code) in enumerate(REFUSALS)])
def test_every_refusal_has_its_status_and_code_before_a_line_and_takes_no_place_in_the_pool(engine, body, status, code):
    gated = GatedPool()
    with TestClient(create_app(ServiceSettings(), pool=gated, engine=engine)) as client:
        reply = client.post("/v1/upgrade", content=body)
    assert reply.status_code == status and reply.headers["content-type"].startswith("application/json")
    error = reply.json()["error"]
    assert error["code"] == code and "Traceback" not in reply.text and gated.jobs == []


def test_the_refusal_a_worker_makes_before_its_first_part_is_a_status_and_not_a_stream(engine):
    refusing = WorkerPool(1, 0, function=pool_helpers.refuses)
    try:
        with TestClient(create_app(ServiceSettings(), pool=refusing, engine=engine)) as client:
            reply = post(client, request_of(1, 1))
    finally:
        refusing.close()
    assert reply.status_code == 400 and reply.headers["content-type"].startswith("application/json")
    assert reply.json() == {"error": {"code": "unknown-item", "message": "An owned item (entry 2) is not in the item table.", "field": "owned"}}


def test_a_worker_that_failed_before_its_first_part_is_a_500_that_says_nothing_of_how(engine):
    gated = GatedPool()
    with TestClient(create_app(ServiceSettings(), pool=gated, engine=engine)) as client:
        results = []
        sender = threading.Thread(target=lambda: results.append(post(client, request_of(1, 1))))
        sender.start()
        wait_for(lambda: gated.jobs)
        gated.release(0, {"ok": False, "code": "internal", "message": "boom: the body was SECRET"})
        sender.join(30)
    assert results[0].status_code == 500 and results[0].json() == {"error": {"code": "internal", "message": schema.WORDS["internal"]}}


def test_a_worker_that_failed_after_some_parts_ends_the_stream_with_a_done_that_says_error(engine):
    gated = GatedPool()
    with TestClient(create_app(ServiceSettings(), pool=gated, engine=engine)) as client:
        results = []
        sender = threading.Thread(target=lambda: results.append(post(client, request_of(1, 3))))
        sender.start()
        wait_for(lambda: gated.jobs)
        gated.part(0, {"type": "step", "index": 0})
        gated.part(0, {"type": "step", "index": 1})
        gated.release(0, {"ok": False, "code": "internal", "message": "boom: the body was SECRET"})
        sender.join(30)
    parts = lines_of(results[0].text)
    assert results[0].status_code == 200 and [part["type"] for part in parts] == ["step", "step", "done"]
    assert parts[-1]["stopped"] == "error" and parts[-1]["steps"] == 1 and parts[-1]["error"] == {"code": "internal", "message": schema.WORDS["internal"]} and "SECRET" not in results[0].text


# ---- the hard deadline for the whole job ----------------------------------------------------------------------------------------


def test_a_worker_that_hangs_after_some_parts_is_ended_at_its_deadline_and_the_stream_ends_with_done_and_time(engine):
    hanging = WorkerPool(1, 0, function=pool_helpers.parts_then_hang, hard_extra_s=0.3)
    try:
        wait_for(lambda: hanging.processes())
        first = hanging.processes()[0]
        with TestClient(create_app(ServiceSettings(), pool=hanging, engine=engine)) as client:
            began = time.perf_counter()
            reply = post(client, {**request_of(1, 3), "budget_ms": 200})
            assert time.perf_counter() - began < 30
            parts = lines_of(reply.text)
            assert [part["type"] for part in parts] == ["step", "step", "done"] and parts[-1]["stopped"] == "time" and parts[-1]["steps"] == 1
            first.join(10)
            assert not first.is_alive()
            wait_for(lambda: hanging.processes() and hanging.processes()[0].pid != first.pid)
    finally:
        hanging.close()


def test_a_worker_that_gives_no_part_at_all_by_its_deadline_gives_a_stream_of_done_and_time(engine):
    hanging = WorkerPool(1, 0, function=pool_helpers.hang_job, hard_extra_s=0.3)
    try:
        with TestClient(create_app(ServiceSettings(), pool=hanging, engine=engine)) as client:
            reply = post(client, {**request_of(1, 3), "budget_ms": 200})
        parts = lines_of(reply.text)
        assert reply.status_code == 200 and [part["type"] for part in parts] == ["done"] and parts[0]["stopped"] == "time" and parts[0]["steps"] == 0
    finally:
        hanging.close()


# ---- nothing of the body is logged ------------------------------------------------------------------------------------------------


def test_the_body_of_an_upgrade_request_is_never_logged_or_sent_back(engine, caplog):
    inline = InlinePool()
    caplog.set_level(logging.DEBUG)
    secret = {**BASE, "owned": [["w80158@0SecretOwned", 1]], "scenario": {**SCENARIO, "deity": "SecretDeityName"}}
    try:
        with TestClient(create_app(ServiceSettings(), pool=inline, engine=engine)) as client:
            for document in (secret, {**BASE, "scenario": {**SCENARIO, "race": "SecretRaceName"}}, {**BASE, "scenario": {**SCENARIO, "deity": "SecretDeityName"}, "owned": [["w99999@4", 1]]}):
                reply = post(client, document)
                assert "Secret" not in reply.text and "w99999" not in reply.text
    finally:
        inline.close()
    text = "\n".join(f"{record.name} {record.getMessage()} {record.args}" for record in caplog.records)
    assert "Secret" not in text and "w80158" not in text and "w99999" not in text and "pal-mnk-ber" not in text


# ---- the real thing: worker processes with the real engine -------------------------------------------------------------------


@pytest.fixture(scope="module")
def real(settings):
    app = create_app(ServiceSettings(engine=settings, workers=1, queue=4))
    with TestClient(app) as client:
        yield client


def scenario_of(case):
    return {key: case["scenario"][key] for key in ("race", "role", "buffs", "evidence", "setup", "deity") if case["scenario"].get(key) is not None}


@pytest.mark.parametrize("case", WEIGHTED[::3], ids=lambda case: case["name"][:60])
def test_over_http_the_streamed_farm_path_is_the_fixtures_path(real, case):
    path = case["farmPath"]
    request = {"mode": "farm-path", "trio": "pal-mnk-ber", "level": 50, "scenario": scenario_of(case), "owned": case["owned"], "tier_mode": case["tierMode"], "steps": path["steps"], "weights": case["weights"]}
    reply = post(real, request)
    parts = lines_of(reply.text)
    assert reply.status_code == 200 and [part["type"] for part in parts] == ["step"] * (1 + len(path["path"])) + ["done"]
    assert (parts[0]["F"], parts[0]["kit"], parts[0]["buffs"]) == (case["equipNow"]["F"], case["equipNow"]["kit"], case["equipNow"]["buffs"]) and "versions" in parts[0]
    for part, want in zip(parts[1:-1], path["path"], strict=True):
        assert (part["ident"], part["kind"], part["F"], part["gain"], part["kit"], part["haste_assumed"]) == (want["ident"], want["kind"], want["F"], want["gain"], want["kit"], want["hasteAssumed"])
    assert parts[-1]["stopped"] == path["stopped"]


@pytest.mark.parametrize("case", WEIGHTED[1::4], ids=lambda case: case["name"][:60])
def test_over_http_the_best_sets_and_every_slot_are_the_fixtures_answers(real, case):
    base = {"trio": "pal-mnk-ber", "level": 50, "scenario": scenario_of(case), "owned": case["owned"], "tier_mode": case["tierMode"], "weights": case["weights"]}
    for want in case["bestSets"]:
        parts = lines_of(post(real, {**base, "mode": "best-sets", "k": want["k"]}).text)
        assert [part["type"] for part in parts] == ["step", "set", "done"]
        assert (parts[1]["F"], parts[1]["gain"], parts[1]["kit"], [a["ident"] for a in parts[1]["acquired"]]) == (want["F"], want["gain"], want["kit"], [a["ident"] for a in want["acquired"]])
    slots = case["everySlot"]
    parts = lines_of(post(real, {**base, "mode": "every-slot", "limit": slots["limit"], "kit": slots["kit"], "buffs": slots["buffs"]}).text)
    assert [part["type"] for part in parts] == ["step", "slots", "done"]
    assert [(row["place"], [(swap["ident"], swap["delta"]) for swap in row["swaps"]]) for row in parts[1]["rows"]] == [(row["place"], [(swap["ident"], swap["delta"]) for swap in row["swaps"]]) for row in slots["rows"]]


def test_over_http_an_ident_the_catalog_does_not_know_is_a_400_before_a_line_and_a_hidden_item_is_worn(real):
    case = WEIGHTED[0]
    base = {"mode": "farm-path", "trio": "pal-mnk-ber", "level": 50, "scenario": scenario_of(case), "owned": [*case["owned"], ["w99999@4", 1]], "tier_mode": case["tierMode"], "steps": 1}
    refused = post(real, base)
    assert refused.status_code == 400 and refused.json()["error"]["code"] == "unknown-item" and refused.json()["error"]["field"] == "owned"
    assert f"entry {len(case['owned']) + 1}" in refused.json()["error"]["message"]
    worn = lines_of(post(real, {**base, "owned": case["owned"]}).text)[0]["kit"]
    assert any(ident and ident.startswith("w90041") for ident in worn), "the hidden helm of the owned set is worn"


def test_the_engine_job_of_an_upgrade_is_the_generator_of_its_parts(engine, monkeypatch):
    monkeypatch.setattr(engine_module, "_WORKER", engine)
    job = {"kind": "upgrade", "request": {**BASE, "scenario": SCENARIO, "owned": WEIGHTED[0]["owned"], "steps": 2, "tier_mode": WEIGHTED[0]["tierMode"]}, "engine_hash": engine.engine_hash}
    stream, answer = engine_module.run_job(job), None
    parts = []
    try:
        while True:
            parts.append(next(stream))
    except StopIteration as stop:
        answer = stop.value
    assert [part["type"] for part in parts] == ["step", "step", "step", "done"] and answer == {"ok": True}
    refused = engine_module.run_job({**job, "request": {**job["request"], "owned": [["w99999@4", 1]]}})
    stream = refused
    with pytest.raises(StopIteration) as caught:
        next(stream)
    assert caught.value.value["ok"] is False and caught.value.value["code"] == "unknown-item" and caught.value.value["field"] == "owned"
    assert engine_module.run_job({**job, "engine_hash": "0" * 64}) == {"ok": False, "code": "internal", "message": schema.WORDS["internal"]}


# ---- a job whose future holds an exception ---------------------------------------------------------------------------------------


def test_a_job_whose_future_holds_an_exception_before_its_first_part_is_the_internal_refusal_and_never_an_exception_out_of_the_handler(engine):
    """A worker that died hard can leave the exception of its slot in the future of the job (``Job.set_exception``): reading the result of such a job raises, and that must not be what the visitor gets."""
    gated = GatedPool()
    with TestClient(create_app(ServiceSettings(), pool=gated, engine=engine), raise_server_exceptions=True) as client:
        results = []
        sender = threading.Thread(target=lambda: results.append(post(client, request_of(1, 1))))
        sender.start()
        wait_for(lambda: gated.futures)
        gated.futures[0].set_exception(RuntimeError("boom: the body was SECRET"))
        sender.join(30)
    assert results[0].status_code == 500 and results[0].json() == {"error": {"code": "internal", "message": schema.WORDS["internal"]}}


def test_a_job_whose_future_holds_an_exception_after_some_parts_ends_the_stream_with_a_last_done_that_says_error(engine):
    gated = GatedPool()
    with TestClient(create_app(ServiceSettings(), pool=gated, engine=engine), raise_server_exceptions=True) as client:
        results = []
        sender = threading.Thread(target=lambda: results.append(post(client, request_of(1, 3))))
        sender.start()
        wait_for(lambda: gated.futures)
        gated.part(0, {"type": "step", "index": 0})
        gated.part(0, {"type": "step", "index": 1})
        gated.futures[0].set_exception(RuntimeError("boom: the body was SECRET"))
        sender.join(30)
    parts = lines_of(results[0].text)
    assert results[0].status_code == 200 and [part["type"] for part in parts] == ["step", "step", "done"]
    assert parts[-1]["stopped"] == "error" and parts[-1]["error"] == {"code": "internal", "message": schema.WORDS["internal"]} and "SECRET" not in results[0].text


# ---- a client that goes away before the response starts --------------------------------------------------------------------------


def test_a_client_that_goes_away_after_the_first_part_but_before_the_response_iterates_its_stream_ends_the_job(engine):
    """The abort used to live in the ``finally`` of the generator of the stream, which never runs when the response fails to send its first message before the generator was started. The job is aborted whenever the response
    ends or is cancelled, however early."""
    import asyncio

    gated = GatedPool()
    app = create_app(ServiceSettings(), pool=gated, engine=engine)
    body = json.dumps(request_of(1, 3)).encode()
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http", "path": "/v1/upgrade", "raw_path": b"/v1/upgrade", "query_string": b"", "root_path": "",
        "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())], "client": ("127.0.0.1", 1), "server": ("kit.test", 80),
    }  # fmt: skip
    seen = []

    async def go():
        sent_body = []

        async def receive():
            if not sent_body:
                sent_body.append(True)
                return {"type": "http.request", "body": body, "more_body": False}
            await asyncio.Event().wait()  # (nothing more comes: the client has gone away without a word)

        async def send(message):
            seen.append(message["type"])
            if message["type"] == "http.response.start":
                raise OSError("the client went away")

        task = asyncio.ensure_future(app(scope, receive, send))
        for _ in range(2000):
            if gated.futures:
                break
            await asyncio.sleep(0.01)
        assert gated.futures, "the job reached the pool"
        gated.part(0, {"type": "step", "index": 0})  # (the first part arrives, and the handler returns the response)
        try:
            await asyncio.wait_for(task, 30)
        except BaseException:  # noqa: BLE001 - whatever the framework makes of a client that is gone
            pass

    asyncio.run(go())
    assert seen == ["http.response.start"], "the response never got to send its first message, so its stream was never iterated"
    assert gated.futures[0].aborted, "and the job was aborted all the same"


# ---- the done that is made up counts farm steps only -----------------------------------------------------------------------------

SETS = {"mode": "best-sets", "trio": "pal-mnk-ber", "level": 50, "scenario": SCENARIO, "owned": [["w80158@0", 1]], "tier_mode": {"mode": "ready4"}, "k": 2}
SLOTS = {"mode": "every-slot", "trio": "pal-mnk-ber", "level": 50, "scenario": SCENARIO, "owned": [["w80158@0", 1]], "tier_mode": {"mode": "ready4"}, "limit": 3}


@pytest.mark.parametrize(
    ("request_body", "parts", "ended", "farm_steps"),
    [
        (request_of(1, 3), [{"type": "step", "index": 0}, {"type": "step", "index": 1}, {"type": "step", "index": 2}], {"ok": False, "code": "deadline"}, 2),
        (request_of(1, 3), [{"type": "step", "index": 0}, {"type": "step", "index": 1}, {"type": "step", "index": 2}], {"ok": False, "code": "internal"}, 2),
        (request_of(1, 3), [{"type": "step", "index": 0}], {"ok": False, "code": "internal"}, 0),
        (SETS, [{"type": "step", "index": 0}, {"type": "set", "k": 2}], {"ok": False, "code": "deadline"}, 0),
        (SETS, [{"type": "step", "index": 0}], {"ok": False, "code": "internal"}, 0),
        (SLOTS, [{"type": "step", "index": 0}, {"type": "slots", "limit": 3, "rows": []}], {"ok": False, "code": "internal"}, 0),
        (SLOTS, [{"type": "step", "index": 0}, {"type": "slots", "limit": 3, "rows": []}], {"ok": False, "code": "deadline"}, 0),
    ],
    ids=["path, deadline", "path, fault", "path with Equip now only", "sets, deadline", "sets with Equip now only", "slots, fault", "slots, deadline"],
)
def test_the_done_the_app_makes_up_after_a_fault_or_a_deadline_counts_the_steps_of_a_farm_path_and_nothing_else(engine, request_body, parts, ended, farm_steps):
    """``steps`` of a ``done`` is how many farm steps the stream had: Equip now is no step of the path, and a set or the places of Every slot are not steps either."""
    gated = GatedPool()
    with TestClient(create_app(ServiceSettings(), pool=gated, engine=engine)) as client:
        results = []
        sender = threading.Thread(target=lambda: results.append(post(client, request_body)))
        sender.start()
        wait_for(lambda: gated.futures)
        for part in parts:
            gated.part(0, part)
        gated.release(0, ended)
        sender.join(30)
    made = lines_of(results[0].text)
    assert [part["type"] for part in made] == [*[part["type"] for part in parts], "done"]
    assert made[-1]["steps"] == farm_steps and made[-1]["stopped"] == ("time" if ended["code"] == "deadline" else "error")


# ---- the buffs of an Every slot kit -----------------------------------------------------------------------------------------------


def test_over_http_the_buffs_of_an_every_slot_kit_that_the_buff_set_cannot_have_on_are_a_400_with_a_stable_code_and_never_a_500(real, engine):
    """An id that the trio's buff set lacks, and a choice that cannot be on (two buffs that exclude each other, more buffs than the set allows), are the refusal ``bad-kit`` on ``buffs``."""
    case = WEIGHTED[0]
    raid = {**scenario_of(case), "buffs": "raid"}
    base = {"mode": "every-slot", "trio": "pal-mnk-ber", "level": 50, "scenario": raid, "owned": case["owned"], "tier_mode": case["tierMode"], "kit": case["everySlot"]["kit"], "buffs": [], "limit": 1}
    assert post(real, base).status_code == 200, "no buff at all is a choice"
    buffset = engine._context(schema.parse_upgrade_request(base)).buffsets["raid"]
    rivals = sorted(next(iter(buffset.conflicts)))
    free = [buff.id for buff in buffset.optional if not any(buff.id in pair for pair in buffset.conflicts)]
    assert len(free) > buffset.cardinality
    legal = sorted(free[: buffset.cardinality])
    assert post(real, {**base, "buffs": legal}).status_code == 200
    for name, ids in (("an id the set lacks", [987654321]), ("the largest id", [2**53 - 1]), ("buffs that exclude each other", rivals), ("more buffs than the set allows", sorted(free[: buffset.cardinality + 1]))):
        reply = post(real, {**base, "buffs": ids})
        assert reply.status_code == 400, name
        assert reply.json()["error"] == {"code": "bad-kit", "message": schema.WORDS["bad-kit"], "field": "buffs"}, name
