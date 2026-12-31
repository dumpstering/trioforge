// @vitest-environment jsdom
//
// The words of the weapons verdict and the caps strip (static/weapons.js), pure: the verdict for the cases of tests-js/weapons-cases.json (which pipeline/tests/test_site_weapons.py holds the generator to as well:
// the two say the same words), what a figure and a cap make of a state, and the strip made of a totals table, whether the cap is a plain one, the softcap of the armour class, one that the rules call open, or no cap.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import {
  CAP_KINDS,
  OFF_HAND,
  KEY_AC,
  KEY_AT,
  KEY_OPEN,
  KEY_REGEN,
  NO_WEAPON_SCORE,
  PRECOMPUTED_ONLY,
  SETUP_AHEAD,
  SETUP_LEAD,
  TIE_TENTHS,
  UNSCORED_WORDS,
  acCap,
  aheadTenths,
  capState,
  capsStrip,
  groupsLine,
  parseCap,
  parseFigure,
  parseStats,
  readKit,
  stateWords,
  tenthsText,
  wornHaste,
  weaponOptions,
  weaponsVerdict,
} from "../pipeline/trioforge/site/static/weapons.js";
import { compareRows, shortTenths } from "../pipeline/trioforge/site/static/ui/compare.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const { cases } = JSON.parse(readFileSync(resolve(HERE, "weapons-cases.json"), "utf8"));
const item = (entry) => (entry === null ? null : { key: entry.key, name: entry.name });

// ---- the verdict -----------------------------------------------------------------------------------------------------------------

describe("the sentence of the verdict", () => {
  it.each(cases.map((c) => [c.id, c]))("%s", (_, c) => {
    const options = c.options.map((o) => ({ setup: o.setup, value: o.value, main: item(o.main), off: item(o.off), range: item(o.range) }));
    expect(weaponsVerdict({ options, shown: c.shown, defaultSetup: c.default, noMelee: c.noMelee, exact: c.exact, notPlayed: c.notPlayed ?? [] })).toEqual(c.expect);
  });

  it("covers ties, a gap of half a percent, rounding both ways, one setup, the Archer, a missing setup and values that are not above zero", () => {
    const ids = cases.map((c) => c.id).join(" | ");
    for (const word of ["as good as each other", "0.5%", "0.4%", "3.14%", "3.16%", "one setup", "Archer", "no row", "above zero", "nothing is said"]) expect(ids).toContain(word);
  });

  it("says a gap as the best's value over the other's, less one, in tenths of a percent rounded half up", () => {
    expect(aheadTenths(10740, 10000)).toBe(74);
    expect(aheadTenths(10049, 10000)).toBe(5); // (0.49% shows as 0.5%: a gap)
    expect(aheadTenths(10044, 10000)).toBe(4); // (0.44% shows as 0.4%: none)
    expect(aheadTenths(10000, 10000)).toBe(0);
    expect(TIE_TENTHS).toBe(5);
    expect(tenthsText(31)).toBe("3.1");
    expect(tenthsText(5)).toBe("0.5");
    expect(tenthsText(0)).toBe("0.0");
    expect(tenthsText(1234)).toBe("123.4");
  });

  it("words every setup the data can have, in the sentence and after it", () => {
    expect(Object.keys(SETUP_LEAD).sort()).toEqual(["1h-shield", "2h", "dw", "ranged", "stick"]);
    for (const [setup, lead] of Object.entries(SETUP_LEAD)) expect(SETUP_AHEAD[setup]).toBe(lead[0].toLowerCase() + lead.slice(1));
  });

  it("is made of the setups a shard has a row for, in the page's order, with the items of the hands and the range", () => {
    const rows = new Map([
      ["dw", { value: 5, kit: Object.assign(new Array(22).fill(null), { 20: { key: "a", name: "A" }, 21: { key: "b", name: "B" } }) }],
      ["2h", { value: 4, kit: Object.assign(new Array(22).fill(null), { 20: { key: "c", name: "C" }, 17: { key: "d", name: "D" } }) }],
    ]);
    const options = weaponOptions(["1h-shield", "2h", "dw"], (setup) => rows.get(setup) ?? null);
    expect(options.map((o) => [o.setup, o.value, o.main?.name ?? null, o.off?.name ?? null, o.range?.name ?? null])).toEqual([
      ["2h", 4, "C", null, "D"],
      ["dw", 5, "A", "B", null],
    ]);
  });

  it("does not change what it is given", () => {
    const options = [{ setup: "dw", value: 10, main: item({ key: "a", name: "A" }), off: null, range: null }, { setup: "2h", value: 9, main: null, off: null, range: null }];
    const before = JSON.stringify(options);
    weaponsVerdict({ options, shown: "2h" });
    expect(JSON.stringify(options)).toBe(before);
  });

  it("has the words of the two notes the page adds", () => {
    expect(NO_WEAPON_SCORE).toBe("This build scores no weapon damage or haste, so only the stats on the items count.");
    expect(PRECOMPUTED_ONLY).toBe("This is the precomputed answer, not for your settings.");
  });
});

