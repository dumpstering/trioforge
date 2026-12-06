"""How long a job waits for a worker, and a worker that died while it was idle.

* **A job waits for a worker at most a set time** (:data:`~trioforge.service.app.MAX_WAIT_S`, 20 seconds by default): past it the answer is ``busy`` with ``retry_after``, 503 with ``Retry-After``, and the
  job's place in the pool is free at once. A job that has been given a worker is never cut by it, however long it takes.
* **A worker that died while it was idle is noticed before a job is sent to it**: it is replaced, and the job goes to the new one. A visitor never gets a 500 for a death that their request did not cause.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from pathlib import Path

import pool_helpers
import pytest
from service_helpers import GatedPool

pytest.importorskip("fastapi", reason="the HTTP layer needs the packages of requirements-service.txt")
httpx = pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

from trioforge.service import app as app_module  # noqa: E402
from trioforge.service import schema  # noqa: E402
from trioforge.service.app import ServiceSettings, create_app  # noqa: E402
from trioforge.service.pool import WorkerPool  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
BASE = {"trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4, "evidence": "wiki", "buffs": "own"}
UPGRADE = {"mode": "farm-path", "trio": "pal-mnk-ber", "level": 50, "scenario": {"race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki", "setup": "dw"}, "tier_mode": {"mode": "ready4"}}
KIT = {"want": "value", "trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki", "kit": [None] * 22}


def make(workers=1, queue=0, **more):
    return WorkerPool(workers, queue, function=pool_helpers.work, **more)


def warmed(max_wait_s=None, **more):
    """A pool of one worker that is up and has a place for four more jobs, and then waits for a worker for ``max_wait_s`` (a job waits for the start of its worker too, which takes seconds: the waits below are timed
    from a pool that is ready)."""
    pool = make(queue=4, **more)
    assert pool.submit({"kind": "pid"}, 10.0).result(timeout=120)["ok"]
    pool.max_wait_s = max_wait_s
    return pool


def wait_for(condition, seconds=60):
    deadline = time.time() + seconds
    while not condition() and time.time() < deadline:
        time.sleep(0.02)
    assert condition()


# ---- how long a job waits ----------------------------------------------------------------------------------------------------------------


def test_the_longest_wait_is_twenty_seconds_and_the_numbers_around_it_add_up():
    assert app_module.MAX_WAIT_S == 20.0 and ServiceSettings().max_wait_s == 20.0
    longest_job = schema.MAX_BUDGET_MS / 1000 + WorkerPool.HARD_EXTRA_S
    assert longest_job == 65.0
    assert app_module.MAX_WAIT_S + longest_job == 85.0
    with pytest.raises(ValueError):
        ServiceSettings(max_wait_s=0)


def test_a_job_that_has_waited_the_longest_wait_for_a_worker_is_answered_busy_and_its_place_is_free_at_once():
    pool = warmed(0.5)
    try:
        holder = pool.submit({"kind": "sleep", "seconds": 3}, 10.0)
        wait_for(lambda: holder.running())
        waiting = pool.submit({"kind": "pid"}, 10.0)
        began = time.perf_counter()
        answer = waiting.result(timeout=10)
        took = time.perf_counter() - began
        assert answer["ok"] is False and answer["code"] == "busy", answer
        assert 0.4 < took < 2.5, f"the job waited {took:.2f} s: it was answered when its wait was over, not when a worker was free"
        assert pool.pending == 1, "its place was given back at once (the holder still has its own)"
        assert not holder.done(), "the job that had a worker was not cut by anything"
        assert holder.result(timeout=30)["ok"] is True
        assert pool.pending == 0
        assert pool.submit({"kind": "pid"}, 10.0).result(timeout=30)["ok"] is True, "and the pool goes on"
    finally:
        pool.close()


def test_a_job_that_gets_a_worker_in_time_is_run_and_nothing_cuts_it_after_the_wait():
    pool = warmed(0.6)
    try:
        holder = pool.submit({"kind": "sleep", "seconds": 0.3}, 10.0)
        waiting = pool.submit({"kind": "sleep", "seconds": 1.5}, 10.0)  # (it waits a third of a second, then works for much longer than its wait)
        assert holder.result(timeout=30)["ok"] is True
        answer = waiting.result(timeout=30)
        assert answer["ok"] is True and answer["ended"] - answer["began"] >= 1.4
    finally:
        pool.close()


def test_a_pool_with_no_longest_wait_makes_a_job_wait_as_long_as_it_takes():
    pool = warmed()
    try:
        holder = pool.submit({"kind": "sleep", "seconds": 1.0}, 10.0)
        wait_for(lambda: holder.running())
        waiting = pool.submit({"kind": "pid"}, 10.0)
        assert waiting.result(timeout=30)["ok"] is True and holder.done()
    finally:
        pool.close()


def test_the_timers_of_the_waits_are_let_go_of_with_the_jobs():
    pool = warmed(0.2)
    try:
        before = threading.active_count()
        holder = pool.submit({"kind": "sleep", "seconds": 1.2}, 10.0)
        wait_for(lambda: holder.running())
        assert pool.submit({"kind": "pid"}, 10.0).result(timeout=10)["code"] == "busy"
        assert holder.result(timeout=30)["ok"] is True
        wait_for(lambda: pool.pending == 0)
        for _ in range(5):
            assert pool.submit({"kind": "pid"}, 10.0).result(timeout=30)["ok"] is True  # (jobs that get a worker at once set a timer too, and drop it)
        time.sleep(0.4)
        assert threading.active_count() <= before + 1, "no timer thread is left running"
    finally:
        pool.close()


# ---- the HTTP layer says it as the service says it is busy ----------------------------------------------------------------------------------


@pytest.fixture()
def waited(engine):
    """An application over a pool of one worker that holds a job for a second, and waits for a worker for at most a quarter of one."""
    pool = WorkerPool(1, 4, function=pool_helpers.slow_job, max_wait_s=0.25, retry_after_s=7)
    yield create_app(ServiceSettings(max_wait_s=0.25, retry_after_s=7), pool=pool, engine=engine)
    pool.close()


def busy_answer(reply):
    assert reply.status_code == 503, reply.text
    assert reply.headers["retry-after"] == "7"
    assert reply.json() == {"error": {"code": "busy", "message": schema.WORDS["busy"], "retry_after": 7}}


def test_a_best_kit_that_waits_too_long_is_a_503_with_retry_after(waited):
    with TestClient(waited) as client:
        held = threading.Thread(target=lambda: client.post("/v1/best-kit", content=json.dumps({**BASE, "tier": 0}), headers={"content-type": "application/json"}))
        held.start()
        wait_for(lambda: waited.state.service.pool.pending == 1)
        reply = client.post("/v1/best-kit", content=json.dumps(BASE), headers={"content-type": "application/json"})
        busy_answer(reply)
        held.join(30)


def test_a_kit_that_waits_too_long_is_a_503_with_retry_after(waited):
    with TestClient(waited) as client:
        held = threading.Thread(target=lambda: client.post("/v1/best-kit", content=json.dumps({**BASE, "tier": 0}), headers={"content-type": "application/json"}))
        held.start()
        wait_for(lambda: waited.state.service.pool.pending == 1)
        busy_answer(client.post("/v1/kit/value", content=json.dumps(KIT), headers={"content-type": "application/json"}))
        held.join(30)


def test_an_upgrade_that_waits_too_long_is_a_503_before_any_line(waited):
    with TestClient(waited) as client:
        held = threading.Thread(target=lambda: client.post("/v1/best-kit", content=json.dumps({**BASE, "tier": 0}), headers={"content-type": "application/json"}))
        held.start()
        wait_for(lambda: waited.state.service.pool.pending == 1)
        reply = client.post("/v1/upgrade", content=json.dumps({**UPGRADE, "owned": [["w1@0", 1]], "steps": 1}), headers={"content-type": "application/json"})
        busy_answer(reply)
        assert reply.headers["content-type"] == "application/json" and reply.headers["cache-control"] == "no-store"
        held.join(30)


def test_requests_that_share_a_solve_share_the_busy_answer_and_the_header(engine):
    gated = GatedPool()
    app = create_app(ServiceSettings(retry_after_s=7), pool=gated, engine=engine)
    with TestClient(app) as client:
        answers = []
        senders = [threading.Thread(target=lambda: answers.append(client.post("/v1/best-kit", content=json.dumps(BASE), headers={"content-type": "application/json"}))) for _ in range(2)]
        for sender in senders:
            sender.start()
        wait_for(lambda: len(gated.jobs) == 1)
        time.sleep(0.3)
        gated.release(0, {"ok": False, "code": "busy", "message": schema.WORDS["busy"]})
        for sender in senders:
            sender.join(30)
    assert len(answers) == 2
    for reply in answers:
        busy_answer(reply)


# ---- a worker that died while it was idle ----------------------------------------------------------------------------------------------


def test_a_worker_that_died_while_it_was_idle_is_replaced_before_the_job_is_sent_and_the_job_has_its_answer():
    pool = make()
    try:
        first = pool.submit({"kind": "pid"}, 10.0).result(timeout=60)["pid"]
        old = pool.processes()[0]
        old.terminate()  # (a worker this test started: it dies with nothing to do)
        old.join(30)
        assert not old.is_alive()
        answer = pool.submit({"kind": "pid"}, 10.0).result(timeout=60)
        assert answer["ok"] is True, f"the job of a visitor was answered {answer} for a death it did not cause"
        assert answer["pid"] not in (first, os.getpid()), "it ran on the replacement"
        assert pool.pending == 0
        assert pool.submit({"kind": "pid"}, 10.0).result(timeout=60)["pid"] == answer["pid"], "and the replacement takes the next job"
    finally:
        pool.close()


def test_the_time_a_replacement_takes_to_start_is_not_taken_from_the_job():
    pool = make(initializer=pool_helpers.remember, init_args=("tag",))
    try:
        pool.submit({"kind": "pid"}, 10.0).result(timeout=60)
        old = pool.processes()[0]
        old.terminate()
        old.join(30)
        answer = pool.submit({"kind": "sleep", "seconds": 0.2}, 0.1).result(timeout=60)  # (a budget of a tenth of a second, and five more: the start of the new worker is far longer than that)
        assert answer["ok"] is True, answer
    finally:
        pool.close()


def test_a_worker_that_dies_with_a_job_is_still_an_internal_answer_for_that_job():
    pool = make()
    try:
        pool.submit({"kind": "pid"}, 10.0).result(timeout=60)
        died = pool.submit({"kind": "die"}, 10.0).result(timeout=60)
        assert died["ok"] is False and died["code"] == "internal", "the death that the job caused is its own"
        assert pool.submit({"kind": "pid"}, 10.0).result(timeout=60)["ok"] is True
    finally:
        pool.close()


def test_many_deaths_while_idle_in_a_pool_of_two_workers_never_reach_a_visitor():
    pool = make(workers=2, queue=4)
    try:
        for _ in range(3):
            pool.submit({"kind": "pid"}, 10.0).result(timeout=60)
            for process in pool.processes():
                process.terminate()
                process.join(30)
            answers = [pool.submit({"kind": "pid"}, 10.0) for _ in range(3)]
            assert [one.result(timeout=90)["ok"] for one in answers] == [True, True, True]
    finally:
        pool.close()


# ---- a kit is short: it waits for a worker for a shorter time than the others ------------------------------------------------------------------


def page_kit_limit_ms():
    """The longest a call of the page's evaluator waits for the service (``KIT_LIMIT_MS`` of ``static/remote/kitvalue.js``), as written there."""
    source = (REPO / "pipeline" / "trioforge" / "site" / "static" / "remote" / "kitvalue.js").read_text(encoding="utf-8")
    found = re.search(r"^export const KIT_LIMIT_MS = ([0-9_]+);", source, re.MULTILINE)
    assert found, "the page's limit for a kit is written as a number in one place"
    return int(found.group(1).replace("_", ""))


