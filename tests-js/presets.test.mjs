// @vitest-environment jsdom
//
// The presets of the trio page (static/ui/presets.js): the values a preset makes of its multipliers, the sentence that says what a preset's kit gave up and gained, and the row of choices as it is drawn, with
// a stand-in for the page (the page's own parts are tested by priorities-page.test.mjs and, in a real browser, tests-e2e/presets.spec.mjs).

import { describe, expect, it, vi } from "vitest";
import { STATS, STEPS, parsePriorities } from "../pipeline/trioforge/site/static/priorities.js";
import { FILE, STAT_IDS, changedPlaces, describeChange, fromService, initPresets, parsePresets, resultText, sharePercent, valuesOf } from "../pipeline/trioforge/site/static/ui/presets.js";

const GROUPS = ["AC", "MANA", "ATK+HASTE", "SV", "regen"];
const OWN = "11111";
const OWN_P = "nnnnnnnn";
const words = { fmtSigned: (number) => (number > 0 ? `+${number}` : String(number).replace("-", "−")) };
const sets = (p, g = {}, text = "words") => ({ p, g, words: text });
/** The file as the build writes it, with four presets: Balanced, one for the three builds that stand in front, one for every build, one for the build with the mana. */
const FILE_TEXT = {
  v: 1,
  release: "data-2026-12-13",
  license: "CC BY-SA 4.0",
  attribution: "x",
  presets: [
    { id: "balanced", label: "Balanced", says: "The published kit.", sets: Object.fromEntries(["tank", "shield", "melee"].map((build) => [build, sets({})])) },
    { id: "survive", label: "Survive hard hits", says: "Hit points and armor class count twice.", sets: { tank: sets({ hp: 2, ac: 2, atk: 0.5 }, {}, "hit points x2, armor class x2, attack x0.5"), shield: sets({ hp: 2, ac: 2, atk: 0.5 }, {}, "hit points x2, armor class x2, attack x0.5") } },
    { id: "resists", label: "Hard-instance resists", says: "Resists count far more.", sets: { tank: sets({ resists: 4 }, {}, "resists x4"), shield: sets({ resists: 2 }, {}, "resists x2"), melee: sets({ resists: 4 }, { regen: 2 }, "resists x4, regeneration x2") } },
    { id: "mana", label: "More mana", says: "Mana counts twice.", sets: { shield: sets({ mana: 2 }, {}, "mana x2") } },
  ],
};

// ---- the values -----------------------------------------------------------------------------------------------------------------------

describe("the stats and steps of the chunk are the page script's", () => {
  it("have the same eight stats in the same order and the same five characters for the steps", () => {
    expect(STAT_IDS).toEqual(STATS.map(([id]) => id));
    const characters = new Map([[0, "0"], [0.5, "l"], [1, "n"], [2, "h"], [4, "t"]]);
    expect([...characters.values()]).toEqual(STEPS.map(([character]) => character));
    expect(STEPS.map(([, , times]) => Number(times.slice(1)))).toEqual([...characters.keys()]);
  });
});

describe("the address values of a preset", () => {
  it("are a character for each weight group and each stat, and every one is what the page's own readers take", () => {
    const { weights, priorities } = valuesOf({ p: { hp: 2, ac: 2, atk: 0.5, haste: 0.5 }, g: {} }, GROUPS);
    expect([weights, priorities]).toEqual(["11111", "hhnlnlnn"]);
    expect(parsePriorities(priorities)).toBe(priorities);
    const both = valuesOf({ p: { resists: 4, end: 0 }, g: { MANA: 0.5, regen: 2 } }, GROUPS);
    expect([both.weights, both.priorities]).toEqual(["1h112", "nnnnnnt0"]);
    expect(valuesOf({ p: {}, g: {} }, GROUPS)).toEqual({ weights: OWN, priorities: OWN_P });
  });

  it("leave a stat that the build does not weigh Normal, as the page keeps it", () => {
    const counted = [true, true, false, true, true, false, true, true];
    expect(valuesOf({ p: { mana: 2, haste: 4, resists: 4 }, g: {} }, GROUPS, counted).priorities).toBe("nnnnnntn");
    expect(valuesOf({ p: { mana: 2 }, g: {} }, GROUPS, counted)).toEqual({ weights: OWN, priorities: OWN_P });
  });

  it("make the same strings as the build's own maker for every preset of the committed file (a link of a preset is an ordinary weights link)", async () => {
    // (the python test of the same name runs this chunk over the committed file and holds it to presets.address_values; here the two literals of that test are held)
    const survive = valuesOf({ p: { hp: 2, ac: 2, atk: 0.5, haste: 0.5 }, g: {} }, GROUPS);
    expect(`?w=${survive.weights}&p=${survive.priorities}`).toBe("?w=11111&p=hhnlnlnn");
  });
});

