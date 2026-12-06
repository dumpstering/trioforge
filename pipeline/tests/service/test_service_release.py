"""The release handshake from the service's side, and what the service lets a browser or a proxy keep.

A page names the release it was built for in every request (``expect_release``), and reads in every answer what the answer was made under (``versions``). Three rules of the service are pinned here, because the page relies on each:

* **The release is checked before the level.** A request that expects another release is refused with ``release-changed`` (409) whatever its level is, for every level the parser takes (1 to 100: ``MAX_LEVEL``), so a page of an old release
  talking to a service of a new level reads "the data was updated" and never "no data for this level". A request that expects this release and a level the service does not have is ``unknown-level`` (404). A level the parser does not take
  (999) is ``bad-level`` (400) before either, since nothing is looked up for a request that is not well formed.
* **Every answer says what it was made under.** ``versions`` holds ``data_release`` and ``rules_version`` in the answer of the best kit, of the value of a kit, of the motes and of ``GET /v1/meta``, and in the first part of an Upgrade
  stream and in no other part of it. Two releases made from one catalog share a name, and so can two releases that change only the rules, so a page compares both with its own.
* **Every answer of an endpoint is ``Cache-Control: no-store``**, whatever the endpoint and the status (the table is :data:`MATRIX`, with a full pool and a fault of the worker): an answer is made for one request, under one release, and is
  never kept by a browser or a proxy, so a reload after a release is never answered from a copy of the old one. (The one exception is the framework's own 404 and 405 for a path or a method that is no endpoint: held apart, and no page asks for them.)
"""

from __future__ import annotations

import json
import threading
import time

import pytest
from service_helpers import GatedPool, InlinePool

pytest.importorskip("fastapi", reason="the HTTP layer needs the packages of requirements-service.txt")
httpx = pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from trioforge.model.items import SLOT_INSTANCES  # noqa: E402
from trioforge.service import engine as engine_module  # noqa: E402
from trioforge.service import schema  # noqa: E402
from trioforge.service.app import ServiceSettings, create_app  # noqa: E402
from trioforge.service.schema import RequestError  # noqa: E402

VIEW = {"trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki"}
EMPTY = [None] * len(SLOT_INSTANCES)
#: one valid request of each kind the page makes, for the service of the fixture world (level 50)
REQUESTS = {
    "best-kit": ("/v1/best-kit", {**VIEW, "setup": "dw", "tier": 4}),
    "upgrade": ("/v1/upgrade", {"mode": "farm-path", "trio": VIEW["trio"], "level": 50, "scenario": {"race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki", "setup": "dw"}, "owned": [["w80158@0", 1]], "tier_mode": {"mode": "ready4"}, "steps": 1}),
    "kit-value": ("/v1/kit/value", {"want": "value", **VIEW, "kit": EMPTY}),
    "kit-motes": ("/v1/kit/motes", {**VIEW, "setup": "dw", "kit": EMPTY, "motes": 5}),
}
OLD = "data-2020-01-01"
#: the three kinds of Upgrade stream, with the mode and the fields of the mode (the request of the farm path without its steps, for the one owned item)
UPGRADES = [("farm path", {"mode": "farm-path", "steps": 2}), ("best sets", {"mode": "best-sets", "k": 2}), ("every slot", {"mode": "every-slot"})]


def call(engine, kind, document):
    """What the engine does with a request of ``kind`` before it solves anything: the refusal it raises, or None."""
    try:
        if kind == "best-kit":
            engine.validate(document)
        elif kind == "upgrade":
            next(engine.upgrade(document))
        elif kind == "kit-value":
            engine.kit(document)
        else:
            engine.motes(document)
    except RequestError as error:
        return error
    return None


# ---- the release is checked before the level -----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("level", [1, 49, 51, 55, 60, 99, 100])
@pytest.mark.parametrize("kind", list(REQUESTS))
def test_a_request_that_expects_an_old_release_is_refused_with_release_changed_before_the_level_is_looked_at(engine, kind, level):
    """A level from 1 to 100 that the service does not have (it has 50): the release is looked at first, in every kind of request."""
    _, document = REQUESTS[kind]
    version = engine.versions()["data_release"]
    error = call(engine, kind, {**document, "level": level, "expect_release": OLD})
    assert error is not None and (error.code, error.status) == ("release-changed", 409), (kind, level, error and error.code)
    again = call(engine, kind, {**document, "level": level, "expect_release": version})  # (the right release and a level the service does not have: no data for the level)
    assert again is not None and (again.code, again.status) == ("unknown-level", 404), (kind, level, again and again.code)


