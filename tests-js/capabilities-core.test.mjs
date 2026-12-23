// The sums of the trio finder and of the section "What this trio can do", on a small table made up here (the table the site writes is read by the same function). The sums are those of
// trioforge/capabilities.py: pipeline/tests/test_trios_parity.py holds the two equal for all 560 trios of the real file.

import { describe, expect, it } from "vitest";
import { classPasses, combine, coverLine, evidenceText, inOrder, namesOf, providers, readTable, slugCodes, slugOf, swaps, trioName, trioPasses } from "../pipeline/trioforge/site/static/ui/capabilities-core.js";

const CODES = ["WAR", "CLR", "PAL", "RNG", "SHD", "DRU", "MNK", "BRD", "ROG", "SHM", "NEC", "WIZ", "MAG", "ENC", "BST", "BER"];
const NAMES = ["Warrior", "Cleric", "Paladin", "Ranger", "Shadow Knight", "Druid", "Monk", "Bard", "Rogue", "Shaman", "Necromancer", "Wizard", "Magician", "Enchanter", "Beastlord", "Berserker"];

const spell = (name, level) => [name, level];
const has = (value, selfOnly, ...evidence) => [value, selfOnly ? 1 : 0, evidence];

/** A table of three capabilities for five classes (the others say nothing of any), in the shape the site writes. */
function table(overrides = {}) {
  const cells = Object.fromEntries(CODES.map((code) => [code, {}]));
  cells.WAR = { taunt: has(215, false, ["Taunt", null, 215]), slow: 0, heal: 0 };
  cells.ENC = { taunt: 0, slow: has(65, false, spell("Shiftless Deeds", 43)), heal: 0 };
  cells.SHM = { slow: has(75, false, spell("Togor's Insects", 38)), heal: has(600, false, spell("Superior Healing", 45)) };
  cells.PAL = { taunt: has(215, false, ["Taunt", null, 215]), slow: 0, heal: has(600, false, spell("Superior Healing", 46)) };
  cells.RNG = { taunt: has(185, false, ["Taunt", null, 185]), slow: 0, heal: 0 };
  return {
    v: 1,
    tier: 11,
    classes: CODES.map((code, index) => [code, NAMES[index], index % 2]),
    caps: [
      ["taunt", "Fighting", "Taunts enemies", "skill up to {value}", "taunt"],
      ["slow", "Debuffs", "Slows an enemy's attacks", "by {value} percent", "a slow"],
      ["heal", "Healing", "Heals other players", null, "a heal"],
    ],
    cells,
    filters: [
      ["slow-60", "Slows enemies by 60 percent or more", "slow", [["slow", 60, 0]]],
      ["both", "Taunts and heals", "taunt and heal", [["taunt", null, 0], ["heal", null, 0]]],
    ],
    sorts: [["name", "Name"], ["tank-hp", "Hit points"]],
    trios: [["pal-shd-shm", 3000], ["war-enc-shm", null], ["war-pal-enc", 2500]],
    ...overrides,
  };
}

describe("readTable", () => {
  it("reads the table the site writes", () => {
    const model = readTable(table());
    expect(model.classes).toHaveLength(16);
    expect(model.classes[0]).toEqual({ code: "WAR", name: "Warrior", checked: false });
    expect(model.classes[1].checked).toBe(true);
    expect(model.cells.SHM.slow).toEqual({ has: true, value: 75, selfOnly: false, only: null, evidence: [{ kind: "spell", name: "Togor's Insects", level: 38 }] });
    expect(model.cells.WAR.taunt.evidence).toEqual([{ kind: "skill", name: "Taunt", cap: 215 }]);
    expect(model.cells.WAR.slow).toEqual({ has: false, value: null, selfOnly: false, only: null, evidence: [] });
    expect(model.cells.BER.slow).toBeUndefined();
    expect(model.trios.map((row) => row.slug)).toEqual(["pal-shd-shm", "war-enc-shm", "war-pal-enc"]);
    expect(model.trios[0].gear).toEqual([3000]);
    expect(model.gearKeys).toEqual(["tank-hp"]);
  });

  it.each([
    ["a table of another version", { v: 2 }],
    ["fifteen classes", (t) => ({ classes: t.classes.slice(1) })],
    ["a cell for a capability the table does not list", (t) => ({ cells: { ...t.cells, WAR: { ...t.cells.WAR, nothing: 0 } } })],
    ["a cell that is not a cell", (t) => ({ cells: { ...t.cells, WAR: { ...t.cells.WAR, taunt: "yes" } } })],
    ["evidence that is empty", (t) => ({ cells: { ...t.cells, WAR: { ...t.cells.WAR, taunt: [215, 0, []] } } })],
    ["a trio that is not an address", () => ({ trios: [["pal-pal-ber", 1]] })],
    ["a trio with the wrong number of gear numbers", () => ({ trios: [["pal-shd-ber", 1, 2]] })],
    ["a filter on a capability that is not listed", (t) => ({ filters: [["x", "X", "x", [["nothing", null, 0]]]] })],
    ["a trio of a class the table does not have", () => ({ trios: [["pal-shd-xyz", 1]] })],
  ])("refuses %s", (_what, change) => {
    const base = table();
    const changed = { ...base, ...(typeof change === "function" ? change(base) : change) };
    expect(() => readTable(changed)).toThrow(/trio finder/);
  });

  it("refuses what is not an object", () => {
    for (const value of [null, 1, "x", []]) expect(() => readTable(value)).toThrow(/trio finder/);
  });
});

