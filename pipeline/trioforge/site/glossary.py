"""The words of the glossary page (``/glossary/``): one or two plain sentences for each term that the pages use without explaining it.

A term has an address of its own on the page (``/glossary/#<id>``), which the trio page and the pages that use the term link to. The sentences say only what the rest of the site says: the
tiers, the motes and the Void Fragment are the rules ``tier.*``, the seals are :data:`trioforge.site.content.SEALS`, the builds and the weapon setups are the ones of :mod:`trioforge.site.view`.
"""

from __future__ import annotations

from dataclasses import dataclass

__all__ = ["TERMS", "Term", "term_ids"]


@dataclass(frozen=True)
class Term:
    """One entry: its address on the page (``id``), the words it is looked up by (``name``, as the heading says them) and what it means (``text``: one or two sentences, plain words)."""

    id: str
    name: str
    text: str
    #: the entry lists the kinds of seal after its text (the page writes them from the one table of the site)
    seals: bool = False


TERMS: tuple[Term, ...] = (
    Term("trio", "Trio", "The three classes that one character combines in EverQuest Legends. Each page of the site is for one trio."),
    Term(
        "build",
        "Build",
        "What a kit is made for: Tank, Shield caster, Melee damage, Archer, Caster tank or Caster. A build decides how much each stat is worth, so the same gear ranks differently in each, and a trio is offered between one and four of them.",
    ),
    Term(
        "kit",
        "Kit",
        "The 22 pieces of gear that one character wears at once, one for each place of the body, the hands and the range. Its value is a score in hit-point equivalents: one point of maximum hit points counts as 1, and the build decides what every other stat is worth.",
    ),
    Term(
        "tier",
        "Tier, +N",
        "Every item has a tier from +0 to +11, written +N, and each tier adds to its stats; a few items cannot be upgraded and stay at +0. Raising an item uses up copies of it, or motes.",
    ),
    Term(
        "motes",
        "Motes",
        "Short for void-touched motes. A mote raises any one item by one whole tier, up to +10; the step to +11 needs a Void Fragment, and the Spend motes box in the Upgrade section works out the best order for the ones you have.",
    ),
    Term(
        "void-fragment",
        "Void Fragment",
        "The Void Fragment of the Beyond, a raid drop. The step from +10 to +11 needs one for each item, besides copies, and no mote or copy takes its place.",
    ),
    Term(
        "amplification",
        "Amplification, heroic stats",
        "The Amplification is the slot that tier +11 opens. It gives an item heroic stats, a fifth of each of its STR, STA, AGI, DEX, WIS and INT, which count on top of the caps and add hit points, mana, attack, dexterity, evasion and endurance to a kit, and a fifth of its armor class, hit points, endurance, mana, charisma and resists and of a weapon's damage, added to those values.",
    ),
    Term(
        "exalt",
        "Exalt, exaltation",
        "To exalt an item is to put on it an effect taken from another item: a focus (it helps a kind of spell), a click (you use it), a worn effect (always on) or a proc (it may fire when you hit). An item has room for a focus from +1, a click from +2, a worn effect from +3 and a proc from +4; the Exalt plan names the effects worth moving onto a kit and where each can come from.",
    ),
    Term(
        "seal",
        "Seal",
        "The mark beside a rule that says how sure the site is of it. A figure is as sure as the least sure rule behind it, and the kinds are:",
        seals=True,
    ),
    Term(
        "evidence",
        "Evidence",
        "What a rule or an item rests on: where it was read, when, and with which seal. The rules page lists the sources of every rule, and the page of an item names the wiki page its numbers come from.",
    ),
    Term(
        "robust",
        "Robust",
        "A pick is robust when it stays the best choice for its place if one group of weights counts half as much, or twice as much, and under the other reading of each open rule that it depends on. The Robust core lists the picks that hold.",
    ),
    Term(
        "runner-up",
        "Runner-up",
        "The next best choice for a place of the kit, with how much kit value you would lose by swapping just that place to it. For races, the runner-up is the race that comes second.",
    ),
    Term(
        "setup",
        "Weapon setup",
        "How the hands are filled: dual wield (a weapon in each hand), two-hander (one big weapon in both), 1H + shield (a weapon and a shield), bow (a bow in the range place) or stat stick (an item held for its stats, not for its damage).",
    ),
    Term(
        "difficulty",
        "Difficulty, D0 to D4",
        "The difficulty of an instance, from D0 to D4. An item that drops there arrives at the tier of its difficulty, so +4 from D4 is the best a drop can be.",
    ),
    Term(
        "arrives-at",
        "Arrives at",
        "The tier an item has when you first get it: +0 for a quest reward, a crafted item or one you buy, and for a drop the tier of the difficulty it dropped in, up to +4. The kit shows each item at the tier you chose, or at +0 if it cannot be upgraded, and the copies to reach it count from the tier it arrives at.",
    ),
    Term(
        "open-test",
        "Open test",
        "A rule that waits for an in-game test. Until it is done its value is a best estimate, and the pages that depend on it say so; the rules page lists them.",
    ),
)


def term_ids() -> tuple[str, ...]:
    """The addresses of the entries, in the order of the page."""
    return tuple(term.id for term in TERMS)
