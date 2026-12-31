// The matcher of the search of the whole site (static/ui/searchcore.js): the index made ready, and the answer to what is typed. No page is needed: the matcher touches none. The reader of the classes a query names is the one the
// page script gives it (picker.js `readQuery` with the nicknames of classwords.js), so the trios are asked with the same reader as in the page.

import { describe, expect, it } from "vitest";
import { ALIASES } from "../pipeline/trioforge/site/static/classwords.js";
import { readQuery } from "../pipeline/trioforge/site/static/picker.js";
import { MOST_UNDER_THE_BOX, fold, isHidden, prepare, search, slugOf } from "../pipeline/trioforge/site/static/ui/searchcore.js";

const CLASSES = [
  ["WAR", "Warrior"], ["CLR", "Cleric"], ["PAL", "Paladin"], ["RNG", "Ranger"], ["SHD", "Shadow Knight"], ["DRU", "Druid"], ["MNK", "Monk"], ["BRD", "Bard"],
  ["ROG", "Rogue"], ["SHM", "Shaman"], ["NEC", "Necromancer"], ["WIZ", "Wizard"], ["MAG", "Magician"], ["ENC", "Enchanter"], ["BST", "Beastlord"], ["BER", "Berserker"],
]; // prettier-ignore

/** The index as the build writes it, for a few items, zones and creatures (the names are invented). */
const RAW = {
  v: 1,
  release: "data-2026-12-12",
  license: "CC BY-SA 4.0",
  attribution: "x",
  classes: CLASSES,
  trios: ["clr-shd-shm", "pal-mnk-ber", "pal-shd-ber", "mnk-shm-ber"],
  slots: ["Head", "Main hand", "Main hand, Off hand", "Wrist"],
  items: [
    ["Bracer of the Iron Oath", "w101", 3],
    ["Crown of Rile", "w102", 0],
    ["Crown of the Tribunal", "w103", 0, 1],
    ["Crowned Bracer", "w104", 3],
    ["Ferryman's Pike", "w105", 1],
    ["Lion-tooth Pendant", "w106", 0],
    ["Monk's Wristband", "w107", 3],
    ["Staff of the Mountain", "w108", 2],
    ["Staff of the Tribunal", "w109", 2, 1],
  ],
  zones: [
    ["Befallen", ["a keeper", "the Warden of Befallen"]],
    ["Plane of Hate", ["Innoruuk", "a wraith"], 0, [1]],
    ["Tribunal Vale", ["the Tribunal Warden"], 1],
    ["Veeshan's Peak", ["Phara Dar", ["Dragoon V`Lask", "dragoon-v-lask"]]],
  ],
};

const prepared = prepare(RAW);
const readClasses = (query, classes) => readQuery(query, classes, ALIASES, { prefixes: true, final: true });
const ask = (query, options = {}) => search(prepared, query, { readClasses, ...options });
const labels = (result, kind) => (result.groups.find((group) => group.kind === kind)?.entries ?? []).map((entry) => entry.label);
const kinds = (result) => result.groups.map((group) => group.kind);

describe("the folding of a name (the rule of search.py)", () => {
  it.each([
    ["Crown of Rile", "crown of rile"],
    ["Veeshan's Peak", "veeshans peak"],
    ["Veeshan’s Peak", "veeshans peak"],
    ["Lion-tooth Pendant", "lion tooth pendant"],
    ["  Spaced   Out  ", "spaced out"],
    ["Café Mug", "cafe mug"],
    ["The `Lord`", "the lord"],
    ["M\u00b4nyl", "mnyl"], // (the acute accent is written for an apostrophe: it is no break between words)
    ["<b>x</b>", "b x b"],
  ])("%s is %s", (name, folded) => {
    expect(fold(name)).toBe(folded);
  });

  it("is empty for what has no letter or digit, and takes anything that is not text", () => {
    for (const nothing of ["", "   ", "---", "'", undefined, null]) expect(fold(nothing)).toBe("");
    expect(fold(12)).toBe("12");
  });
});

