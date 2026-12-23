import { describe, expect, it } from "vitest";
import { ItemError, atTier, readItemTable } from "../pipeline/trioforge/site/static/engine/items.js";
import { BundleError, readBundle } from "../pipeline/trioforge/site/static/engine/profile.js";
import { SAMPLE } from "./engine-fixtures.mjs";

// Negative stats that grow with the tier (the rule tier.negatives_grow), on the items the table marks (`negatives` is "grow"): the port of `at_tier`
// makes `base - max(n, floor(|base| * n / 10))` of a negative stat or resist of such an item, under a bundle whose `tier_rules` hold the rule. The numbers
// are written out by hand, from the rule and from the readings of the game (the Rod of Annihilation, and the wiki's own example: -25 is -37 at +5 where an
// unmarked -25 is -13). The port has no Amplification and its top tier is +10, so no +11 number is made here.

const BUNDLE = "profiles/pal-mnk-ber-l50.bundle.json";
const TEXT = "on a marked item: away from zero by max(n, floor(|base|*n/10))";
const clone = (value) => JSON.parse(JSON.stringify(value));

/** The rules of the sample, as the world of +11 writes them: with the rule that makes the marked items' negatives grow. */
function rulesWith(change = () => {}) {
  const raw = clone(SAMPLE.read(BUNDLE));
  raw.tier_rules.negatives_grow = TEXT;
  change(raw);
  return raw;
}
const GROW = rulesWith();
const SHRINK = clone(SAMPLE.read(BUNDLE)); // (the world of level 50: no such rule)

function record(changes = {}) {
  return { id: 9301, name: "Rod of Invented Costs", slots: ["PRIMARY"], weight10: 10, tier_rule: "drop", negatives: "grow", ...changes };
}
const unmarked = (changes = {}) => {
  const raw = record(changes);
  delete raw.negatives;
  return raw;
};

describe("a marked item under rules that hold tier.negatives_grow", () => {
  it("reads the Rod of Annihilation at +0, +4, +5 and +10 as the game does", () => {
    const rod = record({ stats: { INT: -200, MANA: -500 }, sv: { MAGIC: 10 }, weapon: { skill: "1H Blunt", dmg: 60, delay: 40, bonus: null } });
    for (const [tier, int, mana, magic, damage] of [[0, -200, -500, 10, 60], [4, -280, -700, 14, 84], [5, -300, -750, 15, 90], [10, -400, -1000, 20, 120]]) {
      const item = atTier(rod, tier, GROW);
      expect(item.stats, `+${tier}`).toEqual({ INT: int, MANA: mana });
      expect(item.sv, `+${tier}`).toEqual({ MAGIC: magic });
      expect(item.weapon.dmg, `+${tier}`).toBe(damage);
    }
  });

  it("reads the Bracer of the Feeble: the negatives grow and the positives are the stat rule", () => {
    const feeble = record({
      slots: ["WRIST"],
      stats: { AC: 11, STR: -15, AGI: -15, DEX: -15, WIS: 12, INT: 12, CHA: 12, HP: -45, MANA: 85 },
      sv: { FIRE: 10, COLD: -10 },
    });
    for (const [tier, neg, hp, cold, ac, pos, mana, fire] of [[4, -21, -63, -14, 15, 16, 119, 14], [5, -22, -67, -15, 16, 18, 127, 15], [10, -30, -90, -20, 22, 24, 170, 20]]) {
      const item = atTier(feeble, tier, GROW);
      expect(item.stats, `+${tier}`).toEqual({ AC: ac, STR: neg, AGI: neg, DEX: neg, WIS: pos, INT: pos, CHA: pos, HP: hp, MANA: mana });
      expect(item.sv, `+${tier}`).toEqual({ FIRE: fire, COLD: cold });
    }
  });

  it("reads the wiki's own example: -25 is -37 at +5, and -13 on an item that is not marked", () => {
    expect(atTier(record({ stats: { STR: -25 } }), 5, GROW).stats).toEqual({ STR: -37 });
    expect(atTier(unmarked({ stats: { STR: -25 } }), 5, GROW).stats).toEqual({ STR: -13 });
  });

  it("moves a small negative a point a tier, and never keeps a stat of zero from the shrinking path", () => {
    for (let tier = 0; tier <= 10; tier += 1) expect(atTier(record({ stats: { STR: -1 } }), tier, GROW).stats).toEqual({ STR: -1 - tier });
    expect(atTier(record({ stats: { STR: -1 } }), 3, GROW).stats).toEqual({ STR: -4 });
    expect(atTier(unmarked({ stats: { STR: -1 } }), 3, GROW).stats).toEqual({});
  });

  it("leaves attack, negative regeneration, negative haste and a negative corruption resist as they are for any item", () => {
    const item = atTier(record({ stats: { ATK: -20, HPREG: -3, MANAREG: 2, HASTE: -5 }, sv: { CORRUPTION: -10, FIRE: -10 } }), 4, GROW);
    expect(item.stats).toEqual({ ATK: -20, MANAREG: 6, HPREG: -3 });
    expect(item.haste).toBe(-5);
    expect(item.sv).toEqual({ FIRE: -14, CORRUPTION: -6 });
  });

  it("gives a marked item that cannot be upgraded its +0 numbers at every tier", () => {
    const item = atTier(record({ stats: { INT: -200, STR: 20 }, tier_rule: "never" }), 10, GROW);
    expect(item.stats).toEqual({ STR: 20, INT: -200 });
    expect(item.no_upgrade).toBe(true);
  });

  it("does not change the numbers of an item that is not marked", () => {
    const plain = unmarked({ stats: { INT: -200, STR: 20, AC: -10 }, sv: { FIRE: -10 } });
    for (const tier of [0, 4, 10]) expect(atTier(plain, tier, GROW)).toEqual(atTier(plain, tier, SHRINK));
  });
});

