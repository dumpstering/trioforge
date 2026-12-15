import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { atTier } from "../pipeline/trioforge/site/static/engine/items.js";
import { readBundle } from "../pipeline/trioforge/site/static/engine/profile.js";
import { MAX_DIFFICULTY, TIER_RULES, TierError, arrivalTier, costToReach, tierForMode } from "../pipeline/trioforge/site/static/engine/tiers.js";
import { NO_UPGRADE_ARRIVAL } from "../pipeline/trioforge/site/static/format.js";
import { SAMPLE } from "./engine-fixtures.mjs";

// The tier rule `never`: an item that cannot be upgraded stays at +0 in a kit of any tier. The port of tiers.py and items.py reads it as Python does
// (pipeline/tests/test_never_upgrade.py); the committed samples are of the world before the rule, so these tests make their items.

const RULES = readBundle(SAMPLE.read("profiles/pal-mnk-ber-l50.bundle.json"));
const trinket = (rule = "never", changes = {}) => ({
  id: 9201,
  name: "Trinket of Invented Tests",
  slots: ["RANGE"],
  weight10: 20,
  stats: { AC: 75, STR: 20, HP: 100, HASTE: 20, HPREG: 2, ATK: 30 },
  sv: { FIRE: 15 },
  tier_rule: rule,
  ...changes,
});

describe("the tier of an item that cannot be upgraded", () => {
  it("is a tier rule, the fourth", () => {
    expect([...TIER_RULES]).toEqual(["drop", "fixed0", "spell", "never"]);
  });

  it("arrives at +0 and every mode scores it there", () => {
    for (let D = 0; D <= MAX_DIFFICULTY; D += 1) {
      expect(arrivalTier("never", D)).toBe(0);
      expect(tierForMode("never", "arrives", { D })).toBe(0);
      expect(tierForMode(trinket(), "ready4", { D })).toBe(0);
      for (let N = 0; N <= 10; N += 1) expect(tierForMode({ tier_rule: "never" }, "fixed", { D, N })).toBe(0);
    }
  });

  it("still checks what a mode needs", () => {
    expect(() => tierForMode("never", "fixed")).toThrow(TierError);
    expect(() => tierForMode("never", "fixed", { N: 11 })).toThrow(TierError);
    expect(() => tierForMode("never", "arrives", { D: 5 })).toThrow(TierError);
  });

  it("costs nothing to leave where it is and cannot be brought up", () => {
    expect(costToReach("never", 0, 0)).toEqual({ exp: 0, copies_at_arrival: 0, potentials: 0 });
    expect(() => costToReach("never", 0, 1)).toThrow(/cannot be upgraded/);
    expect(() => costToReach(trinket(), 4, 10)).toThrow(TierError);
    expect(() => costToReach("never", 4, 2)).toThrow(TierError);
    expect(costToReach("drop", 0, 4)).toEqual({ exp: 15, copies_at_arrival: 1, potentials: 4 }); // (the others are as they were)
  });
});

describe("the item in a kit of any tier", () => {
  it("has its +0 numbers, and says the tier of the kit", () => {
    const plain = atTier(trinket(), 0, RULES);
    expect(plain.stats).toEqual({ AC: 75, STR: 20, HP: 100, ATK: 30, HPREG: 2 });
    for (let n = 1; n <= 10; n += 1) {
      const vec = atTier(trinket(), n, RULES);
      expect({ ...vec, tier: 0 }).toEqual(plain);
      expect(vec.tier).toBe(n);
    }
    expect(plain.haste).toBe(20);
    expect(plain.weight10).toBe(20);
  });

  it("keeps the damage of a weapon at +0", () => {
    const sword = trinket("never", { slots: ["PRIMARY"], weapon: { skill: "1H Slashing", dmg: 22, delay: 30, bonus: null } });
    expect(atTier(sword, 10, RULES).weapon.dmg).toBe(22);
    expect(atTier({ ...sword, tier_rule: "drop" }, 10, RULES).weapon.dmg).toBe(44);
  });

  it("is scaled as ever when the rule is another", () => {
    for (const rule of ["drop", "fixed0", "spell"]) expect(atTier(trinket(rule), 4, RULES).stats.AC).toBe(75 + 30);
  });
});

describe("the words of a row of an item that cannot be upgraded", () => {
  it("are the words the generator writes into the baked page (view.py), so that a page that is painted again does not change what a reader sees", () => {
    const text = readFileSync(new URL("../pipeline/trioforge/site/view.py", import.meta.url), "utf8");
    expect(text).toContain(`NO_UPGRADE_ARRIVAL = "${NO_UPGRADE_ARRIVAL}"`);
    expect(NO_UPGRADE_ARRIVAL).not.toMatch(/\+|Arrives/);
  });
});
