"""Everything the trio page and the page of an item say, as data the templates print.

The words and number formats here are repeated by the browser code (``static/format.js`` and ``static/trio.js``), which
rewrites parts of the page when a switch changes. ``tests-js/trio.test.mjs`` checks that the two agree, by re-rendering the
default view in the browser and comparing what the reader sees.

Numbers shown are whole: ``display_int`` rounds half up with one floating-point addition and a floor, the same two
operations the browser does, so both always print the same digit. Negative numbers use the true minus sign.
"""

from __future__ import annotations

import dataclasses
import functools
import json
import math
import re
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

from trioforge import rules as rules_module
from trioforge.classes import CLASS_CODES, CLASS_NAMES
from trioforge.data import races as races_module
from trioforge.model import weapons as weapons_module
from trioforge.site import art, data, reverse, zones
from trioforge.site import content
from trioforge.site.content import EQLT_NAME, SEALS, RuleBook, RuleView, eqlt_item_url, wiki_url

__all__ = [
    "ARROW_FRAGMENT_NOTE",
    "ARROW_MOTE_NOTE",
    "ARROW_UPGRADE_NOTE",
    "BEST_FOR_MAX",
    "BuffOption",
    "EVIDENCE_CODES",
    "EvidenceNote",
    "Fact",
    "HASTE_NOTE",
    "ITEM_BASE",
    "ITEM_NOTES",
    "NO_UPGRADE_ARRIVAL",
    "NEGATIVES_GROW_NOTE",
    "NEGATIVES_KIT_LINE",
    "NEGATIVES_MOTE_END",
    "NEGATIVES_UPGRADE_NOTE",
    "NO_UPGRADE_SENTENCE",
    "NO_UPGRADE_WHY",
    "NO_MELEE_LEAD",
    "NO_WEAPON_SCORE",
    "PRECOMPUTED_ONLY",
    "REINCARNATION_HINT",
    "ReincarnationBox",
    "STAB_HINT",
    "STAB_HINT_REMOTE",
    "EffectLine",
    "ItemPage",
    "ItemUse",
    "KitRow",
    "RACIALS_LICENCE_NAME",
    "RACIALS_LICENCE_URL",
    "RACIALS_PAGES",
    "RACIALS_SITE",
    "RaceCard",
    "RaceOption",
    "RacialRow",
    "SCORED_RACIALS",
    "BACKSTAB_PLACES",
    "SLOT_LABELS",
    "STAT_LABELS",
    "Part",
    "SourceLine",
    "TIERS",
    "TITLE_SUFFIX",
    "TRIO_DESCRIPTION_MAX",
    "TierRow",
    "TrioLink",
    "TrioPage",
    "UseTable",
    "Verdict",
    "WeaponOption",
    "WeaponTable",
    "aa_text",
    "arrival_label",
    "base_diff_text",
    "default_kit_keys",
    "description",
    "deity_text",
    "display_int",
    "endgame_label",
    "flip_text",
    "flips_more",
    "fmt_int",
    "fmt_percent",
    "fmt_signed",
    "gap_text",
    "has_wiki_page",
    "haste_chip",
    "haste_text",
    "full_sources",
    "item_href",
    "item_page",
    "item_use",
    "item_stat_text",
    "no_agility",
    "no_melee_roles",
    "negatives_places",
    "piercing_places",
    "race_options",
    "copies_to_reach",
    "reach_text",
    "robust_note",
    "role_note",
    "rule_ref",
    "tier_label",
    "tier_vecs",
    "tiers_of",
    "totals_diff_text",
    "trio_caps",
    "trio_name",
    "trio_page",
    "weakest",
    "weapon_options",
    "weapons_verdict",
    "caps_strip",
    "caps_table",
    "kit_facts",
    "why_text",
]

MINUS = "−"
EN_DASH = "–"
DASH = "—"

SLOT_LABELS: tuple[str, ...] = (
    "Head", "Face", "Ear 1", "Ear 2", "Neck", "Shoulders", "Arms", "Back", "Wrist 1", "Wrist 2", "Hands", "Finger 1",
    "Finger 2", "Chest", "Legs", "Feet", "Waist", "Range", "Any slot 1", "Any slot 2", "Main hand", "Off hand",
)  # fmt: skip
assert len(SLOT_LABELS) == data.KIT_SIZE
#: the places of a kit where a piercing weapon makes a backstab (the game asks for one in the primary hand, the secondary hand or an Any slot): the index of the place and how the line about the backstab
#: names it, in the order that line names them (the page code, trio.js, has the same table; a test holds the two equal)
BACKSTAB_PLACES = ((20, "main hand"), (21, "off hand"), (18, "Any slot 1"), (19, "Any slot 2"))
assert all(SLOT_LABELS[index].lower() == label.lower() for index, label in BACKSTAB_PLACES)

ROLE_LABELS = {
    "tank": "Tank", "shield": "Shield caster", "melee": "Melee damage", "ranged": "Archer", "castertank": "Caster tank", "caster": "Caster",
}
ROLE_HINTS = {
    "tank": "In front: armour class first, then hit points, haste and a weapon.",
    "shield": "A tank class that casts: a shield and armour class, then mana and resists.",
    "melee": "Damage first: attack, haste and dexterity, then hit points.",
    "ranged": "Damage from a bow first: attack, dexterity and haste, then hit points.",
    "castertank": "No tank class: armour class and a shield, mana as a second health bar.",
    "caster": "Mana first, for healing or nuking, with something else in front.",
}
#: what the page says by the build choice when the build shown scores no weapon damage and no haste (:func:`no_melee_roles`) and the trio is offered Melee damage, which does: the label of
#: that build and a full stop follow. It is in the markup of a page that opens on such a build (``role_note``), and the page code (trio.js has the same words) says it for any build the
#: visitor chooses, so that a page pays for it only where it opens on such a build
NO_MELEE_LEAD = "This build scores no weapon damage or haste. For that, choose "
#: the build the line points to: the one that scores weapon damage and haste in full (the page code names the same build)
WEAPON_ROLE = "melee"
#: what the page says of the bow setup, beside the range line: it is in the markup of a page whose first answer is the bow's and is made by the page code (trio.js has the
#: same words) when the bow setup is first shown, so that the markup of a trio page pays for the controls of the setup and for nothing else
BOW_NOTE = "In the Bow setup the range place holds a bow, scored on its own damage per delay, with no main-hand bonus; arrow damage is not counted."
#: the same note for results that count an arrow and a quiver (the bundle holds them in ``weapon_rules``: :func:`bow_words`): the first sentence, then the one that names the two rules, then the tip about the quiver. The page code (trio.js) has the same words
BOW_NOTE_SHOT = "In the Bow setup the range place holds a bow, scored on its shot per delay, with no main-hand bonus."
BOW_COUNTS = "The shot counts the assumed arrow and the quiver:"
BOW_TIP = "Keep it in your first bag slot: only the first quiver counts."
#: where the arrow has the tier of the bow (the rule ``archery.arrow`` says ``bow``): its words, `{name}` at the tier of the page's answer, and what stands after its link (the page code, trio.js, has the same words: a test holds them equal)
BOW_ARROW_AT_TIER = "{name} at the bow's tier ({damage} damage at {tier})"
BOW_ARROW_ENOUGH = "; one arrow is enough, arrows are not used up."
#: what a row of the table of runner-ups says when its slot has no swap: the page is made with it in those rows only, and the page code (trio.js has the same words) makes it where another view
#: leaves a slot without one, so that the 22 rows of a page do not each carry a hidden copy
NO_ALTERNATIVES = "No close alternatives"
SETUP_LABELS = {"1h-shield": "1H + shield", "2h": "Two-hander", "dw": "Dual wield", "stick": "Stat stick", "ranged": "Bow"}
SETUP_PHRASES = {"1h-shield": "1H + shield", "2h": "two-hander", "dw": "dual wield", "stick": "stat stick", "ranged": "bow"}
BUFF_LABELS = {"own": "Your own buffs", "group": "Common group buffs", "raid": "Full raid"}
BUFF_PHRASES = {"own": "your own buffs", "group": "common group buffs", "raid": "full raid buffs"}
#: what the Assumptions line calls a build that plays the Berserker stance (``stance.berserker``): the stance is one of the assumptions, in the folded line and under Weapons
STANCE_PHRASE = "Berserker stance"
#: the end of the key of a buff set that keeps the haste of the spells (the bundle's ``own+haste``; ``HASTE_SUFFIX`` of ``export/browser.py``)
HASTE_TWIN = "+haste"
#: the choices of the Buffs assumption: the two buff sets the precompute has answers for, and the raid, which the optimizer works out for the visitor (with an Enchanter in the group the
#: page code makes a fourth set of the two, "group+enchanter", a checkbox of its own)
BUFF_CHOICES = (*data.BUFFS, "raid")
#: the evidence levels of an item that have a page (wiki is the one level a release is built from, and no page words a level: the decision of 2026-10-19)
PAGE_LEVELS = ("strict", "wiki")
SEAL_ORDER = tuple(SEALS)  # the seals, the surest first: a figure made from several rules is as sure as the least sure of them
MAX_FLIPS = 3  # the notes of the open rules that could change the best race that the page shows; the rest are counted
SEAL_ICON = {key: f"i-{key}" for key in SEALS}
EMPTY_NAME = "Leave empty"
SPELL_RANK = "spell rank"
#: what the pages say of an item that cannot be upgraded (the tier rule ``never``): the "Arrives at" cell of its row on a trio page (no tier, no "+N"), the sentence of its own page and, by the source of the reason in the catalog
#: (``no_upgrade_source``), who says so. The page code of a trio page writes the same cell words (``NO_UPGRADE_ARRIVAL`` of ``format.js``, which a test holds to this one)
NO_UPGRADE_ARRIVAL = "Cannot be upgraded"
NO_UPGRADE_SENTENCE = "Cannot be upgraded: it stays at +0."
NO_UPGRADE_WHY = {
    "eqlegendstools": "EQ Legends Tools says so on its page of the item.",
    "wiki": "The wiki says so on its page of the item.",
    "hand-list": "A list this site keeps says so.",
}
#: what the pages say of an item whose negative stats grow with its tier (the catalog field ``negatives``, the rule ``tier.negatives_grow``): the note under its table of stats, and the line under a kit that wears
#: one (``{item}`` its name, ``{tier}`` the tier the kit's numbers are made at: the page code of a trio page writes the same line, ``NEGATIVES_KIT`` of ``format.js``, which a test holds to this one)
NEGATIVES_GROW_NOTE = "This item's negative stats grow with its tier."
NEGATIVES_KIT_LINE = "{item} costs more the higher it goes: its negative stats are counted at {tier}."
#: and what the Upgrade section says of one the visitor owns, or the answer wears or offers (``GROW_NOTE`` of ``ui/upgrade-answer.js``), and what the list of motes says of one it leaves below +10 (``GROW_END`` of ``ui/motes.js``)
NEGATIVES_UPGRADE_NOTE = "{item} is valued at the tier shown. Raising it makes its negative stats larger, so a raise can cost value; a step that would cost is not listed."
NEGATIVES_MOTE_END = "{item} stays at {tier}: another tier would gain nothing or cost more than it gives."
#: what the Upgrade section and the list of motes say of the assumed arrow where it has the tier of the bow (``UPGRADE_NOTE``, ``FRAGMENT_NOTE`` and ``MOTE_NOTE`` of ``ui/arrow-words.js``; a test holds the words equal): the first with the arrow's
#: name, the damage it has at the top tier and the damage at +0, the second with the damage at the tier below the top and at the top, where that tier is a step of its own (a Void Fragment), the third for a kit that shoots a bow
ARROW_UPGRADE_NOTE = "The shot counts a {name} at the tier of your bow. If your arrow is lower, the shot is weaker than shown (at +{top}: {high} damage against {low} for an arrow at +0)."
ARROW_FRAGMENT_NOTE = "The arrow needs its own Void Fragment for the last tier; at +{below} it has {before} damage and not {after}."
ARROW_MOTE_NOTE = "A step on the bow counts the arrow at the bow's new tier. The arrow is an item of its own: bring it up with the bow. Its motes are not in this list."
#: where the pages of the items are (``/item/<key>/``); the page code of a trio page links the names it paints by the same base (the ``data-items`` of the page)
ITEM_BASE = "/item/"
#: where the files of the section Effects to exalt are: the shared one, and the one of the trio (the page code fetches them once the page has shown, or when the section is opened)
EXALT_EFFECTS = "/data/effects.json"
EXALT_TRIO = "/data/{slug}/exalt.json"

#: the pieces of the default weapons the page names in a search-result description, most telling first
_DESCRIPTION_SLOTS = (20, 13, 0)


# ---- numbers and wording the browser code repeats ---------------------------------------------------------------------------


def display_int(value: float) -> int:
    """Round half up (toward plus infinity): one addition and a floor, exactly what the browser does."""
    return math.floor(value + 0.5)


def fmt_int(number: int) -> str:
    text = f"{abs(number):,}"
    return MINUS + text if number < 0 else text


def fmt_signed(number: int) -> str:
    """``+7,770``, ``0`` or ``−1,234``."""
    return "+" + fmt_int(number) if number > 0 else fmt_int(number)


def tier_label(tier: int) -> str:
    return f"+{tier}"


def endgame_label(tier: int, top: int) -> str:
    """The longer label of a tier in the switch of a trio page: the top tier of the world (``top``) is the endgame."""
    return tier_label(tier) + (" (endgame)" if tier == top else "")


def tiers_of(rules: Any) -> tuple[int, ...]:
    """Every tier an item has in the world of ``rules``, +0 to its top tier (:func:`trioforge.rules.top_tier`): the tiers an item page shows."""
    return tuple(range(rules_module.top_tier(rules) + 1))


def stance_sentence(stance: Mapping[str, Any], *, bow: bool = False, quiver: bool = True) -> str:
    """What the page says of the Berserker stance the Melee build plays, in plain words: the factor of the swing (the rule's own number), that it is applied after the haste cap, on top of whatever haste counts
    (the haste note says what counts: worn haste with a spell up is only what the cap leaves, so this sentence does not call it uncapped), and what agility stops giving (said only when the stance's
    share of agility is not all of it). ``bow`` is the sentence of the bow setup, to which the factor applies as well, in the client's timer before the quiver's cut (``quiver``: the results count a quiver; a page of results that count none, the frozen world's, names none). The page code has no copy of either sentence: it shows or hides the one that fits the setup."""
    factor = f"{float(stance['swing_factor']):g}"
    share = float(stance["agi_share"])  # (what counts of the agility in the sheet armor class and the evasion: 0 under the client's stance)
    if share >= 1:
        agility = ""
    elif share <= 0:
        agility = ", and agility gives no armor class or evasion"
    else:
        agility = f", and only {share:.0%} of agility counts toward armor class and evasion"
    if bow:  # (the client's timer applies the factor to a bow's shot as to every weapon, and no shot is faster than the game allows; the page gives that floor in no figure, which would name a rule it does not link)
        before = "applied before the quiver's cut and " if quiver else ""
        return f"The Berserker stance is on: the bow's shot is faster too, {before}never faster than the game allows{agility}."
    return f"The Berserker stance is on: the weapons swing {factor} times as fast, applied after the haste cap and on top of whatever haste counts{agility}."


#: the one line under the select of the backstab weapon (a trio with a Rogue): what the game asks for (in the places the line about the backstab under the kit names), and that a choice is worked out in the browser
STAB_HINT = "Backstab needs a piercing weapon that a Rogue can use, in the main hand, the off hand or an Any slot. Choosing one works the kit out in your browser."
#: the same line in a remote build (``--engine remote``), where the kit is worked out by the kit service and not in the browser
STAB_HINT_REMOTE = "Backstab needs a piercing weapon that a Rogue can use, in the main hand, the off hand or an Any slot. Choosing one works the kit out on TrioForge's server."

#: the one line under the select of the reincarnations (the browser code says the cap of a count where this has none: a count above 0 has its own words there, ``reincNote`` of ``trio.js``)
#: The numbers are in words: a figure written in digits on the trio page names a rule of ``rules.json`` that the page links with its seal (a test holds that), and the rule of the reincarnations is not in that file yet.
REINCARNATION_HINT = "Each reincarnation of a full trio raises the cap of every attribute (STR, STA, AGI, DEX, WIS, INT, CHA) by ten at level fifty and by eleven at level fifty-five, as a developer has stated; past the cap an attribute counts for a fifth."


def reincarnation_box() -> ReincarnationBox:
    """The select of the reincarnations, from the rule of the model (``trioforge.model.reincarnation`` and the hard cap of ``formulas``). It links no rule of ``rules.json``: the rule of the
    reincarnations enters that file with the next data release (a change of the file under the released version is not allowed, and another version refuses the released results)."""
    from trioforge.model import formulas, reincarnation

    return ReincarnationBox(
        cap=formulas.STAT_CAP,
        step=reincarnation.CAP_PER_REINCARNATION,
        step_55=reincarnation.CAP_PER_REINCARNATION_AT_55,
        limit=reincarnation.CAP_LIMIT,
        hint=REINCARNATION_HINT,
    )


def no_melee_roles(rules: Any) -> frozenset[str]:
    """The builds that score no weapon damage and no haste: a weapon factor of 0 (``roles.weapon_factor``) and a haste weight of 0 in the build's template (``roles.templates``; the Archer's
    is the Melee template's, with factors on two other stats). The rules say which; the page has no list of its own. ``rules`` is the rules the model reads (``trioforge.rules.load``)."""
    from trioforge.model import roles

    templates = rules.get("roles.templates")
    return frozenset(
        role for role in ROLE_LABELS
        if roles.weapon_factor(rules, role) == 0 and templates["melee" if role == "ranged" else role]["HASTE"] == 0
    )  # fmt: skip


def no_agility(stance: Mapping[str, Any] | None) -> bool:
    """Whether a stance (the bundle's ``stance`` of a build: None, or ``{"swing_factor", "agi_share"}``) gives agility no share in the armor class and the evasion, as the Berserker stance does
    (``stance.berserker``): then the page's note that armor class also counts the evasion that agility gives is untrue for the build, and its radio is marked ``data-noagi``."""
    return stance is not None and float(stance["agi_share"]) <= 0


def role_note(role: str, offered: Sequence[str], no_melee: Collection[str]) -> str:
    """What the page says by the build choice for the build it opens on: where that build scores no weapon damage and no haste and the trio is offered Melee damage, a line that
    points to it (:data:`NO_MELEE_LEAD` and the label of the build); else nothing."""
    if role not in no_melee or WEAPON_ROLE not in offered or WEAPON_ROLE in no_melee:
        return ""
    return NO_MELEE_LEAD + ROLE_LABELS[WEAPON_ROLE] + "."