describe("the file of the presets", () => {
  it("is read into presets with a set for each build, and a file that is not what the build writes is refused whole", () => {
    const list = parsePresets(FILE_TEXT);
    expect(list.map((preset) => preset.id)).toEqual(["balanced", "survive", "resists", "mana"]);
    expect([...list[2].sets.keys()]).toEqual(["tank", "shield", "melee"]);
    expect(list[2].sets.get("shield")).toEqual({ p: { resists: 2 }, g: {}, words: "resists x2" });
    const refuse = (mutate) => {
      const bad = structuredClone(FILE_TEXT);
      mutate(bad);
      expect(() => parsePresets(bad)).toThrow();
    };
    refuse((doc) => (doc.v = 2));
    refuse((doc) => (doc.presets = []));
    refuse((doc) => (doc.presets[1].sets.tank.p.charisma = 2));
    refuse((doc) => (doc.presets[1].sets.tank.p.hp = 3));
    refuse((doc) => (doc.presets[1].sets.tank.p.hp = 1));
    refuse((doc) => (doc.presets[1].sets.tank.g = { regen: 4 }));
    refuse((doc) => delete doc.presets[1].sets.tank.words);
    refuse((doc) => (doc.presets[2].id = "survive"));
    expect(FILE).toBe("/data/presets.json");
  });
});

// ---- what a choice gave up and gained --------------------------------------------------------------------------------------------

const before = { ac: 734, hp: 10683, mana: 4039, end: 9707, haste: 62, atk: 359, fr: 53, cr: 74, mr: 256, pr: 146, dr: 114, hpreg: 38, manareg: -3, endreg: 15 };

describe("what the totals changed by", () => {
  it("names the biggest change of a stat first, by its share of the stat, and puts what is gained and what is given up apart", () => {
    const after = { ...before, hp: before.hp + 361, mana: before.mana - 120, ac: before.ac - 8, atk: before.atk + 9 };
    const change = describeChange(before, after, words);
    expect(change.gains).toEqual(["+361 hit points", "+9 attack"]);
    expect(change.gives).toEqual(["−120 mana", "−8 armor class"]);
  });

  it("says the five resists as one part when they move by the same amount", () => {
    const after = { ...before, fr: 91, cr: 112, mr: 294, pr: 184, dr: 152 };
    expect(describeChange(before, after, words).gains).toEqual(["+38 to each resist"]);
  });

  it("says a range when the resists all move one way by different amounts, and each apart when they do not", () => {
    const up = { ...before, fr: 53 + 31, cr: 74 + 52, mr: 256 + 5, pr: 146 + 36, dr: 114 + 15 };
    expect(describeChange(before, up, words).gains).toEqual(["+5 to +52 on the five resists"]);
    const down = { ...before, fr: 53 - 42, cr: 74 - 1, mr: 256 - 42, pr: 146 - 63, dr: 114 - 84 };
    expect(describeChange(before, down, words).gives).toEqual(["−1 to −84 on the five resists"]);
    const mixed = { ...before, fr: 53 + 31, mr: 256 - 5 };
    const change = describeChange(before, mixed, words);
    expect(change.gains).toEqual(["+31 fire resist"]);
    expect(change.gives).toEqual(["−5 magic resist"]);
  });

  it("says haste as a percent and the regenerations by their names, and says nothing of a total that did not move", () => {
    const after = { ...before, haste: 70, hpreg: 47, manareg: 10 };
    const change = describeChange(before, after, words);
    expect(change.gains).toContain("+8% haste");
    expect(change.gains).toContain("+9 hit point regeneration");
    expect(change.gains).toContain("+13 mana regeneration");
    expect(describeChange(before, { ...before, hpreg: 40 }, words), "two points of regeneration are a rounding").toEqual({ gains: [], gives: [] });
    expect(describeChange(before, { ...before }, words)).toEqual({ gains: [], gives: [] });
  });

  it("is given the totals of the service's answer by the names of the shards (fire, cold, magic, poison and disease are fr, cr, mr, pr and dr there)", () => {
    expect(fromService({ ac: 1, hp: 2, fire: 3, cold: 4, magic: 5, poison: 6, disease: 7 })).toEqual({ ac: 1, hp: 2, fr: 3, cr: 4, mr: 5, pr: 6, dr: 7 });
  });

  it("says at most four of each", () => {
    const after = Object.fromEntries(Object.entries(before).map(([name, value]) => [name, value + 10]));
    const change = describeChange(before, after, words);
    expect(change.gains.length).toBeLessThanOrEqual(4);
  });
});

