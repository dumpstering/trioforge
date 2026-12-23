import { describe, expect, it } from "vitest";
import { SLOT_INSTANCES, arrowAtTier, evaluate } from "../pipeline/trioforge/site/static/engine/evaluate.js";
import { damageIndex, readItem } from "../pipeline/trioforge/site/static/engine/model.js";
import { assembleProfile, readBundle } from "../pipeline/trioforge/site/static/engine/profile.js";
import { arrowTiersAt, viewPool } from "../pipeline/trioforge/site/static/engine/bestkit.js";
import { SAMPLE } from "./engine-fixtures.mjs";
import { gear, profileWith, q } from "./engine-hand.mjs";

// The assumed arrow has the tier of the bow that shoots it (the rule `archery.arrow`, `tier` "bow"): in the browser's engine as in pipeline/tests/test_arrow_tier.py. The arrow at the tier n is
// `dmg + dmg * n * pct // 100` (no Amplification term at the top tier: an arrow has no delay), so the Shardwing Arrow (12) is 12, 13, 14, 15, 16, 18, 19, 20, 21, 22, 24 and 25 for +0 to +11, and an arrow
// of 11 is 22 at +10 and 23 at +11. A profile carries the table as `arrow_tiers` and the scorers take the entry of the bow's own tier; a profile with no table counts the one `arrow_dmg` at every tier, as it did.
// Every number here is worked out by hand from that formula. Every item is invented but for its numbers.

const SHARDWING = [12, 13, 14, 15, 16, 18, 19, 20, 21, 22, 24, 25];
const FIVE_PERCENT = [12, 12, 13, 13, 14, 15, 15, 16, 16, 17, 18, 18];
const CUT = q(3, 20);
const CUT_NUMBER = 0.15;
const RANGE = SLOT_INSTANCES.indexOf("RANGE");
const bowOf = (dmg, delay) => ({ skill: "Archery", dmg, delay, bonus: null, two_handed: false });
const bow = (key, dmg, delay, tier = 0) => gear(key, ["RANGE"], { classes: ["RNG"], weapon: bowOf(dmg, delay), tier });
const read = (item) => readItem(item, 0);
const raw = () => structuredClone(SAMPLE.read("profiles/pal-mnk-ber-l50.bundle.json"));
const withArrow = (dmg, tier = "bow") => {
  const made = raw();
  made.weapon_rules.arrow = { item: "w34712", name: "Shardwing Arrow", dmg: `${dmg}/1`, tier };
  return made;
};
const tableOf = (entries) => entries.map((value) => q(value));

describe("the arrow of a tier", () => {
  it("is the table's entry for the tier, the last one for a tier past it, and the one number where there is no table", () => {
    const table = tableOf(SHARDWING);
    SHARDWING.forEach((damage, tier) => expect(arrowAtTier(q(12), table, tier).equals(q(damage))).toBe(true));
    expect(arrowAtTier(q(12), table, 30).equals(q(25))).toBe(true);
    expect(arrowAtTier(q(12), [], 7).equals(q(12))).toBe(true);
  });

  it("is made from the rule: twelve numbers, 22 and 23 for an arrow of 11, 18 at +11 at five percent, and the same number at every tier for an untiered arrow", () => {
    expect(arrowTiersAt(withArrow(12), 12, 10)).toEqual(SHARDWING);
    expect(arrowTiersAt(withArrow(12), 12, 5)).toEqual(FIVE_PERCENT);
    expect(arrowTiersAt(withArrow(11), 12, 10)).toEqual([11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 22, 23]); // (11 + 11 * n * 10 // 100)
    expect(arrowTiersAt(withArrow(12, "untiered"), 12, 10)).toEqual([]); // (no table: the profile's one number counts)
    expect(arrowTiersAt(raw(), 12, 10)).toEqual([]); // (a bundle of the frozen world has no arrow)
  });
});

describe("the shot of a bow", () => {
  // (the browser's engine reads items up to +10: an item at +11 is a Python case; here the arrow of +11 is a table of the one entry, which every tier takes)
  const shot = (damage, delay, tier, haste = 0, swing = q(1), table = tableOf(SHARDWING)) => damageIndex(read(bow("it-bow", damage, delay, tier)), "RANGE", "ranged", haste, q(1), q(1), swing, 50, q(12), CUT, table);

  it.each(SHARDWING.slice(0, 11).map((damage, tier) => [tier, damage]))("counts the arrow of the bow's tier: +%i is %i", (tier, arrow) => {
    expect(shot(40, 60, tier).equals(q((40 + arrow) * 20, 60 * 17))).toBe(true);
  });

  it("counts the one arrow at every tier when the profile has no table (the shot as it was)", () => {
    const item = read(bow("it-bow", 40, 60, 10));
    expect(damageIndex(item, "RANGE", "ranged", 0, q(1), q(1), q(1), 50, q(12), CUT).equals(q(52 * 20, 60 * 17))).toBe(true);
    expect(damageIndex(item, "RANGE", "ranged", 0, q(1), q(1), q(1), 50, q(12), CUT, []).equals(q(52 * 20, 60 * 17))).toBe(true);
  });

  it("is the table of the ruling for the three bows at +11 with the arrow of +11 (the stance, the haste and the floor of 7 tenths)", () => {
    const STANCE = q(21, 10);
    const rows = [
      [30, 22, 0, q(1), q(50, 17)], [103, 60, 0, q(1), q(128, 51)], [117, 70, 0, q(1), q(284, 119)],
      [30, 22, 57, q(1), q(157, 34)], [103, 60, 57, q(1), q(5024, 1275)], [117, 70, 57, q(1), q(11147, 2975)],
      [30, 22, 57, STANCE, q(55, 7)], [103, 60, 57, STANCE, q(17584, 2125)], [117, 70, 57, STANCE, q(33441, 4250)],
      [30, 22, 85, STANCE, q(55, 7)], [103, 60, 85, STANCE, q(4144, 425)], [117, 70, 85, STANCE, q(7881, 850)],
    ]; // fmt: skip
    for (const [damage, delay, haste, swing, expected] of rows) expect(shot(damage, delay, 0, haste, swing, [q(25)]).equals(expected), `${damage}/${delay} at ${haste}`).toBe(true);
  });
});

