"""The HTTP layer of the kit service: ``GET /v1/meta``, ``POST /v1/best-kit``, ``POST /v1/upgrade``, ``POST /v1/kit/value`` and ``POST /v1/kit/motes``, over :mod:`trioforge.service.engine` and a pool of worker processes. Run it with
``uvicorn trioforge.service.app:create_app --factory`` (the settings are read from the environment: ``$TRIOFORGE_CATALOG``, ``$TRIOFORGE_SERVICE_WORKERS``, ``$TRIOFORGE_SERVICE_QUEUE``, ``$TRIOFORGE_SERVICE_TRIOS``, ``$TRIOFORGE_SERVICE_CORS``, ``$TRIOFORGE_SERVICE_TABLES_ROOT``: the root of the rules and the client tables, this checkout when it is not set, and ``$TRIOFORGE_SERVICE_HELD``).

It is thin. What it does is only what the HTTP layer must:

* **Answer a page of another origin only when the service lists that origin** (:attr:`ServiceSettings.cors_origins`, empty by default, never a wildcard). The preview of the site serves the page and passes ``/v1/`` on to the
  service, so the page and the service are one origin and need no CORS at all; a page served elsewhere needs its origin in the list.

* **Work out the held items when it starts, and refuse to start without them.** The set of items that the held list keeps out of every kit (``rules/held.json``: :meth:`~trioforge.service.engine.Engine.held`) is worked out
  before the first request, from the release check's own function; a list that cannot be read (a file that is missing, an item the catalog does not have) stops the service, as any other input that is missing does. The
  workers are given the set, so none of them works it out again.
* **Read the body, and hold it to its limit** (:data:`~trioforge.service.schema.MAX_BODY_BYTES`, counted as it arrives). The body is never logged and never sent back: a refusal says a fixed sentence under its
  stable code (``{"error": {"code", "message"}}``, and ``field`` when a field is to blame), whatever was sent.
* **Refuse before it asks a worker** what the limits and the data refuse (the schema, the release the request expects, its trio, level and race): such a request takes no place in the pool.
* **Join identical requests.** Requests in flight at the same time with the same store key (and the same budget, which can change what a stopped solve found) cost one solve; the others wait for it and get the very
  answer. Nothing is kept once it is sent.
* **Give the rest to the pool** (a bounded queue in front of worker processes; a full one is a 503 with ``retry_after``, in the body and in ``Retry-After``). A worker that has not answered by its budget and
  five seconds more is ended and replaced, and the request gets the clean answer of a kit not found in time (200, ``status: "time_limit"``, ``proven: false``).

``POST /v1/upgrade`` streams (``application/x-ndjson``: one JSON object a line, as the worker makes the parts: Equip now, then the steps of the farm path or the best set or Every slot, then ``done``, always last).
What the limits and the data refuse, and a worker's refusal before its first part, is a status with its error object before any line; a full pool is a 503 before any line. Nobody else waits for an Upgrade job
(it holds the visitor's gear list): there is no single flight and nothing is kept, and a client that goes away cancels its job, whose worker is ended and replaced and whose place is free at once. A worker that has not
finished by its budget and five seconds more is ended, and the stream ends with a ``done`` that says ``time``; a fault after some parts ends it with a ``done`` that says ``error``.

``POST /v1/kit/value`` (the value of a kit, its best buffs or its exchange rates, by the ``want`` of the request) and ``POST /v1/kit/motes`` (the order in which to spend motes on it) answer one JSON object. A kit is a
visitor's gear, so nothing of it is joined with another request, kept, logged or sent back: each request is a job of its own, and what the limits and the data refuse is refused before the pool is asked. A kit is
quick (:data:`KIT_BUDGET_S` is far more than it needs): a worker that has not answered by then and five seconds more is ended and replaced, and the request is a 504 ``timeout``. A kit also waits for a worker for a
shorter time than the other jobs (:data:`KIT_MAX_WAIT_S`, 5 seconds, then ``busy``), so a full pool says so soon: the longest a kit takes is 5 + 20 + 5 = 30 seconds, and the page's limit for one is those and 5 more.
"""

from __future__ import annotations

