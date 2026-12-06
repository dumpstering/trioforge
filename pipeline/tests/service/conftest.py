"""What the tests of the best-kit service share: the invented catalog of the site fixture as a file, and an engine over it (one for the session: a trio is read once)."""

from __future__ import annotations

import frozen
import pytest
from invented_catalog import write

from trioforge.service.engine import Engine, Settings


@pytest.fixture(scope="session")
def catalog_path(tmp_path_factory):
    return write(tmp_path_factory.mktemp("service-catalog"))


@pytest.fixture(scope="session")
def settings(catalog_path):
    return Settings(catalog_path=str(catalog_path), tables_root=str(frozen.ROOT), max_trios=3)  # (the service of the fixture world: level 50, the frozen rules)


@pytest.fixture(scope="session")
def engine(settings):
    return Engine(settings)
