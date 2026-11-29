import { readFileSync } from "node:fs";
import loadHighs from "highs";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { CONSTANTS, SLOT_INSTANCES, evaluate } from "../pipeline/trioforge/site/static/engine/evaluate.js";
import { compare } from "../pipeline/trioforge/site/static/engine/milpjson.js";
import { BACKSTAB_CLASS, BACKSTAB_MODES, NoPiercerError, PIERCING_SKILLS, backstabGroups, buildMilp, hasteLevels, isPiercer, readItem, readOptions } from "../pipeline/trioforge/site/static/engine/model.js";
import { parseManifest } from "../pipeline/trioforge/site/static/engine/manifest.js";
import { pruneReport } from "../pipeline/trioforge/site/static/engine/prune.js";
import { validateRequest } from "../pipeline/trioforge/site/static/engine/protocol.js";
import { closeSession, createSession, placeCanonically, setScenario, solve } from "../pipeline/trioforge/site/static/engine/solve.js";
import { REFERENCE, bestKitRequest, caseRequest, harness, pageChecks } from "./best-kit-harness.mjs";
import { caseOf, clone, deepFreeze, exact, identOf, kitPairs, sharedOf } from "./engine-cases.mjs";
import { SAMPLE } from "./engine-fixtures.mjs";
import { ITEMS_BYTES, bundleFor, makeSite } from "./engine-site-fixture.mjs";

// The backstab weapon in the browser's engine (the twin of pipeline/tests/test_backstab.py): a constraint with no weight. A kit may be asked to hold a piercing weapon (the skill "Piercing" or "1H Piercing", usable by a
// Rogue): "any" in the main hand, the off hand or an Any place, "main" in the main hand. The builder adds one row, the pruning compares one more dimension, the canonical placement of a solution keeps the piercer where it
// counts, and a pool with no piercer that can count has no model (a NoPiercerError, said to the visitor as a bad request). With no requirement everything is what it was.
//
// Held three ways: the predicate and the options by hand; the parity file fixtures/backstab/parity.json, which Python made (pipeline/tests/backstab_fixture.py): for invented instances, in every setup, the model JSON that
// Python's builder makes, the pool that Python's pruning keeps, and the exact best value over every legal kit that meets the requirement (found by listing them all, with no line shared with the builder), the very kit
// of Python's canonical solve, and the best value with no requirement; and the requests and the worker on the site of the engine tests.

const PARITY = JSON.parse(readFileSync(new URL("../fixtures/backstab/parity.json", import.meta.url), "utf8"));
vi.setConfig({ testTimeout: 120_000 });

let highs;
beforeAll(async () => {
  highs = await loadHighs();
});

const FIXED = Object.freeze({ any_rule: "explicit", haste_assumed: 0 });
const PROFILE = Object.freeze({ ...JSON.parse(JSON.stringify(PARITY.cases[0].inputs.profile)), monk: null }); // (a profile of the fixtures with no Monk curve: the hand-made pools below have no Monk bins)

// ---- the predicate ----------------------------------------------------------------------------------------------------------------

const item = (over = {}) => ({
  key: "a",
  tier: 0,
  stats: {},
  sv: {},
  slots: ["PRIMARY", "SECONDARY"],
  classes: ["ROG", "WAR"],
  deity: null,
  races: null,
  lore: false,
  haste: 0,
  weight10: 0,
  weapon: { skill: "1H Piercing", dmg: 10, delay: 20, bonus: null, two_handed: false },
  is_shield: false,
  ...over,
});
const piercer = (skill, classes = ["ROG"]) => readItem(item({ classes, weapon: skill === null ? null : { skill, dmg: 10, delay: 20, bonus: null, two_handed: false } }), 0);

