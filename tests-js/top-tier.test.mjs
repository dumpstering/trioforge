// The top tier of a world as data. The browser engine's twin stops at +10 and is never taught more, but a world whose items go to +11 (the Kunark release) is asked of the server, and the
// shared modules of the page take the top as data: the `top_tier` of the engine manifest (absent is 10), an option of the two calls of tiers.js, the third argument of protocol.js's
// validateRequest and the `top` of what validateFromWorker is told to expect. The formats that no world owns (the kit link, the dump, the list that is kept) take the ceiling, 11, so that a link
// at +11 opens and every older link reads as it did. Everything here is the default's: none of it moves a world that says nothing, which the rest of the suite holds.

import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { parseManifest } from "../pipeline/trioforge/site/static/engine/manifest.js";
import { TIER_CEILING as PLAIN_CEILING } from "../pipeline/trioforge/site/static/engine/plain.js";
import { KIT_PLACE_NAMES, isItemIdent, validateFromWorker, validateRequest } from "../pipeline/trioforge/site/static/engine/protocol.js";
import { FRAGMENT_WORDS, MAX_TIER, MOTE_TOP, TIER_CEILING, TierError, costToReach, tierForMode, topOf } from "../pipeline/trioforge/site/static/engine/tiers.js";
import { LIMITS as DUMP_LIMITS, parseDumpBytes } from "../pipeline/trioforge/site/static/input/dump.js";
import { MAX_TIER as KIT_MAX_TIER, encodeKit } from "../pipeline/trioforge/site/static/input/kitcode.js";
import { decodeKit } from "../pipeline/trioforge/site/static/input/kitdecode.js";
import { bytes, dump, row } from "./dump-helpers.mjs";

const ROOT = new URL("../", import.meta.url);

// ---- one ceiling -------------------------------------------------------------------------------------------------------------------------

describe("the ceiling and the base", () => {
  it("is 11 in every place that says it, and the rules' own constant says the same", () => {
    expect([PLAIN_CEILING, TIER_CEILING, KIT_MAX_TIER, DUMP_LIMITS.maxTier]).toEqual([11, 11, 11, 11]);
    const rules = readFileSync(new URL("pipeline/trioforge/rules.py", ROOT), "utf8");
    expect(Number(/^TOP_TIER_CEILING\s*=\s*(\d+)/m.exec(rules)?.[1])).toBe(TIER_CEILING);
  });

  it("has the twin at +10, which is what a world that says nothing has, in the manifest and in the protocol", () => {
    expect(MAX_TIER).toBe(10);
    expect(MOTE_TOP).toBe(10);
    expect(parseManifest(MANIFEST()).topTier).toBe(MAX_TIER);
    expect(isItemIdent("w5@10")).toBe(true);
    expect(isItemIdent("w5@11")).toBe(false);
    expect(() => validateRequest(bestKit({ tier: 10 }))).not.toThrow();
    expect(() => validateRequest(bestKit({ tier: 11 }))).toThrow(/bad-request/);
  });

  it("says what +11 needs in words that name the Fragment and the raid, and never a count a week", () => {
    expect(FRAGMENT_WORDS).toBe("+11 needs one Void Fragment of the Beyond for each item (a raid drop).");
    expect(FRAGMENT_WORDS).not.toMatch(/week/i);
  });
});

// ---- the manifest ------------------------------------------------------------------------------------------------------------------------

function MANIFEST(over = {}) {
  return {
    version: 2,
    highs: "1.15.3",
    data_release: "data-2026-10-14",
    rules_version: "2026-10-13",
    client: { path: "/assets/engine/client-AAAAAAAA.js", bytes: 9000, gzip: 3000 },
    worker: { path: "/assets/engine/worker-BBBBBBBB.js", bytes: 120000, gzip: 40000 },
    wasm: { path: "/assets/engine/highs-0123456789ABCDEF.wasm", bytes: 3531385, gzip: 1200000, sha256: "0123456789abcdef" + "f".repeat(48) },
    items: { path: "/assets/engine/data/items-89ABCDEF01234567.json", bytes: 10346, gzip: 3000, sha256: "89abcdef01234567" + "1".repeat(48) },
    trios: { "pal-mnk-ber": [50] },
    ...over,
  };
}

