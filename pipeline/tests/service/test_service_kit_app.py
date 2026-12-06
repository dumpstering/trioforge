"""``POST /v1/kit/value`` and ``POST /v1/kit/motes``: the value of a kit, its best buffs, its rates and the order of motes over HTTP, through the pool.

The answers are the engine's (``test_service_kit.py`` holds those to the browser's own code); what is held here is what the HTTP layer adds: the limits and the data refused before a worker is asked, a worker's refusal
with its status and its field, a full pool, a worker that does not answer by its deadline, and that a visitor's kit is never joined with another's, kept, logged or sent back. The tests with a pool of real worker
processes are the slowest.
"""

from __future__ import annotations

import json
import logging
import threading
import time

import frozen
import pool_helpers
import pytest
from kit_reference_fixture import FIXTURE
from kit_reference_fixture import catalog as reference_catalog
from service_helpers import GatedPool, InlinePool
from test_service_kit import browser_shaped, request_of

pytest.importorskip("fastapi", reason="the HTTP layer needs the packages of requirements-service.txt")
httpx = pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from trioforge.model.items import SLOT_INSTANCES  # noqa: E402
from trioforge.service import engine as engine_module  # noqa: E402
from trioforge.service import schema  # noqa: E402
from trioforge.service.app import KIT_BUDGET_S, ServiceSettings, create_app  # noqa: E402
from trioforge.service.engine import Engine, Settings  # noqa: E402
from trioforge.service.pool import WorkerPool  # noqa: E402

