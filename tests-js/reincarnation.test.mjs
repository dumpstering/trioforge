import { readFileSync } from "node:fs";
import loadHighs from "highs";
import { beforeAll, describe, expect, it } from "vitest";
import { CONSTANTS, SLOT_INSTANCES, countedStat, evaluate, profileOf } from "../pipeline/trioforge/site/static/engine/evaluate.js";
import { compare } from "../pipeline/trioforge/site/static/engine/milpjson.js";
import { buildMilp } from "../pipeline/trioforge/site/static/engine/model.js";
import { valueOfKit } from "../pipeline/trioforge/site/static/engine/kitvalue.js";
import { parseManifest } from "../pipeline/trioforge/site/static/engine/manifest.js";
import { readBundle } from "../pipeline/trioforge/site/static/engine/profile.js";
import { MOST_REINCARNATIONS, validateFromWorker, validateRequest } from "../pipeline/trioforge/site/static/engine/protocol.js";
import { Rational } from "../pipeline/trioforge/site/static/engine/rational.js";
import { viewProfile } from "../pipeline/trioforge/site/static/engine/view.js";
import { solveModelWith } from "../pipeline/trioforge/site/static/engine/worker.js";
import { bestKitRequest, harness } from "./best-kit-harness.mjs";
import { caseOf, clone, exact, sharedOf } from "./engine-cases.mjs";
import { SAMPLE } from "./engine-fixtures.mjs";
import { NAKED, gear, profileWith } from "./engine-hand.mjs";
import { BUNDLE_BYTES, EQUIP_NOW, SLUG } from "./engine-site-fixture.mjs";

// The stat cap of a player who has reincarnated, in the browser's evaluator and builder (the twins of pipeline/tests/test_reincarnation.py).
//
// The rule (the game's own calculation): the cap of an attribute is min(510 + 10 n, 1000) for n reincarnations of a full trio at level 50. With none the cap is hard (510, and nothing past it
// counts), exactly as the engine always had it. From the first one it is soft: a total past the cap counts a fifth of what is past it (the whole-number floor of the game is the page's, in the
// words it says a stat with; the evaluator counts the share exactly). Nothing else changes with n. The profile says it as `reincarnations` (optional: a profile without it has none).
//
// Held three ways: hand-made cases of every term of the evaluator and of the builder (the same numbers as Python's tests), the builder held to an exhaustive search of every kit of a small pool, and
// the parity file fixtures/reincarnation/parity.json, which Python made (pipeline/tests/reincarnation_fixture.py): for instances of the brute-force family with their stats raised, the model JSON that
// Python's builder makes for each count, the value and kit of its optimum and the exact breakdown of that kit, all of which the browser's engine must make again.

const PARITY = JSON.parse(readFileSync(new URL("../fixtures/reincarnation/parity.json", import.meta.url), "utf8"));
const ZERO_STATS = { STR: 0, STA: 0, AGI: 0, DEX: 0, WIS: 0, INT: 0, CHA: 0 };
const EMPTY_KIT = new Array(SLOT_INSTANCES.length).fill(null);
const F = (numerator, denominator = 1) => new Rational(BigInt(numerator), BigInt(denominator));
const relative = (got, want) => Math.abs(got - want) / Math.max(1, Math.abs(want));

/** A profile with the stats of a character and the weights of some terms, which has reincarnated `reincarnations` times. */
const profile = (changes = {}, reincarnations = 0) => profileWith({ ...changes, ...(reincarnations === 0 ? {} : { reincarnations }) });
const valueOf = (p, kit = EMPTY_KIT, options) => evaluate(p, kit, null, options);

// ---- the rule ---------------------------------------------------------------------------------------------------------------------