describe("the predicate", () => {
  it("has the labels, the class and the words that Python's module has (the parity file holds Python's)", () => {
    const { constants } = PARITY;
    expect([...PIERCING_SKILLS]).toEqual(constants.skills);
    expect(BACKSTAB_CLASS).toBe(constants.class);
    expect([...BACKSTAB_MODES]).toEqual(constants.modes);
    for (const mode of constants.modes) expect([...backstabGroups(mode)]).toEqual(constants.groups[mode]);
    expect(CONSTANTS.slotGroups.map(([name]) => name)).toEqual(expect.arrayContaining(Object.values(constants.groups).flat()));
  });

  it("is a weapon whose skill is exactly Piercing or 1H Piercing", () => {
    for (const [skill, want] of [["Piercing", true], ["1H Piercing", true], ["2H Piercing", false], ["1H Slashing", false], ["1H Blunt", false], ["Archery", false], ["Throwing", false], ["piercing", false], ["Piercing ", false], [null, false]]) {
      expect(isPiercer(piercer(skill)), String(skill)).toBe(want);
    }
    expect(isPiercer(readItem(item({ weapon: null }), 0))).toBe(false);
    expect(isPiercer(readItem(item({ weapon: { dmg: 10, delay: 20, bonus: null, two_handed: false } }), 0))).toBe(false); // (a weapon with no skill)
  });

  it("has to be usable by a Rogue, since the backstab is the Rogue's", () => {
    expect(isPiercer(piercer("1H Piercing", ["ROG", "BRD"]))).toBe(true);
    expect(isPiercer(piercer("1H Piercing", ["BRD", "WAR"]))).toBe(false);
    expect(isPiercer(piercer("1H Piercing", []))).toBe(false);
  });

  it("knows the places each word counts a piercer in, and no word that is not one", () => {
    expect([...backstabGroups("any")]).toEqual(["PRIMARY", "SECONDARY", "ANY"]);
    expect([...backstabGroups("main")]).toEqual(["PRIMARY"]);
    for (const bad of ["", "ANY", "off", null, undefined, true, 1, ["any"]]) expect(() => backstabGroups(bad), String(bad)).toThrow();
  });
});

describe("the option", () => {
  it("is absent, null, or one of the two words, and nothing else", () => {
    expect(readOptions({}).backstab).toBeNull();
    expect(readOptions({ backstab: null }).backstab).toBeNull();
    expect(readOptions({ backstab: "any" }).backstab).toBe("any");
    expect(readOptions({ backstab: "main" }).backstab).toBe("main");
    for (const bad of ["", "ANY", "off", true, false, 1, ["any"], {}]) expect(() => readOptions({ backstab: bad }), String(bad)).toThrow(/backstab/);
  });
});

// ---- the parity file --------------------------------------------------------------------------------------------------------------