describe("the address part of a name (the rule of slugs.py)", () => {
  it.each([
    ["Plane of Hate", "plane-of-hate"],
    ["Veeshan's Peak", "veeshan-s-peak"],
    ["Cazic-Thule", "cazic-thule"],
    ["Howling Stones (Charasis)", "howling-stones-charasis"],
    ["a keeper", "a-keeper"],
    ["Dragoon V`Lask", "dragoon-v-lask"],
    ["--x--", "x"],
  ])("%s is %s", (name, slug) => {
    expect(slugOf(name)).toBe(slug);
  });
});

describe("the index made ready", () => {
  it("has the answers of every kind, each with the address it goes to", () => {
    const pike = prepared.items.find((item) => item.label === "Ferryman's Pike");
    expect(pike).toMatchObject({ meta: "Main hand", href: "/item/w105/", spoiler: false });
    expect(prepared.zones.map((zone) => zone.href)).toEqual(["/zone/befallen/", "/zone/plane-of-hate/", "/zone/tribunal-vale/", "/zone/veeshan-s-peak/"]);
    const creature = prepared.creatures.find((one) => one.label === "a keeper");
    expect(creature).toMatchObject({ meta: "Befallen", href: "/zone/befallen/#c-a-keeper" });
    expect(prepared.creatures.find((one) => one.label === "Dragoon V`Lask").href).toBe("/zone/veeshan-s-peak/#c-dragoon-v-lask"); // (a name that carries its own address part)
    expect(prepared.trios.map((trio) => trio.label)).toEqual(["Cleric / Shadow Knight / Shaman", "Paladin / Monk / Berserker", "Paladin / Shadow Knight / Berserker", "Monk / Shaman / Berserker"]);
  });

  it("marks the answers the spoiler filter hides: a new item, a zone that only new items drop in, a creature only they drop", () => {
    expect(prepared.items.filter((item) => item.spoiler).map((item) => item.label)).toEqual(["Crown of the Tribunal", "Staff of the Tribunal"]);
    expect(prepared.zones.filter((zone) => zone.spoiler).map((zone) => zone.label)).toEqual(["Tribunal Vale"]);
    expect(prepared.creatures.filter((one) => one.spoiler).map((one) => one.label)).toEqual(["a wraith", "the Tribunal Warden"]);
  });

  it("refuses an index that is not one it reads, and an entry that no page could draw", () => {
    const wrong = [
      null, 5, {}, { ...RAW, v: 2 }, { ...RAW, items: "x" }, { ...RAW, classes: [["pal", "Paladin"]] }, { ...RAW, trios: ["pal-mnk"] }, { ...RAW, trios: ["pal-mnk-xxx"] },
      { ...RAW, items: [["Name", "../x", 0]] }, { ...RAW, items: [["Name", "w1", 9]] }, { ...RAW, items: [["x".repeat(500), "w1", 0]] }, { ...RAW, zones: [["Zone"]] },
      { ...RAW, zones: [["???", []]] }, { ...RAW, zones: [[["Zone", "Bad Slug"], []]] },
    ]; // prettier-ignore
    for (const document of wrong) expect(() => prepare(document), JSON.stringify(document)?.slice(0, 80)).toThrow(/search index/);
  });
});

