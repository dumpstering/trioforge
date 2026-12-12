"""The frozen world of the tests of the held list (``fixtures/held-zones/``, see ``held_helpers.py``): each file is what it says it is, and the ladder over the frozen items under the frozen rules gives the evidence the items carry.

The tests of the mechanism read these files and no live one: a catalog, a quest table, an alias table or hand lists made again on the day of a release must not move them. So a frozen file is never edited: each is pinned
here by the SHA-256 of its text (line ends as LF), and the hand lists, the alias table and the quest table are the very bytes that the provenance of the catalog of 2026-12-09 records for them.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from held_helpers import (
    ALIASES_AT_THE_BASE,
    CATALOG_AT_THE_BASE,
    HAND_AT_THE_BASE,
    HELD_AT_THE_BASE,
    PATCHED_TABLE,
    QUESTS_AT_THE_BASE,
    catalog,  # noqa: F401 (the fixtures)
    classified,
    flagged_of,
    held,  # noqa: F401
    ladder,  # noqa: F401
    table,  # noqa: F401
)

from trioforge.data import evidence as ev
from trioforge.data.jsonio import load_strict

#: the SHA-256 of each frozen file, its line ends as LF. The hand lists, the alias table and the quest table have the hashes that the provenance of the catalog of 2026-12-09 records
PINNED = {
    HELD_AT_THE_BASE: "7ff92bf20af9eff0f999740d96860a749c5d99b6e50d8575492231760502d2ed",
    HAND_AT_THE_BASE: "0448b2f876f92db09f3176dd1cdd17e5b845c91d2c1a58c063ee203051e2ea1d",
    ALIASES_AT_THE_BASE: "57499386ffc92cfb34f7f18b75f0930ef9353c18d5b86791f621da2651c2f1f8",
    QUESTS_AT_THE_BASE: "8761e3163123eddb08899609d2c3f52b6c11e18a961bf505dd11abd588750ac2",
    CATALOG_AT_THE_BASE: "a775b47b782af8089f2da3a8a7ad429130b491782dc988daa41618439fdc77f1",
}


def lf_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


@pytest.mark.parametrize("path", list(PINNED), ids=lambda path: path.name)
def test_a_frozen_file_is_the_file_that_was_frozen(path):
    assert lf_sha256(path) == PINNED[path], f"{path.name} was edited: a frozen file is never changed (it is the world the tests of the mechanism are about)"


def test_the_frozen_catalog_holds_every_item_once_in_key_order_with_the_fields_the_tests_read(catalog):  # noqa: F811
    keys = [item["key"] for item in catalog]
    assert len(catalog) == 11_467 and len(set(keys)) == len(keys)
    fields = {"classes", "deity", "era_tags", "evidence", "flags", "item_type", "key", "name", "parse_warnings", "races", "recommended_level", "required_level", "slots", "sources", "weapon", "wiki"}
    assert all(fields <= set(item) <= fields | {"origin"} for item in catalog)
    assert all(item["evidence"]["level"] in ("strict", "wiki", "disputed", "hidden") and item["evidence"]["reasons"] is not None for item in catalog)
    by_level = {level: sum(1 for item in catalog if item["evidence"]["level"] == level) for level in ("strict", "wiki", "disputed", "hidden")}
    assert by_level == {"strict": 0, "wiki": 5335, "disputed": 297, "hidden": 5835}  # (the counts of the catalog of 2026-12-09)


def test_the_ladder_over_the_frozen_items_under_the_frozen_rules_gives_the_evidence_the_items_carry(catalog, ladder, held):  # noqa: F811
    """With the frozen client table of the patch (the 27 zones flagged), the frozen held list, hand lists, alias table and quest table: the evidence of every item. The frozen items are the catalog as the ladder made it,
    so this is the proof that the fields kept are all the ladder reads."""
    given = classified(catalog, ladder, flagged=flagged_of(PATCHED_TABLE), hand=ev.HandLists.from_data(ladder["hand"], "the frozen hand lists"), held=held)
    assert [item["key"] for item in catalog if given[item["key"]] != item["evidence"]] == []
