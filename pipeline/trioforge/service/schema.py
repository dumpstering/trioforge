"""The request and the answer of the best-kit service, with the limits the browser's protocol has.

A request is what the page asks of the browser's engine when a visitor changes a setting (``engine/protocol.js``: the scenario, the tier, the weights and the budget), as one JSON object::

    {"trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4, "evidence": "wiki", "buffs": "group+haste",
     "reincarnations": 0, "backstab": null, "deity": null, "weights": {"multipliers": {"AC": 2}, "custom": {"ATK": 3}, "regenT": null},
     "budget_ms": 60000, "expect_release": "data-2026-11-24"}

``trio``, ``level``, ``race``, ``role``, ``setup``, ``tier``, ``evidence`` and ``buffs`` are required; the rest may be left out (no reincarnation, no backstab weapon, no deity, the role's own weights, the
longest budget, no release expected). The limits are the browser's: a trio of three class codes, a level from 1 to 100, short plain names, a tier from 0 to 11 (the syntax; the engine holds a request to the top tier of its own world), one of the eight buff keys, a whole number of
reincarnations from 0 to 49 (:data:`trioforge.model.reincarnation.MOST_ON_THE_PAGE`), a backstab requirement that is ``any`` or ``main`` and only for a trio with a Rogue, and weights of at most 32 entries a table whose
numbers are zero or at least 0.000001 in size with at most six significant digits (so that the exact value of the answer stays short), within what the rules take (a slider at x0.5, x1 or x2, a custom weight from
0 to 1000, a regen window from 0 to 60 minutes). ``budget_ms`` is at most 60,000. A whole number may be written with a point (``4.0``), as the browser reads it; a bool is never a number.

Anything else is refused with a :class:`RequestError` whose ``code`` is stable (:data:`CODES`; ``status`` is the HTTP status it has) and whose ``message`` is a fixed sentence that repeats nothing of the request: there is
no traceback and no echo of the body. A field that is not in the protocol is ``bad-request``; a bad or missing value is ``bad-<field>``.

The answer (:class:`Answer`) has the fields of the service's description: the ``versions`` it was made under, the store ``key`` (:func:`store_key`), whether it was ``solved``, the solver's ``status``, ``proven`` and ``label``,
the exact value ``F`` as a reduced ``"p/q"`` text and as a number, the ``kit`` as 22 idents ``key@tier``, the optional ``buffs``, the haste the kit counts, its ``totals``, ``stats`` (for a player who has reincarnated) and the
time it took. The part of the key that names the weights is the text the browser makes for the same weights (``weightsKey`` of ``engine/bestkit.js``): :func:`weights_key`.

The kit of a visitor has its own request (:class:`KitRequest`, :func:`parse_kit_request`): the value of a kit, its best buffs and its exchange rates (``POST /v1/kit/value``) and the order in which to spend motes on it
(``POST /v1/kit/motes``). It has no budget (a kit is quick) and no store key (a kit is a visitor's gear: nothing of it is kept).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from trioforge.model import reincarnation, roles, tiers, weapons
from trioforge.model.buffs import ALL_BUFF_SETS, HASTE_SUFFIX
from trioforge.scope import DEFAULT_TOP

__all__ = [
    "CODES",
    "HELD_FIELD",
    "STATUS",
    "WORDS",
    "Answer",
    "BestKitRequest",
    "KitRequest",
    "RequestError",
    "UpgradeRequest",
    "Weights",
    "encode",
    "js_number",
    "key_document",
    "parse_body",
    "parse_kit_body",
    "parse_kit_request",
    "parse_request",
    "parse_upgrade_body",
    "parse_upgrade_request",
    "parse_weights",
    "store_key",
    "weights_key",
]

# ---- the limits ---------------------------------------------------------------------------------------------------------------

MAX_LEVEL = 100
#: the ceiling of a tier in a request: the highest top tier any world has (``trioforge.rules.TOP_TIER_CEILING``, which a test holds this to). The syntax of a request takes a tier to here; the engine refuses a tier above the top tier of
#: its own world (:func:`trioforge.service.engine.check_tiers`: 10 for a world whose rules say none, 11 where they say so), with the words of that top (:func:`tier_words`)
MAX_TIER = 11
MOST_REINCARNATIONS = reincarnation.MOST_ON_THE_PAGE
MAX_BUDGET_MS = 60_000
#: the longest a job waits for a worker, in seconds (``ServiceSettings.max_wait_s``): with the longest job, ``MAX_BUDGET_MS`` and the 5 seconds a worker has past it (``WorkerPool.HARD_EXTRA_S``), it makes the 85 seconds the
#: service has for any request: 20 + 60 + 5 = 85. The page gives a best kit and an Upgrade all of that and 5 seconds more to carry the answer (``jobLimitMs`` of ``static/remote/service.js``): 20 + 60 + 5 + 5 = 90, so a full pool reads as ``busy``
MAX_WAIT_S = 20.0
#: the longest a kit job waits for a worker, in seconds (``ServiceSettings.kit_max_wait_s``; past it the answer is ``busy``): a kit is short, so a full pool says so soon. The longest a kit takes is this, ``KIT_BUDGET_S`` of
#: ``service/app.py`` and the 5 seconds a worker has past it (``WorkerPool.HARD_EXTRA_S``): 5 + 20 + 5 = 30 seconds, and the page gives a kit ``KIT_LIMIT_MS`` of ``static/remote/kitvalue.js``, 30 and 5 more to carry the answer: 35
KIT_MAX_WAIT_S = 5.0
MAX_NAME_LENGTH = 40
MAX_WEIGHT_ENTRIES = 32
#: the finest numbers a weight may carry (``WEIGHT_FLOOR`` and ``WEIGHT_DIGITS`` of ``engine/protocol.js``): zero, or at least this in size and of at most this many significant digits
WEIGHT_FLOOR = 1e-6
WEIGHT_DIGITS = 6
MAX_BODY_BYTES = 16 * 1024
#: the body of an Upgrade request holds the owned items, up to a thousand idents of 30 bytes or so
MAX_UPGRADE_BODY_BYTES = 128 * 1024
UPGRADE_MODES = ("farm-path", "best-sets", "every-slot")
MAX_OWNED = 1000
MAX_OWNED_COUNT = 99
MAX_STEPS = 8
BEST_SET_SIZES = (2, 3)
MAX_SWAPS = 10
DEFAULT_SWAPS = 3
KIT_PLACES = 22
MAX_BUFF_IDS = 1000
MAX_IDENT_LENGTH = 110
#: the key of an item of the item table (the pattern of the catalog's schema and of engine/protocol.js: a page id has no zero in front, so that w07 is not another way of writing w7), and an ident: the key, @, a tier from 0 to 11 (:data:`MAX_TIER`)
ITEM_IDENT = re.compile(r"(?:w[1-9][0-9]{0,14}|r[a-z0-9][a-z0-9-]{0,99})@(?:0|[1-9]|1[01])")
SCENARIO_FIELDS = ("race", "role", "buffs", "evidence", "setup", "deity", "reincarnations", "reincarnations_55")
UPGRADE_COMMON = ("mode", "trio", "level", "budget_ms", "expect_release", "scenario", "owned", "tier_mode", "weights")
UPGRADE_FIELDS = {
    "farm-path": (*UPGRADE_COMMON, "steps"),
    "best-sets": (*UPGRADE_COMMON, "k"),
    "every-slot": (*UPGRADE_COMMON, "kit", "buffs", "limit"),
}
#: the value of a kit (``POST /v1/kit/value``): what is wanted of it, the fields each want reads, and the order of motes (``POST /v1/kit/motes``), which takes the fields of the view's own answers and a want of its own
KIT_WANTS = ("value", "best_buffs", "rates")
MAX_MOTES = 2**53 - 1
#: the sentence of a bad kit of the kit endpoints, which is not the one of Every slot (the code ``bad-kit`` has that one in :data:`WORDS`: a kit of owned items with the ids of its buffs)
KIT_WORDS = f"The kit is {KIT_PLACES} places, each empty or an item as key@tier (a tier from 0 to {MAX_TIER})."
#: the field of the first part of an Upgrade stream (Equip now, step 0, in every mode) that names the owned items the service left out because the held list keeps them out of every kit (``rules/held.json``): their item
#: keys (``w1234``, no tier), each once, in the order of the owned list. It is there only when some were left out, so that every answer that left nothing out is the answer it was; a page that does not know it ignores it,
#: and a page that knows it takes its absence as none (a service that is older). The owned items named are not in the answer's kit, and count toward no value
HELD_FIELD = "held"
KIT_VIEW = ("trio", "level", "race", "role", "buffs", "evidence", "kit", "deity", "reincarnations", "reincarnations_55", "expect_release")
KIT_FIELDS = {
    "value": ("want", *KIT_VIEW, "made_for"),
    "best_buffs": ("want", *KIT_VIEW, "setup", "weights"),
    "rates": ("want", *KIT_VIEW, "setup", "weights"),
    "motes": (*KIT_VIEW, "setup", "weights", "chosen", "motes"),
}
EVIDENCE = ("strict", "wiki")
BACKSTAB_MODES = weapons.BACKSTAB_MODES
KEY_VERSION = "k1"
FIELDS = ("trio", "level", "race", "role", "setup", "tier", "evidence", "buffs", "reincarnations", "reincarnations_55", "backstab", "deity", "weights", "budget_ms", "expect_release")
REQUIRED = ("trio", "level", "race", "role", "setup", "tier", "evidence", "buffs")
WEIGHT_OPTIONS = ("multipliers", "custom", "regenT")
TRIO = re.compile(r"[a-z]{3}-[a-z]{3}-[a-z]{3}")
#: a short name: plain letters and digits, space, plus, point, underscore and hyphen, not beginning with a sign (``SHORT_NAME`` of ``engine/protocol.js``)
SHORT_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 +._-]*")
RELEASE = re.compile(r"data-[0-9]{4}-[0-9]{2}-[0-9]{2}")
SAFE_FIELD = re.compile(r"[A-Za-z0-9_]{1,24}")

#: the stable codes of a refusal and the HTTP status of each
STATUS: dict[str, int] = {
    "bad-json": 400, "bad-request": 400, "bad-trio": 400, "bad-level": 400, "bad-race": 400, "bad-role": 400, "bad-setup": 400, "bad-tier": 400, "bad-evidence": 400, "bad-buffs": 400,
    "bad-reincarnations": 400, "bad-backstab": 400, "bad-deity": 400, "bad-weights": 400, "bad-budget": 400, "bad-expect-release": 400,
    "bad-mode": 400, "bad-scenario": 400, "bad-owned": 400, "unknown-item": 400, "bad-tier-mode": 400, "bad-steps": 400, "bad-k": 400, "bad-limit": 400, "bad-kit": 400,
    "bad-want": 400, "bad-made-for": 400, "bad-chosen": 400, "bad-motes": 400,
    "unknown-trio": 404, "unknown-level": 404, "release-changed": 409, "too-large": 413, "no-piercer": 422, "no-bow": 422, "bad-view": 400, "slow-body": 408, "forbidden": 403, "busy": 503, "timeout": 504, "internal": 500,
}  # fmt: skip
CODES = tuple(STATUS)

WORDS = {
    "bad-json": "The body is not one JSON object.",
    "bad-request": "The request is not what the protocol allows.",
    "bad-trio": "The trio is three class codes, such as pal-mnk-ber.",
    "bad-level": f"The level is a whole number from 1 to {MAX_LEVEL}.",
    "bad-race": "The race is a short name of plain letters and digits that the game has.",
    "bad-role": "The role is one the trio is offered.",
    "bad-setup": "The weapon setup is one the role plays.",
    "bad-tier": f"The tier is a whole number from 0 to {MAX_TIER}.",  # (the sentences that name a tier are made by tier_words for a world whose top is lower)
    "bad-evidence": "The evidence level is strict or wiki.",
    "bad-buffs": "The buffs are one of the eight buff keys.",
    "bad-reincarnations": f"The reincarnations are a whole number from 0 to {MOST_REINCARNATIONS}.",
    "bad-backstab": "The backstab weapon is any or main, and only for a trio with a Rogue.",
    "bad-deity": "The deity is a short name of plain letters and digits, or null.",
    "bad-weights": "The weights are not within what the protocol and the rules allow.",
    "bad-budget": f"The budget is a whole number of milliseconds from 1 to {MAX_BUDGET_MS}.",
    "bad-expect-release": "The release expected is a data release such as data-2026-11-24.",
    "bad-mode": "The mode is farm-path, best-sets or every-slot.",
    "bad-scenario": "The scenario is an object of a race, a role, a buff set, an evidence level and a weapon setup, and perhaps a deity and reincarnations.",
    "bad-owned": f"The owned items are at most {MAX_OWNED} entries of an ident (key@tier, a tier from 0 to {MAX_TIER}) and a count from 1 to {MAX_OWNED_COUNT}, no ident twice.",
    "unknown-item": "An owned item is not in the item table.",
    "bad-tier-mode": f"The tier mode is ready4, arrives with D from 0 to 4, or fixed with N from 0 to {MAX_TIER}.",
    "bad-steps": f"The steps of a farm path are a whole number from 1 to {MAX_STEPS}.",
    "bad-k": "The size of a best set is 2 or 3.",
    "bad-limit": f"The swaps of a place are a whole number from 1 to {MAX_SWAPS}.",
    "bad-kit": f"The kit is {KIT_PLACES} places, each empty or an owned item as often as it is owned, with the ids of its buffs, rising, both or neither.",
    "bad-want": "The want is value, best_buffs or rates.",
    "bad-made-for": "The marker of the Bow setup is ranged, or null.",
    "bad-chosen": f"The buffs held fixed are at most {MAX_BUFF_IDS} whole ids that rise, optional buffs of the set, none that exclude each other and no more than the set allows, or null.",
    "bad-motes": "The motes to spend are a whole number from 0, or null for every one that can be.",
    "unknown-trio": "The service has no such trio.",
    "unknown-level": "The service has no data for this level.",
    "release-changed": "The service now has another data release than the one expected.",
    "too-large": "The body is too large.",
    "no-piercer": "No piercing weapon that a Rogue can use fits where the backstab requirement counts one: pick another build.",
    "no-bow": "No bow among the owned items can be worn by this race and deity: the bow setup needs one.",
    "bad-view": "The choices of the request do not make a view the service can answer for.",
    "slow-body": "The body did not arrive in time.",
    "forbidden": "This call did not come through the site.",
    "busy": "The service is busy: ask again later.",
    "timeout": "The service did not finish this in time.",
    "internal": "The service could not answer this request.",
}


def tier_words(top: int) -> dict[str, str]:
    """The sentences of the refusals that name a tier (``bad-tier``, ``bad-owned``, ``bad-tier-mode`` and ``bad-kit`` of the kit endpoints, which is :data:`KIT_WORDS`), for a world whose top tier is ``top``: the ones of
    :data:`WORDS` and :data:`KIT_WORDS` when ``top`` is the ceiling, :data:`MAX_TIER`."""
    return {
        "bad-tier": WORDS["bad-tier"].replace(f"0 to {MAX_TIER}", f"0 to {top}"),
        "bad-owned": WORDS["bad-owned"].replace(f"0 to {MAX_TIER}", f"0 to {top}"),
        "bad-tier-mode": WORDS["bad-tier-mode"].replace(f"N from 0 to {MAX_TIER}", f"N from 0 to {top}"),
        "bad-kit": KIT_WORDS.replace(f"0 to {MAX_TIER}", f"0 to {top}"),
    }


#: every sentence of :func:`tier_words` for a world of ten tiers up to one of the ceiling: the only sentences about a request that the service sends back besides the fixed ones of :data:`WORDS` (they hold a number and nothing the request said)
TIER_SENTENCES = frozenset(text for top in range(DEFAULT_TOP, MAX_TIER + 1) for text in tier_words(top).values())


class RequestError(Exception):
    """A request the service refuses: ``code`` (one of :data:`CODES`), ``status`` (the HTTP status of the code), ``field`` (the request field it is about, or None) and ``message`` (a fixed sentence)."""

    def __init__(self, code: str, field: str | None = None, message: str | None = None) -> None:
        self.code = code
        self.status = STATUS[code]
        self.field = field
        self.message = message or WORDS[code]
        super().__init__(f"{code}: {self.message}")


# ---- reading numbers ----------------------------------------------------------------------------------------------------------


def _whole(value: Any, low: int, high: int) -> int | None:
    """``value`` as a whole number from ``low`` to ``high``, as the browser reads one (``4.0`` is 4; a bool, text and null are none), or None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float):
        if not math.isfinite(value) or not value.is_integer():
            return None
        value = int(value)
    return value if low <= value <= high else None