describe("the share of the balanced kit's value", () => {
  it("is a whole number from 10 and a tenth below, never over 100, and nothing for what is not a share", () => {
    expect(sharePercent(0.96)).toBe("96%");
    expect(sharePercent(0.998)).toBe("99.8%");
    expect(sharePercent(1.0002)).toBe("100%");
    expect(sharePercent(0.99996)).toBe("100%");
    expect(sharePercent(1.2)).toBe("100%");
    expect(sharePercent(0)).toBeNull();
    expect(sharePercent(Number.NaN)).toBeNull();
    expect(sharePercent(-1)).toBeNull();
  });
});

describe("the places that changed", () => {
  const key = (name) => (name === null ? null : { key: name });
  it("are the places whose item is not the balanced kit's, an empty place counting as a place", () => {
    const base = Array.from({ length: 22 }, (_, at) => key(`w${at}`));
    const answer = base.map((item) => (item === null ? null : { ...item }));
    answer[3] = key("w99");
    answer[21] = null;
    expect(changedPlaces(base, answer)).toEqual([3, 21]);
    expect(changedPlaces(base, base)).toEqual([]);
  });
});

describe("the result sentence", () => {
  it("says how many places differ, what the kit gains and gives up, and what it is worth against the balanced kit", () => {
    const change = { gains: ["+361 hit points"], gives: ["−120 mana"] };
    expect(resultText({ changed: 6, change, share: "99.8%", pending: false })).toBe(
      "6 slots differ from the balanced kit. It gains +361 hit points. It gives up −120 mana. Under the build's own weights it is worth 99.8% of the balanced kit.",
    );
    expect(resultText({ changed: 1, change: null, share: null, pending: true })).toBe("1 slot differs from the balanced kit. What it is worth under the build's own weights is being worked out.");
    expect(resultText({ changed: 2, change: { gains: [], gives: [] }, share: null, pending: false })).toBe("2 slots differ from the balanced kit. Its totals are the same.");
  });
});

// ---- the row ------------------------------------------------------------------------------------------------------------------------

/** A stand-in for the page: its view, the rows of Wear this, the role's own weights and the baseline, and what the row asked of it. */
function page({ role = "tank", weights = OWN, priorities = OWN_P, counted = null, base = "set", release = "data-2026-12-13", file = FILE_TEXT, hostAttributes = {} } = {}) {
  document.body.innerHTML = '<div id="presets"><details id="adjust"><summary>Adjust the weights yourself</summary></details></div><table><tbody id="kit">' + '<tr><th>Slot</th><td><span data-f="name">x</span></td></tr>'.repeat(22) + "</tbody></table>";
  for (const [name, value] of Object.entries(hostAttributes)) document.getElementById("presets").setAttribute(name, value);
  const state = { role, weights, priorities };
  const watchers = new Set();
  const calls = { choose: [], loadOwn: 0, announce: [], ownValue: [] };
  const baseKit = Array.from({ length: 22 }, (_, at) => ({ key: `w${at}` }));
  const env = {
    doc: document,
    win: window,
    load: vi.fn(async (url) => {
      expect(url).toBe("/data/presets.json");
      return structuredClone(file);
    }),
    release,
    groups: GROUPS,
    own: OWN,
    ownP: OWN_P,
    view: () => ({ race: "OGR", tier: 4, buffs: "own", setup: "dw", ev: "wiki", ...state }),
    onView: (callback) => {
      watchers.add(callback);
      return () => watchers.delete(callback);
    },
    choose: async (values, label) => {
      calls.choose.push({ values, label });
      Object.assign(state, values);
      for (const watcher of [...watchers]) watcher();
    },
    loadOwn: async () => {
      calls.loadOwn += 1;
    },
    counted: () => counted,
    baseline: () => (base === "set" ? { kit: baseKit, totals: before, value: 1000 } : null),
    rows: () => [...document.querySelectorAll("#kit tr")],
    ownValue: async (answer) => {
      calls.ownValue.push(answer);
      return 960;
    },
    announce: (text) => calls.announce.push(text),
    words,
  };
  return { env, state, calls, watchers, baseKit, host: document.getElementById("presets") };
}
const labels = () => [...document.querySelectorAll("#preset-set .seg-item")].filter((item) => !item.hidden).map((item) => item.textContent);
const checked = () => document.querySelector("#preset-set input:checked")?.value ?? null;
const choose = async (id) => {
  const input = document.getElementById(`preset-${id}`);
  input.checked = true;
  input.dispatchEvent(new Event("change", { bubbles: true }));
  await new Promise((resolve) => setTimeout(resolve, 0));
};
const answered = (base, change = {}) => ({ items: base.map((item, at) => (change[at] === undefined ? item : change[at])), tier: 11, value: 900, totals: { ac: 726, hp: 11044, mana: 3919, end: 9774, haste: 62, atk: 368, fire: 84, cold: 126, magic: 261, poison: 182, disease: 129, hpreg: 38, manareg: -3, endreg: 15 } });