describe("the classes of a trio", () => {
  it("are read from the address part, and only from a good one", () => {
    expect(slugCodes("pal-mnk-ber")).toEqual(["PAL", "MNK", "BER"]);
    for (const bad of ["pal-pal-ber", "pal-mnk", "PAL-MNK-BER", "pal-mnk-ber-war", "pal_mnk_ber", "", null, undefined, 3]) expect(slugCodes(bad), String(bad)).toBeNull();
  });

  it("are put in the order of the classes, and make the address part in that order", () => {
    const model = readTable(table());
    expect(inOrder(model, ["BER", "PAL", "MNK"])).toEqual(["PAL", "MNK", "BER"]);
    expect(slugOf(model, ["BER", "PAL", "MNK"])).toBe("pal-mnk-ber");
    expect(trioName(model, ["BER", "PAL", "MNK"])).toBe("Paladin / Monk / Berserker");
  });

  it("are named for a sentence", () => {
    const model = readTable(table());
    expect(namesOf(model, ["CLR"])).toBe("Cleric");
    expect(namesOf(model, ["CLR", "SHM"])).toBe("Cleric and Shaman");
    expect(namesOf(model, ["CLR", "SHM", "BRD"])).toBe("Cleric, Shaman and Bard");
  });
});

describe("combine", () => {
  const model = readTable(table());
  const by = (codes) => Object.fromEntries(combine(model, codes).map((row) => [row.cap.key, row]));

  it("takes the best of the three classes and names the class, and never adds", () => {
    const rows = by(["WAR", "ENC", "SHM"]);
    expect(rows.slow.state).toBe("covers");
    expect(rows.slow.classes).toEqual(["SHM"]);
    expect(rows.slow.cells[0].value).toBe(75);
    expect(rows.taunt.classes).toEqual(["WAR"]);
  });

  it("names every class that ties, in the order of the classes", () => {
    const tied = readTable(table({ cells: { ...table().cells, SHM: { slow: has(65, false, spell("Togor's Insects", 38)) } } }));
    const row = combine(tied, ["WAR", "ENC", "SHM"]).find((one) => one.cap.key === "slow");
    expect(row.classes).toEqual(["SHM", "ENC"]);
    expect(row.cells).toHaveLength(2);
  });

  it("lets a spell that works on others beat a self-only one of the same value, and a larger value win either way", () => {
    const cells = { ...table().cells, ENC: { slow: has(65, false, spell("A", 1)) }, SHM: { slow: has(65, true, spell("B", 2)) } };
    expect(combine(readTable(table({ cells })), ["WAR", "ENC", "SHM"]).find((one) => one.cap.key === "slow").classes).toEqual(["ENC"]);
    cells.SHM = { slow: has(75, true, spell("B", 2)) };
    expect(combine(readTable(table({ cells })), ["WAR", "ENC", "SHM"]).find((one) => one.cap.key === "slow").classes).toEqual(["SHM"]);
  });

  it("says a trio lacks a thing only when every class of it is known to lack it", () => {
    expect(by(["WAR", "RNG", "PAL"]).slow.state).toBe("lacks");
    expect(by(["WAR", "RNG", "PAL"]).slow.classes).toEqual([]);
    expect(by(["WAR", "RNG", "ENC"]).slow.state).toBe("covers");
  });

  it("an unknown class makes an unknown, not a lack", () => {
    expect(by(["WAR", "BER", "ENC"]).heal.state).toBe("unknown"); // the Berserker has no cell: it is not said to lack a heal
    expect(by(["WAR", "ENC", "PAL"]).heal.state).toBe("covers");
    expect(by(["WAR", "ENC", "DRU"]).heal.state).toBe("unknown");
  });
});

