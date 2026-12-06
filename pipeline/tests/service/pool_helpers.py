"""Functions for the worker processes of the pool tests. They are module-level, because a worker process is started fresh (spawn) and finds them by name."""

from __future__ import annotations

import os
import time

STARTED: list[str] = []


def remember(tag: str) -> None:
    """The initializer: what a worker keeps from its start."""
    STARTED.append(tag)


def work(job):
    kind = job["kind"]
    if kind == "pid":
        return {"ok": True, "pid": os.getpid(), "started": list(STARTED)}
    if kind == "sleep":
        began = time.time()
        time.sleep(job["seconds"])
        return {"ok": True, "pid": os.getpid(), "began": began, "ended": time.time()}
    if kind == "die":
        os._exit(3)
    if kind == "raise":
        raise RuntimeError("the body of the request: SECRET")
    raise AssertionError(kind)


def slow_job(job):
    """What a worker of the service does with a job, as far as the HTTP layer can tell: wait a little and answer."""
    time.sleep(job["request"].get("seconds", 1.0) if "seconds" in job["request"] else 1.0)
    return {"ok": True, "answer": {"pid": os.getpid(), "key": "slow"}}


def hang_job(job):
    time.sleep(60)
    return {"ok": True, "answer": {}}


def failing_initializer():
    raise RuntimeError("no data")


def stream(job):
    """A function that sends parts: ``parts`` of them, ``every`` seconds apart, then answers."""
    for number in range(job["parts"]):
        time.sleep(job.get("every", 0.05))
        yield {"n": number, "pid": os.getpid()}
        if job.get("raise_at") == number:
            raise RuntimeError("the body of the request: SECRET")
    return {"ok": True, "parts": job["parts"], "pid": os.getpid()}


def parts_job(job):
    """What a worker of the service does with an Upgrade job, as far as the HTTP layer can tell: step 0, then as many steps as the request asks for (``steps``), each ``every`` seconds after the one before (the number of
    owned entries, in tenths of a second: a request names the pace this way), then done. It answers with ``{"ok": True}``."""
    request = job["request"]
    every = len(request["owned"]) / 10
    yield {"type": "step", "index": 0, "pid": os.getpid()}
    for number in range(1, request["steps"] + 1):
        time.sleep(every)
        yield {"type": "step", "index": number, "pid": os.getpid()}
    yield {"type": "done", "stopped": "limit", "steps": request["steps"], "elapsed_ms": 0}
    return {"ok": True}


def parts_then_hang(job):
    """Two parts, and then the worker hangs (its pool ends it at the deadline of the job)."""
    yield {"type": "step", "index": 0, "pid": os.getpid()}
    yield {"type": "step", "index": 1, "pid": os.getpid()}
    time.sleep(120)
    return {"ok": True}


def refuses(job):
    return {"ok": False, "code": "unknown-item", "message": "An owned item (entry 2) is not in the item table.", "field": "owned"}


def slow_start(seconds):
    """The initializer of a worker that takes ``seconds`` to start (the data of the real service takes about two)."""
    time.sleep(seconds)