describe("the parity file that Python made", () => {
  const shared = sharedOf(SAMPLE);
  const held = PARITY.cases.filter((entry) => entry.refused === undefined);
  const refused = PARITY.cases.filter((entry) => entry.refused !== undefined);
  const read = (entry) => {
    const c = caseOf(shared, { inputs: entry.inputs, records: entry.records });
    return { c, pool: c.poolOf(entry), options: c.optionsOf(entry) };
  };
  const placesOf = (mode) => SLOT_INSTANCES.map((group, at) => [group, at]).filter(([group]) => PARITY.constants.groups[mode].includes(group)).map(([, at]) => at);

  it("has cases that hold the row at work, in every setup, and cases that have no model", () => {
    expect(PARITY.format).toBe(1);
    expect(held.length).toBeGreaterThanOrEqual(30);
    expect(refused.length).toBeGreaterThanOrEqual(3);
    expect(held.filter((entry) => entry.free_F !== entry.F).length).toBeGreaterThanOrEqual(28);
    expect(new Set(held.map((entry) => entry.inputs.setup))).toEqual(new Set(["dw", "1h-shield", "2h", "stick", "ranged"]));
    expect(new Set(held.map((entry) => entry.mode))).toEqual(new Set(["any", "main"]));
  });

  for (const entry of held) {
    it(`${entry.id}: the model and the pruning are Python's, and the best kit and its value are the brute force's`, () => {
      const { c, pool, options } = read(entry);
      // the model: to the last digit
      const model = buildMilp(c.profile, pool, c.setup, c.buffset, options);
      expect(compare(model, entry.model).slice(0, 5)).toEqual([]);
      expect(JSON.stringify(model) === JSON.stringify(entry.model), "the document is not the one Python wrote, to the last digit").toBe(true);
      expect(model.row_names.filter((name) => name.startsWith("stab."))).toEqual([`stab.${entry.mode}`]);
      expect(model.info.backstab).toBe(entry.mode);
      // the pruning: the pool Python kept, and the dimensions it compared
      const report = pruneReport(pool, c.profile, 0, c.setup, c.buffset, options);
      expect(report.kept.map(identOf)).toEqual(entry.kept);
      expect(report.compared).toEqual(entry.compared);
      // the solve with the tie stage and the canonical placement: the exact value is the brute force's, the kit is Python's place for place, and it meets the requirement
      const session = createSession({ highs, profile: c.profile, setup: c.setup, buffset: c.buffset, monkBins: c.bins, procs: c.procs });
      try {
        setScenario(session, "main", pool, deepFreeze(clone(entry.options)));
        const got = solve(session, { scenario: "main", budgetMs: 120_000, canonical: true });
        expect(got.status).toBe("optimal");
        expect(got.F.toString(), `${entry.id}: F`).toBe(exact(entry.F).toString());
        expect(kitPairs(got.kit), `${entry.id}: the kit, place for place`).toEqual(entry.kit);
        expect(got.buffs).toEqual(entry.buffs);
        expect(placesOf(entry.mode).some((at) => got.kit[at] !== null && isPiercer(readItem(got.kit[at], 0))), `${entry.id}: a piercer where ${entry.mode} counts one`).toBe(true);
        const valued = evaluate(c.profile, got.kit, c.buffset === null ? null : got.buffs, { setup: c.setup, hasteAssumed: got.hasteAssumed, monkBins: c.bins, buffset: c.buffset ?? undefined, procs: c.procs ?? undefined });
        expect(valued.F.equals(got.F)).toBe(true);
        // with no requirement the same pool is worth the brute force's free maximum (what the requirement costs is the difference); a truthful instance is solved at the level that won, so its free maximum is not this program's
        const { backstab, ...plain } = clone(entry.options);
        expect(backstab).toBe(entry.mode);
        if (entry.haste === null) {
          setScenario(session, "free", pool, deepFreeze(plain));
          const free = solve(session, { scenario: "free", budgetMs: 120_000, canonical: true });
          expect(free.F.toString(), `${entry.id}: no requirement`).toBe(exact(entry.free_F).toString());
        }
      } finally {
        closeSession(session);
      }
    });
  }

  for (const entry of refused) {
    it(`${entry.id}: a pool with no piercer that can count has no model, as in Python, and the pruning still answers`, () => {
      const { c, pool, options } = read(entry);
      expect(() => buildMilp(c.profile, pool, c.setup, c.buffset, options)).toThrow(NoPiercerError);
      expect(() => hasteLevels(c.profile, pool, c.setup, c.buffset, options)).toThrow(NoPiercerError);
      expect(() => pruneReport(pool, c.profile, 0, c.setup, c.buffset, options)).not.toThrow();
    });
  }
});

// ---- the canonical placement keeps the piercer where it counts ----------------------------------------------------------------------

