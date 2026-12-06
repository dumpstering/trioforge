"""What the kit service answers to the requests the page's remote client sends: ``fixtures/site/remote-answers.json``.

``fixtures/site/remote-requests.json`` (written by ``node tests-js/remote-requests.mjs``) holds, for each case of ``tests-js/remote-cases.mjs``, the exact JSON the remote client sends. This script gives each of those
bodies to ``trioforge.service.engine`` (the function the service's worker runs, with no HTTP and no pool) over the invented catalog of the site fixture (the cases of the ``site`` world) or of the kit reference (the ``kit``
world), and writes what comes back: a document for ``/best-kit``, ``/kit/value`` and ``/kit/motes``, the list of parts of the stream for ``/upgrade``, and ``{"status", "error"}`` for a request the service refuses, as
the HTTP layer would answer it. ``tests-js/remote-results.test.mjs`` feeds those answers to the remote client and holds what the page reads to what the browser's engine gives for the same case.

What changes with any edit of the service's code or with the clock is left out: ``elapsed_ms`` is 0, ``engine_hash`` is all zeros and the store ``key`` is ``k1:`` and zeros (the client reads none of them).

Make the file again (the cases are fixed, so the same bytes come out)::

    PYTHONPATH=pipeline python pipeline/tests/remote_fixture.py

``test_remote_fixture.py`` makes it again and fails when the committed file differs.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

import frozen

REPO = Path(__file__).resolve().parents[2]
REQUESTS = REPO / "fixtures" / "site" / "remote-requests.json"
ANSWERS = REPO / "fixtures" / "site" / "remote-answers.json"
ZEROS = "0" * 64


def normalized(value: Any) -> Any:
    """``value`` with the timings, the engine hash and the store key of the service left out (see the module docstring)."""
    if isinstance(value, dict):
        return {
            name: 0 if name == "elapsed_ms" else ZEROS if name == "engine_hash" else f"k1:{ZEROS}" if name == "key" and str(item).startswith("k1:") else normalized(item)
            for name, item in value.items()
        }
    if isinstance(value, list):
        return [normalized(item) for item in value]
    return value


def answer_of(engine: Any, path: str, body: dict[str, Any]) -> Any:
    """The answer of the engine to a request: what the HTTP layer sends for it (a refusal is ``{"status", "error"}``)."""
    from trioforge.service import schema
    from trioforge.service.schema import RequestError

    try:
        if path == "/best-kit":
            return engine.best_kit(body)
        if path == "/upgrade":
            return list(engine.upgrade(body))
        if path == "/kit/value":
            return engine.kit(body)
        if path == "/kit/motes":
            return engine.motes(body)
    except RequestError as refusal:
        error = {"code": refusal.code, "message": refusal.message}
        if refusal.field is not None:
            error["field"] = refusal.field
        return {"status": schema.STATUS[refusal.code], "error": error}
    raise ValueError(f"no such path: {path}")


def make(root: Path = frozen.ROOT) -> dict[str, Any]:
    """The answers for every request of ``remote-requests.json``, by the name of the case. The service reads the rules and the client tables of ``root`` (the frozen level-50 world, which the committed file was made in)."""
    import kit_world
    from invented_catalog import write

    from trioforge.service.engine import Engine, Settings

    requests = json.loads(REQUESTS.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as scratch:
        folders = [Path(scratch) / "site", Path(scratch) / "kit"]  # (each catalog is a file of its own: both are called catalog.json)
        for folder in folders:
            folder.mkdir()
        site = Engine(Settings(catalog_path=str(write(folders[0])), tables_root=str(root), max_trios=8))
        kit = Engine(Settings(catalog_path=str(kit_world.KitWorld(folders[1]).path), tables_root=str(root), max_trios=8))
        engines = {"site": site, "kit": kit}
        cases = {}
        for case in requests["cases"]:
            cases[case["name"]] = [normalized(answer_of(engines[case["world"]], send["path"], json.loads(send["body"]))) for send in case["sends"]]
    return {"release": requests["release"], "cases": cases}


def render(document: dict[str, Any]) -> str:
    return json.dumps(document, indent=1, ensure_ascii=True) + "\n"


if __name__ == "__main__":
    import argparse

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    parser = argparse.ArgumentParser(description="Write the answers of the kit service that the remote client is held to.")
    parser.add_argument("--root", type=Path, default=frozen.ROOT, help="the folder with rules/ and derived/client/ (default: fixtures/frozen-level-50)")
    parser.add_argument("--out", type=Path, default=ANSWERS, help="the file to write (default: the committed one)")
    args = parser.parse_args()
    made = make(args.root)
    args.out.write_text(render(made), encoding="utf-8", newline="\n")
    print(f"wrote {len(made['cases'])} cases to {args.out}")