import asyncio
import hmac
import logging
import os
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from starlette.requests import ClientDisconnect

from trioforge.service import engine as engine_module
from trioforge.service import schema
from trioforge.service.engine import Engine, Settings
from trioforge.service.pool import Busy, WorkerPool
from trioforge.service.schema import BestKitRequest, RequestError, UpgradeRequest

__all__ = ["ServiceSettings", "create_app"]

log = logging.getLogger("trioforge.service")
HEADERS = {"Cache-Control": "no-store"}
#: the time a worker has to work out a kit (a search that uses its 6,000 calls of the evaluator takes 3.6 to 4.9 s, and every mote of a kit of 22 items after such a search 4.3 to 6.1 s, whatever the load of the machine), before the hard extra time of the pool.
#: The longest a kit takes in the service is the wait for a worker, this, and the hard extra time: ``KIT_MAX_WAIT_S`` + 20 + ``WorkerPool.HARD_EXTRA_S`` = 5 + 20 + 5 = 30 seconds, and ``KIT_LIMIT_MS`` of ``static/remote/kitvalue.js``,
#: the page's limit for a kit, is that and 5 seconds more for the answer to come back: 35
KIT_BUDGET_S = 20.0


#: an origin that may call the service from a page of its own: a scheme, a host and perhaps a port, and nothing else (no path, no wildcard, no ``null``)
_CORS_ORIGIN = re.compile(r"https?://[A-Za-z0-9.-]{1,100}(?::[0-9]{1,5})?")
#: the header the site's worker puts the key between it and the service in, and what a key may be (visible ASCII, no space, up to 200 characters: it goes in a header as it is)
PROXY_HEADER = "X-TrioForge-Proxy"
_KEY_SHAPE = re.compile(r"[!-~]{1,200}")
#: the white space that is around the value of a header field and no part of it (HTTP's optional white space: a space or a tab)
OWS = b" \t"
#: the longest a job waits for a worker (see the sum in the docstring of :class:`ServiceSettings`), and the longest a kit job does (the sum for a kit is at :data:`KIT_BUDGET_S`)
MAX_WAIT_S = schema.MAX_WAIT_S
KIT_MAX_WAIT_S = schema.KIT_MAX_WAIT_S


