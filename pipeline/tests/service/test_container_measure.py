"""``scripts/container-measure.py``: the measure of the kit service's container asks the service for its level, and refuses one that has not exactly one.

The script runs a container of an image and measures it at the one level the service answers for (``GET /v1/meta``, ``levels``). A service whose list holds no level, or more than one, has no one level to measure at, so the
script says so and stops, as ``scripts/service-smoke.py`` does, and does not take the first of the list. Docker is replaced here by a stand-in that answers the few commands the script makes.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]


def load():
    spec = importlib.util.spec_from_file_location("container_measure", REPO / "scripts" / "container-measure.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["container_measure"] = module
    spec.loader.exec_module(module)
    return module


measure = load()


class Stop(Exception):
    """The first request that is not the read of the description: the script got past the check of the levels."""


def run_with(monkeypatch, capsys, levels, every_call=None):
    """Run ``main`` over a stand-in for Docker and for the service, whose description lists ``levels``: ``(exit status, what it printed, the level the view was left with, the calls made to the service, the docker commands
    it ran)``. A list given as ``every_call`` is filled with every call of Docker whole, the command and its arguments, in order."""
    stopped, calls = [], []

    def docker(*args, **kwargs):
        stopped.append(args[0])
        if every_call is not None:
            every_call.append(args)
        out = {"image": "1000000", "run": "id", "port": "127.0.0.1:49152", "rm": "", "logs": ""}.get(args[0], "")
        return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")

    def call(port, method, path, document=None, timeout=0):
        calls.append((method, path))
        if (method, path) == ("GET", "/v1/meta"):
            return 200, json.dumps({"versions": {"data_release": "data-2026-10-14", "engine_hash": "0" * 64}, "levels": levels, "races": ["OGR"]}).encode()
        raise Stop

    monkeypatch.setattr(measure, "docker", docker)
    monkeypatch.setattr(measure, "call", call)
    monkeypatch.setitem(measure.VIEW, "level", None)
    try:
        status = measure.main(["image:test"])
    except Stop:
        status = "went on"
    shown = capsys.readouterr().out
    return status, shown, measure.VIEW["level"], calls, stopped


@pytest.mark.parametrize("levels", [[], [50, 55], [55, 55], [55, 60, 70]], ids=["none", "two", "the same twice", "three"])
def test_a_service_that_does_not_list_exactly_one_level_is_refused_before_anything_is_asked_at_a_level(monkeypatch, capsys, levels):
    status, shown, level, calls, _ = run_with(monkeypatch, capsys, levels)
    assert status == 1
    assert "FAIL" in shown and "level" in shown
    assert calls == [("GET", "/v1/meta")]  # (no best kit was asked, at any level: it would have been the first of the list)
    assert level is None


@pytest.mark.parametrize("levels", [[], [50, 55], [55]], ids=["none", "two", "one"])
def test_the_container_is_removed_after_it_was_started_whatever_the_levels_are_and_nothing_touches_it_after(monkeypatch, capsys, levels):
    """The ``rm`` comes after the ``run`` and names the container the ``run`` made, and it is the last call of Docker that names it: nothing is asked of a container that is gone, and none is left behind."""
    docker_calls = []
    run_with(monkeypatch, capsys, levels, every_call=docker_calls)
    started = next(index for index, args in enumerate(docker_calls) if args[0] == "run")
    name = docker_calls[started][docker_calls[started].index("--name") + 1]
    touching = [(index, args) for index, args in enumerate(docker_calls) if name in args]
    assert touching[0][0] == started  # (the first call that names the container is the one that made it)
    removed, args = touching[-1]
    assert args[0] == "rm" and removed > started, docker_calls
    assert [args[0] for _, args in touching].count("rm") == 1  # (once, and last)


@pytest.mark.parametrize("levels", [None, "55", 55, [None], ["55"], [True]], ids=["missing", "a text", "a number", "a list of null", "a list of a text", "a list of a boolean"])
def test_a_list_of_levels_that_is_not_a_list_of_one_whole_number_is_refused_as_well(monkeypatch, capsys, levels):
    status, shown, level, calls, _ = run_with(monkeypatch, capsys, levels)
    assert status == 1 and "FAIL" in shown and calls == [("GET", "/v1/meta")] and level is None


def test_a_service_with_one_level_is_measured_at_it(monkeypatch, capsys):
    status, _, level, calls, _ = run_with(monkeypatch, capsys, [55])
    assert status == "went on" and level == 55
    assert calls[:2] == [("GET", "/v1/meta"), ("POST", "/v1/best-kit")]
