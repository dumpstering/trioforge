"""A catalog item at one upgrade tier.

``at_tier(item, tier, rules)`` takes a catalog item (the dict that validates against
``trioforge/data/schema/catalog-item.schema.json``) and returns an :class:`ItemVec`: the numbers the
model sees when the item is worn at tier ``tier`` (0 to the top tier of the world of the rules, :func:`trioforge.rules.top_tier`: 10 in a document that does not say, 11 in the live rules). The tier rules are read from
``rules/rules.json``:

* **Stats** (AC STR STA AGI DEX WIS INT CHA HP MANA END) and **resists**: ``base + max(n, floor(base *
  n / 10))`` when the base is above zero (``tier.stat_rule``). A **negative** stat moves toward zero by the same
  amount, ``max(n, floor(|base| * n / 10))``, and never passes zero (``tier.negatives_scale``, the game client's own
  calculation: -2 is -1 at +1 and 0 at +2, -20 is -12 at +4); a rules file that says anything else is refused. **Attack** (ATK) is
  not scaled at all (``tier.unscaled_stats``, the same source): an item's attack at +4 or +10 is its +0 value.
* **Worn haste** and the three **regens**: a flat ``haste.worn_per_tier`` / ``regen.per_tier`` a tier when
  the base is above zero. Haste is a field of its own (``ItemVec.haste``), not one of the stats.
* **Weight**, in tenths of a stone: ``max(floor10, w - w * pct * n // 100)`` for a weight ``w`` above zero, with
  ``pct`` = ``tier.weight_pct`` (9, a percent of the base weight a tier, no minimum step) and ``floor10`` the
  ``tier.weight_floor`` in tenths (0.1 stone, so a weight never falls below it). A weightless item stays
  weightless. An item with **no weight on its page** counts as 1.0 stone (``weight10 = 10``) at every tier, for
  the Monk's worn weight, and keeps ``weight_known = False`` so that a pick can be marked ``weight-unknown``: with
  no base weight there is nothing for the tiers to reduce.
* **Races**: ``races`` is None for an item any race may wear (``ALL`` in any case, or no ``races`` field at all, as on
  a hand-built item) and otherwise the frozenset of race codes that may wear it. An **empty list** is a page that
  says ``Race: NONE``: no race may wear the item, so ``races`` is the empty frozenset. The builder and the pruning
  leave out an item whose ``races`` exclude the race of the profile, so that item has no column for any race. A
  ``races`` that is not a list of strings is a ``ValueError`` (a bare ``"HUM"`` would be read as the races H, U and M).
* **Weapon damage**: ``dmg + dmg * n * pct // 100`` with ``pct`` = ``tier.weapon_damage_pct`` (10, or 5 for the
  alternative rule), with no minimum of a point a tier. The delay never changes. An item has a
  :class:`WeaponVec` only when the page gives both a damage and a delay, and a shield (below) has none.
* **The damage bonus a page lists**: the game client works the bonus out from the level of the character and the item's damage at its tier, so a listed number is one character's reading and is no fact of the
  item. Under the rules that say so (``weapons.listed_bonus`` false: the live document) the vector's ``bonus`` is None whatever the page lists, and the valuation takes the formula of the level; under a document
  that is not strict (the frozen level-50 one) the vector carries the listed number as it always did. :func:`counted_bonus` is the one place that decides: nothing else reads a page's bonus for a valuation.
* **Shield**: ``is_shield`` is true for an item that fits the off hand (the ``SECONDARY`` slot) and whose catalog
  ``item_type`` is ``Shield`` in any case. Nothing else makes one (see :func:`_is_shield`).
* **The Amplification** (the rule ``tier.amplification``, :func:`trioforge.rules.amplification`): at the tier the rule names (the world's top tier, 11 in the live rules) the item's tenth content slot holds an
  exaltation made from the item itself, which adds a fifth of each of its **untiered** stats as **heroic** stats (:attr:`ItemVec.heroic`): the donor's untiered value divided by the divisor of the rule, for each stat
  of the rule (``STR STA AGI DEX WIS INT``, never charisma), in whole numbers as the game client divides (``int / 5``, which truncates toward zero): 9 gives 1, 24 gives 4, 3 gives none, and a negative base gives a
  negative point (-9 gives -1, -4 none). Below the tier, or in a document with no such rule (the frozen level-50 world), an item has no heroic stat. What is counted is the six heroic stats and only them: the client's
  getter adds a fifth of **every** field of the donor to the same field of the host, so if the donor the server makes holds AC, HP, mana, endurance, resists, charisma or the backstab damage too, the host gains a
  fifth of those as plain stats, which nobody has read in the game and this model does not count. The rule also holds two terms the client adds that nobody has read in the game yet, both 0 today: ``haste`` (an
  amount of worn haste, added to an item whose base haste is above zero) and ``damage`` (a **divisor**, not an amount: the untiered damage over it, rounded half up, is added to the weapon's damage; 0 adds none;
  the client's own term for an item that is its own donor is the damage over 5). A rule whose ``stats`` name a stat that has no heroic form in the model (anything but :data:`HEROIC_KEYS`; the loader of the rules allows exactly those six) is refused, at the tier it opens and above. What a heroic
  point is worth is the module :mod:`trioforge.model.formulas`'s to say, with what that model still leaves out.

Zero stats are dropped. ``ItemVec`` is a frozen dataclass; it compares by value and hashes by
``(key, tier)``. The catalog item is never changed.

The module also names the twenty-two places a kit has (:data:`SLOT_INSTANCES`), in the order a kit list
uses.
"""