@pytest.mark.parametrize("kind", list(REQUESTS))
def test_a_level_the_parser_does_not_take_is_refused_as_such_whatever_release_is_expected(engine, kind):
    """999 is past ``MAX_LEVEL`` (100): the request is not well formed, and nothing is looked up for it. This is the one level for which the release is not looked at first."""
    assert schema.MAX_LEVEL == 100
    _, document = REQUESTS[kind]
    for release in (OLD, engine.versions()["data_release"]):
        error = call(engine, kind, {**document, "level": 999, "expect_release": release})
        assert error is not None and (error.code, error.status) == ("bad-level", 400), (kind, release)


@pytest.mark.parametrize("kind", list(REQUESTS))
def test_the_right_release_and_the_right_level_are_not_refused(engine, kind):
    _, document = REQUESTS[kind]
    assert call(engine, kind, {**document, "expect_release": engine.versions()["data_release"]}) is None


# ---- every answer says what it was made under ------------------------------------------------------------------------------------------------------


def test_every_answer_names_the_release_and_the_rules_it_was_made_under_and_a_stream_does_in_its_first_part_only(engine):
    made = engine.versions()
    assert set(made) >= {"data_release", "rules_version"} and all(isinstance(made[name], str) and made[name] for name in ("data_release", "rules_version"))
    shown = lambda answer: {name: answer["versions"][name] for name in ("data_release", "rules_version")}  # noqa: E731
    wanted = {name: made[name] for name in ("data_release", "rules_version")}
    assert shown(engine.meta()) == wanted
    assert shown(engine.best_kit(REQUESTS["best-kit"][1])) == wanted
    assert shown(engine.kit(REQUESTS["kit-value"][1])) == wanted
    assert shown(engine.motes(REQUESTS["kit-motes"][1])) == wanted
    for label, more in UPGRADES:
        parts = list(engine.upgrade({**{name: value for name, value in REQUESTS["upgrade"][1].items() if name not in ("mode", "steps")}, **more}))
        assert len(parts) >= 3, label
        assert (parts[0]["type"], parts[0]["index"]) == ("step", 0), label  # (every mode starts with Equip now: step 0)
        assert shown(parts[0]) == wanted, label
        assert parts[-1]["type"] == "done", label  # (and ends with the end of the stream)
        assert [index for index, part in enumerate(parts) if "versions" in part] == [0], label  # (the first part says what it was made under, and no other part does)
        # each mode answers in its own shape: one shape answered three times is not three modes
        own = {"best sets": "set", "every slot": "slots"}.get(label)
        if own is not None:
            assert [part["type"] for part in parts] == ["step", own, "done"], label  # (Equip now, the one part of the mode's own kind, the end)
            assert parts[-1]["stopped"] == "finished", label
        else:
            assert {part["type"] for part in parts} == {"step", "done"}, label  # (the path is steps and an end, and no set and no slots)
            # and in this order: Equip now first (a step of index 0, which says what the stream is made under), the steps after it counted from 1, and exactly one end, which is the last part
            assert (parts[0]["type"], parts[0]["index"]) == ("step", 0) and "versions" in parts[0], label
            assert [part["type"] for part in parts].count("done") == 1 and parts[-1]["type"] == "done", label
            assert [part["index"] for part in parts[1:-1]] == list(range(1, len(parts) - 1)), label
            assert any(part["type"] == "step" and part["index"] >= 1 for part in parts) or parts[-1]["stopped"] in ("no-gain", "time", "stopped"), label  # (a step after Equip now, or an end that says why there is none)


# ---- what a browser or a proxy may keep: nothing, by endpoint and by status -------------------------------------------------------------------------------


def run_with(engine, monkeypatch, *, capacity=8):
    monkeypatch.setattr(engine_module, "_WORKER", engine)
    pool = InlinePool(capacity=capacity)
    return pool, TestClient(create_app(ServiceSettings(), pool=pool, engine=engine))


def sent(client, kind, document=None, **more):
    path, base = REQUESTS[kind]
    return client.post(path, content=json.dumps(base if document is None else document), headers={"content-type": "application/json"}, **more)


