// The tier rules of the Upgrade tab: the tier a candidate is scored at, and what bringing an item to a tier costs. A port of
// pipeline/trioforge/model/tiers.py, held to the tables Python writes (items/tiers.json of the parity fixtures) by tests-js/engine-tiers.test.mjs.
//
// Where an item arrives (`arrivalTier`): the item table says how it gets its tier (`tier_rule`): a `drop` arrives at the difficulty of the
// instance, +0 to +4 (`D`); `fixed0` (a quest reward, a crafted or a vendor item) arrives at +0; `spell` (a summoned item) arrives at the rank
// of its spell, which is not known yet, so it counts as +0; `never` (an item that cannot be upgraded: it stays at +0) arrives at +0 and every tier mode scores it at +0, and nothing
// brings it up a tier (`costToReach` refuses a step up).
//
// The tier a candidate is scored at (`tierForMode`), by the visitor's tier mode: `ready4` is +4 for every item; `arrives` is the arrival tier
// above, with D from 0 to 4; `fixed` is +N for every item, N from 0 to the top of the world (10 unless a call says another: see below).
//
// What reaching a tier costs (`costToReach`): tier N needs 2^N - 1 experience in all, an item at tier M holds 2^M - 1, and a copy that arrives
// at +k gives 2^k. So going from `from` to `to` needs 2^to - 2^from experience and `copies_at_arrival` arriving copies (at least) supply it;
// `potentials` is how many Void-touched Potentials would do it alone, one tier each.
//
// The constants are those of the bundle's `tier_rules` (max_tier, max_fresh_drop, tier_rule_values); a test compares them. All of it is
// whole-number arithmetic on small integers.
//
// The top of the world. The browser engine's twin stops at +10 and is never taught more (MAX_TIER, which the engine files that are held to it read), but a page of a
// world whose items go to +11 asks the server, and shares this file's checks of the tier mode and of a cost: the world's top is data (`top`, the `top_tier` of the
// engine manifest), an option of the two calls below, 10 when none is given and never above TIER_CEILING. Above MOTE_TOP the step is no mote: it needs one Void Fragment of the Beyond.

/** A tier rule, mode, tier or difficulty that is not one of the allowed. */
import { TIER_CEILING, safe } from "./plain.js";

export { TIER_CEILING };

export class TierError extends Error {
  constructor(message) {
    super(message);
    this.name = "TierError";
  }
}

export const TIER_RULES = Object.freeze(["drop", "fixed0", "spell", "never"]);
export const MODES = Object.freeze(["ready4", "arrives", "fixed"]);
export const MAX_TIER = 10;
/** The highest tier that Void-touched motes reach. The step past it, to the top of a world that has one, is not a mote. */
export const MOTE_TOP = 10;
/** The tier whose step needs a Void Fragment of the Beyond, one for each item (model/tiers.py `FRAGMENT_TIER`; format.js says the same number: tests hold them together). */
export const FRAGMENT_TIER = 11;
/** What the step past MOTE_TOP needs, as a page says it: one Void Fragment of the Beyond for each item, a raid drop. (How many a week a player gets is a player's report and no rule: it is not said.) */
export const FRAGMENT_WORDS = "+11 needs one Void Fragment of the Beyond for each item (a raid drop).";
/** The highest tier a fresh drop has been seen at (`tier.max_fresh_drop`). */
export const MAX_DIFFICULTY = 4;
/** The tier of the mode `ready4`. */
export const READY_TIER = 4;

/**
 * The worn haste of an item at a tier: a flat `perTier` (the rule `haste.worn_per_tier`) for each tier when its base haste is above zero; a piece with none, or that slows, stays as it is. The one
 * place this rule is written: `atTier` (items.js) calls it, and so does the chip of a row of Wear this that an answer of the optimizer fills (ui/weights.js).
 */
export function wornHaste(base, tier, perTier) {
  return base > 0 ? base + tier * perTier : base;
}

/** The top tier of a world as a call gives it: none is 10 (the browser engine's), else a whole number from MAX_TIER to TIER_CEILING. A TierError for anything else. */
export function topOf(top) {
  return top === undefined ? MAX_TIER : whole(top, "top", MAX_TIER, TIER_CEILING);
}

function whole(value, name, low, high) {
  if (typeof value !== "number" || !Number.isInteger(value)) throw new TierError(`${name} must be a whole number from ${low} to ${high}`);
  if (value < low || value > high) throw new TierError(`${name} must be a whole number from ${low} to ${high}, not ${value}`);
  return value;
}


/**
 * The options of a call: an object, or none. `known` are the options the call reads: any other key is a TierError, since a misspelt D or N
 * would be ignored and the call would answer as if it had not been given.
 */