describe("the canonical placement", () => {
  const profile = PROFILE;
  const worn = (groups) => Object.fromEntries([...groups].map(([group, placed]) => [group, placed.map((one) => one.key)]));
  const solved = (items, mode) => {
    const session = createSession({ highs, profile, setup: "stick", buffset: null });
    try {
      setScenario(session, "m", items, { ...FIXED, backstab: mode });
      const got = solve(session, { scenario: "m", budgetMs: 60_000, canonical: true });
      const byGroup = new Map();
      got.kit.forEach((one, at) => {
        if (one === null) return;
        if (!byGroup.has(SLOT_INSTANCES[at])) byGroup.set(SLOT_INSTANCES[at], []);
        byGroup.get(SLOT_INSTANCES[at]).push(one);
      });
      return worn(byGroup);
    } finally {
      closeSession(session);
    }
  };
  const gear = (key, slots, stats, over = {}) => ({ ...item({ key, slots, stats, weapon: null }), ...over });
  const dagger = (key, slots, stats, over = {}) => item({ key, slots, stats, ...over });
  const sword = (key, slots, stats) => item({ key, slots, stats, weapon: { skill: "1H Slashing", dmg: 20, delay: 30, bonus: null, two_handed: false } });
  const weighted = { ...profile, weights: { HP: 1 } };

  it("keeps the piercer in the main hand when a sword that sorts first is worth the same in it", () => {
    const session = createSession({ highs, profile: weighted, setup: "stick", buffset: null });
    try {
      setScenario(session, "m", [sword("asw", ["PRIMARY", "SECONDARY"], { HP: 100 }), dagger("zdag", ["PRIMARY", "SECONDARY"], { HP: 10 })], { ...FIXED, backstab: "main" });
      const got = solve(session, { scenario: "m", budgetMs: 60_000, canonical: true });
      expect(got.kit[SLOT_INSTANCES.indexOf("PRIMARY")].key).toBe("zdag");
      expect(got.kit[SLOT_INSTANCES.indexOf("SECONDARY")].key).toBe("asw");
    } finally {
      closeSession(session);
    }
  });

  it("keeps a piercer in an Any place, the first by key that can stand there, when the rule would put it in a place that does not count", () => {
    const session = createSession({ highs, profile: weighted, setup: "stick", buffset: null });
    try {
      const items = [
        sword("asw", ["PRIMARY"], { HP: 100 }),
        dagger("zdag", ["PRIMARY", "WAIST", "ANY"], { HP: 10 }, { lore: true }),
        dagger("ydag", ["PRIMARY", "WAIST", "ANY"], { HP: 10 }, { lore: true }),
        gear("any1", ["ANY"], { HP: 5 }),
      ];
      setScenario(session, "m", items, { ...FIXED, backstab: "any" });
      const got = solve(session, { scenario: "m", budgetMs: 60_000, canonical: true });
      const where = (group) => got.kit.flatMap((one, at) => (one !== null && SLOT_INSTANCES[at] === group ? [one.key] : []));
      expect([where("PRIMARY"), where("WAIST"), where("ANY")]).toEqual([["asw"], ["zdag"], ["any1", "ydag"]]); // (Python's test says the same)
      // with no requirement the piercer goes by the rule, to the earliest group with a column for it
      setScenario(session, "plain", items, { ...FIXED });
      const plain = solve(session, { scenario: "plain", budgetMs: 60_000, canonical: true });
      expect(plain.kit.map((one, at) => (one !== null && one.key === "ydag" ? SLOT_INSTANCES[at] : null)).filter(Boolean)).toEqual(["WAIST"]);
    } finally {
      closeSession(session);
    }
  });

  it("puts the piercer of a solution in an Any place when the arrangement it is given has it where the requirement does not count it (placeCanonically itself, not the solve)", () => {
    const session = createSession({ highs, profile: weighted, setup: "stick", buffset: null });
    try {
      const items = [sword("asw", ["PRIMARY"], { HP: 100 }), dagger("zdag", ["WAIST", "ANY"], { HP: 10 })];
      const groups = new Map([["PRIMARY", [items[0]]], ["WAIST", [items[1]]]]); // (the piercer in the waist: an arrangement the model has a column for, which meets nothing)
      setScenario(session, "m", items, { ...FIXED, backstab: "any" });
      const placed = placeCanonically(session.scenarios.get("m").model, groups, () => exact("1/1"), "stick");
      expect([...placed].map(([group, there]) => [group, there.map((one) => one.key)]).sort()).toEqual([["ANY", ["zdag"]], ["PRIMARY", ["asw"]]]);
      setScenario(session, "plain", items, { ...FIXED });
      const free = placeCanonically(session.scenarios.get("plain").model, groups, () => exact("1/1"), "stick");
      expect([...free].map(([group, there]) => [group, there.map((one) => one.key)]).sort()).toEqual([["PRIMARY", ["asw"]], ["WAIST", ["zdag"]]]); // (with no requirement it goes by the rule)
    } finally {
      closeSession(session);
    }
  });

  it("keeps one of two copies of a piercer in an Any place when both stand in Any places and none in a hand, with the rooms counted right (the same kit as Python's test of it)", () => {
    const session = createSession({ highs, profile: weighted, setup: "stick", buffset: null });
    try {
      const where = (kit, group) => kit.flatMap((one, at) => (one !== null && SLOT_INSTANCES[at] === group ? [one.key] : []));
      // (1) the piercer fits the Any places alone: the solve wears both copies there
      setScenario(session, "only", [sword("asw", ["PRIMARY"], { HP: 100 }), dagger("dag", ["ANY"], { HP: 10 })], { ...FIXED, backstab: "any" });
      const only = solve(session, { scenario: "only", budgetMs: 60_000, canonical: true });
      expect([where(only.kit, "PRIMARY"), where(only.kit, "WAIST"), where(only.kit, "ANY")]).toEqual([["asw"], [], ["dag", "dag"]]);
      // (2) it fits the waist too: the solve wears three copies (the waist and both Any places), and placing the two in the Any places moves one to the waist and keeps the other in an Any place
      const items = [sword("asw", ["PRIMARY"], { HP: 100 }), dagger("dag", ["WAIST", "ANY"], { HP: 10 })];
      setScenario(session, "waist", items, { ...FIXED, backstab: "any" });
      const model = session.scenarios.get("waist").model;
      const placed = placeCanonically(model, new Map([["PRIMARY", [items[0]]], ["ANY", [items[1], items[1]]]]), () => exact("1/1"), "stick");
      expect(Object.fromEntries([...placed].map(([group, there]) => [group, there.map((one) => one.key)]))).toEqual({ PRIMARY: ["asw"], WAIST: ["dag"], ANY: ["dag"] });
      // (3) the piercer only in the waist is moved to an Any place, one copy: the other one stays by the rule
      const moved = placeCanonically(model, new Map([["PRIMARY", [items[0]]], ["WAIST", [items[1]]]]), () => exact("1/1"), "stick");
      expect(Object.fromEntries([...moved].map(([group, there]) => [group, there.map((one) => one.key)]))).toEqual({ PRIMARY: ["asw"], ANY: ["dag"] });
    } finally {
      closeSession(session);
    }
  });
});

