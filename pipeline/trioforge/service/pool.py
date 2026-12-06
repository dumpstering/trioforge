"""The worker processes of the kit service: a bounded queue in front of a few processes, each held to a hard deadline.

A solve is one core for a second or for many, and a thread does not help (the interpreter lock is released only in part), so a worker is a process, started with a fresh interpreter (``spawn``, on every system) that
reads the data once (the initializer) and then answers one job at a time. The pool owns ``workers`` of them, each with a thread of the pool that gives it its job and waits for the answer.

* **A bounded queue.** At most ``workers + queue_limit`` jobs are in the pool at once, the ones being worked and the ones waiting. A job that does not fit is refused at once with :class:`Busy`, which says in how many
  seconds to ask again (``retry_after``): the service answers 503 and never lets a request wait for ever for a place.
* **Parts before the answer.** The function of a worker may be a generator: every part it yields is sent to the pool at once and handed to the ``on_part`` of the job (from the thread of the worker's slot), and
  what it returns is the job's answer. A function that is no generator gives its answer alone.
* **A hard deadline.** The solver's own time limit is the normal budget. A worker that has not finished its job (the last part and the answer) by the budget of the job and :attr:`WorkerPool.HARD_EXTRA_S` (5 seconds) more is
  ended (that process, by its handle) and another is started in its place, and the job has the answer ``{"ok": False, "code": "deadline"}``; a worker that dies, or cannot start, gives ``{"ok": False, "code": "internal"}``
  and is replaced the same way. A worker that hangs holds its slot until then and never after it. The time a worker takes to start (reading the data) is not part of any job's time: a job begins when its worker is ready.
* **A job waits for a worker for a limited time** (``max_wait_s``, none by default: the service sets it; a job may be submitted with a wait of its own, which takes the place of the pool's: the service gives a kit a shorter
  one): a job that has been in the queue that long without a worker is answered ``{"ok": False, "code": "busy"}`` at that moment, and its place is free at once. A job that has a worker is never cut by it, however long it takes.
* **A worker that died while it was idle is noticed before a job is sent to it**: its process is looked at (and its connection, which a worker that has died has closed) when the job comes, and a dead one is replaced
  and the job goes to the new worker; a job is answered ``internal`` only for a worker that died while it had the job. The time a worker takes to start is not part of the job's time.
* **A job can be cancelled from outside** (:meth:`Job.abort`): a job that waits in the queue is dropped and its place is free at once (no worker is started for it), and the worker of one that is being worked is ended and replaced, whatever it is doing; no flag has to be
  looked at by the function. The job has the answer ``{"ok": False, "code": "cancelled"}`` and its place in the pool is free again.
* **Nothing of a job is kept or told.** What a job holds is sent to its worker and dropped; a function that raises is an ``internal`` answer that says nothing of the job, and nothing here logs a job.
* **The pool closes cleanly.** Every worker is ended by the thread of its own slot (no thread ever finds its connection let go of by another), a job that is being worked gets the ``internal`` answer, and one that waits
  gets it too.

The function of a worker (``function``, and the ``initializer`` that runs once) are module-level callables, since a worker finds them by name. The function takes a job and gives a dict (or is a generator that yields
dicts and returns one), and does not raise.
"""

from __future__ import annotations

import inspect
import logging
import multiprocessing
import queue
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future
from typing import Any

from trioforge.service import schema

__all__ = ["Busy", "Job", "WorkerPool"]

log = logging.getLogger("trioforge.service")
_STOP = object()
SLICE_S = 0.1  # how often a slot looks up from the connection of its worker to see whether the pool is closed or the job cancelled


class Busy(Exception):
    """The pool has no place for another job; ``retry_after`` is in how many seconds to ask again."""

    def __init__(self, retry_after: int) -> None:
        self.retry_after = retry_after
        super().__init__(f"busy: ask again in {retry_after} seconds")


class Job(Future):  # type: ignore[type-arg]
    """A job in the pool: a future of its answer (a dict), with ``on_part`` (called with each part the worker sends, from the thread of its slot) and :meth:`abort`."""

    def __init__(self, on_part: Callable[[Any], None] | None = None) -> None:
        super().__init__()
        self.on_part = on_part
        self._aborted = threading.Event()
        self.released = False  # (whether its place in the pool has been given back: once, by whoever comes first)
        self._gate = threading.Lock()  # (the slot that takes the job and the timer that gives it up for waiting too long: one of them gets it)
        self._begun = False
        self._expired = False

    def begin(self) -> bool:
        """The slot takes the job to work it: False for a job that was cancelled while it waited or that has been answered ``busy`` for waiting too long (nothing is to be done with it)."""
        with self._gate:
            if self._expired:
                return False
            self._begun = True
        return self.set_running_or_notify_cancel()

    def expire(self, answer: dict[str, Any]) -> bool:
        """Answer the job with ``answer`` because it waited too long for a worker: False when a worker has it already, or it has ended."""
        with self._gate:
            if self._begun or self._expired or self.done():
                return False
            self._expired = True
        self.set_result(answer)
        return True

    def abort(self) -> None:
        """Cancel the job: dropped if it waits (its place in the pool is free at once), its worker ended and replaced if it is being worked. The job's answer is ``{"ok": False, "code": "cancelled"}`` (a job that
        waited has none: ``cancelled()``)."""
        self._aborted.set()
        self.cancel()

    @property
    def aborted(self) -> bool:
        return self._aborted.is_set()