describe("filters", () => {
  const model = readTable(table());
  const [slow60, both] = model.filters;

  it("asks for the best of the trio: a class that meets the condition, never a sum", () => {
    expect(classPasses(model, "SHM", slow60.conditions[0])).toBe(true);
    expect(classPasses(model, "ENC", slow60.conditions[0])).toBe(true); // 65
    expect(classPasses(model, "WAR", slow60.conditions[0])).toBe(false);
    expect(classPasses(model, "BER", slow60.conditions[0])).toBe(false); // no cell
    expect(trioPasses(model, slow60, ["WAR", "PAL", "BER"])).toBe(false);
    expect(trioPasses(model, slow60, ["WAR", "PAL", "ENC"])).toBe(true);
  });

  it("holds a minimum against the value and not against the evidence", () => {
    const strict = { conditions: [{ capability: "slow", minimum: 70, others: false }] };
    expect(classPasses(model, "ENC", strict.conditions[0])).toBe(false);
    expect(classPasses(model, "SHM", strict.conditions[0])).toBe(true);
  });

  it("needs each condition met by some class of the trio, not by one class", () => {
    expect(trioPasses(model, both, ["WAR", "ENC", "SHM"])).toBe(true); // taunt from the Warrior, a heal from the Shaman
    expect(trioPasses(model, both, ["WAR", "ENC", "DRU"])).toBe(false);
  });

  it("does not count a self-only spell where the filter asks for others", () => {
    const cells = { ...table().cells, ENC: { slow: has(65, true, spell("A", 1)) } };
    const selfish = readTable(table({ cells }));
    expect(classPasses(selfish, "ENC", { capability: "slow", minimum: 60, others: true })).toBe(false);
    expect(classPasses(selfish, "ENC", { capability: "slow", minimum: 60, others: false })).toBe(true);
  });

  it("names the classes of a trio that do what a filter asks, in the order of the classes", () => {
    expect(providers(model, both, ["SHM", "WAR", "PAL"])).toEqual(["WAR", "PAL", "SHM"]);
    expect(providers(model, slow60, ["SHM", "WAR", "ENC"])).toEqual(["SHM", "ENC"]);
  });
});

describe("swaps", () => {
  const model = readTable(table());

  it("keep two classes, gain what the trio lacks and name what they give up", () => {
    const found = swaps(model, ["WAR", "ENC", "PAL"]);
    expect(Object.keys(found)).toEqual(["WAR", "PAL", "ENC"]);
    // the trio covers taunt (WAR, PAL), slow (ENC) and heal (PAL): it lacks nothing of the three, so no swap gains anything
    for (const list of Object.values(found)) expect(list).toEqual([]);
  });

  it("gain a capability the trio lacks, in a trio that has a page, the best first", () => {
    const found = swaps(model, ["WAR", "ENC", "RNG"], new Set(["war-shm-enc", "war-rng-shm", "war-pal-enc"]));
    // the trio lacks a heal: the Paladin and the Shaman each have one, so each swap of the Ranger gains it and loses nothing, and the Paladin (first in the order of the classes) comes first
    expect(found.RNG.map((swap) => swap.slug)).toEqual(["war-pal-enc", "war-shm-enc"]);
    expect(found.RNG[0]).toMatchObject({ out: "RNG", into: "PAL", codes: ["WAR", "PAL", "ENC"], gains: ["heal"], losses: [] });
    expect(found.ENC.map((swap) => swap.slug)).toEqual(["war-rng-shm"]); // (the Shaman for the Enchanter: a heal gained, no slow lost, the Shaman slows as well)
    expect(found.WAR).toEqual([]); // (no other trio of two of the classes has a page here)
  });

  it("offer no trio that has no page", () => {
    const found = swaps(model, ["WAR", "ENC", "RNG"], new Set());
    for (const list of Object.values(found)) expect(list).toEqual([]);
  });

  it("are ranked by what they gain less what they give up", () => {
    const found = swaps(model, ["WAR", "ENC", "RNG"]);
    for (const list of Object.values(found)) {
      const nets = list.map((swap) => swap.gains.length - swap.losses.length);
      expect(nets).toEqual([...nets].sort((a, b) => b - a));
      expect(list.length).toBeLessThanOrEqual(3);
    }
  });
});

