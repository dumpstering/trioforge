"""The stat cap of a player who has reincarnated: the rule, in one place, for the evaluator, the builder and the page.

The rule is the game's own calculation. The cap of an attribute (STR, STA, AGI, DEX, WIS, INT, CHA) is ``min(base + 10 n, 1000)``, where ``base`` is the
hard cap of a character who has not reincarnated (``stats.hard_cap``, 510) and ``n`` the number of times the player has reincarnated a full trio at
level 50. With no reincarnation the cap is hard: nothing past it counts, as the model has always had it. From the first one it is soft: a total past
the cap counts a fifth of what is past it, ``cap + floor((total - cap) / 5)``. Nothing else changes with ``n``: the resist caps, the haste cap, the
armor class softcap and the level are what they were.

The constants are here, and not in :mod:`trioforge.model.formulas`, because the constants of that module are exactly the ones the browser's bundle
carries, and a page that has not reincarnated needs none of these. The browser's evaluator has the same three numbers (``REINCARNATION`` in
``engine/evaluate.js``), and a test holds the two to each other.
"""

from __future__ import annotations

from fractions import Fraction
from typing import Any

__all__ = ["CAP_LIMIT", "CAP_PER_REINCARNATION", "MOST_ON_THE_PAGE", "PAST_CAP_SHARE", "check_count", "past_cap_share", "stat_cap"]

# The cap of every attribute rises by this much for each reincarnation of a full trio. 10 is the reading for a reincarnation done at level 50: three classes of 50 levels are given up, 150 levels, and a point of cap
# is given for every 15 levels given up (150 / 15 = 10). The same reading gives 11 for one done at level 55 (3 x 55 = 165 levels, 165 / 15). The page cannot know at which level a character reincarnated, so 10 is kept
# for every count.
CAP_PER_REINCARNATION = 10
CAP_LIMIT = 1000  # and never rises past this
PAST_CAP_SHARE = Fraction(1, 5)  # of what is past the cap, from the first reincarnation on, this share of a point counts
MOST_ON_THE_PAGE = 49  # the most reincarnations the trio page offers: the first count that makes the cap CAP_LIMIT (the model takes any whole number from 0)


def check_count(count: Any) -> int:
    """``count`` as a number of reincarnations: a whole number from 0 (an ``int``, never a bool). Raises ``ValueError`` for anything else."""
    if type(count) is not int or count < 0:
        raise ValueError(f"the number of reincarnations is a whole number from 0, not {count!r}")
    return count


def stat_cap(count: int, base_cap: int) -> int:
    """The cap of every attribute after ``count`` reincarnations, from the hard cap ``base_cap`` of a character who has none: ``min(base + 10 n, 1000)``."""
    return min(base_cap + CAP_PER_REINCARNATION * check_count(count), CAP_LIMIT)


def past_cap_share(count: int) -> Fraction:
    """The share of a point past the cap that counts: nothing with no reincarnation (the cap is hard), a fifth from the first one."""
    return PAST_CAP_SHARE if check_count(count) >= 1 else Fraction(0)