describe("the rule", () => {
  it("has the numbers that Python's module has (the parity file holds Python's)", () => {
    const { constants } = PARITY;
    const cap = (n) => profileOf(profile({}, n)).statCap;
    expect(CONSTANTS.statCap.equals(F(constants.base_cap))).toBe(true);
    expect(cap(0).equals(F(constants.base_cap))).toBe(true);
    expect(cap(1).sub(cap(0)).equals(F(constants.cap_per_reincarnation))).toBe(true);
    expect(cap(constants.cap_limit).equals(F(constants.cap_limit))).toBe(true); // (more reincarnations than the cap needs to reach its limit)
    expect(profileOf(profile({}, 1)).pastShare.toString()).toBe(constants.past_cap_share);
    expect(MOST_REINCARNATIONS).toBe(constants.most_on_the_page);
  });

  it("is a cap of 510 plus 10 for each reincarnation and never above 1000", () => {
    const caps = [0, 1, 2, 16, 48, 49, 50, 1000].map((n) => profileOf(profile({}, n)).statCap.toString());
    expect(caps).toEqual(["510/1", "520/1", "530/1", "670/1", "990/1", "1000/1", "1000/1", "1000/1"]);
  });

  it("gives 11 points of cap to a reincarnation done at level 55 and 10 to one done at level 50 (a developer's statement; Python's test holds the same numbers)", () => {
    const cap = (a, b) => profileOf(profileWith({ ...(a ? { reincarnations: a } : {}), ...(b ? { reincarnations_55: b } : {}) })).statCap.toString();
    expect([[0, 0], [1, 0], [0, 1], [2, 1], [1, 2], [0, 3], [49, 49], [40, 40]].map(([a, b]) => cap(a, b))).toEqual(["510/1", "520/1", "521/1", "541/1", "542/1", "543/1", "1000/1", "1000/1"]);
    expect(profileOf(profileWith({ reincarnations_55: 1 })).pastShare.toString()).toBe("1/5"); // (soft from the first of either kind)
    expect(profileOf(profileWith({})).pastShare.toString()).toBe("0/1");
  });

  it("has no share past the cap for none, and a fifth from the first one", () => {
    expect(profileOf(profile()).pastShare.toString()).toBe("0/1");
    for (const n of [1, 2, 16, 49, 100]) expect(profileOf(profile({}, n)).pastShare.toString()).toBe("1/5");
  });

  it("counts a total of 560 as 528 at one reincarnation and as 510 at none (and never a floor: 561 is 528 and a fifth)", () => {
    expect(countedStat(profileOf(profile({}, 1)), F(560)).toString()).toBe("528/1");
    expect(countedStat(profileOf(profile()), F(560)).toString()).toBe("510/1");
    expect(countedStat(profileOf(profile({}, 1)), F(561)).toString()).toBe("2641/5");
  });

  it("never lets the cap pass 1000, and a total past it counts a fifth", () => {
    for (const n of [49, 400]) {
      expect(countedStat(profileOf(profile({}, n)), F(1200)).toString()).toBe("1040/1");
      expect(countedStat(profileOf(profile({}, n)), F(990)).toString()).toBe("990/1");
    }
  });

  it("counts a total below the cap, and one below zero, as it is", () => {
    for (const n of [0, 1, 7]) for (const total of [-30, 0, 255]) expect(countedStat(profileOf(profile({}, n)), F(total)).toString()).toBe(`${total}/1`);
  });

  it("takes a count that is not a whole number for no profile (the page offers 0 to 49 and the protocol holds a request to that)", () => {
    for (const bad of [1.5, "x", Number.NaN]) expect(() => profileOf({ ...profile(), reincarnations: bad }), String(bad)).toThrow();
  });
});

// ---- no reincarnation changes nothing ---------------------------------------------------------------------------------------------

describe("no reincarnation", () => {
  it("is what a profile without the field has, and values every kit as the engine always did", () => {
    const worn = (stats) => EMPTY_KIT.map((_, at) => (at === 0 ? gear("a", ["HEAD"], { stats }) : null));
    const everything = { HP: 1, MANA: 1, END: 1, AC: 1, ATK: 1, DEX: 1, CHA: 1 };
    for (const naked of [0, 100, 505, 600]) {
      for (const stats of [{}, { STR: 20, STA: 30, AGI: 40, DEX: 50, WIS: 60, INT: 70, CHA: 80 }, { STR: 900, STA: 900, AGI: 900, DEX: 900, WIS: 900, INT: 900, CHA: 900 }]) {
        const base = { naked: { STR: naked, STA: naked, AGI: naked, DEX: naked, WIS: naked, INT: naked, CHA: naked }, weights: everything, softcap: [300, 0.33], defense_cap: 200 };
        const plain = evaluate(profile(base), worn(stats), null);
        const zero = evaluate({ ...profile(base), reincarnations: 0 }, worn(stats), null);
        expect(JSON.stringify(zero.breakdown)).toBe(JSON.stringify(plain.breakdown));
      }
    }
  });

  it("values a curve of its own that goes on past 510 as the old engine did, with nothing clamped: bands to 700 and 600 in WIS and INT are worth 9450 (the old engine's own number)", () => {
    // each of the two mana pools (900 + 4.5 x the bands at 600: 100 + 250 + 1.25 x 400 = 850) is 4725
    const bands = { breaks: [100, 200, 700], slopes: [1, 2.5, 1.25, 0] };
    const raised = (extra) => profile({ weights: { MANA: 1 }, naked: { ...NAKED, WIS: 600, INT: 600 }, bands, ...extra });
    expect(valueOf(raised()).F.toString()).toBe("9450/1");
    expect(valueOf({ ...raised(), reincarnations: 0 }).F.toString()).toBe("9450/1");
  });

  it("gives the breakdown the fields it always had", () => {
    const { totals } = evaluate(profile(), EMPTY_KIT, null).breakdown;
    expect(Object.keys(totals).sort()).toEqual(["atk", "attributes", "counted", "end_average", "haste", "pools", "regen", "resists", "sheet", "weight10"]);
  });
});