// ---- the caps --------------------------------------------------------------------------------------------------------------------

describe("the figures of the totals table", () => {
  it("reads a figure as the page writes it", () => {
    expect(parseFigure("1,830")).toBe(1830);
    expect(parseFigure("62%")).toBe(62);
    expect(parseFigure("−4")).toBe(-4);
    expect(parseFigure(" 7 ")).toBe(7);
    expect(parseFigure("")).toBeNaN();
    expect(parseFigure("no cap")).toBeNaN();
    expect(parseFigure("12.5")).toBeNaN();
  });

  it("reads the cap a cell begins with, whatever follows it", () => {
    expect(parseCap("85%")).toBe(85);
    expect(parseCap("1,780 softcap, reduced rate past it (client AC table, Combat Stability) Model")).toBe(1780);
    expect(parseCap("1,000")).toBe(1000);
    expect(parseCap("no cap")).toBeNull();
    expect(parseCap("")).toBeNull();
    expect(parseCap(undefined)).toBeNull();
  });
});

describe("the state of a figure against its cap", () => {
  it.each([
    [10, 30, "under"],
    [29, 30, "under"],
    [30, 30, "at"],
    [31, 30, "over"],
    [54, 30, "over"],
    [0, 15, "under"],
    [-3, 15, "under"],
  ])("%j against %j is %s", (value, cap, state) => {
    expect(capState(value, cap)).toBe(state);
  });

  it("has no state without a cap or a figure", () => {
    expect(capState(5, null)).toBeNull();
    expect(capState(5, undefined)).toBeNull();
    expect(capState(Number.NaN, 5)).toBeNull();
    expect(capState(5, Number.NaN)).toBeNull();
  });

  it("calls the armour class's cap the softcap, and every other the cap", () => {
    expect(stateWords("ac", "over")).toBe("Over the softcap");
    expect(stateWords("haste", "at")).toBe("At the cap");
    expect(stateWords("regen", "under")).toBe("Under the cap");
  });
});

/** A totals table as `readTotals` gives it: `row(value, cap)` with the figures as the page says them. */
const row = (value, cap, extra = {}) => ({ value, cap, shown: value.toLocaleString("en-US"), capShown: cap === null ? null : cap.toLocaleString("en-US"), label: "Row", href: "/rules/#some.rule", rule: "Some rule", open: null, ...extra });
const table = (overrides = {}) => ({
  haste: row(57, 85, { shown: "57%", capShown: "85%", label: "Haste", href: "/rules/#haste.cap_pct", rule: "Haste cap" }),
  ac: row(1830, 1780, { label: "Sheet AC", href: "/rules/#ac.softcap.past_cap_rate", rule: "AC rate past the softcap" }),
  mr: row(200, 1000, { label: "Magic resist" }),
  fr: row(150, 1000, { label: "Fire resist" }),
  cr: row(1000, 1000, { label: "Cold resist" }),
  dr: row(90, 1000, { label: "Disease resist" }),
  pr: row(120, 1000, { label: "Poison resist" }),
  hpreg: row(34, 30, { label: "HP regen", open: "open test B7" }), // (the counted total: the gear's, up to its cap, and a buff's 4 on top)
  manareg: row(15, 15, { label: "Mana regen", open: "open test B7" }),
  endreg: row(8, 15, { label: "Endurance regen", open: "open test B7" }),
  ...overrides,
});
const chip = (strip, id) => strip.chips.find((one) => one.id === id);
/** What `readKit` says of a kit whose items give these regenerations before any buff, with `off` armour class in the off hand. */
const kitOf = (gear, off = 0) => ({ gear: { hpreg: 0, manareg: 0, endreg: 0, ...gear }, off });
/** A kit of two-handed or dual-wielded items whose gear is under the cap in two regenerations and at it in one: what the strips of these tests are made with unless a test says otherwise. */
const FULL = { kit: kitOf({ hpreg: 12, manareg: 15, endreg: 8 }), setup: "dw" };