describe("the evaluator", () => {
  const bundle = readBundle(SAMPLE.read("profiles/pal-mnk-ber-l50.bundle.json"));
  const profile = assembleProfile(bundle, { race: "OGR", role: "tank", buffs: "own" });
  const monkBins = bundle.monk_bins;
  const weapon = (item, changes = {}) => {
    const placed = new Array(SLOT_INSTANCES.length).fill(null);
    placed[RANGE] = item;
    return evaluate({ ...profile, arrow_dmg: 12, arrow_tiers: SHARDWING, quiver_cut: CUT_NUMBER, ...changes }, placed, null, { setup: "ranged", hasteAssumed: 0, monkBins }).breakdown.parts.WEAPON;
  };

  it("scores the arrow of the bow's tier, whatever the other items are at (a bow at +6 has 19, at +7 has 20)", () => {
    const base = weapon(bow("it-bow", 30, 22, 0), { arrow_dmg: 12, arrow_tiers: [12] }); // (a table of one entry is the one number)
    const per = base.div(q(42 * 20, 22 * 17)); // the weight of the build
    expect(weapon(bow("it-bow", 30, 22, 6)).equals(per.mul(q(49 * 20, 22 * 17)))).toBe(true);
    expect(weapon(bow("it-bow", 30, 22, 7)).equals(per.mul(q(50 * 20, 22 * 17)))).toBe(true);
    expect(weapon(bow("it-bow", 30, 22, 30)).equals(per.mul(q(55 * 20, 22 * 17)))).toBe(true); // (past the table: the last entry)
  });

  it("scores a profile with no table as it did (the one arrow at every tier), and refuses a table that is not a list of numbers from zero", () => {
    expect(weapon(bow("it-bow", 30, 22, 11), { arrow_tiers: undefined }).equals(weapon(bow("it-bow", 30, 22, 0), { arrow_tiers: undefined }))).toBe(true);
    for (const bad of ["12", [12, -1], [12, "13"], [12, null]]) expect(() => weapon(bow("it-bow", 30, 22, 3), { arrow_tiers: bad }), JSON.stringify(bad)).toThrow(/arrow_tiers/);
  });
});

describe("the bundle", () => {
  it("reads the table with the arrow, and assembles it after the arrow's damage and before the quiver's cut", () => {
    const made = raw();
    Object.assign(made.profile_common, { arrow_dmg: 12, arrow_tiers: SHARDWING, quiver_cut: CUT_NUMBER });
    const assembled = assembleProfile(readBundle(made), { race: "OGR", role: "tank", buffs: "own" });
    expect(assembled.arrow_tiers).toEqual(SHARDWING);
    expect(Object.keys(assembled).slice(-3)).toEqual(["arrow_dmg", "arrow_tiers", "quiver_cut"]);
  });

  it("refuses a table that is not a list of numbers from zero", () => {
    for (const bad of [[12, -1], "12", [12, null]]) {
      const made = raw();
      Object.assign(made.profile_common, { arrow_dmg: 12, arrow_tiers: bad });
      expect(() => readBundle(made), JSON.stringify(bad)).toThrow(/arrow_tiers/);
    }
  });
});

describe("the view of a weapon rate", () => {
  it("takes the arrow's damage at the rate too: Shardwing Arrow at +11 is 18 at five percent and 25 at ten", () => {
    const made = withArrow(12);
    Object.assign(made.profile_common, { arrow_dmg: 12, arrow_tiers: SHARDWING, quiver_cut: CUT_NUMBER });
    const bundle = readBundle(made);
    const evidence = bundle.evidence_levels[0];
    const setup = assembleProfile(bundle, { race: "OGR", role: "tank", buffs: "own", evidence }).setups[0];
    const scenario = { race: "OGR", role: "tank", buffs: "own", evidence, deity: null, setup };
    const at = (weaponTierRate) => viewPool({ records: [], bundle: made, scenario, tier: 0, weaponTierRate }).profile.arrow_tiers;
    expect(at(undefined)).toEqual(SHARDWING);
    expect(at(10)).toEqual(SHARDWING);
    expect(at(5)).toEqual(FIVE_PERCENT);
    const plain = raw(); // (a bundle with no arrow: no table, at any rate)
    expect(viewPool({ records: [], bundle: plain, scenario, tier: 0, weaponTierRate: 5 }).profile.arrow_tiers).toBeUndefined();
  });
});