// ---- the evaluator ----------------------------------------------------------------------------------------------------------------

const only = (weights, changes = {}, n = 0) => profile({ weights, ...changes }, n);
const nakedOf = (changes) => ({ ...ZERO_STATS, ...changes });

describe("the evaluator at one reincarnation and more", () => {
  it("counts a fifth of what charisma has past the cap", () => {
    for (const [n, total, counted] of [[0, 560, 510], [1, 560, 528], [1, 520, 520], [1, 400, 400], [3, 600, 552], [49, 1100, 1020]]) {
      const got = valueOf(only({ CHA: 1 }, { naked: nakedOf({ CHA: total }) }, n));
      expect(got.breakdown.parts.CHA.toString(), `${n} reincarnations, ${total}`).toBe(`${counted}/1`);
    }
  });

  it("counts a fifth of what dexterity and strength have past the cap", () => {
    expect(valueOf(only({ DEX: 1 }, { naked: nakedOf({ DEX: 560 }) }, 1)).breakdown.parts.DEX.toString()).toBe("528/1");
    const attack = valueOf(only({ ATK: 1 }, { naked: nakedOf({ STR: 560 }) }, 1)).breakdown.parts.ATK;
    expect(attack.equals(CONSTANTS.strToAtk.mul(F(528)))).toBe(true);
  });

  it("gives hit points at half a point to the cap and a tenth past it", () => {
    const pools = { HP: [{ cls: "WAR", base: 0, fac: 2 }], MANA: [], END: [{ cls: "WAR", base: 0, fac: 1 }] };
    const cases = [[0, 560, F(255).add(F(255, 2))], [1, 520, F(255).add(F(265, 2))], [1, 560, F(255).add(F(528 - 255, 2))], [2, 530, F(255).add(F(275, 2))]];
    for (const [n, total, sta] of cases) {
      const got = valueOf(only({ HP: 1 }, { naked: nakedOf({ STA: total }), pools }, n));
      expect(got.breakdown.parts.HP.equals(F(5).add(sta.mul(F(2)))), `${n} reincarnations, STA ${total}`).toBe(true); // 5 + fac x STA'
    }
  });

  it("runs the mana bands on to the new cap at their last slope, and a fifth of it past the cap", () => {
    const pools = { HP: [{ cls: "WAR", base: 0, fac: 1 }], MANA: [{ cls: "CLR", base: 0, fac: 1, stat: "WIS" }], END: [{ cls: "WAR", base: 0, fac: 1 }] };
    const at510 = F(100).add(F(250)).add(F(5, 4).mul(F(310))); // the bands: 1 to 100, 5/2 to 200, 5/4 to 510
    const cases = [[0, 600, at510], [1, 520, at510.add(F(5, 4).mul(F(10)))], [1, 600, at510.add(F(5, 4).mul(F(10))).add(F(5, 4).mul(F(16)))]];
    for (const [n, total, want] of cases) {
      const got = valueOf(only({ MANA: 1 }, { naked: nakedOf({ WIS: total }), pools }, n));
      expect(got.breakdown.parts.MANA.equals(want), `${n} reincarnations, WIS ${total}`).toBe(true);
    }
  });

  it("averages what the stats count for endurance", () => {
    const pools = { HP: [{ cls: "WAR", base: 0, fac: 1 }], MANA: [], END: [{ cls: "WAR", base: 0, fac: 1 }] };
    const naked = nakedOf({ STR: 560, STA: 520, DEX: 100, AGI: 0 });
    expect(valueOf(only({ END: 1 }, { naked, pools }, 1)).breakdown.totals.end_average.toString()).toBe(F(528 + 520 + 100, 4).toString());
    expect(valueOf(only({ END: 1 }, { naked, pools })).breakdown.totals.end_average.toString()).toBe(F(510 + 510 + 100, 4).toString());
  });

  it("counts a fifth of what agility has past the cap, in the armor class and in the evasion", () => {
    const got = valueOf(only({ AC: 4 }, { naked: nakedOf({ AGI: 600 }), defense_cap: 0, softcap: [1_000_000, 1] }, 1));
    const counted = F(520).add(F(80, 5));
    expect(got.breakdown.totals.sheet.X.equals(counted.div(F(20)))).toBe(true);
    expect(got.breakdown.parts.EVASION.equals(F(4).mul(CONSTANTS.agiToAc).mul(counted))).toBe(true);
  });

  it("never lowers a kit for another reincarnation, and raises it only past 510", () => {
    const worn = (stats) => EMPTY_KIT.map((_, at) => (at === 0 ? gear("a", ["HEAD"], { stats }) : null));
    const naked = { STR: 480, STA: 480, AGI: 480, DEX: 480, WIS: 480, INT: 480, CHA: 480 };
    const everything = { HP: 1, MANA: 1, END: 1, AC: 1, ATK: 1, DEX: 1, CHA: 1 };
    const values = [0, 1, 2, 3, 4, 5].map((n) => valueOf(profile({ naked, weights: everything }, n), worn({ STR: 60, STA: 60, AGI: 60, DEX: 60, WIS: 60, INT: 60, CHA: 60 })).F);
    for (let n = 1; n < values.length; n += 1) expect(values[n].compare(values[n - 1])).toBeGreaterThanOrEqual(0);
    expect(values[1].compare(values[0])).toBeGreaterThan(0);
    const under = [0, 1, 2, 3, 4, 5].map((n) => valueOf(profile({ naked, weights: everything }, n), worn({ STR: 20, STA: 20, AGI: 20, DEX: 20, WIS: 20, INT: 20, CHA: 20 })).F.toString());
    expect(new Set(under).size).toBe(1);
  });

  it("leaves the regeneration, the resists and the haste as they were", () => {
    const kit = EMPTY_KIT.map((_, at) => (at === 0 ? gear("a", ["HEAD"], { stats: { HPREG: 3 }, sv: { FIRE: 20 }, haste: 15 }) : null));
    const weights = { HPREG: 1, SV: 1, HASTE: 1 };
    const one = valueOf(only(weights), kit);
    const nine = valueOf(only(weights, {}, 9), kit);
    for (const part of ["REGEN", "RESISTS", "HASTE"]) expect(nine.breakdown.parts[part].toString()).toBe(one.breakdown.parts[part].toString());
  });

  it("has the breakdown it always had at any count", () => {
    const kit = EMPTY_KIT.map((_, at) => (at === 0 ? gear("a", ["HEAD"], { stats: { STR: 100 } }) : null));
    const naked = { ...NAKED, STR: 500, STA: 500, AGI: 500, DEX: 500, WIS: 500, INT: 500, CHA: 500 };
    const keys = (n) => Object.keys(valueOf(profile({ naked, weights: { HP: 1 } }, n), kit).breakdown.totals).sort();
    expect(keys(1)).toEqual(keys(0));
  });
});

