"""The worker processes of the service: a pool with a bounded queue, and a hard deadline.

A solve is one core for a second or many; threads do not help (the interpreter lock is released in part), so each worker is a process. The pool has as many as it is told, takes jobs from a queue of a limit it is told
(a job that does not fit is refused at once, with the time to ask again, and never waits for ever), gives each worker the budget of its job and five seconds more, and when a worker has not answered by then ends
it and starts another in its place, so that a worker that hangs cannot hold a slot. Workers are started with a fresh interpreter (spawn) on every system.
"""

from __future__ import annotations

import os
import time
from concurrent.futures import wait

import pool_helpers
import pytest

from trioforge.service.pool import Busy, WorkerPool


def make(workers=1, queue=0, **more):
    return WorkerPool(workers, queue, function=pool_helpers.work, **more)


def run(pool, job, budget=10.0, wait_s=60):
    return pool.submit(job, budget).result(timeout=wait_s)


def test_a_job_is_run_by_a_worker_process_that_was_started_with_the_pool():
    pool = make(initializer=pool_helpers.remember, init_args=("tag",))
    try:
        got = run(pool, {"kind": "pid"})
        assert got["ok"] is True and got["pid"] != os.getpid() and got["started"] == ["tag"]
        assert len(pool.processes()) == 1 and pool.processes()[0].pid == got["pid"]
        assert run(pool, {"kind": "pid"})["pid"] == got["pid"], "the same worker takes the next job"
    finally:
        pool.close()


def test_the_default_hard_deadline_is_five_seconds_after_the_budget():
    assert WorkerPool.HARD_EXTRA_S == 5.0


def test_a_worker_that_has_not_answered_by_the_budget_and_a_little_more_is_ended_and_replaced():
    pool = make(hard_extra_s=0.3)
    try:
        first = run(pool, {"kind": "pid"})["pid"]
        old = pool.processes()[0]
        began = time.perf_counter()
        late = run(pool, {"kind": "sleep", "seconds": 60}, budget=0.2)
        assert late["ok"] is False and late["code"] == "deadline"
        assert time.perf_counter() - began < 15, "the pool did not wait for the worker"
        old.join(10)
        assert not old.is_alive(), "the worker that did not answer was ended"
        after = run(pool, {"kind": "pid"})
        assert after["ok"] and after["pid"] not in (first, os.getpid()), "another worker is in its place"
        assert pool.pending == 0
    finally:
        pool.close()


def test_a_worker_that_dies_is_replaced_and_the_job_has_a_clean_answer():
    pool = make()
    try:
        first = run(pool, {"kind": "pid"})["pid"]
        died = run(pool, {"kind": "die"})
        assert died["ok"] is False and died["code"] == "internal"
        assert run(pool, {"kind": "pid"})["pid"] != first
    finally:
        pool.close()


def test_a_function_that_raises_is_an_internal_answer_that_says_nothing_of_the_job_and_the_worker_goes_on():
    pool = make()
    try:
        first = run(pool, {"kind": "pid"})["pid"]
        failed = run(pool, {"kind": "raise"})
        assert failed["ok"] is False and failed["code"] == "internal" and "SECRET" not in repr(failed)
        assert run(pool, {"kind": "pid"})["pid"] == first
    finally:
        pool.close()


def test_a_worker_that_cannot_start_is_a_clean_answer_for_the_job_and_not_a_hang():
    pool = WorkerPool(1, 0, function=pool_helpers.work, initializer=pool_helpers.failing_initializer, start_timeout_s=60)
    try:
        failed = run(pool, {"kind": "pid"})
        assert failed["ok"] is False and failed["code"] == "internal"
    finally:
        pool.close()


def test_a_job_that_does_not_fit_the_queue_is_refused_at_once_with_the_time_to_ask_again():
    pool = make(1, 1, retry_after_s=7)
    try:
        run(pool, {"kind": "pid"})
        running = pool.submit({"kind": "sleep", "seconds": 1.5}, 10)
        queued = pool.submit({"kind": "pid"}, 10)
        assert pool.pending == 2
        began = time.perf_counter()
        with pytest.raises(Busy) as caught:
            pool.submit({"kind": "pid"}, 10)
        assert time.perf_counter() - began < 0.5 and caught.value.retry_after == 7
        assert running.result(timeout=60)["ok"] and queued.result(timeout=60)["ok"]
        assert pool.pending == 0
        assert pool.submit({"kind": "pid"}, 10).result(timeout=60)["ok"], "the queue has room again"
    finally:
        pool.close()


