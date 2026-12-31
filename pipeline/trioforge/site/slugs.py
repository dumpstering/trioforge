"""The address parts of zone pages and of the creatures on them."""

from __future__ import annotations

import re

__all__ = ["creature_anchor", "zone_slug"]


def zone_slug(name: str) -> str:
    """The address part of a zone's page: lower case, every run of characters that are not a letter or a digit becomes one hyphen."""
    return re.sub(r"[^a-z0-9]+", "-", name.casefold()).strip("-")


def creature_anchor(name: str) -> str:
    """The anchor of a creature on its zone's page: ``c-`` and the same rule on its name."""
    return "c-" + zone_slug(name)
