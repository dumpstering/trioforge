"""The invented catalog of the site fixture (``engine_fixture.catalog``) as a file, and the inputs of a trio read from it: what the tests of the views and of the kit service solve on.

Every name and number in the catalog is invented. The tables, the rules and the client's spells are the frozen level-50 world's (``fixtures/frozen-level-50``, which the fixtures made from this catalog belong to); the catalog is written as the exporter's own fixture hashes it (sorted keys,
compact), so that the fingerprint of its inputs is the one ``engine_fixture.py`` makes.
"""

from __future__ import annotations

import json
from pathlib import Path

from engine_fixture import catalog

__all__ = ["inputs", "write"]


def write(directory: Path, family: bool = False) -> Path:
    """The invented catalog as ``catalog.json`` in ``directory``; the path."""
    path = Path(directory) / "catalog.json"
    path.write_bytes(json.dumps(catalog(family), sort_keys=True, separators=(",", ":")).encode("utf-8"))
    return path


def inputs(trio, path: Path, **more):
    """``(Config, Meta)`` of ``trio`` read from the catalog file ``path`` (the plain solve: no tie stage), with the rules and tables of the frozen world unless a ``tables_root`` is given."""
    import frozen

    from trioforge.precompute import grid

    more.setdefault("tables_root", frozen.ROOT)
    return grid.load_inputs(trio, catalog_path=path, canonical=False, **more)


if __name__ == "__main__":  # (the preview of a remote build: python pipeline/tests/invented_catalog.py FOLDER writes FOLDER/catalog.json and prints its path)
    import sys

    print(write(Path(sys.argv[1])))
