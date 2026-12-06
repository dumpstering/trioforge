"""The answers that the remote client is held to are what the service answers now, and every request the client sends is one the service reads.

``fixtures/site/remote-requests.json`` is what the page's remote client sends (``node tests-js/remote-requests.mjs`` writes it, and ``tests-js/remote-requests.test.mjs`` holds the client to it); ``remote_fixture.py`` gives
those bodies to ``trioforge.service.engine`` and writes ``fixtures/site/remote-answers.json``. This test makes the answers again and fails when the committed file differs (after a change to the model, the service or the rules,
write it again with ``PYTHONPATH=pipeline python pipeline/tests/remote_fixture.py``), and parses every body of the requests with the service's own readers, so that a request the client sends that the service would refuse
for its shape is found here and not in a browser.
"""

from __future__ import annotations

import json

import pytest
import remote_fixture

from trioforge.service import schema

REQUESTS = json.loads(remote_fixture.REQUESTS.read_text(encoding="utf-8"))


def sends() -> list[tuple[str, str, dict]]:
    return [(case["name"], send["path"], json.loads(send["body"])) for case in REQUESTS["cases"] for send in case["sends"]]


def test_the_committed_answers_are_what_the_service_answers_now() -> None:
    made = remote_fixture.render(remote_fixture.make())
    assert remote_fixture.ANSWERS.read_text(encoding="utf-8") == made, "the answers are stale: PYTHONPATH=pipeline python pipeline/tests/remote_fixture.py"


def test_there_is_an_answer_for_every_request_and_none_without_one() -> None:
    answers = json.loads(remote_fixture.ANSWERS.read_text(encoding="utf-8"))
    assert list(answers["cases"]) == [case["name"] for case in REQUESTS["cases"]]
    for case in REQUESTS["cases"]:
        assert len(answers["cases"][case["name"]]) == len(case["sends"]), case["name"]
    assert answers["release"] == REQUESTS["release"]


@pytest.mark.parametrize(("name", "path", "body"), sends(), ids=lambda value: value if isinstance(value, str) else "")
def test_the_service_reads_every_request_the_client_sends(name: str, path: str, body: dict) -> None:
    if path == "/best-kit":
        assert schema.parse_request(body).expect_release == REQUESTS["release"]
    elif path == "/upgrade":
        assert schema.parse_upgrade_request(body).expect_release == REQUESTS["release"]
    elif path == "/kit/value":
        assert schema.parse_kit_request(body).want in schema.KIT_WANTS
    elif path == "/kit/motes":
        assert schema.parse_kit_request(body, motes=True).want == "motes"
    else:
        pytest.fail(f"{name}: a path the service does not have: {path}")


def test_the_requests_cover_every_endpoint_that_takes_a_body() -> None:
    assert {path for _name, path, _body in sends()} == {"/best-kit", "/upgrade", "/kit/value", "/kit/motes"}


def _timings_and_hashes(value: object) -> list[object]:
    """Every value of a field the service fills from the clock or from its own code, wherever it is in an answer."""
    found: list[object] = []
    if isinstance(value, dict):
        for name, item in value.items():
            if name in ("elapsed_ms", "engine_hash") or (name == "key" and str(item).startswith("k1:")):  # (the key of an item is no store key)
                found.append(item)
            else:
                found.extend(_timings_and_hashes(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_timings_and_hashes(item))
    return found


def test_no_answer_holds_what_changes_with_the_code_or_the_clock() -> None:
    answers = json.loads(remote_fixture.ANSWERS.read_text(encoding="utf-8"))
    found = _timings_and_hashes(answers["cases"])
    assert found  # (the answers have them)
    assert set(found) <= {0, remote_fixture.ZEROS, f"k1:{remote_fixture.ZEROS}"}
