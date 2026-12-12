"""``scripts/service-smoke.py``: the check of a running kit service.

It runs here against a real service (the application over a pool of worker processes, on the invented catalog of the site fixture, served by uvicorn in a thread of this process), and against a proxy that
passes every call on to that service and spoils one thing in the answer: a status, a version, the number of places of a kit, a refusal that repeats what was sent, a stream that is held back until it is
over, a published row that does not agree. Each spoiled answer has to be a ``FAIL`` line of its own and an exit status of 1, and the checks that need what failed say so and fail too.
"""

from __future__ import annotations

import http.client
import http.server
import importlib.util
import json
import socket
import sys
import threading
import time
from pathlib import Path

import frozen
import pytest

pytest.importorskip("fastapi", reason="the HTTP layer needs the packages of requirements-service.txt")
pytest.importorskip("uvicorn", reason="the service is served by uvicorn")

import uvicorn  # noqa: E402
from invented_catalog import write  # noqa: E402

from trioforge.service.app import ServiceSettings, create_app  # noqa: E402
from trioforge.service.engine import Settings  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
SOLVED = REPO / "fixtures" / "site" / "results-solved"
RELEASE = json.loads((SOLVED / "pal-mnk-ber" / "wiki-own.json").read_text(encoding="utf-8"))["data_release"]