// ---- the builder ------------------------------------------------------------------------------------------------------------------

let highs;
beforeAll(async () => {
  highs = await loadHighs();
});

/** Build, solve and value the answer exactly: the model's objective is the exact value of its kit. Returns the exact F and the kit (22 places). */
function solved(p, items) {
  const model = buildMilp(p, items, "stick", null, { any_rule: "explicit", haste_assumed: 0 });
  const got = solveModelWith(highs, clone(model), { budgetMs: 60_000, startedAt: performance.now(), onProgress() {} });
  expect(got.status).toBe("optimal");
  const byIdent = new Map(items.map((item) => [`${item.key}@${item.tier}`, item]));
  const kit = new Array(SLOT_INSTANCES.length).fill(null);
  for (const [column, group, key, tier] of model.item_cols) {
    for (let copy = 0; copy < Math.round(got.x[column]); copy += 1) kit[SLOT_INSTANCES.findIndex((name, at) => name === group && kit[at] === null)] = byIdent.get(`${key}@${tier}`);
  }
  const value = evaluate(p, kit, null, { setup: "stick", hasteAssumed: model.info.haste_assumed }).F;
  expect(relative(got.objective, value.toNumber()), `the model's ${got.objective} against the kit's ${value.toString()}`).toBeLessThanOrEqual(1e-9);
  return { value, kit };
}