function optionsOf(options, call, known) {
  if (options === undefined || options === null) return {};
  if (typeof options !== "object" || Array.isArray(options)) throw new TierError("the options are an object, such as {D: 2}");
  for (const key of Object.keys(options)) {
    if (!known.includes(key)) throw new TierError(`the options have an option (${safe(key)}) that ${call} does not read (it reads ${known.join(" and ")})`);
  }
  return options;
}

/** The tier rule of an item record, of an object with a `tier_rule`, or of the rule itself. */
function ruleOf(item) {
  let rule = item;
  if (typeof item === "object" && item !== null) rule = Array.isArray(item) ? undefined : item.tier_rule;
  if (typeof rule !== "string" || !TIER_RULES.includes(rule)) throw new TierError(`the tier rule is one of ${TIER_RULES.join(", ")}`);
  return rule;
}

/** The tier an item arrives at: +D for a drop, +0 for `fixed0`, `spell` (no rank is known yet) and `never` (it stays there). */
export function arrivalTier(item, D = MAX_DIFFICULTY) {
  const rule = ruleOf(item);
  const difficulty = whole(D, "D", 0, MAX_DIFFICULTY);
  return rule === "drop" ? difficulty : 0;
}

/**
 * The tier a candidate is scored at under a tier mode. `item` is an item record, an object with a `tier_rule`, or the rule. `D` is the
 * instance difficulty, 0 to 4 (4 unless given), checked in every mode; `N` is the tier of `fixed` mode, 0 to the top of the world (10 unless `top` says another), required there and
 * ignored in the others. A TierError for an unknown mode or rule, for a number out of range or not whole, and for an option it does not read (a misspelt D or N).
 */
export function tierForMode(item, mode, options) {
  const { D = MAX_DIFFICULTY, N, top } = optionsOf(options, "tierForMode", ["D", "N", "top"]);
  const highest = topOf(top);
  const rule = ruleOf(item);
  const difficulty = whole(D, "D", 0, MAX_DIFFICULTY);
  if (typeof mode !== "string" || !MODES.includes(mode)) throw new TierError(`the tier mode is one of ${MODES.join(", ")}`);
  if (mode === "ready4") return rule === "never" ? 0 : READY_TIER;
  if (mode === "arrives") return rule === "drop" ? difficulty : 0;
  if (N === undefined || N === null) throw new TierError(`the fixed tier mode needs N, the tier (0 to ${highest})`);
  const tier = whole(N, "N", 0, highest);
  return rule === "never" ? 0 : tier;
}

/**
 * What it takes to bring an item from `fromTier` to `toTier`: `{exp, copies_at_arrival, potentials}`, and `fragments` for a step that ends at FRAGMENT_TIER. `exp` is 2^to - 2^from; `copies_at_arrival`
 * the fewest copies that arrive at the item's arrival tier (`arrivalTier`, with D) whose experience adds up to it; `potentials` the Void-touched
 * Potentials that would do it alone, to - from. A step that ends at +11 holds the last point of its experience in a Void Fragment of the Beyond, one for each item (`fragments` is 1), and the copies make up the
 * rest, as the model counts it (no other step has the key). A tier already reached costs nothing; a lower one is a TierError, as is any step up for an item that cannot be upgraded (`never`), and a tier outside 0 to the top of the world (10 unless `top` says another) or
 * a difficulty outside 0 to 4, or an option it does not read (it reads D and top).
 */
export function costToReach(item, fromTier, toTier, options) {
  const { D = MAX_DIFFICULTY, top } = optionsOf(options, "costToReach", ["D", "top"]);
  const highest = topOf(top);
  const arrives = arrivalTier(item, D);
  const start = whole(fromTier, "from_tier", 0, highest);
  const stop = whole(toTier, "to_tier", 0, highest);
  if (stop < start) throw new TierError(`an item cannot be brought down from +${start} to +${stop}`);
  if (stop > start && ruleOf(item) === "never") throw new TierError(`an item that cannot be upgraded stays at +0: it cannot be brought from +${start} to +${stop}`);
  const need = (1 << stop) - (1 << start);
  const fragments = stop >= FRAGMENT_TIER && start < FRAGMENT_TIER ? 1 : 0;
  // the copies are the experience the Fragment does not hold over 2^arrives, rounded up: a shift takes the quotient of a power of two
  const cost = { exp: need, copies_at_arrival: (need - fragments + (1 << arrives) - 1) >> arrives, potentials: stop - start };
  return Object.freeze(fragments === 0 ? cost : { ...cost, fragments });
}