describe("the row", () => {
  it("is drawn before the expander from the file, with Balanced checked and only the presets that the build is offered, and gives the room up to nothing: the container is marked ready", async () => {
    const t = page();
    const row = initPresets(t.host, t.env);
    await row.ready();
    expect(t.host.firstElementChild.id).toBe("preset-set");
    expect(t.host.lastElementChild.id).toBe("adjust");
    expect(t.host.hasAttribute("data-ready")).toBe(true);
    expect(labels()).toEqual(["Balanced", "Survive hard hits", "Hard-instance resists"]);
    expect(checked()).toBe("balanced");
    expect(document.querySelector("#preset-set legend").textContent).toBe("What should this kit be good at?");
    expect(document.getElementById("preset-says").textContent).toBe("The published kit.");
  });

  it("refuses a file of another release or one that is not the file, and draws nothing", async () => {
    const other = page({ release: "data-2099-01-01" });
    await expect(initPresets(other.host, other.env).ready()).rejects.toThrow();
    expect(other.host.querySelector("#preset-set")).toBeNull();
    expect(other.host.hasAttribute("data-ready")).toBe(false);
    const bad = page({ file: { v: 1, presets: [] } });
    await expect(initPresets(bad.host, bad.env).ready()).rejects.toThrow();
  });

  it("asks the page for the values of the preset chosen, after the role's own weights are read, and none of it for Balanced", async () => {
    const t = page();
    await initPresets(t.host, t.env).ready();
    await choose("survive");
    expect(t.calls.loadOwn).toBe(1);
    expect(t.calls.choose).toEqual([{ values: { weights: OWN, priorities: "hhnlnnnn" }, label: "Survive hard hits" }]);
    expect(checked()).toBe("survive");
    expect(document.getElementById("preset-says").textContent).toBe("Hit points and armor class count twice. It sets hit points x2, armor class x2, attack x0.5.");
    await choose("balanced");
    expect(t.calls.loadOwn).toBe(1);
    expect(t.calls.choose.at(-1)).toEqual({ values: { weights: OWN, priorities: OWN_P }, label: "Balanced" });
    expect(checked()).toBe("balanced");
  });

  it("uses the values of the build shown, the shield caster's own where the preset has them, and the sliders a preset sets as well", async () => {
    const t = page({ role: "shield" });
    await initPresets(t.host, t.env).ready();
    await choose("resists");
    expect(t.calls.choose.at(-1).values).toEqual({ weights: OWN, priorities: "nnnnnnhn" });
    const u = page({ role: "melee" });
    await initPresets(u.host, u.env).ready();
    await choose("resists");
    expect(u.calls.choose.at(-1).values).toEqual({ weights: "1111" + "2", priorities: "nnnnnntn" });
  });

  it("stands at the preset whose values the page shows, whatever way they came (an address, the sliders), and at none for values of the visitor's own", async () => {
    const t = page({ role: "tank", priorities: "hhnlnnnn" });
    await initPresets(t.host, t.env).ready();
    expect(checked()).toBe("survive");
    t.state.priorities = "hhhlnnnn";
    for (const watcher of t.watchers) watcher();
    expect(checked()).toBeNull();
    expect(document.getElementById("preset-says").textContent).toBe("Your own priorities, set under Adjust the weights yourself.");
    t.state.priorities = OWN_P;
    for (const watcher of t.watchers) watcher();
    expect(checked()).toBe("balanced");
  });

  it("matches a preset after the stats that the build does not weigh are made Normal, as the page makes them", async () => {
    const counted = [true, true, true, true, true, false, true, true]; // haste is not weighed
    const t = page({ role: "tank", priorities: "hhnlnnnn", counted });
    await initPresets(t.host, t.env).ready();
    expect(checked()).toBe("survive"); // (the preset's haste step is Normal for this build: "hhnlnlnn" and "hhnlnnnn" are the same choice)
  });

  it("hides a preset that the build shown is not offered, unless it is the one that stands, and shows it again for a build that has it", async () => {
    const t = page({ role: "tank", priorities: "hhnlnnnn" });
    await initPresets(t.host, t.env).ready();
    t.state.role = "melee";
    for (const watcher of t.watchers) watcher();
    expect(labels()).toEqual(["Balanced", "Hard-instance resists"]);
    expect(checked()).toBeNull();
    t.state.role = "shield";
    for (const watcher of t.watchers) watcher();
    expect(labels()).toEqual(["Balanced", "Survive hard hits", "Hard-instance resists", "More mana"]);
  });

  it("says that a preset changes nothing for a trio whose build does not weigh what it moves, and keeps it checked while the page shows the balanced values", async () => {
    const counted = [true, true, false, true, true, true, true, true]; // mana is not weighed
    const t = page({ role: "shield", counted });
    await initPresets(t.host, t.env).ready();
    await choose("mana");
    expect(t.calls.choose.at(-1).values).toEqual({ weights: OWN, priorities: OWN_P });
    expect(checked()).toBe("mana");
    expect(document.getElementById("preset-result").textContent).toBe("This changes nothing for this kit: this build does not weigh what the preset moves.");
    t.state.role = "tank";
    for (const watcher of t.watchers) watcher();
    expect(checked()).toBe("balanced");
    expect(document.getElementById("preset-result").textContent).toBe("");
  });

  it("goes with the view: the result and the marks of an answer are gone when the page draws another view", async () => {
    const t = page({ priorities: "hhnlnnnn" });
    const row = initPresets(t.host, t.env);
    await row.ready();
    row.solved(answered(t.baseKit, { 3: { key: "w99" } }));
    expect(document.querySelectorAll("tr[data-changed]")).toHaveLength(1);
    for (const watcher of t.watchers) watcher();
    expect(document.querySelectorAll("tr[data-changed]")).toHaveLength(0);
    expect(document.getElementById("preset-result").textContent).toBe("");
  });
});

