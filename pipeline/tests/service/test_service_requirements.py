"""The HTTP service has dependencies of its own, pinned apart from the pipeline's (``requirements-service.txt``): the pipeline and its tests install and run without them."""

from __future__ import annotations

import importlib.metadata
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
PINNED = {"fastapi", "uvicorn", "httpx", "pydantic", "starlette"}
PIN = re.compile(r"^([A-Za-z0-9_.-]+)==([0-9][0-9A-Za-z.]*)$")


def pins():
    found = {}
    for line in (REPO / "requirements-service.txt").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            matched = PIN.match(line.strip())
            assert matched, f"not an exact pin: {line!r}"
            found[matched.group(1).lower()] = matched.group(2)
    return found


def test_the_service_pins_are_the_five_packages_each_at_one_exact_version():
    assert set(pins()) == PINNED


@pytest.mark.parametrize("name", sorted(PINNED))
def test_a_package_that_is_installed_is_the_pinned_version(name):
    try:
        installed = importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        pytest.skip(f"{name} is not installed here: the pipeline does not need it")
    assert installed == pins()[name]


def test_the_pipeline_requirements_do_not_name_the_service_packages():
    """The pipeline's own pins (and so ``requirements.lock``, which CI installs with hashes) stay what the tests need."""
    own = {line.split("==")[0].lower() for line in (REPO / "requirements.txt").read_text(encoding="utf-8").splitlines() if "==" in line}
    assert not own & PINNED
