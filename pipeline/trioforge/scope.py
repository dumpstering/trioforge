"""The scope of a trio: the tiers a run of it is made at.

The grid of 560 trios is precomputed at +0, +4 and +10 (the other eight tiers are solved in the browser), and the milestone trio, PAL/MNK/BER,
at every tier. In a world whose top tier is 11 (the rule ``tier.top`` of ``rules/rules.json``: :func:`trioforge.rules.top_tier`) the grid is +0, +4, +10 and +11 and the
milestone has every tier to +11. :func:`default_tiers` says which, for the slug or the classes of a trio and the top of its world (10 where the rules say none, the
level-50 world of the fixtures).

Two things hold a trio to it. The precompute takes it as the default of ``--tiers``, which is the scope of a run: a run that has all of the tiers it
was asked for is a full one, whichever tiers those are, so that nothing in the results says that a run was short of what the trio is meant to have.
And an indexable build of the site refuses a trio whose shards have other tiers (:func:`trioforge.site.build.check_scope`; a preview takes any), as
the check of a release will. The module is light on purpose: the site generator imports it and does not import the solver.
"""

from __future__ import annotations

from collections.abc import Sequence

from trioforge.classes import CLASS_CODES

__all__ = ["ALL_TIERS", "DEFAULT_TIER", "DEFAULT_TOP", "GRID_TIERS", "MILESTONE_TRIO", "TIER_CEILING", "all_tiers", "default_tier", "default_tiers", "grid_tiers", "trio_codes"]

#: the top tier of a world whose rules do not say (``trioforge.rules.DEFAULT_TOP_TIER``, which a test holds this to)
DEFAULT_TOP = 10
#: the highest top tier any world has (``trioforge.rules.TOP_TIER_CEILING``, which a test holds this to): the ceiling of a tier in a format that is read before the rules are
TIER_CEILING = 11
#: the tier the default view is made at in a world of ten tiers (:func:`default_tier` says it for a world with a higher top)
DEFAULT_TIER = 4
#: the tiers of a world of ten tiers (+0 to +10): the tiers of the game before the rule ``tier.top``
ALL_TIERS: tuple[int, ...] = tuple(range(DEFAULT_TOP + 1))
#: the tiers the grid of trios is precomputed at in a world of ten tiers; the others solve in the browser (:func:`grid_tiers` for another top)
GRID_TIERS: tuple[int, ...] = (0, 4, 10)
#: the one trio that has every tier (the milestone: it is the page that shows what the browser engine must agree with)
MILESTONE_TRIO: tuple[str, ...] = ("PAL", "MNK", "BER")


def trio_codes(trio: str | Sequence[str]) -> tuple[str, ...]:
    """Three class codes in class-id order from ``"pal-mnk-ber"`` (any case and order) or a sequence of codes.

    Raises ``ValueError`` for anything that is not three different classes. (It reads a trio as :func:`trioforge.precompute.grid.parse_trio`
    does, and a test holds the two together; the precompute's own module cannot be imported here without the solver.)"""
    parts = trio.upper().split("-") if isinstance(trio, str) else [str(code).upper() for code in trio]
    if len(parts) != 3 or len(set(parts)) != 3 or any(code not in CLASS_CODES for code in parts):
        raise ValueError(f"a trio is three different class codes from {' '.join(CLASS_CODES)}, joined by '-': not {trio!r}")
    return tuple(sorted(parts, key=CLASS_CODES.index))


def _top(top: int) -> int:
    if type(top) is not int or not DEFAULT_TOP <= top <= TIER_CEILING:
        raise ValueError(f"the top tier of a world is a whole number from {DEFAULT_TOP} to {TIER_CEILING}, not {top!r}")
    return top


def all_tiers(top: int = DEFAULT_TOP) -> tuple[int, ...]:
    """Every tier of a world whose top tier is ``top``: +0 to +``top``."""
    return tuple(range(_top(top) + 1))


def grid_tiers(top: int = DEFAULT_TOP) -> tuple[int, ...]:
    """The tiers the grid of trios is precomputed at in a world whose top tier is ``top``: +0, +4 and +10, and the top itself when it is above +10 (+11 is the tier that a player reaches with a Void Fragment, and the
    page offers it)."""
    return (*GRID_TIERS, top) if _top(top) > GRID_TIERS[-1] else GRID_TIERS


def default_tier(top: int = DEFAULT_TOP) -> int:
    """The tier of the default view of a world whose top tier is ``top``: the top tier itself where the world has more than ten (every trio page opens on it), and :data:`DEFAULT_TIER`, +4, in a world of ten tiers (the
    frozen level-50 world and its fixtures). ``top`` is read as :func:`all_tiers` reads it: a whole number from 10 to :data:`TIER_CEILING`."""
    return _top(top) if _top(top) > DEFAULT_TOP else DEFAULT_TIER


def default_tiers(trio: str | Sequence[str], top: int = DEFAULT_TOP) -> tuple[int, ...]:
    """The scope of a trio: +0, +4 and +10 for a trio of the grid (and +``top`` where the world's top is above +10), and every tier (0 to ``top``) for the milestone trio, PAL/MNK/BER.

    ``trio`` is the slug or the class codes, in any order and case; ``top`` is the top tier of the world (:func:`trioforge.rules.top_tier`: 10 for a world whose rules do not say). Every scope has the tier of the
    default view of its world (:func:`default_tier`: +4 in a world of ten tiers, the top tier in a world of eleven; +4 is in the scope of a world of eleven too)."""
    return all_tiers(top) if trio_codes(trio) == MILESTONE_TRIO else grid_tiers(top)