def test_two_workers_run_two_jobs_at_the_same_time():
    pool = make(2, 0)
    try:
        wait([pool.submit({"kind": "pid"}, 10), pool.submit({"kind": "pid"}, 10)], timeout=60)  # (both are up)
        a, b = pool.submit({"kind": "sleep", "seconds": 1.0}, 10), pool.submit({"kind": "sleep", "seconds": 1.0}, 10)
        first, second = a.result(timeout=60), b.result(timeout=60)
        assert first["pid"] != second["pid"]
        assert first["began"] < second["ended"] and second["began"] < first["ended"], "their times overlap"
    finally:
        pool.close()


def test_closing_the_pool_ends_its_workers_and_refuses_new_jobs():
    pool = make(2, 0)
    run(pool, {"kind": "pid"})
    workers = pool.processes()
    pool.close()
    assert not any(process.is_alive() for process in workers)
    with pytest.raises(RuntimeError):
        pool.submit({"kind": "pid"}, 1)


def test_a_worker_has_a_minute_to_start_and_not_five():
    import inspect

    assert inspect.signature(WorkerPool.__init__).parameters["start_timeout_s"].default == 60.0


def test_closing_the_pool_while_a_job_is_worked_gives_that_job_the_internal_answer_and_no_failure():
    pool = make()
    try:
        run(pool, {"kind": "pid"})  # (the worker is up)
        working = pool.submit({"kind": "sleep", "seconds": 60}, 120)
        time.sleep(1.0)  # (the job is in the worker)
        began = time.perf_counter()
        pool.close()
        assert time.perf_counter() - began < 20, "closing does not wait for the job"
        answer = working.result(timeout=30)  # (a failure of the job's thread would be raised here)
        assert answer["ok"] is False and answer["code"] == "internal"
        assert not any(process.is_alive() for process in pool.processes())
    finally:
        pool.close()


def test_closing_the_pool_twice_or_with_nothing_to_do_is_harmless():
    pool = make(2, 1)
    run(pool, {"kind": "pid"})
    pool.close()
    pool.close()


# ---- parts before the answer, and a job that is cancelled -----------------------------------------------------------------


def streaming(workers=1, queue=0, **more):
    return WorkerPool(workers, queue, function=pool_helpers.stream, **more)


def wait_until(condition, seconds=30):
    deadline = time.time() + seconds
    while not condition() and time.time() < deadline:
        time.sleep(0.02)
    assert condition()


def test_a_function_that_yields_sends_its_parts_as_they_are_made_and_then_its_answer():
    pool = streaming()
    try:
        got, times = [], []
        job = pool.submit({"parts": 5, "every": 0.2}, 30, on_part=lambda part: (got.append(part), times.append(time.perf_counter())))
        answer = job.result(timeout=60)
        assert answer["ok"] is True and answer["parts"] == 5
        assert [part["n"] for part in got] == [0, 1, 2, 3, 4], "in order, all of them, before the answer"
        assert len({part["pid"] for part in got}) == 1 and got[0]["pid"] != os.getpid()
        assert times[-1] - times[0] > 0.5, "they came as they were made, not all at the end"
    finally:
        pool.close()


def test_the_hard_deadline_is_for_the_whole_job_parts_or_no_parts():
    pool = streaming(hard_extra_s=0.3)
    try:
        got = []
        first = run(pool, {"parts": 1, "every": 0.01})["pid"]
        old = pool.processes()[0]
        began = time.perf_counter()
        answer = pool.submit({"parts": 1000, "every": 0.2}, 0.5, on_part=got.append).result(timeout=60)
        assert answer["ok"] is False and answer["code"] == "deadline"
        assert time.perf_counter() - began < 15 and 1 <= len(got) < 20, "parts came until the deadline, and then the worker was ended"
        old.join(10)
        assert not old.is_alive()
        wait_until(lambda: pool.processes())
        assert run(pool, {"parts": 1, "every": 0.01})["pid"] not in (first, os.getpid())
    finally:
        pool.close()


def test_a_job_that_is_being_worked_is_cancelled_from_outside_its_worker_is_ended_and_replaced_and_its_place_is_free():
    pool = streaming()
    try:
        first = run(pool, {"parts": 1, "every": 0.01})["pid"]
        old = pool.processes()[0]
        got = []
        job = pool.submit({"parts": 100000, "every": 0.05}, 120, on_part=got.append)
        wait_until(lambda: len(got) >= 2)
        assert pool.pending == 1
        began = time.perf_counter()
        job.abort()
        answer = job.result(timeout=30)
        assert answer["ok"] is False and answer["code"] == "cancelled"
        assert time.perf_counter() - began < 5, "a few seconds at most"
        assert pool.pending == 0, "the place is free"
        old.join(10)
        assert not old.is_alive(), "the worker was ended"
        wait_until(lambda: pool.processes())
        assert run(pool, {"parts": 1, "every": 0.01})["pid"] not in (first, os.getpid()), "and another one is in its place"
    finally:
        pool.close()