#: every endpoint and every status the service answers with that a test can reach without a second process, and how the request is made: ``(label, status, how)``. The rule of each is the same, ``no-store``. (A full pool, a fault of the worker
#: and the deadline are held below and in the tests of the routes; the framework's own answers for a path or a method that is no endpoint are held apart.)
MATRIX = [
    ("meta", 200, lambda client, engine: client.get("/v1/meta")),
    *[(kind, 200, (lambda kind: lambda client, engine: sent(client, kind))(kind)) for kind in REQUESTS],
    *[(kind, 400, (lambda kind: lambda client, engine: client.post(REQUESTS[kind][0], content=b"{not json", headers={"content-type": "application/json"}))(kind)) for kind in REQUESTS],
    *[(kind, 400, (lambda kind: lambda client, engine: sent(client, kind, {**REQUESTS[kind][1], "level": 999}))(kind)) for kind in REQUESTS],
    *[(kind, 404, (lambda kind: lambda client, engine: sent(client, kind, {**REQUESTS[kind][1], "trio": "abc-def-ghi"}))(kind)) for kind in REQUESTS],
    *[(kind, 404, (lambda kind: lambda client, engine: sent(client, kind, {**REQUESTS[kind][1], "level": 60}))(kind)) for kind in REQUESTS],
    *[(kind, 409, (lambda kind: lambda client, engine: sent(client, kind, {**REQUESTS[kind][1], "expect_release": OLD}))(kind)) for kind in REQUESTS],
    *[(kind, 413, (lambda kind: lambda client, engine: client.post(REQUESTS[kind][0], content=b" " * (schema.MAX_UPGRADE_BODY_BYTES + 1), headers={"content-type": "application/json"}))(kind)) for kind in REQUESTS],
]


@pytest.mark.parametrize(("label", "status", "how"), MATRIX, ids=[f"{label}-{status}-{n}" for n, (label, status, _) in enumerate(MATRIX)])
def test_every_answer_of_every_endpoint_is_no_store_whatever_its_status(engine, monkeypatch, label, status, how):
    pool, client = run_with(engine, monkeypatch)
    try:
        with client:
            reply = how(client, engine)
    finally:
        pool.close()
    assert reply.status_code == status, (label, reply.status_code, reply.text[:200])
    assert reply.headers["cache-control"] == "no-store", (label, status, dict(reply.headers))


@pytest.mark.parametrize("kind", list(REQUESTS))
def test_a_full_pool_is_a_503_with_a_time_to_wait_and_no_store(engine, monkeypatch, kind):
    pool, client = run_with(engine, monkeypatch, capacity=0)
    try:
        with client:
            full = sent(client, kind)
    finally:
        pool.close()
    assert full.status_code == 503 and full.headers["cache-control"] == "no-store" and "retry-after" in full.headers


@pytest.mark.parametrize("kind", ["best-kit", "upgrade", "kit-value", "kit-motes"])
def test_a_fault_of_the_worker_is_a_500_and_no_store(engine, kind):
    pool = GatedPool()
    with TestClient(create_app(ServiceSettings(), pool=pool, engine=engine)) as client:
        results: list = []
        asking = threading.Thread(target=lambda: results.append(sent(client, kind)))
        asking.start()
        deadline = time.time() + 60
        while not pool.jobs and time.time() < deadline:
            time.sleep(0.01)
        pool.release(0, {"ok": False, "code": "internal", "message": "a fault of the worker"})
        asking.join(30)
    assert results[0].status_code == 500 and results[0].headers["cache-control"] == "no-store"


def test_the_answers_of_the_framework_for_a_path_or_a_method_that_is_no_endpoint_carry_no_cache_rule_and_no_page_asks_for_them(client_without_pool):
    """The one place where the service says nothing about caching: a 404 for a path that is no route and a 405 for a route asked with another method are the framework's own answers, with no ``Cache-Control``. Nothing of the
    page can ask for them (it calls the five routes with their methods), and the site's worker never passes them on (it answers a path or a method that is not one of the five itself, in JSON, ``no-store``, which
    ``tests-js/proxy-worker.test.mjs`` holds). If the service ever adds the header to them this test is the one to change."""
    with client_without_pool as client:
        for reply in (client.get("/v1/nothing"), client.post("/v1/meta"), client.get("/v1/best-kit"), client.get("/v1/upgrade")):
            assert reply.status_code in (404, 405) and "cache-control" not in reply.headers, (reply.status_code, dict(reply.headers))


@pytest.fixture()
def client_without_pool(engine):
    return TestClient(create_app(ServiceSettings(), pool=InlinePool(), engine=engine))


def test_an_answer_that_is_a_stream_is_no_store_and_a_refusal_before_its_first_line_is_a_plain_one(engine, monkeypatch):
    pool, client = run_with(engine, monkeypatch)
    try:
        with client:
            streamed = sent(client, "upgrade")
            refused = sent(client, "upgrade", {**REQUESTS["upgrade"][1], "expect_release": OLD})
    finally:
        pool.close()
    assert streamed.status_code == 200 and streamed.headers["content-type"].startswith("application/x-ndjson") and streamed.headers["cache-control"] == "no-store"
    assert refused.status_code == 409 and refused.headers["content-type"].startswith("application/json") and refused.headers["cache-control"] == "no-store"
    assert refused.json()["error"]["code"] == "release-changed"
