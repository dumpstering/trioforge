import loadHighs from "highs";
import { beforeAll, describe, expect, it } from "vitest";
import { SLOT_INSTANCES, evaluate, evaluateTruthful } from "../pipeline/trioforge/site/static/engine/evaluate.js";
import { damageIndex, readItem } from "../pipeline/trioforge/site/static/engine/model.js";
import { prune } from "../pipeline/trioforge/site/static/engine/prune.js";
import { assembleProfile, readBundle } from "../pipeline/trioforge/site/static/engine/profile.js";
import { closeSession, createSession, solveScenario } from "../pipeline/trioforge/site/static/engine/solve.js";
import { SAMPLE } from "./engine-fixtures.mjs";
import { gear, oneHand, profileWith, q } from "./engine-hand.mjs";

// The arrow and the quiver of a bow shot in the browser's engine, held to what pipeline/tests/test_archery.py holds Python to: a bow in the range place of the bow setup scores
// (its damage at its tier + the damage of the assumed arrow) / delay x (1 + haste / 100) x 1 / (1 - the quiver's cut of the delay) x the bow factor, and nothing else changes: not a thrown
// weapon, not a hand, not another setup, and a profile that says nothing of them (a bundle of the frozen level-50 world) scores a bow as it always did. The numbers are the pins of the
// Python tests: the Windstriker (45 damage in 60 delay) and the Wind Saber (13 in 22) at +0, +10 and +11, with an arrow of 12 and a quiver that cuts 15 percent of the delay (3/20, so the shot is worth 20/17 times as much).
// Every item here is invented but for the numbers.

const RANGE = SLOT_INSTANCES.indexOf("RANGE");
const bowOf = (dmg, delay, skill = "Archery") => ({ skill, dmg, delay, bonus: null, two_handed: false });
const bow = (key, dmg, delay, more = {}) => gear(key, ["RANGE"], { classes: ["RNG"], weapon: bowOf(dmg, delay, more.skill), ...more });
const read = (item) => readItem(item, 0);
const ARROW = q(12);
const CUT = q(3, 20);
const CUT_NUMBER = 0.15; // (the profile carries the cut as the decimal it is)