from __future__ import annotations

import functools
import math
from dataclasses import dataclass, field
from fractions import Fraction
from typing import Any

from trioforge import rules as rules_module
from trioforge.classes import CLASS_CODES

__all__ = [
    "HEROIC_AGI_AVOIDANCE",
    "HEROIC_AGI_EVASION",
    "HEROIC_AVOIDANCE_LIMIT",
    "HEROIC_KEYS",
    "HEROIC_POOL_POINTS",
    "REGEN_KEYS",
    "SLOT_GROUPS",
    "SLOT_INSTANCES",
    "STAT_KEYS",
    "SV_KEYS",
    "ItemVec",
    "WeaponVec",
    "at_tier",
    "counted_bonus",
]

#: slot group -> how many places it has; the Any group takes any item.
SLOT_GROUPS: tuple[tuple[str, int], ...] = (
    ("HEAD", 1), ("FACE", 1), ("EAR", 2), ("NECK", 1), ("SHOULDERS", 1), ("ARMS", 1), ("BACK", 1), ("WRIST", 2),
    ("HANDS", 1), ("FINGER", 2), ("CHEST", 1), ("LEGS", 1), ("FEET", 1), ("WAIST", 1), ("RANGE", 1), ("ANY", 2),
    ("PRIMARY", 1), ("SECONDARY", 1),
)  # fmt: skip
#: the group of each place of a kit, in kit order: ``kit[i]`` is worn in ``SLOT_INSTANCES[i]``.
SLOT_INSTANCES: tuple[str, ...] = tuple(name for name, count in SLOT_GROUPS for _ in range(count))

#: stats that follow the stat rule, in the order ``ItemVec.stats`` lists them.
STAT_KEYS: tuple[str, ...] = ("AC", "STR", "STA", "AGI", "DEX", "WIS", "INT", "CHA", "HP", "MANA", "END", "ATK")
#: stats that add a flat amount a tier.
REGEN_KEYS: tuple[str, ...] = ("HPREG", "MANAREG", "ENDREG")
#: the stats an item at the top tier can carry as heroic stats, in the order ``ItemVec.heroic`` lists them: the six attributes of the game client's heroic fields but charisma (no heroic stat is charisma)
HEROIC_KEYS: tuple[str, ...] = ("STR", "STA", "AGI", "DEX", "WIS", "INT")
#: the flat points a heroic point adds in the pools, the game client's own number (:mod:`trioforge.model.formulas` says where): 10 hit points a point of heroic STA, 10 mana a point of heroic WIS or INT for each mana class of the
#: trio and 10 endurance a point of the mean of the four heroic stats for each class. It is kept here, with the keys it applies to, and not among the constants of ``formulas``, which the browser's bundle exports one for one: the
#: browser's engine has no heroic stats
HEROIC_POOL_POINTS = 10
#: what a heroic point of AGI adds to the Evasion besides the points of agility it counts as (formulas.md Q7 of the client notes: ``+ heroic AGI / 10`` in the Evasion sum, which the Berserker stance drops with the other
#: agility term) and the item avoidance the client makes of it (the line 300 / 1000 of the heroic AGI, which is no agility term and which the stance leaves). Both are kept here for the reason of HEROIC_POOL_POINTS
HEROIC_AGI_EVASION = Fraction(1, 10)
HEROIC_AGI_AVOIDANCE = Fraction(3, 10)
HEROIC_AVOIDANCE_LIMIT = 1000  # the client's line reads at most 1000 heroic points, and none below 0; the avoidance is a whole number of the 300 / 1000 of them (formulas.heroic_avoidance)
#: the schools the catalog knows; the model scores the first five.
SV_KEYS: tuple[str, ...] = ("FIRE", "COLD", "MAGIC", "POISON", "DISEASE", "CORRUPTION")