@dataclass(frozen=True)
class ServiceSettings:
    """``engine`` (the data and the trios kept: :class:`~trioforge.service.engine.Settings`), the ``workers`` of the pool and the ``queue`` of jobs that may wait for one, the ``retry_after_s`` a refused request is told,
    the ``hard_extra_s`` a worker has past the budget of its job and the ``read_timeout_s`` a client has to send the whole of its body (10 seconds), and the ``cors_origins`` that may call the service from a page of their
    own (none by default; each is an origin such as ``https://trioforge.example``, a wildcard or anything else is a :class:`ValueError`).

    ``max_wait_s`` is the longest a job waits for a worker (:data:`MAX_WAIT_S`, 20 seconds): past it the answer is ``busy`` with ``retry_after``. The time a request can take is that, the longest job (the longest budget,
    ``schema.MAX_BUDGET_MS``, and the time a worker has past it, ``WorkerPool.HARD_EXTRA_S``): 20 + 60 + 5 = 85 seconds, and the limits around the service are set from that sum: the page waits for a best kit or an Upgrade for
    all of it and 5 seconds more to carry the answer, 20 + 60 + 5 + 5 = 90 (``jobLimitMs`` of ``static/remote/service.js``, so that a full pool reads as ``busy`` and never as a time-out), the site's worker gives up on an answer
    at 90 seconds (``PROXY_ANSWER_MS`` of ``site/build.py``) and the platform's request time-out is 120 (``deploy/deploy.sh``).

    ``kit_max_wait_s`` is the longest a kit job waits for a worker (:data:`KIT_MAX_WAIT_S`, 5 seconds, and never more than ``max_wait_s``): a kit is short, so a full pool answers ``busy`` for it after that, and the longest
    kit path is 5 + 20 + 5 = 30 seconds, which the page's limit for a kit (35: ``KIT_LIMIT_MS`` of ``static/remote/kitvalue.js``) covers with 5 more to carry the answer.

    ``proxy_key`` is the key between the site's worker and the service (``$TRIOFORGE_SERVICE_PROXY_KEY``; none by default): set, the service refuses (403, a fixed sentence, before it reads any of the body) every request whose
    ``X-TrioForge-Proxy`` header is not that value, compared in constant time. It is kept out of ``repr``, never written to a file, a log or an answer."""

    engine: Settings = field(default_factory=Settings)
    workers: int = 2
    queue: int = 8
    retry_after_s: int = 5
    hard_extra_s: float = WorkerPool.HARD_EXTRA_S
    read_timeout_s: float = 10.0
    cors_origins: tuple[str, ...] = ()
    max_wait_s: float = MAX_WAIT_S
    kit_max_wait_s: float = KIT_MAX_WAIT_S
    proxy_key: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        listed: list[str] = []
        for origin in self.cors_origins:
            if not isinstance(origin, str) or _CORS_ORIGIN.fullmatch(origin) is None:
                raise ValueError("a CORS origin is a scheme, a host and perhaps a port, such as https://trioforge.example (no wildcard, no path)")
            if origin not in listed:
                listed.append(origin)
        object.__setattr__(self, "cors_origins", tuple(listed))
        if self.max_wait_s <= 0 or self.kit_max_wait_s <= 0:
            raise ValueError("the longest wait for a worker is a number of seconds above 0")
        if self.proxy_key is not None and (not isinstance(self.proxy_key, str) or _KEY_SHAPE.fullmatch(self.proxy_key) is None):
            raise ValueError("the key between the proxy and the service is 1 to 200 visible ASCII characters, with no space")

    @classmethod
    def from_env(cls) -> ServiceSettings:
        count = engine_module.count_from_env  # (ASCII digits only, else the default)
        return cls(
            engine=Settings(max_trios=count("TRIOFORGE_SERVICE_TRIOS", engine_module.DEFAULT_TRIOS), tables_root=_tables_root_from_env(), held_from=_held_from_env()),
            workers=count("TRIOFORGE_SERVICE_WORKERS", min(2, os.cpu_count() or 1)), queue=count("TRIOFORGE_SERVICE_QUEUE", 8),
            cors_origins=tuple(item for item in (part.strip() for part in os.environ.get("TRIOFORGE_SERVICE_CORS", "").split(",")) if item),
            proxy_key=os.environ.get("TRIOFORGE_SERVICE_PROXY_KEY") or None,
        )


def _tables_root_from_env() -> str | None:
    """``$TRIOFORGE_SERVICE_TABLES_ROOT`` as an absolute path (a relative one is taken from the working folder), None when it is not set or empty; a value that is not a root of tables is a ``ValueError``, so that the
    service does not start (:func:`~trioforge.service.engine.check_tables_root`)."""
    value = os.environ.get(engine_module.TABLES_ROOT_ENV, "")
    if not value:
        return None
    return str(Path(engine_module.check_tables_root(value)).resolve())


def _held_from_env() -> str:
    """``$TRIOFORGE_SERVICE_HELD`` (:data:`~trioforge.service.engine.HELD_ENV`): ``list`` (the held list of the rules, which is what the service is when it is not set or empty) or ``none`` (nothing is held: a service
    over invented items, whose catalog the real list does not fit; the image never sets it); another value is a ``ValueError``, so that the service does not start with a safety it was asked for in a word it does not know."""
    value = os.environ.get(engine_module.HELD_ENV, "") or "list"
    if value not in engine_module.HELD_FROM:
        raise ValueError(f"${engine_module.HELD_ENV} is {' or '.join(engine_module.HELD_FROM)}")
    return value


def kit_wait_s(settings: ServiceSettings) -> float:
    """The longest a kit job waits for a worker: its own wait, or the wait of every job when that is shorter."""
    return min(settings.kit_max_wait_s, settings.max_wait_s)


def _error(code: str, field_name: str | None = None, message: str | None = None, **more: Any) -> tuple[int, bytes]:
    body: dict[str, Any] = {"code": code, "message": message or schema.WORDS[code]}
    if field_name is not None:
        body["field"] = field_name
    return schema.STATUS[code], schema.encode({"error": {**body, **more}})