def negatives_places(scenario: data.Scenario, grows: Collection[str]) -> tuple[str, ...]:
    """The places of the kit of ``scenario`` that hold an item whose negative stats grow with its tier (``grows``: the keys of those items), each written ``place:key``, in the order of the kit. An item that cannot be upgraded is
    left out: it stays at +0 in a kit of any tier, and nothing of it grows."""
    return tuple(f"{index}:{item.key}" for index, item in enumerate(scenario.kit) if item is not None and item.key in grows and item.tier_rule != "never")


def piercing_places(scenario: data.Scenario, piercer: Callable[[str], bool]) -> tuple[int, ...]:
    """The places of :data:`BACKSTAB_PLACES` of the kit of ``scenario`` that hold a piercing weapon that a Rogue can use (:func:`trioforge.site.data.is_rogue_piercer`), in the order of that table. ``piercer``
    says whether the item of a key is one (the build reads it from the item table)."""
    held = []
    for index, _ in BACKSTAB_PLACES:
        item = scenario.kit[index]
        if item is not None and piercer(item.key):
            held.append(index)
    return tuple(held)


def haste_text(percent: int) -> str:
    """The haste the weapons were scored at, as the Assumes line shows it."""
    return f"{percent}%"


def deity_text(names: tuple[str, ...] | None) -> str:
    """The badge of an item only some deities can use, as the pages and the browser code show it."""
    return "Needs deity: " + " or ".join(names) if names else ""


#: the tier whose step needs a Void Fragment of the Beyond, one for each item (``trioforge.model.tiers.FRAGMENT_TIER``, which a test holds this to; the module does not import the model's tiers, which the site build keeps out)
FRAGMENT_TIER = 11