def test_a_kit_waits_for_a_worker_five_seconds_at_most_and_the_page_waits_for_the_whole_of_the_longest_kit_path():
    assert schema.KIT_MAX_WAIT_S == 5.0 and app_module.KIT_MAX_WAIT_S == 5.0 and ServiceSettings().kit_max_wait_s == 5.0
    longest_kit = app_module.KIT_MAX_WAIT_S + app_module.KIT_BUDGET_S + WorkerPool.HARD_EXTRA_S  # (the wait, the budget, and the time a worker has past it)
    assert longest_kit == 30.0
    assert page_kit_limit_ms() >= (longest_kit + 5) * 1000, "the page gives up on a kit after the service has answered it, and five seconds more are for the way back"
    with pytest.raises(ValueError):
        ServiceSettings(kit_max_wait_s=0)


def test_the_kit_never_waits_longer_than_the_wait_of_every_other_job():
    assert app_module.kit_wait_s(ServiceSettings()) == 5.0
    assert app_module.kit_wait_s(ServiceSettings(max_wait_s=2.0)) == 2.0
    assert app_module.kit_wait_s(ServiceSettings(max_wait_s=60.0, kit_max_wait_s=0.5)) == 0.5


def test_a_job_may_be_given_its_own_longest_wait_and_the_others_keep_the_pool_s():
    pool = warmed(30.0)
    try:
        holder = pool.submit({"kind": "sleep", "seconds": 2.0}, 10.0)
        wait_for(lambda: holder.running())
        short = pool.submit({"kind": "pid"}, 10.0, max_wait_s=0.4)
        long = pool.submit({"kind": "pid"}, 10.0)
        began = time.perf_counter()
        answer = short.result(timeout=10)
        assert answer["ok"] is False and answer["code"] == "busy" and 0.3 < time.perf_counter() - began < 1.5
        assert not long.done(), "a job with no wait of its own is not cut by another's"
        assert holder.result(timeout=30)["ok"] is True
        assert long.result(timeout=30)["ok"] is True
        with pytest.raises(ValueError):
            pool.submit({"kind": "pid"}, 10.0, max_wait_s=0)
    finally:
        pool.close()