def _said(refusal: RequestError) -> str | None:
    """The message of a refusal that is sent back, or None for the fixed sentence of its code: a sentence about a tier (the kit's own for a bad kit, and one that names the top tier of the world: :data:`trioforge.service.schema.TIER_SENTENCES`)
    holds a number and nothing the request said, and no other message of a request is sent back."""
    return refusal.message if refusal.message in schema.TIER_SENTENCES else None


def _reply(status: int, payload: bytes, **headers: str) -> Response:
    return Response(payload, status_code=status, media_type="application/json", headers={**HEADERS, **headers})


async def _read(request: Request, limit: int = schema.MAX_BODY_BYTES, seconds: float = 10.0) -> bytes:
    """The body of a request, refused as soon as it is longer than the limit (and before it is all in memory when it says so), and refused (``slow-body``) when the whole of it has not come in ``seconds``: a client that
    sends a byte now and then cannot hold a handler open."""
    declared = request.headers.get("content-length", "")
    if declared.isascii() and declared.isdigit() and int(declared) > limit:
        raise RequestError("too-large")
    chunks, size = [], 0
    try:
        async with asyncio.timeout(seconds):
            async for chunk in request.stream():
                size += len(chunk)
                if size > limit:
                    raise RequestError("too-large")
                chunks.append(chunk)
    except TimeoutError:
        raise RequestError("slow-body") from None
    return b"".join(chunks)


async def _answer_raw(send: Any, status: int, payload: bytes, **headers: str) -> None:
    """A whole response sent straight to the server, for the layers that stand outside the application."""
    fields = [(b"content-type", b"application/json"), (b"cache-control", b"no-store"), (b"content-length", str(len(payload)).encode())]
    fields.extend((name.lower().encode(), value.encode()) for name, value in headers.items())
    await send({"type": "http.response.start", "status": status, "headers": fields})
    await send({"type": "http.response.body", "body": payload})


class _Gate:
    """The outermost check of every request: with a key set (:attr:`ServiceSettings.proxy_key`) a request whose ``X-TrioForge-Proxy`` header is not that value (or is there twice, or not at all) is refused with a 403 and
    a fixed sentence, whatever its method and path, **before any of its body is read** and with no line in the log (nothing of the request is looked at but that header). The comparison is :func:`hmac.compare_digest`
    of two byte strings, so that its time says nothing of how much of a guess was right and no byte of a header can make it raise.

    **White space around the value is no part of it** (HTTP's rule for the value of a header field: spaces and tabs at either end are dropped, and a server does so before an application sees the field): a right key with
    spaces or tabs around it is the right key, and a wrong one stays wrong however it is padded. Inside the value, white space is part of it: a key has none (:data:`_KEY_SHAPE`), so a value with any inside is never the key."""

    def __init__(self, app: Any, key: str) -> None:
        self.app = app
        self.key = key.encode("ascii")
        self.refusal = schema.encode({"error": {"code": "forbidden", "message": schema.WORDS["forbidden"]}})

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        wanted = PROXY_HEADER.lower().encode()
        found = [value for name, value in scope.get("headers", ()) if name.lower() == wanted]
        if len(found) == 1 and hmac.compare_digest(found[0].strip(OWS), self.key):
            await self.app(scope, receive, send)
            return
        await _answer_raw(send, schema.STATUS["forbidden"], self.refusal)


#: what the server says when it cancels the requests that are still open as it stops (uvicorn: ``Server.shutdown``, when ``timeout_graceful_shutdown`` is over), in the cancellation that reaches the application
STOPPING = "graceful shutdown"


def _stopping(error: BaseException) -> bool:
    """Whether a cancellation is the server's, as it stops (its message says so). Any other (a client that went away, a timeout, a task of a test that is cancelled) is not, and is never swallowed."""
    return any(isinstance(item, str) and STOPPING in item for item in error.args)