describe("the words of a line", () => {
  const model = readTable(table());
  it("fill the number into the detail, and say when a spell is for its caster only", () => {
    const [taunt, slow, heal] = model.caps;
    expect(coverLine(slow, model.cells.SHM.slow)).toBe("Slows an enemy's attacks, by 75 percent");
    expect(coverLine(taunt, model.cells.WAR.taunt)).toBe("Taunts enemies, skill up to 215");
    expect(coverLine(heal, model.cells.SHM.heal)).toBe("Heals other players"); // (a capability with no detail says no number)
    expect(coverLine(slow, { ...model.cells.SHM.slow, selfOnly: true })).toBe("Slows an enemy's attacks, by 75 percent, for itself only");
  });

  it("name the spell and its level, or the skill and its cap", () => {
    expect(evidenceText({ kind: "spell", name: "Healing Light", level: 45 })).toBe("Healing Light, learned at level 45");
    expect(evidenceText({ kind: "skill", name: "Dual Wield", cap: 230 })).toBe("Dual Wield, a skill with a cap of 230 at level 55");
  });
});

describe("a spell that works on some creatures only", () => {
  // the Enchanter's slow works on anyone, the Necromancer's on undead only (and the Necromancer stuns); the Shadow Knight and the Shaman have none of the three; the Warrior taunts; the Berserker stuns
  const none = () => ({ taunt: 0, slow: 0, stun: 0 });
  const cells = {
    ...Object.fromEntries(CODES.map((code) => [code, {}])),
    WAR: { ...none(), taunt: has(215, false, ["Taunt", null, 215]) },
    ENC: { ...none(), slow: has(65, false, spell("Shiftless Deeds", 43)) },
    NEC: { ...none(), slow: [70, 0, [spell("Shackle of Spirit", 38)], "undead"], stun: has(50, false, spell("Dazzle", 20)) },
    SHD: none(),
    SHM: none(),
    BER: { stun: has(55, false, spell("Skull Bash", 30)) },
  };
  const model = readTable({
    ...table(),
    caps: [...table().caps.slice(0, 2), ["stun", "Crowd control", "Stuns enemies", null, "a stun"]],
    cells,
    filters: [["slow-60", "Slows enemies by 60 percent or more", "slow", [["slow", 60, 0]]]],
  });
  const row = (codes, key) => combine(model, codes).find((one) => one.cap.key === key);

  it("is read from the fourth part of a cell, and only the three words are", () => {
    expect(model.cells.NEC.slow).toMatchObject({ has: true, value: 70, only: "undead" });
    expect(model.cells.ENC.slow.only).toBeNull();
    for (const word of ["plants", "", 3]) {
      const bad = { ...cells, NEC: { ...cells.NEC, slow: [70, 0, [spell("A", 3)], word] } };
      expect(() => readTable({ ...table(), caps: model.caps.map((cap) => [cap.key, cap.group, cap.covers, cap.detail, cap.lacks]), cells: bad, filters: [] })).toThrow(/trio finder/);
    }
  });

  it("passes no filter, however large its number", () => {
    const condition = { capability: "slow", minimum: 60, others: false };
    expect(classPasses(model, "NEC", condition)).toBe(false);
    expect(classPasses(model, "ENC", condition)).toBe(true);
    expect(trioPasses(model, model.filters[0], ["WAR", "NEC", "BER"])).toBe(false);
    expect(trioPasses(model, model.filters[0], ["WAR", "NEC", "ENC"])).toBe(true);
  });

  it("does not win a row over a spell that works on every creature", () => {
    const full = row(["WAR", "ENC", "NEC"], "slow");
    expect(full).toMatchObject({ state: "covers", classes: ["ENC"], limited: false });
    expect(full.cells[0].value).toBe(65);
  });

  it("makes a limited row when it is all the trio has, which is neither a lack nor a full cover", () => {
    expect(row(["WAR", "NEC", "BER"], "slow")).toMatchObject({ state: "covers", classes: ["NEC"], limited: true });
  });

  it("is a gain to swap a full one in for, a loss to swap it out for, and a swap may lose what the new class has no cell for", () => {
    const into = Object.fromEntries(swaps(model, ["NEC", "SHD", "SHM"], null, 20).SHM.map((swap) => [swap.into, swap]));
    expect(into.ENC.gains).toEqual(["slow"]);
    const out = Object.fromEntries(swaps(model, ["ENC", "SHD", "SHM"], null, 20).ENC.map((swap) => [swap.into, swap]));
    expect(out.NEC).toMatchObject({ gains: ["stun"], losses: ["slow"], maybe: [] });
    expect(out.BER).toMatchObject({ gains: ["stun"], losses: [], maybe: ["slow"] });
    const taunt = swaps(model, ["WAR", "SHD", "SHM"], null, 20).WAR.find((swap) => swap.into === "BER");
    expect(taunt).toMatchObject({ gains: ["stun"], maybe: ["taunt"], losses: [], slug: "shd-shm-ber" });
  });
});