def test_a_job_that_waits_in_the_queue_is_dropped_when_it_is_cancelled_and_the_one_being_worked_goes_on():
    pool = streaming(1, 1)
    try:
        run(pool, {"parts": 1, "every": 0.01})
        running = pool.submit({"parts": 4, "every": 0.3}, 30)
        waiting = pool.submit({"parts": 1}, 30)
        assert pool.pending == 2
        waiting.abort()
        assert waiting.cancelled()
        assert running.result(timeout=60)["ok"] is True
        wait_until(lambda: pool.pending == 0)
        assert run(pool, {"parts": 1, "every": 0.01})["ok"]
    finally:
        pool.close()


def test_a_function_that_raises_after_some_parts_is_an_internal_answer_that_says_nothing_of_the_job():
    pool = streaming()
    try:
        got = []
        answer = pool.submit({"parts": 5, "every": 0.01, "raise_at": 1}, 30, on_part=got.append).result(timeout=60)
        assert answer["ok"] is False and answer["code"] == "internal" and "SECRET" not in repr(answer)
        assert [part["n"] for part in got] == [0, 1]
        assert run(pool, {"parts": 1, "every": 0.01})["ok"], "the worker goes on"
    finally:
        pool.close()


def test_a_listener_that_fails_does_not_end_the_job():
    pool = streaming()
    try:
        def broken(part):
            raise RuntimeError("SECRET")

        answer = pool.submit({"parts": 3, "every": 0.01}, 30, on_part=broken).result(timeout=60)
        assert answer["ok"] is True and answer["parts"] == 3
    finally:
        pool.close()


# ---- a start the system refuses, and a job that comes after close ---------------------------------------------------------------


class Refusing:
    """A spawn context whose pipe or process is refused (``OSError``) for the first ``fails`` starts: what a system out of handles or of memory does."""

    def __init__(self, real, fails, *, pipe=False):
        self.real, self.fails, self.pipe = real, fails, pipe

    def _maybe(self):
        if self.fails > 0:
            self.fails -= 1
            raise OSError("the system refuses a spawn")

    def Pipe(self, *args, **kwargs):  # noqa: N802 - the name of the context's own
        if self.pipe:
            self._maybe()
        return self.real.Pipe(*args, **kwargs)

    def Process(self, *args, **kwargs):  # noqa: N802
        if not self.pipe:
            self._maybe()
        return self.real.Process(*args, **kwargs)


@pytest.mark.parametrize("pipe", [False, True], ids=["the process is refused", "the pipe is refused"])
def test_a_start_that_the_system_refuses_is_a_failed_start_and_not_the_end_of_the_slot(monkeypatch, pipe):
    import multiprocessing

    from trioforge.service import pool as pool_module

    flaky = Refusing(multiprocessing.get_context("spawn"), 2, pipe=pipe)
    monkeypatch.setattr(pool_module.multiprocessing, "get_context", lambda name: flaky)
    pool = make()
    try:
        slot = pool._slots[0]
        time.sleep(0.5)
        assert slot.thread.is_alive(), "the first start was refused and the thread of the slot lives"
        refused = run(pool, {"kind": "pid"}, wait_s=20)  # (the second start, with the job waiting, is refused too: the job is told so, cleanly)
        assert refused["ok"] is False and refused["code"] == "internal"
        assert slot.thread.is_alive()
        answer = run(pool, {"kind": "pid"}, wait_s=60)  # (and the third works: the next job tries again)
        assert answer["ok"] is True and answer["pid"] != os.getpid()
        assert pool.pending == 0
    finally:
        pool.close()


def test_a_job_that_is_put_in_the_pool_while_it_closes_is_settled_or_refused_and_never_left_waiting(monkeypatch):
    import threading

    pool = make()
    try:
        run(pool, {"kind": "pid"})
        real_put = pool.queue.put

        def slow_put(item, *args, **kwargs):
            if isinstance(item, tuple):  # (a job, not the stop of a slot)
                time.sleep(0.6)
            real_put(item, *args, **kwargs)

        pool.queue.put = slow_put
        holder = []

        def submit():
            try:
                holder.append(pool.submit({"kind": "pid"}, 10))
            except RuntimeError as refusal:
                holder.append(refusal)

        sender = threading.Thread(target=submit)
        sender.start()
        time.sleep(0.2)  # (the sender is putting its job)
        pool.close()
        sender.join(20)
        assert len(holder) == 1
        if isinstance(holder[0], RuntimeError):
            return  # (refused: closed already)
        assert holder[0].result(timeout=10)["code"] == "internal", "settled by close, not left for ever"
    finally:
        pool.close()