// ---- the request ------------------------------------------------------------------------------------------------------------------

const MANIFEST = parseManifest({
  version: 2,
  highs: "1.15.3",
  data_release: "data-2026-10-14",
  rules_version: "2026-10-13",
  client: { path: "/assets/engine/client-AAAAAAAA.js", bytes: 9000, gzip: 3000 },
  worker: { path: "/assets/engine/worker-BBBBBBBB.js", bytes: 120000, gzip: 40000 },
  wasm: { path: "/assets/engine/highs-0123456789ABCDEF.wasm", bytes: 3531385, gzip: 1200000, sha256: "0123456789abcdef" + "f".repeat(48) },
  items: { path: "/assets/engine/data/items-89ABCDEF01234567.json", bytes: 10346, gzip: 3000, sha256: "89abcdef01234567" + "1".repeat(48) },
  trios: { "pal-mnk-ber": [50], "rog-mnk-ber": [50], "brd-nec-rog": [50] },
});
const [C0] = REFERENCE.cases;
const ROGUE = "rog-mnk-ber"; // (a trio with a Rogue: the requirement is the Rogue's, so it is for such a trio alone)
const asked = (backstab, trio = ROGUE) => bestKitRequest({ ...C0.scenario, ...(backstab === undefined ? {} : { backstab }) }, 4, undefined, { trio });

