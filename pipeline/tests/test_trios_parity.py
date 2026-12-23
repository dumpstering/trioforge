"""The sums of the browser (``static/ui/capabilities-core.js``) held to the sums of Python (``trioforge.capabilities``) for every one of the 560 trios of the real file: the rows of a trio (the best of
its three classes, the classes named), the filters it passes, and its swaps, with every trio having a page and with a made-up half of them having one. A table that the site writes is read by the
browser's own reader first, so the table and the reader are held together as well."""

from __future__ import annotations

import itertools
import json
import random
import shutil
import subprocess
from pathlib import Path

import pytest

from trioforge import capabilities as caps_module
from trioforge.capabilities import load, slug_of
from trioforge.classes import CLASS_CODES
from trioforge.site import data, trios

REPO = Path(__file__).resolve().parents[2]
HELPER = REPO / "tests-js" / "trios-parity.mjs"


def need_node():
    if shutil.which("node") is None or not (REPO / "node_modules").exists():
        pytest.skip("Node is needed (run `npm ci --ignore-scripts`)")


def expected(caps, slug, pages):
    codes = tuple(part.upper() for part in slug.split("-"))
    rows = [[row.capability.key, row.state, list(row.classes), [cell.value for cell in row.cells], [cell.only for cell in row.cells], row.limited] for row in caps.combine(codes)]
    passes = [flt.key for flt in caps_module.FILTERS if caps.trio_passes(flt, codes)]

    def written(found):
        return {out: [[swap.into, swap.slug, list(swap.gains), list(swap.losses), list(swap.maybe)] for swap in swaps] for out, swaps in found.items()}

    return {"rows": rows, "passes": passes, "swaps": written(caps.swaps(codes, None)), "swaps_live": written(caps.swaps(codes, pages))}


def test_the_browser_makes_the_same_sums_as_python_for_every_trio(tmp_path):
    need_node()
    caps = load()
    slugs = sorted(slug_of(trio) for trio in itertools.combinations(CLASS_CODES, 3))
    assert len(slugs) == 560
    pages = set(random.Random(20261214).sample(slugs, 280))
    rows = [trios.TrioRow(slug, slug, (None, None, None, None)) for slug in slugs]
    document = json.loads(trios.table_json(caps, rows, data.Credit("data-2026-12-13", "CC BY-SA 4.0", "attribution"), 11))
    document["filter_classes"] = [[code for code in CLASS_CODES if all(caps.class_passes(code, condition) for condition in flt.conditions)] for flt in caps_module.FILTERS]
    path = tmp_path / "parity.json"
    path.write_text(json.dumps({"document": document, "expected": {slug: expected(caps, slug, pages) for slug in slugs}, "live": sorted(pages)}), encoding="utf-8")
    done = subprocess.run(["node", str(HELPER), str(path)], capture_output=True, text=True, timeout=300, check=False, cwd=REPO)
    assert done.returncode == 0, done.stderr[-2000:]
    result = json.loads(done.stdout)
    assert result["checked"] == 560
    assert result["mismatches"] == [], result["mismatches"]
    assert result["count"] == 0