describe("items: the words in any order, each the start of a word, the case and the apostrophes ignored", () => {
  it("finds an item by some of its words in any order", () => {
    expect(labels(ask("crown rile"), "items")).toEqual(["Crown of Rile"]);
    expect(labels(ask("rile crown"), "items")).toEqual(["Crown of Rile"]);
    expect(labels(ask("CROWN OF RILE"), "items")).toEqual(["Crown of Rile"]);
    expect(labels(ask("  crown   rile  "), "items")).toEqual(["Crown of Rile"]);
  });

  it("takes a start of each word", () => {
    expect(labels(ask("cro ri"), "items")).toEqual(["Crown of Rile"]);
    expect(labels(ask("brac iro"), "items")).toEqual(["Bracer of the Iron Oath"]);
    expect(labels(ask("tooth"), "items")).toEqual(["Lion-tooth Pendant"]);
    expect(labels(ask("lion tooth"), "items")).toEqual(["Lion-tooth Pendant"]);
  });

  it("does not take a middle or an end of a word", () => {
    expect(labels(ask("rown"), "items")).toEqual([]);
    expect(labels(ask("ile"), "items")).toEqual([]);
  });

  it("ignores apostrophes and the curved ones", () => {
    for (const typed of ["ferrymans", "ferryman's", "ferryman’s", "ferrymans pike", "Ferryman`s"]) expect(labels(ask(typed), "items"), typed).toEqual(["Ferryman's Pike"]);
    expect(labels(ask("monks"), "items")).toEqual(["Monk's Wristband"]);
  });

  it("wants every word to match, and finds nothing when one does not", () => {
    expect(labels(ask("crown zzz"), "items")).toEqual([]);
    expect(ask("zzzz").total).toBe(0);
    expect(ask("zzzz").groups).toEqual([]);
    expect(ask("crown zzz").clear).toBeNull();
  });

  it("looks for an item from two characters, and for nothing from fewer", () => {
    expect(labels(ask("cr"), "items").length).toBeGreaterThan(0);
    expect(ask("c").total).toBe(0);
    expect(ask("").total).toBe(0);
    expect(ask("   ").groups).toEqual([]);
    expect(ask(undefined).total).toBe(0);
  });

  it("puts the best first: the name, then names that begin with it, then the words in the order typed, then the shortest", () => {
    expect(labels(ask("crown"), "items")).toEqual(["Crown of Rile", "Crowned Bracer", "Crown of the Tribunal"]); // (all three begin with it: the shortest name first)
    expect(labels(ask("crown of rile"), "items")[0]).toBe("Crown of Rile");
    expect(labels(ask("bracer"), "items")).toEqual(["Bracer of the Iron Oath", "Crowned Bracer"]); // (the one whose name begins with it comes before the one that has it as its last word)
    expect(labels(ask("staff mountain"), "items")).toEqual(["Staff of the Mountain"]);
  });

  it("says each item with its slot and the address of its page", () => {
    const [entry] = ask("ferrymans").groups[0].entries;
    expect(entry).toMatchObject({ kind: "items", label: "Ferryman's Pike", meta: "Main hand", href: "/item/w105/" });
  });

  it("takes only as many characters as the box takes, and any text", () => {
    expect(() => ask("a".repeat(100000))).not.toThrow();
    expect(ask("x".repeat(5000)).query.length).toBe(200);
    expect(ask("<img src=x onerror=alert(1)>").total).toBe(0);
  });
});

describe("zones and creatures", () => {
  it("finds a zone by its words, and a creature with the zone it is in", () => {
    expect(labels(ask("befallen"), "zones")).toEqual(["Befallen"]);
    expect(ask("hate").groups.find((group) => group.kind === "zones").entries[0].href).toBe("/zone/plane-of-hate/");
    const keeper = ask("keeper").groups.find((group) => group.kind === "creatures").entries[0];
    expect(keeper).toMatchObject({ label: "a keeper", meta: "Befallen", href: "/zone/befallen/#c-a-keeper" });
    expect(labels(ask("veeshans"), "zones")).toEqual(["Veeshan's Peak"]);
    expect(labels(ask("vlask"), "creatures")).toEqual(["Dragoon V`Lask"]);
  });

  it("has the groups in the order Trios, Items, Zones, Creatures, and only the ones that have an answer", () => {
    const result = ask("monk");
    expect(kinds(result)).toEqual(["trios", "items"]);
    expect(kinds(ask("tribunal", { hideNew: true }))).toEqual([]);
    expect(kinds(ask("tribunal"))).toEqual(["items", "zones", "creatures"]);
  });
});