describe("the scenario of a request", () => {
  it("takes no requirement, or one of the two words, and sends a detached copy of it", () => {
    expect(validateRequest(asked(), MANIFEST).scenario).toEqual(C0.scenario);
    for (const word of ["any", "main"]) {
      const original = asked(word);
      const clean = validateRequest(original, MANIFEST);
      expect(clean.scenario.backstab).toBe(word);
      expect(clean.scenario).not.toBe(original.scenario);
    }
  });

  it("is for a trio with a Rogue: a trio with none refuses it, wherever the Rogue stands in the name of a trio that has one", () => {
    for (const word of ["any", "main"]) {
      expect(() => validateRequest(asked(word, "pal-mnk-ber"), MANIFEST), word).toThrow(/bad-request.*a backstab weapon can only be asked for a trio with a Rogue/);
      expect(validateRequest(asked(word, "brd-nec-rog"), MANIFEST).scenario.backstab, word).toBe(word);
    }
    expect(validateRequest(asked(undefined, "pal-mnk-ber"), MANIFEST).scenario).toEqual(C0.scenario); // (no requirement: any trio)
  });

  it("refuses a word that is not one of the two", () => {
    for (const bad of ["", "ANY", "off", "all", null, true, 1, ["any"], {}]) expect(() => validateRequest(asked(bad), MANIFEST), String(bad)).toThrow(/bad-request/);
  });

  it("is a choice of the best kit alone: the other modes refuse it (a requirement they could not keep is not left out silently)", () => {
    const owned = C0.own?.owned ?? [];
    const equip = { v: 1, kind: "scenario", trio: ROGUE, level: 50, mode: "equip-now", scenario: { ...C0.scenario, backstab: "main" }, owned, budgetMs: 60_000 };
    expect(() => validateRequest(equip, MANIFEST)).toThrow(/bad-request/);
    expect(validateRequest({ ...equip, scenario: C0.scenario }, MANIFEST).mode).toBe("equip-now");
  });
});

// ---- the worker -------------------------------------------------------------------------------------------------------------------

