// What the page and the kit service say to each other, as plain functions of plain data: the request of the page (the protocol of engine/protocol.js) turned into the body the service reads
// (pipeline/trioforge/service/schema.py), and what the service answers turned back into the message the optimizer's worker would have sent (the same fields, in the same order), so that the
// page reads the very objects it reads today. Nothing here touches the network or the page.
//
//   bestKitBody(request, release)      POST /v1/best-kit
//   upgradeBody(request, release)      POST /v1/upgrade (a stream of lines: step 0 is Equip now, then the steps, the set or the places, then `done`)
//   kitBody(want, view, release)       POST /v1/kit/value (want "value", "best_buffs" or "rates") and POST /v1/kit/motes (want "motes")
//   bestKitMessage(answer, id)         the answer of the service, as the result message of the worker for a best kit
//   stepMessage(part, id)              a part of the upgrade stream of type step, as the step message of the worker (index 0 is Equip now)
//   heldOf(part)                       the owned items that the service left out because the held list keeps them out of every kit (the first part names them): {held: [keys]} or {}
//   setMessage / slotsMessage          the part of a best set and the part of Every slot, as the result messages of the worker (the stream's `done` gives their time)
//   pathResult(done, haste, id)        the end of a farm path
//
// The messages are put through the same checks as the worker's (protocol.js: validateFromWorker, with the same expectation of what is in flight), by the client: a reply that is not what
// the protocol allows is dropped there, as a worker's is. A refusal of the service is a ServiceError that the client makes an EngineError of (errorOf below says which code and which words).
//
// The release the page was built for goes in every request (`expect_release`): the builders below keep the key where they put it, and the transport (transport.js) sets its value to the page's own `data-release`, so a
// service that has another one answers 409, and a service that has another level answers 404 `unknown-level`; the page offers the reload it offers for a release that changed, for both.

import { BACKSTAB_MODES, BEST_SETS, EVERY_SLOT, FARM_PATH, NO_PIERCER_WORDS, PROTOCOL_VERSION } from "../engine/protocol.js";

/** The most time the service gives a request (MAX_BUDGET_MS of service/schema.py): a request for more is sent with this. */
export const MAX_BUDGET_MS = 60_000;
/**
 * The longest path of a best kit or an Upgrade in the service, and the page's limit for it. A job waits for a worker for at most 20 seconds (MAX_WAIT_S of service/schema.py: past it the answer is `busy`),
 * works for its budget, at most 60 (MAX_BUDGET_MS), and its worker has 5 seconds past that before it is ended (HARD_EXTRA_S of service/pool.py): 20 + 60 + 5 = 85 seconds, and the service has answered by then,
 * with its own words. The page waits for all of that and 5 seconds more to carry the answer, 20 + 60 + 5 + 5 = 90 (`jobLimitMs`), so a full pool reads as "busy, try again" and not as a time-out; the site's
 * worker gives up on an answer at 90 (PROXY_ANSWER_MS of site/build.py) and the platform at 120 (deploy/deploy.sh). A test reads the numbers here and holds them to the service's.
 */
export const MAX_WAIT_MS = 20_000;
export const HARD_EXTRA_MS = 5_000;
/** The time to carry the answer from the service to the page, which the service does not take. */
export const CARRY_MS = 5_000;
/** The most time a best kit or an Upgrade of this budget may take, in the page's eyes: the wait for a worker, the budget the service is sent (never more than MAX_BUDGET_MS), the time past it and the way back. */
export const jobLimitMs = (budgetMs) => MAX_WAIT_MS + Math.min(budgetMs, MAX_BUDGET_MS) + HARD_EXTRA_MS + CARRY_MS;
/** The paths of the service, after its address. */
export const PATHS = Object.freeze({ bestKit: "/best-kit", upgrade: "/upgrade", kitValue: "/kit/value", kitMotes: "/kit/motes" });
/**
 * The sentence the visitor reads where the optimizer's question said that nothing leaves the page (the same words as REMOTE_PRIVACY of site/build.py, which the About page says; a test holds the two equal).
 */