def test_a_kit_is_given_to_the_pool_with_its_own_wait_and_the_other_requests_are_not(engine):
    gated = GatedPool()
    with TestClient(create_app(ServiceSettings(), pool=gated, engine=engine)) as client:
        senders = [
            threading.Thread(target=lambda path=path, body=body: client.post(path, content=json.dumps(body), headers={"content-type": "application/json"}))
            for path, body in (("/v1/kit/value", KIT), ("/v1/kit/motes", {**{key: value for key, value in KIT.items() if key != "want"}, "setup": "dw", "motes": 5}), ("/v1/best-kit", BASE), ("/v1/upgrade", {**UPGRADE, "owned": [["w1@0", 1]], "steps": 1}))
        ]
        for sender in senders:
            sender.start()
            time.sleep(0.2)
        wait_for(lambda: len(gated.jobs) == 4)
        assert sorted(wait for wait in gated.waits if wait is not None) == [5.0, 5.0], "the two kit requests have the wait of a kit"
        assert gated.waits.count(None) == 2, "the best kit and the Upgrade have the pool's own"
        for number in range(4):
            gated.release(number, {"ok": False, "code": "internal", "message": ""})
        for sender in senders:
            sender.join(30)


@pytest.fixture()
def kit_waited(engine):
    """An application over a pool of one worker that holds a job for a second and, for every other job, waits as long as it takes (20 seconds); a kit waits for a quarter of a second."""
    pool = WorkerPool(1, 4, function=pool_helpers.slow_job, max_wait_s=20.0, retry_after_s=7)
    yield create_app(ServiceSettings(max_wait_s=20.0, kit_max_wait_s=0.25, retry_after_s=7), pool=pool, engine=engine)
    pool.close()


