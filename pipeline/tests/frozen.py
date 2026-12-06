"""The frozen level-50 world the committed fixtures belong to (``fixtures/frozen-level-50``, see its README).

Everything committed under ``fixtures/`` was made at level 50, with the rules and the client tables as they are in that folder. A test that reads a committed
fixture (compares with it, builds a site from ``fixtures/site/results*``, runs the service on fixture data, reads a parity case back) takes its tables, rules
and client files from here and passes the root explicitly; so does a generator that makes a fixture again. The live ``rules/`` and ``derived/client/`` are not
read by such a test, so they can move to another level without touching the fixtures. A test that asserts numbers written in the test itself reads the live
files and gives its level (:data:`LEVEL`) where it relied on ``level.current``.
"""

from __future__ import annotations

import functools
from pathlib import Path

from trioforge import rules as rules_module
from trioforge.model import tables as tables_module

REPO = Path(__file__).resolve().parents[2]
#: the root: laid out like the checkout (``rules/``, ``derived/client/``), so it goes where a root or a rules file is taken
ROOT = REPO / "fixtures" / "frozen-level-50"
RULES_FILE = ROOT / "rules" / "rules.json"
RACES_FILE = ROOT / "rules" / "races.json"
CLIENT = ROOT / "derived" / "client"
#: the item catalog of the world, a byte copy of the checkout's ``derived/catalog.json`` of the day the root was frozen: what a test that consumes a committed level-50 fixture reads, whatever the live catalog holds now
CATALOG = ROOT / "derived" / "catalog.json"
#: the racial abilities of the races, a byte copy of ``derived/racials.json`` (the site build shows them on the race cards of a trio page; ``--racials`` of the build takes this file)
RACIALS = ROOT / "derived" / "racials.json"
#: what the fixtures are stamped with: the level, the rules version and the data release of the world they were made in
LEVEL = 50
RULES_VERSION = "2026-11-19"
DATA_RELEASE = "data-2026-11-24"


@functools.cache
def tables() -> tables_module.Tables:
    """The tables of the frozen root, read once for the process."""
    return tables_module.load(ROOT)


def rules() -> rules_module.Rules:
    """The frozen rules."""
    return tables().rules


def spells(level: int = LEVEL) -> Path:
    """The client's spell file of the frozen root for a level."""
    return CLIENT / f"spells-l{level}.json"


# ---- reading and building the committed results: the frozen rules are the ones they were made with -------------------------------------------------


def load_trio(folder, **kwargs):
    """:func:`trioforge.site.data.load_trio` of a folder of results made in the frozen world (the committed fixture results, or a copy): they are held to the frozen rules version, not the checkout's."""
    from trioforge.site import data

    kwargs.setdefault("rules_version", RULES_VERSION)
    return data.load_trio(folder, **kwargs)


def load_exalt(results, trios, items_doc, **kwargs):
    """:func:`trioforge.site.data.load_exalt` for results made in the frozen world."""
    from trioforge.site import data

    kwargs.setdefault("rules_version", RULES_VERSION)
    return data.load_exalt(results, trios, items_doc, **kwargs)


def build_site(**options):
    """:func:`trioforge.site.build.build` of results made in the frozen world: built against the frozen rules file (and so its tables) and the frozen racial abilities, unless the test gives a file of its own."""
    from trioforge.site import build

    options.setdefault("rules", RULES_FILE)
    options.setdefault("racials", RACIALS)
    return build.build(**options)


def precompute(*args, **kwargs):
    """:func:`trioforge.precompute.run` in the frozen world: the tables are the frozen root's (a run of a test is made with the frozen rules and client tables, and its results meet the committed fixtures and the frozen browser
    engine) and so is the catalog (:data:`CATALOG`), unless the test gives a ``tables_root`` or a ``catalog`` of its own."""
    from trioforge import precompute as pc

    kwargs.setdefault("tables_root", ROOT)
    kwargs.setdefault("catalog", CATALOG)
    return pc.run(*args, **kwargs)


def trio_page(results, book, caps, *args, **kwargs):
    """:func:`trioforge.site.view.trio_page` of results made in the frozen world: the races (who can start the trio, the starting stats of the race cards) are those of the frozen root, as the caps of ``caps`` are
    (``view.trio_caps(..., frozen.ROOT)``), whatever the checkout's races say now."""
    from trioforge.site import view

    kwargs.setdefault("tables_root", ROOT)
    return view.trio_page(results, book, caps, *args, **kwargs)


def rulebook():
    """The frozen rules as the site reads them for display (``content.load_rulebook``)."""
    from trioforge.site import content

    return content.load_rulebook(RULES_FILE)


def judgment():
    """The judgment of the frozen rules (``effects.*``, the level and the learn limit: 50 and 50), whatever the checkout's say now."""
    from trioforge.effects import judgment as module

    return module.Judgment.from_rules(rules())


@functools.cache
def spell_book():
    """The class spells of the frozen world's effects file, made for the learn limit of the frozen rules."""
    from trioforge import rules as rules_module
    from trioforge.effects import spells as sp

    return sp.SpellBook.load(CLIENT / "effect-spells.json", learn_cap=rules_module.learn_limit(rules()))


def effects_built(catalog, label="fixture"):
    """The effects layer's inputs of the frozen world for a catalog document: its spell text and the judgment of its rules (``effects.*``, the level and the learn limit), whatever the checkout's say now."""
    from trioforge.effects import files

    return files.build(catalog, spell_book(), judgment(), label)


def write_site_effects(results, slugs=("pal-mnk-ber",)):
    """The two files of the effects layer (``effects.json`` and the ``exalt.json`` of each trio) of a copy of the fixture results, made by ``trioforge.effects.fixtures.write_site_fixture``, the writer production
    has, from the frozen world's spell text and judgment (the root)."""
    from trioforge.effects import fixtures

    return fixtures.write_site_fixture(Path(results), ROOT, slugs)