export const PRIVACY = "To work this out, the items and counts you enter are sent to TrioForge's server. They are not stored.";
/** The same where the kit is one that came in a link (the consent line of a shared kit: nothing the visitor entered, the items of the kit). */
export const PRIVACY_KIT = "To work this out, the items of this kit are sent to TrioForge's server. They are not stored.";
/** The button of every question, and of the line that offers to ask again after a no. */
export const RUN_LABEL = "Work it out on the server";
/** What the page says beside the button of a consent line, for the gear and settings of the visitor (`own`) and for the kit of a link (`kit`), and on the button. */
export const CONSENT_WORDS = Object.freeze({ own: PRIVACY, kit: PRIVACY_KIT, button: RUN_LABEL });
/** What the visitor is told when the service cannot be reached at all: the published kit stays on the page. */
export const NOT_AVAILABLE = "The calculation is not available now.";
export const UPDATED_TEXT = "The data was updated. Reload the page to use it.";

/** A refusal or a fault of the service: its code (the service's own, or `unavailable` for no answer at all), its words, and what the answer said besides (`retryAfter`, the HTTP status). */
export class ServiceError extends Error {
  constructor(code, message, more = {}) {
    super(message);
    this.name = "ServiceError";
    this.code = code;
    Object.assign(this, more);
  }
}

// ---- the requests --------------------------------------------------------------------------------------------------------------------------

const present = (value) => value !== undefined;

/** The weights of a request as the service reads them (the same three options: the protocol's tables are objects with no prototype, which a plain copy is not). */
const weightsOf = (weights) => ({
  ...(present(weights.multipliers) ? { multipliers: { ...weights.multipliers } } : {}),
  ...(present(weights.custom) ? { custom: { ...weights.custom } } : {}),
  ...(present(weights.regenT) ? { regenT: weights.regenT } : {}),
});

const budgetOf = (budgetMs) => Math.min(budgetMs, MAX_BUDGET_MS);

/** The fields of a scenario that the service reads, in its order: the deity (null is none), the reincarnations (0 is none) and, for the best kit, the backstab requirement. */
function scenarioPart(scenario, { backstab }) {
  const part = {};
  if (present(scenario.deity) && scenario.deity !== null) part.deity = scenario.deity;
  if (present(scenario.reincarnations)) part.reincarnations = scenario.reincarnations;
  if (present(scenario.reincarnations_55)) part.reincarnations_55 = scenario.reincarnations_55;
  if (backstab && present(scenario.backstab)) part.backstab = scenario.backstab;
  return part;
}

/** The body of `POST /v1/best-kit` for a best-kit request of the protocol (already checked). The options of the request (the weapon tier rate) have no place in it: the client refuses them before. */
export function bestKitBody(request, release) {
  const { scenario } = request;
  const extra = scenarioPart(scenario, { backstab: true });
  return {
    trio: request.trio,
    level: request.level,
    race: scenario.race,
    role: scenario.role,
    setup: scenario.setup,
    tier: request.tier,
    evidence: scenario.evidence,
    buffs: scenario.buffs,
    ...(present(extra.reincarnations) ? { reincarnations: extra.reincarnations } : {}),
    ...(present(extra.reincarnations_55) ? { reincarnations_55: extra.reincarnations_55 } : {}),
    ...(present(extra.backstab) ? { backstab: extra.backstab } : {}),
    ...(present(extra.deity) ? { deity: extra.deity } : {}),
    ...(present(request.weights) ? { weights: weightsOf(request.weights) } : {}),
    budget_ms: budgetOf(request.budgetMs),
    expect_release: release,
  };
}

/**
 * The body of `POST /v1/upgrade` for a request of the farm path, the best sets or Every slot. Equip now is the first part of every stream, so a request for Equip now alone is a path of one step,
 * of which the client takes the first part and ends the stream.
 */