describe("the shot of a bow", () => {
  const pins = [
    ["Windstriker +0", 45, 60], ["Windstriker +10", 90, 60], ["Windstriker +11", 103, 60],
    ["Wind Saber +0", 13, 22], ["Wind Saber +10", 26, 22], ["Wind Saber +11", 30, 22],
  ]; // fmt: skip
  it.each(pins)("%s counts the arrow and the quiver", (_, damage, delay) => {
    const item = read(bow("it-bow", damage, delay));
    expect(damageIndex(item, "RANGE", "ranged", 0, q(1), q(1), q(1), 50, ARROW, CUT).equals(q((damage + 12) * 20, delay * 17))).toBe(true);
    expect(damageIndex(item, "RANGE", "ranged", 0, q(1)).equals(q(damage, delay))).toBe(true); // (a call that gives neither: the shot as it was)
  });

  it("is the pins of Python's tests", () => {
    const index = (damage, delay) => damageIndex(read(bow("it-bow", damage, delay)), "RANGE", "ranged", 0, q(1), q(1), q(1), 50, ARROW, CUT);
    expect(index(45, 60).equals(q(19, 17))).toBe(true); // (45 + 12) / 60 x 20 / 17
    expect(index(90, 60).equals(q(2))).toBe(true);
    expect(index(103, 60).equals(q(115, 51))).toBe(true);
    expect(index(26, 22).equals(q(380, 187))).toBe(true);
    expect(index(30, 22).equals(q(420, 187))).toBe(true);
  });

  it("takes the stance before the quiver's cut and is never under seven tenths of a second (the pins of Python's tests)", () => {
    const STANCE = q(21, 10);
    const shot = (damage, delay, haste, swing) => damageIndex(read(bow("it-bow", damage, delay)), "RANGE", "ranged", haste, q(1), q(1), swing, 50, ARROW, CUT);
    expect(shot(60, 60, 0, q(1)).equals(q(24, 17))).toBe(true); // 72 / (60 x 17/20): the timer is 51 tenths, no floor
    expect(shot(60, 60, 0, STANCE).equals(q(252, 85))).toBe(true); // the stance divides the timer before the cut: 24.3 tenths, above the floor
    expect(shot(30, 15, 25, q(1)).equals(q(70, 17))).toBe(true); // a quick bow at haste 25: 10.2 tenths
    expect(shot(30, 15, 25, STANCE).equals(q(6))).toBe(true); // the same bow in the stance: 4.86 tenths, the floor holds it at 7, 42 / 7
    expect(shot(20, 8, 100, q(1)).equals(q(32, 7))).toBe(true); // meets the floor outside the stance as well: 3.4 tenths, held to 7
    expect(damageIndex(read(bow("it-fast", 20, 8)), "RANGE", "ranged", 100, q(1)).equals(q(20, 7))).toBe(true); // (no arrow and no quiver: the floor all the same)
  });

  it("multiplies by the haste and the factor, and the quiver is a factor of its own", () => {
    const item = read(bow("it-bow", 90, 60));
    for (const haste of [0, 25, 75]) {
      expect(damageIndex(item, "RANGE", "ranged", haste, q(1), q(3, 4), q(1), 50, ARROW, CUT).equals(q(102 * (100 + haste) * 20 * 3, 60 * 100 * 17 * 4))).toBe(true);
    }
    expect(damageIndex(item, "RANGE", "ranged", 0, q(1), q(1), q(1), 50, ARROW, q(0)).equals(q(102, 60))).toBe(true);
    expect(damageIndex(item, "RANGE", "ranged", 0, q(1), q(1), q(1), 50, q(0), CUT).equals(q(90 * 20, 60 * 17))).toBe(true);
  });

  it("counts only a bow in the range place of the bow setup", () => {
    const dart = read(gear("it-dart", ["RANGE"], { weapon: bowOf(20, 30, "Throwing") }));
    const sword = read(gear("it-sword", ["PRIMARY", "SECONDARY"], { weapon: oneHand(20, 30) }));
    const item = read(bow("it-bow", 45, 60));
    for (const hand of ["PRIMARY", "SECONDARY"]) {
      expect(damageIndex(item, hand, "ranged", 10, q(1), q(1), q(1), 50, ARROW, CUT).sign()).toBe(0);
      expect(damageIndex(sword, hand, "ranged", 10, q(1), q(1), q(1), 50, ARROW, CUT).sign()).toBe(0);
    }
    expect(damageIndex(dart, "RANGE", "ranged", 10, q(1), q(1), q(1), 50, ARROW, CUT).sign()).toBe(0);
    for (const setup of ["1h-shield", "2h", "dw", "stick"]) expect(damageIndex(item, "RANGE", setup, 10, q(1), q(1), q(1), 50, ARROW, CUT).sign()).toBe(0);
    for (const [setup, hand] of [["1h-shield", "PRIMARY"], ["dw", "PRIMARY"], ["dw", "SECONDARY"]]) {
      expect(damageIndex(sword, hand, setup, 10, q(3, 4), q(1), q(1), 50, ARROW, CUT).equals(damageIndex(sword, hand, setup, 10, q(3, 4), q(1), q(1), 50))).toBe(true);
    }
  });
});