describe("the result of an answer", () => {
  it("marks the places that changed with a word and an attribute, and says what the kit gave up and gained and what it is worth against the balanced kit", async () => {
    vi.useFakeTimers();
    try {
      const t = page({ priorities: "hhnlnnnn" });
      const row = initPresets(t.host, t.env);
      await row.ready();
      row.solved(answered(t.baseKit, { 3: { key: "w99" }, 11: { key: "w98" } }));
      const rows = [...document.querySelectorAll("#kit tr")];
      expect(rows.filter((node) => node.hasAttribute("data-changed"))).toEqual([rows[3], rows[11]]);
      expect(rows[3].querySelector(".kit-changed").textContent).toBe("changed");
      expect(rows[0].querySelector(".kit-changed")).toBeNull();
      const result = () => document.getElementById("preset-result").textContent;
      expect(result()).toContain("2 slots differ from the balanced kit.");
      expect(result()).toContain("+361 hit points");
      expect(result()).toContain("It gives up −120 mana");
      await vi.advanceTimersByTimeAsync(0);
      expect(t.calls.ownValue).toHaveLength(1);
      expect(result()).toContain("Under the build's own weights it is worth 96% of the balanced kit.");
      await vi.advanceTimersByTimeAsync(700);
      expect(t.calls.announce.at(-1)).toBe(result());
    } finally {
      vi.useRealTimers();
    }
  });

  it("says that no place changed when the answer is the balanced kit, and does not ask for its value", async () => {
    const t = page({ priorities: "hhnlnnnn" });
    const row = initPresets(t.host, t.env);
    await row.ready();
    row.solved(answered(t.baseKit));
    expect(document.getElementById("preset-result").textContent).toBe("This changes nothing for this kit: the balanced kit is already the best under these weights.");
    expect(t.calls.ownValue).toHaveLength(0);
    expect(document.querySelectorAll("tr[data-changed]")).toHaveLength(0);
  });

  it("says that there is no balanced kit to compare with where no shard has one, and marks nothing", async () => {
    const t = page({ priorities: "hhnlnnnn", base: "none" });
    const row = initPresets(t.host, t.env);
    await row.ready();
    row.solved(answered(t.baseKit, { 3: { key: "w99" } }));
    expect(document.getElementById("preset-result").textContent).toBe("The balanced kit of this view is not at hand, so no comparison is shown.");
    expect(document.querySelectorAll("tr[data-changed]")).toHaveLength(0);
  });

  it("says nothing for values that are no preset's, and nothing for Balanced", async () => {
    const t = page({ priorities: "hhhlnnnn" });
    const row = initPresets(t.host, t.env);
    await row.ready();
    row.solved(answered(t.baseKit, { 3: { key: "w99" } }));
    expect(document.getElementById("preset-result").textContent).toBe("");
    t.state.priorities = OWN_P;
    row.sync();
    row.solved(answered(t.baseKit, { 3: { key: "w99" } }));
    expect(document.getElementById("preset-result").textContent).toBe("");
  });

  it("goes without the share when the value cannot be had, and says the rest", async () => {
    const t = page({ priorities: "hhnlnnnn" });
    t.env.ownValue = async () => null;
    const row = initPresets(t.host, t.env);
    await row.ready();
    row.solved(answered(t.baseKit, { 3: { key: "w99" } }));
    await new Promise((resolve) => setTimeout(resolve, 0));
    const text = document.getElementById("preset-result").textContent;
    expect(text).toContain("1 slot differs from the balanced kit.");
    expect(text).not.toContain("being worked out");
    expect(text).not.toContain("Under the build's own weights");
  });

  it("does not draw a value that comes after the view moved on", async () => {
    const t = page({ priorities: "hhnlnnnn" });
    let finish;
    t.env.ownValue = () => new Promise((resolve) => (finish = resolve));
    const row = initPresets(t.host, t.env);
    await row.ready();
    row.solved(answered(t.baseKit, { 3: { key: "w99" } }));
    t.state.priorities = OWN_P;
    row.sync();
    await Promise.resolve();
    finish(960);
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(document.getElementById("preset-result").textContent).toBe("");
  });
});