MAX_TIER = 10  # the top tier of a document that does not say (the frozen level-50 world): :func:`at_tier` takes the world's own, ``trioforge.rules.top_tier(rules)``
STAT_RULE_TEXT = "base + max(n, floor(base*n/10))"
NEGATIVES_RULE_TEXT = "toward zero by max(n, floor(|base|*n/10)), never past zero"  # tier.negatives_scale
WEAPON_PCTS = (5, 10)
DAMAGE_RULE_TEXT = "dmg + dmg * n * pct // 100"  # what the browser's bundle names, and items.js checks
WEIGHT_RULE_TEXT = "max(floor, w - w * pct * n // 100)"
UNKNOWN_WEIGHT10 = 10  # an item whose page gives no weight counts as 1.0 stone


@dataclass(frozen=True)
class WeaponVec:
    """A weapon at a tier. ``dmg`` is the tiered damage; ``bonus`` is the damage bonus the valuation counts for it, or None: the one the page lists when the rules count a listed bonus
    (:func:`counted_bonus`), else None, and then the evaluators take the formula of the level."""

    skill: str | None
    dmg: int
    delay: int
    bonus: int | None
    two_handed: bool


@dataclass(frozen=True)
class ItemVec:
    """One catalog item at one tier. See the module docstring for how each number is made. ``heroic`` holds the heroic stats the Amplification gives the item at the top tier (by attribute, :data:`HEROIC_KEYS`; no
    zero is kept), and is empty for an item at any other tier and in a world with no such rule."""

    key: str
    name: str
    slots: frozenset[str]
    classes: frozenset[str]
    deity: frozenset[str] | None
    lore: bool
    stats: dict[str, int]
    sv: dict[str, int]
    haste: int
    weight10: int
    weapon: WeaponVec | None
    is_shield: bool
    tier: int
    weight_known: bool = True
    races: frozenset[str] | None = None
    heroic: dict[str, int] = field(default_factory=dict)

    def __hash__(self) -> int:
        # The dict fields cannot be hashed; an item at a tier is identified by its key and tier.
        return hash((self.key, self.tier))


# ---- the rules -----------------------------------------------------------------------------


@dataclass(frozen=True)
class _TierRules:
    weapon_pct: int
    haste_per_tier: int
    regen_per_tier: int
    floor10: int
    weight_pct: int
    unscaled: frozenset[str]
    listed_bonus: bool
    top: int = MAX_TIER  # the top tier of the world of these rules


def _whole(value: Any, rule: str, minimum: int = 0) -> int:
    if type(value) is not int or value < minimum:
        raise ValueError(f"{rule} must be a whole number of at least {minimum}, not {value!r}")
    return value


def _check_pct(pct: Any) -> int:
    if type(pct) is not int or pct not in WEAPON_PCTS:
        raise ValueError(f"tier.weapon_damage_pct must be one of {WEAPON_PCTS}, not {pct!r}")
    return pct


