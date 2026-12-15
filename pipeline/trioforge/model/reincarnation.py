"""The stat cap of a player who has reincarnated: the rule, in one place, for the evaluator, the builder and the page.

The rule is the game's own calculation, as a developer has stated it: the cap rises by a fifth of the levels that were reincarnated away, so a reincarnation done at level
55 gives 11 points and one done at level 50 gives 10. The cap of an attribute (STR, STA, AGI, DEX, WIS, INT, CHA) is ``min(base + 10 a + 11 b, 1000)``, where ``base`` is the
hard cap of a character who has not reincarnated (``stats.hard_cap``, 510), ``a`` the number of times the player has reincarnated a full trio at level 50 (or below it) and ``b``
the number done at level 55. With no reincarnation the cap is hard: nothing past it counts, as the model has always had it. From the first one it is soft: a total past
the cap counts a fifth of what is past it, ``cap + floor((total - cap) / 5)``. Nothing else changes with ``n``: the resist caps, the haste cap, the
armor class softcap and the level are what they were.

The constants are here, and not in :mod:`trioforge.model.formulas`, because the constants of that module are exactly the ones the browser's bundle
carries, and a page that has not reincarnated needs none of these. The browser's evaluator has the same three numbers (``REINCARNATION`` in
``engine/evaluate.js``), and a test holds the two to each other.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Any

__all__ = ["CAP_LIMIT", "CAP_PER_REINCARNATION", "CAP_PER_REINCARNATION_AT_55", "Count", "MOST_ON_THE_PAGE", "PAST_CAP_SHARE", "check_count", "count_of", "past_cap_share", "stat_cap"]

# The cap of every attribute rises by this much for each reincarnation of a full trio done at level 50: three classes of 50 levels are given up, 150 levels, and a point of cap is given for every 15 levels
# given up (150 / 15 = 10), a fifth of the levels of one class. One done at level 55 gives 11 (3 x 55 = 165 levels, 165 / 15): a developer's statement, which the page asks for as a second count.
CAP_PER_REINCARNATION = 10
CAP_PER_REINCARNATION_AT_55 = 11
CAP_LIMIT = 1000  # and never rises past this
PAST_CAP_SHARE = Fraction(1, 5)  # of what is past the cap, from the first reincarnation on, this share of a point counts
MOST_ON_THE_PAGE = 49  # the most reincarnations the trio page offers: the first count that makes the cap CAP_LIMIT (the model takes any whole number from 0)


class Count(int):
    """The reincarnations of a player as the formulas take them: the whole number of them (``int(count)``, which says whether the cap is soft and is the number the page shows), of which ``at_55`` were done at
    level 55 and give 11 points of cap each, the rest 10 each. A plain ``int`` is a count with none done at level 55, so every reader of a count that takes an ``int`` takes this."""

    at_55: int

    def __new__(cls, total: int, at_55: int = 0) -> Count:
        total, at_55 = check_count(total), check_count(at_55)
        if at_55 > total:
            raise ValueError(f"{at_55} reincarnations at level 55 are more than the {total} there are")
        made = int.__new__(cls, total)
        made.at_55 = at_55
        return made


def count_of(at_50: int, at_55: int = 0) -> Count:
    """The count of a player who reincarnated ``at_50`` times at level 50 (or below) and ``at_55`` times at level 55."""
    return Count(check_count(at_50) + check_count(at_55), at_55)


def check_count(count: Any) -> int:
    """``count`` as a number of reincarnations: a whole number from 0 (an ``int``, never a bool). Raises ``ValueError`` for anything else."""
    if type(count) not in (int, Count) or count < 0:
        raise ValueError(f"the number of reincarnations is a whole number from 0, not {count!r}")
    return count


def check_plain_count(count: Any) -> int:
    """``count`` as one of the two numbers of reincarnations that a profile holds (the ones done at level 50, the ones done at level 55): a plain whole number from 0, an ``int`` and never a bool or a
    :class:`Count`, which is only ever built from the two (:func:`count_of`). Raises ``ValueError`` for anything else."""
    if type(count) is not int or count < 0:
        raise ValueError(f"a number of reincarnations of a profile is a plain whole number from 0, not {count!r} (a Count is built from the two numbers: it is never given)")
    return count


def stat_cap(count: int, base_cap: int) -> int:
    """The cap of every attribute after ``count`` reincarnations, from the hard cap ``base_cap`` of a character who has none: ``min(base + 10 a + 11 b, 1000)``, ``b`` of the ``count`` having been done at level 55."""
    at_55 = getattr(check_count(count), "at_55", 0)
    return min(base_cap + CAP_PER_REINCARNATION * (count - at_55) + CAP_PER_REINCARNATION_AT_55 * at_55, CAP_LIMIT)


def past_cap_share(count: int) -> Fraction:
    """The share of a point past the cap that counts: nothing with no reincarnation (the cap is hard), a fifth from the first one."""
    return PAST_CAP_SHARE if check_count(count) >= 1 else Fraction(0)
