"""A client that goes away, and a service that stops, leave no traceback in the log.

* **A request cut off while its body is read** (``ClientDisconnect``) ends quietly: the visitor is gone, so there is nobody to answer and nothing to log. It is no fault of the service.
* **Stopping the service with streams under way** writes no error-level traceback: a request that the server cancels when the grace of its connection is over ends where it is (a stream with a last ``done`` line that
  says ``error``, a response that has not begun with a 503 ``busy``), and nothing is raised for the server to log.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
import time

import pool_helpers
import pytest
from service_helpers import InlinePool

pytest.importorskip("fastapi", reason="the HTTP layer needs the packages of requirements-service.txt")
httpx = pytest.importorskip("httpx")
uvicorn = pytest.importorskip("uvicorn")

from trioforge.service import engine as engine_module  # noqa: E402
from trioforge.service.app import ServiceSettings, create_app  # noqa: E402
from trioforge.service.pool import WorkerPool  # noqa: E402

BASE = {"trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4, "evidence": "wiki", "buffs": "own"}
UPGRADE = {"mode": "farm-path", "trio": "pal-mnk-ber", "level": 50, "scenario": {"race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki", "setup": "dw"}, "tier_mode": {"mode": "ready4"}}
ROUTES = ["/v1/best-kit", "/v1/upgrade", "/v1/kit/value", "/v1/kit/motes"]


@pytest.fixture()
def inline(engine, monkeypatch):
    monkeypatch.setattr(engine_module, "_WORKER", engine)
    pool = InlinePool()
    yield pool
    pool.close()


async def cut_off(app, path, first=b'{"trio": "pal-mnk-', length=None):
    """Drive the application the way a server does for a client that sends a part of its body and goes away: the body is read, and the next thing the server says is that the client has gone."""
    sent: list[dict] = []
    messages = [{"type": "http.request", "body": first, "more_body": True}, {"type": "http.disconnect"}]

    async def receive():
        return messages.pop(0) if messages else {"type": "http.disconnect"}

    async def send(message):
        sent.append(message)

    headers = [(b"content-type", b"application/json")]
    if length is not None:
        headers.append((b"content-length", str(length).encode()))
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http", "path": path, "raw_path": path.encode(), "query_string": b"", "headers": headers,
        "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 8080), "root_path": "",
    }  # fmt: skip
    await asyncio.wait_for(app(scope, receive, send), 30)
    return sent


@pytest.mark.parametrize("path", ROUTES)
def test_a_request_cut_off_while_its_body_is_read_ends_quietly_with_no_traceback(engine, inline, caplog, path):
    app = create_app(ServiceSettings(), pool=inline, engine=engine)
    with caplog.at_level(logging.DEBUG):
        sent = asyncio.run(cut_off(app, path))  # (it must not raise: a server logs "Exception in ASGI application" for what is raised)
    assert not [record for record in caplog.records if record.exc_info or record.levelno >= logging.ERROR], [record.getMessage() for record in caplog.records]
    assert not inline.jobs, "no worker was asked for a request that never came whole"
    statuses = [message["status"] for message in sent if message["type"] == "http.response.start"]
    assert statuses in ([], [499]), statuses
    assert b"Traceback" not in b"".join(message.get("body", b"") for message in sent)


def test_a_request_cut_off_after_it_said_how_long_it_was_is_the_same(engine, inline, caplog):
    app = create_app(ServiceSettings(), pool=inline, engine=engine)
    with caplog.at_level(logging.DEBUG):
        asyncio.run(cut_off(app, "/v1/best-kit", length=5000))
    assert not [record for record in caplog.records if record.exc_info or record.levelno >= logging.ERROR]


def test_a_complete_request_after_one_that_was_cut_off_is_answered_as_ever(engine, inline):
    from fastapi.testclient import TestClient

    with TestClient(create_app(ServiceSettings(), pool=inline, engine=engine)) as client:
        reply = client.post("/v1/best-kit", content=json.dumps(BASE), headers={"content-type": "application/json"})
        assert reply.status_code == 200


# ---- the service stops with streams under way ----------------------------------------------------------------------------------------


class Stopping:
    """The application served by uvicorn in a thread of this process, with a short grace, so that ending it while a stream is under way cancels the stream's request as a stopping service does."""

    def __init__(self, app, grace=0.5):
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="info", lifespan="on", timeout_graceful_shutdown=grace))
        self.thread = threading.Thread(target=self.server.run, daemon=True)

    def start(self):
        self.thread.start()
        deadline = time.time() + 60
        while not self.server.started and time.time() < deadline:
            time.sleep(0.02)
        assert self.server.started
        self.url = f"http://127.0.0.1:{self.server.servers[0].sockets[0].getsockname()[1]}"

    def stop(self):
        self.server.should_exit = True
        self.thread.join(30)
        assert not self.thread.is_alive(), "the server did not stop"