@functools.lru_cache(maxsize=16)
def _tier_rules(rules: Any) -> _TierRules:
    """The tier rules of a ``Rules`` object, read once. Refuses a rules file this module does not implement."""
    text = rules.get("tier.stat_rule")
    if text != STAT_RULE_TEXT:
        raise ValueError(f"tier.stat_rule is {text!r}, but trioforge.model.items implements {STAT_RULE_TEXT!r}")
    negatives = rules.get("tier.negatives_scale")
    if negatives != NEGATIVES_RULE_TEXT:
        raise ValueError(f"tier.negatives_scale is {negatives!r}, but trioforge.model.items implements {NEGATIVES_RULE_TEXT!r}")
    unscaled = rules.get("tier.unscaled_stats")
    if not isinstance(unscaled, list) or not all(isinstance(key, str) and key in STAT_KEYS for key in unscaled):
        raise ValueError(f"tier.unscaled_stats must be a list of stats of the model ({', '.join(STAT_KEYS)}), not {unscaled!r}")
    floor = Fraction(str(rules.get("tier.weight_floor"))) * 10
    if floor.denominator != 1 or floor < 1:
        raise ValueError(f"tier.weight_floor must be a whole number of tenths of a stone, not {floor / 10} stone")
    return _TierRules(
        weapon_pct=_check_pct(rules.get("tier.weapon_damage_pct")),
        haste_per_tier=_whole(rules.get("haste.worn_per_tier"), "haste.worn_per_tier"),
        regen_per_tier=_whole(rules.get("regen.per_tier"), "regen.per_tier"),
        floor10=int(floor),
        weight_pct=_whole(rules.get("tier.weight_pct"), "tier.weight_pct"),
        unscaled=frozenset(unscaled),
        listed_bonus=rules_module.listed_bonus_counts(rules),
        top=rules_module.top_tier(rules),
    )


# ---- the numbers ---------------------------------------------------------------------------


def _check_tier(tier: Any, top: int) -> int:
    """``tier`` if it is a whole number from 0 to ``top``, the top tier of the world (:func:`trioforge.rules.top_tier`)."""
    if type(tier) is not int:
        raise TypeError(f"the tier must be a whole number from 0 to {top}, not {tier!r}")
    if not 0 <= tier <= top:
        raise ValueError(f"the tier must be a whole number from 0 to {top}, not {tier}")
    return tier


@dataclass(frozen=True)
class _Amplification:
    """The rule ``tier.amplification`` as :func:`at_tier` reads it: the ``tier`` that opens the slot, the ``divisor`` of the heroic stats, the ``stats`` (of :data:`HEROIC_KEYS`, in their order), the worn ``haste`` the slot adds
    to an item that has haste and the ``damage`` divisor of the weapon term (0: none). ``problem`` says what is wrong with a rule this module cannot implement (None for one it can): it is raised where the rule
    applies, at the tier it opens and above, and never at a tier below it, where the Amplification does nothing."""

    tier: int
    divisor: int
    stats: tuple[str, ...]
    haste: int
    damage: int
    problem: str | None = None


@functools.lru_cache(maxsize=16)
def _amplification(rules: Any) -> _Amplification | None:
    """The Amplification of a ``Rules`` object, read once: None for a document that has no such rule (the frozen level-50 world). A rule this module cannot implement (a stat with no heroic form, a number that is not a whole
    number) is read with its ``problem`` and refused by :func:`at_tier` where it applies."""
    rule = rules_module.amplification(rules)
    if rule is None:
        return None
    problem = None
    stats = rule["stats"]
    if not isinstance(stats, list):
        problem = f"tier.amplification stats must be a list of stats, not {stats!r}"
    else:
        odd = next((stat for stat in stats if stat not in HEROIC_KEYS), None)
        if odd is not None:
            problem = f"tier.amplification names {odd!r}, but trioforge.model.items has a heroic form only for {', '.join(HEROIC_KEYS)}"
    numbers = {}
    for name, minimum in (("tier", 0), ("divisor", 1), ("haste", 0), ("damage", 0)):
        try:
            numbers[name] = _whole(rule[name], f"tier.amplification {name}", minimum)
        except ValueError as error:
            problem = problem or str(error)
            numbers[name] = minimum
    return _Amplification(
        tier=numbers["tier"], divisor=numbers["divisor"], stats=tuple(stat for stat in HEROIC_KEYS if isinstance(stats, list) and stat in stats), haste=numbers["haste"], damage=numbers["damage"], problem=problem,
    )