describe("top_tier of the engine manifest", () => {
  it("is 10 when the manifest has none, so that every manifest that was written before the field reads as it did", () => {
    expect(parseManifest(MANIFEST()).topTier).toBe(10);
  });

  it("is a whole number from 10 to 11, and is read as it is", () => {
    expect(parseManifest(MANIFEST({ top_tier: 10 })).topTier).toBe(10);
    expect(parseManifest(MANIFEST({ top_tier: 11 })).topTier).toBe(11);
  });

  it("refuses anything else, as it refuses any other field that is not what the build writes", () => {
    for (const value of [9, 12, 0, -1, 10.5, "11", "10", null, true, [11], { top: 11 }, NaN, Infinity, 2 ** 53]) {
      expect(() => parseManifest(MANIFEST({ top_tier: value })), String(value)).toThrow(/highest tier/);
    }
  });

  it("changes nothing else that the manifest says", () => {
    const plain = parseManifest(MANIFEST());
    const top = parseManifest(MANIFEST({ top_tier: 11 }));
    expect({ ...top, topTier: 10 }).toEqual(plain);
  });
});

// ---- the calls of tiers.js ---------------------------------------------------------------------------------------------------------------

describe("the tier mode and the cost with a top", () => {
  const drop = { tier_rule: "drop" };

  it("takes a fixed tier up to the top of the world, and up to 10 when no top is given", () => {
    expect(tierForMode(drop, "fixed", { N: 10 })).toBe(10);
    expect(() => tierForMode(drop, "fixed", { N: 11 })).toThrow(TierError);
    expect(() => tierForMode(drop, "fixed", { N: 11, top: 10 })).toThrow(/from 0 to 10, not 11/);
    expect(tierForMode(drop, "fixed", { N: 11, top: 11 })).toBe(11);
    expect(() => tierForMode(drop, "fixed", { N: 12, top: 11 })).toThrow(/from 0 to 11, not 12/);
    expect(() => tierForMode(drop, "fixed", { top: 11 })).toThrow(/needs N, the tier \(0 to 11\)/);
    expect(() => tierForMode(drop, "fixed", {})).toThrow(/needs N, the tier \(0 to 10\)/);
  });

  it("changes nothing for the other modes", () => {
    for (const top of [undefined, 10, 11]) {
      expect(tierForMode(drop, "ready4", { top })).toBe(4);
      expect(tierForMode(drop, "arrives", { D: 2, top })).toBe(2);
      expect(tierForMode({ tier_rule: "fixed0" }, "arrives", { D: 2, top })).toBe(0);
    }
  });

  it("works out the cost of the step into +11 as one more tier of experience: 2^11 - 2^10 from +10, 2^11 - 1 from +0", () => {
    expect(costToReach(drop, 10, 11, { top: 11 })).toEqual({ exp: 1024, copies_at_arrival: 64, potentials: 1, fragments: 1 });
    expect(costToReach(drop, 0, 11, { top: 11 })).toEqual({ exp: 2047, copies_at_arrival: 128, potentials: 11, fragments: 1 });
    expect(costToReach(drop, 11, 11, { top: 11 })).toEqual({ exp: 0, copies_at_arrival: 0, potentials: 0 });
    expect(costToReach(drop, 0, 10, { top: 11 })).toEqual(costToReach(drop, 0, 10));
    expect(() => costToReach(drop, 10, 11)).toThrow(TierError);
    expect(() => costToReach(drop, 10, 11, { top: 10 })).toThrow(/to_tier must be a whole number from 0 to 10, not 11/);
    expect(() => costToReach(drop, 11, 10, { top: 11 })).toThrow(/cannot be brought down/);
  });

  it("refuses a top that is not a whole number from 10 to the ceiling, and still refuses an option it does not read", () => {
    for (const top of [9, 12, 0, "11", null, 10.5, NaN, true]) {
      expect(() => tierForMode(drop, "fixed", { N: 4, top }), String(top)).toThrow(TierError);
      expect(() => costToReach(drop, 0, 4, { top }), String(top)).toThrow(TierError);
    }
    expect(() => costToReach(drop, 0, 4, { tops: 11 })).toThrow(/does not read/);
    expect(topOf(undefined)).toBe(10);
    expect(topOf(11)).toBe(11);
    expect(() => topOf(12)).toThrow(/from 10 to 11/);
  });
});

// ---- the protocol ------------------------------------------------------------------------------------------------------------------------