describe("the evaluator", () => {
  const bundle = readBundle(SAMPLE.read("profiles/pal-mnk-ber-l50.bundle.json"));
  const profile = assembleProfile(bundle, { race: "OGR", role: "tank", buffs: "own" });
  const monkBins = bundle.monk_bins;
  const placed = new Array(SLOT_INSTANCES.length).fill(null);
  placed[RANGE] = bow("it-bow", 90, 60);
  const weapon = (changes, setup = "ranged") => evaluate({ ...profile, ...changes }, placed, null, { setup, hasteAssumed: 20, monkBins }).breakdown.parts.WEAPON;

  it("scores the shot with the arrow and the quiver of its profile, and a profile without them scores the bow as it did", () => {
    const plain = weapon({});
    expect(weapon({ arrow_dmg: 0, quiver_cut: 0 }).equals(plain)).toBe(true);
    const shot = weapon({ arrow_dmg: 12, quiver_cut: CUT_NUMBER });
    expect(shot.equals(plain.mul(q(102, 90)).mul(q(20, 17)))).toBe(true);
    expect(weapon({ arrow_dmg: 12, quiver_cut: CUT_NUMBER, ranged_factor: 2 }).equals(shot.mul(q(2)))).toBe(true);
    expect(weapon({ arrow_dmg: 12 }).equals(plain.mul(q(102, 90)))).toBe(true);
    expect(weapon({ quiver_cut: CUT_NUMBER }).equals(plain.mul(q(20, 17)))).toBe(true);
    for (const setup of ["stick", "2h", "dw", "1h-shield"]) expect(weapon({ arrow_dmg: 12, quiver_cut: CUT_NUMBER }, setup).sign()).toBe(0);
  });

  it("scores a bow's shot in the stance as damageIndex does, with the floor, and a hand as it did", () => {
    const quick = new Array(SLOT_INSTANCES.length).fill(null);
    quick[RANGE] = bow("it-quick", 30, 15);
    const shot = (changes, hasteAssumed) => evaluate({ ...profile, ...changes }, quick, null, { setup: "ranged", hasteAssumed, monkBins }).breakdown.parts.WEAPON;
    const stance = { swing_factor: 2.1, agi_share: 0 };
    const live = { arrow_dmg: 12, quiver_cut: CUT_NUMBER };
    const outside = shot({ ...live }, 25); // (the weight of the build times 70 / 17)
    const per = outside.div(q(70, 17)); // the weight of the build
    expect(shot({ ...live, stance }, 25).equals(per.mul(q(6)))).toBe(true); // (the floor binds in the stance)
    expect(shot({ ...live, stance }, 0).equals(per.mul(q(6)))).toBe(true); // 12.75 / 2.1 = 6.07 tenths: under the floor again, 42 / 7
  });

  it("values a kit with a bow at the haste it counts, with the floor, and not as its value at 0 haste times 1 + haste / 100 (Wind Saber +10 in the stance at a haste of 51)", () => {
    const saber = new Array(SLOT_INSTANCES.length).fill(null);
    saber[RANGE] = bow("it-saber", 26, 22);
    saber[SLOT_INSTANCES.indexOf("FEET")] = gear("it-boots", ["FEET"], { haste: 51 });
    const live = { ...profile, arrow_dmg: 12, quiver_cut: CUT_NUMBER, stance: { swing_factor: 2.1, agi_share: 0 }, haste_cap: 85 };
    const options = { setup: "ranged", monkBins };
    const truthful = evaluateTruthful(live, saber, null, options);
    const at51 = evaluate(live, saber, null, { ...options, hasteAssumed: 51 });
    expect(truthful.breakdown.parts.WEAPON.equals(at51.breakdown.parts.WEAPON)).toBe(true);
    expect(truthful.F.equals(at51.F)).toBe(true);
    const at0 = evaluate(live, saber, null, { ...options, hasteAssumed: 0 }).breakdown.parts.WEAPON;
    expect(truthful.breakdown.parts.WEAPON.sub(at0.mul(q(151, 100))).sign()).toBe(-1); // (the floor holds the shot: the linear scaling is too much)
  });

  it("refuses an arrow or a quiver below zero", () => {
    expect(() => weapon({ arrow_dmg: -1 })).toThrow(/arrow_dmg/);
    expect(() => weapon({ quiver_cut: -1 })).toThrow(/quiver_cut/);
    expect(() => weapon({ quiver_cut: 1 })).toThrow(/quiver_cut/); // (a quiver that cut the whole delay)
  });
});