def test_a_kit_that_waits_for_a_worker_is_busy_after_its_own_wait_while_a_best_kit_that_waits_goes_on_waiting(kit_waited):
    with TestClient(kit_waited) as client:
        post = lambda path, body: client.post(path, content=json.dumps(body), headers={"content-type": "application/json"})  # noqa: E731
        held = threading.Thread(target=lambda: post("/v1/best-kit", {**BASE, "tier": 0}))
        held.start()
        wait_for(lambda: kit_waited.state.service.pool.pending == 1)
        later: list = []
        other = threading.Thread(target=lambda: later.append(post("/v1/best-kit", BASE)))
        other.start()
        wait_for(lambda: kit_waited.state.service.pool.pending == 2)
        began = time.perf_counter()
        refused = post("/v1/kit/value", KIT)
        took = time.perf_counter() - began
        busy_answer(refused)
        assert 0.2 < took < 0.9, f"the kit waited {took:.2f} s: it was answered busy when its own wait was over, not when a worker was free"
        other.join(30)
        held.join(30)
        assert later and later[0].status_code == 200, "the best kit that waited for the same worker was not cut by the kit's wait"


# ---- a best kit and an Upgrade: the page waits for the whole of the longest path of a job -------------------------------------------------------


def page_number(name: str, module: str = "service") -> int:
    """A number the page's code writes as one ``export const NAME = 60_000;`` (``static/remote/<module>.js``)."""
    source = (REPO / "pipeline" / "trioforge" / "site" / "static" / "remote" / f"{module}.js").read_text(encoding="utf-8")
    found = re.search(rf"^export const {name} = ([0-9_]+);", source, re.MULTILINE)
    assert found, f"{name} is written as a number in one place of {module}.js"
    return int(found.group(1).replace("_", ""))