describe("the strip made of the table", () => {
  it("has a chip for the haste, the armour class, the resists and each regeneration, in that order", () => {
    expect(capsStrip(table()).chips.map((one) => one.id)).toEqual(["haste", "ac", "resist", "hpreg", "manareg", "endreg"]);
  });

  it("says under, at and over from the figure and the cap of the table, and nothing else", () => {
    const strip = capsStrip(table(), { kit: kitOf({ hpreg: 12, manareg: 15, endreg: 8 }), setup: "dw" });
    expect(chip(strip, "haste")).toMatchObject({ state: "under", words: "Under the cap", figure: "57% of 85%", href: "/rules/#haste.cap_pct", rule: "Haste cap", label: "Haste" });
    expect(chip(strip, "ac")).toMatchObject({ state: "over", words: "Over the softcap", figure: "1,830 of 1,780" });
    expect(chip(strip, "manareg")).toMatchObject({ state: "at", words: "At the cap", figure: "gear 15 of 15" });
    expect(chip(strip, "endreg")).toMatchObject({ state: "under", figure: "gear 8 of 15" });
    expect(chip(strip, "hpreg")).toMatchObject({ state: "under", figure: "gear 12 of 30" });
  });

  it("holds a regeneration to the gear alone: a buff on top of a gear that is under its cap is not over it, and a gear past its cap is", () => {
    // (the total of the table is the gear up to its cap and the buffs on top: 34 against a cap of 30 is gear 12 and a buff of 22, or gear 30 and a buff of 4)
    expect(chip(capsStrip(table(), { kit: kitOf({ hpreg: 12 }), setup: "dw" }), "hpreg")).toMatchObject({ state: "under", figure: "gear 12 of 30" });
    expect(chip(capsStrip(table(), { kit: kitOf({ hpreg: 30 }), setup: "dw" }), "hpreg")).toMatchObject({ state: "at", figure: "gear 30 of 30" });
    expect(chip(capsStrip(table(), { kit: kitOf({ hpreg: 41 }), setup: "dw" }), "hpreg")).toMatchObject({ state: "over", words: "Over the cap", figure: "gear 41 of 30" });
  });

  it("says no state for a regeneration whose gear the rows do not give: the figure of the table and the gear cap", () => {
    for (const kit of [null, { gear: null, off: null }]) {
      const strip = capsStrip(table(), { kit, setup: "dw" });
      expect(chip(strip, "hpreg")).toMatchObject({ state: "plain", words: "Gear cap 30", figure: "34" });
      expect(chip(strip, "manareg")).toMatchObject({ state: "plain", words: "Gear cap 15", figure: "15" });
      expect(strip.groups.map((group) => group.id)).not.toContain("regen");
      expect(groupsLine(strip.groups)).not.toContain("regen");
    }
  });

  it("holds the armour class to the softcap and the armour class of the shield in the kit: a kit between the two is under", () => {
    const ac = (value, setup, off, softcap = 439) => chip(capsStrip({ ac: row(value, softcap) }, { kit: kitOf({}, off), setup }), "ac");
    // the real cases: a human tank with the Shield of the Stalwart Seas (armour class 35) at 464 against the softcap 439, and with the Bladestopper (25) at 448
    expect(ac(464, "1h-shield", 35)).toMatchObject({ state: "under", words: "Under the softcap", figure: "464 of 474", note: "softcap 439 and the shield's 35" });
    expect(ac(448, "1h-shield", 25)).toMatchObject({ state: "under", figure: "448 of 464" });
    expect(ac(474, "1h-shield", 35)).toMatchObject({ state: "at", words: "At the softcap" });
    expect(ac(475, "1h-shield", 35)).toMatchObject({ state: "over", words: "Over the softcap" });
    expect(ac(439, "1h-shield", 0)).toMatchObject({ state: "at", note: null }); // (no shield armour class: no note)
    // a two-hander and dual wield wear no shield: the softcap is the cap
    expect(ac(464, "dw", 0)).toMatchObject({ state: "over", figure: "464 of 439", note: null });
    expect(ac(464, "2h", 0)).toMatchObject({ state: "over" });
    // a stat stick or a bow may have a shield in the off hand, and the setup does not say: the chip tells what it can tell, and no more
    expect(ac(430, "stick", 35)).toMatchObject({ state: "under", figure: "430 of 439" });
    expect(ac(480, "stick", 35)).toMatchObject({ state: "over" });
    expect(ac(464, "stick", 35)).toMatchObject({ state: "plain", words: "Softcap 439, more with a shield", figure: "464 of 439" });
    expect(ac(439, "ranged", 35)).toMatchObject({ state: "plain" });
    expect(ac(464, "ranged", null)).toMatchObject({ state: "plain" });
    expect(chip(capsStrip({ ac: row(464, 439) }, { setup: "1h-shield" }), "ac").state).toBe("plain"); // (a shield kit whose off hand the rows do not give)
    expect(chip(capsStrip({ ac: row(430, 439) }, { setup: "1h-shield" }), "ac").state).toBe("under"); // (under the softcap is under any cap)
    expect(chip(capsStrip({ ac: row(430, 439) }, { setup: "stick" }), "ac").state).toBe("under");
    expect(acCap(439, "1h-shield", 35)).toEqual({ cap: 474, from: 439, to: 474 });
    expect(acCap(439, "dw", 35)).toEqual({ cap: 439, from: 439, to: 439 });
    expect(acCap(439, "stick", 35)).toEqual({ cap: null, from: 439, to: 474 });
    expect(acCap(439, "stick", null)).toEqual({ cap: null, from: 439, to: null });
  });

  it("reads what the kit gives from the rows of Wear this: the regenerations, and the armour class of the off hand, nothing where a row has no figures", () => {
    const place = (stats, hidden = false) => `<tr><td><details data-f="more"${hidden ? " hidden" : ""}><p data-f="stats">${stats}</p></details></td></tr>`;
    const root = document.createElement("div");
    const rows = Array.from({ length: 22 }, (_, at) => place(at === 0 ? "HP regen +3, Mana regen +2, AC +10, Weight 2.0" : at === OFF_HAND ? "AC +35, STA +5, Weight 4.5" : at === 5 ? "HP regen +4, End regen +1" : "No stats", at === 7));
    root.innerHTML = `<table><tbody id="kit-body">${rows.join("")}</tbody></table>`;
    expect(readKit(root)).toEqual({ gear: { hpreg: 7, manareg: 2, endreg: 1 }, off: 35 });
    // an item of an answer of the optimizer that no shard lists has no figures on the page
    root.querySelectorAll("[data-f=stats]")[3].textContent = "Its stats at this tier are on the page of the item.";
    expect(readKit(root)).toEqual({ gear: null, off: null });
    root.querySelectorAll("[data-f=stats]")[3].textContent = "Its stats are not on this page.";
    expect(readKit(root)).toEqual({ gear: null, off: null });
    // a page whose rows have no stats panel, and no rows at all
    root.querySelector("tbody").innerHTML = "<tr><td>Wear</td></tr>";
    expect(readKit(root)).toEqual({ gear: null, off: null });
    expect(readKit(document.createElement("div"))).toEqual({ gear: null, off: null });
  });

  it("reads the armour class and the regenerations of a row's stats, and no text that is not stats", () => {
    expect(parseStats("STA +18, HP regen +2, Mana regen +1, End regen −1, AC +25, Haste +10%, Weight 3.5")).toEqual({ ac: 25, hpreg: 2, manareg: 1, endreg: -1 });
    expect(parseStats("Heroic AC +4, Damage 12/30")).toEqual({ ac: 0, hpreg: 0, manareg: 0, endreg: 0 }); // (a heroic stat is no armour class of the item)
    expect(parseStats("No stats")).toEqual({ ac: 0, hpreg: 0, manareg: 0, endreg: 0 });
    expect(parseStats("")).toBeNull();
    expect(parseStats("Its stats are not on this page.")).toBeNull();
    expect(parseStats(undefined)).toBeNull();
  });

  it("leads the resists with the lowest, names the highest, and takes the state of the lowest", () => {
    const strip = capsStrip(table());
    expect(chip(strip, "resist")).toMatchObject({ state: "under", figure: "90 to 1,000 of 1,000", label: "Resists" });
    const all = capsStrip(table({ mr: row(1000, 1000), fr: row(1000, 1000), dr: row(1000, 1000), pr: row(1000, 1000) }));
    expect(chip(all, "resist")).toMatchObject({ state: "at", figure: "1,000 to 1,000 of 1,000" });
    // (the lowest decides: one resist at the cap makes the group "at" even where the others are over it, which a counted figure never is)
    const mixed = capsStrip(table({ mr: row(1002, 1000), fr: row(1003, 1000), cr: row(1000, 1000), dr: row(1001, 1000), pr: row(1004, 1000) }));
    expect(chip(mixed, "resist").state).toBe("at");
    const over = capsStrip(table({ mr: row(1002, 1000), fr: row(1003, 1000), cr: row(1005, 1000), dr: row(1001, 1000), pr: row(1004, 1000) }));
    expect(chip(over, "resist")).toMatchObject({ state: "over", figure: "1,001 to 1,005 of 1,000" });
  });

  it("marks the regenerations as open where the rules call the cap an open test, and nothing else", () => {
    const strip = capsStrip(table());
    for (const id of ["hpreg", "manareg", "endreg"]) expect(chip(strip, id).open, id).toBe("open test B7");
    for (const id of ["haste", "ac", "resist"]) expect(chip(strip, id).open, id).toBeNull();
    expect(strip.key).toContain(KEY_OPEN);
    expect(capsStrip(table({ hpreg: row(54, 30), manareg: row(15, 15), endreg: row(8, 15) })).key).not.toContain(KEY_OPEN);
  });

  it("says that a build that scores no haste does not, and tells no state of its haste: the figure is the table's all the same", () => {
    const strip = capsStrip(table(), { ...FULL, scoresHaste: false });
    expect(chip(strip, "haste")).toMatchObject({ state: "unscored", words: UNSCORED_WORDS, figure: "57% of 85%" });
    expect(groupsLine(strip.groups)).toBe("Caps: haste not scored, AC over, resists under, regen mixed");
    expect(chip(capsStrip(table(), FULL), "haste").state).toBe("under"); // (a build that scores haste says its state: the default)
    expect(chip(strip, "ac").state).toBe("over"); // (and nothing else changes)
  });

  it("says the haste of the best worn item beside the haste that counts, only where they differ", () => {
    expect(chip(capsStrip(table({ haste: row(62, 95, { shown: "62%", capShown: "95%", worn: 52, wornKeys: ["w7"] }) })), "haste")).toMatchObject({ worn: 52, wornKeys: ["w7"] });
    expect(chip(capsStrip(table({ haste: row(62, 85, { shown: "62%", capShown: "85%", worn: 62 }) })), "haste").worn).toBeNull();
    expect(chip(capsStrip(table({ haste: row(10, 95, { shown: "10%", capShown: "95%", worn: 0 }) })), "haste").worn).toBeNull(); // (a kit that wears none)
    expect(chip(capsStrip(table()), "ac").worn).toBeNull(); // (no other chip has one)
  });

  it("reads the best worn haste from the chips of the rows of the kit, the ones that are shown, with the keys of the items that carry it", () => {
    const root = document.createElement("div");
    root.innerHTML =
      '<table><tbody id="kit-body"><tr data-item-row="w1"><td><span class="kit-haste">Haste 19%</span></td></tr><tr data-item-row="w2"><td><span class="kit-haste">Haste 52%</span></td></tr><tr data-new-row="w3"><td><span class="kit-haste">Haste 52%</span></td></tr><tr data-item-row="w4"><td><span class="kit-haste" hidden>Haste 70%</span></td></tr><tr><td><span class="kit-haste">other</span></td></tr></tbody></table>';
    expect(wornHaste(root)).toEqual({ value: 52, keys: ["w2", "w3"] });
    expect(wornHaste(document.createElement("div"))).toEqual({ value: 0, keys: [] });
  });

  it("leaves out a row the page lacks and a cap that is none", () => {
    const strip = capsStrip(table({ haste: null, ac: row(1830, null), hpreg: null }), FULL);
    expect(strip.chips.map((one) => one.id)).toEqual(["resist", "manareg", "endreg"]);
    expect(strip.groups.map((group) => group.id)).toEqual(["resist", "regen"]);
    expect(capsStrip({}).chips).toEqual([]);
    expect(capsStrip({}).groups).toEqual([]);
  });

  it("says the state of each group on the folded line: the lowest resist's, the regenerations' when they agree, else mixed", () => {
    expect(groupsLine(capsStrip(table(), FULL).groups)).toBe("Caps: haste under, AC over, resists under, regen mixed");
    const agree = capsStrip(table(), { kit: kitOf({ hpreg: 12, manareg: 7, endreg: 8 }), setup: "dw" });
    expect(groupsLine(agree.groups)).toBe("Caps: haste under, AC over, resists under, regen under");
    const atCap = capsStrip(table({ haste: row(85, 85, { shown: "85%", capShown: "85%" }) }), FULL);
    expect(groupsLine(atCap.groups).startsWith("Caps: haste at,")).toBe(true);
  });

  it("has a key that says what the states mean for the kinds of cap it has, and for no other", () => {
    expect(capsStrip(table()).key).toBe([KEY_AT, KEY_AC, KEY_REGEN, KEY_OPEN].join(" "));
    expect(capsStrip({ haste: row(57, 85) }).key).toBe(KEY_AT);
    expect(capsStrip({ ac: row(1, 2) }).key).toBe(KEY_AC);
    expect(capsStrip({ hpreg: row(1, 2) }).key).toBe(KEY_REGEN);
    expect(KEY_AC).toContain("at a reduced rate"); // (the armour class past its softcap is not worth nothing)
    expect(KEY_AC).toContain("plus the armour class of a shield"); // (the softcap the table shows is before the shield: the chip is held to the softcap and the shield's)
    expect(KEY_REGEN).toContain("on the gear alone"); // (the chip says the gear, and a buff adds on top of the cap)
    expect(KEY_AT).not.toMatch(/armour|regen/i);
  });

  it("reads the kinds of cap from the fields of the table the page has", () => {
    expect(Object.values(CAP_KINDS).flatMap((kind) => kind.fields)).toEqual(["haste", "ac", "mr", "fr", "cr", "dr", "pr", "hpreg", "manareg", "endreg"]);
  });
});