describe("trios: three classes in any order, by code, name, nickname or the start of a name", () => {
  const trioOf = (query, options) => labels(ask(query, options), "trios");

  it("finds the trio of three classes in any order", () => {
    for (const typed of ["pal mnk ber", "ber mnk pal", "paladin monk berserker", "Berserker, Monk and Paladin", "PAL/MNK/BER"]) expect(trioOf(typed), typed).toEqual(["Paladin / Monk / Berserker"]);
  });

  it("takes the nicknames of the players", () => {
    for (const typed of ["sk pally zerk", "zerker pally sk", "pally shd bers", "pal sk zerk", "shadow knight pally berserker"]) {
      const result = ask(typed);
      expect(labels(result, "trios"), typed).toEqual(["Paladin / Shadow Knight / Berserker"]);
      expect(result.clear, typed).toMatchObject({ href: "/trio/pal-shd-ber/" });
    }
    expect(trioOf("shammy monk bers")).toEqual(["Monk / Shaman / Berserker"]);
  });

  it("takes the start of a name when it is the start of one class only", () => {
    expect(trioOf("pala mon berserk")).toEqual(["Paladin / Monk / Berserker"]);
    expect(trioOf("shad pal zer")).toEqual(["Paladin / Shadow Knight / Berserker"]);
    expect(trioOf("clerc shad shamm")).toEqual([]); // (a word that is the start of nothing is no class)
    expect(trioOf("sha pal ber")).toEqual([]); // ("sha" starts a Shaman and a Shadow Knight: it is neither, and the trio is not guessed)
  });

  it("offers the trios that have the classes named, when fewer than three are", () => {
    expect(trioOf("pal")).toEqual(["Paladin / Monk / Berserker", "Paladin / Shadow Knight / Berserker"]);
    expect(trioOf("pal ber")).toEqual(["Paladin / Monk / Berserker", "Paladin / Shadow Knight / Berserker"]);
    expect(trioOf("sk pal")).toEqual(["Paladin / Shadow Knight / Berserker"]);
    expect(trioOf("mnk shm")).toEqual(["Monk / Shaman / Berserker"]);
  });

  it("offers no trio for a word that is no class, and none for more than three classes", () => {
    expect(trioOf("pal mnk zzz")).toEqual([]);
    expect(trioOf("pal mnk ber war")).toEqual([]);
    expect(trioOf("crown")).toEqual([]);
    expect(kinds(ask("the"))).toEqual(["items", "creatures"]); // ("the" only joins classes: it names none, and is a word of items and creatures)
  });

  it("offers no trio when a word of the query has a digit or a letter outside a to z, which the reader of the classes would drop", () => {
    for (const typed of ["pal mnk ber 2", "war \u00e9", "monk 2", "pal mnk ber \u4e2d"]) {
      expect(trioOf(typed), typed).toEqual([]);
      expect(ask(typed).clear, typed).toBeNull();
    }
  });

  it("offers only a trio of the build, and says that another is coming soon", () => {
    const result = ask("pal mnk rog");
    expect(result.groups).toEqual([]);
    expect(result.soon).toBe("Paladin / Monk / Rogue");
    expect(ask("pal mnk ber").soon).toBe("");
    expect(search(prepared, "pal mnk ber", {}).groups).toEqual([]); // (with no reader of the classes no trio is offered)
  });

  it("is the one clear answer when three classes name it", () => {
    expect(ask("ber pally mnk").clear).toMatchObject({ kind: "trios", href: "/trio/pal-mnk-ber/" });
  });
});