describe("the bundle", () => {
  const raw = () => structuredClone(SAMPLE.read("profiles/pal-mnk-ber-l50.bundle.json"));

  it("reads a profile with the arrow and the quiver, and one without them (every bundle of the frozen world)", () => {
    expect(Object.keys(raw().profile_common)).not.toContain("arrow_dmg");
    expect(readBundle(raw()).profile_common.arrow_dmg).toBeUndefined();
    const made = raw();
    made.profile_common.arrow_dmg = 12;
    made.profile_common.quiver_cut = CUT_NUMBER;
    const bundle = readBundle(made);
    const assembled = assembleProfile(bundle, { race: "OGR", role: "tank", buffs: "own" });
    expect(assembled).toMatchObject({ arrow_dmg: 12, quiver_cut: CUT_NUMBER });
    expect(Object.keys(assembled).slice(-2)).toEqual(["arrow_dmg", "quiver_cut"]); // (after the others, as Profile.to_dict() has them)
    const only = raw();
    only.profile_common.quiver_cut = CUT_NUMBER;
    expect(readBundle(only).profile_common.quiver_cut).toBe(CUT_NUMBER);
  });

  it("refuses an arrow or a quiver that is not a number from zero, and a field it does not know", () => {
    for (const [field, value] of [["arrow_dmg", -1], ["arrow_dmg", "12"], ["quiver_cut", -0.5], ["quiver_cut", null], ["quiver_cut", 1], ["quiver_cut", 1.5]]) {
      const made = raw();
      made.profile_common[field] = value;
      expect(() => readBundle(made), `${field} ${value}`).toThrow(new RegExp(field));
    }
    const strange = raw();
    strange.profile_common.arrow_dmg2 = 1;
    expect(() => readBundle(strange)).toThrow(/arrow_dmg2/);
  });

  it("takes the names and the key of the arrow and the quiver, which the page words its note from, as texts and exact numbers", () => {
    const made = raw();
    made.weapon_rules.arrow = { item: "w34712", name: "Shardwing Arrow", dmg: "12/1", tier: "untiered" };
    made.weapon_rules.quiver = { item: "w53148", name: "Fleeting Quiver", weight_reduction_pct: "60/1", delay_cut_per_pct: "1/400", delay_cut: "3/20" };
    expect(readBundle(made).weapon_rules.arrow.name).toBe("Shardwing Arrow");
    expect(readBundle(made).weapon_rules.quiver.delay_cut).toBe("3/20");
    const bare = raw();
    bare.weapon_rules.quiver = { item: "w53148", name: "Fleeting Quiver", weight_reduction_pct: 60, delay_cut_per_pct: "1/400", delay_cut: "3/20" };
    expect(() => readBundle(bare)).toThrow(/bare number/);
  });
});

describe("the builder, the pruning and the solve", () => {
  let highs;
  beforeAll(async () => {
    highs = await loadHighs();
  });
  const profile = (changes = {}) => profileWith({ weights: { HP: 1, DMG: 600 }, ...changes });
  const options = { any_rule: "explicit" };
  const windstriker = bow("it-long", 45, 60, { classes: ["WAR"] });
  const saber = bow("it-quick", 13, 22, { classes: ["WAR"] });

  function best(items, changes) {
    const session = createSession({ highs, profile: profile(changes), setup: "ranged", buffset: null, monkBins: undefined });
    try {
      return solveScenario(session, { name: "main", items, options: { ...options, haste_assumed: null, haste_floor: null, haste_exact: false }, budgetMs: 60_000 });
    } finally {
      closeSession(session);
    }
  }
  const worn = (answer) => answer.kit.filter((item) => item !== null).map((item) => item.key);

  it("chooses the bow by its shot: the arrow can change which bow is best", () => {
    expect(worn(best([windstriker, saber], {}))).toEqual(["it-long"]); // 45 over 60 against 13 over 22
    expect(worn(best([windstriker, saber], { arrow_dmg: 12, quiver_cut: CUT_NUMBER }))).toEqual(["it-quick"]); // (13 + 12) over 22 against (45 + 12) over 60
  });

  it("keeps every bow in the pruning, as Python's pruning does for a build that is not held to one haste (the browser's engine knows no such rule)", () => {
    const kept = (changes, haste = 0) => prune([windstriker, saber], profile(changes), 0, "ranged", null, { any_rule: "explicit", haste_assumed: haste }).map((item) => item.key).sort();
    expect(kept({})).toEqual(["it-long", "it-quick"]);
    expect(kept({ arrow_dmg: 12, quiver_cut: CUT_NUMBER })).toEqual(["it-long", "it-quick"]);
    // why: the order of two bows depends on the haste once the floor of the timer binds (a slow bow of 100 in 100 against a quick one of 20 in 10: the quick one at haste 0, the slow one at haste 200)
    const rawSlow = bow("it-slow", 100, 100, { classes: ["WAR"] });
    const rawQuick = bow("it-quick2", 20, 10, { classes: ["WAR"] });
    const slow = read(rawSlow);
    const quick = read(rawQuick);
    const shot = (item, haste) => damageIndex(item, "RANGE", "ranged", haste, q(1));
    expect(shot(quick, 0).compare(shot(slow, 0))).toBe(1);
    expect(shot(slow, 200).compare(shot(quick, 200))).toBe(1);
    expect(kept({}, 200)).toEqual(["it-long", "it-quick"]);
    expect(prune([rawSlow, rawQuick], profile({}), 0, "ranged", null, { any_rule: "explicit", haste_assumed: 200 }).map((item) => item.key).sort()).toEqual(["it-quick2", "it-slow"]);
  });
});