def _answer(code: str, message: str | None = None) -> dict[str, Any]:
    return {"ok": False, "code": code, "message": message or schema.WORDS["internal"]}


def _busy() -> dict[str, Any]:
    return _answer("busy", schema.WORDS["busy"])


def _send(connection: Any, message: tuple[str, Any]) -> bool:
    try:
        connection.send(message)
        return True
    except (OSError, ValueError):  # (the pool has gone: there is nobody to tell)
        return False


def _serve(connection: Any, initializer: Callable[..., None] | None, init_args: tuple[Any, ...], function: Callable[[Any], Any]) -> None:
    """The life of a worker process: start (the initializer), say so, then take a job, work it (sending the parts of a function that yields them), answer it, and so on until the pool closes the connection."""
    try:
        if initializer is not None:
            initializer(*init_args)
    except BaseException:  # noqa: BLE001 - the pool is told; what went wrong is not (it may name the data)
        _send(connection, ("failed", None))
        return
    if not _send(connection, ("ready", None)):
        return
    while True:
        try:
            job = connection.recv()
        except (EOFError, OSError):
            return
        try:
            outcome = function(job)
            if inspect.isgenerator(outcome):
                result: Any = None
                try:
                    while True:
                        if not _send(connection, ("part", next(outcome))):
                            return
                except StopIteration as stop:
                    result = stop.value
            else:
                result = outcome
        except Exception:  # noqa: BLE001 - the function is meant not to raise; if it does the worker goes on and the job is told nothing of it
            result = _answer("internal")
        if not _send(connection, ("done", result)):
            return


class _Slot:
    """One worker process and the thread of the pool that serves it."""

    def __init__(self, pool: WorkerPool, number: int) -> None:
        self.pool = pool
        self.process: Any = None
        self.connection: Any = None
        self.thread = threading.Thread(target=self._loop, name=f"trioforge-worker-{number}", daemon=True)

    # -- the process --

    def _start(self) -> bool:
        """A worker that is ready (the initializer has run); False when it could not start: the system refused the pipe or the process, it did not say it was ready in time, or the pool was closed meanwhile. It
        never raises (a thread of a slot that died of a refused spawn would leave the pool one worker short for ever): the next job tries again. Only the thread of this slot starts and ends its worker."""
        pool = self.pool
        parent = child = None
        try:
            parent, child = pool.context.Pipe()
            process = pool.context.Process(target=_serve, args=(child, pool.initializer, pool.init_args, pool.function), daemon=True)
            process.start()
        except Exception as error:  # noqa: BLE001 - whatever the system refuses is a start that failed; the kind is all that is logged
            log.error("a worker could not be started: %s", type(error).__name__)
            for end in (parent, child):
                if end is not None:
                    try:
                        end.close()
                    except OSError:
                        pass
            return False
        child.close()
        self.process, self.connection = process, parent
        deadline = time.monotonic() + pool.start_timeout_s
        try:
            while not pool.closed and time.monotonic() < deadline:
                if parent.poll(SLICE_S):
                    if parent.recv()[0] == "ready":
                        return True
                    break
        except (EOFError, OSError):
            pass
        self._end()
        return False

    def _end(self) -> None:
        """End the worker (this process, by its handle) and let go of its connection."""
        process, connection = self.process, self.connection
        self.process = self.connection = None
        if connection is not None:
            try:
                connection.close()
            except OSError:
                pass
        if process is not None:
            if process.is_alive():
                process.terminate()
            process.join(5)
            if process.is_alive():
                process.kill()
                process.join(5)

    # -- the jobs --

    def _run(self, work: Any, budget_s: float, job: Job) -> dict[str, Any]:
        """Send the job and wait for it: the parts go to ``job.on_part`` as they come; the deadline is for the whole of it; a cancel or a close ends the worker, and this thread is the only one that does."""
        pool = self.pool
        if job.aborted:  # (no worker is started for a job that nobody waits for)
            return _answer("cancelled", "The job was cancelled.")
        if self.process is not None and not self._well():  # (a worker that died while it was idle: it is replaced now, and the job goes to the new one)
            self._end()
        if self.process is None and not self._start():
            return _answer("internal")
        if not self._deliver(work):
            return _answer("internal")
        connection = self.connection
        deadline = time.monotonic() + budget_s + pool.hard_extra_s
        try:
            while True:
                if job.aborted:
                    self._end()
                    return _answer("cancelled", "The job was cancelled.")
                if pool.closed:
                    self._end()
                    return _answer("internal")
                if time.monotonic() >= deadline:  # (the worker has not finished by the budget and a little more: it is ended, and replaced when it is next needed)
                    self._end()
                    return _answer("deadline", "The worker did not answer in time.")
                if not connection.poll(SLICE_S):
                    continue
                kind, payload = connection.recv()
                if kind == "part":
                    self._part(job, payload)
                elif kind == "done":
                    return payload
                else:
                    self._end()
                    return _answer("internal")
        except (EOFError, OSError, ValueError):  # (the worker died, or its pipe did)
            self._end()
            return _answer("internal")

    def _well(self) -> bool:
        """Whether the worker is there and well: its process is alive, and its connection has nothing to say (an idle worker says nothing: a connection that can be read from, at this point, is one whose other end has
        gone)."""
        try:
            return bool(self.process.is_alive()) and not self.connection.poll(0)
        except (EOFError, OSError, ValueError):
            return False

    def _deliver(self, work: Any) -> bool:
        """Send the job to the worker. A pipe that cannot take it is the pipe of a worker that died before it had a job, so the worker is replaced and the job sent once more; False when that cannot be done either."""
        for attempt in (0, 1):
            try:
                self.connection.send(work)
                return True
            except (EOFError, OSError, ValueError):
                self._end()
                if attempt == 1 or not self._start():
                    return False
        return False

    @staticmethod
    def _part(job: Job, part: Any) -> None:
        if job.on_part is None:
            return
        try:
            job.on_part(part)
        except Exception as error:  # noqa: BLE001 - whoever listens is not the worker's business: what is logged is the kind of fault, never a part
            log.error("a part of a job could not be handed on: %s", type(error).__name__)

    def _loop(self) -> None:
        pool = self.pool
        self._start()  # (the worker is up before the first job; one that cannot start is tried again with it)
        while True:
            item = pool.queue.get()
            if item is _STOP:
                break
            work, budget_s, job = item
            try:
                if job.begin():
                    job.set_result(self._run(work, budget_s, job))
            except BaseException as error:  # noqa: BLE001 - the future must be settled whatever happened
                if not job.done():
                    job.set_exception(error)
            finally:
                pool.release(job)
            if self.process is None and not pool.closed:
                self._start()  # (the worker that was ended is replaced now, not when the next job has to wait for it)
        self._end()


