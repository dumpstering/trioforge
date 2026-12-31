// The numbers and words the page shows. The generator (pipeline/trioforge/site/view.py) says the same things the same way;
// tests-js/trio.test.mjs re-renders the baked default view and checks that nothing a reader can see changes.

const MINUS = "−";

/** Round half up with one addition and a floor: the same two steps the generator takes. */
export function displayInt(value) {
  return Math.floor(value + 0.5);
}

export function fmtInt(number) {
  const digits = String(Math.abs(number)).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return number < 0 ? MINUS + digits : digits;
}

export function fmtSigned(number) {
  return number > 0 ? "+" + fmtInt(number) : fmtInt(number);
}

export function tierLabel(tier) {
  return "+" + tier;
}

/** The tier whose step needs a Void Fragment of the Beyond, one for each item, besides the copies (the step past the highest tier a mote reaches). view.py says it as `FRAGMENT_TIER`; a test holds the two to each other. */
export const FRAGMENT_TIER = 11;

/**
 * The words of a count of copies that reach `tier`: "16 copies to reach +4", "1 copy to reach +4", and for the step into +11, which also needs a Void Fragment of the Beyond for each item (a raid drop that no copy
 * and no mote replaces), "128 copies and one Void Fragment of the Beyond to reach +11". The generator says the same (view.py: `reach_text`; a test runs this file against it for every arrival and tier), and so
 * does the Upgrade answer, which counts the copies of an upgrade itself (so the singular is here, though a count of a power of two above one never needs it).
 */
export function reachWords(copies, tier) {
  if (tier >= FRAGMENT_TIER) return fmtInt(copies) + (copies === 1 ? " copy" : " copies") + " and one Void Fragment of the Beyond to reach " + tierLabel(tier);
  return fmtInt(copies) + (copies === 1 ? " copy to reach " : " copies to reach ") + tierLabel(tier);
}

/**
 * The copies that bring an item that arrives at `arrival` to `tier`: the item itself and the copies that arrive at that tier and supply the rest, which is 1 plus `copies_at_arrival` of the model's `cost_to_reach`
 * (engine/tiers.js `costToReach` counts it too, and view.py `copies_to_reach` is this one: tests hold the three to each other for every arrival and tier). A copy that arrives at +k gives 2^k; tier N needs 2^N - 1
 * experience in all and an item at +M holds 2^M - 1, so the step needs 2^N - 2^M, and the step into +11 holds its last point in a Void Fragment of the Beyond, which no copy gives: an item that arrives at +0 is
 * 2,047 copies there, not 2,048.
 */
export function copiesToReach(arrival, tier) {
  const need = 2 ** tier - 2 ** arrival - (arrival < FRAGMENT_TIER && tier >= FRAGMENT_TIER ? 1 : 0);
  return 1 + Math.ceil(need / 2 ** arrival);
}

/** What reaching `tier` costs for an item that arrives at `arrival`: the copies of `copiesToReach` (a duplicate at +k gives 2^k of the 2^N needed). A summoned item (arrival null) is made at its spell rank, so there is nothing to count. */
export function reachText(arrival, tier) {
  return arrival === null || tier <= arrival ? "" : reachWords(copiesToReach(arrival, tier), tier);
}

export const SPELL_RANK = "spell rank";

/** What a page says under a kit that wears an item whose negative stats grow with its tier (the rule `tier.negatives_grow`; view.py `NEGATIVES_KIT_LINE`, which a test holds this to): `{item}` is its name, `{tier}` the tier of the kit. */
export const NEGATIVES_KIT_LINE = "{item} costs more the higher it goes: its negative stats are counted at {tier}.";

/** The line under a kit for one such item, at the tier of the kit. */
export function negativesKitWords(name, tier) {
  return NEGATIVES_KIT_LINE.replace("{item}", () => name).replace("{tier}", () => tierLabel(tier));
}

/** What the "Arrives at" cell of an item that cannot be upgraded (the tier rule `never`: it stays at +0 in a kit of any tier) says, with no tier and no "+N" (view.py `NO_UPGRADE_ARRIVAL`; a test holds the two to each other). */
export const NO_UPGRADE_ARRIVAL = "Cannot be upgraded";

/** The "Arrives at" cell: a tier, or the spell rank of a summoned item. */
export function arrivalText(arrival) {
  return arrival === null ? SPELL_RANK : tierLabel(arrival);
}

/**
 * The "Arrives at" cell of a row of the kit table, which sits beside the tier the row is shown at: the tier the item arrives at, or the spell rank of a summoned item. When the row is shown at a tier below the
 * one the item arrives at (a drop arrives at +4 at best, and the table may be at +0) the cell says what is true of both, so that it does not read as a contradiction: the tier the item arrives at, first (the cell of a phone is read after the words "Arrives at"), then the difficulty
 * it comes from and the tier the stats are shown at: "+4 (from difficulty D4; stats shown at +0)". The generator says the same (view.py: `row_arrival`; a test runs this function against it for every arrival and tier). `arrivalText` is the plain tier, for the places that
 * have no tier beside it.
 */
export function arrivalRow(arrival, tier) {
  if (arrival === null) return SPELL_RANK;
  if (tier < arrival) return tierLabel(arrival) + " (from difficulty D" + arrival + "; stats shown at " + tierLabel(tier) + ")";
  return tierLabel(arrival);
}

/** What the sheet armor class says when it is over its softcap, in words, so that the table does not read as an error (view.py: `OVER_SOFTCAP`). No other total has words of this kind: haste and the resists are counted up to their caps, and the regeneration is the gear's part up to its cap plus the buffs' part, which has no cap. */
export const OVER_SOFTCAP = "over the softcap: the extra counts at a reduced rate";

/** The words of the armor class over its softcap, or nothing (a cap that is not a number is no cap): past it the extra still counts, at a reduced rate. */
export function overSoftcapText(value, cap) {
  return Number.isFinite(cap) && value > cap ? OVER_SOFTCAP : "";
}

export const EMPTY_NAME = "Leave empty";
export const DASH = "—";
export const EN_DASH = "–";

/** The badge of an item only some deities can use; `names` is the list of those deities. */
export function deityText(names) {
  return names && names.length > 0 ? "Needs deity: " + names.join(" or ") : "";
}

/** The stat of worn haste in the text of a row's stats, as the generator words it among the others ("AGI +5, Haste +19%, Weight 0.1"). */
const HASTE_STAT = /(?:^|, )Haste \+([0-9]+)%(?:,|$)/;

/**
 * The chip of a row whose item has worn haste ("Haste 19%"), made from the stats the row says, which are the generator's own text (view.py: `item_stat_text`), so that the chip
 * and the panel under it never disagree. Nothing for an item with no haste, a place left empty, or text that is no stats (`stats` may be null).
 */
export function hasteChip(stats) {
  const found = typeof stats === "string" ? HASTE_STAT.exec(stats) : null;
  return found === null ? "" : "Haste " + found[1] + "%";
}

/** The chip for a worn haste given as a number (an item of an answer of the optimizer, whose row has no stats text): nothing unless it is a whole number above zero. */
export function hasteWords(percent) {
  return Number.isSafeInteger(percent) && percent > 0 ? "Haste " + percent + "%" : "";
}