VIEW = {"trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "buffs": "group", "evidence": "wiki"}
KIT = [None] * len(SLOT_INSTANCES)
KIT[0], KIT[13], KIT[20], KIT[21] = "w90001@4", "w90029@4", "w80988@4", "w80113@0"
VALUE = {"want": "value", **VIEW, "kit": KIT}
BEST = {"want": "best_buffs", **VIEW, "setup": "dw", "kit": KIT}
RATES = {"want": "rates", **VIEW, "setup": "dw", "kit": KIT, "weights": {"multipliers": {"AC": 2}}}
MOTES = {**VIEW, "setup": "dw", "kit": KIT, "motes": 5}
CASES = [case for case in json.loads(FIXTURE.read_text(encoding="utf-8"))["cases"] if case["world"] == "plain" and case["searchLimit"] is None]


def post(client, path, document, **more):
    return client.post(path, content=json.dumps(document), headers={"content-type": "application/json"}, **more)


def value(client, document):
    return post(client, "/v1/kit/value", document)


def motes(client, document):
    return post(client, "/v1/kit/motes", document)


def without_time(answer):
    return {**answer, "elapsed_ms": 0}


@pytest.fixture(scope="module")
def kit_engine(tmp_path_factory):
    path = tmp_path_factory.mktemp("kit-app") / "catalog.json"
    path.write_bytes(json.dumps(reference_catalog(), sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return Engine(Settings(catalog_path=str(path), tables_root=str(frozen.ROOT), max_trios=4))


@pytest.fixture()
def inline(kit_engine, monkeypatch):
    monkeypatch.setattr(engine_module, "_WORKER", kit_engine)
    pool = InlinePool()
    yield pool
    pool.close()


@pytest.fixture()
def client(kit_engine, inline):
    with TestClient(create_app(ServiceSettings(), pool=inline, engine=kit_engine)) as client:
        yield client


# ---- the answers ----------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("document", [VALUE, BEST, RATES, {**VALUE, "kit": [None] * 22}], ids=["value", "best_buffs", "rates", "nothing worn"])
def test_a_kit_request_gets_the_answer_of_the_engine_as_json(client, kit_engine, document):
    reply = value(client, document)
    assert reply.status_code == 200 and reply.headers["content-type"] == "application/json" and reply.headers["cache-control"] == "no-store"
    assert without_time(reply.json()) == without_time(kit_engine.kit(document))
    assert reply.json()["want"] == document["want"] and reply.json()["versions"] == kit_engine.versions()


def test_the_order_of_motes_gets_the_answer_of_the_engine_as_json(client, kit_engine):
    reply = motes(client, MOTES)
    assert reply.status_code == 200 and without_time(reply.json()) == without_time(kit_engine.motes(MOTES))
    answer = reply.json()
    assert answer["want"] == "motes" and answer["ending"] == "motes" and answer["spent"] == 5 and len(answer["steps"]) == 5 and answer["steps"][0]["line"] == 1


def test_the_service_says_the_names_of_the_places_of_a_kit_in_order(client):
    meta = client.get("/v1/meta").json()
    assert meta["places"] == list(SLOT_INSTANCES) and len(meta["places"]) == 22 == meta["limits"]["kit_places"]
    assert meta["limits"]["motes"] == schema.MAX_MOTES and meta["wants"] == ["value", "best_buffs", "rates"]


def test_a_kit_that_is_left_out_in_part_says_where_by_name_and_why(client):
    answer = value(client, {**VALUE, "kit": [*KIT[:20], "w80524@4", "w80583@4"]}).json()
    assert answer["setup"] == "2h" and answer["left"] == [{"index": 21, "place": "SECONDARY", "reason": "hands"}]
    assert value(client, {**VALUE, "kit": [None] * 21 + ["w80988@4"]}).json()["left"] == [{"index": 21, "place": "SECONDARY", "reason": "slot"}]


def test_a_method_the_service_does_not_have_is_refused_by_the_framework(client):
    assert client.get("/v1/kit/value").status_code == 405
    assert client.get("/v1/kit/motes").status_code == 405
    assert client.put("/v1/kit/value", content=b"{}").status_code == 405


# ---- refusals, with their codes ---------------------------------------------------------------------------------------------

REFUSALS = [
    ("value", b"{", 400, "bad-json"), ("value", b"[]", 400, "bad-request"), ("value", json.dumps({**VALUE, "want": "motes"}).encode(), 400, "bad-want"), ("value", json.dumps({**VALUE, "kit": KIT[:21]}).encode(), 400, "bad-kit"),
    ("value", json.dumps({**VALUE, "kit": ["w1@11", *KIT[1:]]}).encode(), 400, "bad-kit"), ("value", json.dumps({**VALUE, "setup": "dw"}).encode(), 400, "bad-request"),
    ("value", json.dumps({**VALUE, "made_for": "dw"}).encode(), 400, "bad-made-for"), ("value", json.dumps({**VALUE, "trio": "abc-def-ghi"}).encode(), 404, "unknown-trio"),
    ("value", json.dumps({**VALUE, "level": 51}).encode(), 404, "unknown-level"), ("value", json.dumps({**VALUE, "race": "XXX"}).encode(), 400, "bad-race"),
    ("value", json.dumps({**VALUE, "role": "caster"}).encode(), 400, "bad-role"), ("value", json.dumps({**VALUE, "expect_release": "data-2020-01-01"}).encode(), 409, "release-changed"),
    ("value", json.dumps({**BEST, "weights": {"multipliers": {"AC": 3}}}).encode(), 400, "bad-weights"), ("value", json.dumps({**BEST, "setup": "best"}).encode(), 400, "bad-setup"),
    ("value", b" " * (schema.MAX_BODY_BYTES + 1), 413, "too-large"),
    ("motes", b"{", 400, "bad-json"), ("motes", json.dumps({**MOTES, "want": "motes"}).encode(), 400, "bad-request"), ("motes", json.dumps({**MOTES, "chosen": [2, 1]}).encode(), 400, "bad-chosen"),
    ("motes", json.dumps({**MOTES, "motes": -1}).encode(), 400, "bad-motes"), ("motes", json.dumps({**MOTES, "setup": None}).encode(), 400, "bad-setup"), ("motes", json.dumps({**MOTES, "level": 49}).encode(), 404, "unknown-level"),
    ("motes", b" " * (schema.MAX_BODY_BYTES + 1), 413, "too-large"),
]  # fmt: skip


@pytest.mark.parametrize(("path", "body", "status", "code"), REFUSALS, ids=[f"{path}-{code}{number}" for number, (path, _, _, code) in enumerate(REFUSALS)])
def test_every_refusal_has_its_status_and_its_stable_code_and_no_traceback(client, path, body, status, code):
    reply = client.post(f"/v1/kit/{path}", content=body, headers={"content-type": "application/json"})
    assert reply.status_code == status
    error = reply.json()["error"]
    assert error["code"] == code and isinstance(error["message"], str) and error["message"]
    assert set(error) <= {"code", "message", "field"} and "Traceback" not in reply.text and "File " not in reply.text


def test_a_request_the_limits_and_the_data_refuse_never_takes_a_place_in_the_pool(kit_engine):
    pool = GatedPool()
    with TestClient(create_app(ServiceSettings(), pool=pool, engine=kit_engine)) as client:
        for path, body, status, code in REFUSALS:
            assert client.post(f"/v1/kit/{path}", content=body).status_code == status, code
    assert pool.jobs == []


def wait_for(condition, seconds=60):
    deadline = time.time() + seconds
    while not condition() and time.time() < deadline:
        time.sleep(0.02)
    assert condition()


def sent_to(pool, kit_engine, path, document):
    """Post ``document`` to ``path`` while ``pool`` holds the job, and give the reply; the test releases the job (``release``) from outside."""
    results: list = []
    with TestClient(create_app(ServiceSettings(), pool=pool, engine=kit_engine)) as client:
        sender = threading.Thread(target=lambda: results.append(post(client, path, document)))
        sender.start()
        wait_for(lambda: pool.jobs)
        yield pool, results
        sender.join(20)


def test_a_worker_that_refuses_gives_the_status_of_its_code_and_the_field_it_is_about(kit_engine):
    for code, field, status in (("unknown-item", "kit", 400), ("bad-chosen", "chosen", 400)):
        pool = GatedPool()
        for _, results in sent_to(pool, kit_engine, "/v1/kit/value", BEST):
            pool.release(0, {"ok": False, "code": code, "message": schema.WORDS[code], "field": field})
        assert results[0].status_code == status and results[0].json()["error"] == {"code": code, "message": schema.WORDS[code], "field": field}


def test_a_worker_that_failed_is_a_500_that_says_nothing_of_how(kit_engine):
    pool = GatedPool()
    for _, results in sent_to(pool, kit_engine, "/v1/kit/value", VALUE):
        pool.release(0, {"ok": False, "code": "internal", "message": "boom: the kit was SECRET"})
    assert results[0].status_code == 500 and results[0].json() == {"error": {"code": "internal", "message": schema.WORDS["internal"]}}


def test_a_worker_that_does_not_answer_by_its_deadline_is_a_504_and_is_not_waited_for_for_ever(kit_engine):
    pool = GatedPool()
    for _, results in sent_to(pool, kit_engine, "/v1/kit/motes", MOTES):
        pool.release(0, {"ok": False, "code": "deadline", "message": "late"})
    assert results[0].status_code == 504 and results[0].json() == {"error": {"code": "timeout", "message": schema.WORDS["timeout"]}}


def test_the_job_a_worker_is_given_is_the_request_as_a_document_with_the_hash_of_the_engine_and_a_short_budget(kit_engine):
    pool = GatedPool()
    seen = []
    submit = pool.submit
    pool.submit = lambda job, budget, on_part=None, max_wait_s=None: (seen.append(budget), submit(job, budget, on_part, max_wait_s=max_wait_s))[1]
    for _, results in sent_to(pool, kit_engine, "/v1/kit/value", RATES):
        pool.release(0, {"ok": True, "answer": {"told": "you"}})
    assert results[0].json() == {"told": "you"}
    assert pool.jobs[0] == {"kind": "kit", "request": schema.parse_kit_request(RATES).to_document(), "engine_hash": kit_engine.engine_hash}
    assert seen == [KIT_BUDGET_S] and 0 < KIT_BUDGET_S <= 60
    pool = GatedPool()
    for _, results in sent_to(pool, kit_engine, "/v1/kit/motes", MOTES):
        pool.release(0, {"ok": True, "answer": {}})
    assert pool.jobs[0]["kind"] == "motes" and pool.jobs[0]["request"] == schema.parse_kit_request(MOTES, motes=True).to_document()


def test_a_full_pool_is_a_503_that_says_when_to_ask_again(kit_engine):
    pool = WorkerPool(1, 0, function=pool_helpers.slow_job, retry_after_s=7)
    try:
        with TestClient(create_app(ServiceSettings(), pool=pool, engine=kit_engine)) as client:
            held: list = []
            sent = threading.Thread(target=lambda: held.append(value(client, VALUE)))
            sent.start()
            wait_for(lambda: pool.pending >= 1)
            refused = value(client, BEST)
            assert refused.status_code == 503 and refused.headers["retry-after"] == "7"
            assert refused.json() == {"error": {"code": "busy", "message": schema.WORDS["busy"], "retry_after": 7}}
            assert motes(client, MOTES).status_code == 503
            sent.join(60)
            assert held[0].status_code == 200, "the request that held the place is answered"
            assert value(client, BEST).status_code == 200, "and the place is free again"
    finally:
        pool.close()


# ---- a kit is a visitor's gear: nothing of it is joined, kept, logged or sent back ----------------------------------------------


def test_identical_requests_in_flight_at_once_are_two_jobs_and_two_answers(kit_engine):
    """The best kit joins identical requests (one solve for all); a kit is one visitor's gear and there is nothing to share: each request is a job of its own."""
    pool = GatedPool()
    results: list = []
    with TestClient(create_app(ServiceSettings(), pool=pool, engine=kit_engine)) as client:
        senders = [threading.Thread(target=lambda: results.append(value(client, VALUE))) for _ in range(2)]
        for sender in senders:
            sender.start()
        wait_for(lambda: len(pool.jobs) == 2)
        pool.release(0, {"ok": True, "answer": {"n": 0}})
        pool.release(1, {"ok": True, "answer": {"n": 1}})
        for sender in senders:
            sender.join(20)
    assert sorted(reply.json()["n"] for reply in results) == [0, 1]


def test_the_kit_of_a_request_is_never_logged_and_never_sent_back(client, caplog):
    caplog.set_level(logging.DEBUG)
    secret = [*KIT]
    secret[0], secret[1] = "w90001@4", "w1234567@4"
    for path, document in (("value", {**VALUE, "kit": secret}), ("value", {**BEST, "kit": secret}), ("motes", {**MOTES, "kit": secret}), ("value", {**VALUE, "kit": secret, "deity": "SecretDeityName"}), ("value", {**VALUE, "kit": secret, "level": 51})):
        reply = post(client, f"/v1/kit/{path}", document)
        assert "w1234567" not in reply.text and "SecretDeityName" not in reply.text
    reply = client.post("/v1/kit/value", content=b'{"kit": ["w1234567@4"')
    assert "w1234567" not in reply.text
    text = "\n".join(f"{record.name} {record.getMessage()} {record.args}" for record in caplog.records)
    assert "w1234567" not in text and "w90001" not in text and "SecretDeityName" not in text


def test_a_fault_while_a_kit_is_worked_out_is_logged_by_its_kind_alone(kit_engine, monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(engine_module, "_WORKER", kit_engine)
    monkeypatch.setattr(kit_engine, "kit", lambda document: (_ for _ in ()).throw(RuntimeError("the kit w90001@4 SECRET")))
    pool = InlinePool()
    try:
        with TestClient(create_app(ServiceSettings(), pool=pool, engine=kit_engine)) as client:
            reply = value(client, VALUE)
    finally:
        pool.close()
    assert reply.status_code == 500 and "SECRET" not in reply.text
    assert "SECRET" not in "\n".join(f"{record.getMessage()} {record.args} {record.exc_text}" for record in caplog.records)


# ---- the real thing: worker processes with the real engine ---------------------------------------------------------------


@pytest.fixture(scope="module")
def real(kit_engine):
    """The service as it is run: a pool of worker processes with an engine each, over the reference catalog."""
    app = create_app(ServiceSettings(engine=kit_engine.settings, workers=1, queue=4))
    with TestClient(app) as client:
        yield client


#: every ninth case, and every case in which the search for the buffs runs out of its calls by itself (no limit is given: an ordinary view, a few seconds of work each)
OVER_HTTP = [case for number, case in enumerate(CASES) if number % 9 == 0 or case["name"].startswith("the search runs out of its calls by itself")]


@pytest.mark.parametrize("case", OVER_HTTP, ids=lambda case: f"{case['ask']} {case['name'][:50]}")
def test_over_http_a_kit_is_answered_as_the_browser_answers_it(real, case):
    document = request_of(case)
    reply = motes(real, document) if case["ask"] == "motes" else value(real, document)
    assert reply.status_code == 200
    assert browser_shaped(reply.json()) == case["browser"]


def test_over_http_the_reference_kit_is_answered_in_a_short_time(real):
    began = time.perf_counter()
    for document in (VALUE, BEST, RATES):
        assert value(real, document).status_code == 200
    assert motes(real, {**MOTES, "motes": None}).status_code == 200
    assert time.perf_counter() - began < 20


def test_a_client_that_goes_away_before_the_answer_ends_its_job(kit_engine):
    """Nobody else waits for a kit's job (no single flight): when its request is cancelled the job is aborted, so that its worker is ended and its place in the pool is free at once."""
    import asyncio

    pool = GatedPool()
    app = create_app(ServiceSettings(), pool=pool, engine=kit_engine)

    async def go():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://kit.test") as client:
            task = asyncio.ensure_future(client.post("/v1/kit/value", content=json.dumps(VALUE)))
            for _ in range(1000):
                if pool.jobs:
                    break
                await asyncio.sleep(0.01)
            assert pool.jobs, "the job reached the pool"
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

    asyncio.run(go())
    assert pool.futures[0].aborted


# ---- a bad kit is refused with the kit's own sentence ---------------------------------------------------------------------------

BAD_KITS = [
    ("23 places", [None] * 23), ("21 places", KIT[:21]), ("a tier of 11", ["w1@11", *KIT[1:]]), ("an ident that is no text", [5, *KIT[1:]]), ("null", None), ("an object", {"0": "w1@0"}),
    ("no kit at all", "absent"),
]  # fmt: skip


@pytest.mark.parametrize(("why", "kit"), BAD_KITS, ids=[why for why, _ in BAD_KITS])
@pytest.mark.parametrize("path", ["value", "motes"])
def test_a_bad_kit_is_refused_with_the_sentence_of_the_kit_and_not_the_one_of_the_upgrade_answers(client, path, why, kit):
    document = {**(VALUE if path == "value" else MOTES)}
    if kit == "absent":
        document.pop("kit")
    else:
        document["kit"] = kit
    reply = client.post(f"/v1/kit/{path}", content=json.dumps(document))
    assert reply.status_code == 400
    assert reply.json()["error"] == {"code": "bad-kit", "message": schema.KIT_WORDS, "field": "kit"}
    assert "key@tier" in schema.KIT_WORDS and schema.KIT_WORDS != schema.WORDS["bad-kit"] and "owned" not in reply.json()["error"]["message"]


def test_the_upgrade_answers_keep_their_own_sentence_for_a_bad_kit(client):
    body = {
        "mode": "every-slot", "trio": "pal-mnk-ber", "level": 50, "scenario": {"race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki", "setup": "dw"}, "owned": [["w80158@0", 1]],
        "tier_mode": {"mode": "ready4"}, "kit": KIT[:21], "buffs": [],
    }  # fmt: skip
    reply = client.post("/v1/upgrade", content=json.dumps(body))
    assert reply.status_code == 400 and reply.json()["error"] == {"code": "bad-kit", "message": schema.WORDS["bad-kit"], "field": "kit"}


def test_what_a_refusal_says_is_never_a_word_of_the_request(client):
    """Only the sentences of the service reach the visitor: a field the protocol lacks is named by the fixed sentence of its code, whatever it is called."""
    reply = client.post("/v1/kit/value", content=json.dumps({**VALUE, "SecretFieldName": 1}))
    assert reply.status_code == 400 and "Secret" not in reply.text and reply.json()["error"]["message"] == schema.WORDS["bad-request"]


# ---- a job whose future holds an exception -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(("path", "document"), [("value", VALUE), ("motes", MOTES)])
def test_a_job_whose_future_holds_an_exception_is_the_internal_refusal_and_never_an_exception_out_of_the_handler(kit_engine, path, document):
    """A worker that died hard can leave its exception in the future of the job. Only a request that is cancelled re-raises, and aborts the job."""
    gated = GatedPool()
    results: list = []
    with TestClient(create_app(ServiceSettings(), pool=gated, engine=kit_engine), raise_server_exceptions=True) as client:
        sender = threading.Thread(target=lambda: results.append(post(client, f"/v1/kit/{path}", document)))
        sender.start()
        wait_for(lambda: gated.futures)
        gated.futures[0].set_exception(RuntimeError("boom: the kit w90001@4 was SECRET"))
        sender.join(30)
    assert results[0].status_code == 500
    assert results[0].json() == {"error": {"code": "internal", "message": schema.WORDS["internal"]}} and "SECRET" not in results[0].text and "w90001" not in results[0].text