def _short_name(value: Any) -> str | None:
    if isinstance(value, str) and 0 < len(value) <= MAX_NAME_LENGTH and SHORT_NAME.fullmatch(value):
        return value
    return None


def _legal_weight(value: Any) -> bool:
    """Whether a number may be in the weights of a request: finite, and zero or at least :data:`WEIGHT_FLOOR` in size with at most :data:`WEIGHT_DIGITS` significant digits (``isLegalWeightNumber`` of the protocol)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        number = float(value)
    except OverflowError:
        return False
    if not math.isfinite(number):
        return False
    if number == 0:
        return True
    return abs(number) >= WEIGHT_FLOOR and float(f"{number:.{WEIGHT_DIGITS}g}") == number


# ---- the weights --------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Weights:
    """The weights of a request: the slider positions by group, the custom weights by name and the regen window in minutes (None: the role's own)."""

    multipliers: Mapping[str, int | float] = field(default_factory=dict)
    custom: Mapping[str, int | float] = field(default_factory=dict)
    regen_t: int | float | None = None

    @property
    def is_own(self) -> bool:
        """Whether they are the role's own weights: every slider at x1, no custom weight and no window (``weightsAreOwn`` of ``engine/view.js``)."""
        return all(position == 1 for position in self.multipliers.values()) and not self.custom and self.regen_t is None


def parse_weights(raw: Any) -> Weights:
    """The :class:`Weights` of the ``weights`` of a request; a :class:`RequestError` ``bad-weights`` for anything outside the limits (see the module docstring)."""

    def bad() -> RequestError:
        return RequestError("bad-weights", "weights")

    if not isinstance(raw, dict) or set(raw) - set(WEIGHT_OPTIONS):
        raise bad()
    tables: dict[str, dict[str, int | float]] = {}
    for option, names, allowed in (("multipliers", roles.WEIGHT_GROUPS, roles.MULTIPLIERS), ("custom", (*roles.CUSTOM_KEYS, "SV"), None)):
        table = raw.get(option, {})
        if not isinstance(table, dict) or len(table) > MAX_WEIGHT_ENTRIES:
            raise bad()
        made: dict[str, int | float] = {}
        for name, value in table.items():
            if _short_name(name) is None or name not in names or not _legal_weight(value):
                raise bad()
            if allowed is not None and value not in allowed:  # (a slider has three positions: x0.5, x1 and x2)
                raise bad()
            if allowed is None and not 0 <= value <= roles.CUSTOM_MAX:
                raise bad()
            made[name] = value
        tables[option] = made
    window = raw.get("regenT")
    if window is not None and (not _legal_weight(window) or not 0 <= window <= roles.REGEN_T_MAX):
        raise bad()
    return Weights(tables["multipliers"], tables["custom"], window)


def js_number(value: int | float) -> str:
    """A number as JavaScript prints it (``String(number)``, as ``JSON.stringify`` does): ``2`` for 2.0 and ``0.000001`` for 1e-06, with no exponent in the range the weights have."""
    if isinstance(value, int):
        return str(value)
    if value == int(value) and abs(value) < 1e21:
        return str(int(value))
    text = repr(float(value))
    return format(Decimal(text), "f") if "e" in text else text


def weights_key(weights: Weights | None) -> str | None:
    """What names the weights of a request in the store key: None for the role's own, else the text ``weightsKey`` of ``engine/bestkit.js`` makes for the same weights, a JSON array of the
    slider table (a slider at x1 left out), the custom table and the window (null for none), each table a list of ``[name, number]`` sorted by name, with the numbers printed as JavaScript prints them."""
    if weights is None or weights.is_own:
        return None

    def table(values: Mapping[str, int | float], drop_ones: bool = False) -> str:
        pairs = [(name, values[name]) for name in sorted(values) if not (drop_ones and values[name] == 1)]
        return "[" + ",".join(f"[{json.dumps(name)},{js_number(number)}]" for name, number in pairs) + "]"

    window = "null" if weights.regen_t is None else js_number(weights.regen_t)
    return f"[{table(weights.multipliers, True)},{table(weights.custom)},{window}]"


# ---- the request --------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class BestKitRequest:
    """A request for the best kit of a view, inside the limits (:func:`parse_request`)."""

    trio: str
    level: int
    race: str
    role: str
    setup: str
    tier: int
    evidence: str
    buffs: str
    reincarnations: int = 0
    reincarnations_55: int = 0
    backstab: str | None = None
    deity: str | None = None
    weights: Weights | None = None
    budget_ms: int = MAX_BUDGET_MS
    expect_release: str | None = None

    def to_document(self) -> dict[str, Any]:
        """The request as the JSON object it was read from (every field, the ones that were left out with their defaults): what is sent to a worker, which reads it as it reads any request."""
        weights = None if self.weights is None else {"multipliers": dict(self.weights.multipliers), "custom": dict(self.weights.custom), "regenT": self.weights.regen_t}
        return {
            "trio": self.trio, "level": self.level, "race": self.race, "role": self.role, "setup": self.setup, "tier": self.tier, "evidence": self.evidence, "buffs": self.buffs,
            "reincarnations": self.reincarnations, "reincarnations_55": self.reincarnations_55, "backstab": self.backstab, "deity": self.deity, "weights": weights, "budget_ms": self.budget_ms, "expect_release": self.expect_release,
        }  # fmt: skip

    @property
    def spell_haste(self) -> bool:
        """Whether the buff key is the twin that keeps the haste of the spells (``group+haste``)."""
        return self.buffs.endswith(HASTE_SUFFIX)

    @property
    def buff_set(self) -> str:
        """The buff set of the key, without its twin's suffix."""
        return self.buffs.removesuffix(HASTE_SUFFIX)


def _safe(name: Any) -> str:
    return name if isinstance(name, str) and SAFE_FIELD.fullmatch(name) else "?"


def parse_request(document: Any) -> BestKitRequest:
    """The :class:`BestKitRequest` of a parsed JSON document, or a :class:`RequestError` (see the module docstring for every limit)."""
    if not isinstance(document, dict):
        raise RequestError("bad-request")
    unknown = sorted(str(name) for name in document if name not in FIELDS)
    if unknown:
        raise RequestError("bad-request", None, f"The request has a field that is not allowed ({_safe(unknown[0])}).")
    for name in REQUIRED:
        if name not in document:
            raise RequestError(f"bad-{name}", name, f"The request has no {name}.")

    trio = document["trio"]
    if not (isinstance(trio, str) and TRIO.fullmatch(trio)):
        raise RequestError("bad-trio", "trio")
    level = _whole(document["level"], 1, MAX_LEVEL)
    if level is None:
        raise RequestError("bad-level", "level")
    race, role = _short_name(document["race"]), document["role"]
    if race is None:
        raise RequestError("bad-race", "race")
    if role not in roles.ROLES:
        raise RequestError("bad-role", "role")
    setup = document["setup"]
    if setup not in weapons.SETUPS:
        raise RequestError("bad-setup", "setup")
    tier = _whole(document["tier"], 0, MAX_TIER)
    if tier is None:
        raise RequestError("bad-tier", "tier")
    if document["evidence"] not in EVIDENCE:
        raise RequestError("bad-evidence", "evidence")
    if document["buffs"] not in ALL_BUFF_SETS:
        raise RequestError("bad-buffs", "buffs")
    reincarnations = _whole(document.get("reincarnations", 0), 0, MOST_REINCARNATIONS)
    if reincarnations is None:
        raise RequestError("bad-reincarnations", "reincarnations")
    reincarnations_55 = _whole(document.get("reincarnations_55", 0), 0, MOST_REINCARNATIONS)  # (the ones done at level 55: 11 points of cap each)
    if reincarnations_55 is None:
        raise RequestError("bad-reincarnations", "reincarnations_55")
    backstab = document.get("backstab")
    if backstab is not None and (backstab not in BACKSTAB_MODES or "rog" not in trio.split("-")):  # (the predicate is about the items a Rogue can use)
        raise RequestError("bad-backstab", "backstab")
    deity = document.get("deity")
    if deity is not None and _short_name(deity) is None:
        raise RequestError("bad-deity", "deity")
    weights = None if document.get("weights") is None else parse_weights(document["weights"])
    budget = _whole(document.get("budget_ms", MAX_BUDGET_MS), 1, MAX_BUDGET_MS)
    if budget is None:
        raise RequestError("bad-budget", "budget_ms")
    expected = document.get("expect_release")
    if expected is not None and not (isinstance(expected, str) and RELEASE.fullmatch(expected)):
        raise RequestError("bad-expect-release", "expect_release")
    return BestKitRequest(
        trio=trio, level=level, race=race, role=role, setup=setup, tier=tier, evidence=document["evidence"], buffs=document["buffs"], reincarnations=reincarnations, reincarnations_55=reincarnations_55,
        backstab=backstab, deity=deity, weights=weights, budget_ms=budget, expect_release=expected,
    )  # fmt: skip


def _no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    made: dict[str, Any] = {}
    for name, value in pairs:
        if name in made:
            raise ValueError("a key twice in one object")
        made[name] = value
    return made


def _constant(name: str) -> float:
    return {"NaN": math.nan, "Infinity": math.inf, "-Infinity": -math.inf}[name]  # (read as numbers, and every field that takes a number refuses them)


def _load(body: bytes, limit: int) -> Any:
    if len(body) > limit:
        raise RequestError("too-large")
    try:
        return json.loads(body.decode("utf-8"), object_pairs_hook=_no_duplicates, parse_constant=_constant)
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise RequestError("bad-json") from None


def parse_body(body: bytes) -> BestKitRequest:
    """The request in a body of UTF-8 JSON; ``bad-json`` for a body that is not one object of it (no duplicate key, no nesting past what the parser takes), ``too-large`` past :data:`MAX_BODY_BYTES`."""
    return parse_request(_load(body, MAX_BODY_BYTES))


# ---- the Upgrade request ----------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class UpgradeRequest:
    """A request for the Upgrade answers of a mode, inside the limits (:func:`parse_upgrade_request`): the farm path (``steps``), the best sets (``k``) or Every slot (``limit``, and perhaps a ``kit`` with the
    ``kit_buffs`` it is valued with: both None for the kit of Equip now)."""

    mode: str
    trio: str
    level: int
    race: str
    role: str
    setup: str
    evidence: str
    buffs: str
    owned: tuple[tuple[str, int], ...]
    tier_mode: Mapping[str, Any]
    deity: str | None = None
    reincarnations: int = 0
    reincarnations_55: int = 0
    steps: int | None = None
    k: int | None = None
    limit: int = DEFAULT_SWAPS
    kit: tuple[str | None, ...] | None = None
    kit_buffs: tuple[int, ...] | None = None
    weights: Weights | None = None
    budget_ms: int = MAX_BUDGET_MS
    expect_release: str | None = None

    def to_document(self) -> dict[str, Any]:
        """The request as the JSON object it was read from (the fields of its mode, and the ones that were left out with their defaults): what is sent to a worker, which reads it as it reads any request."""
        weights = None if self.weights is None else {"multipliers": dict(self.weights.multipliers), "custom": dict(self.weights.custom), "regenT": self.weights.regen_t}
        document: dict[str, Any] = {
            "mode": self.mode, "trio": self.trio, "level": self.level,
            "scenario": {"race": self.race, "role": self.role, "buffs": self.buffs, "evidence": self.evidence, "setup": self.setup, "deity": self.deity, "reincarnations": self.reincarnations, "reincarnations_55": self.reincarnations_55},
            "owned": [[name, count] for name, count in self.owned], "tier_mode": dict(self.tier_mode), "weights": weights, "budget_ms": self.budget_ms, "expect_release": self.expect_release,
        }  # fmt: skip
        if self.mode == "farm-path":
            document["steps"] = self.steps
        elif self.mode == "best-sets":
            document["k"] = self.k
        else:
            document["limit"] = self.limit
            if self.kit is not None:
                document["kit"], document["buffs"] = list(self.kit), list(self.kit_buffs or ())
        return document


def _owned(raw: Any) -> tuple[tuple[str, int], ...]:
    def bad() -> RequestError:
        return RequestError("bad-owned", "owned")

    if not isinstance(raw, list) or len(raw) > MAX_OWNED:
        raise bad()
    seen: set[str] = set()
    entries = []
    for entry in raw:
        if not isinstance(entry, list) or len(entry) != 2:
            raise bad()
        name, count = entry
        number = _whole(count, 1, MAX_OWNED_COUNT)
        if not (isinstance(name, str) and len(name) <= MAX_IDENT_LENGTH and ITEM_IDENT.fullmatch(name)) or number is None or name in seen:
            raise bad()
        seen.add(name)
        entries.append((name, number))
    return tuple(entries)


def _tier_mode(raw: Any) -> dict[str, Any]:
    def bad() -> RequestError:
        return RequestError("bad-tier-mode", "tier_mode")

    if not isinstance(raw, dict) or raw.get("mode") not in tiers.MODES:
        raise bad()
    mode = raw["mode"]
    field = {"arrives": "D", "fixed": "N"}.get(mode)
    if set(raw) - {"mode", *([field] if field else [])} or (field is not None and field not in raw):
        raise bad()
    if field is None:
        return {"mode": mode}
    number = _whole(raw[field], 0, tiers.MAX_DIFFICULTY if field == "D" else MAX_TIER)
    if number is None:
        raise bad()
    return {"mode": mode, field: number}


def _kit(document: Mapping[str, Any], owned: tuple[tuple[str, int], ...]) -> tuple[tuple[str | None, ...] | None, tuple[int, ...] | None]:
    """The kit of an Every slot request and the buffs it is valued with: both, or neither (null is as good as left out)."""
    raw_kit, raw_buffs = document.get("kit"), document.get("buffs")
    if raw_kit is None and raw_buffs is None:
        return None, None
    if raw_kit is None or raw_buffs is None:
        raise RequestError("bad-kit", "kit" if raw_kit is None else "buffs")
    if not isinstance(raw_kit, list) or len(raw_kit) != KIT_PLACES:
        raise RequestError("bad-kit", "kit")
    worn: dict[str, int] = {}
    for place in raw_kit:
        if place is None:
            continue
        if not (isinstance(place, str) and len(place) <= MAX_IDENT_LENGTH and ITEM_IDENT.fullmatch(place)):
            raise RequestError("bad-kit", "kit")
        worn[place] = worn.get(place, 0) + 1
    have = dict(owned)
    if any(times > have.get(name, 0) for name, times in worn.items()):  # (a kit wears what is owned, as often as it is owned)
        # an item that cannot be upgraded is owned, and worn, at +0 whatever tier is written, which only the engine's item table knows: here the kit is held to the copies of the keys it wears, and the engine to the items
        owned_keys: dict[str, int] = {}
        for name, count in owned:
            owned_keys[name.rpartition("@")[0]] = owned_keys.get(name.rpartition("@")[0], 0) + count
        worn_keys: dict[str, int] = {}
        for name, times in worn.items():
            worn_keys[name.rpartition("@")[0]] = worn_keys.get(name.rpartition("@")[0], 0) + times
        if any(times > owned_keys.get(key, 0) for key, times in worn_keys.items()):
            raise RequestError("bad-kit", "kit")
    if not isinstance(raw_buffs, list) or len(raw_buffs) > MAX_BUFF_IDS:
        raise RequestError("bad-kit", "buffs")
    ids = [_whole(buff, 0, 2**53 - 1) for buff in raw_buffs]
    if any(buff is None for buff in ids) or any(later <= earlier for earlier, later in zip(ids, ids[1:])):  # type: ignore[operator]
        raise RequestError("bad-kit", "buffs")
    return tuple(raw_kit), tuple(ids)  # type: ignore[arg-type]


def parse_upgrade_request(document: Any) -> UpgradeRequest:
    """The :class:`UpgradeRequest` of a parsed JSON document, or a :class:`RequestError` (see the module docstring of the tests for every limit: they are the browser's). The scenario is held to the limits of the
    best kit's, and a refusal for one of its fields names it ``scenario.<field>``."""
    if not isinstance(document, dict):
        raise RequestError("bad-request")
    mode = document.get("mode")
    if not (isinstance(mode, str) and mode in UPGRADE_MODES):
        raise RequestError("bad-mode", "mode")
    allowed = UPGRADE_FIELDS[mode]
    unknown = sorted(str(name) for name in document if name not in allowed)
    if unknown:
        raise RequestError("bad-request", None, f"The request has a field that is not allowed ({_safe(unknown[0])}).")
    scenario = document.get("scenario")
    if not isinstance(scenario, dict):
        raise RequestError("bad-scenario", "scenario")
    if "backstab" in scenario:
        raise RequestError("bad-backstab", "scenario.backstab", "Only the best kit can ask for a backstab weapon.")
    strange = sorted(str(name) for name in scenario if name not in SCENARIO_FIELDS)
    if strange:
        raise RequestError("bad-scenario", "scenario", f"The scenario has a field that is not allowed ({_safe(strange[0])}).")
    flat: dict[str, Any] = {"tier": 0, **scenario}
    for name in ("trio", "level", "weights", "budget_ms", "expect_release"):
        if name in document:
            flat[name] = document[name]
    try:
        base = parse_request(flat)  # (the scenario, the weights, the budget and the release are held to the limits of the best kit)
    except RequestError as error:
        if error.field in SCENARIO_FIELDS:
            raise RequestError(error.code, f"scenario.{error.field}", error.message) from None
        raise
    if "owned" not in document:
        raise RequestError("bad-owned", "owned", "The request has no owned.")
    owned = _owned(document["owned"])
    if "tier_mode" not in document:
        raise RequestError("bad-tier-mode", "tier_mode", "The request has no tier_mode.")
    tier_mode = _tier_mode(document["tier_mode"])
    steps = k = kit = kit_buffs = None
    limit = DEFAULT_SWAPS
    if mode == "farm-path":
        if "steps" not in document:
            raise RequestError("bad-steps", "steps", "The request has no steps.")
        steps = _whole(document["steps"], 1, MAX_STEPS)
        if steps is None:
            raise RequestError("bad-steps", "steps")
    elif mode == "best-sets":
        if "k" not in document:
            raise RequestError("bad-k", "k", "The request has no k.")
        k = _whole(document["k"], BEST_SET_SIZES[0], BEST_SET_SIZES[-1])
        if k is None:
            raise RequestError("bad-k", "k")
    else:
        limit_value = _whole(document.get("limit", DEFAULT_SWAPS), 1, MAX_SWAPS)
        if limit_value is None:
            raise RequestError("bad-limit", "limit")
        limit = limit_value
        kit, kit_buffs = _kit(document, owned)
    return UpgradeRequest(
        mode=mode, trio=base.trio, level=base.level, race=base.race, role=base.role, setup=base.setup, evidence=base.evidence, buffs=base.buffs, owned=owned, tier_mode=tier_mode,
        deity=base.deity, reincarnations=base.reincarnations, reincarnations_55=base.reincarnations_55, steps=steps, k=k, limit=limit, kit=kit, kit_buffs=kit_buffs, weights=base.weights, budget_ms=base.budget_ms,
        expect_release=base.expect_release,
    )  # fmt: skip


def parse_upgrade_body(body: bytes) -> UpgradeRequest:
    """The Upgrade request in a body of UTF-8 JSON (:func:`parse_body`, with the limit of :data:`MAX_UPGRADE_BODY_BYTES`: the owned items are in it)."""
    return parse_upgrade_request(_load(body, MAX_UPGRADE_BODY_BYTES))


# ---- the kit request ----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class KitRequest:
    """A request for the value of a kit (``want`` value, best_buffs or rates) or for the order of motes it can be spent on (``want`` motes), inside the limits (:func:`parse_kit_request`): the ``trio`` and ``level``, the
    view (``race``, ``role``, ``buffs``, ``evidence``, ``deity``, ``reincarnations``), the ``kit`` of 22 places (idents or None), and what the want reads: ``made_for`` (value), ``setup`` and ``weights`` (the others), and
    ``chosen`` buffs and ``motes`` (the order of motes; None: the best buffs of the kit, and every mote). A kit is a visitor's gear: nothing of it is kept."""

    want: str
    trio: str
    level: int
    race: str
    role: str
    buffs: str
    evidence: str
    kit: tuple[str | None, ...]
    deity: str | None = None
    reincarnations: int = 0
    reincarnations_55: int = 0
    setup: str | None = None
    weights: Weights | None = None
    made_for: str | None = None
    chosen: tuple[int, ...] | None = None
    motes: int | None = None
    expect_release: str | None = None

    def to_document(self) -> dict[str, Any]:
        """The request as the JSON object it was read from (the fields of its want, and the ones that were left out with their defaults): what is sent to a worker, which reads it as it reads any request. The order of
        motes has no ``want`` in its document."""
        weights = None if self.weights is None else {"multipliers": dict(self.weights.multipliers), "custom": dict(self.weights.custom), "regenT": self.weights.regen_t}
        document: dict[str, Any] = {
            "trio": self.trio, "level": self.level, "race": self.race, "role": self.role, "buffs": self.buffs, "evidence": self.evidence, "kit": list(self.kit), "deity": self.deity,
            "reincarnations": self.reincarnations, "reincarnations_55": self.reincarnations_55, "expect_release": self.expect_release,
        }  # fmt: skip
        if self.want == "value":
            return {"want": "value", **document, "made_for": self.made_for}
        document |= {"setup": self.setup, "weights": weights}
        if self.want == "motes":
            return {**document, "chosen": None if self.chosen is None else list(self.chosen), "motes": self.motes}
        return {"want": self.want, **document}


def _kit_places(raw: Any) -> tuple[str | None, ...]:
    """The 22 places of a kit as the idents of the items worn (None: nothing there); a ``bad-kit`` for anything else."""

    def bad() -> RequestError:
        return RequestError("bad-kit", "kit", KIT_WORDS)

    if not isinstance(raw, list) or len(raw) != KIT_PLACES:
        raise bad()
    for place in raw:
        if place is not None and not (isinstance(place, str) and len(place) <= MAX_IDENT_LENGTH and ITEM_IDENT.fullmatch(place)):
            raise bad()
    return tuple(raw)


def _chosen(raw: Any) -> tuple[int, ...] | None:
    """The ids of the buffs held fixed: None, or at most :data:`MAX_BUFF_IDS` whole ids that rise (the page's own order); a ``bad-chosen`` for anything else. Which buffs they are, and whether they can be on together, is for the data."""
    if raw is None:
        return None
    if not isinstance(raw, list) or len(raw) > MAX_BUFF_IDS:
        raise RequestError("bad-chosen", "chosen")
    ids = [_whole(buff, 0, MAX_MOTES) for buff in raw]
    if any(buff is None for buff in ids) or any(later <= earlier for earlier, later in zip(ids, ids[1:])):  # type: ignore[operator]
        raise RequestError("bad-chosen", "chosen")
    return tuple(ids)  # type: ignore[arg-type]


def parse_kit_request(document: Any, *, motes: bool = False) -> KitRequest:
    """The :class:`KitRequest` of a parsed JSON document, or a :class:`RequestError` (see the module docstring of the tests for every limit). The view is held to the limits of the best kit's. ``motes`` says the document is
    that of the order of motes, which has no ``want`` (and the others have one of :data:`KIT_WANTS`)."""
    if not isinstance(document, dict):
        raise RequestError("bad-request")
    want = "motes" if motes else document.get("want")
    if not motes and not (isinstance(want, str) and want in KIT_WANTS):
        raise RequestError("bad-want", "want")
    unknown = sorted(str(name) for name in document if name not in KIT_FIELDS[want])
    if unknown:
        raise RequestError("bad-request", None, f"The request has a field that is not allowed ({_safe(unknown[0])}).")
    shared = ("trio", "level", "race", "role", "buffs", "evidence", "deity", "reincarnations", "reincarnations_55", "expect_release", "weights", "setup")
    flat: dict[str, Any] = {"tier": 0, **{name: document[name] for name in shared if name in document}}
    if want == "value":
        flat["setup"] = "dw"  # (the setup is read from the kit's hands: the one place the limits of the view ask for one)
    base = parse_request(flat)
    kit = _kit_places(document.get("kit"))
    made_for = document.get("made_for")
    if made_for is not None and made_for != "ranged":
        raise RequestError("bad-made-for", "made_for")
    chosen = _chosen(document.get("chosen"))
    spend = document.get("motes")
    if spend is not None:
        spend = _whole(spend, 0, MAX_MOTES)
        if spend is None:
            raise RequestError("bad-motes", "motes")
    return KitRequest(
        want=want, trio=base.trio, level=base.level, race=base.race, role=base.role, buffs=base.buffs, evidence=base.evidence, kit=kit, deity=base.deity, reincarnations=base.reincarnations, reincarnations_55=base.reincarnations_55,
        setup=None if want == "value" else base.setup, weights=base.weights, made_for=made_for, chosen=chosen, motes=spend, expect_release=base.expect_release,
    )  # fmt: skip


def parse_kit_body(body: bytes, *, motes: bool = False) -> KitRequest:
    """The kit request in a body of UTF-8 JSON (:func:`parse_body`, with its limit: a kit is 22 idents)."""
    return parse_kit_request(_load(body, MAX_BODY_BYTES), motes=motes)


# ---- the store key ------------------------------------------------------------------------------------------------------------


def key_document(request: BestKitRequest, versions: Mapping[str, Any]) -> dict[str, Any]:
    """What identifies a kit, so that a stored answer is reusable by any visitor: the engine (the data release, the rules, the hash of the code and of the solver options in force, the HiGHS version, and that the tie
    stage is not used) and the view (the trio, level, race, role, setup, tier, evidence, buff set, whether the haste of the spells is kept, reincarnations, backstab, deity, weapon tier rate and
    :func:`weights_key`). The budget and the release expected are not in it: they do not change what the best kit is."""
    return {
        "engine": {name: versions[name] for name in ("data_release", "rules_version", "engine_hash", "highs")} | {"canonical": False},
        "trio": request.trio, "level": request.level, "race": request.race, "role": request.role, "setup": request.setup, "tier": request.tier,
        "evidence": request.evidence, "buffs": request.buff_set, "spell_haste": request.spell_haste, "reincarnations": request.reincarnations, **({"reincarnations_55": request.reincarnations_55} if request.reincarnations_55 else {}),
        "backstab": request.backstab, "deity": request.deity, "weapon_tier_rate": None, "weights": weights_key(request.weights),
    }  # fmt: skip


def store_key(request: BestKitRequest, versions: Mapping[str, Any]) -> str:
    """``k1:`` and the SHA-256 of the canonical JSON of :func:`key_document`."""
    text = json.dumps(key_document(request, versions), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return f"{KEY_VERSION}:{hashlib.sha256(text.encode('ascii')).hexdigest()}"


# ---- the answer ---------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Answer:
    """The answer to a request for the best kit. ``F`` is the exact value, a reduced ``"p/q"``; ``kit`` has 22 places, each ``"key@tier"`` or None; ``buffs`` are the ids of the optional buffs the kit is
    valued with; ``totals`` the whole numbers the page shows (by the names of ``precompute.shards.TOTALS_KEYS``); ``stats`` is None, or for a player who has reincarnated ``{"cap", "totals", "counted"}``
    (the cap of every attribute, and the total and what it counts as for each attribute in the evaluator's order). A kit that was not found (a solve that ran out of time with none, or no kit that meets the requirement) has
    no ``F``, ``kit``, ``totals`` or ``haste_assumed``."""

    versions: Mapping[str, str]
    key: str
    status: str
    proven: bool
    label: str | None
    setup: str
    F: str | None
    value: float | None
    kit: tuple[str | None, ...] | None
    buffs: tuple[int, ...]
    haste_assumed: int | None
    totals: Mapping[str, int] | None
    stats: Mapping[str, Any] | None
    elapsed_ms: int
    source: str = "solved"

    def to_dict(self) -> dict[str, Any]:
        return {
            "versions": dict(self.versions), "key": self.key, "source": self.source, "status": self.status, "proven": self.proven, "label": self.label, "setup": self.setup,
            "F": self.F, "value": self.value, "kit": None if self.kit is None else list(self.kit), "buffs": list(self.buffs), "haste_assumed": self.haste_assumed,
            "totals": None if self.totals is None else dict(self.totals), "stats": None if self.stats is None else dict(self.stats), "elapsed_ms": self.elapsed_ms,
        }  # fmt: skip


def encode(document: Any) -> bytes:
    """The bytes of a document as the service sends it: compact JSON, ASCII, in the order it was made in (the same document is the same bytes)."""
    return json.dumps(document, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")