export function upgradeBody(request, release) {
  const { scenario } = request;
  const mode = request.mode === "equip-now" ? FARM_PATH : request.mode;
  const body = {
    mode,
    trio: request.trio,
    level: request.level,
    scenario: {
      race: scenario.race,
      role: scenario.role,
      buffs: scenario.buffs,
      evidence: scenario.evidence,
      setup: scenario.setup,
      ...scenarioPart(scenario, { backstab: false }),
    },
    owned: request.owned.map(([ident, count]) => [ident, count]),
    tier_mode: request.mode === "equip-now" ? { mode: "ready4" } : { ...request.tierMode },
    ...(present(request.weights) ? { weights: weightsOf(request.weights) } : {}),
    budget_ms: budgetOf(request.budgetMs),
    expect_release: release,
  };
  if (request.mode === "equip-now") body.steps = 1;
  else if (mode === FARM_PATH) body.steps = request.steps;
  else if (mode === BEST_SETS) body.k = request.k;
  else {
    body.limit = request.limit;
    body.kit = [...request.kit];
    body.buffs = [...request.buffs];
  }
  return body;
}

/** The fields of the view that every request about a kit has (the trio and the level, the race, the role, the buffs, the evidence, the deity and the reincarnations). */
const viewPart = (view, trio, level) => ({
  trio,
  level,
  race: view.race,
  role: view.role,
  buffs: view.buffs,
  evidence: view.evidence,
  ...(view.deity !== undefined && view.deity !== null ? { deity: view.deity } : {}),
  ...(view.reincarnations ? { reincarnations: view.reincarnations } : {}),
  ...(view.reincarnations_55 ? { reincarnations_55: view.reincarnations_55 } : {}),
});

/** The 22 places of a kit as idents, from the places the page gives (`{slotIndex, key, tier}`). */
export function kitOf(places) {
  const kit = new Array(22).fill(null);
  for (const { slotIndex, key, tier } of places) kit[slotIndex] = `${key}@${tier}`;
  return kit;
}

/**
 * The body of the request for a kit: `want` is "value" (a kit as a shared link carries it: no setup, no weights, perhaps the marker of the Bow setup), "best_buffs" or "rates" (the kit as the
 * page shows it, with its setup and weights), or "motes" (the order in which to spend motes: the same, and the buffs held fixed and the number of motes). `view` is what the page gives the
 * evaluator's functions (`race`, `role`, `buffs`, `evidence`, `deity`, `reincarnations`, `places`, `setup`, `weights`, `madeFor`, `chosen`, `motes`).
 */
export function kitBody(want, view, { trio, level, release }) {
  const base = viewPart(view, trio, level);
  const kit = kitOf(view.places);
  if (want === "value") {
    return { want, ...base, kit, ...(view.madeFor ? { made_for: view.madeFor } : {}), expect_release: release };
  }
  const shown = { ...base, kit, setup: view.setup, ...(view.weights ? { weights: weightsOf(view.weights) } : {}) };
  if (want === "motes") {
    return { ...shown, chosen: view.chosen ?? null, motes: view.motes ?? null, expect_release: release };
  }
  return { want, ...shown, expect_release: release };
}

// ---- the answers ---------------------------------------------------------------------------------------------------------------------------

/** The fields of an answer with a kit, as the worker names them (a kit that was not found has none of them, and the haste of the worker's answer is then a whole number all the same). */
function answerFields(answer) {
  return {
    status: answer.status,
    proven: answer.proven,
    label: answer.label,
    F: answer.F,
    value: answer.value,
    kit: answer.kit,
    buffs: answer.buffs,
    hasteAssumed: answer.haste_assumed ?? 0,
  };
}

/** The result message of the worker for a best kit (the stats of a player who has reincarnated come with it, and nothing else of what the service says). */
export function bestKitMessage(answer, id) {
  return {
    v: PROTOCOL_VERSION,
    type: "result",
    id,
    kind: "scenario",
    mode: "best-kit",
    ...answerFields(answer),
    ...(answer.stats === null || answer.stats === undefined ? {} : { stats: { cap: answer.stats.cap, totals: answer.stats.totals, counted: answer.stats.counted } }),
    elapsedMs: answer.elapsed_ms,
  };
}

/** The totals of a kit that the service says with its best kit, by the names of the totals of the shards (`TOTALS_KEYS` of precompute/shards.py). */
export const TOTALS_NAMES = Object.freeze(["ac", "hp", "mana", "end", "haste", "atk", "fire", "cold", "magic", "poison", "disease", "hpreg", "manareg", "endreg"]);

