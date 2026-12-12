"""A smoke check of the kit service: ask it the questions the page asks, and check that the answers have the shape and the values they must.

::

    python scripts/service-smoke.py BASE [--expect-release data-YYYY-MM-DD] [--results FOLDER] [--proxy-key-env NAME]

``BASE`` is the origin the routes ``/v1/...`` are under: ``http://127.0.0.1:8080`` for the service run by hand or in a container, the origin of the site for its own passing on of ``/v1/*``, or the address
that Cloud Run prints for a deployed service. The same command works against each of them, unchanged. A service that has a key between the proxy and itself (``TRIOFORGE_SERVICE_PROXY_KEY``) answers only the
calls that carry it: ``--proxy-key-env NAME`` names the environment variable that holds the key (the name, never the value), and every request is sent with its value in ``X-TrioForge-Proxy``. Standard library only.

It asks, in this order, ``GET /v1/meta``, a best kit with the default weights and one with a weight changed, an Upgrade stream (a farm path of two steps, read line by line until its ``done``), the value of a kit,
the order of motes, and three refusals (a body that is not JSON, a trio that does not exist, a release that is not the service's). For each answer it checks the status, the shape, ``proven`` where there is one,
the 22 places of a kit (the best kit with a weight changed must have another kit or another value than the default one, not only another store key; the value of a kit must name the setup the kit was solved with, which the
service reads from its hands: a value request has no setup to send; a farm path that ends ``no-gain`` with no step is a good end) and the data release (``--expect-release``, which the requests then carry as ``expect_release``; without it the release that ``/v1/meta`` names is the one every answer must name). With
``--results FOLDER`` (a folder of published results: the trio folders with their shards) it also compares the exact value of the best kit, with the buffs the shards have (own and group), with the published row of the
same view, to the two decimals the shards keep.

Every check has a deadline (``--timeout``, 120 seconds each): a request that is not answered by it, an answer that comes a little at a time, and a stream that never ends fail the check at that moment, whatever the
service sends. An answer is read to 4 MiB at most, and a stream to 1,000 lines and 1 MiB a line.

One line for each check, ``ok`` or ``FAIL`` and what it found, and a last line that counts. The exit status is 0 when every check passed and 1 when any did not (or the service could not be reached);
2 is for a command that is not understood. Nothing is sent but invented requests, and nothing of an answer is kept.
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import re
import socket
import ssl
import sys
import threading
import time
import urllib.parse
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path
from typing import Any

PLACES = 22
USER_AGENT = "trioforge-service-smoke"
EXACT = re.compile(r"-?[0-9]+/[0-9]+")
IDENT = re.compile(r"(?:w[1-9][0-9]{0,14}|r[a-z0-9][a-z0-9-]{0,99})@(?:0|[1-9]|1[01])")  # (the service's own ITEM_IDENT, which a test holds this to: +11 is the top tier of the live world)
RELEASE = re.compile(r"data-[0-9]{4}-[0-9]{2}-[0-9]{2}")
VERSION_FIELDS = ("data_release", "rules_version", "engine_hash", "highs")
#: how a stream of the farm path ends when nothing is wrong with it
GOOD_ENDS = ("limit", "no-gain")
#: a stream has to come in pieces: when it takes this long in all, its first line must have come well before its last
STREAM_TELLS_AFTER_S = 1.0
STREAM_EARLY_SHARE = 0.25
#: what a check will read before it fails, so that an answer that does not stop cannot fill the memory of this computer or keep a check for ever: the lines of a stream (the Upgrade of the check is four), the bytes of one line
#: of it, and the bytes of an answer that is one document (the largest the service makes is a few kilobytes)
MAX_STREAM_LINES = 1000
MAX_LINE_BYTES = 1 << 20
MAX_BODY_BYTES = 4 << 20
READ_BYTES = 65536


class Failed(Exception):
    """A check that did not pass: its message says what was found."""


class Late(Failed):
    """A check that was not over by its deadline."""


@dataclass
class Reply:
    status: int
    headers: dict[str, str]
    body: bytes
    seconds: float

    def json(self) -> Any:
        try:
            return json.loads(self.body)
        except ValueError:
            raise Failed(f"the body is not JSON (status {self.status}, {len(self.body)} bytes)") from None


class _Guard:
    """The end of a request that is not over when its deadline is: a timer that shuts the connection down at that moment, so that whatever is waiting on it (the connection, the headers, a line of a stream that does
    not come) is woken at once instead of waiting for a service that may never speak again or may speak a little at a time for ever. ``hit`` says it was the deadline that ended it."""

    def __init__(self, connection: http.client.HTTPConnection, seconds: float) -> None:
        self.connection = connection
        self.hit = False
        self.timer = threading.Timer(seconds, self._cut)
        self.timer.daemon = True
        self.timer.start()

    def _cut(self) -> None:
        self.hit = True
        try:
            if self.connection.sock is not None:
                self.connection.sock.shutdown(socket.SHUT_RDWR)
        except (OSError, ValueError):
            pass  # (it has been closed already, or was never open: the socket's own time-out, the same as the deadline, ends the wait)

    def cancel(self) -> None:
        self.timer.cancel()


@dataclass
class Target:
    """Where the service is: the origin of ``BASE``, and a path to put before ``/v1`` when ``BASE`` has one.

    ``timeout`` is the deadline of each check, in seconds: ``begin()`` starts it, and every request and every line of a stream of the check (a check may ask more than once) has to be over by it, or the check fails
    with the number of seconds it had. An answer is read to the byte, and a stream to the line, up to the caps at the top of this file."""

    scheme: str
    host: str
    port: int
    prefix: str
    timeout: float
    key: str | None = None  # (the key between the proxy and the service, for a service that has one: sent in ``X-TrioForge-Proxy``, never printed)
    until: float = 0.0  # (when the check that is running must be over: ``time.monotonic()``, set by ``begin()``)

    @classmethod
    def parse(cls, base: str, timeout: float, key: str | None = None) -> Target:
        parts = urllib.parse.urlsplit(base)
        if parts.scheme not in ("http", "https") or not parts.hostname or parts.query or parts.fragment or parts.username or parts.password:
            raise ValueError("BASE is an address such as http://127.0.0.1:8080 or https://trioforge.example, with no query")
        port = parts.port or (443 if parts.scheme == "https" else 80)
        return cls(parts.scheme, parts.hostname, port, parts.path.rstrip("/"), timeout, key)

    def begin(self) -> None:
        """Start the deadline of a check: it is over ``timeout`` seconds from now."""
        self.until = time.monotonic() + self.timeout

    def connect(self, seconds: float) -> http.client.HTTPConnection:
        if self.scheme == "https":
            return http.client.HTTPSConnection(self.host, self.port, timeout=seconds, context=ssl.create_default_context())
        return http.client.HTTPConnection(self.host, self.port, timeout=seconds)

    def late(self, what: str) -> Late:
        return Late(f"{what} did not finish within {self.timeout:g} s")

    def send(self, method: str, path: str, body: bytes | None) -> tuple[http.client.HTTPConnection, http.client.HTTPResponse, float, _Guard]:
        if self.until == 0.0:
            self.begin()  # (a request that is made outside a check has the deadline of one)
        left = self.until - time.monotonic()
        if left <= 0:
            raise self.late(f"{method} {path}: the check")
        headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
        if body is not None:
            headers["Content-Type"] = "application/json"
        if self.key is not None:
            headers["X-TrioForge-Proxy"] = self.key
        connection = self.connect(left)
        guard = _Guard(connection, left)
        began = time.perf_counter()
        try:
            connection.request(method, self.prefix + path, body=body, headers=headers)
            return connection, connection.getresponse(), began, guard
        except (OSError, ValueError, http.client.HTTPException) as error:
            connected = connection.sock is not None
            guard.cancel()
            connection.close()
            if connected and (guard.hit or isinstance(error, TimeoutError)):  # (a service that cannot be connected to is not there, however long that takes to be found out; one that was reached and went quiet is late)
                raise self.late(f"{method} {path}: the answer") from None
            raise Failed(f"{method} {path}: could not get an answer ({type(error).__name__})") from None

    def chunks(self, method: str, path: str, response: http.client.HTTPResponse, guard: _Guard) -> Iterator[bytes]:
        """The pieces of the body of an answer as they come, until it ends. The deadline ends it (a ``Failed``, whether the service is silent or sends a little at a time), and so does a body that ends before the
        length it said it had."""
        try:
            while True:
                piece = response.read1(READ_BYTES)
                if guard.hit or time.monotonic() >= self.until:
                    raise self.late(f"{method} {path}: the answer")
                if not piece:
                    break
                yield piece
        except (OSError, ValueError, http.client.HTTPException) as error:
            if guard.hit or isinstance(error, TimeoutError):
                raise self.late(f"{method} {path}: the answer") from None
            raise Failed(f"{method} {path}: the answer was cut off ({type(error).__name__})") from None
        if response.length:
            raise Failed(f"{method} {path}: the answer was cut off ({response.length} bytes short of its length)")

    def call(self, method: str, path: str, document: Any = None, *, raw: bytes | None = None) -> Reply:
        body = raw if raw is not None else (None if document is None else json.dumps(document, separators=(",", ":")).encode("ascii"))
        connection, response, began, guard = self.send(method, path, body)
        pieces: list[bytes] = []
        size = 0
        try:
            for piece in self.chunks(method, path, response, guard):
                size += len(piece)
                if size > MAX_BODY_BYTES:
                    raise Failed(f"{method} {path}: the answer is more than {MAX_BODY_BYTES} bytes")
                pieces.append(piece)
        finally:
            guard.cancel()
            connection.close()
        return Reply(response.status, {name.lower(): value for name, value in response.getheaders()}, b"".join(pieces), time.perf_counter() - began)

    def stream(self, path: str, document: Any) -> tuple[Reply, list[tuple[float, bytes]]]:
        """``POST``, and the lines of the answer as they come, each with the seconds since the request was sent. The reply has the status and the headers, and no body. A stream that has not ended by the deadline, one of
        more than ``MAX_STREAM_LINES`` lines and one with a line of more than ``MAX_LINE_BYTES`` bytes is a ``Failed``, so that a stream that never ends fails the check within its deadline."""
        connection, response, began, guard = self.send("POST", path, json.dumps(document, separators=(",", ":")).encode("ascii"))
        lines: list[tuple[float, bytes]] = []
        try:
            if response.status != 200:
                lines.append((time.perf_counter() - began, b"".join(self.chunks("POST", path, response, guard))[:MAX_BODY_BYTES]))
            else:
                pending = b""
                try:
                    for piece in self.chunks("POST", path, response, guard):
                        pending += piece
                        while (end := pending.find(b"\n")) >= 0:
                            lines.append((time.perf_counter() - began, pending[: end + 1]))
                            pending = pending[end + 1 :]
                            if len(lines) > MAX_STREAM_LINES:
                                raise Failed(f"POST {path}: the stream has more than {MAX_STREAM_LINES} lines")
                        if len(pending) > MAX_LINE_BYTES:
                            raise Failed(f"POST {path}: a line is longer than {MAX_LINE_BYTES} bytes")
                except Late:
                    raise self.late(f"POST {path}: the stream (after {len(lines)} lines)") from None
                if pending:
                    lines.append((time.perf_counter() - began, pending))
        finally:
            guard.cancel()
            connection.close()
        return Reply(response.status, {name.lower(): value for name, value in response.getheaders()}, b"", time.perf_counter() - began), lines


# ---- the shapes ---------------------------------------------------------------------------------------------------------------


def need(condition: bool, message: str) -> None:
    if not condition:
        raise Failed(message)


def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def check_versions(versions: Any, release: str, where: str) -> None:
    need(isinstance(versions, dict) and all(isinstance(versions.get(name), str) and versions[name] for name in VERSION_FIELDS), f"{where}: versions lacks one of {', '.join(VERSION_FIELDS)}")
    need(versions["data_release"] == release, f"{where}: the data release is {versions['data_release']}, not {release}")


def check_kit(kit: Any, where: str) -> list[str | None]:
    need(isinstance(kit, list) and len(kit) == PLACES, f"{where}: the kit has {len(kit) if isinstance(kit, list) else 'no'} places, not {PLACES}")
    need(all(place is None or (isinstance(place, str) and IDENT.fullmatch(place)) for place in kit), f"{where}: a place is neither empty nor an item as key@tier")
    need(any(place is not None for place in kit), f"{where}: the kit is empty")
    return kit


def exact_of(text: Any, where: str) -> Fraction:
    need(isinstance(text, str) and EXACT.fullmatch(text) is not None, f"{where}: F is not an exact p/q text")
    fraction = Fraction(text)
    return fraction


def refusal(reply: Reply, status: int, code: str, canary: str | None = None) -> str:
    need(reply.status == status, f"the status is {reply.status}, not {status}")
    need(reply.headers.get("content-type", "").split(";")[0].strip() == "application/json", "the refusal is not application/json")
    document = reply.json()
    error = document.get("error") if isinstance(document, dict) and set(document) == {"error"} else None
    need(isinstance(error, dict) and isinstance(error.get("code"), str) and isinstance(error.get("message"), str), "the body is not {error: {code, message}}")
    need(error["code"] == code, f"the code is {error['code']}, not {code}")
    need(canary is None or canary not in reply.body.decode("ascii", "replace"), "the refusal repeats what was sent")
    return error["code"]


# ---- the run ------------------------------------------------------------------------------------------------------------------


@dataclass
class Run:
    target: Target
    expect: str | None
    results: Path | None
    view: dict[str, Any]
    state: dict[str, Any] = field(default_factory=dict)

    @property
    def release(self) -> str:
        return self.expect or self.state["meta"]

    def need_state(self, *names: str) -> None:
        missing = [name for name in names if name not in self.state]
        if missing:
            raise Failed(f"not asked: it needs the answer of the check of {missing[0]}, which did not pass")

    def request(self, **more: Any) -> dict[str, Any]:
        """The best-kit request of the run's view (the trio, the race, the role, the setup, the tier, the evidence, the buffs), with ``more`` changed or added, and the release the service is expected to have."""
        document = {**self.view, **more}
        if self.expect:
            document["expect_release"] = self.expect
        return document

    # -- the checks --

    def meta(self) -> str:
        reply = self.target.call("GET", "/v1/meta")
        need(reply.status == 200, f"the status is {reply.status}, not 200")
        need(reply.headers.get("content-type", "").split(";")[0].strip() == "application/json", "the answer is not application/json")
        document = reply.json()
        need(isinstance(document, dict), "the answer is not an object")
        if self.view["level"] is None and isinstance(document.get("levels"), list) and len(document["levels"]) == 1:
            self.view["level"] = document["levels"][0]  # (the level the service answers at: it says so, and the checks ask for it; a level given on the command line is held to the list below)
        versions = document.get("versions")
        need(isinstance(versions, dict) and isinstance(versions.get("data_release"), str) and RELEASE.fullmatch(versions["data_release"]) is not None, "versions has no data release")
        release = self.expect or versions["data_release"]
        check_versions(versions, release, "meta")
        for name in ("trios", "levels", "races", "builds", "setups", "evidence", "buffs", "places"):
            need(isinstance(document.get(name), list) and document[name], f"meta has no list {name}")
        need(len(document["places"]) == PLACES, f"meta names {len(document['places'])} places, not {PLACES}")
        for name, wanted in (("trios", self.view["trio"]), ("races", self.view["race"]), ("builds", self.view["role"]), ("setups", self.view["setup"]), ("evidence", self.view["evidence"]), ("buffs", self.view["buffs"])):
            need(wanted in document[name], f"meta does not list {wanted} among its {name}")
        need(self.view["level"] in document["levels"], f"meta does not list the level {self.view['level']}")
        self.state["meta"] = versions["data_release"]
        return f"{versions['data_release']}, engine {versions['engine_hash'][:12]}, {len(document['trios'])} trios"

    def best(self, label: str, **more: Any) -> dict[str, Any]:
        self.need_state("meta")
        reply = self.target.call("POST", "/v1/best-kit", self.request(**more))
        need(reply.status == 200, f"the status is {reply.status}, not 200" + (f" ({reply.json().get('error', {}).get('code')})" if reply.status >= 400 and reply.body.startswith(b"{") else ""))
        answer = reply.json()
        need(isinstance(answer, dict), "the answer is not an object")
        check_versions(answer.get("versions"), self.release, label)
        need(answer.get("status") == "optimal", f"the status of the solve is {answer.get('status')}, not optimal")
        need(answer.get("proven") is True, "the answer is not proven")
        need(answer.get("source") in ("solved", "stored"), f"the source is {answer.get('source')!r}")
        kit = check_kit(answer.get("kit"), label)
        value, exact = answer.get("value"), exact_of(answer.get("F"), label)
        need(is_number(value) and abs(float(exact) - value) <= 1e-6 * max(1.0, abs(value)), "value is not the number of F")
        need(isinstance(answer.get("key"), str) and answer["key"].startswith("k1:"), "the answer has no store key")
        need(isinstance(answer.get("totals"), dict) and answer["totals"], "the answer has no totals")
        need(isinstance(answer.get("buffs"), list), "buffs is not a list")
        answer["_kit"], answer["_exact"], answer["_seconds"] = kit, exact, reply.seconds
        return answer

    def best_default(self) -> str:
        answer = self.best("best kit")
        self.state["best"] = answer
        return f"value {answer['value']:.2f}, {sum(place is not None for place in answer['_kit'])} of {PLACES} places, setup {answer['setup']} ({answer['_seconds']:.2f} s)"

    def best_weighted(self) -> str:
        self.need_state("best")
        answer = self.best("best kit with a weight changed", weights={"multipliers": {"AC": 2}})
        default = self.state["best"]
        need(answer["key"] != default["key"], "the store key is the one of the default weights")
        # (another key says only that the weight was in the request: a weight that must change the value of a kit, or the kit, has to have changed one of them)
        need(answer["_kit"] != default["_kit"] or answer["_exact"] != default["_exact"], "the weighted best kit is the same kit and value as the default weights' (only its store key differs)")
        return f"value {answer['value']:.2f} (AC x2; the default's is {default['value']:.2f}), {answer['_seconds']:.2f} s"

    def upgrade(self) -> str:
        self.need_state("best")
        kit = [place for place in self.state["best"]["_kit"] if place is not None]
        owned = [[f"{name.rpartition('@')[0]}@0", 1] for name in dict.fromkeys(kit)]
        scenario = {name: self.view[name] for name in ("race", "role", "buffs", "evidence", "setup")}
        document = {"mode": "farm-path", "trio": self.view["trio"], "level": self.view["level"], "scenario": scenario, "owned": owned, "tier_mode": {"mode": "ready4"}, "steps": 2, "budget_ms": 60000}
        if self.expect:
            document["expect_release"] = self.expect
        reply, lines = self.target.stream("/v1/upgrade", document)
        need(reply.status == 200, f"the status is {reply.status}, not 200" + (f" ({_code(lines)})" if lines else ""))
        need(reply.headers.get("content-type", "").split(";")[0].strip() == "application/x-ndjson", f"the content type is {reply.headers.get('content-type')!r}, not application/x-ndjson")
        need(lines, "the stream has no line")
        parts = []
        for at, (_, line) in enumerate(lines):
            need(line.endswith(b"\n"), f"line {at + 1} does not end with a newline")
            try:
                part = json.loads(line)
            except ValueError:
                raise Failed(f"line {at + 1} is not JSON") from None
            need(isinstance(part, dict) and isinstance(part.get("type"), str), f"line {at + 1} is not an object with a type")
            parts.append(part)
        need(parts[-1]["type"] == "done", f"the last line is a {parts[-1]['type']}, not done")
        need(sum(part["type"] == "done" for part in parts) == 1, "done comes more than once")
        first = parts[0]
        need(first["type"] == "step" and first.get("index") == 0, "the first line is not step 0 (Equip now)")
        check_versions(first.get("versions"), self.release, "step 0")
        steps = [part for part in parts[1:-1] if part["type"] == "step"]
        need(len(steps) == len(parts) - 2 and [part.get("index") for part in steps] == list(range(1, len(steps) + 1)), "the steps are not 1, 2, ... in order")
        done = parts[-1]
        need(done.get("stopped") in GOOD_ENDS, f"the stream stopped on {done.get('stopped')!r}, not one of {', '.join(GOOD_ENDS)}")
        need(done.get("steps") == len(steps), f"done says {done.get('steps')} steps, the stream had {len(steps)}")
        need(len(steps) >= 1 or done["stopped"] == "no-gain", "no step of the farm path was found")  # (a path that ends because no item adds anything has Equip now and no step)
        for part in [first, *steps]:
            need(part.get("proven") is True, f"step {part.get('index')} is not proven")
            check_kit(part.get("kit"), f"step {part['index']}")
            exact_of(part.get("F"), f"step {part['index']}")
        total, early = lines[-1][0], lines[0][0]
        told = ""
        if total >= STREAM_TELLS_AFTER_S and len(lines) >= 3:
            need(total - early >= STREAM_EARLY_SHARE * total, f"the lines came together: the first at {early:.2f} s, the last at {total:.2f} s, so the stream was held back")
            told = ", in pieces"
        return f"{len(lines)} lines to done ({done['stopped']}), first at {early:.2f} s, last at {total:.2f} s{told}"

    def kit_value(self) -> str:
        self.need_state("best")
        best = self.state["best"]
        document = {"want": "value", **{name: self.view[name] for name in ("trio", "level", "race", "role", "buffs", "evidence")}, "kit": best["_kit"]}
        if self.expect:
            document["expect_release"] = self.expect
        reply = self.target.call("POST", "/v1/kit/value", document)
        need(reply.status == 200, f"the status is {reply.status}, not 200")
        answer = reply.json()
        need(isinstance(answer, dict) and answer.get("want") == "value", "the answer is not the value of a kit")
        check_versions(answer.get("versions"), self.release, "kit value")
        # (the request of a value has no setup to send: the service reads it from the hands of the kit, so the answer says the one it read, which must be the one the kit was solved with)
        need(answer.get("setup") == best.get("setup"), f"the service valued the kit under the setup {answer.get('setup')!r}, not {best.get('setup')!r}, the one it was solved with")
        exact = exact_of(answer.get("F"), "kit value")
        need(is_number(answer.get("value")) and abs(float(exact) - answer["value"]) <= 1e-6 * max(1.0, abs(answer["value"])), "value is not the number of F")
        need(answer.get("left") == [], f"the service leaves out {len(answer.get('left') or [])} items of the best kit")
        need(isinstance(answer.get("buffs"), list) and isinstance(answer.get("exact"), bool), "buffs or exact is missing")
        if answer["exact"]:
            need(exact == best["_exact"], f"the value of the kit is {answer['F']}, the best kit's own is {best['F']}")
        return f"value {answer['value']:.2f}, {len(answer['buffs'])} buffs ({reply.seconds:.2f} s)"

    def motes(self) -> str:
        self.need_state("best")
        document = {**{name: self.view[name] for name in ("trio", "level", "race", "role", "buffs", "evidence")}, "kit": self.state["best"]["_kit"], "setup": self.state["best"]["setup"], "chosen": None, "motes": 10}
        if self.expect:
            document["expect_release"] = self.expect
        reply = self.target.call("POST", "/v1/kit/motes", document)
        need(reply.status == 200, f"the status is {reply.status}, not 200")
        answer = reply.json()
        need(isinstance(answer, dict) and answer.get("want") == "motes", "the answer is not an order of motes")
        check_versions(answer.get("versions"), self.release, "motes")
        need(isinstance(answer.get("steps"), list) and answer["steps"], "the order has no step")
        need(answer.get("ending") in ("top", "motes", "no-gain"), f"the order ends with {answer.get('ending')!r}")
        need(isinstance(answer.get("spent"), int) and 0 < answer["spent"] <= 10, f"the order spends {answer.get('spent')} motes of 10")
        exact_of(answer.get("start"), "motes start")
        for step in answer["steps"]:
            need(isinstance(step, dict) and isinstance(step.get("place"), str) and isinstance(step.get("key"), str), "a step of the order has no place or key")
            exact_of(step.get("F"), "a step of the order")
        return f"{len(answer['steps'])} steps, {answer['spent']} motes, ends {answer['ending']} ({reply.seconds:.2f} s)"

    def refuses_bad_json(self) -> str:
        canary = "smoke-canary-4417"
        reply = self.target.call("POST", "/v1/best-kit", raw=b'{"trio": "' + canary.encode() + b'", ')
        return f"{reply.status} {refusal(reply, 400, 'bad-json', canary)}"

    def refuses_unknown_trio(self) -> str:
        reply = self.target.call("POST", "/v1/best-kit", self.request(trio="zzz-zzz-zzz"))
        return f"{reply.status} {refusal(reply, 404, 'unknown-trio')}"

    def refuses_other_release(self) -> str:
        self.need_state("meta")
        document = {**self.view, "expect_release": "data-1999-01-01"}
        reply = self.target.call("POST", "/v1/best-kit", document)
        return f"{reply.status} {refusal(reply, 409, 'release-changed')}"

    def published(self, label: str, buffs: str) -> str:
        """The best kit of the run's view, with ``buffs``, against the row of the shard of ``--results`` for the same view."""
        self.need_state("meta")
        assert self.results is not None
        shard_path = self.results / self.view["trio"] / f"{self.view['evidence']}-{buffs}.json"
        try:
            shard = json.loads(shard_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise Failed(f"cannot read {self.view['trio']}/{self.view['evidence']}-{buffs}.json under the results") from None
        need(isinstance(shard, dict) and shard.get("data_release") == self.release, f"the shard is of {shard.get('data_release') if isinstance(shard, dict) else None}, the service's release is {self.release}")
        wanted = (self.view["race"], self.view["role"], self.view["tier"], self.view["setup"])
        rows = [row for row in shard.get("scenarios", []) if tuple(row[:4]) == wanted]
        need(len(rows) == 1, f"the shard has {len(rows)} rows for {', '.join(map(str, wanted))}, not one")
        published = rows[0][5]
        answer = self.state["best"] if buffs == self.view["buffs"] else self.best(label, buffs=buffs)
        found = round(float(answer["_exact"]), 2)
        need(found == published, f"the service's {answer['F']} is {found:.2f}, the published row says {published:.2f}")
        return f"{found:.2f} is the published {published:.2f} ({', '.join(map(str, wanted))}, {buffs} buffs)"


def _code(lines: list[tuple[float, bytes]]) -> str:
    try:
        return str(json.loads(lines[0][1])["error"]["code"])
    except (ValueError, KeyError, TypeError):
        return "no error object"


def checks(run: Run) -> list[tuple[str, Callable[[], str]]]:
    found: list[tuple[str, Callable[[], str]]] = [
        ("meta", run.meta),
        ("best kit", run.best_default),
        ("best kit with a weight", run.best_weighted),
        ("upgrade stream", run.upgrade),
        ("kit value", run.kit_value),
        ("mote order", run.motes),
        ("refusal, not JSON", run.refuses_bad_json),
        ("refusal, unknown trio", run.refuses_unknown_trio),
        ("refusal, other release", run.refuses_other_release),
    ]
    if run.results is not None:
        found.append((f"published row ({run.view['buffs']} buffs)", lambda: run.published("best kit for the published row", run.view["buffs"])))
        other = "group" if run.view["buffs"] == "own" else "own"
        found.append((f"published row ({other} buffs)", lambda: run.published("best kit for the published row", other)))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="A smoke check of the kit service.")
    parser.add_argument("base", metavar="BASE", help="the origin the routes /v1/... are under, such as http://127.0.0.1:8080")
    parser.add_argument("--expect-release", metavar="DATA-YYYY-MM-DD", help="the data release the service must have (the requests carry it); by default the release /v1/meta names")
    parser.add_argument("--results", type=Path, metavar="FOLDER", help="a folder of published results: compare the exact values of the best kits with its rows")
    parser.add_argument("--timeout", type=float, default=120.0, metavar="SECONDS", help="the deadline of each check, in seconds (120): every request and every line of a stream of the check has to be over by it, or the check fails")
    parser.add_argument("--proxy-key-env", metavar="NAME", help="the NAME of the environment variable that holds the key between the proxy and the service (its value goes in X-TrioForge-Proxy; it is never printed)")
    view = parser.add_argument_group("the view that is asked (the default is a row the shards of the milestone trio have)")
    view.add_argument("--trio", default="pal-mnk-ber")
    view.add_argument("--level", type=int, default=None, help="the character level (default: the level /v1/meta names, when it names one)")
    view.add_argument("--race", default="OGR")
    view.add_argument("--role", default="tank")
    view.add_argument("--setup", default="dw")
    view.add_argument("--tier", type=int, default=4)
    view.add_argument("--evidence", default="wiki")
    view.add_argument("--buffs", default="own")
    options = parser.parse_args(argv)
    if options.expect_release is not None and RELEASE.fullmatch(options.expect_release) is None:
        parser.error("--expect-release is a data release such as data-2026-11-24")
    if options.results is not None and not options.results.is_dir():
        parser.error("--results is a folder")
    if options.timeout <= 0:
        parser.error("--timeout is a number of seconds above 0")
    key = None
    if options.proxy_key_env is not None:
        key = os.environ.get(options.proxy_key_env, "")
        if not key or not key.isascii() or not key.isprintable() or len(key) > 200:
            parser.error(f"${options.proxy_key_env} is not set to a key (printable ASCII, up to 200 characters)")
    try:
        target = Target.parse(options.base, options.timeout, key)
    except ValueError as error:
        parser.error(str(error))
    names = ("trio", "level", "race", "role", "setup", "tier", "evidence", "buffs")
    run = Run(target, options.expect_release, options.results, {name: getattr(options, name) for name in names})
    began = time.perf_counter()
    failed = 0
    listed = checks(run)
    for name, check in listed:
        target.begin()  # (the deadline of this check starts now)
        try:
            detail = check()
            print(f"ok    {name}: {detail}", flush=True)
        except Failed as error:
            failed += 1
            print(f"FAIL  {name}: {error}", flush=True)
        except Exception as error:  # noqa: BLE001 - a check that breaks is a failed check, with the kind of fault
            failed += 1
            print(f"FAIL  {name}: the check itself broke ({type(error).__name__}: {error})", flush=True)
    seconds = time.perf_counter() - began
    print(f"smoke: {len(listed) - failed} of {len(listed)} checks passed in {seconds:.1f} s", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