class _Quiet:
    """The outermost layer of the application: a request that the server cancels while it is still open, because the service is stopping and the grace of its connection is over (:func:`_stopping`), ends where it is,
    with what a client can read. A response that has begun is ended; one that has not is the 503 ``busy`` (another instance will take the next). Nothing is raised, so the server logs no traceback for a request it ended
    itself. Every other cancellation goes on as it was."""

    def __init__(self, app: Any, retry_after_s: int = 5) -> None:
        self.app = app
        self.refusal = schema.encode({"error": {"code": "busy", "message": schema.WORDS["busy"], "retry_after": retry_after_s}})
        self.retry_after_s = retry_after_s

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        state = {"started": False, "ended": False}

        async def watching(message: Any) -> None:
            if message["type"] == "http.response.start":
                state["started"] = True
            elif message["type"] == "http.response.body" and not message.get("more_body", False):
                state["ended"] = True
            await send(message)

        try:
            await self.app(scope, receive, watching)
        except asyncio.CancelledError as cancelled:
            if not _stopping(cancelled):
                raise
            if state["ended"]:
                return
            try:
                if state["started"]:
                    await send({"type": "http.response.body", "body": b"", "more_body": False})
                else:
                    await _answer_raw(send, 503, self.refusal, **{"Retry-After": str(self.retry_after_s)})
            except Exception:  # noqa: BLE001 - the client has gone, or the connection is: nobody is left to tell
                pass


async def _disconnected(_request: Request, _error: Exception) -> Response:
    """A client that went away while its body was being read: there is nobody to answer, and nothing to log."""
    return Response(status_code=499)


def _tell(loop: asyncio.AbstractEventLoop, events: asyncio.Queue[tuple[str, Any]], event: tuple[str, Any]) -> None:
    """Hand an event of a job (made in the thread of its slot) to the stream that waits for it. A loop that is closed has nobody waiting: the event is dropped, and nothing is raised in the pool's thread."""
    try:
        loop.call_soon_threadsafe(events.put_nowait, event)
    except RuntimeError:
        pass


def _line(part: dict[str, Any]) -> bytes:
    return schema.encode(part) + b"\n"


def _refusal(result: dict[str, Any], retry_after_s: int = 5) -> tuple[int, bytes]:
    """The status and the bytes of a refusal a worker made: its code (``internal`` for any that is not one of ours), the field it is about and, for a refusal, its words (the sentences of the service; the words of a
    fault are never sent). A job that waited too long for a worker is the ``busy`` answer of a full pool, with ``retry_after_s``."""
    code = result.get("code")
    if code not in schema.STATUS or code == "internal":
        return _error("internal")
    if code == "busy":
        return _error("busy", retry_after=retry_after_s)
    field_name, message = result.get("field"), result.get("message")
    return _error(code, field_name if isinstance(field_name, str) else None, message if isinstance(message, str) and 0 < len(message) <= 200 else None)


def _refused(result: dict[str, Any], retry_after_s: int) -> Response:
    """The response for a refusal a worker made (:func:`_refusal`): a 503 carries ``Retry-After`` as well."""
    status, payload = _refusal(result, retry_after_s)
    return _reply(status, payload, **({"Retry-After": str(retry_after_s)} if status == 503 else {}))


class _JobStream(StreamingResponse):
    """The streaming response of a job. Whenever the response ends or is cancelled, however early, the job is aborted if it has not ended: nobody else waits for it, so its worker is ended and its place freed. (The
    end of a generator is not the place for it: a client that has gone away before the first message was sent leaves a generator that was never started, and a generator that was never started is never closed.)

    A response that the server cancels while it is being sent (the service is stopping, and the grace of the connection is over: :func:`_stopping`) is ended by ``closing()``, the last line a stream has (its ``done``, which says
    ``error``), and then returns: nothing is raised, so the server writes no traceback for a stream it cut itself."""

    def __init__(self, content: AsyncIterator[bytes], job: Any, closing: Any, **more: Any) -> None:
        super().__init__(content, **more)
        self.job = job
        self.closing = closing

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        started = {"yes": False}

        async def watching(message: Any) -> None:
            started["yes"] = started["yes"] or message["type"] == "http.response.start"
            await send(message)

        try:
            await super().__call__(scope, receive, watching)
        except asyncio.CancelledError as cancelled:
            if not self.job.done():
                self.job.abort()
            if not started["yes"] or not _stopping(cancelled):
                raise
            try:
                await send({"type": "http.response.body", "body": self.closing(), "more_body": False})
            except Exception:  # noqa: BLE001 - the client has gone: nobody is left to tell
                pass
        finally:
            if not self.job.done():
                self.job.abort()