// ---- the fix round: what the review found ----------------------------------------------------------------------------------------

import { PAIRS, RESISTS_FIRST_P } from "../pipeline/trioforge/site/static/ui/presets.js";
import { RESISTS_FIRST } from "../pipeline/trioforge/site/static/priorities.js";

describe("the places that swap order are not changed places", () => {
  const key = (name) => (name === null ? null : { key: name });
  const kit = (named) => Array.from({ length: 22 }, (_, at) => key(at in named ? named[at] : `w${at}`));
  it("holds the paired places to the page's own: the two ears, the two wrists, the two rings and the two Any places", () => {
    expect(PAIRS).toEqual([[2, 3], [8, 9], [11, 12], [18, 19]]);
  });

  it("counts a paired place whose item only moved to the other of the pair as unchanged: the canonical placement orders a pair by item, so a new item can shift the one that stayed", () => {
    const base = kit({ 2: "w200", 3: "w300" });
    const answer = kit({ 2: "w100", 3: "w200" }); // w300 went out, w100 came in, and w200 is now in the other ear
    expect(changedPlaces(base, answer)).toEqual([2]);
    expect(changedPlaces(base, kit({ 2: "w300", 3: "w200" })), "the same two items swapped").toEqual([]);
    expect(changedPlaces(kit({ 18: "w5", 19: "w5" }), kit({ 18: "w5", 19: "w6" })), "a lore-free pair that holds the same item twice").toEqual([19]);
  });

  it("marks the place that lost its item when a pair holds one item twice: a place that holds what it held is unchanged, the other is the change", () => {
    expect(changedPlaces(kit({ 8: "w1", 9: "w2" }), kit({ 8: "w2", 9: "w2" })), "the first wrist's item went, and the second's is worn in both").toEqual([8]);
    expect(changedPlaces(kit({ 8: "w1", 9: "w2" }), kit({ 8: "w1", 9: "w1" }))).toEqual([9]);
    expect(changedPlaces(kit({ 11: "w1", 12: null }), kit({ 11: null, 12: "w1" })), "an empty ring place is a place that can move too").toEqual([]);
  });

  it("still marks a place of a single-place group and an empty place by its own item", () => {
    expect(changedPlaces(kit({ 4: "w1" }), kit({ 4: null }))).toEqual([4]);
    expect(changedPlaces(kit({ 20: "w1", 21: "w2" }), kit({ 20: "w2", 21: "w1" })), "the two hands are not a pair: a main hand and an off hand differ").toEqual([20, 21]);
  });
});