const SLOTS = ["HEAD", "CHEST", "LEGS", "FEET"];
const STATS = [
  [{ STA: 60, STR: 10 }, { STA: 25, WIS: 70 }, { AGI: 50, DEX: 30 }],
  [{ STR: 55, CHA: 20 }, { STA: 40, INT: 40 }, { DEX: 65 }],
  [{ WIS: 35, STA: 35 }, { AGI: 80 }, { STR: 30, DEX: 30, CHA: 30 }],
  [{ STA: 50, AGI: 50 }, { WIS: 60, INT: 20 }, { STR: 70 }],
];
const WEIGHTS = [
  { HP: 1, MANA: 1, END: 1, AC: 1, ATK: 1, DEX: 1, CHA: 1 },
  { HP: 1, END: 3 },
  { MANA: 2, DEX: 1, ATK: 1 },
  { AC: 2, CHA: 1, HP: 1 },
];
const poolFor = () => SLOTS.map((slot, at) => STATS[at].map((stats, i) => gear(`${slot[0]}${i}`, [slot], { stats })));

/** The best exact value over every choice of one item (or none) in each of the four places. */
function bestByEnumeration(p, pools) {
  let best = null;
  const choose = (at, kit) => {
    if (at === SLOTS.length) {
      const value = evaluate(p, kit, null, { setup: "stick" }).F;
      if (best === null || value.compare(best) > 0) best = value;
      return;
    }
    for (const item of [null, ...pools[at]]) {
      const next = kit.slice();
      next[SLOT_INSTANCES.indexOf(SLOTS[at])] = item;
      choose(at + 1, next);
    }
  };
  choose(0, EMPTY_KIT.slice());
  return best;
}

describe("the builder", () => {
  for (const n of [0, 1, 2, 16]) {
    for (const [at, weights] of WEIGHTS.entries()) {
      it(`finds what an exhaustive search finds (${n} reincarnations, weights ${at})`, () => {
        const p = profile({ naked: { STR: 480, STA: 480, AGI: 480, DEX: 480, WIS: 480, INT: 480, CHA: 480 }, weights, softcap: [300, 0.33], defense_cap: 200 }, n);
        const pools = poolFor();
        const { value } = solved(p, pools.flat());
        expect(value.equals(bestByEnumeration(p, pools))).toBe(true);
      });
    }
  }

  it("lets the model wear what the hard cap would waste", () => {
    const items = [gear("big", ["HEAD"], { stats: { CHA: 30 } })]; // 530: nothing counts past 510 for none, and 520 + 10 / 5 for one
    const base = { naked: { ...NAKED, CHA: 500 }, weights: { CHA: 1 } };
    expect(solved(profile(base), items).value.toString()).toBe("510/1");
    expect(solved(profile(base, 1), items).value.toString()).toBe("522/1");
  });

  it("builds the model of no reincarnation as it always did: the very document, with or without the field", () => {
    const p = profile({ weights: WEIGHTS[0], naked: { STR: 480, STA: 480, AGI: 480, DEX: 480, WIS: 480, INT: 480, CHA: 480 } });
    const items = poolFor().flat();
    const build = (profileGiven) => JSON.stringify(buildMilp(profileGiven, items, "stick", null, { any_rule: "explicit", haste_assumed: 0 }));
    expect(build({ ...p, reincarnations: 0 })).toBe(build(p));
  });

  it("has more segments of its curves for a count of reincarnations than for none, never fewer", () => {
    const p = profile({ weights: { HP: 1, ATK: 1 }, naked: { ...NAKED, STR: 500, STA: 500 } });
    const items = [gear("a", ["HEAD"], { stats: { STR: 90, STA: 90 } })];
    const rows = (n) => buildMilp({ ...p, reincarnations: n }, items, "stick", null, { any_rule: "explicit", haste_assumed: 0 }).row_names.length;
    expect(rows(1)).toBeGreaterThanOrEqual(rows(0));
  });
});

// ---- the parity file --------------------------------------------------------------------------------------------------------------