# ---- a job that is aborted before a worker has it ------------------------------------------------------------------------------


def test_a_job_that_is_aborted_while_it_waits_in_the_queue_frees_its_place_at_once_and_not_when_a_worker_reaches_it():
    pool = streaming(1, 1)
    try:
        run(pool, {"parts": 1, "every": 0.01})
        running = pool.submit({"parts": 6, "every": 0.5}, 30)
        waiting = pool.submit({"parts": 1}, 30)
        assert pool.pending == 2
        with pytest.raises(Busy):
            pool.submit({"parts": 1}, 30)
        waiting.abort()
        assert pool.pending == 1, "its place is free the moment it is aborted, with the worker still busy with the other job"
        assert not running.done()
        again = pool.submit({"parts": 1}, 30)  # (and the place can be taken)
        assert pool.pending == 2
        assert running.result(timeout=60)["ok"] is True and again.result(timeout=60)["ok"] is True
        wait_until(lambda: pool.pending == 0)
        assert pool.pending == 0, "no place is freed twice: the count is not under nothing"
    finally:
        pool.close()


def test_a_job_that_is_aborted_before_its_worker_is_started_does_not_start_one(monkeypatch):
    """A job whose worker has to be started (the one it had was ended, or its start was refused) and that is aborted before the start is answered as cancelled: no process is made for a job nobody waits for."""
    from trioforge.service.pool import Job

    pool = make()
    try:
        slot = pool._slots[0]
        wait_until(lambda: slot.process is not None)
        slot._end()  # (the worker is gone: the next job has to start another)
        starts = []
        monkeypatch.setattr(slot, "_start", lambda: starts.append(1) or False)
        job = Job()
        assert job.set_running_or_notify_cancel()
        job.abort()
        answer = slot._run({"kind": "pid"}, 10.0, job)
        assert answer["ok"] is False and answer["code"] == "cancelled" and starts == []
    finally:
        pool.close()


# ---- a worker that has to be started inside a job -------------------------------------------------------------------------------------------------------


def gone(pool):
    """The worker of a one-worker pool, ended while it is idle (as a worker that died, or one that was ended and not replaced yet, is): the next job has to start one."""
    slot = pool._slots[0]
    assert slot.process is not None
    slot._end()
    assert slot.process is None


def test_a_worker_that_is_started_inside_a_job_starts_outside_the_deadline_of_the_job_so_the_job_has_its_whole_time_and_the_deadline_is_the_start_and_the_budget_and_the_five_seconds():
    """The 85 seconds of the sums of time (20 to wait, 60 to work, 5 past it) are for a worker that is ready. A worker that is started inside a job, one whose predecessor died while it was idle, takes its start (about two seconds on the
    machine of the measurement in ``WorkerPool.HARD_EXTRA_S``) before it has the job, and the deadline of the job counts from the moment the job is delivered to it: a job never has less time because of a start, and the answer of a job
    that does not end comes by the start, the budget and the time past it. Here the start is 1.5 seconds, the budget 0.5 and the time past it 1.0."""
    start, budget, extra = 1.5, 0.5, 1.0
    pool = make(hard_extra_s=extra, initializer=pool_helpers.slow_start, init_args=(start,))
    try:
        assert run(pool, {"kind": "pid"})["ok"]  # (the first start, at the start of the pool)
        gone(pool)
        began = time.perf_counter()
        late = run(pool, {"kind": "sleep", "seconds": 60}, budget=budget)
        took = time.perf_counter() - began
        assert late["ok"] is False and late["code"] == "deadline"
        assert start + budget + extra - 0.2 < took < start + budget + extra + 3.0, took  # (the start is not taken out of the time of the job: it is 3.0 seconds and a little, not 1.5)
    finally:
        pool.close()


def test_a_job_whose_worker_is_started_inside_it_may_work_for_its_budget_and_the_time_past_it_in_full():
    """No job has less time to work because its worker had to be started: a job that works for the budget and most of the time past it, after a start that takes longer than that time, is answered, and is not ended."""
    start, budget, extra = 1.5, 0.5, 1.0
    pool = make(hard_extra_s=extra, initializer=pool_helpers.slow_start, init_args=(start,))
    try:
        assert run(pool, {"kind": "pid"})["ok"]
        gone(pool)
        answered = run(pool, {"kind": "sleep", "seconds": budget + extra - 0.4}, budget=budget)
        assert answered["ok"] is True, answered
    finally:
        pool.close()