def test_the_page_waits_for_a_best_kit_and_an_upgrade_for_the_whole_of_the_longest_path_of_a_job_and_five_seconds_more_to_carry_the_answer():
    """A job waits for a worker for at most ``MAX_WAIT_S``, works for its budget (at most ``MAX_BUDGET_MS``) and its worker has ``HARD_EXTRA_S`` past it: the page's numbers are read from its source and held to those."""
    assert page_number("MAX_WAIT_MS") == schema.MAX_WAIT_S * 1000 == ServiceSettings().max_wait_s * 1000
    assert page_number("MAX_BUDGET_MS") == schema.MAX_BUDGET_MS
    assert page_number("HARD_EXTRA_MS") == WorkerPool.HARD_EXTRA_S * 1000 == ServiceSettings().hard_extra_s * 1000
    longest_path_ms = page_number("MAX_WAIT_MS") + page_number("MAX_BUDGET_MS") + page_number("HARD_EXTRA_MS")
    assert longest_path_ms == (schema.MAX_WAIT_S + schema.MAX_BUDGET_MS / 1000 + WorkerPool.HARD_EXTRA_S) * 1000 == 85_000
    assert page_number("CARRY_MS") >= 5_000, "the way there and back is not the service's time"
    client = (REPO / "pipeline" / "trioforge" / "site" / "static" / "remote" / "client.js").read_text(encoding="utf-8")
    assert "jobLimitMs(job.request.budgetMs)" in client, "the watchdog of a best kit and of an Upgrade is the limit of service.js"
    assert "GRACE_MS" not in client, "no other grace is left in the client"


def test_the_sum_is_written_where_each_number_is_set():
    """The service's sum is 20 + 60 + 5 = 85 and the page's is that and 5 more, 90 (the site's worker gives up at 90 and the platform at 120): each place that sets a number says it."""
    service_sum, page_sum = "20 + 60 + 5 = 85", "20 + 60 + 5 + 5 = 90"
    places = {
        "pipeline/trioforge/service/schema.py": [service_sum],
        "pipeline/trioforge/service/pool.py": [service_sum],
        "pipeline/trioforge/service/app.py": [service_sum],
        "pipeline/trioforge/site/static/remote/service.js": [service_sum, page_sum],
        "pipeline/trioforge/site/static/remote/client.js": [page_sum],
        "pipeline/trioforge/site/build.py": [service_sum, page_sum],
        "deploy/deploy.sh": [service_sum, page_sum],
        "docs/rebuild/kit-service.md": [service_sum, page_sum],
        "CONTRIBUTING.md": [service_sum, page_sum],
    }
    missing = [(name, said) for name, sums in places.items() for said in sums if said not in (REPO / name).read_text(encoding="utf-8")]
    assert missing == []
