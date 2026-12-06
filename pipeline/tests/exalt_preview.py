"""Give a copy of the fixture results the two files of the effects layer, for the preview of the section Effects to exalt (``scripts/preview.mjs`` with ``TRIOFORGE_PREVIEW_EXALT=1``).

    python pipeline/tests/exalt_preview.py COPY

``COPY`` is a copy of ``fixtures/site/results`` (the run made before the layer, which has none of its files). The files are made as ``python -m trioforge.effects.fixtures --site COPY --root fixtures/frozen-level-50`` makes them (by the writer production has, :func:`trioforge.effects.fixtures.write_site_fixture`), from the
spell text and the judgment of the frozen level-50 world (``frozen.py``) instead of the checkout's, so that the preview of the fixture stays what it was when the checkout's rules move to another level. A folder
inside the checkout's ``fixtures/`` (the fixture results, the solved results, the frozen root, any other) is refused: the committed fixtures are never written to.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def plain(text: str) -> str:
    r"""A Windows path in the extended-length spelling as the usual one: ``\\?\C:\...`` as ``C:\...`` and ``\\?\UNC\server\share\...`` as ``\\server\share\...``; any other text, and every text off Windows, as it is.
    A path resolved from that spelling keeps the prefix, so it would not be found inside the checkout's ``fixtures/``."""
    if os.name != "nt":
        return text
    if text[:8].upper() == "\\\\?\\UNC\\":
        return "\\\\" + text[8:]
    if text.startswith("\\\\?\\"):
        return text[4:]
    return text


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: python pipeline/tests/exalt_preview.py COPY", file=sys.stderr)
        return 2
    target = Path(argv[0])
    fixtures = Path(plain(str((REPO / "fixtures").resolve())))
    resolved = Path(plain(str(Path(plain(argv[0])).resolve())))
    if resolved == fixtures or fixtures in resolved.parents:
        print("the committed fixtures are never written to (fixtures/site/results is the run made before the effects layer and has none of its files): give a copy of the results in a folder outside fixtures/", file=sys.stderr)
        return 2
    sys.path[:0] = [str(HERE), str(REPO / "pipeline")]
    import frozen
    from trioforge.effects import fixtures

    for name, (raw, packed) in sorted(fixtures.write_site_fixture(target, frozen.ROOT).items()):
        print(f"wrote {target / name} ({raw:,} bytes, {packed:,} gzipped)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