def load():
    spec = importlib.util.spec_from_file_location("service_smoke", REPO / "scripts" / "service-smoke.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["service_smoke"] = module
    spec.loader.exec_module(module)
    return module


smoke = load()


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    """The service as it is run: the application, a pool of one worker process, uvicorn on a free port of this machine. Its origin."""
    catalog = write(tmp_path_factory.mktemp("smoke-catalog"))
    port = free_port()
    settings = ServiceSettings(engine=Settings(catalog_path=str(catalog), tables_root=str(frozen.ROOT), max_trios=2), workers=1, queue=4)
    server = uvicorn.Server(uvicorn.Config(create_app(settings), host="127.0.0.1", port=port, log_level="error", lifespan="on"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    until = time.time() + 60
    while not server.started and time.time() < until:
        time.sleep(0.05)
    assert server.started, "the service did not start"
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(30)


def run(capsys, *args: str) -> tuple[int, list[str]]:
    code = smoke.main(list(args))
    return code, capsys.readouterr().out.splitlines()


def names_of(lines: list[str], status: str = "ok") -> list[str]:
    """The names of the check lines that start with ``status`` (the last line, which counts, is not one)."""
    return [line[len(status) :].strip().partition(":")[0] for line in lines[:-1] if line.startswith(status + " ")]


# ---- the service as it is -----------------------------------------------------------------------------------------------------


def test_the_smoke_takes_the_item_idents_that_the_service_takes():
    """The smoke's item pattern is the service's own (``schema.ITEM_IDENT``), so that an answer that names an item at the top tier of the live world, +11, is not a failed check."""
    from trioforge.service import schema

    smoke = load()
    assert smoke.IDENT.pattern == schema.ITEM_IDENT.pattern
    for ident in ("w1@0", "w80301@10", "w80301@11", "rbow-1@11"):
        assert smoke.IDENT.fullmatch(ident), ident
    for ident in ("w1@12", "w1@111", "w1@-1", "w1@", "w1"):
        assert not smoke.IDENT.fullmatch(ident), ident


def test_every_check_passes_against_the_service(service, capsys):
    code, lines = run(capsys, service)
    assert code == 0, lines
    assert names_of(lines) == [
        "meta", "best kit", "best kit with a weight", "upgrade stream", "kit value", "mote order", "refusal, not JSON", "refusal, unknown trio", "refusal, other release",
    ], lines  # fmt: skip
    assert lines[-1].startswith("smoke: 9 of 9 checks passed in ")
    assert RELEASE in lines[0]


def test_it_expects_the_release_it_is_told_and_sends_it_with_every_request(service, capsys):
    code, lines = run(capsys, service, "--expect-release", RELEASE)
    assert code == 0, lines
    code, lines = run(capsys, service, "--expect-release", "data-1999-01-01")
    assert code == 1
    assert lines[0].startswith("FAIL  meta: ") and "data-1999-01-01" in lines[0]
    assert names_of(lines) == ["refusal, not JSON"] and len(names_of(lines, "FAIL")) == 8, lines  # (the other refusals send the release too, and the service puts that first)
    assert lines[-1].startswith("smoke: ") and " of 9 checks passed" in lines[-1] and not lines[-1].startswith("smoke: 9 of 9")


def test_the_best_kits_are_compared_with_the_published_rows_of_a_folder_of_results(service, capsys):
    code, lines = run(capsys, service, "--results", str(SOLVED))
    assert code == 0, lines
    published = [line for line in lines if "published row" in line]
    assert len(published) == 2 and all(line.startswith("ok ") for line in published), lines
    assert "is the published" in published[0] and "own buffs" in published[0] and "group buffs" in published[1]
    assert lines[-1].startswith("smoke: 11 of 11 checks passed")


def test_a_published_row_with_another_value_fails_the_comparison(service, capsys, tmp_path):
    folder = tmp_path / "results" / "pal-mnk-ber"
    folder.mkdir(parents=True)
    for name in ("wiki-own.json", "wiki-group.json"):
        shard = json.loads((SOLVED / "pal-mnk-ber" / name).read_text(encoding="utf-8"))
        for row in shard["scenarios"]:
            if row[:4] == ["OGR", "tank", 4, "dw"]:
                row[5] += 0.01
        (folder / name).write_text(json.dumps(shard), encoding="utf-8")
    code, lines = run(capsys, service, "--results", str(tmp_path / "results"))
    assert code == 1
    assert names_of(lines, "FAIL") == ["published row (own buffs)", "published row (group buffs)"], lines
    assert "the published row says" in lines[-3]


def test_a_results_folder_of_another_release_fails_and_a_missing_row_fails(service, capsys, tmp_path):
    folder = tmp_path / "results" / "pal-mnk-ber"
    folder.mkdir(parents=True)
    shard = json.loads((SOLVED / "pal-mnk-ber" / "wiki-own.json").read_text(encoding="utf-8"))
    (folder / "wiki-group.json").write_text(json.dumps({**shard, "data_release": "data-2000-01-01"}), encoding="utf-8")
    code, lines = run(capsys, service, "--results", str(tmp_path / "results"))
    assert code == 1
    failed = [line for line in lines if line.startswith("FAIL")]
    assert len(failed) == 2 and "cannot read" in failed[0] and "data-2000-01-01" in failed[1], failed


def test_another_view_can_be_asked_and_a_trio_the_service_does_not_list_fails_the_first_check(service, capsys):
    code, lines = run(capsys, service, "--race", "HUM", "--role", "tank", "--setup", "1h-shield", "--tier", "0")
    assert code == 0, lines
    code, lines = run(capsys, service, "--trio", "zzz-zzz-zzz")
    assert code == 1 and lines[0] == "FAIL  meta: meta does not list zzz-zzz-zzz among its trios"


def test_a_service_that_is_not_there_is_a_failed_check_for_each_and_exit_1(capsys):
    code, lines = run(capsys, f"http://127.0.0.1:{free_port()}", "--timeout", "2")
    assert code == 1
    assert all(line.startswith("FAIL") for line in lines[:-1]) and len(lines) == 10 and "could not get an answer" in lines[0]
    assert lines[-1].startswith("smoke: 0 of 9 checks passed")


@pytest.mark.parametrize("arguments", [[], ["ftp://example.com"], ["http://"], ["http://127.0.0.1:8080?x=1"], ["http://user:pass@127.0.0.1:8080"], ["http://127.0.0.1:8080", "--expect-release", "2026-11-24"], ["http://127.0.0.1:8080", "--timeout", "0"], ["http://127.0.0.1:8080", "--results", "nowhere-at-all"]])
def test_a_command_that_is_not_understood_exits_2(arguments, capsys):
    with pytest.raises(SystemExit) as stopped:
        smoke.main(arguments)
    assert stopped.value.code == 2
    assert capsys.readouterr().out == ""


def test_a_path_before_v1_is_kept_for_a_service_that_sits_under_one():
    target = smoke.Target.parse("https://example.org/service/", 5)
    assert (target.scheme, target.host, target.port, target.prefix) == ("https", "example.org", 443, "/service")
    assert smoke.Target.parse("http://127.0.0.1:8080", 5).prefix == ""


# ---- a service that answers wrong --------------------------------------------------------------------------------------------------

CACHE: dict[tuple[str, str, bytes], tuple[int, dict[str, str], list[bytes]]] = {}


class Spoiler:
    """A proxy to the real service that spoils answers: ``mutate(method, path, request, status, headers, lines) -> (status, headers, lines)`` for each answer (the lines of a body, a stream's as they were sent), and
    ``plan`` for the stream of the Upgrade (a list of ``(seconds to wait before it, number of lines)``: the lines come in those groups)."""

    def __init__(self, upstream: str, mutate=None, plan=None):
        self.upstream, self.mutate, self.plan = upstream, mutate, plan
        spoiler = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"  # (the answer ends when the connection closes: the lines of a stream can be sent when we please)

            def log_message(self, *_):  # noqa: D102
                pass

            def handle_any(self):
                length = int(self.headers.get("Content-Length") or 0)
                request = self.rfile.read(length) if length else b""
                status, headers, lines = spoiler.fetch(self.command, self.path, request)
                if spoiler.mutate is not None:
                    status, headers, lines = spoiler.mutate(self.command, self.path, request, status, dict(headers), list(lines))
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.end_headers()
                groups = spoiler.plan if (spoiler.plan and self.path.endswith("/upgrade") and status == 200) else [(0.0, len(lines))]
                at = 0
                for wait, count in groups:
                    time.sleep(wait)
                    self.wfile.write(b"".join(lines[at : at + count]))
                    self.wfile.flush()
                    at += count
                self.wfile.write(b"".join(lines[at:]))

            do_GET = do_POST = handle_any

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def fetch(self, method, path, request):
        key = (method, path, request)
        if key not in CACHE:
            host, _, port = self.upstream.removeprefix("http://").partition(":")
            connection = http.client.HTTPConnection(host, int(port), timeout=120)
            connection.request(method, path, body=request or None, headers={"Content-Type": "application/json"})
            answer = connection.getresponse()
            lines = []
            while line := answer.readline():
                lines.append(line)
            CACHE[key] = (answer.status, {name: value for name, value in answer.getheaders() if name.lower() in ("content-type", "cache-control", "retry-after")}, lines)
            connection.close()
        status, headers, lines = CACHE[key]
        return status, headers, list(lines)

    def __enter__(self):
        self.thread.start()
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def __exit__(self, *_):
        self.server.shutdown()
        self.server.server_close()


def spoiled(service, capsys, mutate=None, plan=None, *args):
    with Spoiler(service, mutate, plan) as origin:
        return run(capsys, origin, *args)


def only_failed(lines: list[str]) -> list[str]:
    return [line.split(":")[0].removeprefix("FAIL  ") for line in lines if line.startswith("FAIL")]


def test_the_proxy_that_spoils_nothing_passes_every_check(service, capsys):
    code, lines = spoiled(service, capsys)
    assert code == 0, lines


def body_of(lines: list[bytes]) -> dict:
    return json.loads(b"".join(lines))


def encode(document: dict) -> list[bytes]:
    return [json.dumps(document, separators=(",", ":")).encode()]


def on(route: str, change, method="POST", *, refusals=False):
    """A mutation that changes the answers of one route with ``change(status, headers, lines) -> (status, headers, lines)``: the answers that are not refusals, unless ``refusals`` says all."""

    def mutate(request_method, path, request, status, headers, lines):
        if request_method == method and path.endswith(route) and (status == 200 or refusals):
            return change(status, headers, lines)
        return status, headers, lines

    return mutate


def test_a_best_kit_that_is_refused_fails_it_and_every_check_that_needs_it(service, capsys):
    code, lines = spoiled(service, capsys, on("/best-kit", lambda status, headers, lines: (503, headers, encode({"error": {"code": "busy", "message": "x"}})), refusals=True))
    assert code == 1
    failed = only_failed(lines)
    assert failed[:5] == ["best kit", "best kit with a weight", "upgrade stream", "kit value", "mote order"]
    assert lines[1] == "FAIL  best kit: the status is 503, not 200 (busy)"
    assert "meta" not in failed


def test_a_kit_of_21_places_is_not_a_kit(service, capsys):
    def change(status, headers, lines):
        document = body_of(lines)
        if "kit" in document and document["kit"]:
            document["kit"] = document["kit"][:21]
        return status, headers, encode(document)

    code, lines = spoiled(service, capsys, on("/best-kit", change))
    assert code == 1 and "the kit has 21 places, not 22" in lines[1]


def test_an_answer_that_names_another_release_fails(service, capsys):
    def change(status, headers, lines):
        document = body_of(lines)
        document["versions"]["data_release"] = "data-2001-02-03"
        return status, headers, encode(document)

    code, lines = spoiled(service, capsys, on("/best-kit", change))
    assert code == 1 and "the data release is data-2001-02-03" in lines[1]


def test_an_answer_that_is_not_proven_fails(service, capsys):
    def change(status, headers, lines):
        document = body_of(lines)
        document["proven"], document["status"] = False, "time_limit"
        return status, headers, encode(document)

    code, lines = spoiled(service, capsys, on("/best-kit", change))
    assert code == 1 and lines[1].startswith("FAIL  best kit: ") and "optimal" in lines[1]


def test_a_value_that_is_not_the_number_of_its_exact_value_fails(service, capsys):
    def change(status, headers, lines):
        document = body_of(lines)
        document["value"] = document["value"] + 1
        return status, headers, encode(document)

    code, lines = spoiled(service, capsys, on("/best-kit", change))
    assert code == 1 and "value is not the number of F" in lines[1]


def test_a_value_of_the_kit_that_is_not_the_value_of_the_best_kit_fails(service, capsys):
    def change(status, headers, lines):
        document = body_of(lines)
        document["F"] = "1/3"
        document["value"] = 1 / 3
        return status, headers, encode(document)

    code, lines = spoiled(service, capsys, on("/kit/value", change))
    assert code == 1 and only_failed(lines) == ["kit value"] and "the best kit's own is" in " ".join(lines)


def test_a_refusal_that_repeats_what_was_sent_fails(service, capsys):
    def mutate(method, path, request, status, headers, lines):
        if b"smoke-canary" in request:
            return status, headers, encode({"error": {"code": "bad-json", "message": request.decode()[:60]}})
        return status, headers, lines

    code, lines = spoiled(service, capsys, mutate)
    assert code == 1 and only_failed(lines) == ["refusal, not JSON"] and "repeats what was sent" in " ".join(lines)


@pytest.mark.parametrize(("name", "status", "code"), [("refusal, unknown trio", 400, "unknown-trio"), ("refusal, other release", 404, "release-changed"), ("refusal, not JSON", 400, "bad-request")])
def test_a_refusal_with_the_wrong_status_or_code_fails(service, capsys, name, status, code):
    def mutate(method, path, request, found, headers, lines):
        wrong = {"refusal, unknown trio": b"zzz-zzz-zzz" in request, "refusal, other release": b"data-1999-01-01" in request, "refusal, not JSON": b"smoke-canary" in request}[name]
        return (status, headers, encode({"error": {"code": code, "message": "x"}})) if wrong else (found, headers, lines)

    exit_code, lines = spoiled(service, capsys, mutate)
    assert exit_code == 1 and only_failed(lines) == [name]


def test_a_stream_that_is_held_back_until_it_is_over_fails_and_one_that_comes_in_pieces_passes(service, capsys):
    held = [(1.6, 0)]  # (the whole stream after a pause and in one piece)
    code, lines = spoiled(service, capsys, None, held)
    assert code == 1 and only_failed(lines) == ["upgrade stream"] and "held back" in " ".join(lines)
    pieces = [(0.0, 1), (1.4, 1)]
    code, lines = spoiled(service, capsys, None, pieces)
    assert code == 0, lines
    assert "in pieces" in [line for line in lines if "upgrade stream" in line][0]


def test_a_stream_that_has_no_done_or_ends_on_an_error_fails(service, capsys):
    def cut(status, headers, lines):
        return status, headers, lines[:-1]

    code, lines = spoiled(service, capsys, on("/upgrade", cut))
    assert code == 1 and only_failed(lines) == ["upgrade stream"] and "the last line is a step, not done" in " ".join(lines)

    def errored(status, headers, lines):
        last = json.loads(lines[-1])
        last["stopped"] = "error"
        return status, headers, [*lines[:-1], json.dumps(last).encode() + b"\n"]

    code, lines = spoiled(service, capsys, on("/upgrade", errored))
    assert code == 1 and only_failed(lines) == ["upgrade stream"] and "stopped on 'error'" in " ".join(lines)


def test_a_stream_of_the_wrong_content_type_fails(service, capsys):
    code, lines = spoiled(service, capsys, on("/upgrade", lambda status, headers, lines: (status, {**headers, "Content-Type": "application/json"}, lines)))
    assert code == 1 and only_failed(lines) == ["upgrade stream"] and "application/x-ndjson" in " ".join(lines)


def test_a_meta_that_lacks_what_the_checks_name_fails(service, capsys):
    def change(status, headers, lines):
        document = body_of(lines)
        document["places"] = document["places"][:21]
        return status, headers, encode(document)

    code, lines = spoiled(service, capsys, on("/meta", change, "GET"))
    assert code == 1 and "meta names 21 places, not 22" in lines[0]
    assert only_failed(lines) == ["meta", "best kit", "best kit with a weight", "upgrade stream", "kit value", "mote order", "refusal, other release"]


def test_a_mote_order_with_no_step_fails(service, capsys):
    def change(status, headers, lines):
        document = body_of(lines)
        document["steps"] = []
        return status, headers, encode(document)

    code, lines = spoiled(service, capsys, on("/kit/motes", change))
    assert code == 1 and only_failed(lines) == ["mote order"]


# ---- a service that has a key between the proxy and itself --------------------------------------------------------------------------


def test_the_key_a_variable_holds_goes_in_the_header_of_every_request_and_is_never_printed(capsys, monkeypatch):
    seen: list[str | None] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def _answer(self):
            seen.append(self.headers.get("X-TrioForge-Proxy"))
            body = b'{"error": {"code": "forbidden", "message": "x"}}'
            self.send_response(403)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_POST = _answer

        def log_message(self, *args):  # noqa: D102
            pass

    port = free_port()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        monkeypatch.setenv("SMOKE_TEST_KEY", "a-key-of-the-test-0123")
        code, lines = run(capsys, f"http://127.0.0.1:{port}", "--proxy-key-env", "SMOKE_TEST_KEY", "--timeout", "5")
    finally:
        server.shutdown()
        thread.join(5)
    assert code == 1 and seen and set(seen) == {"a-key-of-the-test-0123"}
    assert "a-key-of-the-test-0123" not in "\n".join(lines) + capsys.readouterr().err


def test_without_the_option_no_key_is_sent_and_a_variable_that_holds_none_is_a_command_not_understood(capsys, monkeypatch):
    assert smoke.Target.parse("http://127.0.0.1:8080", 5).key is None
    monkeypatch.delenv("SMOKE_TEST_KEY", raising=False)
    for value in (None, "", "has\nnewline", "ünï"):
        if value is not None:
            monkeypatch.setenv("SMOKE_TEST_KEY", value)
        with pytest.raises(SystemExit) as stopped:
            smoke.main(["http://127.0.0.1:8080", "--proxy-key-env", "SMOKE_TEST_KEY"])
        assert stopped.value.code == 2
    assert "SMOKE_TEST_KEY is not set to a key" in capsys.readouterr().err


# ---- every check has a deadline, and a stream has a cap on its lines ----------------------------------------------------------------------


class Slow:
    """A server of its own that answers ``GET`` and ``POST`` as ``handle(handler)`` says (HTTP/1.0: the answer ends when the connection closes), and notes when the client went away."""

    def __init__(self, handle):
        self.gone = threading.Event()
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.0"

            def log_message(self, *_):  # noqa: D102
                pass

            def handle_any(self):
                length = int(self.headers.get("Content-Length") or 0)
                if length:
                    self.rfile.read(length)
                try:
                    handle(self)
                except OSError:
                    outer.gone.set()

            do_GET = do_POST = handle_any

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def __exit__(self, *_):
        self.server.shutdown()
        self.server.server_close()


def endless_stream(handler, every=0.1, line=b'{"type":"step","index":1}\n', count=2000):
    handler.send_response(200)
    handler.send_header("Content-Type", "application/x-ndjson")
    handler.end_headers()
    for _ in range(count):
        handler.wfile.write(line)
        handler.wfile.flush()
        time.sleep(every)


def prepared_run(origin: str, seconds: float):
    """A run against ``origin`` with the answers of the checks that come before the Upgrade already there (the best kit has one place), and a deadline of ``seconds`` for each check."""
    target = smoke.Target.parse(origin, seconds)
    view = {"trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4, "evidence": "wiki", "buffs": "own"}
    run_ = smoke.Run(target, None, None, view)
    run_.state = {"meta": RELEASE, "best": {"_kit": ["w1@4"] + [None] * 21, "_exact": 1, "F": "1/1"}}
    return run_


def test_a_stream_that_never_ends_fails_the_check_within_its_deadline_though_its_lines_keep_coming():
    with Slow(endless_stream) as origin:
        run_ = prepared_run(origin, 1.5)
        run_.target.begin()
        began = time.perf_counter()
        with pytest.raises(smoke.Failed) as caught:
            run_.upgrade()
        took = time.perf_counter() - began
    assert took < 6, f"the check took {took:.1f} s: a deadline of 1.5 s did not end a stream that sends a line every tenth of a second"
    assert "1.5 s" in str(caught.value) and "stream" in str(caught.value)


def test_a_stream_of_more_lines_than_a_check_can_want_fails_at_the_cap_and_not_after_the_last_of_them():
    def flood(handler):
        handler.send_response(200)
        handler.send_header("Content-Type", "application/x-ndjson")
        handler.end_headers()
        for _ in range(100_000):
            handler.wfile.write(b'{"type":"step","index":1}\n')

    with Slow(flood) as origin:
        run_ = prepared_run(origin, 30)
        run_.target.begin()
        with pytest.raises(smoke.Failed) as caught:
            run_.upgrade()
    assert f"more than {smoke.MAX_STREAM_LINES} lines" in str(caught.value)


def test_a_line_with_no_end_fails_at_its_cap():
    def long_line(handler):
        handler.send_response(200)
        handler.send_header("Content-Type", "application/x-ndjson")
        handler.end_headers()
        for _ in range(64):
            handler.wfile.write(b"x" * 65536)

    with Slow(long_line) as origin:
        run_ = prepared_run(origin, 30)
        run_.target.begin()
        with pytest.raises(smoke.Failed) as caught:
            run_.upgrade()
    assert "line is longer than" in str(caught.value)


def test_an_answer_that_is_dripped_fails_at_the_deadline_and_one_that_is_too_long_fails_at_the_cap():
    def drip(handler):
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", "1000")
        handler.end_headers()
        for _ in range(100):
            handler.wfile.write(b" ")
            handler.wfile.flush()
            time.sleep(0.1)

    with Slow(drip) as origin:
        target = smoke.Target.parse(origin, 1.0)
        target.begin()
        began = time.perf_counter()
        with pytest.raises(smoke.Failed) as caught:
            target.call("GET", "/v1/meta")
        assert time.perf_counter() - began < 5 and "1 s" in str(caught.value)

    def long_body(handler):
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.end_headers()
        for _ in range(100):
            handler.wfile.write(b" " * 65536)

    with Slow(long_body) as origin:
        target = smoke.Target.parse(origin, 30)
        target.begin()
        with pytest.raises(smoke.Failed) as caught:
            target.call("GET", "/v1/meta")
        assert f"more than {smoke.MAX_BODY_BYTES} bytes" in str(caught.value)


def test_a_check_that_does_not_end_is_a_failed_line_and_the_next_check_still_runs(service, capsys):
    held = [(0.1, 1)] * 300  # (a line every tenth of a second for thirty seconds, then the rest)

    def endless(status, headers, lines):
        return status, headers, [lines[0]] + [lines[1]] * 300

    code, lines = spoiled(service, capsys, on("/upgrade", endless), held, "--timeout", "6")
    assert code == 1 and only_failed(lines) == ["upgrade stream"]
    assert "did not finish within 6 s" in [line for line in lines if line.startswith("FAIL")][0]
    assert "kit value" in names_of(lines) and "mote order" in names_of(lines), "the checks after it were asked"


def test_the_deadline_is_a_deadline_of_each_check_and_a_slow_check_that_ends_in_time_passes(service, capsys):
    code, lines = spoiled(service, capsys, None, None, "--timeout", "60")
    assert code == 0, lines


# ---- what the weighted kit, the value of a kit and a stream with no step must be --------------------------------------------------------------


def test_a_weighted_best_kit_with_the_default_kit_and_value_fails_though_its_key_is_not_the_default_s(service, capsys):
    seen: dict[str, dict] = {}

    def same_as_default(method, path, request, status, headers, lines):
        if method != "POST" or not path.endswith("/best-kit") or status != 200:
            return status, headers, lines
        document = body_of(lines)
        if b'"weights"' not in request:
            seen["default"] = document
            return status, headers, lines
        for name in ("kit", "value", "F", "totals", "buffs"):
            document[name] = seen["default"][name]  # (only its key is another one)
        return status, headers, encode(document)

    code, lines = spoiled(service, capsys, same_as_default)
    assert code == 1 and only_failed(lines) == ["best kit with a weight"]
    assert "the same kit and value as the default weights" in [line for line in lines if line.startswith("FAIL")][0]


@pytest.mark.parametrize("same", ["value", "kit"])
def test_a_weighted_best_kit_that_differs_from_the_default_one_in_its_value_or_in_its_kit_passes(service, capsys, same):
    seen: dict[str, dict] = {}

    def one_of_the_two_is_the_default_s(method, path, request, status, headers, lines):
        if method != "POST" or not path.endswith("/best-kit") or status != 200:
            return status, headers, lines
        document = body_of(lines)
        if b'"weights"' not in request:
            seen["default"] = document
            return status, headers, lines
        if same == "value":  # (the value is the default's, and the kit is another: a place is left empty)
            document["value"], document["F"] = seen["default"]["value"], seen["default"]["F"]
            document["kit"] = [None if at == next(i for i, place in enumerate(document["kit"]) if place is not None) else place for at, place in enumerate(document["kit"])]
        else:  # (the kit is the default's, and the value is the weighted solve's own)
            document["kit"] = seen["default"]["kit"]
        return status, headers, encode(document)

    code, lines = spoiled(service, capsys, one_of_the_two_is_the_default_s)
    assert "best kit with a weight" not in only_failed(lines), lines


def test_a_value_of_the_kit_that_names_another_setup_than_the_one_the_kit_was_solved_with_fails(service, capsys):
    def change(status, headers, lines):
        document = body_of(lines)
        document["setup"] = "2h" if document["setup"] != "2h" else "dw"
        return status, headers, encode(document)

    code, lines = spoiled(service, capsys, on("/kit/value", change))
    assert code == 1 and only_failed(lines) == ["kit value"]
    assert "the setup" in [line for line in lines if line.startswith("FAIL")][0]


def test_the_value_request_has_no_setup_to_send_since_the_service_reads_it_from_the_kit_and_the_order_of_motes_sends_the_one_the_kit_was_solved_with(service, capsys):
    sent: dict[str, dict] = {}

    def watch(method, path, request, status, headers, lines):
        if method == "POST" and status != 400:  # (the refusal of a body that is not JSON has nothing to read)
            sent[path] = json.loads(request) if request else {}
        return status, headers, lines

    code, lines = spoiled(service, capsys, watch)
    assert code == 0, lines
    assert "setup" not in sent["/v1/kit/value"], "the service refuses a field that its value request does not have: it reads the setup from the hands of the kit"
    best = [part for part in sent.values() if part.get("want") is None and "mode" not in part and "motes" not in part and "kit" not in part]
    assert sent["/v1/kit/motes"]["setup"] == best[0]["setup"], "the order of motes is asked for the setup the best kit was solved with"


def test_a_stream_that_ends_no_gain_with_no_step_is_a_stream_that_passes(service, capsys):
    def nothing_to_gain(status, headers, lines):
        done = {"type": "done", "stopped": "no-gain", "steps": 0, "elapsed_ms": 5}
        return status, headers, [lines[0], json.dumps(done, separators=(",", ":")).encode() + b"\n"]

    code, lines = spoiled(service, capsys, on("/upgrade", nothing_to_gain))
    assert code == 0, lines
    assert "2 lines to done (no-gain)" in [line for line in lines if "upgrade stream" in line][0]


def test_a_stream_that_ends_at_its_limit_with_no_step_still_fails(service, capsys):
    def limit_without_steps(status, headers, lines):
        done = {"type": "done", "stopped": "limit", "steps": 0, "elapsed_ms": 5}
        return status, headers, [lines[0], json.dumps(done, separators=(",", ":")).encode() + b"\n"]

    code, lines = spoiled(service, capsys, on("/upgrade", limit_without_steps))
    assert code == 1 and only_failed(lines) == ["upgrade stream"] and "no step of the farm path" in " ".join(lines)