def _result_of(job: Any) -> dict[str, Any]:
    """What an ended job came to: its answer, or the clean ``internal`` answer for one that was cancelled, that holds an exception (a worker that died hard can leave one in the future of its job) or that holds
    anything but an answer. Never an exception."""
    try:
        result = None if job.cancelled() else job.result()
    except Exception:  # noqa: BLE001 - the kind of fault is all that is told, and it is not told to the visitor
        result = None
    return result if isinstance(result, dict) else {"ok": False, "code": "internal"}


class _Service:
    """What the routes share: the engine of this process (the data, the keys and the versions), the pool of workers and the solves in flight."""

    def __init__(self, settings: ServiceSettings, engine: Engine, pool: Any) -> None:
        self.settings, self.engine, self.pool = settings, engine, pool
        self.flights: dict[tuple[str, int], asyncio.Future[tuple[int, bytes]]] = {}

    async def meta(self) -> Response:
        try:
            return _reply(200, schema.encode(await asyncio.to_thread(self.engine.meta)))
        except engine_module.DataError:
            return _reply(*_error("internal"))

    async def best_kit(self, request: Request) -> Response:
        try:
            parsed = schema.parse_body(await _read(request, schema.MAX_BODY_BYTES, self.settings.read_timeout_s))
            await asyncio.to_thread(self.engine.validate, parsed)  # (the first call reads the catalog: not on the event loop)
            key = await asyncio.to_thread(self.engine.key_for, parsed)
        except RequestError as refusal:
            return _reply(*_error(refusal.code, refusal.field, _said(refusal)))
        except engine_module.DataError:
            return _reply(*_error("internal"))
        flight = (key, parsed.budget_ms)
        task = self.flights.get(flight)
        if task is None:
            if self.pool is None:
                return _reply(*_error("internal"))
            job = {"request": parsed.to_document(), "engine_hash": self.engine.engine_hash}
            try:
                future = self.pool.submit(job, parsed.budget_ms / 1000)
            except Busy as busy:
                status, payload = _error("busy", retry_after=busy.retry_after)
                return _reply(status, payload, **{"Retry-After": str(busy.retry_after)})
            task = asyncio.ensure_future(self._finish(future, parsed))
            self.flights[flight] = task
            task.add_done_callback(lambda _done, which=flight: self.flights.pop(which, None))
        status, payload = await asyncio.shield(task)  # (a client that goes away does not stop the solve the others wait for)
        return _reply(status, payload, **({"Retry-After": str(self.settings.retry_after_s)} if status == 503 else {}))

    async def kit(self, request: Request, motes: bool) -> Response:
        """``POST /v1/kit/value`` and (``motes``) ``POST /v1/kit/motes``: one job for the request, whatever else is asked at the same time (see the module docstring)."""
        try:
            parsed = schema.parse_kit_body(await _read(request, schema.MAX_BODY_BYTES, self.settings.read_timeout_s), motes=motes)
            await asyncio.to_thread(self.engine.validate, parsed)
        except RequestError as refusal:
            return _reply(*_error(refusal.code, refusal.field, _said(refusal)))  # (the sentence of a bad kit is the kit's own, and the one of a tier above the top of the world says that top; no other message of a request is sent back)
        except engine_module.DataError:
            return _reply(*_error("internal"))
        if self.pool is None:
            return _reply(*_error("internal"))
        job = {"kind": "motes" if motes else "kit", "request": parsed.to_document(), "engine_hash": self.engine.engine_hash}
        try:
            future = self.pool.submit(job, KIT_BUDGET_S, max_wait_s=kit_wait_s(self.settings))
        except Busy as busy:
            status, payload = _error("busy", retry_after=busy.retry_after)
            return _reply(status, payload, **{"Retry-After": str(busy.retry_after)})
        try:
            await asyncio.wrap_future(future)
        except asyncio.CancelledError:
            task = asyncio.current_task()
            if task is not None and task.cancelling():  # (this request was cancelled, the client went away: nobody else waits for this job, so its worker is ended and its place freed)
                future.abort()
                raise
        except Exception:  # noqa: BLE001 - a job whose future holds an exception (a worker that died hard): what it came to is told below, as the internal refusal
            pass
        result = _result_of(future)
        try:
            if result.get("ok") is True:
                return _reply(200, schema.encode(result["answer"]))
            if result.get("code") == "deadline":  # (the worker did not answer by its budget and the time past it: it is ended)
                return _reply(*_error("timeout"))
            return _refused(result, self.settings.retry_after_s)
        except Exception as error:  # noqa: BLE001 - a request that cannot be answered is a 500 with no words of why; the kind of fault is all that is logged
            log.error("a request could not be answered: %s", type(error).__name__)
            return _reply(*_error("internal"))

    async def upgrade(self, request: Request) -> Response:
        """``POST /v1/upgrade``: the stream of an Upgrade request (see the module docstring)."""
        try:
            parsed = schema.parse_upgrade_body(await _read(request, schema.MAX_UPGRADE_BODY_BYTES, self.settings.read_timeout_s))
            await asyncio.to_thread(self.engine.validate, parsed)
        except RequestError as refusal:
            return _reply(*_error(refusal.code, refusal.field, _said(refusal)))
        except engine_module.DataError:
            return _reply(*_error("internal"))
        if self.pool is None:
            return _reply(*_error("internal"))
        loop = asyncio.get_running_loop()
        events: asyncio.Queue[tuple[str, Any]] = asyncio.Queue()
        job_request = {"kind": "upgrade", "request": parsed.to_document(), "engine_hash": self.engine.engine_hash}
        try:
            job = self.pool.submit(job_request, parsed.budget_ms / 1000, lambda part: _tell(loop, events, ("part", part)))
        except Busy as busy:
            status, payload = _error("busy", retry_after=busy.retry_after)
            return _reply(status, payload, **{"Retry-After": str(busy.retry_after)})
        job.add_done_callback(lambda _done: _tell(loop, events, ("end", None)))
        begun = time.perf_counter()
        try:
            kind, first = await events.get()
        except BaseException:  # (the client went away before the first part: nobody waits for the job)
            job.abort()
            raise
        if kind == "end":  # (the job ended before it made a part: a refusal, a fault, or a worker that did not answer by its deadline)
            result = _result_of(job)
            if result.get("ok") is False and result.get("code") == "deadline":
                return self._stream(job, events, None, parsed, begun)
            return _refused(result, self.settings.retry_after_s) if result.get("ok") is False else _reply(*_error("internal"))
        return self._stream(job, events, first, parsed, begun)

    def _stream(self, job: Any, events: asyncio.Queue[tuple[str, Any]], first: dict[str, Any] | None, parsed: UpgradeRequest, begun: float) -> StreamingResponse:
        def finish(steps: int, result: dict[str, Any]) -> dict[str, Any]:
            """The ``done`` of a stream whose job ended without one: a worker that did not answer by its deadline (the stream ends ``time``), or one that failed after some parts (``error``, naming nothing of how).
            ``steps`` is how many steps of a farm path the stream had: Equip now is no step of the path, and a set or the places of Every slot are not steps."""
            elapsed = int((time.perf_counter() - begun) * 1000)
            if result.get("code") == "deadline":
                return {"type": "done", "stopped": "time", "steps": steps, "elapsed_ms": elapsed}
            return {"type": "done", "stopped": "error", "steps": steps, "elapsed_ms": elapsed, "error": {"code": "internal", "message": schema.WORDS["internal"]}}

        seen = {"steps": 0, "done": False}  # (what the stream has had so far: the lines below, and what ends it when the server cancels it)

        async def lines() -> AsyncIterator[bytes]:
            ended = first is None  # (a job that ended with no part has had its end event read already)
            part = first
            while True:
                if part is not None:
                    seen["steps"] += part.get("type") == "step" and isinstance(part.get("index"), int) and part["index"] >= 1
                    seen["done"] = seen["done"] or part.get("type") == "done"
                    yield _line(part)
                if ended:
                    break
                kind, value = await events.get()
                if kind == "part":
                    part = value
                else:
                    ended = True
                    part = None
            if not seen["done"]:
                result = _result_of(job)
                yield _line(finish(seen["steps"], result))

        def closing() -> bytes:
            """The last of a stream that the server cuts: nothing when it has had its ``done``, else the ``done`` that says the service could not finish it."""
            return b"" if seen["done"] else _line(finish(seen["steps"], {"ok": False, "code": "internal"}))

        return _JobStream(lines(), job, closing, media_type="application/x-ndjson", headers=HEADERS)

    async def _finish(self, future: Any, parsed: BestKitRequest) -> tuple[int, bytes]:
        """What the worker made of the job, as the status and the bytes every request that waited for it is sent."""
        try:
            result = await asyncio.wrap_future(future)
            if result.get("ok") is True:
                return 200, schema.encode(result["answer"])
            code = result.get("code")
            if code == "deadline":  # (the worker did not answer by its budget and the time past it: it is ended, and the request has the answer of a kit not found in time)
                elapsed = int((parsed.budget_ms / 1000 + self.settings.hard_extra_s) * 1000)
                return 200, schema.encode(self.engine.timeout_answer(parsed, elapsed))
            return _refusal(result, self.settings.retry_after_s)
        except Exception as error:  # noqa: BLE001 - a request that cannot be answered is a 500 with no words of why; the kind of fault is all that is logged
            log.error("a request could not be answered: %s", type(error).__name__)
            return _error("internal")