const SCENARIO = { race: "OGR", role: "tank", buffs: "own", evidence: "wiki", setup: "dw" };
const scenarioRequest = (mode, over) => ({ v: 1, kind: "scenario", trio: "pal-mnk-ber", level: 55, mode, scenario: { ...SCENARIO }, budgetMs: 5000, ...over });
const bestKit = (over = {}) => scenarioRequest("best-kit", { tier: 4, ...over });
const farmPath = (over = {}) => scenarioRequest("farm-path", { owned: [], tierMode: { mode: "ready4" }, steps: 3, ...over });
const KIT_AT = (tier) => ["w90003", ...Array(21).fill(null)].map((key) => (key === null ? null : `${key}@${tier}`));
const refused = (fn, text) => expect(fn).toThrow(text === undefined ? /bad-request/ : new RegExp(`bad-request.*${text}`));

describe("a request held to a top", () => {
  it("takes the best kit of a pool at +11 when the world's top is 11, and refuses it at 10", () => {
    expect(validateRequest(bestKit({ tier: 11 }), undefined, 11).tier).toBe(11);
    refused(() => validateRequest(bestKit({ tier: 11 }), undefined, 10), "from 0 to 10");
    refused(() => validateRequest(bestKit({ tier: 11 })), "from 0 to 10");
    refused(() => validateRequest(bestKit({ tier: 12 }), undefined, 11), "from 0 to 11");
    expect(validateRequest(bestKit({ tier: 10 }), undefined, 11).tier).toBe(10);
  });

  it("takes an owned item at +11, a fixed tier mode at +11 and a kit with an item at +11 the same way", () => {
    const owned = farmPath({ owned: [["w90003@11", 1], ["w90004@4", 2]] });
    expect(validateRequest(owned, undefined, 11).owned).toEqual([["w90003@11", 1], ["w90004@4", 2]]);
    refused(() => validateRequest(owned, undefined, 10), "from 0 to 10");
    const fixed = farmPath({ tierMode: { mode: "fixed", N: 11 } });
    expect(validateRequest(fixed, undefined, 11).tierMode).toEqual({ mode: "fixed", N: 11 });
    refused(() => validateRequest(fixed, undefined, 10), "from 0 to 10");
    const slots = scenarioRequest("every-slot", { owned: [], tierMode: { mode: "ready4" }, kit: KIT_AT(11), buffs: [] });
    expect(validateRequest(slots, undefined, 11).kit).toEqual(KIT_AT(11));
    refused(() => validateRequest(slots, undefined, 10));
    // the difficulty of the tier mode `arrives` is the instance's, 0 to 4, whatever the world
    refused(() => validateRequest(farmPath({ tierMode: { mode: "arrives", D: 5 } }), undefined, 11), "from 0 to 4");
  });

  it("is checked against the manifest as before, and a top that is no top is a fault of the caller", () => {
    const manifest = parseManifest(MANIFEST());
    expect(validateRequest(bestKit({ tier: 11, level: 50 }), manifest, 11).level).toBe(50);
    refused(() => validateRequest(bestKit({ tier: 11, level: 51 }), manifest, 11), "does not list this level");
    for (const top of [9, 12, "11", null, 10.5]) expect(() => validateRequest(bestKit(), undefined, top), String(top)).toThrow(RangeError);
  });

  it("takes a tier in an item column of a model up to the top, and 10 when none is given", () => {
    const model = { v: 1, kind: "model", model: modelWith(11), budgetMs: 1000 };
    expect(validateRequest(model, undefined, 11).model.item_cols).toEqual([[0, "HEAD", "w1", 11]]);
    refused(() => validateRequest(model), "from 0 to 10");
    refused(() => validateRequest({ ...model, model: modelWith(12) }, undefined, 11), "from 0 to 11");
  });
});

/** The smallest model that the reader takes: one column, no row, the item column at `tier`. */
function modelWith(tier) {
  return {
    version: 1,
    sense: "max",
    const: 0,
    col_names: ["x"],
    col_lb: [0],
    col_ub: [1],
    integrality: [1],
    c: [1],
    row_names: [],
    row_lb: [],
    row_ub: [],
    A: { start: [0], index: [], value: [] },
    item_cols: [[0, "HEAD", "w1", tier]],
    buff_cols: [],
    info: {},
  };
}

