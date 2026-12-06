// The cases the remote client (static/remote/) is held to, drawn from the fixtures that hold the browser's engine to Python: the best kits of whole-pool views (fixtures/site/best-kit.json), the four
// Upgrade modes under weights (fixtures/site/weighted.json), and the kit math (fixtures/site/kit-reference.json). Nothing here is a test and nothing here is read by the site.
//
// A case is `{name, world, call, ...}`:
//   world   "site" (the invented catalog of the site fixture, which the page of a trio is built for) or "kit" (the catalog of the kit reference: the same with the Lore weapons of its family and three items more)
//   call    "runScenario": a request of the protocol (`request`), and the optional `onStep`; or one of the evaluator's functions ("valueOfKit", "bestBuffsOfKit", "ratesOfKit", "moteWalkOf") with its `args`
//
// `fixtures/site/remote-requests.json` holds, for each case, the exact JSON the remote client sends (`node tests-js/remote-requests.mjs` writes it; tests-js/remote-requests.test.mjs holds the client
// to it), and `fixtures/site/remote-answers.json` what the service answers to those requests (pipeline/tests/remote_fixture.py makes it with trioforge.service.engine; a test fails when it is stale).

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { REFERENCE } from "./best-kit-harness.mjs";
import { RELEASE, SLUG, WEIGHTED } from "./engine-site-fixture.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const read = (path) => JSON.parse(readFileSync(resolve(ROOT, path), "utf8"));
export const KIT_REFERENCE = read("fixtures/site/kit-reference.json");

/** The release the cases are for: the one the fixture's pages are built for, and the one the service has on the invented catalog. */
export const DATA_RELEASE = RELEASE.data_release;
export const LEVEL = 50;

const BUDGET = 60_000;
const READY4 = { mode: "ready4" };
const trioCodes = (slug) => slug.split("-").map((code) => code.toUpperCase());

/** The request of the page for the best kit of a view (a copy of the case's own scenario, tier and weights, with changes `over`). */
const bestKit = (scenario, tier, weights, over = {}) => ({
  v: 1,
  kind: "scenario",
  trio: SLUG,
  level: LEVEL,
  mode: "best-kit",
  scenario: { ...scenario, ...over.scenario },
  tier,
  ...(weights === undefined ? {} : { weights: structuredClone(weights) }),
  budgetMs: BUDGET,
});

const upgrade = (c, mode, fields) => ({
  v: 1,
  kind: "scenario",
  trio: SLUG,
  level: LEVEL,
  mode,
  scenario: { ...c.scenario },
  owned: c.owned.map((pair) => [...pair]),
  ...(c.weights === undefined ? {} : { weights: structuredClone(c.weights) }),
  ...fields,
  budgetMs: BUDGET,
});

/** The places of a kit of idents, as the page gives them: `{slotIndex, key, tier}` for each place that is not empty. */
const placesOf = (kit) =>
  kit.flatMap((ident, slotIndex) => (ident === null ? [] : [{ slotIndex, key: ident.slice(0, ident.lastIndexOf("@")), tier: Number(ident.slice(ident.lastIndexOf("@") + 1)) }]));
const given = (values) => Object.fromEntries(Object.entries(values).filter(([, value]) => value !== null));

/** The best-kit cases: every view of the reference as the sliders and the buff choice of the page ask for it, and the views that a count of reincarnations changes. */
function bestKitCases() {
  const made = REFERENCE.cases.map((c, at) => ({ name: `best-kit/${String(at).padStart(2, "0")} ${c.name}`, world: "site", call: "runScenario", request: bestKit(c.scenario, c.tier, c.weights), reference: c }));
  // the count of reincarnations (the engine's and the service's own work, no shard): two views of the reference with 5 and 20
  const reincarnated = [made[0], made[6]].map((c, at) => {
    const count = at === 0 ? 5 : 20;
    return { name: `best-kit/reincarnations ${count}: ${c.reference.name}`, world: "site", call: "runScenario", request: bestKit(c.reference.scenario, c.reference.tier, c.reference.weights, { scenario: { reincarnations: count } }), reference: null };
  });
  return [...made, ...reincarnated];
}