describe("the parity file that Python made", () => {
  const shared = sharedOf(SAMPLE);
  const found = (name) => SAMPLE.paths("case", "brute/").find((path) => path.endsWith(`/${name}.json`) || path === `${name}.json`);

  it("has cases, each with a count of reincarnations and a stat of the best kit past the raised cap", () => {
    expect(PARITY.cases.length).toBeGreaterThan(15);
    for (const entry of PARITY.cases) {
      const cap = Math.min(510 + 10 * entry.reincarnations, 1000);
      const attributes = Object.values(entry.breakdown.totals.attributes).map((text) => Number(text.split("/")[0]));
      expect(Math.max(...attributes), `${entry.case} ${entry.reincarnations}`).toBeGreaterThan(cap);
    }
  });

  for (const entry of PARITY.cases) {
    it(`${entry.case} with the naked stats ${entry.shift} higher, at ${entry.reincarnations} reincarnations: the model, the value and the breakdown are Python's`, () => {
      const path = found(entry.case);
      expect(path, `the case ${entry.case}`).toBeDefined();
      const doc = clone(SAMPLE.read(path));
      doc.inputs.profile.naked = Object.fromEntries(Object.entries(doc.inputs.profile.naked).map(([stat, value]) => [stat, value + entry.shift]));
      doc.inputs.profile.reincarnations = entry.reincarnations;
      const c = caseOf(shared, doc);
      const solve = doc.solves[0];
      const model = buildMilp(c.profile, c.poolOf(solve), c.setup, c.buffset, c.optionsOf(solve));
      expect(compare(model, entry.model).slice(0, 5)).toEqual([]);
      expect(JSON.stringify(model) === JSON.stringify(entry.model), "the document is not the one Python wrote, to the last digit").toBe(true);
      // the optimum is the value Python found
      const got = solveModelWith(highs, clone(model), { budgetMs: 120_000, startedAt: performance.now(), onProgress() {} });
      expect(got.status).toBe("optimal");
      expect(relative(got.objective, exact(entry.F).toNumber())).toBeLessThanOrEqual(1e-9);
      // and the kit Python found, valued here, has the breakdown Python made of it
      const kit = entry.kit.map((pair) => (pair === null ? null : c.itemAt(pair[0], pair[1])));
      const valued = evaluate(c.profile, kit, entry.buffs, { setup: c.setup, hasteAssumed: entry.haste_assumed, buffset: c.buffset ?? undefined, monkBins: c.bins });
      expect(JSON.parse(JSON.stringify(valued.breakdown))).toEqual(entry.breakdown);
    });
  }

  it("is held by Python: the file is what its model makes now (pipeline/tests/test_reincarnation.py)", () => {
    expect(PARITY.format).toBe(1);
  });
});

// ---- the scenario of a request, the profile of a view, the value of a kit, the worker ----------------------------------------------------

const MANIFEST = parseManifest({
  version: 2,
  highs: "1.15.3",
  data_release: "data-2026-10-14",
  rules_version: "2026-10-13",
  client: { path: "/assets/engine/client-AAAAAAAA.js", bytes: 9000, gzip: 3000 },
  worker: { path: "/assets/engine/worker-BBBBBBBB.js", bytes: 120000, gzip: 40000 },
  wasm: { path: "/assets/engine/highs-0123456789ABCDEF.wasm", bytes: 3531385, gzip: 1200000, sha256: "0123456789abcdef" + "f".repeat(48) },
  items: { path: "/assets/engine/data/items-89ABCDEF01234567.json", bytes: 10346, gzip: 3000, sha256: "89abcdef01234567" + "1".repeat(48) },
  trios: { "pal-mnk-ber": [50] },
});
const [C0] = EQUIP_NOW.cases;
const asked = (reincarnations) => bestKitRequest({ ...C0.scenario, ...(reincarnations === undefined ? {} : { reincarnations }) }, 4);

describe("the scenario of a request", () => {
  it("takes no count, or a whole number from 0 to the most the page offers, and sends a detached copy of it", () => {
    expect(MOST_REINCARNATIONS).toBe(49);
    expect(validateRequest(asked(), MANIFEST).scenario).toEqual(C0.scenario);
    for (const n of [0, 1, 7, MOST_REINCARNATIONS]) {
      const original = asked(n);
      const clean = validateRequest(original, MANIFEST);
      expect(clean.scenario.reincarnations).toBe(n);
      expect(clean.scenario).not.toBe(original.scenario);
    }
  });

  it("refuses a count that is not a whole number in range", () => {
    for (const bad of [MOST_REINCARNATIONS + 1, -1, 1.5, "3", null, true, Number.NaN, [3]]) {
      expect(() => validateRequest(asked(bad), MANIFEST), String(bad)).toThrow(/bad-request/);
    }
  });
});