def _scaled(base: int, n: int) -> int:
    """The stat rule: ``base + max(n, base * n // 10)`` above zero; below zero the stat moves toward zero by ``max(n, |base| * n // 10)``, never past it; zero stays."""
    if base > 0:
        return base + max(n, base * n // 10)
    if base < 0:
        return base + min(-base, max(n, -base * n // 10))
    return base


def _divided(value: int, divisor: int) -> int:
    """``value / divisor`` in whole numbers the way the game client's integer division gives it (C: toward zero), so that -9 over 5 is -1 and 9 over 5 is 1."""
    quotient = abs(value) // divisor
    return quotient if value >= 0 else -quotient


def _flat(base: int, n: int, per_tier: int) -> int:
    return base + n * per_tier if base > 0 else base


def _tenths(weight: Any) -> int:
    """Stones as a whole number of tenths, half up, from the decimal the page prints."""
    return math.floor(Fraction(str(weight)) * 10 + Fraction(1, 2))


def _weight10(weight: Any, n: int, floor10: int, weight_pct: int) -> tuple[int, bool]:
    """The weight in tenths at tier ``n``: ``max(floor10, w - w * weight_pct * n // 100)``, no minimum step."""
    if weight is None:
        return UNKNOWN_WEIGHT10, False
    w10 = _tenths(weight)
    if w10 <= 0:
        return 0, True
    return max(floor10, w10 - w10 * weight_pct * n // 100), True


def _races(listed: Any) -> frozenset[str] | None:
    """The races that may wear an item: None for every race, else the set of their codes (empty: no race may).

    ``listed`` is the catalog field ``races``. ``ALL`` in any case lists every race, whatever else the list holds. An
    empty list is a page that says ``Race: NONE``: nobody can wear the item, so the answer is the empty set, not None.
    None (no field at all, as on a hand-built item) means every race. A bare string, or a list that holds anything
    but strings, is a ``ValueError``: a string would be read letter by letter.
    """
    if listed is None:
        return None
    if not isinstance(listed, list) or not all(isinstance(code, str) for code in listed):
        raise ValueError(f"races must be a list of race codes, not {listed!r}")
    if any(code.upper() == "ALL" for code in listed):
        return None
    return frozenset(listed)


def _two_handed(skill: str | None) -> bool:
    text = (skill or "").casefold().replace("-", " ")
    return text.startswith("2h") or text.startswith("two hand")


def _is_shield(item: dict[str, Any], slots: frozenset[str]) -> bool:
    """A shield is an item worn in the off hand whose type says so: the catalog field ``item_type`` is ``Shield``.

    The field is the only thing that makes one. A slot and an armor class do not: a focus crystal, an orb, a totem or an
    instrument sits in the off hand and carries armor class too, without the bonus a shield gives the softcap. The
    catalog builder is what fills ``item_type`` (from the statsblock, a shield word in the name or a reviewed list).
    """
    return "SECONDARY" in slots and (item.get("item_type") or "").lower() == "shield"


def counted_bonus(listed: int | None, rules: Any) -> int | None:
    """The damage bonus that an item page lists (``listed``: a number, or None for a page that lists none), as far as a valuation under ``rules`` counts it: ``listed`` as it is when the rules count a listed bonus
    (a document that is not strict: the level-50 reading, a listed zero included), else None, and then the bonus of a main hand is the formula of the level (``weapons.listed_bonus``, :func:`trioforge.rules.listed_bonus_counts`).
    This is the one place that decides: :func:`at_tier` makes the weapon of every item vector with it, and the item table of the bundle takes its number from it, so that no reader downstream can take a number the
    rules do not count. A test scans the package for any other read of a page's bonus."""
    return listed if _tier_rules(rules).listed_bonus else None


def at_tier(item: dict[str, Any], tier: int, rules: Any, *, weapon_pct: int | None = None) -> ItemVec:
    """The catalog ``item`` at upgrade ``tier`` (0 to the top tier of the world of ``rules``, :func:`trioforge.rules.top_tier`: 10, or 11 where the rules say so) under ``rules`` (a :class:`trioforge.rules.Rules`).

    ``weapon_pct`` replaces the rule ``tier.weapon_damage_pct`` (5 or 10), for the robustness runs that try the
    other damage rule. At the tier of the rule ``tier.amplification`` the item also carries its heroic stats (and the worn haste and the weapon term of the rule, which are 0 today): see the module docstring. Raises
    ``TypeError`` / ``ValueError`` for a tier that is not a whole number from 0 to the top of the world, a stat or school the model does not know, a ``races`` that is not a list of strings, or a rules file that
    this module does not implement.
    """
    rule = _tier_rules(rules)
    n = _check_tier(tier, rule.top)
    amplified = _amplification(rules)
    if amplified is not None and n < amplified.tier:
        amplified = None  # (the slot of the item's own exaltation is not open yet: a rule that cannot be implemented is not asked about below its tier either)
    if amplified is not None and amplified.problem is not None:
        raise ValueError(amplified.problem)
    pct = rule.weapon_pct if weapon_pct is None else _check_pct(weapon_pct)

    raw = item["stats"]
    unknown = sorted(set(raw) - set(STAT_KEYS) - set(REGEN_KEYS) - {"HASTE"})
    if unknown:
        raise ValueError(f"item {item['key']}: unknown stat {unknown[0]!r}")
    stats: dict[str, int] = {}
    for key in STAT_KEYS:
        if raw.get(key):
            value = raw[key] if key in rule.unscaled else _scaled(raw[key], n)
            if value:  # (a negative stat that the tiers have shrunk to nothing is gone, like any zero)
                stats[key] = value
    for key in REGEN_KEYS:
        if raw.get(key):
            stats[key] = _flat(raw[key], n, rule.regen_per_tier)
    haste = _flat(raw.get("HASTE", 0), n, rule.haste_per_tier)
    heroic: dict[str, int] = {}
    if amplified is not None:
        for key in amplified.stats:
            point = _divided(raw.get(key, 0), amplified.divisor)  # (a fifth of the untiered base, a whole number, as the client divides: toward zero)
            if point:
                heroic[key] = point
        if amplified.haste and raw.get("HASTE", 0) > 0:
            haste += amplified.haste

    raw_sv = item["sv"]
    unknown = sorted(set(raw_sv) - set(SV_KEYS))
    if unknown:
        raise ValueError(f"item {item['key']}: unknown resist {unknown[0]!r}")
    sv = {key: value for key in SV_KEYS if raw_sv.get(key) and (value := _scaled(raw_sv[key], n))}

    slots = frozenset(item["slots"])
    is_shield = _is_shield(item, slots)
    weapon = None
    raw_weapon = item["weapon"]
    if raw_weapon is not None and not is_shield and raw_weapon["dmg"] is not None and raw_weapon["delay"] is not None:
        dmg = raw_weapon["dmg"]
        if dmg > 0:
            dmg += dmg * n * pct // 100
            if amplified is not None and amplified.damage:
                dmg += (2 * raw_weapon["dmg"] + amplified.damage) // (2 * amplified.damage)  # (the untiered damage over the divisor, rounded half up: the client's int(x * 0.2 + 0.5) for 5)
        skill = raw_weapon["skill"]
        weapon = WeaponVec(skill, dmg, raw_weapon["delay"], counted_bonus(raw_weapon["bonus"], rules), _two_handed(skill))

    try:
        races = _races(item.get("races"))
    except ValueError as error:
        raise ValueError(f"item {item['key']}: {error}") from None

    weight10, weight_known = _weight10(item["weight"], n, rule.floor10, rule.weight_pct)
    return ItemVec(
        key=item["key"],
        name=item["name"],
        slots=slots,
        classes=frozenset(CLASS_CODES) if "ALL" in item["classes"] else frozenset(item["classes"]),
        deity=None if item["deity"] is None else frozenset(item["deity"]),
        lore="lore" in item["flags"],
        stats=stats,
        sv=sv,
        haste=haste,
        weight10=weight10,
        weapon=weapon,
        is_shield=is_shield,
        tier=n,
        weight_known=weight_known,
        races=races,
        heroic=heroic,
    )