describe("what the row says when the page can know that a preset changes nothing", () => {
  it("hides a preset that moves only mana on a trio with no mana pool, before any call, and still offers the others", async () => {
    const t = page({ role: "shield", hostAttributes: { "data-nomana": "" } });
    await initPresets(t.host, t.env).ready();
    expect(labels()).toEqual(["Balanced", "Survive hard hits", "Hard-instance resists"]);
    const u = page({ role: "shield" });
    await initPresets(u.host, u.env).ready();
    expect(labels()).toEqual(["Balanced", "Survive hard hits", "Hard-instance resists", "More mana"]);
  });

  it("hides the whole row, and gives up its room, for a build that is offered no choice but Balanced, and brings both back for a build that has one", async () => {
    const t = page({ role: "melee", hostAttributes: { "data-nomana": "" } }); // (in this file the Melee build has Balanced and Hard-instance resists: with no mana pool it still has the second)
    await initPresets(t.host, t.env).ready();
    expect(t.host.hasAttribute("data-bare")).toBe(false);
    const only = JSON.parse(JSON.stringify(FILE_TEXT));
    for (const preset of only.presets) if (preset.id !== "balanced") delete preset.sets.melee;
    const u = page({ role: "melee", file: only });
    await initPresets(u.host, u.env).ready();
    for (const id of ["preset-set", "preset-says", "preset-result"]) expect(document.getElementById(id).hidden).toBe(true);
    expect(u.host.hasAttribute("data-bare")).toBe(true);
    u.state.role = "tank";
    for (const watcher of u.watchers) watcher();
    for (const id of ["preset-set", "preset-says"]) expect(document.getElementById(id).hidden).toBe(false);
    expect(u.host.hasAttribute("data-bare")).toBe(false);
  });

  it("says that the kit changes nothing in the result line and says it aloud, when only the answer shows it", async () => {
    vi.useFakeTimers();
    try {
      const counted = [true, true, false, true, true, true, true, true];
      const t = page({ role: "shield", counted });
      await initPresets(t.host, t.env).ready();
      const input = document.getElementById("preset-mana");
      input.checked = true;
      input.dispatchEvent(new Event("change", { bubbles: true }));
      await vi.advanceTimersByTimeAsync(0);
      expect(document.getElementById("preset-result").textContent).toBe("This changes nothing for this kit: this build does not weigh what the preset moves.");
      expect(document.getElementById("preset-says").textContent, "no list of multipliers for a preset that moves nothing here").toBe("Mana counts twice.");
      await vi.advanceTimersByTimeAsync(700);
      expect(t.calls.announce.at(-1)).toBe("This changes nothing for this kit: this build does not weigh what the preset moves.");
    } finally {
      vi.useRealTimers();
    }
  });

  it("says the same of an answer that is the balanced kit, and says it aloud", async () => {
    vi.useFakeTimers();
    try {
      const t = page({ priorities: "hhnlnnnn" });
      const row = initPresets(t.host, t.env);
      await row.ready();
      row.solved(answered(t.baseKit));
      expect(document.getElementById("preset-result").textContent).toBe("This changes nothing for this kit: the balanced kit is already the best under these weights.");
      await vi.advanceTimersByTimeAsync(700);
      expect(t.calls.announce.at(-1)).toBe("This changes nothing for this kit: the balanced kit is already the best under these weights.");
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("what is said aloud", () => {
  it("says the line of a result whose value could not be had, and the line of no comparison", async () => {
    vi.useFakeTimers();
    try {
      const t = page({ priorities: "hhnlnnnn" });
      t.env.ownValue = async () => null;
      const row = initPresets(t.host, t.env);
      await row.ready();
      row.solved(answered(t.baseKit, { 3: { key: "w99" } }));
      await vi.advanceTimersByTimeAsync(700);
      expect(t.calls.announce.at(-1)).toBe(document.getElementById("preset-result").textContent);
      expect(t.calls.announce.at(-1)).toContain("1 slot differs");
      const u = page({ priorities: "hhnlnnnn", base: "none" });
      const second = initPresets(u.host, u.env);
      await second.ready();
      second.solved(answered(u.baseKit, { 3: { key: "w99" } }));
      await vi.advanceTimersByTimeAsync(700);
      expect(u.calls.announce.at(-1)).toBe("The balanced kit of this view is not at hand, so no comparison is shown.");
    } finally {
      vi.useRealTimers();
    }
  });

  it("says the value that failed to come after the first line, not before: a value that throws leaves the line as it is and says it", async () => {
    vi.useFakeTimers();
    try {
      const t = page({ priorities: "hhnlnnnn" });
      t.env.ownValue = async () => {
        throw new Error("the service refused");
      };
      const row = initPresets(t.host, t.env);
      await row.ready();
      row.solved(answered(t.baseKit, { 3: { key: "w99" } }));
      await vi.advanceTimersByTimeAsync(700);
      expect(t.calls.announce.length).toBeGreaterThan(0);
      expect(t.calls.announce.at(-1)).not.toContain("being worked out");
    } finally {
      vi.useRealTimers();
    }
  });
});

describe("the value of a kit is asked for once for each kit", () => {
  it("is kept with the answer: the same kit in the same view is not valued again", async () => {
    const t = page({ priorities: "hhnlnnnn" });
    const row = initPresets(t.host, t.env);
    await row.ready();
    row.solved(answered(t.baseKit, { 3: { key: "w99" } }));
    await new Promise((resolve) => setTimeout(resolve, 0));
    row.sync();
    row.solved(answered(t.baseKit, { 3: { key: "w99" } }));
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(t.calls.ownValue).toHaveLength(1);
    expect(document.getElementById("preset-result").textContent).toContain("worth 96% of the balanced kit");
    row.sync();
    row.solved(answered(t.baseKit, { 3: { key: "w98" } }));
    await new Promise((resolve) => setTimeout(resolve, 0));
    expect(t.calls.ownValue, "another kit is another value").toHaveLength(2);
  });
});

describe("the words under the row", () => {
  it("name the control that sets the values: the priorities under the expander, the sliders under Assumptions", async () => {
    const own = "Your own priorities, set under Adjust the weights yourself.";
    const t = page({ priorities: "hhhlnnnn" });
    await initPresets(t.host, t.env).ready();
    expect(document.getElementById("preset-says").textContent).toBe(own);
    t.state.priorities = OWN_P;
    t.state.weights = "1h111";
    for (const watcher of t.watchers) watcher();
    expect(document.getElementById("preset-says").textContent).toBe("Your own slider positions, set under Assumptions, Weights.");
    t.state.priorities = "hhhlnnnn";
    for (const watcher of t.watchers) watcher();
    expect(document.getElementById("preset-says").textContent).toBe("Your own priorities and slider positions: the priorities are under Adjust the weights yourself, the sliders under Assumptions, Weights.");
  });

  it("say the button Resists first for what it is, and keep its value the page script's", async () => {
    expect(RESISTS_FIRST_P).toBe(RESISTS_FIRST);
    const t = page({ priorities: RESISTS_FIRST });
    await initPresets(t.host, t.env).ready();
    expect(document.getElementById("preset-says").textContent).toBe("Resists first, from the button under Adjust the weights yourself: resists at Top and armor class at Low.");
    expect(checked()).toBeNull();
  });
});

describe("the rows that changed", () => {
  it("carry the word beside the name of the item, in no text of their own, and the word does not pile up over the choices", async () => {
    const t = page({ priorities: "hhnlnnnn" });
    const row = initPresets(t.host, t.env);
    await row.ready();
    for (let again = 0; again < 3; again += 1) {
      row.sync();
      row.solved(answered(t.baseKit, { 3: { key: "w99" } }));
    }
    const cell = document.querySelectorAll("#kit tr")[3].querySelector("td");
    expect(cell.querySelector('[data-f="name"]').nextElementSibling.className).toBe("kit-changed");
    expect(cell.querySelectorAll(".kit-changed")).toHaveLength(1);
    expect([...cell.childNodes].filter((node) => node.nodeType === 3 && node.textContent.trim() === "")).toHaveLength(0);
  });
});

describe("the room of the row", () => {
  it("is kept for the result from the click on, and given up when Balanced is chosen or when a view moves on with no preset standing", async () => {
    const t = page();
    await initPresets(t.host, t.env).ready();
    await choose("survive");
    expect(t.host.hasAttribute("data-chosen")).toBe(true);
    await choose("balanced");
    expect(t.host.hasAttribute("data-chosen")).toBe(false);
    await choose("survive");
    t.state.priorities = "hhhlnnnn";
    for (const watcher of t.watchers) watcher();
    expect(t.host.hasAttribute("data-chosen"), "values of the visitor's own stand: the room goes with the result").toBe(false);
  });

  it("is kept from the start for a page opened on a preset, as the stylesheet keeps it from the first paint", async () => {
    const t = page({ priorities: "hhnlnnnn" });
    await initPresets(t.host, t.env).ready();
    expect(t.host.hasAttribute("data-chosen")).toBe(true);
  });
});

describe("the headline share of the balanced kit's value", () => {
  /** The balanced kit is worth 1000 in the stand-in page (`baseline().value`); what the answered kit is worth under the build's own weights is given, and the share said is worked out here by hand: value / 1000. */
  const said = async (worth) => {
    const t = page({ priorities: "hhnlnnnn" });
    t.env.ownValue = async () => worth;
    const row = initPresets(t.host, t.env);
    await row.ready();
    row.solved(answered(t.baseKit, { 3: { key: "w99" } }));
    await new Promise((resolve) => setTimeout(resolve, 0));
    return document.getElementById("preset-result").textContent.match(/it is worth (\S+) of the balanced kit/)?.[1] ?? null;
  };

  it("is the kit's value over the balanced kit's, by hand: 1000 of 1000 is 100%, 960 is 96%, 998 is 99.8%, 904 is 90.4%, 87.5 is 8.8%", async () => {
    expect(await said(1000)).toBe("100%");
    expect(await said(960)).toBe("96%");
    expect(await said(998)).toBe("99.8%");
    expect(await said(904)).toBe("90.4%");
    expect(await said(87.5)).toBe("8.8%");
  });

  it("is never over 100%, and is not said for a value that is no number or is not above 0", async () => {
    expect(await said(1500)).toBe("100%");
    expect(await said(0)).toBeNull();
    expect(await said(null)).toBeNull();
  });
});
