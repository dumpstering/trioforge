"""The marker of the Bow setup is taken when the trio offers the bow: Python asks it for a race, the browser for a trio, and the two agree because a bundle cannot be built where they would not.

``kitvalue.js`` (``offersBow``) reads the bundle: some role of the trio has ``ranged`` among its setups at the evidence level. The bundle has one list of setups for each role and evidence level, not one for each race:
:func:`trioforge.export.browser.bundle` refuses a trio whose setups for a role depend on the race (``_setups_by_evidence``: "the weapon setups of the role ... depend on the race"). Python's :meth:`Context.offers_bow`
asks the pool of the evidence level for the race of the profile. So for every race of a bundle the two answers are the same, as long as that guard holds: these tests say so for every race of the seven trios of the
reference, and that the guard is there (relax it, and they fail).
"""

from __future__ import annotations

import json
from pathlib import Path

import frozen
import kit_reference_fixture as K
import pytest
from kit_world import KitWorld

from trioforge.export import browser


@pytest.fixture(scope="module")
def reference(tmp_path_factory):
    directory = tmp_path_factory.mktemp("offers-bow")
    made = K.worlds(directory)
    return made["plain"]["bundles"], KitWorld(directory)


def browser_offers_bow(bundle, evidence):
    """``offersBow`` of ``engine/kitvalue.js`` on the bundle: some role has the Bow setup at the evidence level."""
    return any("ranged" in row["setups_by_evidence"][evidence] for row in bundle["roles"].values())


def test_for_every_race_of_the_reference_trios_python_and_the_browser_agree_on_whether_the_bow_is_offered(reference):
    bundles, world = reference
    seen = set()
    for slug in K.TRIOS:
        bundle = json.loads(Path(bundles[slug]).read_text(encoding="utf-8"))
        ctx = world.context(slug)
        races = [row["code"] for row in bundle["races"]]
        assert len(races) == 16
        for evidence in bundle["evidence_levels"]:
            wanted = browser_offers_bow(bundle, evidence)
            seen.add(wanted)
            assert {race: ctx.offers_bow(race, evidence) for race in races} == dict.fromkeys(races, wanted), (slug, evidence)
    assert seen == {True, False}, "some trio offers the bow and some does not"


def test_a_trio_whose_setups_depend_on_the_race_has_no_bundle_so_the_two_cannot_disagree(tmp_path):
    """Only the Ogre can wear the one bow of the catalog: the setups of the roles of a trio that can shoot depend on the race, and the exporter refuses to make a bundle of it."""
    document = K.catalog()
    for item in document["items"]:
        if item["key"] == "w90038":
            item["races"] = ["OGR"]
    tables = frozen.tables()  # (the kit reference is of level 50: the frozen world's tables and spell text)
    spells = json.loads(frozen.spells(K.LEVEL).read_text(encoding="utf-8"))
    with pytest.raises(ValueError, match="depend on the race"):
        browser.bundle(("PAL", "MNK", "BER"), K.LEVEL, tables, tables.rules, spells, catalog=document)