/**
 * The totals of the answer of a best kit, `{ac, hp, mana, ...}`: a whole number for each of the fourteen, as a fresh object; null when the answer has none or has anything else (the page then goes without them:
 * they are what the row of presets says a kit gave up and gained, and nothing else reads them). They are no part of the result the page reads (the same fields as the optimizer's, none more): the client hands
 * them to `onTotals` of `runScenario`, which the browser's client does not have.
 */
export function totalsOf(answer) {
  const given = answer?.totals;
  if (given === null || typeof given !== "object" || Array.isArray(given) || Object.keys(given).length !== TOTALS_NAMES.length) return null;
  if (!TOTALS_NAMES.every((name) => Object.hasOwn(given, name) && Number.isSafeInteger(given[name]) && Math.abs(given[name]) <= 1_000_000)) return null;
  return Object.fromEntries(TOTALS_NAMES.map((name) => [name, given[name]]));
}

const costOf = (cost) => (cost === null || cost === undefined ? null : { exp: cost.exp, copiesAtArrival: cost.copies_at_arrival, potentials: cost.potentials });

/** A step message of the worker from a part of the stream (index 0 is Equip now). */
export function stepMessage(part, id) {
  if (part.index === 0) return { v: PROTOCOL_VERSION, type: "step", id, index: 0, ...answerFields(part) };
  return {
    v: PROTOCOL_VERSION,
    type: "step",
    id,
    index: part.index,
    found: part.found,
    ident: part.ident,
    kind: part.kind,
    sourceTier: part.source_tier,
    cost: costOf(part.cost),
    F: part.F,
    value: part.value,
    gain: part.gain,
    gainValue: part.gain_value,
    kit: part.kit,
    buffs: part.buffs,
    hasteAssumed: part.haste_assumed ?? 0,
    status: part.status,
    proven: part.proven,
    label: part.label,
  };
}

/**
 * The field of the first part of an Upgrade stream (Equip now) that names the owned items the service left out because the held list keeps them out of every kit until their numbers in the new expansion are known
 * (HELD_FIELD of service/schema.py; a test holds the two equal): their item keys. It is there only when some were left out, and a service that is older says nothing of it, so an absent field is none. It is no part
 * of the message of the worker (the protocol's checks do not know it, and `stepMessage` leaves it out, as the page before it did): the client hands it to the page beside Equip now, and the page says it on the rows of those items.
 */
export const HELD_FIELD = "held";
const HELD_KEY = /^(?:w[1-9][0-9]{0,14}|r[a-z0-9][a-z0-9-]{0,99})$/;
/** No more than the owned items a request may have (MAX_OWNED of service/schema.py). */
const MAX_HELD = 1000;

/** `{held: [keys]}` for a part of the stream that names owned items left out, and `{}` for one that names none, or names them in a form that is not a list of item keys (nothing the page could say of it). */
export function heldOf(part) {
  const keys = part !== null && typeof part === "object" ? part[HELD_FIELD] : undefined;
  if (!Array.isArray(keys) || keys.length === 0 || keys.length > MAX_HELD) return {};
  return keys.every((key) => typeof key === "string" && HELD_KEY.test(key)) ? { held: [...keys] } : {};
}

/** The result message of the worker for the best sets, from the part of the stream; `elapsedMs` is the time the stream says it took. */
export function setMessage(part, id, elapsedMs) {
  return {
    v: PROTOCOL_VERSION,
    type: "result",
    id,
    kind: "scenario",
    mode: BEST_SETS,
    k: part.k,
    acquired: part.acquired.map((entry) => ({ ident: entry.ident, kind: entry.kind, sourceTier: entry.source_tier, cost: costOf(entry.cost) })),
    ...answerFields(part),
    gain: part.gain,
    gainValue: part.gain_value,
    baseline: part.baseline === null || part.baseline === undefined ? { F: null, value: null } : { F: part.baseline.F, value: part.baseline.value },
    elapsedMs,
  };
}

/**
 * The result message of the worker for Every slot, from the part of the stream. A swap that the service says `below_haste` of (it says `true` of a swap whose kit counts less worn haste than the best haste the owned
 * items can count, which the rule `haste.wear_best` holds Equip now to) has `belowHaste` in the message, with the value the service gave, whatever it is: the protocol's check of the reply (the client puts every reply
 * through it) refuses a value that is not `true`, so a service that says anything else is refused as a bad reply and not hidden here. A swap that has no such key has no such field, so an answer that has no mark is
 * the message it was.
 */