class WorkerPool:
    """``workers`` processes behind a queue of ``queue_limit`` places (see the module docstring).

    ``function(job)`` is what a worker does with a job, and ``initializer(*init_args)`` what it does once when it starts; ``hard_extra_s`` is the time past a job's budget that its worker has before it is ended
    (:attr:`HARD_EXTRA_S`), ``start_timeout_s`` how long a worker may take to start (a minute), ``retry_after_s`` what a refused job is told and ``max_wait_s`` the longest a job waits for a worker (None: for as long as it
    takes)."""

    #: the time past the budget of a job that its worker has before it is ended: the 5 of the sums of time (a job waits for a worker for at most ``schema.MAX_WAIT_S`` = 20, or ``schema.KIT_MAX_WAIT_S`` = 5 for a kit, works for
    #: its budget, at most ``schema.MAX_BUDGET_MS`` = 60 (a kit has ``KIT_BUDGET_S`` = 20 of ``service/app.py``), and this: 20 + 60 + 5 = 85 seconds for any request, and 5 + 20 + 5 = 30 for a kit; the page waits for the 85 and 5 more,
    #: 20 + 60 + 5 + 5 = 90, for a best kit or an Upgrade, and for the 30 and 5 more, 35, for a kit).
    #: **These sums are for a worker that is ready.** A worker that has to be started inside a job (one that died while it was idle and is replaced when the job comes, or whose replacement could not start before) takes its start
    #: before it has the job, and the deadline of the job counts from the moment the job is delivered to it, so the start is outside the 85: a job that does not end is answered by the start and the 85 (less what it waited). The start was
    #: measured on one PC, not on Cloud Run: with the process alone (the real catalog and tables of the checkout, 24 logical CPUs) it is 2.06 seconds, in four runs of 2.05 to 2.09, and in a local container limited to 2 CPUs and 2 GiB (``scripts/container-measure.py``) the first good ``GET /v1/meta`` came 3.5 to 4.5 seconds after ``docker run`` (three runs): that is the start of the Python process and of the pool, which the main process answers without a worker (the pool does not wait for its workers when it is made), so it is not the start of a worker. The container figure for a worker alone is not measured: what the same script measured there, in the same three runs, is the first best kit, which waits for a worker to have read its data and for the trio to be loaded and then solves, 2.15 to 2.20 seconds after that first ``GET /v1/meta``.
    #: That fits in the 5 seconds that the page keeps past the service's 85 (the 90 above has 5 for the way back), so the page still hears the answer; and no job has less time to work because of it, since the deadline is not moved to
    #: count the start (``test_service_pool.py`` holds both with a slow start). A start of 5 seconds or more would let the page's 90 end first for a job that does not end.
    HARD_EXTRA_S = 5.0

    def __init__(
        self, workers: int, queue_limit: int, *, function: Callable[[Any], Any], initializer: Callable[..., None] | None = None, init_args: tuple[Any, ...] = (),
        hard_extra_s: float = HARD_EXTRA_S, start_timeout_s: float = 60.0, retry_after_s: int = 5, max_wait_s: float | None = None,
    ) -> None:  # fmt: skip
        if workers < 1 or queue_limit < 0:
            raise ValueError("a pool has at least one worker and a queue of at least none")
        self.function, self.initializer, self.init_args = function, initializer, init_args
        self.hard_extra_s, self.start_timeout_s, self.retry_after_s = hard_extra_s, start_timeout_s, retry_after_s
        if max_wait_s is not None and max_wait_s <= 0:
            raise ValueError("the longest wait for a worker is a number of seconds above 0")
        self.max_wait_s = max_wait_s
        self.capacity = workers + queue_limit
        self.context = multiprocessing.get_context("spawn")
        self.queue: queue.Queue[Any] = queue.Queue()
        self.closed = False
        self._pending = 0
        self._lock = threading.Lock()
        self._slots = [_Slot(self, number) for number in range(workers)]
        for slot in self._slots:
            slot.thread.start()

    @property
    def pending(self) -> int:
        """How many jobs are in the pool: being worked and waiting."""
        with self._lock:
            return self._pending

    def processes(self) -> list[Any]:
        """The worker processes there are now (a worker that is being replaced is not among them)."""
        return [slot.process for slot in self._slots if slot.process is not None]

    def release(self, job: Job) -> None:
        """Give back the place of a job in the pool: once, whether it is the job that ended, one that was aborted while it waited, or one that close() answered."""
        with self._lock:
            if not job.released:
                job.released = True
                self._pending -= 1

    def _dropped(self, job: Job) -> None:
        if job.cancelled():  # (aborted while it waited: it will never be worked, and its place need not wait for a worker to reach it in the queue)
            self.release(job)

    def submit(self, work: Any, budget_s: float, on_part: Callable[[Any], None] | None = None, *, max_wait_s: float | None = None) -> Job:
        """Put a job in the pool: a :class:`Job`, the future of its answer (a dict: the function's, or ``{"ok": False, "code": "deadline" | "cancelled" | "internal"}``), whose ``on_part`` is the callable given.
        ``max_wait_s`` is the longest this job waits for a worker, in place of the pool's (None: the pool's). :class:`Busy` when the pool is full, ``RuntimeError`` when it is closed."""
        if max_wait_s is not None and max_wait_s <= 0:
            raise ValueError("the longest wait for a worker is a number of seconds above 0")
        wait_s = self.max_wait_s if max_wait_s is None else max_wait_s
        job = Job(on_part)
        with self._lock:  # (the job is put in the queue under the lock that close() takes to say the pool is closed: none can come after close has emptied the queue and stopped the slots)
            if self.closed:
                raise RuntimeError("the pool is closed")
            if self._pending >= self.capacity:
                raise Busy(self.retry_after_s)
            self._pending += 1
            job.add_done_callback(self._dropped)
            self.queue.put((work, budget_s, job))
        if wait_s is not None:
            timer = threading.Timer(wait_s, self._gave_up, args=(job,))
            timer.daemon = True
            job.add_done_callback(lambda _done: timer.cancel())
            timer.start()
        return job

    def _gave_up(self, job: Job) -> None:
        """A job has waited its longest wait (``max_wait_s``, the pool's or its own) and has no worker: it is answered busy, and its place is free."""
        if job.expire(_busy()):
            self.release(job)

    def close(self) -> None:
        """End the workers. A job that was waiting is answered ``internal``, and one that is being worked is answered ``internal`` by the thread of its slot, which ends its worker: nothing is let go of under a thread that uses it."""
        with self._lock:
            if self.closed:
                return
            self.closed = True
        while True:
            try:
                item = self.queue.get_nowait()
            except queue.Empty:
                break
            if item is not _STOP:
                if item[2].begin():
                    item[2].set_result(_answer("internal"))
                self.release(item[2])
        for _ in self._slots:
            self.queue.put(_STOP)
        for slot in self._slots:
            slot.thread.join(30)
        for slot in self._slots:
            if not slot.thread.is_alive():
                slot._end()