describe("the second count of a request (the reincarnations done at level 55)", () => {
  const withBoth = (a, b) => bestKitRequest({ ...C0.scenario, ...(a === undefined ? {} : { reincarnations: a }), ...(b === undefined ? {} : { reincarnations_55: b }) }, 4);

  it("takes no count, or a whole number from 0 to the most the page offers, as the first does", () => {
    expect(validateRequest(withBoth(), MANIFEST).scenario).toEqual(C0.scenario); // (a request with neither is what it was)
    for (const [a, b] of [[0, 0], [2, 1], [undefined, 7], [MOST_REINCARNATIONS, MOST_REINCARNATIONS]]) expect(validateRequest(withBoth(a, b), MANIFEST).scenario.reincarnations_55).toBe(b);
    for (const bad of [MOST_REINCARNATIONS + 1, -1, 1.5, "3", null, true, Number.NaN, [3]]) expect(() => validateRequest(withBoth(1, bad), MANIFEST), String(bad)).toThrow(/bad-request/);
  });

  it("makes the profile of the view with the cap of the two counts", () => {
    const read = readBundle(JSON.parse(BUNDLE_BYTES.toString("utf8")));
    const view = (extra) => profileOf(viewProfile(read, { ...C0.scenario, ...extra }, undefined)).statCap.toString();
    expect([view({}), view({ reincarnations: 2 }), view({ reincarnations_55: 1 }), view({ reincarnations: 2, reincarnations_55: 1 })]).toEqual(["510/1", "530/1", "521/1", "541/1"]);
  });
});

describe("the profile of a view", () => {
  const read = readBundle(JSON.parse(BUNDLE_BYTES.toString("utf8")));

  it("is the bundle's own for no count, and carries the count for any other", () => {
    const plain = viewProfile(read, C0.scenario);
    expect("reincarnations" in plain).toBe(false);
    expect(viewProfile(read, { ...C0.scenario, reincarnations: 0 })).toEqual(plain);
    const raised = viewProfile(read, { ...C0.scenario, reincarnations: 3 });
    expect(raised.reincarnations).toBe(3);
    expect(Object.isFrozen(raised)).toBe(true);
    expect(profileOf(raised).statCap.toString()).toBe("540/1");
    expect({ ...raised, reincarnations: undefined }).toEqual({ ...plain, reincarnations: undefined }); // (nothing else of the profile changes)
  });

  it("carries the count with the weights of a request", () => {
    const weights = { multipliers: { AC: 2 } };
    const raised = viewProfile(read, { ...C0.scenario, reincarnations: 2 }, weights);
    expect(raised.reincarnations).toBe(2);
    expect(raised.weights).toEqual(viewProfile(read, C0.scenario, weights).weights);
  });
});

describe("the value of a kit that came in a link", () => {
  const records = new Map(JSON.parse(readFileSync(new URL("../fixtures/site/results/items.json", import.meta.url), "utf8")).items.map((record) => [record.key ?? `w${record.id}`, record]));
  const bundle = JSON.parse(BUNDLE_BYTES.toString("utf8"));
  const places = C0.kit.flatMap((ident, slotIndex) => (ident === null ? [] : [{ slotIndex, key: ident.slice(0, ident.lastIndexOf("@")), tier: Number(ident.slice(ident.lastIndexOf("@") + 1)) }]));
  const value = (extra = {}) => valueOfKit({ bundle, records, race: C0.scenario.race, role: C0.scenario.role, buffs: C0.scenario.buffs, evidence: C0.scenario.evidence, places, ...extra });

  it("is what it was for no count, and for a kit that no cap touches the same for any count", () => {
    const plain = value();
    expect(value({ reincarnations: 0 })).toEqual(plain);
    expect(value({ reincarnations: 5 }).F).toBe(plain.F); // (the stats of the invented kit are far below 510)
  });

  it("counts the stats past the cap of the count: more for a kit with more stamina than 510 allows", () => {
    const head = records.get("w90003");
    const strong = new Map(records).set("w90003", { ...head, stats: { ...head.stats, STA: 2000 } });
    const at = (reincarnations) => Number(valueOfKit({ bundle, records: strong, race: C0.scenario.race, role: C0.scenario.role, buffs: C0.scenario.buffs, evidence: C0.scenario.evidence, places, reincarnations }).value);
    const [none, one, five] = [0, 1, 5].map(at);
    expect(one).toBeGreaterThan(none);
    expect(five).toBeGreaterThan(one);
    expect(at(undefined)).toBe(none);
  });
});

