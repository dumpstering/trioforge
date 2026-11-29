"""What the tests of the backstab requirement and its parity file (``fixtures/backstab/parity.json``) share: random instances whose weapons are piercers of every label (some for classes that have no Rogue among them), the
requirement written out again (independent of the builder and of ``weapons.is_piercer``), and the exact maximum over the legal kits that meet it, by the brute force of ``trioforge.export.brute``.

Every name here is invented.
"""

from __future__ import annotations

import dataclasses

import numpy as np

from solver_helpers import make_item
from trioforge.classes import CLASS_CODES
from trioforge.export import brute
from trioforge.model.items import SLOT_INSTANCES, WeaponVec

__all__ = ["best_where", "groups_of_kit", "independent_is_piercer", "meets", "piercerize", "places_of", "stab_instance", "with_piercers"]


def independent_is_piercer(item):
    """The predicate again, written out here: a weapon of the skill 'Piercing' or '1H Piercing' that a Rogue can use."""
    return item.weapon is not None and item.weapon.skill in ("Piercing", "1H Piercing") and "ROG" in item.classes


def places_of(mode):
    return {"any": ("PRIMARY", "SECONDARY", "ANY"), "main": ("PRIMARY",)}[mode]


def meets(groups, mode):
    """Whether a kit (``{group: [items]}``) holds a piercer where the requirement ``mode`` counts one."""
    return any(independent_is_piercer(item) for place in places_of(mode) for item in groups.get(place, ()))


def groups_of_kit(kit):
    """A kit of 22 places as ``{group: [items]}``."""
    groups = {}
    for group, item in zip(SLOT_INSTANCES, kit):
        if item is not None:
            groups.setdefault(group, []).append(item)
    return groups


def best_where(space, mode):
    """The exact maximum of F over the legal kits of ``space`` (a ``brute.Space``) that meet the requirement, over every legal buff set, or None when no legal kit does."""
    allowed = np.flatnonzero([meets(space.groups_of(tuple(combo)), mode) for combo in space.kits])
    if allowed.size == 0:
        return None
    grid = np.stack([space.values(chosen)[allowed] for chosen in space.buff_sets])
    top = grid.max()
    best = None
    for bi, at in np.argwhere(grid >= top - 1e-7 * max(1.0, abs(top)))[:400]:
        value = space.exact(tuple(space.kits[allowed[at]]), space.buff_sets[bi])
        if best is None or value > best:
            best = value
    return best


def piercerize(rng, inst):
    """The instance with the labels of its one-handed weapons drawn among the piercing ones and others, a two-hander sometimes a '2H Piercing', and some items for the classes that have no Rogue among them."""
    items = []
    for item in inst.items:
        if item.weapon is not None and not item.is_shield and item.weapon.skill not in ("Archery", "Throwing"):
            skill = rng.choice(("2H Piercing", "2H Slashing")) if item.weapon.two_handed else rng.choice(("Piercing", "1H Piercing", "1H Slashing", "Piercing"))
            classes = item.classes if rng.random() < 0.7 else frozenset(CLASS_CODES) - {"ROG"}
            item = dataclasses.replace(item, weapon=dataclasses.replace(item.weapon, skill=skill), classes=classes)
        items.append(item)
    return dataclasses.replace(inst, items=items)


def with_piercers(rng, inst):
    """The instance with up to three more weapons of piercing labels (some for the Any places, some for classes with no Rogue among them), while the number of kits stays small enough to list."""
    items = list(inst.items)
    for n in range(rng.randint(1, 3)):
        slots = rng.choice(({"PRIMARY", "SECONDARY"}, {"PRIMARY"}, {"SECONDARY"}, {"PRIMARY", "SECONDARY", "ANY"}, {"ANY", "PRIMARY"}))
        stats = {rng.choice(brute.STAT_MENU): rng.randint(1, 60), rng.choice(brute.STAT_MENU): rng.randint(1, 30)}
        weapon = WeaponVec(rng.choice(("Piercing", "1H Piercing", "1H Piercing", "2H Piercing")), rng.randint(6, 45), rng.choice((20, 25, 30, 36, 40)), None, False)
        classes = None if rng.random() < 0.7 else frozenset(CLASS_CODES) - {"ROG"}
        extra = make_item(f"pz{n}", slots, stats=stats, weight10=rng.randint(0, 100), lore=rng.random() < 0.2, weapon=dataclasses.replace(weapon, two_handed=weapon.skill.startswith("2H")), classes=classes)
        if brute.option_product([*items, extra], inst.setup, inst.any_rule) <= 6000:
            items.append(extra)
    return dataclasses.replace(inst, items=items)


def stab_instance(rng, *, setup=None):
    """A random small instance of a trio with a Rogue, rich in piercers (see :func:`piercerize` and :func:`with_piercers`)."""
    return with_piercers(rng, piercerize(rng, brute.random_instance(rng, trio_index=rng.choice((0, 4)), setup=setup, any_rule=rng.choice(("all", "explicit")))))