describe("the worker, on the site of the engine tests", () => {
  const withTable = (changes) => {
    const table = JSON.parse(ITEMS_BYTES.toString("utf8"));
    for (const record of table.items) {
      const key = record.key ?? `w${record.id}`;
      if (key in changes) Object.assign(record, changes[key](record));
    }
    return Buffer.from(JSON.stringify(table));
  };
  const awl = "w80923"; // (a one-handed piercer for the main hand, which every class can use: the only piercer of the site's table)
  const rogue = (options = {}) => makeSite({ ...options, bundles: { [ROGUE]: { 50: bundleFor(ROGUE) } } }); // (the site's data for a trio with a Rogue: the fixture's bundle with the trio named so)
  const ask = async (site, backstab, trio = ROGUE) => {
    const h = harness({ solver: highs, site });
    await h.start();
    const request = caseRequest(C0, { trio });
    if (backstab !== undefined) request.scenario = { ...request.scenario, backstab };
    const answer = await h.ask(request);
    return { answer, request, h };
  };
  const place = (kit, name) => SLOT_INSTANCES.map((group, at) => (kit[at] === name ? group : null)).filter(Boolean);

  it("answers the best kit as it always did when it is not asked for a piercer", async () => {
    const { answer } = await ask(rogue());
    expect(answer.last).toMatchObject({ type: "result", mode: "best-kit", status: "optimal", F: C0.F });
    expect(C0.kit[SLOT_INSTANCES.indexOf("PRIMARY")]).not.toMatch(new RegExp(`^${awl}@`)); // (the best kit of the view holds no piercer in its main hand)
  });

  it("answers a kit with the piercer in the main hand for 'main', worth no more than the best kit, and the page's checks accept it", async () => {
    const { answer, request } = await ask(rogue(), "main");
    expect(answer.last).toMatchObject({ type: "result", mode: "best-kit", status: "optimal", proven: true });
    expect(answer.last.kit[SLOT_INSTANCES.indexOf("PRIMARY")]).toBe(`${awl}@4`);
    expect(answer.last.value).toBeLessThanOrEqual(C0.value);
    pageChecks(request, answer.id, answer.messages);
  });

  it("answers a kit with the piercer in a hand or an Any place for 'any'", async () => {
    const { answer } = await ask(rogue(), "any");
    expect(answer.last).toMatchObject({ type: "result", status: "optimal", proven: true });
    const where = place(answer.last.kit, `${awl}@4`);
    expect(where.length).toBeGreaterThan(0);
    expect(where.every((group) => ["PRIMARY", "SECONDARY", "ANY"].includes(group))).toBe(true);
    expect(answer.last.value).toBeLessThanOrEqual(C0.value);
  });

  it("asks no more for 'any' than for 'main'", async () => {
    const main = (await ask(rogue(), "main")).answer.last.value;
    const any = (await ask(rogue(), "any")).answer.last.value;
    expect(any).toBeGreaterThanOrEqual(main - 1e-9);
  });

  it("says so, as a bad request, when no piercer that a Rogue can use is in the pool: the item is not a piercer, or it is for the other classes", async () => {
    for (const change of [{ [awl]: () => ({ weapon: { skill: "1H Slashing", dmg: 15, delay: 22, bonus: null } }) }, { [awl]: () => ({ weapon: { skill: "1H Piercing", dmg: 15, delay: 22, bonus: null }, classes: ["PAL", "WAR"] }) }]) {
      for (const word of ["main", "any"]) {
        const { answer } = await ask(rogue({ items: withTable(change) }), word);
        expect(answer.last, `${word}: ${JSON.stringify(change)}`).toMatchObject({ type: "error", code: "bad-request" });
        expect(answer.last.message).toMatch(/piercing weapon/);
        expect(answer.last.message).toMatch(word === "main" ? /main hand\b(?!, the off hand)/ : /main hand, the off hand or an Any slot/);
      }
    }
  });

  it("refuses the requirement for a trio with no Rogue, before any data is loaded", async () => {
    const { answer } = await ask(makeSite(), "any", "pal-mnk-ber");
    expect(answer.last).toMatchObject({ type: "error", code: "bad-request" });
    expect(answer.last.message).toMatch(/a backstab weapon can only be asked for a trio with a Rogue/);
  });

  it("says so when the weapon setup has no main hand for a piercer (the two-hander setup) and takes 'any' there, through an Any place", async () => {
    const two = REFERENCE.cases.find((c) => c.scenario.setup === "2h");
    expect(two, "a reference case of the two-hander setup").toBeDefined();
    const h = harness({ solver: highs, site: rogue() });
    await h.start();
    const main = await h.ask({ ...caseRequest(two, { trio: ROGUE }), scenario: { ...two.scenario, backstab: "main" } });
    expect(main.last).toMatchObject({ type: "error", code: "bad-request" });
    expect(main.last.message).toMatch(/main hand\b(?!, the off hand)/);
    expect(main.last.message).not.toMatch(/off hand/);
    const any = await h.ask({ ...caseRequest(two, { trio: ROGUE }), scenario: { ...two.scenario, backstab: "any" } });
    expect(any.last).toMatchObject({ type: "result", status: "optimal" });
    expect(place(any.last.kit, `${awl}@${two.tier}`)).toEqual(["ANY"]); // (the two-hander holds the hands, so the piercer stands in an Any place)
  });
});