export function slotsMessage(part, id, elapsedMs) {
  return {
    v: PROTOCOL_VERSION,
    type: "result",
    id,
    kind: "scenario",
    mode: EVERY_SLOT,
    rows: part.rows.map((row) => ({
      place: row.place,
      index: row.index,
      current: row.current,
      swaps: row.swaps.map((swap) => ({ ident: swap.ident, delta: swap.delta, deltaValue: swap.delta_value, ...(Object.hasOwn(swap, "below_haste") ? { belowHaste: swap.below_haste } : {}) })),
    })),
    elapsedMs,
  };
}

/** The end of a farm path: why it stopped, how many steps it made (the steps after Equip now), the haste Equip now assumed and the time the stream took. */
export function pathResult(done, hasteAssumed, id) {
  return { v: PROTOCOL_VERSION, type: "result", id, kind: "scenario", mode: FARM_PATH, stopped: done.stopped, steps: done.steps, hasteAssumed, elapsedMs: done.elapsed_ms };
}

// ---- the refusals --------------------------------------------------------------------------------------------------------------------------

/**
 * The sentence for a backstab requirement no piercing weapon can meet, as the browser build's model says it for the same case (NoPiercerError of engine/model.js: a test holds the two equal): the main hand for
 * the requirement "main", else the main hand, the off hand or an Any slot. The page knows it by how it begins (NO_PIERCER_WORDS) and adds the choices that can change it.
 */
export const noPiercerWords = (mode) => `${NO_PIERCER_WORDS} ${mode === BACKSTAB_MODES[1] ? "the main hand" : "the main hand, the off hand or an Any slot"} with this race, build and weapon setup.`;


/**
 * The EngineError code and words of a refusal or a fault of the service (`{error: {code, message, field?, retry_after?}}`, with the HTTP status). A full service is `busy`, a release that
 * changed is `engine-load` with the notice that the page has to be reloaded (the client marks the update), a request that took too long is `watchdog`, a fault is `internal`, and every
 * other refusal is a bad request in the service's own words. The site's own worker, which passes /v1 on to the service, answers a service that it cannot reach or that is too slow (502 or 504) with the code
 * `unavailable`: that is the service that is not there, as a connection that fails is, whatever the status. The service's own 403 `forbidden` (the key between the worker and the service is missing or wrong) is the
 * same state: it is a fault of the site, so the visitor is told what an HTML 401 or 403 says, never that the request was bad.
 */
export function errorOf(status, error) {
  const code = typeof error?.code === "string" ? error.code : "";
  const text = typeof error?.message === "string" && error.message.length > 0 && error.message.length <= 300 ? error.message : "";
  if (code === "unavailable" || code === "forbidden") return { code: "unavailable", message: NOT_AVAILABLE }; // (`forbidden` is the key between the site's worker and the service that is missing or wrong: a fault of the site, never of the visitor's request)
  if (code === "release-changed" || code === "unknown-level" || status === 409) return { code: "engine-load", message: UPDATED_TEXT, updated: true }; // (an unknown level is a service of another release as a changed release is: a page that is not of the service's level has to be reloaded)
  if (code === "busy" || status === 503 || status === 429) {
    const seconds = Number.isInteger(error?.retry_after) && error.retry_after > 0 ? error.retry_after : null;
    return { code: "busy", message: seconds === null ? "The server is busy. Try again in a moment." : `The server is busy. Try again in ${seconds} seconds.`, retryAfter: seconds };
  }
  if (code === "timeout" || status === 504) return { code: "watchdog", message: "The server did not finish in time, and the request was stopped." };
  if (code === "no-piercer") return { code: "bad-request", message: text === "" ? "The server would not take the request." : text, serviceCode: code }; // (the client says it in the browser's words: noPiercerWords)
  if (code === "internal" || status >= 500) return { code: "internal", message: "The server could not work this out." };
  return { code: "bad-request", message: text === "" ? "The server would not take the request." : text };
}