def copies_to_reach(arrival: int, tier: int) -> int:
    """The copies that bring an item that arrives at ``arrival`` to ``tier``: the item itself and the copies that arrive at that tier and supply the rest, which is 1 plus ``copies_at_arrival`` of
    ``trioforge.model.tiers.cost_to_reach`` (the module does not import the model's tiers, so the arithmetic is written here and a test holds the two to each other for every arrival and tier). A copy that arrives at +k
    gives 2^k; tier N needs 2^N - 1 experience in all and an item at +M holds 2^M - 1, so the step needs 2^N - 2^M; the step into +11 holds its last point in a Void Fragment of the Beyond, which no copy gives, so
    an item that arrives at +0 is 2,047 copies there, not 2,048."""
    need = 2**tier - 2**arrival - (1 if arrival < FRAGMENT_TIER <= tier else 0)
    return 1 - (-need // 2**arrival)


def reach_text(arrival: int | None, tier: int) -> str:
    """What reaching ``tier`` costs for an item that arrives at ``arrival``: the copies of :func:`copies_to_reach` (a duplicate at +k gives 2^k of the 2^N needed). The step into +11 also needs a Void Fragment of the
    Beyond for each item (a raid drop), which no copy and no mote replaces, and the words say so: ``"128 copies and one Void Fragment of the Beyond to reach +11"``.
    A summoned item (no arrival tier) is made at its spell rank, so there is nothing to count."""
    if arrival is None or tier <= arrival:
        return ""
    copies = f"{fmt_int(copies_to_reach(arrival, tier))} copies"
    if tier >= FRAGMENT_TIER:
        return f"{copies} and one Void Fragment of the Beyond to reach {tier_label(tier)}"
    return f"{copies} to reach {tier_label(tier)}"


def arrival_label(arrival: int | None) -> str:
    """The "Arrives at" cell: a tier, or the spell rank of a summoned item."""
    return SPELL_RANK if arrival is None else tier_label(arrival)


def row_arrival(arrival: int | None, tier: int) -> str:
    """The "Arrives at" cell of a row of the kit table, which sits beside the tier the row is shown at: the tier the item arrives at, or the spell rank of a summoned item. When the row is shown at a tier below the
    one the item arrives at (a drop arrives at +4 at best, and the table may be at +0) the cell says what is true of both, so that it does not read as a contradiction: the tier the item arrives at, first (the cell of a phone is read after the words "Arrives at"), then the difficulty
    it comes from and the tier the stats are shown at: "+4 (from difficulty D4; stats shown at +0)". ``static/format.js`` ``arrivalRow`` says the same; a test runs it against this for every arrival and tier."""
    if arrival is None:
        return SPELL_RANK
    if tier < arrival:
        return f"{tier_label(arrival)} (from difficulty D{arrival}; stats shown at {tier_label(tier)})"
    return tier_label(arrival)


#: what the sheet armor class says when it is over its softcap, in words, so that the table does not read as an error (``static/format.js`` has the same, ``OVER_SOFTCAP``). No other total
#: has words of this kind: haste and the resists are counted up to their caps, so no total is past them, and the regeneration is counted as the gear's part up to its cap plus the buffs' part,
#: which has no cap, so a total past the gear cap is all counted
OVER_SOFTCAP = "over the softcap: the extra counts at a reduced rate"


def over_softcap_text(value: int, cap: int) -> str:
    """The same for the sheet armor class, whose cap is a softcap: past it the extra still counts, at a reduced rate."""
    return OVER_SOFTCAP if value > cap else ""


def flip_text(notes: Sequence[str]) -> str:
    """The first :data:`MAX_FLIPS` notes of what could change the best race, one after the other."""
    return "; ".join(notes[:MAX_FLIPS])


def flips_more(notes: Sequence[str]) -> int:
    """How many notes :func:`flip_text` leaves out."""
    return max(0, len(notes) - MAX_FLIPS)


def aa_text(rank: int, enhancement: bool, durability: int) -> str:
    """The AA choices of the default view, as the Assumes line words them."""
    return ", ".join(label for label, _ in _aa_labels(rank, enhancement, durability))


def _aa_labels(rank: int, enhancement: bool, durability: int) -> tuple[tuple[str, str], ...]:
    """``(words, rule id)`` for the three AA choices the model makes: Combat Stability by rank, Physical Enhancement, which a trio of casters only
    has only if the open rule says so, and Natural Durability by rank (the percent of the hit points that come from STA, which the HP model applies to every pool)."""
    return (
        (f"Combat Stability {rank}" if rank else "no Combat Stability", "ac.softcap.combat_stability_pct"),
        (
            "Physical Enhancement" if enhancement else "no Physical Enhancement",
            "ac.softcap.physical_enhancement_pct" if enhancement else "ac.softcap.pe_for_caster_only_trios",
        ),
        (f"Natural Durability {durability}" if durability else "no Natural Durability", "hp.natural_durability_pct"),
    )


def trio_name(trio: tuple[str, ...]) -> str:
    return " / ".join(CLASS_NAMES[code] for code in trio)


def item_href(key: str) -> str:
    """The address of the page of an item."""
    return f"{ITEM_BASE}{key}/"


# ---- races -----------------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RaceOption:
    code: str
    name: str
    legal: bool  # can a new character start as one of the trio's classes in this race?
    best: bool
    close: bool = False  # a race on the data's list of close races (``close_races`` of the defaults file: the creation-legal races within the rule ``defaults.race_close_pct`` of the best, the default first): the dropdown says it is close


def races_table(tables_root: Path | str) -> dict[str, Any]:
    """The races table (``rules/races.json``, as :func:`trioforge.data.races.load` reads it) of the folder ``tables_root``, which is laid out like the checkout: the one a build reads its tables from
    (:func:`trioforge.site.build.tables_root_of`). A root is always given: nothing here reads the races of the checkout by itself."""
    return races_module.load(Path(tables_root) / "rules" / "races.json")


def race_options(codes: list[str] | tuple[str, ...], *, trio: tuple[str, ...], best: str, table: Mapping[str, Any]) -> list[RaceOption]:
    """The races to offer: the best one first, then the others that can start the trio, then those that need an unlock. ``table`` is the races table (:func:`races_table`)."""
    options = []
    for code in codes:
        primaries = set(races_module.legal_primaries(code, data=table))
        options.append(RaceOption(code, races_module.RACE_NAMES[code], bool(primaries & set(trio)), code == best))
    return sorted(options, key=lambda o: (not o.best, not o.legal, o.name))


def close_percent(book: RuleBook) -> str:
    """The rule ``defaults.race_close_pct`` as the line words it ("1%"): the races within it of the best one are close, and the model scores no racial but the Iksar's AC, so a gap this small is not a ranking."""
    value = book.get("defaults.race_close_pct").value
    return f"{value}%"


# ---- what each race gets you ----------------------------------------------------------------------------------------------------

#: where the racial abilities are credited from: the wiki, its licence, and the part of the sources page that lists the pages and revisions (a test holds these equal to the build's)
RACIALS_SITE = "https://eqlwiki.com/"
RACIALS_LICENCE_NAME = "CC BY-SA 4.0"
RACIALS_LICENCE_URL = "https://creativecommons.org/licenses/by-sa/4.0/legalcode"
RACIALS_PAGES = "/sources/#races-box"
#: the racials the model scores, by race code and the name the wiki's page gives them, each with the rule that says how much. Every other racial is shown and not scored. The page refuses to
#: call one of these scored when the racials file has no racial of that name for the race: the wiki's wording changed, and the label would be about nothing
SCORED_RACIALS = {("IKS", "Increased Armor Class"): "race.iksar_ac_bonus"}
#: how many differences of totals a race's line names; the rest are counted
TOTALS_SHOWN = 5
#: the cards of the section: the best race and the closest of the races close to it; a page that has more says how many are left out (the list under the best-race line names them all)
MAX_RACE_CARDS = 6
#: the totals of a kit as a line of the page says them, in the order of the table of totals: (word, the field of the model's :class:`Totals`, the place in a tuple field or None)
_TOTAL_WORDS = (
    ("AC", "ac", None), ("HP", "hp", None), ("mana", "mana", None), ("endurance", "end", None), ("% haste", "haste", None), ("attack", "atk", None),
    ("magic resist", "resists", 0), ("fire resist", "resists", 1), ("cold resist", "resists", 2), ("disease resist", "resists", 3), ("poison resist", "resists", 4),
    ("HP regen", "regen", 0), ("mana regen", "regen", 1), ("endurance regen", "regen", 2),
)  # fmt: skip


def fmt_percent(diff: float, base: float) -> str:
    """A share as the page says it: whole hundredths of a percent, the size rounded half up (as :func:`display_int` does every figure) and the sign of ``diff`` (the true minus sign), and
    no sign for a share that rounds to nothing: ``−7.58%``, ``+0.50%``, ``0.00%``."""
    hundredths = display_int(abs(diff) / base * 10000)
    sign = "" if hundredths == 0 else MINUS if diff < 0 else "+"
    whole, part = divmod(hundredths, 100)
    return f"{sign}{whole}.{part:02d}%"


def gap_text(diff: float, best: float) -> str:
    """The gap of a race's value to the best race's (``diff`` is the race's minus the best's) in hit-point equivalents and as a share of the best: ``−813 (−7.58%)``. The size is rounded
    half up, so a gap of 812.5 reads 813, the margin the best-race line gives. A gap that rounds to nothing is ``the same``; with no best value above zero to share by there is no percent."""
    points = display_int(abs(diff))
    if best <= 0:
        return fmt_signed(-points if diff < 0 else points)
    percent = fmt_percent(diff, best)
    if points == 0 and percent == "0.00%":
        return "the same"
    sign = "" if points == 0 else MINUS if diff < 0 else "+"
    return f"{sign}{fmt_int(points)} ({percent})"


def _total_values(totals: data.Totals) -> list[int]:
    return [getattr(totals, field)[place] if place is not None else getattr(totals, field) for _, field, place in _TOTAL_WORDS]


def totals_diff_text(totals: data.Totals, best: data.Totals) -> str:
    """What a race's kit changes in the totals against the best race's, in words: the differences that are not zero, the largest first (the order of the table of totals on a tie), at most
    :data:`TOTALS_SHOWN` of them and a count of the rest: ``+118 mana, −40 HP, +12 AC``. ``no change`` when none differs."""
    diffs = [(word, mine - theirs) for (word, _, _), mine, theirs in zip(_TOTAL_WORDS, _total_values(totals), _total_values(best), strict=True) if mine != theirs]
    diffs.sort(key=lambda entry: -abs(entry[1]))  # (a stable sort: equal sizes stay in the order of the table)
    if not diffs:
        return "no change"
    shown = [f"{fmt_signed(diff)}{word}" if word.startswith("%") else f"{fmt_signed(diff)} {word}" for word, diff in diffs[:TOTALS_SHOWN]]
    if len(diffs) > TOTALS_SHOWN:
        shown.append(f"and {len(diffs) - TOTALS_SHOWN} more")
    return ", ".join(shown)


def base_diff_text(race: str, best: str, table: Mapping[str, Any]) -> str:
    """A race's starting stats against the best race's (the table of ``rules/races.json``: ``table``, from :func:`races_table`), in words: the differences that are not
    zero, the largest first and in the order of the stats on a tie: ``−22 STR, +13 AGI``. ``no change`` when none differs."""
    table = {entry["code"]: entry["base"] for entry in table["races"]}
    diffs = [(stat, table[race][stat] - table[best][stat]) for stat in races_module.STATS if table[race][stat] != table[best][stat]]
    diffs.sort(key=lambda entry: -abs(entry[1]))
    return ", ".join(f"{fmt_signed(diff)} {stat}" for stat, diff in diffs) if diffs else "no change"


@dataclass(frozen=True)
class RacialRow:
    """A racial ability of a race as its wiki page words it, and whether the model scores it (``scored_text`` says how much, from the rule ``rule``)."""

    name: str
    text: str  # the page's own sentence about it; empty when the page says no more than the name
    scored: bool
    scored_text: str = ""
    rule: RuleRef | None = None


@dataclass(frozen=True)
class RaceCard:
    """One race of the section "What each race gets you". ``versus``, ``totals`` and ``stats`` are empty for the best race, which the others are compared with."""

    code: str
    name: str
    tag: str  # "best race", "close to Ogre" or "runner-up" (never "in this view": the section describes the view the page was built for, and a switch changes the view shown)
    value: str  # F of its best setup in the default view, whole
    versus: str  # its gap to the best race's value, in hit-point equivalents (the intro says so) and as a share
    totals: str  # what its best kit's totals change against the best race's best kit's
    stats: str  # what its starting stats change against the best race's
    racials: tuple[RacialRow, ...]
    weapons: str = ""  # the setups of the two kits when the race's best setup is not the best race's ("Ogre: two-hander; Erudite: 1H + shield"): the totals then differ by the shield or the second weapon too


def _racial_rows(code: str, book: RuleBook, racials: content.Racials, slug: str, said: set[tuple[str, str]]) -> tuple[RacialRow, ...]:
    """The racials of a race. ``said`` holds the (name, sentence) the section has printed already: a sentence is printed where it first appears, and a later card shows the name and its label only."""
    rows = []
    for racial in racials.of(code):
        rule_id = SCORED_RACIALS.get((code, racial.name))
        rule = book.get(rule_id) if rule_id else None
        sentence = "" if racial.description == racial.name or rule is not None else racial.description  # (a scored racial shows the rule's number and not the wiki's sentence: the page says +15 AC and the model +35)
        if sentence and (racial.name, sentence) in said:
            sentence = ""
        elif sentence:
            said.add((racial.name, sentence))
        rows.append(
            RacialRow(
                name=racial.name,
                text=sentence,
                scored=rule is not None,
                scored_text=f"+{rule.value} {rule.unit}" if rule is not None else "",
                rule=rule_ref(book, rule_id) if rule_id else None,
            )
        )
    for (scored_race, name), rule_id in SCORED_RACIALS.items():
        if scored_race == code and not any(row.name == name for row in rows):
            raise ValueError(
                f"{slug}: the racials file has no racial {name!r} of {code}, which the model scores ({rule_id}): the page would call it scored with nothing said about it"
            )
    return tuple(rows)


def race_cards(
    shard: data.Shard,
    best_scenario: data.Scenario,
    default_value: Mapping[str, float],
    names: Mapping[str, str],
    best: str,
    close: Sequence[str],
    runner_up: str,
    book: RuleBook,
    racials: content.Racials,
    *,
    slug: str,
    view_words: str,
    close_pct: str,
    table: Mapping[str, Any],
) -> tuple[tuple[RaceCard, ...], str, str]:
    """The cards of "What each race gets you" and the line that opens the section. The races are the best one and the ones close to it, or the best one and the runner-up when none is close.

    Every number is the model's: a race's value is ``default_value`` (its best setup in the default view, the F that the list of close races was judged by), the totals are those of that
    setup's scenario in the default shard against the best race's own scenario, and the starting stats are those of ``rules/races.json`` (``table``: :func:`races_table`)."""
    best_value = default_value[best]
    said: set[tuple[str, str]] = set()
    cards = [
        RaceCard(best, names[best], "best race", fmt_int(display_int(best_value)), "", "", "", _racial_rows(best, book, racials, slug, said))
    ]
    shown = list(close[: MAX_RACE_CARDS - 1]) if close else [runner_up]  # (the best race and the closest of the close ones: the others are counted, and the race control picks them)
    for code in shown:
        role, tier = best_scenario.role, best_scenario.tier
        scenario = shard.scenario(code, role, tier, shard.best_setup(code, role, tier))
        assert scenario is not None
        versus = gap_text(default_value[code] - best_value, best_value)
        cards.append(
            RaceCard(
                code=code,
                name=names[code],
                tag=f"close to {names[best]}" if close else "runner-up",
                value=fmt_int(display_int(default_value[code])),
                versus=versus,
                totals=totals_diff_text(scenario.totals, best_scenario.totals),
                stats=base_diff_text(code, best, table),
                racials=_racial_rows(code, book, racials, slug, said),
                weapons=(
                    f"{names[code]}: {SETUP_PHRASES[scenario.setup]}; {names[best]}: {SETUP_PHRASES[best_scenario.setup]}"
                    if scenario.setup != best_scenario.setup
                    else ""
                ),
            )
        )
    describes = "This section describes that view; the switches do not change it."
    own_kits = "Each race is judged with its own best kit, so the differences include item choices as well as the race."
    if close:
        intro = (
            f"In the {view_words}, these races are within {close_pct} of the best, so the page calls them close. {describes} "
            f"Each is compared with {names[best]}. {own_kits} Values are in hit-point equivalents."
        )
    else:
        intro = f"In the {view_words}, the runner-up is compared with the best race, {names[best]}. {describes} {own_kits} Values are in hit-point equivalents."
    left = len(close) - len(shown) if close else 0
    more = f"{left} more close race{'s' if left != 1 else ''} {'are' if left != 1 else 'is'} not shown; the Race control picks {'them' if left != 1 else 'it'}." if left > 0 else ""
    return tuple(cards), intro, more


# ---- the trio page --------------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class RoleOption:
    code: str
    label: str
    hint: str
    setups: tuple[str, ...]
    checked: bool
    rule: RuleRef | None = None  # the rule of the weights of the role besides the templates (the Ranged role's: the factors on the Melee template), for the page code to cite with them
    stance: str = ""  # the phrase of the stance the build plays (:data:`STANCE_PHRASE`), or nothing: the page code says it in the Assumptions when the role is chosen (``data-stance``)
    nomelee: bool = False  # whether the build scores no weapon damage and no haste (:func:`no_melee_roles`): the radio is marked (``data-nomelee``), and the page points such a build to Melee damage
    noagi: bool = False  # whether the build's stance gives agility no share in the armor class and the evasion (:func:`no_agility`): the radio is marked (``data-noagi``), and the note about armor class and agility is not shown for it


@dataclass(frozen=True)
class TierOption:
    value: int
    label: str
    text: str
    selected: bool


@dataclass(frozen=True)
class SetupOption:
    code: str
    label: str
    phrase: str
    visible: bool
    checked: bool


@dataclass(frozen=True)
class BuffOption:
    """A radio of the Assumes panel: the buffs."""

    code: str
    label: str
    phrase: str
    checked: bool


@dataclass(frozen=True)
class KitRow:
    slot: str
    empty: bool
    name: str
    deity: str
    tier: str
    arrival: str
    reach: str
    source: str
    href: str | None = None  # the page of the item, where it has one: the name is a link to it; plain text where it has none
    icon: str | None = None  # the art for the picture beside the name: that of the item where it has one of its own (``art.own_icon``), else that of its worn place, or the pouch in a held place (``art.row_icon``); an empty row has its place's (none for a held one); None where there is none or the art is not part of the site
    stats: str = ""  # the stats of the item at the tier shown (:func:`item_stat_text`); empty for an empty place or when the page was given no figures
    why: str = ""  # what each of its stats is worth in this kit, and the next best item for the place (:func:`why_text`); empty when the results have none
    haste: str = ""  # the worn haste of the item at the tier shown, as the chip beside its name says it (:func:`haste_chip`); empty for an item with none, an empty place, or a page given no figures
    new: str = ""  # the key of the item when it is a new item (the spoiler filter hides what names or describes it), else empty
    why_new: str = ""  # the keys of the new items that the why line names: the row's own item and the next best one (it names that one), with a space between, or empty


@dataclass(frozen=True)
class RuleRef:
    """A link to one rule with its seal, for a number on the page."""

    id: str
    title: str
    seal: str
    seal_label: str
    seal_icon: str
    open_test: str | None


@dataclass(frozen=True)
class TotalsRow:
    """A line of "Why this kit". ``cap_rules`` is set for a cap that is itself made from rules (the softcap of the sheet AC): the
    words to link each with, and ``cap_seal`` the seal of the weakest of them."""

    field: str
    label: str
    value: str
    cap: str
    rule: RuleRef
    cap_rules: tuple[tuple[str, RuleRef], ...] = ()
    cap_seal: RuleRef | None = None
    over: str = ""  # the words said beside the value when it is over its softcap (``over_softcap_text``, the sheet armor class alone), else nothing
    note: str = ""  # a short note under the rule of the row (the haste row says which worn haste counts)
    also: tuple[RuleRef, ...] = ()  # the other rules the value is made from (the hit points: the AA that raises the part that comes from STA), each cited with its own seal


@dataclass(frozen=True)
class Swap:
    name: str
    delta: str
    deity: str
    new: str = ""  # the key of the item when it is a new item, else empty


@dataclass(frozen=True)
class RunnerRow:
    slot: str
    swaps: tuple[Swap, ...]


@dataclass(frozen=True)
class Caps:
    softcap: int
    haste: int
    resist: int
    regen: tuple[int, int, int]  # HP, mana, endurance
    haste_rule: str
    cs_rank: int  # the Combat Stability rank the softcap assumes (the top rank by default)
    nd_rank: int  # the Natural Durability rank the hit points assume (the top rank by default)
    pe: bool  # whether it assumes Physical Enhancement (a trio with a melee class has it)
    haste_per_tier: int  # the worn haste a piece gains a tier (the rule haste.worn_per_tier: a whole number): the page code makes the chip of a row an answer of the optimizer fills from it
    amp_haste: int = 0  # the worn haste the Amplification adds to an item that has haste at the tier that opens the slot (the rule tier.amplification, its haste term), 0 where the world has no such slot or the term is 0
    amp_haste_tier: int = 0  # the tier that opens it (0 with no bonus)


@dataclass(frozen=True)
class ReincarnationBox:
    """The select "Reincarnations" of the Buffs assumption: made with the count 0 alone (the page has no room for the others), the numbers the page code works the cap of a count out from (``cap``, the hard cap of a
    player who has none, ``step``, what a reincarnation adds to it, and ``limit``, the most it reaches: the rule is in ``trioforge.model.reincarnation``, and the page code holds no copy of it) and the one line under it.
    The page code makes the counts 1 to the one at which the cap reaches its limit (``MOST_ON_THE_PAGE``, 49: ``ceil((limit - cap) / step)``)."""

    cap: int
    step: int
    step_55: int
    limit: int
    hint: str


@dataclass(frozen=True)
class TrioPage:
    slug: str
    name: str
    level: int
    title: str
    description: str
    best_name: str
    runner_up_name: str
    margin: str
    close_names: tuple[str, ...]  # the names of the close races, from the data's list (``close_races`` of the defaults file), the default race first: when there are any, the line counts them (or says that every race that can be created is among them) and gives no margin, and the list under the line names them
    close_pct: str  # the rule ``defaults.race_close_pct`` as the line words it ("1%")
    flips: str
    races: tuple[RaceOption, ...]
    roles: tuple[RoleOption, ...]
    tiers: tuple[TierOption, ...]
    setups: tuple[SetupOption, ...]
    buffs: tuple[BuffOption, ...]
    weight_groups: tuple[str, ...]  # the slider groups of the trio's bundle, in its order: the page code draws a slider for each, and a `w` of the address has a character for each
    no_mana: bool  # whether no build of the trio weighs mana (the trio has no mana pool): a preset that moves only mana cannot change a kit here, and the page does not offer it
    default: dict[str, Any]
    verdict_race: str
    verdict_role: str
    verdict_tier: str
    verdict_setup: str
    role_hint: str
    assume_buffs: str
    assume_setup: str
    assume_haste: str
    summary_assumes: str
    runnerups_assumes: str
    rows: tuple[KitRow, ...]
    value: str
    gain: str
    totals: tuple[TotalsRow, ...]
    w_setup: str
    w_main: str
    w_off: str
    w_others: tuple[str, ...]
    w_range: str
    bow_note: str
    weapons_rule: RuleRef
    bow_rule: RuleRef  # the rule behind the bow's score (the link of the bow note, with its seal)
    roles_rule: RuleRef
    runnerups: tuple[RunnerRow, ...]
    runnerups_available: bool
    runnerups_files: tuple[str, ...]
    robust_summary: str
    robust_items: tuple[str, ...]
    robust_note: str
    data_base: str
    release: str
    rules_version: str  # the version of the rules the numbers were computed under: a remote build stamps it on the main element beside the release, and the page compares it with what an answer of the service was made under
    flips_more: int
    margin_rules: tuple[RuleRef, ...]
    tier_rules: tuple[RuleRef, ...]
    haste_rules: tuple[RuleRef, ...]
    delta_rules: tuple[RuleRef, ...]
    aa: tuple[tuple[str, RuleRef], ...]
    aa_seal: RuleRef
    race_picture: str | None = None  # the asset of the picture beside "Best race for this trio" (``art.RACE_PICTURES``), from the page's static best race and never from the race a visitor picks, or None
    items_base: str = ""  # the address the page code links the names of the items it paints by, or nothing when no pages of items were given
    kit_stats: bool = False  # whether the rows of Wear this carry the stats of their items (the page was given the figures), and so the panel under each name
    kit_why: bool = False  # whether the default kit has its why (the results have it)
    stat_rules: tuple[RuleRef, ...] = ()  # the rules the stats of a row and the values of its why follow: the header of the column of the items names them, the line under the table links them
    exalt_files: tuple[str, str] | None = None  # the addresses of the shared effects file and of the trio's exalt file when the results have them (the section Effects to exalt), else None: no section
    race_cards: tuple[RaceCard, ...] = ()  # the section "What each race gets you" of the expander "How the best race was judged": the best race and the races tied with it (or the runner-up when none is), none when the page was given no racials
    race_intro: str = ""  # what the section says first, and why those races are shown
    race_more: str = ""  # the line that says how many close races the section leaves out (empty when it leaves none out)
    haste_per_tier: int = 0  # the step of worn haste a tier, for the page code (``data-haste-tier``)
    amp_haste: int = 0  # the worn haste the Amplification adds at its tier, for the page code (``data-amp-haste``, written only when it is above 0)
    amp_haste_tier: int = 0  # the tier that opens it (``data-amp-haste-tier``)
    stance_note: str = ""  # what the Weapons assumption says of the stance (in plain words, with the factor), or nothing when no build of the trio plays one: then the page has no word of it
    stance_note_bow: str = ""  # the same for the bow setup, to which the stance's factor does not apply (hidden until the page code shows it for that setup; short, and without the rule's link, which the note of the hands has: the page may not grow)
    bow_words: BowWords | None = None  # what the note of the bow setup says of the assumed arrow and the quiver, where the results count them (``bow_note`` is then :data:`BOW_NOTE_SHOT`), else None
    bow_attrs: bool = False  # whether the weapons section carries the same words as data (``data-arrow``, ``data-quiver``), for the page code to make the note: a page that has a bow setup and does not open on it
    stance_rules: tuple[RuleRef, ...] = ()  # the rule of the stance, linked with its seal beside the note
    haste_spells_json: str = ""  # the best haste spell of each buff choice as JSON ({"own": [name, percent], ...}), for the page code to write the haste notes with; empty when no choice has one
    haste_free: int = 0  # the worn haste that counts without a spell (the cap of the page less the flat haste of Unbound Alacrity)
    haste_bonus: int = 0  # the flat haste of Unbound Alacrity that the cap of the page includes
    haste_box_note: str = ""  # the note beside the box "I have a haste spell" for the buffs the page opens on, or nothing
    assume_stance: str = ""  # the stance of the build the page opens on (:data:`STANCE_PHRASE`), or nothing
    race_rules: tuple[RuleRef, ...] = ()  # the rules the figures of the section follow (the value and the gap, the totals of a kit, the starting stats): the section names them, and the page links each with its seal
    naked_rule: RuleRef | None = None  # the rule the starting stats follow, linked with its seal under the cards
    reinc: ReincarnationBox | None = None  # the select of the reincarnations under Buffs, or None for a page that has none (the shards answer a player who has not reincarnated; any other count is worked out in the visitor's browser)
    racials_site: str = RACIALS_SITE  # the credit under the section: the wiki, its licence and the part of the sources page that lists the pages (the template has no context but the page)
    racials_licence_name: str = RACIALS_LICENCE_NAME
    racials_licence_url: str = RACIALS_LICENCE_URL
    racials_pages: str = RACIALS_PAGES
    no_alternatives: str = NO_ALTERNATIVES  # (the template has no context but the page)
    role_note: str = ""  # the line by the build choice for the build the page opens on (:func:`role_note`), or nothing
    negatives: tuple[str, ...] = ()  # the keys of the items of the item table whose negative stats grow with their tier, written as ``data-negatives``: the page code says so under a kit that wears one (empty: the world has none, and the page has no such line)
    negatives_baked: tuple[str, ...] = ()  # the places of the baked kit that hold such an item, as ``place:key`` (``data-negatives-baked``), in the order of the kit; an item that cannot be upgraded is left out (nothing grows)
    piercing: tuple[int, ...] | None = None  # for a trio with a Rogue: the places of the default kit that hold a piercing weapon (:data:`BACKSTAB_PLACES`), written as ``data-piercing`` for the line about the backstab; None for any other trio
    stab_nomain: str = ""  # for a trio with a Rogue: the weapon setups whose main hand no piercing weapon can stand in, with spaces between (``data-nomain`` of the select: the requirement "main" can never be met under them)
    stab: str | None = None  # for a trio with a Rogue: the line under the select of the backstab weapon (:data:`STAB_HINT`) in the Weapons assumption, and the select is there; None for any other trio (a requirement for a piercer is the Rogue's)
    w_main_new: str = ""  # the key of the item in the main hand, the off hand and the range when it is a new item, else empty (the spoiler filter: :func:`new_keys`)
    w_off_new: str = ""
    w_range_new: str = ""
    w_others_new: tuple[str, ...] = ()  # for each line of ``w_others``, the keys of the new items it names (space between, empty for none)
    robust_new: tuple[str, ...] = ()  # the same for each line of ``robust_items``
    pets: str | None = None  # the address of the trio's Pet gear file (``data-pets`` of the section's trigger) when its classes include one that has a pet, else None: no heading, no trigger and no file
    close_all: bool = False  # every race that can start the trio is on the data's list of close races: the line at the top says that any race that can be created works (the race list also offers races that need an unlock, which the data does not judge)
    close_others: int = 0  # how many races besides the best are on that list: the line says it when not every race is
    verdict: str = ""  # what the page says of the weapons of the build it opens on (:func:`weapons_verdict`): empty for a page that has no setup to compare, which has no such section
    verdict_names: str = ""  # the line under it about the weapons the table shows
    verdict_new: str = ""  # the keys of the new items that line names (the spoiler filter)
    verdict_switch: tuple[tuple[str, str], ...] = ()  # the other setups of the build, each its code and the words of its button (none for a build with one setup)
    caps: CapsStrip | None = None  # the strip of the caps for the view the page opens on (:func:`caps_strip`)


def rule_ref(book: RuleBook, rule_id: str) -> RuleRef:
    rule: RuleView = book.get(rule_id)
    return RuleRef(
        id=rule.id,
        title=rule.title,
        seal=rule.seal,
        seal_label=rule.seal_label,
        seal_icon=SEAL_ICON[rule.seal],
        open_test=rule.test if rule.status == "open" else None,
    )


@dataclass(frozen=True)
class BowWords:
    """What the note of the Bow setup says of the assumed arrow and the quiver, from the bundle's ``weapon_rules``: the two links' texts, the two rules (the links), the weaker of their seals (the one seal that follows both links) and the words as the page
    code takes them as data (``name|number``)."""

    arrow: str  # "Shardwing Arrow, 12 damage"
    quiver: str  # "Fleeting Quiver, cuts the bow's delay by 15%"
    arrow_data: str  # "Shardwing Arrow|12"
    quiver_data: str  # "Fleeting Quiver|15"
    arrow_rule: RuleRef
    quiver_rule: RuleRef
    seal: RuleRef  # the weaker of the two rules' seals
    counts: str = BOW_COUNTS  # the words before the two links
    tip: str = BOW_TIP  # the tip about the quiver, after their seal
    arrow_sep: str = ","  # what stands between the two links: a comma, or, where the arrow has the tier of the bow, the words that say one arrow is enough
    tiered: bool = False  # the arrow has the tier of the bow: ``arrow_data`` then holds its damage at every tier, which the page code reads for the tier of the view


def _number_text(number: Fraction) -> str:
    """A whole number of a fraction as it is, else the number to the digits it has (7.5)."""
    return str(number.numerator) if number.denominator == 1 else f"{float(number):g}"


def bow_words(document: Mapping[str, Any], book: RuleBook, tier: int = 0) -> BowWords | None:
    """The words of the note about the arrow and the quiver, read from the exact block ``weapon_rules`` of the bundle (:func:`trioforge.export.browser.bundle` writes them from the rules, where the rules hold them), or None for a bundle that
    has not both (every bundle of the frozen level-50 world). The damage of the arrow is the number the rule holds, and the part of the delay the quiver cuts is the rule's, as a percent. Where the arrow has the tier of the bow (its
    ``tier`` is ``bow``, and the common profile of the bundle holds ``arrow_tiers``, its damage at +0 up to the top tier), the words say so and give its damage at ``tier``, the tier of the answer the page is made for, and the data hold the damage
    at every tier, in order and a space apart, for the page code to read the tier of the view from."""
    rules = document.get("weapon_rules") or {}
    arrow, quiver = rules.get("arrow"), rules.get("quiver")
    if not isinstance(arrow, Mapping) or not isinstance(quiver, Mapping):
        return None
    damage, cut = _number_text(Fraction(arrow["dmg"])), _number_text(Fraction(quiver["delay_cut"]) * 100)
    arrow_rule, quiver_rule = rule_ref(book, "archery.arrow"), rule_ref(book, "archery.quiver")
    table = (document.get("profile_common") or {}).get("arrow_tiers") if arrow.get("tier") == "bow" else None
    if table:
        arrow_words = BOW_ARROW_AT_TIER.format(name=arrow["name"], damage=table[min(tier, len(table) - 1)], tier=tier_label(tier))
        arrow_data, arrow_sep = f"{arrow['name']}|{' '.join(str(entry) for entry in table)}", BOW_ARROW_ENOUGH
    else:
        arrow_words, arrow_data, arrow_sep = f"{arrow['name']}, {damage} damage", f"{arrow['name']}|{damage}", ","
    return BowWords(
        arrow=arrow_words, quiver=f"{quiver['name']}, cuts the bow's delay by {cut}%",
        arrow_data=arrow_data, quiver_data=f"{quiver['name']}|{cut}",
        arrow_rule=arrow_rule, quiver_rule=quiver_rule, seal=weakest([arrow_rule, quiver_rule]), arrow_sep=arrow_sep, tiered=bool(table),
    )  # fmt: skip


def weakest(refs: Sequence[RuleRef]) -> RuleRef:
    """The rule with the weakest seal of these: a figure made from all of them carries that seal."""
    return max(refs, key=lambda ref: SEAL_ORDER.index(ref.seal))


def _whole_step(value: Any) -> int:
    """The step of worn haste a tier as a whole number (the model refuses any other: ``model/items.py``)."""
    if value != int(value) or value < 0:
        raise ValueError(f"haste.worn_per_tier must be a whole number of percent a tier, not {value}")
    return int(value)


@functools.lru_cache(maxsize=4)
def _tables(root: Path):
    from trioforge.model import tables

    return tables.load(root)


def trio_caps(trio: tuple[str, ...], level: int, rules: Any, tables_root: Path) -> Caps:
    """The caps a trio's totals are shown against, from the model's own profile (so the page never re-derives them). The tables are those of ``tables_root``, which the caller names."""
    from trioforge.model.profile import make_profile
    from trioforge.model.roles import roles_for

    profile = make_profile("HUM", trio, level, roles_for(trio, bow=None)[0], None, None, _tables(tables_root), rules)
    regen = profile.caps["regen"]
    slot = rules_module.amplification(rules)
    bonus = int(slot["haste"]) if slot is not None and slot["haste"] > 0 else 0  # (the haste the Amplification adds: the chip of a row an answer of the optimizer fills at the top tier says it too)
    return Caps(
        softcap=profile.effective_softcap,
        haste=int(profile.haste_cap),
        resist=int(profile.caps["resist"]),
        regen=(int(regen["HP"]), int(regen["MANA"]), int(regen["END"])),
        haste_rule="haste.cap_pct_with_monk" if "MNK" in trio else "haste.cap_pct",
        cs_rank=int(profile.aa["combat_stability"]),
        nd_rank=int(profile.aa["natural_durability"]),
        pe=bool(profile.aa["physical_enhancement"]),
        haste_per_tier=_whole_step(rules.get("haste.worn_per_tier")),
        amp_haste=bonus,
        amp_haste_tier=int(slot["tier"]) if bonus else 0,
    )


# ---- the stats of a row of Wear this, and what they are worth --------------------------------------------------------------------

#: the short names of the stats in a row (the figures are the model's, at the tier of the view)
KIT_STAT_NAMES = {
    "AC": "AC", "STR": "STR", "STA": "STA", "AGI": "AGI", "DEX": "DEX", "WIS": "WIS", "INT": "INT", "CHA": "CHA", "HP": "HP", "MANA": "Mana",
    "END": "End", "ATK": "ATK", "HPREG": "HP regen", "MANAREG": "Mana regen", "ENDREG": "End regen", "HASTE": "Haste",
    "MAGIC": "MR", "FIRE": "FR", "COLD": "CR", "DISEASE": "DR", "POISON": "PR", "CORRUPTION": "Corruption resist",
}  # fmt: skip
#: the order a row lists the resists in (the order of the totals table)
_RESIST_ORDER = ("MAGIC", "FIRE", "COLD", "DISEASE", "POISON", "CORRUPTION")
WHY_REASON_TEXT = {
    "resist-cap": "past the resist cap",
    "regen-cap": "past the regen cap",
    "haste-cap": "past the haste cap",
    "haste-covered": "another piece gives as much haste",
    "ac-softcap": "past the AC softcap, where it adds nothing at this role's weights",
    "stat-cap": "past the stat cap",
    "step": "too small to reach the next whole point",
}
WHY_NO_REASON = "not valued in this view"
WHY_TOP = 3  # the losses a row names, the largest first
#: the rules the figures of a row follow: the stat rule and the steps of haste and regeneration, the weight and the weapon damage a tier, and the weights that value a stat
#: the roles whose weights have a rule of their own besides ``roles.templates``: the Ranged role's is the Melee template with the factors of this rule
ROLE_RULES = {"ranged": "roles.ranged_template"}
STAT_RULES = ("tier.stat_rule", "haste.worn_per_tier", "regen.per_tier", "tier.weight_pct", "tier.weapon_damage_pct", "roles.templates")
#: the rule of the heroic stats (the Amplification), which the rules of a table of stats name besides these where a row carries heroic stats or any other number that the Amplification changed (the fifth of a resist, say), after the stat rule
AMPLIFICATION_RULE = "tier.amplification"


def stat_rule_ids(amplified: bool) -> tuple[str, ...]:
    """The rules the stats of the rows of Wear this follow (:data:`STAT_RULES`), with the Amplification after the stat rule when a row has heroic stats or another number it changed, as the page of an item names it for its table."""
    return (STAT_RULES[0], AMPLIFICATION_RULE, *STAT_RULES[1:]) if amplified else STAT_RULES


def _figure(term: str, amount: int) -> str:
    """A stat with its sign: ``STA +18``, ``Haste +12%``, ``AGI −5``."""
    text = f"{KIT_STAT_NAMES[term]} {fmt_signed(amount)}"
    return text + "%" if term == "HASTE" else text


def _tenths(tenths: int) -> str:
    return f"{tenths // 10}.{tenths % 10}"


def item_stat_text(vec: Any) -> str:
    """The stats of an item at the tier of ``vec`` (``at_tier``), as a row of Wear this says them: the stats, the regens, the heroic stats of an item at the top tier (``Heroic STR +4``: the Amplification, after the
    plain stats), the worn haste and the resists with their signs, a weapon as damage/delay (and its listed damage bonus) and the weight in stone. The figures are the model's own; nothing is worked out here."""
    from trioforge.model import items as item_model

    parts = [_figure(key, vec.stats[key]) for key in (*item_model.STAT_KEYS, *item_model.REGEN_KEYS) if vec.stats.get(key)]
    parts += [f"Heroic {_figure(key, vec.heroic[key])}" for key in item_model.HEROIC_KEYS if vec.heroic.get(key)]
    if vec.haste:
        parts.append(_figure("HASTE", vec.haste))
    parts += [_figure(key, vec.sv[key]) for key in _RESIST_ORDER if vec.sv.get(key)]
    if vec.weapon is not None:
        bonus = "" if vec.weapon.bonus is None else f" (damage bonus {fmt_int(vec.weapon.bonus)})"
        parts.append(f"Damage {fmt_int(vec.weapon.dmg)}/{fmt_int(vec.weapon.delay)}{bonus}")
    if vec.weight_known:
        parts.append(f"Weight {_tenths(vec.weight10)}")
    return ", ".join(parts) if parts else "No stats"


def haste_chip(vec: Any) -> str:
    """The chip of a row of Wear this that has worn haste: ``Haste 19%`` (the figure of the Stats panel, ``Haste +19%``, from the same ``at_tier``). Empty for an item with none (and for a piece that slows, which is no worn haste)."""
    return f"Haste {vec.haste}%" if vec.haste > 0 else ""


#: what the haste row of the totals says of worn haste. It is what the model does: the best worn haste counts and several are never added (``model/formulas.py``: ``best_haste``, ``worn_counted``;
#: the rule ``haste.worn_per_tier`` is how much one piece gains a tier)
HASTE_NOTE = "Only the highest worn haste counts."


def haste_spells(doc: Mapping[str, Any]) -> dict[str, tuple[str, int]]:
    """The best haste spell of each buff choice of the page (own, group, group+enchanter, raid), by name and percent, from the bundle of the trio: the set that keeps the haste of the spells (``own+haste``) holds
    the buffs of the choice, and the entry of the table of those buffs has the percent. A choice with no haste spell is left out; of equal spells the first by name."""
    table = doc.get("buff_table_haste") or {}
    found: dict[str, tuple[str, int]] = {}
    for key, row in doc.get("buffs", {}).items():
        if not key.endswith(HASTE_TWIN):
            continue
        entries = [table[str(i)] for i in (*row["set"]["always_on"], *row["set"]["optional"]) if str(i) in table]
        best = min(((entry["name"], entry["vec"].get("HASTE", 0)) for entry in entries if entry["vec"].get("HASTE", 0) > 0), key=lambda pair: (-pair[1], pair[0]), default=None)
        if best is not None:
            found[key.removesuffix(HASTE_TWIN)] = best
    return found


def haste_notes(name: str, percent: int, cap: int, bonus: int, *, ticked: bool = False, pending: bool = False) -> tuple[str, str]:
    """What the page says of the two answers about haste, in plain words, as the note beside the haste figure and as the note beside the box "I have a haste spell": without a spell the best worn haste
    counts in full, up to the cap; with the trio's spell only the cap minus the spell counts (the numbers are given), so a smaller haste item is enough and its slot goes to stats. ``cap`` is the cap of the
    page, ``bonus`` the flat haste of Unbound Alacrity that it includes (0 or 10), so worn haste counts up to ``cap - bonus`` without a spell. ``ticked`` says the box is ticked: then the kit below is the one
    chosen with the spell, but only once that kit is drawn: ``pending`` says it is not yet (the solve is out, or failed), and the notes then say that the kit below is still the one without the spell.
    The page code (``trio.js``, ``hasteNotes``) writes the same words, and a test holds the two to each other."""
    free = cap - bonus
    room = max(0, free - percent)
    flat = f" Unbound Alacrity adds a flat {bonus} on top." if bonus else ""
    if ticked:
        row_tail = box_tail = "The kit below is still the one without the spell." if pending else "The kit below is chosen with the spell."
    else:
        row_tail, box_tail = 'Tick "I have a haste spell" to see that kit.', "Tick the box to see that kit."
    unit, verb = ("point", "counts") if room == 1 else ("points", "count")
    if room > 0:
        row_with = f"only {room} {unit} of worn haste {verb} ({free} minus {percent}), so a smaller haste item reaches the cap and its slot goes to stats."
        box = f"{name} gives {percent}% haste, so worn haste counts only up to {room} {unit}: a smaller haste item is enough, and its slot goes to stats."
    else:  # (a spell at or above what counts: nothing is left, and no subtraction is printed that would come out below zero)
        row_with = f"no worn haste counts (the spell alone reaches the {free} that count), so the slot of a haste item goes to stats."
        box = f"{name} gives {percent}% haste, so no worn haste counts: the slot of a haste item goes to stats."
    row = f"{HASTE_NOTE} With no haste spell it counts in full, up to {free}%. With {name} ({percent}% haste) {row_with}{flat} {row_tail}"
    return row, f"{box}{flat} Without a spell the best worn haste counts in full, up to {free}%. {box_tail}"


def _term_figure(term: str, vec: Any) -> str:
    """How a term of the why is named: the stat with its figure at the tier (a heroic term as the row of the item says it: ``Heroic STR +4``), or the weapon's damage and delay."""
    if term.startswith("HEROIC_"):
        key = term.removeprefix("HEROIC_")
        return f"Heroic {_figure(key, vec.heroic.get(key, 0))}"
    if term == "DAMAGE":
        return f"Damage {fmt_int(vec.weapon.dmg)}/{fmt_int(vec.weapon.delay)}"
    if term == "HASTE":
        return _figure(term, vec.haste)
    return _figure(term, vec.sv.get(term, 0) if term in _RESIST_ORDER else vec.stats.get(term, 0))


def next_best(swaps: Sequence[data.Swap]) -> data.Swap | None:
    """The next best item for a place, the one the why line names: the first runner-up that anyone can wear (it needs no deity), or None."""
    return next((swap for swap in swaps if swap.item.deity is None), None)


def why_text(place: data.WhyPlace, vec: Any, swaps: Sequence[data.Swap] = ()) -> str:
    """The why line of a row: the kit value lost without each of the largest stats of the item (:data:`WHY_TOP`), what is worth nothing (and why), what costs more than it is worth,
    and the next best item for the place (the first runner-up that anyone can wear). Values are whole, as every figure of the page is."""
    gains = [t for t in place.terms if t.loss > 0][:WHY_TOP]
    nothing = [t for t in place.terms if t.loss == 0]
    costs = [t for t in place.terms if t.loss < 0]
    sentences = []
    if gains:
        sentences.append("Lost without it: " + "; ".join(f"{_term_figure(t.stat, vec)}: {_under_one(t.loss)}" for t in gains) + ".")
    if nothing:
        named = "; ".join(f"{_term_figure(t.stat, vec)} ({WHY_REASON_TEXT.get(t.reason, WHY_NO_REASON)})" for t in nothing[:WHY_TOP])
        more = f" and {len(nothing) - WHY_TOP} more" if len(nothing) > WHY_TOP else ""
        sentences.append(f"Worth nothing here: {named}{more}.")
    if costs:
        worst = costs[-1]
        sentences.append(f"Costs: {_term_figure(worst.stat, vec)} takes {_under_one(-worst.loss)} off.")
    better = next_best(swaps)
    sentences.append(f"Next best: {better.item.name}, {_less(better.delta)}." if better is not None else "No close alternative.")
    return " ".join(sentences)


def _under_one(amount: float) -> str:
    """A loss of the why line as a figure of the page: whole, rounded half up, and ``under 1`` for one that is something but rounds to nothing (``0`` would say it is worth nothing)."""
    shown = display_int(amount)
    return fmt_int(shown) if shown != 0 else "under 1"


def _less(delta: float) -> str:
    """The change in the kit value of a swap, as a row says it: ``12 less``, or ``the same`` when it rounds to nothing."""
    shown = display_int(delta)
    if shown == 0:
        return "worth the same"
    return f"{fmt_int(abs(shown))} {'less' if shown < 0 else 'more'}"


def tier_vecs(records: Mapping[str, Mapping[str, Any]], defaults: Mapping[str, Any], rules: Any) -> Callable[[str, int], Any]:
    """The item of a key at a tier as the model sees it: ``at_tier`` of the catalog item rebuilt from its record of the item table (the one way the pages of the items make theirs),
    made once for each key and tier."""
    from trioforge.export import browser
    from trioforge.model import items as item_model

    made: dict[tuple[str, int], Any] = {}
    catalog: dict[str, Any] = {}

    def vec(key: str, tier: int) -> Any:
        if (key, tier) not in made:
            if key not in catalog:
                catalog[key] = browser.item_to_catalog(records[key], defaults)
            made[(key, tier)] = item_model.at_tier(catalog[key], tier, rules)
        return made[(key, tier)]

    return vec


def _carries_amplified(scenario: data.Scenario, vecs: Callable[[str, int], Any] | None) -> bool:
    """Whether a row of the kit has a number that the Amplification changed at the tier of the scenario (an item at the top tier of a world that has it: heroic stats, a fifth of a plain value, the weapon term)."""
    return vecs is not None and any(_amplified(vecs(item.key, scenario.tier)) for item in scenario.kit if item is not None)


def _amplified(vec: Any) -> bool:
    """Whether the Amplification changed a number of the item vector ``vec`` that a row shows, its damage included (a row of Wear this shows the damage): the vector says so itself, and heroic stats alone are enough (a vector
    made by hand with some)."""
    return vec.amplified or vec.amplified_damage or any(vec.heroic.values())


def _amplified_stats(vec: Any) -> bool:
    """Whether the Amplification changed a stat, a resist, the worn haste or a heroic stat of ``vec``: a number of the table of stats of an item page (the weapon table has its own say)."""
    return vec.amplified or any(vec.heroic.values())


def new_keys(new: Collection[str], *items: Any) -> str:
    """The keys, among those of ``items`` (items of a shard or None for an empty place), that are in ``new`` (the keys of the new items, for the spoiler filter): each once, in the order given, with a space between; empty for none."""
    found: list[str] = []
    for item in items:
        if item is not None and item.key in new and item.key not in found:
            found.append(item.key)
    return " ".join(found)


def kit_rows(
    scenario: data.Scenario, pages: Collection[str] | None = None, vecs: Callable[[str, int], Any] | None = None, why: data.Why | None = None,
    runner_view: data.RunnerUpView | None = None, icons: Mapping[str, str] | None = None, new: Collection[str] = (),
) -> tuple[KitRow, ...]:
    """The 22 rows of "Wear this". ``pages`` are the keys of the items that have a page of their own (:func:`trioforge.site.build.item_page_keys`): the name of such an item links to
    its page, and that of any other (a disputed or a hidden item has no page) stays plain text, as it does when no pages are given.

    ``vecs`` gives the item of a key at a tier as the model sees it (``at_tier``): with it each row has its ``stats``. ``why`` (the why of the default kit) and ``runner_view`` (the
    runner-ups of the view) give each row its ``why`` line; the caller gives them only for the view they were made for.

    ``icons`` (an item's key to the picture of what it is: :func:`trioforge.site.art.own_icon`) gives a row the picture of its item (:func:`trioforge.site.art.row_icon`): in a worn place the item's own,
    else the place's, and never a picture of the held things (which stay on a held row); in the main hand, the off hand and the range the item's own and else the pouch; in an any row the item's own, else the
    pouch if it fits a held place, else what its page heading shows; an empty row has the picture of its place (none for a held one). Given no ``icons``, no item has a picture of its own known: a row with an
    item has the place's (the pouch in a held place that it fits) and an empty row its place's.

    ``new`` are the keys of the new items (:func:`trioforge.site.newitems.new_items`): the row of one carries its key (``new``), and the template marks what names or describes the item."""
    rows = []
    for index, (label, group, item) in enumerate(zip(SLOT_LABELS, data.SLOT_INSTANCES, scenario.kit, strict=True)):
        icon = art.slot_icon(group)
        if item is None:
            rows.append(KitRow(label, True, EMPTY_NAME, "", DASH, DASH, "", DASH, icon=icon))
            continue
        vec = vecs(item.key, scenario.tier) if vecs is not None else None
        place = why.places[index] if why is not None else None
        swaps = runner_view.slots[index] if runner_view is not None else ()
        rows.append(
            KitRow(
                slot=label,
                empty=False,
                name=item.name,
                deity=deity_text(item.deity),
                tier=DASH if item.tier_rule == "never" else tier_label(scenario.tier),  # (an item that cannot be upgraded has no tier to show: it stays at +0 in a kit of any tier)
                arrival=NO_UPGRADE_ARRIVAL if item.tier_rule == "never" else row_arrival(item.arrival, scenario.tier),
                reach="" if item.tier_rule == "never" else reach_text(item.arrival, scenario.tier),
                source=item.source,
                href=item_href(item.key) if pages is not None and item.key in pages else None,
                icon=art.row_icon(None if icons is None else icons.get(item.key), group, item.slots),
                stats=item_stat_text(vec) if vec is not None else "",
                haste=haste_chip(vec) if vec is not None else "",
                why=why_text(place, vec, swaps) if vec is not None and place is not None else "",
                new=new_keys(new, item),
                why_new=new_keys(new, item, next_best(swaps).item if why is not None and next_best(swaps) is not None else None),
            )
        )
    return tuple(rows)


def totals_rows(scenario: data.Scenario, caps: Caps, book: RuleBook, haste_note: str = HASTE_NOTE) -> tuple[TotalsRow, ...]:
    t = scenario.totals
    ref = lambda rule_id: rule_ref(book, rule_id)  # noqa: E731
    resist_rule = ref("resist.cap")
    regen_rule = ref("regen.gear_caps")
    none = "no cap"
    # the softcap is the client's table of caps raised by the percentages of Combat Stability and Physical Enhancement, which are the
    # model's: it carries the seal of the weakest of the three and links them all
    softcap_rules = (
        ("client AC table", ref("ac.softcap.past_cap_rate")),
        ("Combat Stability", ref("ac.softcap.combat_stability_pct")),
        ("Physical Enhancement", ref("ac.softcap.physical_enhancement_pct" if caps.pe else "ac.softcap.pe_for_caster_only_trios")),
    )
    rows = [
        TotalsRow(
            "ac", "Sheet AC", fmt_int(t.ac), f"{fmt_int(caps.softcap)} softcap, reduced rate past it", ref("ac.softcap.past_cap_rate"),
            cap_rules=softcap_rules, cap_seal=weakest([r for _, r in softcap_rules]), over=over_softcap_text(t.ac, caps.softcap),
        ),  # fmt: skip
        TotalsRow("hp", "Hit points", fmt_int(t.hp), none, ref("hp.pools_counted"), also=(ref("hp.natural_durability_pct"),)),
        TotalsRow("mana", "Mana", fmt_int(t.mana), none, ref("mana.pools_counted")),
        TotalsRow("end", "Endurance", fmt_int(t.end), none, ref("end.formula")),
        TotalsRow("haste", "Haste", f"{t.haste}%", f"{caps.haste}%", ref(caps.haste_rule), note=haste_note),
        TotalsRow("atk", "Attack", fmt_int(t.atk), none, ref("stats.str_to_atk")),
    ]
    for field_name, label, value in zip(("mr", "fr", "cr", "dr", "pr"), ("Magic", "Fire", "Cold", "Disease", "Poison"), t.resists):
        rows.append(TotalsRow(field_name, f"{label} resist", fmt_int(value), fmt_int(caps.resist), resist_rule))
    for field_name, label, value, cap in zip(
        ("hpreg", "manareg", "endreg"), ("HP regen", "Mana regen", "Endurance regen"), t.regen, caps.regen
    ):
        rows.append(TotalsRow(field_name, label, fmt_int(value), fmt_int(cap), regen_rule))
    return tuple(rows)


def _hand_names(scenario: data.Scenario) -> tuple[str, str]:
    main, off = scenario.kit[20], scenario.kit[21]
    return (main.name if main else "Empty", off.name if off else "Empty")


def _range_name(scenario: data.Scenario) -> str:
    item = scenario.kit[data.SLOT_INSTANCES.index("RANGE")]
    return item.name if item else "Empty"


def other_setup_lines(shard: data.Shard, scenario: data.Scenario, new: Collection[str] = ()) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The lines of "Other weapon setups for this role" and, for each, the keys of the new items it names (empty for none)."""
    lines = []
    keys = []
    for setup in shard.setups_for(scenario.role):
        if setup == scenario.setup:
            continue
        other = shard.scenario(scenario.race, scenario.role, scenario.tier, setup)
        assert other is not None
        main, off = other.kit[20], other.kit[21]
        pair = main.name if main else "nothing"
        if off is not None:
            pair += f" + {off.name}"
        named = [main, off]
        if setup == "ranged":  # the bow setup's answer is the bow in the range place and, as for the others, the hands (stat sticks: an off-hand shield counts its armor class)
            bow = other.kit[data.SLOT_INSTANCES.index("RANGE")]
            pair = f"{bow.name if bow else 'nothing'} with {pair}"
            named.append(bow)
        lines.append(f"{SETUP_LABELS[setup]}: {pair} ({fmt_signed(display_int(other.value - scenario.value))})")
        keys.append(new_keys(new, *named))
    return tuple(lines), tuple(keys)


# ---- the weapons verdict ---------------------------------------------------------------------------------------------------------

#: a gap between the best weapon setup and another that shows as less than this many tenths of a percent is no gap: they are as good as each other
VERDICT_TIE_TENTHS = 5
#: a weapon setup as the first words of a sentence, and in the middle of one (the page code, ``static/weapons.js``, has the same words: a test holds the two equal)
VERDICT_LEAD = {"1h-shield": "A one-hander and shield", "2h": "A two-hander", "dw": "Dual wield", "stick": "A stat stick", "ranged": "A bow"}
VERDICT_AHEAD = {"1h-shield": "a one-hander and shield", "2h": "a two-hander", "dw": "dual wield", "stick": "a stat stick", "ranged": "a bow"}
#: what the verdict adds for a build that scores no weapon damage or haste (the Shield caster, the Caster tank and the Caster), and for a table that holds the precomputed answer where the visitor asked for other settings
NO_WEAPON_SCORE = "This build scores no weapon damage or haste, so only the stats on the items count."
PRECOMPUTED_ONLY = "This is the precomputed answer, not for your settings."


@dataclass(frozen=True)
class WeaponOption:
    """One weapon setup of a build at a race and tier: its kit value (F) and the items in the places that decide what it is, the two hands and the range (an item of the shard, or None for an empty place)."""

    setup: str
    value: float
    main: data.Item | None = None
    off: data.Item | None = None
    range: data.Item | None = None


@dataclass(frozen=True)
class Verdict:
    """What the page says of the weapons: the sentence, the line about the weapons shown and the keys of the items that line names (for the spoiler filter), the best setup, the setups as good as it (it first)
    and the setup the line is about. ``best`` and ``shown`` are None where no setup has a value above zero (and the words are empty)."""

    text: str
    names: str
    keys: tuple[str, ...]
    best: str | None
    tied: tuple[str, ...]
    shown: str | None


def weapon_options(shard: data.Shard, race: str, role: str, tier: int) -> tuple[WeaponOption, ...]:
    """The setups of a build at a race and tier, in the page's order, each with its value and its hands and range; a setup the shard has no scenario for is left out."""
    options = []
    for setup in shard.setups_for(role):
        found = shard.scenario(race, role, tier, setup)
        if found is None:
            continue
        options.append(WeaponOption(setup, found.value, found.kit[20], found.kit[21], found.kit[data.SLOT_INSTANCES.index("RANGE")]))
    return tuple(options)


def ahead_tenths(best: float, other: float) -> int:
    """The tenths of a percent by which ``best`` is ahead of ``other`` (both above zero): ``best / other - 1``, half up, as every figure of the page."""
    return math.floor((best / other - 1) * 1000 + 0.5)


def tenths_text(tenths: int) -> str:
    """Tenths of a percent as a figure: 31 is ``3.1``."""
    return f"{tenths // 10}.{tenths % 10}"


def _and_list(parts: Sequence[str]) -> str:
    return "".join(parts) if len(parts) < 2 else ", ".join(parts[:-1]) + " and " + parts[-1]


def _hands_text(main: data.Item | None, off: data.Item | None) -> str:
    names = [item.name for item in (main, off) if item is not None]
    return "nothing" if not names else _and_list(names)


def weapons_verdict(
    options: Sequence[WeaponOption], shown: str | None, default: str | None = None, *, no_melee: bool = False, exact: bool = True, not_played: Collection[str] = ()
) -> Verdict:
    """What the page says of the weapons of a build at a race and tier, for the setup the table shows (``shown``; a setup that is not among ``options`` is read as the page's own).

    ``default`` is the setup the page opens on for the view (the data's own: ``defaults.setup``, never worked out here); the sentence names it as best. "A is x% ahead of B" is ``A / B - 1`` in percent, to a
    tenth, for the setups below it; setups less than half a percent apart, as the figure is shown, are as good as each other. Where another setup has a higher kit value than the page's own by half a percent or more,
    a second sentence says so, with the reason the data gives (``not_played``: the setups the build is not played with) or else that the page opens on its own. A setup whose value is not above zero is not
    compared; with no ``default`` among the usable setups the one with the highest value is the page's. The page code (``static/weapons.js``, ``weaponsVerdict``) says the same words, and ``pipeline/tests/test_site_weapons.py`` runs both over the same cases."""
    usable = [option for option in options if math.isfinite(option.value) and option.value > 0]
    if not usable:
        return Verdict("", "", (), None, (), None)
    top = usable[0]
    for option in usable:
        if option.value > top.value:
            top = option
    best = next((option for option in usable if option.setup == default), top)
    lower = [(option, ahead_tenths(best.value, option.value)) for option in usable if option is not best and option.value <= best.value]
    higher = [(option, ahead_tenths(option.value, best.value)) for option in usable if option is not best and option.value > best.value]
    near = {option.setup for option, tenths in (*lower, *higher) if tenths < VERDICT_TIE_TENTHS}
    tied = [best, *(option for option in usable if option.setup in near)]
    behind = sorted(((option, tenths) for option, tenths in lower if tenths >= VERDICT_TIE_TENTHS), key=lambda pair: pair[1])
    above = sorted(((option, tenths) for option, tenths in higher if tenths >= VERDICT_TIE_TENTHS), key=lambda pair: -pair[1])
    if len(usable) == 1:
        text = "This build plays one weapon setup, a bow." if best.setup == "ranged" else f"This build has one weapon setup: {VERDICT_AHEAD[best.setup]}."
    elif len(tied) == 1:
        if not behind:
            text = f"{VERDICT_LEAD[best.setup]} is best here."
        else:
            gaps_words = _and_list([f"{tenths_text(tenths)}% ahead of {VERDICT_AHEAD[option.setup]}" for option, tenths in behind])
            text = f"{VERDICT_LEAD[best.setup]} is best here: {gaps_words} in kit value."
    else:
        text = f"{_and_list([(VERDICT_LEAD if at == 0 else VERDICT_AHEAD)[option.setup] for at, option in enumerate(tied)])} are as good as each other here: within half a percent in kit value."
        lowest = min(option.value for option in tied)  # (what every one of the tied setups is at least ahead by)
        reach = [(option, ahead_tenths(lowest, option.value)) for option, _ in behind]
        reach = [(option, tenths) for option, tenths in reach if tenths >= VERDICT_TIE_TENTHS]  # (a setup that close to the lowest of them is no one that they are ahead of)
        if reach:
            words = _and_list([f"at least {tenths_text(tenths)}% ahead of {VERDICT_AHEAD[option.setup]}" for option, tenths in reach])
            text += f" {'Both are' if len(tied) == 2 else 'All are'} {words}."
    if above:
        first, tenths = above[0]
        reason = f"this build is not played with {VERDICT_AHEAD[first.setup]}" if first.setup in not_played else f"the page opens on {VERDICT_AHEAD[best.setup]}"
        text += f" {VERDICT_LEAD[first.setup]} scores {tenths_text(tenths)}% higher in kit value, but {reason}."
    if no_melee:
        text += " " + NO_WEAPON_SCORE
    current = next((option for option in usable if option.setup == shown), best)
    hands = _hands_text(current.main, current.off)
    lead = ""
    if current is not top and current is not best and current not in tied and ahead_tenths(top.value, current.value) >= VERDICT_TIE_TENTHS:
        lead = f" ({VERDICT_AHEAD[top.setup]} is {tenths_text(ahead_tenths(top.value, current.value))}% ahead)"
    if current.setup == "ranged":
        bow = current.range.name if current.range is not None else "no bow"
        with_hands = "" if hands == "nothing" else f", with {hands} in the hands"
        names = f"The bow is {bow}{with_hands}." if len(usable) == 1 else f"Showing a bow{lead}: {bow}{with_hands}."
    else:
        names = f"Showing {VERDICT_AHEAD[current.setup]}{lead}: {hands}."
    if not exact:
        names += " " + PRECOMPUTED_ONLY
    named = [current.main, current.off, *([current.range] if current.setup == "ranged" else [])]
    return Verdict(text, names, tuple(item.key for item in named if item is not None), best.setup, tuple(option.setup for option in tied), current.setup)


# ---- the caps strip --------------------------------------------------------------------------------------------------------------

#: what the states of the strip mean (the page code, ``static/weapons.js``, has the same words: a test holds the two equal)
CAPS_KEY_AT = "At the cap, more haste or resistance adds nothing."
CAPS_KEY_AC = "Armour class counts in full up to the softcap plus the armour class of a shield, and past that at a reduced rate."
CAPS_KEY_REGEN = "A regeneration cap is on the gear alone; buffs add on top of it."
CAPS_KEY_OPEN = "An open test is not settled."
CAPS_UNSCORED = "Not scored in this build"
#: the place of the off hand in a kit, where a shield is worn, and the regenerations by the name an item's stats say them in
CAPS_OFF_HAND = 21
CAPS_REGEN_STATS = {"hpreg": "HP regen", "manareg": "Mana regen", "endreg": "End regen"}
CAPS_RESISTS = ("mr", "fr", "cr", "dr", "pr")
_STATS_TEXT = re.compile(r"(^|, )(Weight \d|Damage \d|[A-Za-z][A-Za-z ]* [+−-]\d)")
_HASTE_CHIP = re.compile(r"Haste (\d+)%")


@dataclass(frozen=True)
class CapRow:
    """A row of the totals table as the strip reads it (the page code reads the same from the table's cells: ``readTotals``)."""

    value: int | None
    cap: int | None
    shown: str
    cap_shown: str | None
    label: str
    href: str | None
    rule: str
    open: str | None
    worn: int = 0
    worn_keys: tuple[str, ...] = ()


@dataclass(frozen=True)
class CapChip:
    """A chip of the strip. ``state`` is under, at, over, unscored (a build that scores no haste) or plain (no state is told)."""

    id: str
    kind: str
    label: str
    figure: str
    state: str
    words: str
    href: str | None
    rule: str
    open: str | None
    worn: int | None = None
    worn_keys: str = ""  # the keys of the new items that carry the best worn haste (the spoiler filter hides the note beside them)
    note: str | None = None


@dataclass(frozen=True)
class CapsStrip:
    chips: tuple[CapChip, ...]
    line: str  # the folded line: "Caps: haste at, AC over, ..."
    key: str
    rules: str  # the rules the chips' figures follow: the ids of the rules the chips link, once each, with a space between (the list says it for its items)


def parse_figure(text: str) -> int | None:
    """A figure of the totals table as a number: ``1,830``, ``62%``, ``−4`` (None for text that is none)."""
    plain = "".join(str(text).split()).replace(",", "").replace("%", "").replace(MINUS, "-")
    return int(plain) if re.fullmatch(r"-?\d+", plain) else None


def parse_cap(text: str) -> int | None:
    """The cap a Cap cell says: the figure it begins with (``1,780 softcap, reduced rate past it`` is 1780, ``85%`` is 85), or None for ``no cap``."""
    found = re.match(r"\s*(\d[\d,]*)", text)
    return None if found is None else parse_figure(found.group(1))


def cap_state(value: int | None, cap: int | None) -> str | None:
    """Where a figure stands against its cap: under, at or over (None for no cap or no figure)."""
    if value is None or cap is None:
        return None
    return "under" if value < cap else "at" if value == cap else "over"


def caps_state_words(kind: str, state: str) -> str:
    cap = "softcap" if kind == "ac" else "cap"
    return {"under": f"Under the {cap}", "at": f"At the {cap}", "over": f"Over the {cap}"}[state]


def parse_stats(text: str) -> dict[str, int] | None:
    """The armour class and the regenerations of an item from the stats of its row (``STA +5, HP regen +2, Weight 3.5``); None for a text that is none (nothing, or the words that stand in for the stats)."""
    plain = text.strip()
    if plain != "No stats" and _STATS_TEXT.search(plain) is None:
        return None

    def amount(name: str) -> int:
        found = re.search(rf"(?:^|, ){re.escape(name)} ([+−-]\d+)(?=,|$)", plain)
        return 0 if found is None else int(found.group(1).replace("+", "").replace(MINUS, "-"))

    return {"ac": amount("AC"), **{field_name: amount(name) for field_name, name in CAPS_REGEN_STATS.items()}}


def kit_facts(rows: Sequence[KitRow]) -> tuple[dict[str, int] | None, int | None]:
    """What the strip knows of the kit from its rows (``readKit``): the regenerations the items give (before their caps and any buff) and the armour class of what is in the off hand; both None where a row has no figures."""
    gear = dict.fromkeys(CAPS_REGEN_STATS, 0)
    off = 0
    if not rows:
        return None, None
    for at, row in enumerate(rows):
        if row.empty:
            continue
        stats = parse_stats(row.stats)
        if stats is None:
            return None, None
        for name in gear:
            gear[name] += stats[name]
        if at == CAPS_OFF_HAND:
            off = stats["ac"]
    return gear, off


def ac_cap(softcap: int, setup: str | None, off: int | None) -> tuple[int | None, int, int | None]:
    """The cap the armour class is held to (``acCap``): the softcap, and with a shield in the off hand its own armour class on top. The two-hander and dual wield wear no shield and the one-hander and shield does;
    the stat stick and the bow may. Returns the cap where the setup says it, else None, with the least the cap is and the most (None where the off hand is not known)."""
    if setup in ("dw", "2h"):
        return softcap, softcap, softcap
    if setup == "1h-shield":
        return (None, softcap, None) if off is None else (softcap + off, softcap, softcap + off)
    return None, softcap, None if off is None else softcap + off


def caps_table(totals: Sequence[TotalsRow], rows: Sequence[KitRow]) -> dict[str, CapRow | None]:
    """The totals table as the strip reads it (``readTotals``), from the lines the page is made with and the rows of its kit."""
    worn, keys = 0, []
    for row in rows:
        chip = _HASTE_CHIP.fullmatch(row.haste.strip()) if row.haste else None
        if chip is None:
            continue
        number = int(chip.group(1))
        if number > worn:
            worn, keys = number, []
        if number == worn and row.new:
            keys.append(row.new)
    found: dict[str, CapRow | None] = dict.fromkeys(("haste", "ac", *CAPS_RESISTS, *CAPS_REGEN_STATS))
    for line in totals:
        if line.field not in found:
            continue
        cap_text = re.match(r"\s*(\d[\d,]*%?)", line.cap)
        found[line.field] = CapRow(
            value=parse_figure(line.value), cap=parse_cap(line.cap), shown=line.value, cap_shown=None if cap_text is None else cap_text.group(1), label=line.label,
            href=f"/rules/#{line.rule.id}", rule=line.rule.title, open=f"open test {line.rule.open_test}" if line.rule.open_test else None,
            worn=worn if line.field == "haste" else 0, worn_keys=tuple(keys) if line.field == "haste" else (),
        )  # fmt: skip
    return found


def caps_strip(
    table: Mapping[str, CapRow | None], *, scores_haste: bool = True, gear: Mapping[str, int] | None = None, off: int | None = None, setup: str | None = None
) -> CapsStrip:
    """The strip of the caps (``capsStrip``): a chip for the haste, the armour class, the five resists (the lowest and the highest) and each regeneration, from the totals table and the kit.

    The state of a regeneration is the gear's alone (the cap is on gear, and buffs add on top): where the rows do not give the gear (``gear`` None) the chip has the table's figure and the gear cap and
    no state. The armour class is held to the softcap and a shield's own armour class (:func:`ac_cap`); where the setup does not say whether a shield is worn, a state comes only from a figure under the
    softcap or over it with the most a shield could add, and else the chip has no state."""
    chips: list[CapChip] = []

    def usable(name: str) -> CapRow | None:
        found = table.get(name)
        return found if found is not None and found.cap is not None and found.value is not None else None

    haste = usable("haste")
    if haste is not None:
        state = cap_state(haste.value, haste.cap) if scores_haste else "unscored"
        worn = haste.worn > 0 and haste.worn != haste.value
        chips.append(
            CapChip("haste", "haste", "Haste", f"{haste.shown} of {haste.cap_shown}", state or "", caps_state_words("haste", state) if scores_haste and state else CAPS_UNSCORED, haste.href, haste.rule, haste.open,
                    worn=haste.worn if worn else None, worn_keys=" ".join(haste.worn_keys) if worn else "")
        )  # fmt: skip
    ac = usable("ac")
    if ac is not None:
        cap, least, most = ac_cap(ac.cap, setup, off)
        state = cap_state(ac.value, cap) if cap is not None else "under" if ac.value < least else "over" if most is not None and ac.value > most else None
        if state is not None:
            shield = f"softcap {least:,} and the shield's {cap - least:,}" if cap is not None and cap != least else None
            chips.append(CapChip("ac", "ac", "Armour class", f"{ac.shown} of {(least if cap is None else cap):,}", state, caps_state_words("ac", state), ac.href, ac.rule, ac.open, note=shield))
        else:
            chips.append(CapChip("ac", "ac", "Armour class", f"{ac.shown} of {least:,}", "plain", f"Softcap {least:,}, more with a shield", ac.href, ac.rule, ac.open))
    resists = [row for row in (table.get(name) for name in CAPS_RESISTS) if row is not None and row.cap is not None and row.value is not None]
    if resists:
        low = resists[0]
        high = resists[0]
        for row in resists:
            if row.value < low.value:
                low = row
            if row.value > high.value:
                high = row
        state = cap_state(low.value, low.cap)
        chips.append(CapChip("resist", "resist", "Resists", f"{low.shown} to {high.shown} of {low.cap_shown}", state, caps_state_words("resist", state), low.href, low.rule, low.open))
    for name in CAPS_REGEN_STATS:
        regen = usable(name)
        if regen is None:
            continue
        mine = None if gear is None else gear.get(name)
        if mine is not None:
            state = cap_state(mine, regen.cap)
            chips.append(CapChip(name, "regen", regen.label, f"gear {mine:,} of {regen.cap_shown}", state, caps_state_words("regen", state), regen.href, regen.rule, regen.open))
        else:
            chips.append(CapChip(name, "regen", regen.label, regen.shown, "plain", f"Gear cap {regen.cap_shown}", regen.href, regen.rule, regen.open))
    by_id = {chip.id: chip for chip in chips}
    told = lambda chip: chip.state if chip is not None and chip.state in ("under", "at", "over") else None  # noqa: E731
    regens = [state for state in (told(by_id.get(name)) for name in CAPS_REGEN_STATS) if state is not None]
    regen_state = None if not regens else regens[0] if all(state == regens[0] for state in regens) else "mixed"
    haste_chip = by_id.get("haste")
    groups = [
        ("haste", "haste", "unscored" if haste_chip is not None and haste_chip.state == "unscored" else told(haste_chip)),
        ("ac", "AC", told(by_id.get("ac"))),
        ("resist", "resists", told(by_id.get("resist"))),
        ("regen", "regen", regen_state),
    ]
    line = "Caps: " + ", ".join(f"{label} {'not scored' if state == 'unscored' else state}" for _, label, state in groups if state is not None)
    kinds = {chip.kind for chip in chips}
    key = " ".join(
        part
        for part in (
            CAPS_KEY_AT if "haste" in kinds or "resist" in kinds else None,
            CAPS_KEY_AC if "ac" in kinds else None,
            CAPS_KEY_REGEN if "regen" in kinds else None,
            CAPS_KEY_OPEN if any(chip.open for chip in chips) else None,
        )
        if part
    )
    rules = " ".join(dict.fromkeys(chip.href.removeprefix("/rules/#") for chip in chips if chip.href))
    return CapsStrip(tuple(chips), line, key, rules)


def runner_rows(view: data.RunnerUpView | None, new: Collection[str] = ()) -> tuple[RunnerRow, ...]:
    rows = []
    for index, label in enumerate(SLOT_LABELS):
        swaps = view.slots[index] if view is not None else ()
        rows.append(
            RunnerRow(
                label,
                tuple(
                    Swap(s.item.name, fmt_signed(display_int(s.delta)), deity_text(s.item.deity), new_keys(new, s.item))
                    for s in swaps
                ),
            )
        )
    return tuple(rows)


def robust_text(labels: tuple[str, ...] | None, scenario: data.Scenario) -> tuple[str, tuple[str, ...]]:
    """The summary sentence and the list of picks that depend on an assumption."""
    return robust_lines(labels, scenario)[:2]


def robust_lines(labels: tuple[str, ...] | None, scenario: data.Scenario, new: Collection[str] = ()) -> tuple[str, tuple[str, ...], tuple[str, ...]]:
    """:func:`robust_text` and, for each line of the list, the key of the new item it names (empty for none)."""
    if labels is None:
        return ("", (), ())
    depending = [(i, label) for i, label in enumerate(labels) if label != "robust"]
    held = len(labels) - len(depending)
    if not depending:
        return (f"All {len(labels)} picks hold in every check.", (), ())
    verb = "depends" if len(depending) == 1 else "depend"
    summary = f"{held} of {len(labels)} picks hold in every check. The other {len(depending)} {verb} on an assumption:"
    items = []
    keys = []
    for index, label in depending:
        item = scenario.kit[index]
        items.append(f"{SLOT_LABELS[index]}: {item.name if item else 'empty'} {EN_DASH} {label}")
        keys.append(new_keys(new, item))
    return (summary, tuple(items), tuple(keys))


def robust_note(robust: data.Robust) -> str:
    """What the robust-core box says for a view that has no seals: they exist for the default race at some tiers only."""
    tiers = [tier_label(tier) for tier in sorted({view.tier for view in robust.views})]
    if not tiers:
        return "Robustness checks were not computed for this trio."
    named = tiers[0] if len(tiers) == 1 else ", ".join(tiers[:-1]) + " and " + tiers[-1]
    return f"Robustness checks cover the default race at {named} only."


#: the longest description of a trio page: the one text of the head and of the card that a chat or a post makes of a link, which they cut off a little past this
TRIO_DESCRIPTION_MAX = 160


def description(scenario: data.Scenario, name: str, level: int, new: Collection[str] = ()) -> str:
    """The description of a trio page, which is also what a card made of a link to it says: the classes, the level, the first build and the tier of the default kit, and the items of a few places of it (the main hand,
    the chest and the head) as many as fit in :data:`TRIO_DESCRIPTION_MAX` characters, none if not one fits. It never names a new item (the spoiler filter: the head of a page is read by a search engine and by a program
    that makes a card, and no mark can hide it)."""
    picks = [scenario.kit[i].name for i in _DESCRIPTION_SLOTS if scenario.kit[i] is not None and not new_keys(new, scenario.kit[i])]
    lead = f"{name}, level {level}: the best {ROLE_LABELS[scenario.role]} kit at {tier_label(scenario.tier)} in all {data.KIT_SIZE} slots"
    while True:
        named = picks[0] if len(picks) == 1 else ", ".join(picks[:-1]) + " and " + picks[-1] if picks else ""
        text = f"{lead}, with {named}." if picks else f"{lead}."
        if len(text) <= TRIO_DESCRIPTION_MAX or not picks:
            return text
        picks.pop()


def trio_page(
    results: data.TrioResults,
    book: RuleBook,
    caps: Caps,
    pages: Collection[str] | None = None,
    vecs: Callable[[str, int], Any] | None = None,
    exalt: data.Exalt | None = None,
    racials: content.Racials | None = None,
    icons: Mapping[str, str] | None = None,
    no_melee: Collection[str] = (),
    piercer: Callable[[str], bool] | None = None,
    remote: bool = False,
    *,
    tables_root: Path | str,
    top: int = rules_module.DEFAULT_TOP_TIER,
    new: Collection[str] = (),
    pets: str | None = None,
    grows: Collection[str] = (),
) -> TrioPage:
    """The trio page with its default answer baked in. ``grows`` are the keys of the items of the item table whose negative stats grow with their tier (``negatives`` ``grow``): the page says so under a kit that wears one (:data:`NEGATIVES_KIT_LINE`). ``top`` is the top tier of the world of the build (:func:`trioforge.rules.top_tier`), the tier the page calls the endgame. ``remote`` is a remote build (the kit is worked out by the kit service): the one line that says where a kit is worked out says so. The answer is the view ``defaults.json`` names: its role, tier,
    evidence level (the wiki level: no item is strict in a release) and buffs, the best race there and that race's best setup. The page words no evidence level and offers no
    choice of one; the level is only the shard the page code reads (``default["ev"]``).

    ``pages`` are the keys of the items that have a page (:func:`kit_rows`). The page code paints other kits when a switch changes, and links their names the same way, by
    ``items_base``: it is set when pages are given, and they must then cover every item the page can show, so that a name the code paints is never a link that leads nowhere.
    Kits hold strict and wiki wearables only, and those have pages, so it holds; a ``ValueError`` that names the trio and the item says so when it does not, where a page that
    quietly lost every link would hide it.

    ``vecs`` gives an item of a key at a tier as the model sees it (:func:`tier_vecs` makes it from the item table): the rows then carry the stats of their items and, where the
    results have the why of the default kit, the line that says what each stat is worth and what the next best item is.

    ``exalt`` is the effects layer of the results (:func:`trioforge.site.data.load_exalt`): a trio that has its file gets the section Effects to exalt, which the page code fills when it is
    opened (:data:`EXALT_EFFECTS` and :data:`EXALT_TRIO` are the addresses it fetches); a trio without one, or results without the layer, have no section.

    ``racials`` are the racial abilities of the races (:func:`trioforge.site.content.load_racials`): the page then has the section "What each race gets you" for the races it names. They
    are shown and never scored, but for the ones :data:`SCORED_RACIALS` says the model scores; a page given none has no section.

    ``icons`` are the pictures of the items (an item's key to its asset: :func:`kit_rows`); the rows of the page given none have the pictures of their places.

    ``tables_root`` is the folder the races table (the starting stats and who can start the trio) is read from, laid out like the checkout (:func:`races_table`): a build gives the root of its own tables, the
    one the caps of the trio come from (``caps``: :func:`trio_caps`), and reads no race of the checkout; it is required, so that a caller that forgets it fails and does not read the checkout.

    ``new`` are the keys of the new items (:func:`trioforge.site.newitems.new_items`, the keys that the item table has): every row, line and name that names or describes one carries its key, so that the spoiler filter can hide it.

    ``pets`` is the address of the trio's Pet gear file (:func:`trioforge.site.petgear.file_address`) when the trio has a class that has a pet: the page then has the heading of the section and its trigger, a
    closed details element that names the file, and the section itself (its words and its weapons) is drawn from the file by a chunk of code when it is opened. None for any other trio: it has none of it."""
    meta = results.meta
    if pages is not None:
        unlinked = sorted(item.key for item in data.used_items(results) if item.key not in pages)
        if unlinked:
            more = f" (and {len(unlinked) - 1} more like it)" if len(unlinked) > 1 else ""
            raise ValueError(
                f"{meta.slug}: the trio page can show {unlinked[0]}{more}, which has no page of its own: every item a trio page can show must have one, "
                "since the page code links the names it paints by one base"
            )
    defaults = results.defaults
    shard = results.shards[(defaults.evidence, defaults.buffs)]
    role, tier, race, setup = defaults.role, defaults.tier, defaults.race, defaults.setup
    scenario = shard.scenario(race, role, tier, setup)
    assert scenario is not None
    name = trio_name(meta.trio)
    table = races_table(tables_root)
    race_opts = race_options(shard.races, trio=meta.trio, best=race, table=table)
    race_names = {o.code: o.name for o in race_opts}
    default_value: dict[str, float] = {}  # the F of each race in the default view, at its best setup (what the rows of defaults.json say, and what build.check_defaults holds the answer to)
    for code in shard.races:
        values = [sc.value for sc in (shard.scenario(code, role, tier, st) for st in data.default_setups(role, shard.setups_for(role))) if sc is not None]  # (the Bow setup of Tank and Melee damage is never the best setup)
        if values:
            default_value[code] = max(values)
    close = defaults.close_races  # (the data's list: the creation-legal races within the rule of the best, the default first, or empty when the best stands alone; the page judges nothing of its own)
    others = [code for code in close if code != race]
    close_names = tuple(race_names[code] for code in close)
    close_pct = close_percent(book)
    race_opts = [dataclasses.replace(o, close=True) if o.code in close else o for o in race_opts]
    cards, intro, more = (), "", ""
    spells = haste_spells(results.bundle.document)
    bonus = int(results.bundle.document["profile_common"]["haste_bonus"])
    spell = spells.get(defaults.buffs)
    haste_row, haste_box = haste_notes(*spell, caps.haste, bonus) if spell is not None else (HASTE_NOTE, "")
    totals = totals_rows(scenario, caps, book, haste_row)
    naked = rule_ref(book, "naked.rule")
    if racials is not None:
        cards, intro, more = race_cards(
            shard, scenario, default_value, race_names, race, others, defaults.runner_up, book, racials, slug=meta.slug,
            view_words=f"{ROLE_LABELS[role]} view at {tier_label(tier)} with {BUFF_PHRASES[defaults.buffs]}", close_pct=close_pct, table=table,
        )
    margin_rules = tuple(rule_ref(book, rule_id) for rule_id in ("roles.templates", *(("defaults.race_close_pct",) if close else ())))
    race_rules = tuple({ref.id: ref for ref in (*margin_rules, *(row.rule for row in totals), naked)}.values())
    role_setups = {r: shard.setups_for(r) for r in shard.roles}  # what the default level offers, which the page shows first
    stances = {r: results.bundle.document["roles"][r].get("stance") for r in shard.roles}  # (the builds that play a stance: ``stance.berserker``)
    played = next((s for s in stances.values() if s is not None), None)
    stance_note = "" if played is None else stance_sentence(played)
    stance_note_bow = "" if played is None else stance_sentence(played, bow=True, quiver=bow_words(results.bundle.document, book) is not None)
    # The page code shows the choices of whichever evidence level is picked next, and a level can have a setup the default level
    # has not (the shield setup, while the strict pool has no shield): every setup of any level gets a choice in the page, and
    # the ones the default level does not offer are hidden.
    every = {s for level in results.shards.values() for r in level.roles for s in level.setups_for(r)}
    all_setups = [s for s in data.SETUPS if s in every]
    words = bow_words(results.bundle.document, book, tier)
    # the seals are baked in only if they were made for the view the page opens on
    summary, items, items_new = robust_lines(results.robust.labels_for(race, role, tier, setup, defaults.evidence, defaults.buffs), scenario, new)
    others, others_new = other_setup_lines(shard, scenario, new)
    weapons = weapon_options(shard, race, role, tier)
    said = weapons_verdict(weapons, setup, setup, no_melee=role in no_melee)
    runner_view = results.runnerups.view(race, role, tier)
    if runner_view is not None and runner_view.setup != setup:
        runner_view = None  # runner-ups are for the role's best setup only
    rows = kit_rows(scenario, pages, vecs, defaults.why, runner_view, icons, new)
    gear, off = kit_facts(rows)
    caps_line = caps_strip(caps_table(totals, rows), scores_haste=role not in no_melee, gear=gear, off=off, setup=setup)
    value, gain = display_int(scenario.value), display_int(scenario.gain)
    return TrioPage(
        slug=meta.slug,
        name=name,
        level=meta.level,
        title=f"{name} best gear, level {meta.level} · TrioForge",
        description=description(scenario, name, meta.level, new),
        best_name=race_names[race],
        runner_up_name=race_names[defaults.runner_up],
        margin=fmt_signed(display_int(defaults.margin)),
        close_names=close_names,
        close_all=bool(close) and len(close) >= sum(1 for o in race_opts if o.legal),
        close_others=max(0, len(close) - 1),
        close_pct=close_pct,
        flips=flip_text(defaults.flips),
        flips_more=flips_more(defaults.flips),
        races=tuple(race_opts),
        roles=tuple(
            RoleOption(r, ROLE_LABELS[r], ROLE_HINTS[r], role_setups[r], r == role, ROLE_RULES.get(r) and rule_ref(book, ROLE_RULES[r]), STANCE_PHRASE if stances[r] else "", r in no_melee, no_agility(stances[r]))
            for r in shard.roles
        ),
        tiers=tuple(
            TierOption(t, tier_label(t), endgame_label(t, top), t == tier)
            for t in shard.tiers
        ),
        setups=tuple(
            SetupOption(s, SETUP_LABELS[s], SETUP_PHRASES[s], s in role_setups[role], s == setup) for s in all_setups
        ),
        buffs=tuple(BuffOption(b, BUFF_LABELS[b], BUFF_PHRASES[b], b == defaults.buffs) for b in BUFF_CHOICES),
        weight_groups=tuple(results.bundle.document["weight_groups"]["groups"]),
        no_mana=all(float(row["weights"].get("MANA", 0)) == 0 for row in results.bundle.document["roles"].values()),
        default={"race": race, "role": role, "tier": tier, "setup": setup, "ev": defaults.evidence, "buffs": defaults.buffs},
        verdict_race=race_names[race],
        verdict_role=ROLE_LABELS[role],
        verdict_tier=tier_label(tier),
        verdict_setup=SETUP_LABELS[setup],
        role_hint=ROLE_HINTS[role],
        assume_buffs=BUFF_PHRASES[defaults.buffs],
        assume_setup=SETUP_PHRASES[setup],
        assume_haste=haste_text(scenario.haste_assumed),
        summary_assumes=", ".join([SETUP_PHRASES[setup], *([STANCE_PHRASE] if stances[role] else []), BUFF_PHRASES[defaults.buffs]]),
        runnerups_assumes=f"{BUFF_PHRASES[defaults.buffs]}, the role's best weapon setup and the role's own weights",
        rows=rows,
        value=fmt_int(value),
        gain=fmt_signed(gain),
        totals=totals,
        w_setup=SETUP_LABELS[setup],
        w_main=_hand_names(scenario)[0],
        w_off=_hand_names(scenario)[1],
        w_others=others,
        w_range=_range_name(scenario),
        bow_note=BOW_NOTE if words is None else BOW_NOTE_SHOT,
        bow_words=words,
        bow_attrs=words is not None and "ranged" in every and (setup != "ranged" or words.tiered),
        weapons_rule=rule_ref(book, "weapons.damage_weight"),
        bow_rule=rule_ref(book, "weapons.ranged_factor"),
        roles_rule=rule_ref(book, "roles.templates"),
        runnerups=runner_rows(runner_view, new),
        runnerups_available=runner_view is not None,
        runnerups_files=results.runnerups.roles(),  # the files the page may ask for: one for each role, with every tier of the run in it
        robust_summary=summary,
        robust_items=items,
        robust_note=robust_note(results.robust),
        data_base=f"/data/{meta.slug}/",
        release=meta.data_tag,
        rules_version=meta.rules_version,
        margin_rules=margin_rules,
        tier_rules=tuple(rule_ref(book, rule_id) for rule_id in ("tier.stat_rule", "tier.arrival", "tier.exp_needed")),
        haste_rules=tuple(rule_ref(book, rule_id) for rule_id in (caps.haste_rule, "haste.worn_per_tier")),
        delta_rules=tuple(rule_ref(book, rule_id) for rule_id in ("roles.templates",)),
        aa=tuple((label, rule_ref(book, rule_id)) for label, rule_id in _aa_labels(caps.cs_rank, caps.pe, caps.nd_rank)),
        aa_seal=weakest([rule_ref(book, rule_id) for _, rule_id in _aa_labels(caps.cs_rank, caps.pe, caps.nd_rank)]),
        race_picture=art.race_picture(race),
        items_base=ITEM_BASE if pages is not None else "",
        kit_stats=vecs is not None,
        kit_why=vecs is not None and defaults.why is not None,
        stat_rules=tuple(rule_ref(book, rule_id) for rule_id in stat_rule_ids(_carries_amplified(scenario, vecs))) if vecs is not None else (),
        exalt_files=(EXALT_EFFECTS, EXALT_TRIO.format(slug=meta.slug)) if exalt is not None and exalt.has(meta.slug) else None,
        race_cards=cards,
        race_intro=intro,
        race_more=more,
        haste_per_tier=caps.haste_per_tier,
        amp_haste=caps.amp_haste,
        amp_haste_tier=caps.amp_haste_tier,
        stance_note=stance_note,
        stance_note_bow=stance_note_bow,
        stance_rules=(rule_ref(book, "stance.berserker"),) if stance_note else (),
        haste_spells_json=json.dumps({key: list(pair) for key, pair in spells.items()}, separators=(",", ":")) if spells else "",
        haste_free=caps.haste - bonus,
        haste_bonus=bonus,
        haste_box_note=haste_box,
        assume_stance=STANCE_PHRASE if stances[role] else "",
        race_rules=race_rules if cards else (),
        naked_rule=naked if cards else None,
        reinc=reincarnation_box(),
        role_note=role_note(role, shard.roles, no_melee),
        negatives=tuple(sorted(grows)),
        negatives_baked=negatives_places(scenario, grows),
        piercing=piercing_places(scenario, piercer) if piercer is not None and "ROG" in meta.trio else None,
        stab=(STAB_HINT_REMOTE if remote else STAB_HINT) if "ROG" in meta.trio else None,
        stab_nomain=" ".join(weapons_module.TWO_HANDER_MAIN_SETUPS) if "ROG" in meta.trio else "",
        w_main_new=new_keys(new, scenario.kit[20]),
        w_off_new=new_keys(new, scenario.kit[21]),
        w_range_new=new_keys(new, scenario.kit[data.SLOT_INSTANCES.index("RANGE")]),
        w_others_new=others_new,
        robust_new=items_new,
        pets=pets,
        verdict=said.text,
        verdict_names=said.names,
        verdict_new=" ".join(key for key in said.keys if key in new),
        verdict_switch=tuple((code, SETUP_PHRASES[code]) for code in shard.setups_for(role) if code != setup),
        caps=caps_line if caps_line.chips else None,
    )


# ---- the item page ---------------------------------------------------------------------------------------------------------------


#: the tiers a page shows in a world of ten tiers, +0 to +10 (:func:`tiers_of` says them for the top of another world): every one is worked out by ``at_tier``, none is estimated from the others
TIERS = tuple(range(rules_module.DEFAULT_TOP_TIER + 1))
#: the most trios an item page names as the ones it is best for; the others are counted
BEST_FOR_MAX = 20
TITLE_SUFFIX = " · TrioForge"
DESCRIPTION_MAX = 240
#: a slot of the table, as a page says it (the places of a kit have their own labels, :data:`SLOT_LABELS`; these are the groups an item lists)
SLOT_NAMES = {
    "HEAD": "Head", "FACE": "Face", "EAR": "Ear", "NECK": "Neck", "SHOULDERS": "Shoulders", "ARMS": "Arms", "BACK": "Back", "WRIST": "Wrist",
    "HANDS": "Hands", "FINGER": "Finger", "CHEST": "Chest", "LEGS": "Legs", "FEET": "Feet", "WAIST": "Waist", "RANGE": "Range",
    "PRIMARY": "Main hand", "SECONDARY": "Off hand", "ANY": "Any slot", "AMMO": "Ammo", "CHARM": "Charm", "POWERSOURCE": "Power source",
}  # fmt: skip
#: the row of a stat in the table of tiers
STAT_LABELS = {
    "AC": "AC", "STR": "Strength", "STA": "Stamina", "AGI": "Agility", "DEX": "Dexterity", "WIS": "Wisdom", "INT": "Intelligence",
    "CHA": "Charisma", "HP": "Hit points", "MANA": "Mana", "END": "Endurance", "ATK": "Attack", "HPREG": "HP regen",
    "MANAREG": "Mana regen", "ENDREG": "Endurance regen", "HASTE": "Haste (%)", "FIRE": "Fire resist", "COLD": "Cold resist",
    "MAGIC": "Magic resist", "POISON": "Poison resist", "DISEASE": "Disease resist", "CORRUPTION": "Corruption resist",
    "WEIGHT": "Weight (stone)", "DAMAGE": "Damage", "DELAY": "Delay",
    "HEROIC_STR": "Heroic strength", "HEROIC_STA": "Heroic stamina", "HEROIC_AGI": "Heroic agility", "HEROIC_DEX": "Heroic dexterity", "HEROIC_WIS": "Heroic wisdom", "HEROIC_INT": "Heroic intelligence",
}  # fmt: skip
#: where an item comes from, in the order the trio page words it (a drop, a quest, a vendor, a recipe, foraging): the key of the table's ``source`` and the label of the line
SOURCE_LINES = (("drops", "Drops in"), ("quests", "Quests"), ("sold", "Vendors in"), ("crafted", "Crafted"), ("forage", "Foraged in"))
LORE_TEXT = "Yes (only one can be carried)"
#: the codes the evidence ladder gives to the evidence of an item, the reasons that it is at its level (data/evidence.py: classify). A page never shows one: the item table keeps the
#: reasons of the public catalog on an item that a seen flag made strict, so one of them (the reason the item was hidden or disputed for) would tell that a sighting rescued it, and a
#: page words no evidence at all. A test holds this list and the notes below to the codes the ladder's source gives, so that a new code has to be worded
#: or set aside here before a page can meet it.
EVIDENCE_CODES = frozenset(
    {
        "removed-by-patch", "removed-by-research", "seen-in-game", "community-report", "community-report-outweighed", "eql-catalog", "conflict-note", "wiki-marked-not-in-eql",
        "wiki-marked-removed", "wiki-marked-unconfirmed", "out-of-era-tag-live-zone", "conflicting-era-tags", "zone-unreleased", "zones-unmapped", "zones-not-in-eql",
        "out-of-era", "cultural-container", "out-of-era-ingredient", "no-known-source", "held-until-real", "duplicate-row",
    }
)  # fmt: skip
#: the notes that are about the item and not about its evidence (data/evidence.py: NOTE_CODES), the only codes a page shows, each as the seal that says where the claim comes from and a
#: sentence. The table has the code and not the sentence, so the sentence is the ladder's, made general where the ladder's names the cause
ITEM_NOTES = {
    "not-for-bis": (
        "model",
        "Kept in the catalog and not used for best-in-slot: a temporary item, one a quest takes on hand-in, one open to no class or race, or a hand weapon that cannot be scored.",
    ),
    "not-for-default-kits": ("model", "Deity-locked: left out of default kits, offered as a runner-up."),
    "source-eql-tools": ("player", "Stats and drop sources are read from the EQ Legends Tools page of the item, the source of truth for it."),
    "wiki-marked-revamped": ("player", "The wiki page is marked as revamped: its stats or sources may have changed."),
}


@dataclass(frozen=True)
class Fact:
    label: str
    value: str


@dataclass(frozen=True)
class TierRow:
    """A row of a table of tiers: the stat (``key``: a stat of the model, ``HASTE``, a school, ``WEIGHT``, or ``DAMAGE`` and ``DELAY`` of a weapon), its label, and the figure for each tier."""

    key: str
    label: str
    cells: tuple[str, ...]


@dataclass(frozen=True)
class WeaponTable:
    skill: str | None
    two_handed: bool
    bonus: str | None
    rows: tuple[TierRow, ...]
    #: the rules the damage follows: the rate of a tier first, and the Amplification after it where the damage at the top tier includes the weapon term of its rule
    rules: tuple[RuleRef, ...]
    #: whether the rules count a damage bonus that an item page lists (:func:`trioforge.rules.listed_bonus_counts`): the sentence under the table says that the bonus does not change with the tier only where they do. It is a fact of the rules, the same for every weapon, whatever the weapon lists.
    bonus_counts: bool


@dataclass(frozen=True)
class Part:
    """A piece of a line of sources: some words and, when the zone or creature they name has a page, its address."""

    text: str
    href: str | None = None


@dataclass(frozen=True)
class SourceLine:
    """A line of the sources of an item: its ``label`` and its words. ``parts`` is the same words in pieces, those that name a zone or a creature with their address; a line without them is its ``text``."""

    label: str
    text: str
    parts: tuple[Part, ...] = ()


@dataclass(frozen=True)
class EffectLine:
    """An effect an item has: what kind it is (as the page says it), its name and what the catalog adds in brackets (a casting time, a level)."""

    kind: str
    name: str
    detail: str = ""


@dataclass(frozen=True)
class UseTable:
    """The kits that wear an item, or have it as a runner-up, by build (a row) and tier (a column)."""

    caption: str
    tiers: tuple[str, ...]
    rows: tuple[TierRow, ...]


@dataclass(frozen=True)
class ItemUse:
    """What the published best kits say of an item (:mod:`trioforge.site.reverse`): the sentence at the top of its page, the two tables under it (None where no kit has the item) and the address of the file that
    has the trios, which the page fetches when the visitor opens the detail (None for an item no kit names)."""

    verdict: str
    worn: UseTable | None = None
    runner: UseTable | None = None
    data: str | None = None


@dataclass(frozen=True)
class EvidenceNote:
    seal: str
    icon: str
    seal_label: str
    text: str


@dataclass(frozen=True)
class TrioLink:
    slug: str
    name: str


@dataclass(frozen=True)
class ItemPage:
    """Everything an item page says, as data the template prints."""

    key: str
    name: str
    title: str
    description: str
    facts: tuple[Fact, ...]
    tiers: tuple[str, ...]
    rows: tuple[TierRow, ...]
    rules: tuple[RuleRef, ...]
    weapon: WeaponTable | None
    sources: tuple[SourceLine, ...]
    notes: tuple[EvidenceNote, ...]
    best_for: tuple[TrioLink, ...]
    best_more: int
    wiki_title: str | None  # the credit to the wiki page the item was read from; all three are None for an item that has no wiki page (its page has no credit)
    wiki_revid: int | None
    wiki_href: str | None
    icon: str | None = None  # the icon of what the item is (``art.own_icon``), else that of its slot (``art.item_icon``), drawn beside its name, or None when there is none
    origin_name: str | None = None  # the site the item's stats and drops were read from when it is not the wiki (EQ Legends Tools), and the address of the item's page there; both None otherwise
    origin_href: str | None = None
    new: bool = False  # whether the item is a new item (the spoiler filter hides its name, stats, sources and credits on this page until the visitor shows them)
    no_upgrade: str | None = None  # the sentence of an item that cannot be upgraded (the page then has the +0 column only), else None
    negatives_note: str | None = None  # the note of an item whose negative stats grow with its tier (:data:`NEGATIVES_GROW_NOTE`), else None
    no_upgrade_why: str | None = None  # and who says so (:data:`NO_UPGRADE_WHY`), when the catalog says; None for an item that can be upgraded and for one whose source is not known
    use: ItemUse | None = None  # what the published best kits say of it (None for a build that has no kits to say it from, as a page made by hand)
    effects: tuple[EffectLine, ...] = ()
    release: str = ""  # the data release the page was made for, which the files its script reads are held to


def default_kit_keys(results: data.TrioResults) -> frozenset[str]:
    """The keys of the items the default answer of a trio wears: the kit of the scenario ``defaults.json`` names (the view, the best race and its best setup), the answer the page opens on."""
    defaults = results.defaults
    shard = results.shards[(defaults.evidence, defaults.buffs)]
    scenario = shard.scenario(defaults.race, defaults.role, defaults.tier, defaults.setup)
    if scenario is None:
        raise ValueError(f"{results.meta.slug}: the default view has no scenario")
    return frozenset(item.key for item in scenario.kit if item is not None)


def _stone(tenths: int) -> str:
    """A weight in tenths of a stone, as a page writes it: ``40`` is ``4.0``."""
    return f"{tenths // 10}.{tenths % 10}"


def _list_text(names: Sequence[str], more: int = 0) -> str:
    text = ", ".join(names)
    return f"{text} and {fmt_int(more)} more" if more else text


def _ordered(codes: Sequence[str], order: Sequence[str]) -> list[str]:
    """``codes`` in the order of ``order``, those it does not know last, in the order they came."""
    known = [code for code in order if code in codes]
    return known + [code for code in codes if code not in order]


def _rows(vecs: Sequence[Any]) -> tuple[TierRow, ...]:
    from trioforge.model import items as item_model

    rows = []

    def add(key: str, values: Sequence[str]) -> None:
        rows.append(TierRow(key, STAT_LABELS[key], tuple(values)))

    for key in (*item_model.STAT_KEYS, *item_model.REGEN_KEYS):
        figures = [vec.stats.get(key, 0) for vec in vecs]
        if any(figures):
            add(key, map(fmt_int, figures))
    for key in item_model.HEROIC_KEYS:  # (the heroic stats of the Amplification, which an item has at the top tier only)
        figures = [vec.heroic.get(key, 0) for vec in vecs]
        if any(figures):
            add(f"HEROIC_{key}", map(fmt_int, figures))
    figures = [vec.haste for vec in vecs]
    if any(figures):
        add("HASTE", map(fmt_int, figures))
    for key in item_model.SV_KEYS:
        figures = [vec.sv.get(key, 0) for vec in vecs]
        if any(figures):
            add(key, map(fmt_int, figures))
    if vecs[0].weight_known:
        add("WEIGHT", [_stone(vec.weight10) for vec in vecs])
    return tuple(rows)


def _rules_of(rows: Sequence[TierRow], book: RuleBook, amplified: bool = False) -> tuple[RuleRef, ...]:
    """The rules the rows follow, each with its seal: the stat rule for the stats and the resists, the Amplification for the heroic stats (and, with ``amplified``, for a row of the table that it changed at the top tier
    without a heroic row of its own: the fifth of a stat or a resist, the worn haste), the step of worn haste, the step of regeneration and the percent and the floor of the weight."""
    from trioforge.model import items as item_model

    keys = {row.key for row in rows}
    wanted = []
    if keys & {*item_model.STAT_KEYS, *item_model.SV_KEYS}:
        wanted.append("tier.stat_rule")
    if (amplified and keys) or any(key.startswith("HEROIC_") for key in keys):  # (an item with no row has no table to name a rule under)
        wanted.append("tier.amplification")
    if "HASTE" in keys:
        wanted.append("haste.worn_per_tier")
    if keys & set(item_model.REGEN_KEYS):
        wanted.append("regen.per_tier")
    if "WEIGHT" in keys:
        wanted.extend(["tier.weight_pct", "tier.weight_floor"])
    return tuple(rule_ref(book, rule_id) for rule_id in wanted)


def _weapon(vecs: Sequence[Any], book: RuleBook, bonus_counts: bool, upgradable: bool = True) -> WeaponTable | None:
    """The table of the damage and delay of a weapon at each tier, with the rules the damage follows: the rate of a tier, and the Amplification where a damage of the table (the one at the top tier) includes its term. A weapon that
    cannot be upgraded (``upgradable`` false) has one column, +0, and no rule that raises its damage."""
    weapon = vecs[0].weapon
    if weapon is None:
        return None
    rows = (
        TierRow("DAMAGE", STAT_LABELS["DAMAGE"], tuple(fmt_int(vec.weapon.dmg) for vec in vecs)),
        TierRow("DELAY", STAT_LABELS["DELAY"], tuple(fmt_int(vec.weapon.delay) for vec in vecs)),
    )
    bonus = None if weapon.bonus is None else fmt_int(weapon.bonus)
    wanted = ["tier.weapon_damage_pct", *(["tier.amplification"] if any(vec.amplified_damage for vec in vecs) else [])] if upgradable else []
    return WeaponTable(weapon.skill, weapon.two_handed, bonus, rows, tuple(rule_ref(book, rule_id) for rule_id in wanted), bonus_counts)


def _facts(record: Mapping[str, Any], original: Mapping[str, Any], vec: Any) -> tuple[Fact, ...]:
    slots = [SLOT_NAMES.get(slot, slot.title()) for slot in record["slots"]]
    classes = original["classes"]
    races = original["races"]
    if any(str(code).upper() == "ALL" for code in classes):
        class_text = "All"
    else:
        class_text = ", ".join(CLASS_NAMES.get(code, code) for code in _ordered(classes, CLASS_CODES)) or "None"
    if any(str(code).upper() == "ALL" for code in races):
        race_text = "All"
    else:
        race_text = ", ".join(sorted(races_module.RACE_NAMES.get(code, code) for code in races)) or "None"  # by name, as the race switch of a trio page lists them
    facts = [
        Fact("Slot" if len(slots) == 1 else "Slots", ", ".join(slots)),
        Fact("Classes", class_text),
        Fact("Races", race_text),
    ]
    if original["deity"]:
        facts.append(Fact("Deity", deity_text(tuple(original["deity"]))))
    if "lore" in original["flags"]:
        facts.append(Fact("Lore", LORE_TEXT))
    if original.get("item_type"):
        facts.append(Fact("Type", str(original["item_type"])))
    facts.append(Fact("Weight", f"{_stone(vec.weight10)} stone" if vec.weight_known else "not listed"))
    return tuple(facts)


def _sources(source: Mapping[str, Any] | None, mobs: Mapping[str, Sequence[str]] | None = None) -> tuple[SourceLine, ...]:
    """The lines of the sources the table holds: the zones it drops in, the quests, the zones that sell it, the recipes and the zones it is foraged in, each with the number of places
    that did not fit in the table (``more``). ``mobs`` is what the catalog says of the creatures that drop the item, by zone (the build reads it, :func:`trioforge.site.build.drop_mobs`): each zone of
    the drops is followed by them by the one rule of every place that says who drops an item (:func:`trioforge.precompute.shards.zone_text`: one or two named, ``various`` for more, none for none)."""
    from trioforge.precompute import shards  # (here and not at the top: the module pulls in the model, which a page of the site does not otherwise need)

    if not source:
        return ()
    more = source.get("more") or {}
    lines = []
    for kind, label in SOURCE_LINES:
        if kind == "crafted":
            if source.get("crafted"):
                count = source["crafted"]
                lines.append(SourceLine(label, f"{fmt_int(count)} recipe{'' if count == 1 else 's'}"))
        elif source.get(kind):
            names = [shards.zone_text(zone, (mobs or {}).get(zone, ())) for zone in source[kind]] if kind == "drops" else source[kind]
            lines.append(SourceLine(label, _list_text(names, more.get(kind, 0))))
    return tuple(lines)


def _notes(key: str, codes: Sequence[str]) -> tuple[EvidenceNote, ...]:
    """The notes of an item that its page shows: those of the codes of its record that are about the item (:data:`ITEM_NOTES`), in the order of the table. A code that is a reason of
    the evidence (:data:`EVIDENCE_CODES`) is left out whatever the item's level is, and a code that is neither is a ``ValueError`` that names the item: a page says nothing that it does
    not know the meaning of, and never shows a code raw."""
    for code in codes:
        if code not in ITEM_NOTES and code not in EVIDENCE_CODES:
            raise ValueError(
                f"item {key}: the evidence code {code!r} is not one the ladder gives, so no page can say what it means "
                "(word it in view.ITEM_NOTES or list it in view.EVIDENCE_CODES)"
            )
    notes = []
    for code in codes:
        if code in ITEM_NOTES:
            seal, text = ITEM_NOTES[code]
            notes.append(EvidenceNote(seal, SEAL_ICON[seal], SEALS[seal][0], text))
    return tuple(notes)


def _description(name: str, top: int | None = rules_module.DEFAULT_TOP_TIER) -> str:
    """The description of an item page: ``top`` is the top tier of its table, and ``None`` for an item that cannot be upgraded (its stats are the one column of +0)."""
    rest = ": its stats, where it comes from, and the trios it is best for." if top is None else f": stats at every tier from +0 to +{top}, where it comes from, and the trios it is best for."
    room = DESCRIPTION_MAX - len(rest)
    return (name if len(name) <= room else name[: room - 1].rstrip() + "…") + rest


def has_wiki_page(record: Mapping[str, Any]) -> bool:
    """Whether the item of a record of the item table has a page on the wiki: its record has the id of that page. An item with none (its key starts with ``r``) was not read from the wiki."""
    return record.get("id") is not None


#: how many creatures of one zone, and how many vendors of one zone, a line of the sources of an item names before it says how many more there are (the page of the zone has them all)
CREATURES_SHOWN = 6
VENDORS_SHOWN = 5
UPGRADE_HREF = "/#picker"
EFFECT_KINDS = {"click": "Click", "proc": "Proc", "focus": "Focus", "worn": "Worn", "other": "Other"}
_EFFECT_PREFIX = re.compile(r"^(?:[A-Za-z]+ )?Effect:\s*")


def _comma(items: Sequence[Sequence[Part]], last: str | None = None) -> list[Part]:
    """Lists of parts joined with commas (and ``last`` before the final one when it is given)."""
    parts: list[Part] = []
    for number, item in enumerate(items):
        if number:
            parts.append(Part(f" {last} " if last and number == len(items) - 1 else ", "))
        parts.extend(item)
    return parts


def _line(label: str, parts: Sequence[Part]) -> SourceLine:
    return SourceLine(label, "".join(part.text for part in parts), tuple(parts))


def _zone_part(name: str, table: zones.ZoneTable | None) -> Part:
    return Part(name, table.link(name) if table is not None else None)


def _more(count: int, href: str | None) -> list[Part]:
    return [Part(f"{fmt_int(count)} more", href)]


def linked_sources(lines: Sequence[SourceLine], table: zones.ZoneTable | None, source: Mapping[str, Any] | None) -> tuple[SourceLine, ...]:
    """The lines of the summary of the item table (:func:`_sources`) with each zone named in them linked to its page, where it has one. The words are the same."""
    if not lines or table is None or not source:
        return tuple(lines)
    found = []
    for line in lines:
        names = {"Drops in": source.get("drops"), "Vendors in": source.get("sold"), "Foraged in": source.get("forage")}.get(line.label)
        if not names:
            found.append(line)
            continue
        parts: list[Part] = []
        rest = line.text
        for name in names:  # (the text says the zones in this order, each followed by its creatures in brackets when it has any)
            at = rest.find(name)
            if at < 0:
                parts = []
                break
            parts.extend([Part(rest[:at]), _zone_part(name, table)])
            rest = rest[at + len(name):]
        found.append(_line(line.label, [*parts, Part(rest)]) if parts else line)
    return tuple(found)


def full_sources(sources: zones.Sources, table: zones.ZoneTable | None) -> tuple[SourceLine, ...]:
    """Every place an item comes from, one line for each kind (a drop, a quest, a vendor, a recipe, foraging) in the order the page always gave them, with the zone of each place and each creature that has a
    place on a page of the site linked to it. A zone is named by all its creatures up to :data:`CREATURES_SHOWN` (then how many more, linking to the zone), a zone with vendors by up to
    :data:`VENDORS_SHOWN` of them. A summary of the item table (``sources.full`` is false) has only what it keeps: the zones, and how many more the table had no room for."""
    lines: list[SourceLine] = []
    more = sources.more
    if sources.drops:
        named = [dataclasses.replace(place, creatures=(), various=False) for place in sources.drops] if not sources.full else sources.drops  # (a summary of the item table says the zones alone, as the page always did)
        brackets = any(place.creatures or place.various for place in named)
        entries: list[list[Part]] = []
        for place in named:
            entry = [_zone_part(place.zone, table)]
            if place.creatures:
                shown = place.creatures[:CREATURES_SHOWN]
                overflow = len(place.creatures) > len(shown)
                names = [[Part(name, table.creature_link(place.zone, name) if table is not None else None)] for name in shown]
                if overflow:
                    names.append(_more(len(place.creatures) - len(shown), table.link(place.zone) if table is not None else None))
                entry += [Part(" (")] + _comma(names, "and" if overflow else None) + [Part(", and others)" if place.various and not overflow else ")")]
            elif place.various:
                entry.append(Part(" (various)"))
            entries.append(entry)
        parts = _join_entries(entries, "; " if brackets else ", ")
        if more.get("drops"):
            parts += [Part(f" and {fmt_int(more['drops'])} more")]
        lines.append(_line("Drops in", parts))
    if sources.quests:
        entries = []
        for quest in sources.quests:
            entry = [Part(quest.shown)]
            where: list[Part] = []
            if quest.giver:
                where.append(Part(f"given by {quest.giver}"))
            if quest.zone:
                where += [Part(" in " if quest.giver else "starts in "), _zone_part(quest.zone, table)]
            if where:
                entry += [Part(" (")] + where + [Part(")")]
            entries.append(entry)
        parts = _join_entries(entries, "; " if any(len(entry) > 1 for entry in entries) else ", ")
        if more.get("quests"):
            parts += [Part(f" and {fmt_int(more['quests'])} more")]
        lines.append(_line("Quests", parts))
    if sources.vendors:
        by_zone: dict[str | None, list[str]] = {}
        for vendor in sources.vendors:
            names = by_zone.setdefault(vendor.zone, [])
            if vendor.npc and vendor.npc not in names:
                names.append(vendor.npc)
        entries = []
        for zone, npcs in by_zone.items():
            entry = [_zone_part(zone, table)] if zone else [Part("a zone the catalog does not name")]
            if npcs:
                shown = npcs[:VENDORS_SHOWN]
                names = [[Part(name)] for name in shown]
                if len(npcs) > len(shown):
                    names.append(_more(len(npcs) - len(shown), table.link(zone) if table is not None and zone else None))
                entry += [Part(": ")] + _comma(names, "and" if len(npcs) > len(shown) else None)
            entries.append(entry)
        parts = _join_entries(entries, "; " if any(len(entry) > 1 for entry in entries) else ", ")
        if more.get("sold"):
            parts += [Part(f" and {fmt_int(more['sold'])} more")]
        lines.append(_line("Vendors in", parts))
    if sources.recipes:
        if sources.full:
            entries = []
            for recipe in sources.recipes:
                words = recipe.container or "a recipe"
                entries.append([Part(words + (": " + ", ".join(recipe.ingredients) if recipe.ingredients else ""))])
            lines.append(_line("Crafted", _join_entries(entries, "; ")))
        else:
            count = len(sources.recipes)
            lines.append(SourceLine("Crafted", f"{fmt_int(count)} recipe{'' if count == 1 else 's'}"))
    if sources.foraged:
        parts = _comma([[_zone_part(zone, table)] for zone in sources.foraged])
        if more.get("forage"):
            parts += [Part(f" and {fmt_int(more['forage'])} more")]
        lines.append(_line("Foraged in", parts))
    return tuple(lines)


def _join_entries(entries: Sequence[Sequence[Part]], separator: str) -> list[Part]:
    parts: list[Part] = []
    for number, entry in enumerate(entries):
        if number:
            parts.append(Part(separator))
        parts.extend(entry)
    return parts


def effect_lines(effects: Sequence[Mapping[str, Any]] | None) -> tuple[EffectLine, ...]:
    """The effects an item has, as the catalog lists them: the kind (click, proc, focus, worn), the name and what the wiki's own words say after the name in brackets (a click that works from a bag, a casting time, a
    level). The same effect that the wiki says twice (a proc named both a combat and a proc effect) is said once."""
    found: dict[tuple[str, str, str], EffectLine] = {}
    for effect in effects or ():
        kind, name = str(effect.get("kind", "other")), str(effect.get("name") or "").strip()
        if not name:
            continue
        raw = _EFFECT_PREFIX.sub("", str(effect.get("raw") or ""), count=1)
        detail = raw[len(name):].strip() if raw.startswith(name) else ""
        line = EffectLine(EFFECT_KINDS.get(kind, EFFECT_KINDS["other"]), name, detail)
        found.setdefault((line.kind, line.name, line.detail), line)
    return tuple(found.values())


def _use_table(use: reverse.Use, index: reverse.KitIndex, worn: bool, caption: str) -> UseTable | None:
    cells = use.worn if worn else use.runner
    if not cells:
        return None
    rows = []
    for role in index.roles:
        figures = [len(cells.get((role, tier), ())) for tier in index.tiers]
        if any(figures):
            rows.append(TierRow(role, ROLE_LABELS.get(role, role), tuple(fmt_int(figure) for figure in figures)))
    return UseTable(caption, tuple(tier_label(tier) for tier in index.tiers), tuple(rows))


def item_use(key: str, index: reverse.KitIndex) -> ItemUse:
    """What the published best kits say of an item (the sentence and the two tables, from :mod:`trioforge.site.reverse`), with the address of the file of its trios when some kit names it."""
    use = index.of(key)
    verdict = reverse.verdict(use, index, ROLE_LABELS)
    named = bool(use.worn or use.runner)
    return ItemUse(
        verdict,
        _use_table(use, index, True, "Number of kits that wear it, by build and tier"),
        _use_table(use, index, False, "Number of kits that have it as a runner-up and do not wear it, by build and tier"),
        "/data/" + reverse.ITEM_USE_NAME.format(key=key) if named else None,
    )


def item_title(name: str) -> str:
    """The title of the page of an item of this name (two items of one name are told apart by their keys: the build adds the key to the title of each)."""
    return f"{name}{TITLE_SUFFIX}"


def item_page(
    record: Mapping[str, Any],
    *,
    defaults: Mapping[str, Any],
    rules: Any,
    book: RuleBook,
    wiki: tuple[str, int] | None,
    wearers: Sequence[tuple[str, str]] = (),
    origin: str | None = None,
    own_icon: str | None = None,
    mobs: Mapping[str, Sequence[str]] | None = None,
    new: bool = False,
    no_upgrade: str | None = None,
    sources: zones.Sources | None = None,
    table: zones.ZoneTable | None = None,
    use: ItemUse | None = None,
    effects: Sequence[Mapping[str, Any]] | None = None,
    release: str = "",
) -> ItemPage:
    """The page of one item, from its record in the item table of the results (``defaults`` is the table's own; ``rules`` the rules object ``at_tier`` reads, ``book`` the rules as the
    pages show them). ``wiki`` is the title and the revision of the wiki page the item was read from, ``wearers`` the ``(slug, name)`` of every trio whose default answer wears it. ``mobs`` is what the catalog says of the creatures that drop it, by zone (:func:`_sources`; none for a build without the catalog: the page then names the zones alone). ``new`` says that the item is a new item. ``no_upgrade`` is the source the catalog gives for the tier rule ``never`` (``no_upgrade_source``: a key of :data:`NO_UPGRADE_WHY`), for an item that has it: the page of an item that cannot be
    upgraded has the +0 column only, and says so in a sentence and who says so; a source for an item whose record does not say ``never`` is a ``ValueError``. ``sources`` is every place the item comes from (:func:`trioforge.site.zones.sources_of`) and ``table`` the zones that have a page (:func:`trioforge.site.zones.build_zones`):
    the lines of the sources then say every zone, creature, vendor, quest and recipe, with the zones and creatures linked (:func:`full_sources`); without ``sources`` they are the summary of the item table, its zones linked.
    ``use`` is what the published best kits say of the item (:func:`item_use`), ``effects`` the effects the catalog lists for it (:func:`effect_lines`) and ``release`` the data release of the page.

    The page credits the wiki page it was read from, and an item that has no wiki page (:func:`has_wiki_page`) has none to credit: ``wiki`` is None for it, and its page has no credit. The two
    go together, and a record and a ``wiki`` that do not are a ``ValueError`` that names the item: an item from the wiki must not lose its credit, and a credit must not name a page that is not there.

    The figures of the tables are ``at_tier`` of the item at each of the tiers of its world (:func:`tiers_of`: +0 to +10, and +11 where the rules say the world has it), the catalog item rebuilt from the record, and nothing else. Only a strict or a wiki item has a page."""
    from trioforge.export import browser
    from trioforge.model import items as item_model

    level = record["evidence"]["level"]
    if level not in PAGE_LEVELS:
        raise ValueError(f"an item of the {level} level has no page: only a strict or a wiki item does")
    key = browser.record_key(record)
    if has_wiki_page(record) and wiki is None:
        raise ValueError(f"item {key} is from the wiki page {record['id']} and its page credits that page, but no title and revision were given")
    if not has_wiki_page(record) and wiki is not None:
        raise ValueError(f"item {key} has no wiki page, so its page has no wiki page to credit")
    original = browser.item_to_catalog(record, defaults)
    fixed = record["tier_rule"] == "never"
    if no_upgrade is not None and not fixed:
        raise ValueError(f"item {key}: the catalog gives a source for an item that cannot be upgraded, but the tier rule of its record is {record['tier_rule']}")
    if no_upgrade is not None and no_upgrade not in NO_UPGRADE_WHY:
        raise ValueError(f"item {key}: the source of the rule that it cannot be upgraded is not one the page knows: {no_upgrade!r}")
    tiers = (0,) if fixed else tiers_of(rules)  # (an item that cannot be upgraded has its +0 numbers at every tier: one column says it all)
    vecs = [item_model.at_tier(original, tier, rules) for tier in tiers]
    name = record["name"]
    rows = _rows(vecs)
    ordered = sorted(wearers)
    title, revid = wiki if wiki is not None else (None, None)
    return ItemPage(
        key=key,
        name=name,
        title=item_title(name),
        description=_description(name, None if fixed else tiers[-1]),
        facts=_facts(record, original, vecs[0]),
        tiers=tuple(tier_label(tier) for tier in tiers),
        rows=rows,
        rules=() if fixed else _rules_of(rows, book, any(_amplified_stats(vec) for vec in vecs)),
        weapon=_weapon(vecs, book, rules_module.listed_bonus_counts(rules), not fixed),
        sources=full_sources(sources, table) if sources is not None else linked_sources(_sources(record.get("source"), mobs), table, record.get("source")),
        notes=_notes(key, record["evidence"].get("codes", ())),
        best_for=tuple(TrioLink(slug, trio) for slug, trio in ordered[:BEST_FOR_MAX]),
        best_more=max(0, len(ordered) - BEST_FOR_MAX),
        wiki_title=title,
        wiki_revid=revid,
        wiki_href=None if wiki is None else wiki_url(title, revid),
        icon=own_icon or art.item_icon(record["slots"]),
        origin_name=None if origin is None else EQLT_NAME,
        origin_href=None if origin is None else eqlt_item_url(origin),
        new=new,
        no_upgrade=NO_UPGRADE_SENTENCE if fixed else None,
        negatives_note=NEGATIVES_GROW_NOTE if record.get("negatives") == "grow" and not fixed else None,  # (an item that cannot be upgraded stays at +0: nothing grows)
        no_upgrade_why=NO_UPGRADE_WHY.get(no_upgrade) if fixed and no_upgrade is not None else None,
        use=use,
        effects=effect_lines(effects),
        release=release,
    )