describe("the worker", () => {
  it("answers a request for the best kit of a player who has reincarnated, worth at least what the answer for none is", async () => {
    const h = harness({ solver: highs });
    await h.start();
    const none = await h.ask(asked());
    const raised = await h.ask(asked(MOST_REINCARNATIONS));
    for (const answer of [none, raised]) expect(answer.last, JSON.stringify(answer.last).slice(0, 200)).toMatchObject({ type: "result", mode: "best-kit" });
    expect(Number(raised.last.value)).toBeGreaterThanOrEqual(Number(none.last.value) - 1e-6);
  });

  it("does not keep a session of one count for a request of another", async () => {
    const h = harness({ solver: highs });
    await h.start();
    const equip = (n) => ({ v: 1, kind: "scenario", trio: SLUG, level: 50, mode: "equip-now", scenario: { ...C0.scenario, ...(n === 0 ? {} : { reincarnations: n }) }, owned: C0.owned.map((pair) => [...pair]), budgetMs: 120_000 });
    await h.ask(equip(0));
    await h.ask(equip(0));
    expect(h.scenarios.stats().sessions, "the session of the same view is kept").toBe(1);
    await h.ask(equip(3));
    expect(h.scenarios.stats().sessions, "another count is another session").toBe(2);
    await h.ask(equip(3));
    expect(h.scenarios.stats().sessions).toBe(2);
  });
});

// ---- what the answer says of the stats --------------------------------------------------------------------------------------------

describe("the stats of the answer of a player who has reincarnated", () => {
  const expectation = { id: 4, kind: "scenario", mode: "best-kit" };
  const reply = (over = {}) => ({
    v: 1,
    type: "result",
    id: 4,
    kind: "scenario",
    mode: "best-kit",
    status: "optimal",
    proven: true,
    label: null,
    F: "5/1",
    value: 5,
    kit: ["w90003@4", ...new Array(21).fill(null)],
    buffs: [],
    hasteAssumed: 0,
    elapsedMs: 12.5,
    ...over,
  });
  const STATS = { cap: 540, totals: [560, 100, 99, 541, 200, 150, 0], counted: [544, 100, 99, 540, 200, 150, 0] };

  it("are accepted in the answer to a best kit, as a copy, and an answer without them is what it was", () => {
    const clean = validateFromWorker(reply({ stats: STATS }), expectation);
    expect(clean.stats).toEqual(STATS);
    expect(clean.stats).not.toBe(STATS);
    expect(clean.stats.totals).not.toBe(STATS.totals);
    expect(validateFromWorker(reply(), expectation)).not.toHaveProperty("stats");
  });

  it("are refused when they are not a cap and seven whole numbers for the totals and the counts, and in no other mode", () => {
    for (const bad of [
      null, [], "540", { ...STATS, cap: 1.5 }, { ...STATS, cap: "540" }, { ...STATS, cap: -1 }, { ...STATS, cap: 1001 },
      { ...STATS, totals: STATS.totals.slice(1) }, { ...STATS, counted: [...STATS.counted, 1] }, { ...STATS, totals: STATS.totals.map(String) },
      { ...STATS, totals: [1.5, 1, 1, 1, 1, 1, 1] }, { ...STATS, counted: [Number.NaN, 1, 1, 1, 1, 1, 1] }, { ...STATS, extra: 1 },
      { cap: 540, totals: STATS.totals }, { totals: STATS.totals, counted: STATS.counted }, { ...STATS, totals: "5600000" },
    ]) {
      expect(() => validateFromWorker(reply({ stats: bad }), expectation), JSON.stringify(bad)).toThrow();
    }
    expect(() => validateFromWorker({ ...reply({ stats: STATS }), mode: "equip-now" }, { ...expectation, mode: "equip-now" })).toThrow();
  });
});

describe("the worker's answer for a count", () => {
  it("has the stats of the kit for a count above 0: the cap, the totals and what each counts as, and none for no count", async () => {
    const h = harness({ solver: highs });
    await h.start();
    const none = await h.ask(asked());
    expect(none.last).not.toHaveProperty("stats");
    const raised = await h.ask(asked(MOST_REINCARNATIONS));
    const { stats } = raised.last;
    expect(stats.cap).toBe(1000);
    expect(stats.totals).toHaveLength(7);
    expect(stats.counted).toHaveLength(7);
    stats.totals.forEach((total, at) => expect(stats.counted[at], `attribute ${at}`).toBe(total <= stats.cap ? total : stats.cap + Math.floor((total - stats.cap) / 5)));
    // the page's client holds the answer to the protocol: the fields are the ones it takes
    expect(validateFromWorker(raised.last, { id: raised.id, kind: "scenario", mode: "best-kit" }).stats).toEqual(stats);
  });
});