describe("rules without tier.negatives_grow, and a marker the rules cannot take", () => {
  it("refuses a marked item under rules that have no such rule", () => {
    expect(() => atTier(record({ stats: { STR: -25 } }), 5, SHRINK)).toThrow(ItemError);
    expect(() => atTier(record({ stats: { STR: -25 } }), 5, SHRINK)).toThrow(/negatives_grow/);
  });

  it("refuses a rule that says another text, as it does the other rule texts", () => {
    const other = rulesWith((raw) => (raw.tier_rules.negatives_grow = "away from zero by n"));
    expect(() => atTier(unmarked({ stats: { STR: -25 } }), 5, other)).toThrow(BundleError);
    expect(() => readBundle(other) && atTier(unmarked({ stats: { STR: -25 } }), 5, other)).toThrow(/negatives_grow/);
  });

  it("refuses a marker that is not grow", () => {
    expect(() => atTier(record({ negatives: "shrink", stats: { STR: -25 } }), 5, GROW)).toThrow(/negatives/);
  });
});

describe("the item table", () => {
  const table = (items) => ({
    version: 1,
    data_release: "data-2026-12-19",
    rules_version: "2026-12-19",
    count: items.length,
    defaults: SAMPLE.read("items/table.json").defaults,
    items,
  });
  const row = (changes = {}) => ({ id: 9301, name: "Rod of Invented Costs", slots: ["PRIMARY"], weight10: 10, tier_rule: "drop", evidence: { level: "wiki" }, ...changes });

  it("reads a record that is marked, and keeps its marker for atTier", () => {
    const read = readItemTable(table([row({ negatives: "grow", stats: { INT: -200 } })]));
    expect(read.records.get("w9301").negatives).toBe("grow");
    expect(atTier(read.records.get("w9301"), 10, GROW).stats).toEqual({ INT: -400 });
  });

  it("refuses a marker that is not grow", () => {
    expect(() => readItemTable(table([row({ negatives: "shrink" })]))).toThrow(/negatives/);
    expect(() => readItemTable(table([row({ negatives: true })]))).toThrow(/negatives/);
  });
});