const bestKitReply = (over = {}) => ({
  v: 1,
  type: "result",
  id: 7,
  kind: "scenario",
  mode: "best-kit",
  status: "optimal",
  proven: true,
  label: null,
  F: "5/1",
  value: 5,
  kit: KIT_AT(11),
  buffs: [],
  hasteAssumed: 44,
  elapsedMs: 12.5,
  ...over,
});
const expecting = (over = {}) => ({ id: 7, kind: "scenario", mode: "best-kit", ...over });

describe("a reply held to a top", () => {
  it("takes the kit of a best kit at +11 when the world's top is 11, and only then", () => {
    expect(validateFromWorker(bestKitReply(), expecting({ top: 11, tier: 11 })).kit).toEqual(KIT_AT(11));
    expect(validateFromWorker(bestKitReply({ kit: KIT_AT(10) }), expecting({ top: 11 })).kit).toEqual(KIT_AT(10));
    expect(() => validateFromWorker(bestKitReply(), expecting())).toThrow(/protocol/);
    expect(() => validateFromWorker(bestKitReply(), expecting({ top: 10 }))).toThrow(/protocol/);
    expect(() => validateFromWorker(bestKitReply({ kit: KIT_AT(12) }), expecting({ top: 11 }))).toThrow(/protocol/);
  });

  it("holds the tier of the kit to the tier of the request as it did", () => {
    expect(() => validateFromWorker(bestKitReply({ kit: KIT_AT(10) }), expecting({ top: 11, tier: 11 }))).toThrow(/another tier than the request's/);
  });

  const step = (over = {}) => ({
    v: 1,
    type: "step",
    id: 7,
    index: 1,
    found: true,
    ident: "w90003@11",
    kind: "new",
    sourceTier: null,
    cost: { exp: 2047, copiesAtArrival: 128, potentials: 11 },
    F: "6/1",
    value: 6,
    gain: "1/1",
    gainValue: 1,
    kit: KIT_AT(11),
    buffs: [],
    hasteAssumed: 44,
    status: "optimal",
    proven: true,
    label: null,
    ...over,
  });
  const onPath = (over = {}) => ({ id: 7, kind: "scenario", mode: "farm-path", owned: [], tierMode: { mode: "fixed", N: 11 }, steps: 3, ...over });

  it("takes a step that acquires an item at +11 with the cost of reaching it, and only in a world of 11", () => {
    expect(validateFromWorker(step(), onPath({ top: 11 })).cost).toEqual({ exp: 2047, copiesAtArrival: 128, potentials: 11 });
    expect(() => validateFromWorker(step(), onPath())).toThrow(/protocol/);
    expect(() => validateFromWorker(step(), onPath({ top: 10 }))).toThrow(/protocol/);
  });

  it("holds the cost to the experience of the tier: 2^11 - 2^from, never more than 2^11 - 1", () => {
    const from10 = step({ kind: "upgrade", sourceTier: 10, cost: { exp: 1024, copiesAtArrival: 64, potentials: 1 }, kit: KIT_AT(11) });
    expect(validateFromWorker(from10, onPath({ top: 11, owned: [["w90003@10", 1]] })).sourceTier).toBe(10);
    expect(() => validateFromWorker(step({ cost: { exp: 2048, copiesAtArrival: 128, potentials: 11 } }), onPath({ top: 11 }))).toThrow(/protocol/);
    expect(() => validateFromWorker(step({ cost: { exp: 2046, copiesAtArrival: 128, potentials: 11 } }), onPath({ top: 11 }))).toThrow(/experience of a cost/);
  });

  it("takes a swap of Every slot at +11 in a world of 11, and the item worn there", () => {
    const rows = KIT_PLACE_NAMES.map((place, index) => ({ place, index, current: index === 0 ? "w90004@11" : null, swaps: index === 0 ? [{ ident: "w90003@11", delta: "5/1", deltaValue: 5 }] : [] }));
    const result = { v: 1, type: "result", id: 7, kind: "scenario", mode: "every-slot", rows, elapsedMs: 4 };
    expect(validateFromWorker(result, { id: 7, kind: "scenario", mode: "every-slot", limit: 3, top: 11 }).rows[0].swaps[0].ident).toBe("w90003@11");
    expect(() => validateFromWorker(result, { id: 7, kind: "scenario", mode: "every-slot", limit: 3 })).toThrow(/protocol/);
  });
});

// ---- the formats that no world owns --------------------------------------------------------------------------------------------------------

describe("the kit link at +11", () => {
  const items = new Map([112, 72507, 2147483647].map((id) => [`w${id}`, { name: `Test item ${id}`, id }]));
  const OLD = "AdgDCTIDAHAEAru2BAAV_____wcK"; // slots [0, 112, 4], [2, 72507, 0], [21, 2147483647, 10]: written before the ceiling moved

  it("opens: a kit with an item at +11 is written, read back as it was, and the tier is still one byte", () => {
    const kit = { v: 1, trio: "pal-mnk-ber", race: "OGR", level: 55, slots: [[0, 112, 11], [2, 72507, 0], [21, 2147483647, 10]] };
    const link = encodeKit(kit);
    const read = decodeKit(link, items);
    expect(read.errors).toEqual([]);
    expect(read.kit.slots.map((slot) => [slot.slotIndex, slot.pageId, slot.tier])).toEqual(kit.slots);
    expect(link.length).toBe(encodeKit({ ...kit, slots: [[0, 112, 10], [2, 72507, 0], [21, 2147483647, 10]] }).length);
    const raw = Buffer.from(link, "base64url");
    expect(raw[raw.length - 1]).toBe(10); // the last slot is still at +10, and 11 is the byte 0x0b
    expect(Buffer.from(encodeKit({ ...kit, slots: [[0, 112, 11]] }), "base64url").at(-1)).toBe(11);
  });

  it("reads every older link as it did, and writes the same text for the same kit", () => {
    const read = decodeKit(OLD, items);
    expect(read.errors).toEqual([]);
    expect(read.kit.slots.map((slot) => [slot.slotIndex, slot.pageId, slot.tier])).toEqual([[0, 112, 4], [2, 72507, 0], [21, 2147483647, 10]]);
    expect(encodeKit({ v: 1, trio: "pal-mnk-ber", race: "OGR", level: 50, slots: [[0, 112, 4], [2, 72507, 0], [21, 2147483647, 10]] })).toBe(OLD);
  });

  it("survives for every tier from 0 to 11 in every place, and a tier of 12 is no kit", () => {
    for (let slotIndex = 0; slotIndex <= 21; slotIndex += 1) {
      for (let tier = 0; tier <= 11; tier += 1) {
        const link = encodeKit({ v: 1, trio: "pal-mnk-ber", race: "OGR", level: 50, slots: [[slotIndex, 1, tier]] });
        expect(decodeKit(link, new Map([["w1", {}]])).kit.slots[0].tier, `${slotIndex} +${tier}`).toBe(tier);
      }
    }
    expect(() => encodeKit({ v: 1, trio: "pal-mnk-ber", race: "OGR", level: 50, slots: [[0, 1, 12]] })).toThrow(/tier out of range \(0\.\.11\)/);
    const twelve = Buffer.from(encodeKit({ v: 1, trio: "pal-mnk-ber", race: "OGR", level: 50, slots: [[0, 1, 11]] }), "base64url");
    twelve[twelve.length - 1] = 12;
    expect(decodeKit(twelve.toString("base64url"), new Map([["w1", {}]])).errors).toEqual(["tier out of range (0..11)"]);
  });
});

describe("a dump with an item at +11", () => {
  const read = (name) => parseDumpBytes(bytes(dump([row("Head", name, 4301)])));
  const warnsOf = (name) => read(name).warnings.filter((w) => w.startsWith("Line 2")); // (the file is one row: the warnings about the rest of the file are not about the item)

  it("reads +11 as +11, with no warning, and an item at +12 or more as +11, with the warning that says so", () => {
    expect(read("Plain Hood +11").rows[0]).toMatchObject({ name: "Plain Hood", tier: 11 });
    expect(warnsOf("Plain Hood +11")).toEqual([]);
    expect(read("Plain Hood +10").rows[0].tier).toBe(10);
    expect(read("Plain Hood +12").rows[0].tier).toBe(11);
    expect(warnsOf("Plain Hood +12")).toEqual(["Line 2: tier +12 is above +11, so it is read as +11."]);
  });

  it("puts the item at +11 in the worn and owned lists", () => {
    const parsed = read("Plain Hood +11");
    expect(parsed.worn.get("HEAD")).toMatchObject({ tier: 11 });
    expect(parsed.owned.get(4301)).toMatchObject([{ tier: 11 }]);
  });
});