def create_app(settings: ServiceSettings | None = None, *, pool: Any = None, engine: Engine | None = None) -> FastAPI:
    """The application. ``pool`` is the pool of workers (anything with ``submit(job, budget_s)`` that gives a future and raises :class:`~trioforge.service.pool.Busy` when full; None: a
    :class:`~trioforge.service.pool.WorkerPool` is started with the application and ended with it; a kit job is given with ``max_wait_s=``, its own longest wait for a worker), ``engine`` the engine of this process (None: one made from ``settings.engine``)."""
    settings = settings or ServiceSettings.from_env()
    service = _Service(settings, engine or Engine(settings.engine), pool)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        owned = service.pool is None
        if owned:
            held = await asyncio.to_thread(service.engine.held)  # (a held list that cannot be read stops the start here, before a worker is made; the workers are given the set)
            service.pool = WorkerPool(
                settings.workers, settings.queue, function=engine_module.run_job, initializer=engine_module.init_worker, init_args=(replace(settings.engine, held_keys=tuple(sorted(held))),),
                hard_extra_s=settings.hard_extra_s, retry_after_s=settings.retry_after_s, max_wait_s=settings.max_wait_s,
            )  # fmt: skip
        try:
            yield
        finally:
            if owned:
                pool = service.pool
                await asyncio.to_thread(pool.close)
                service.pool = None
                log.info("the pool of workers is closed (%d left)", len(pool.processes()))

    app = FastAPI(title="TrioForge kit service", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.service = service
    app.add_exception_handler(ClientDisconnect, _disconnected)
    if settings.cors_origins:  # (none by default: a page of the same origin needs nothing, and no other may read an answer)
        app.add_middleware(
            CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["POST"], allow_headers=["Content-Type"], expose_headers=["Retry-After"], allow_credentials=False, max_age=600,
        )
    if settings.proxy_key is not None:  # (outside CORS and everything else: no request is looked at, and no body is read, before its key is)
        app.add_middleware(_Gate, key=settings.proxy_key)
    app.add_middleware(_Quiet, retry_after_s=settings.retry_after_s)  # (the outermost: a request that the server cancels as it stops ends quietly)

    @app.get("/v1/meta")
    async def meta() -> Response:
        return await service.meta()

    @app.post("/v1/best-kit")
    async def best_kit(request: Request) -> Response:
        return await service.best_kit(request)

    @app.post("/v1/upgrade")
    async def upgrade(request: Request) -> Response:
        return await service.upgrade(request)

    @app.post("/v1/kit/value")
    async def kit_value(request: Request) -> Response:
        return await service.kit(request, motes=False)

    @app.post("/v1/kit/motes")
    async def kit_motes(request: Request) -> Response:
        return await service.kit(request, motes=True)

    return app