/** The requests of a trio with a Rogue and of a weapon rate, which the fixture's engine has no bundle for: only the JSON the client sends (the service answers the first by its own pool, a refusal or a kit). */
function sentOnlyCases() {
  const view = { race: "HUM", role: "melee", buffs: "group", evidence: "wiki", setup: "dw" };
  return [
    { name: "best-kit/backstab any, a trio with a Rogue", world: "site", call: "runScenario", sentOnly: true, request: { ...bestKit(view, 4, undefined), trio: "war-mnk-rog", scenario: { ...view, backstab: "any" } } },
    { name: "best-kit/backstab main, a follower of a deity", world: "site", call: "runScenario", sentOnly: true, request: { ...bestKit(view, 0, { multipliers: { AC: 0.5 } }), trio: "war-mnk-rog", scenario: { ...view, backstab: "main", deity: "Tribunal" } } },
  ];
}

/** The Upgrade cases: for each of the first weighted cases, Equip now, the farm path (3 steps), the best 2 and 3 sets and Every slot (the kit and the buffs of Python's Equip now). */
function upgradeCases(count) {
  const found = [];
  WEIGHTED.cases.slice(0, count).forEach((c, at) => {
    const label = `${String(at).padStart(2, "0")} ${c.name}`;
    const mode = (name, fields, over = {}) => ({ name: `${name}/${label}`, world: "site", call: "runScenario", request: upgrade(c, name === "equip-now" ? "equip-now" : name.split(" ")[0], fields), ...over });
    found.push(mode("equip-now", {}));
    found.push(mode("farm-path", { tierMode: { ...c.tierMode }, steps: 3 }, { steps: true }));
    found.push(mode("best-sets 2", { tierMode: { ...c.tierMode }, k: 2 }));
    found.push(mode("best-sets 3", { tierMode: { ...c.tierMode }, k: 3 }));
    found.push(mode("every-slot", { tierMode: { ...c.tierMode }, kit: [...c.equipNow.kit], buffs: [...c.equipNow.buffs], limit: 3 }));
  });
  // a path of the fixture's own tier modes
  const first = WEIGHTED.cases[0];
  for (const tierMode of [{ mode: "arrives", D: 2 }, { mode: "fixed", N: 7 }]) {
    found.push({ name: `farm-path/${tierMode.mode} ${String(Object.values(tierMode)[1])}`, world: "site", call: "runScenario", steps: true, request: upgrade(first, "farm-path", { tierMode, steps: 2 }) });
  }
  return found;
}

/** The kit cases: the evaluator's functions on some of the kit reference's cases, which hold the browser's answer (`browser`). */
function kitCases() {
  const picked = [];
  const take = (ask, test, count) => {
    // (a case that gives the search a limit of its own, to make it run out of calls, has no request: the service's limit is the browser's, and no page gives another)
    for (const c of KIT_REFERENCE.cases.filter((one) => one.ask === ask && one.searchLimit === null && test(one)).slice(0, count)) picked.push(c);
  };
  take("value", (c) => c.world === "plain" && c.madeFor === null && c.view.reincarnations === 0 && c.browser.left.length === 0, 3);
  take("value", (c) => c.world === "plain" && c.browser.left.length >= 2, 2);
  take("value", (c) => c.madeFor !== null, 1);
  take("value", (c) => c.view.reincarnations > 0, 1);
  take("value", (c) => c.view.deity !== null, 1);
  take("value", (c) => c.browser.exact === false, 1);
  take("best_buffs", () => true, 2);
  take("best_buffs", (c) => c.weights !== null, 1);
  take("rates", () => true, 3);
  take("rates", (c) => c.weights !== null, 1);
  take("motes", (c) => c.chosen === null && c.motes === null, 2);
  take("motes", (c) => c.chosen !== null, 1);
  take("motes", (c) => c.motes !== null, 1);
  const names = new Set();
  return picked
    .filter((c) => (names.has(c.name) ? false : names.add(c.name)))
    .map((c) => {
      const view = { bundle: { remote: true, trio: trioCodes(c.trio), level: KIT_REFERENCE.level }, records: new Map(), ...given(c.view), places: placesOf(c.kit) };
      const shown = { ...view, ...given({ weights: c.weights }), setup: c.setup };
      const call = { value: "valueOfKit", best_buffs: "bestBuffsOfKit", rates: "ratesOfKit", motes: "moteWalkOf" }[c.ask];
      const args = c.ask === "value" ? { ...view, ...given({ madeFor: c.madeFor }) } : c.ask === "motes" ? { ...shown, chosen: c.chosen ?? [], motes: c.motes } : shown;
      return { name: `kit/${c.ask} ${c.name}`, world: "kit", call, args, reference: c, mote: c.ask === "motes", findBuffs: c.ask === "motes" && c.chosen === null };
    });
}

/** Every case. */
export const cases = () => [...bestKitCases(), ...sentOnlyCases(), ...upgradeCases(3), ...kitCases()];