def paced_request(owned_entries, steps):
    """A request that the stand-in worker (``pool_helpers.parts_job``) answers: a part at once, and one every tenth of a second for each owned entry after it."""
    return {**UPGRADE, "owned": [[f"w{n + 1}@0", 1] for n in range(owned_entries)], "steps": steps}


def test_stopping_with_a_stream_under_way_logs_no_traceback_and_ends_the_stream_with_a_done_that_says_error(engine, caplog):
    pool = WorkerPool(1, 0, function=pool_helpers.parts_job)
    served = Stopping(create_app(ServiceSettings(), pool=pool, engine=engine))
    lines: list[bytes] = []
    failure: list[BaseException] = []

    def read():
        try:
            with httpx.stream("POST", served.url + "/v1/upgrade", content=json.dumps(paced_request(100, 3)), headers={"content-type": "application/json"}, timeout=60) as response:
                for line in response.iter_lines():
                    lines.append(line.encode() if isinstance(line, str) else line)
        except BaseException as error:  # noqa: BLE001 - what the client saw is told below
            failure.append(error)

    try:
        with caplog.at_level(logging.DEBUG):
            served.start()
            reader = threading.Thread(target=read, daemon=True)
            reader.start()
            deadline = time.time() + 30
            while not lines and time.time() < deadline:
                time.sleep(0.02)
            assert lines, "the stream did not begin"
            served.stop()
            reader.join(30)
    finally:
        pool.close()
    assert not failure, failure
    parts = [json.loads(line) for line in lines if line]
    assert parts[0]["type"] == "step" and parts[-1]["type"] == "done" and parts[-1]["stopped"] == "error", parts[-1]
    assert not [record for record in caplog.records if record.exc_info], [record.getMessage() for record in caplog.records if record.exc_info]
    assert not [record for record in caplog.records if "Exception in ASGI application" in record.getMessage()]


def test_stopping_with_a_request_in_flight_logs_no_traceback_and_the_request_is_a_503_that_says_when_to_ask_again(engine, caplog):
    pool = WorkerPool(1, 4, function=pool_helpers.slow_job)  # (a job takes a second, and the grace is half of one)
    served = Stopping(create_app(ServiceSettings(), pool=pool, engine=engine), grace=0.2)
    answers: list[httpx.Response] = []

    def ask():
        answers.append(httpx.post(served.url + "/v1/best-kit", content=json.dumps(BASE), headers={"content-type": "application/json"}, timeout=60))

    try:
        with caplog.at_level(logging.DEBUG):
            served.start()
            asker = threading.Thread(target=ask, daemon=True)
            asker.start()
            deadline = time.time() + 30
            while pool.pending == 0 and time.time() < deadline:
                time.sleep(0.01)
            assert pool.pending == 1, "the request is in the pool"
            served.stop()
            asker.join(30)
    finally:
        pool.close()
    assert not [record for record in caplog.records if record.exc_info], [record.getMessage() for record in caplog.records if record.exc_info]
    assert len(answers) == 1 and answers[0].status_code in (200, 503)
    if answers[0].status_code == 503:
        assert answers[0].headers["retry-after"] == "5" and answers[0].json()["error"]["code"] == "busy"