describe("the one clear answer, which Enter goes to when none is chosen", () => {
  it("is the only answer there is", () => {
    expect(ask("ferryman").clear).toMatchObject({ href: "/item/w105/" });
    expect(ask("hate").clear).toMatchObject({ href: "/zone/plane-of-hate/" });
    expect(ask("innoruuk").clear).toMatchObject({ href: "/zone/plane-of-hate/#c-innoruuk" });
  });

  it("is the item, zone or creature that has the name typed, when it is the one", () => {
    expect(ask("Crown of Rile").clear).toMatchObject({ href: "/item/w102/" });
    expect(ask("crown").clear).toBeNull(); // (more than one answer, and none has the name "crown")
    expect(ask("befallen").clear).toMatchObject({ href: "/zone/befallen/" });
  });

  it("is none when there are several answers and none is the name", () => {
    expect(ask("staff").clear).toBeNull();
    expect(ask("bracer").clear).toBeNull();
  });
});

describe("how many, and how many are shown", () => {
  const many = prepare({
    ...RAW,
    items: Array.from({ length: 30 }, (_, at) => [`Ring ${at}`, `w${200 + at}`, 0]),
  });

  it("shows the best eight of a group and counts the rest", () => {
    const result = search(many, "ring", {});
    const [group] = result.groups;
    expect(MOST_UNDER_THE_BOX).toBe(8);
    expect(group).toMatchObject({ kind: "items", total: 30, more: 22 });
    expect(group.entries).toHaveLength(8);
    expect(result.total).toBe(30);
  });

  it("shows as many as the page asks for", () => {
    const [group] = search(many, "ring", { limit: 200 }).groups;
    expect(group.entries).toHaveLength(30);
    expect(group.more).toBe(0);
    expect(search(many, "ring", { limit: 10 }).groups[0].entries).toHaveLength(10);
  });
});

describe("the spoiler filter", () => {
  it("is one rule: an answer the index marks is hidden while the filter is on, and an answer it does not mark never is", () => {
    expect(isHidden({ spoiler: true }, true)).toBe(true);
    expect(isHidden({ spoiler: true }, false)).toBe(false);
    expect(isHidden({ spoiler: false }, true)).toBe(false);
    expect(isHidden({}, true)).toBe(false);
    expect(isHidden({ spoiler: true }, undefined)).toBe(false);
    expect(isHidden({ spoiler: true }, "yes")).toBe(false); // (only the filter being on says so)
  });

  it("finds a new item while the filter is off, and does not name, count or find it while it is on", () => {
    expect(labels(ask("tribunal"), "items")).toEqual(["Crown of the Tribunal", "Staff of the Tribunal"]);
    const hidden = ask("tribunal", { hideNew: true });
    expect(hidden.total).toBe(0);
    expect(JSON.stringify(hidden)).not.toMatch(/Tribunal/);
    expect(labels(ask("crown", { hideNew: true }), "items")).toEqual(["Crown of Rile", "Crowned Bracer"]);
  });

  it("hides a zone that only new items drop in with its creatures, and a creature only they drop, and keeps the rest of a zone", () => {
    expect(labels(ask("tribunal"), "zones")).toEqual(["Tribunal Vale"]);
    expect(labels(ask("warden"), "creatures")).toEqual(["the Tribunal Warden", "the Warden of Befallen"]);
    expect(labels(ask("warden", { hideNew: true }), "creatures")).toEqual(["the Warden of Befallen"]);
    expect(labels(ask("wraith"), "creatures")).toEqual(["a wraith"]);
    expect(labels(ask("wraith", { hideNew: true }), "creatures")).toEqual([]);
    expect(labels(ask("plane", { hideNew: true }), "zones")).toEqual(["Plane of Hate"]);
  });

  it("makes a clear answer of what is left: the only answer that is not hidden", () => {
    expect(ask("staff").clear).toBeNull();
    expect(ask("staff", { hideNew: true }).clear).toMatchObject({ href: "/item/w108/" });
  });

  it("leaves the trios alone", () => {
    expect(labels(ask("pal mnk ber", { hideNew: true }), "trios")).toEqual(["Paladin / Monk / Berserker"]);
  });
});