// ---- the rows of "Compare the setups" ------------------------------------------------------------------------------------------------

describe("the rows of the comparison", () => {
  const words = { fmtInt: (n) => n.toLocaleString("en-US"), displayInt: (n) => Math.floor(n + 0.5), fmtSigned: (n) => (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n).toLocaleString("en-US"), aheadTenths, tenthsText };
  const scenario = (setup, value) => ({ setup, label: setup, phrase: setup, value, haste: 10, kit: new Array(22).fill(null) });

  it("says how far a row is behind as its own shortfall: one less its value over the best's, not the best's lead over it", () => {
    expect(shortTenths(9000, 10000)).toBe(100);
    expect(aheadTenths(10000, 9000)).toBe(111); // (the lead of the best over the row: what the sentence of the verdict says, and not what "behind" says)
    const rows = compareRows({ shown: "a", best: "a", scenarios: [scenario("a", 10000), scenario("b", 9000)] }, words, (at) => `place ${at}`);
    expect(rows.map((row) => row.against)).toEqual(["—", "−1,000 (10.0% behind)"]);
  });

  it("puts the page's own setup first and says how far a setup with the higher value is ahead of it", () => {
    const rows = compareRows({ shown: "b", best: "b", scenarios: [scenario("a", 10500), scenario("b", 10000), scenario("c", 9000)] }, words, (at) => `place ${at}`);
    expect(rows.map((row) => [row.setup, row.best, row.against])).toEqual([
      ["b", true, "—"],
      ["a", false, "+500 (5.0% ahead)"],
      ["c", false, "−1,000 (10.0% behind)"],
    ]);
    // the highest value first where the page names none the view has
    expect(compareRows({ shown: "a", best: "z", scenarios: [scenario("a", 10000), scenario("b", 10500)] }, words, (at) => at).map((row) => row.setup)).toEqual(["b", "a"]);
  });
});
