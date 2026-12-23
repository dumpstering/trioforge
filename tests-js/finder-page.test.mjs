// @vitest-environment jsdom
//
// The trio finder (static/ui/finder.js) run in jsdom against the page the generator writes (tests-js/contract/finder-main.html, which pipeline/tests/test_site_trios.py checks against the
// templates), with a table made up here. A visitor ticks what a trio must do and the classes it must contain, and sees only the trios that do it, with the class that does each thing named under
// the trio; picks an order and sees the gear number it is of; and the choice is in the address, so that a view can be shared. A table that cannot be had leaves the page as it was.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { beforeEach, describe, expect, it } from "vitest";
import { initFinder } from "../pipeline/trioforge/site/static/ui/finder.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const MAIN = readFileSync(resolve(HERE, "contract/finder-main.html"), "utf8");

const CODES = ["WAR", "CLR", "PAL", "RNG", "SHD", "DRU", "MNK", "BRD", "ROG", "SHM", "NEC", "WIZ", "MAG", "ENC", "BST", "BER"];
const NAMES = ["Warrior", "Cleric", "Paladin", "Ranger", "Shadow Knight", "Druid", "Monk", "Bard", "Rogue", "Shaman", "Necromancer", "Wizard", "Magician", "Enchanter", "Beastlord", "Berserker"];
const CHECKED = new Set(["CLR", "ENC", "SHD", "BRD"]);
const has = (value, ...evidence) => [value, 0, evidence];

/** The cells of the classes the four trios of the page are made of: who heals, who slows, who feigns death. */
const CELLS = Object.fromEntries(CODES.map((code) => [code, {}]));
CELLS.PAL = { heal_single: has(600, ["Superior Healing", 46]), slow: 0, feign_death: 0 };
CELLS.MNK = { heal_single: 0, slow: 0, feign_death: has(200, ["Feign Death", null, 200]) };
CELLS.BER = { heal_single: 0, slow: 0, feign_death: 0 };
CELLS.SHD = { heal_single: 0, slow: 0, feign_death: has(null, ["Feign Death", 24]) };
CELLS.NEC = { heal_single: 0, slow: has(65, ["Scent of Dusk", 12]), feign_death: has(null, ["Feign Death", 16]) };
CELLS.SHM = { heal_single: has(700, ["Healing Wave", 44]), slow: has(75, ["Togor's Insects", 38]), feign_death: 0 };
CELLS.WAR = { heal_single: 0, slow: 0, feign_death: 0 };
CELLS.CLR = { heal_single: has(801, ["Healing Light", 45]), slow: 0, feign_death: 0 };
CELLS.ENC = { heal_single: 0, slow: has(65, ["Shiftless Deeds", 43]), feign_death: 0 };

function table(trios) {
  return {
    v: 1,
    tier: 11,
    classes: CODES.map((code, index) => [code, NAMES[index], CHECKED.has(code) ? 1 : 0]),
    caps: [
      ["heal_single", "Healing", "Heals other players", "up to {value} hit points", "a heal"],
      ["slow", "Debuffs", "Slows an enemy", "by {value} percent", "a slow"],
      ["feign_death", "Travel", "Feigns death", null, "feign death"],
    ],
    cells: CELLS,
    filters: [
      ["heal-500", "Heals other players for 500 or more", "heals", [["heal_single", 500, 0]]],
      ["slow-60", "Slows enemies by 60 percent or more", "slow", [["slow", 60, 0]]],
      ["feign", "Feigns death", "feign death", [["feign_death", null, 0]]],
    ],
    sorts: [["name", "Name"], ["tank-hp", "Hit points of the best Tank kit at +11"], ["tank-ac", "Armour class of the best Tank kit at +11"], ["melee-atk", "Attack of the best Melee damage kit at +11"], ["caster-mana", "Mana of the best Caster kit at +11"]],
    trios,
  };
}

// slug, tank hit points, tank armour class, melee attack, caster mana (the page lists the trios by their addresses, which is how the build sorts them)
const TRIOS = [
  ["pal-mnk-ber", 3000, 1400, 500, null],
  ["pal-shd-nec", 3400, 1300, null, 2000],
  ["pal-shd-shm", 3400, 1250, 450, 2600],
  ["war-clr-enc", 2500, 1500, 400, 3000],
];
const ORDER = ["pal-mnk-ber", "pal-shd-nec", "pal-shd-shm", "war-clr-enc"];
/** The controls this table knows (the page has a checkbox for every filter of the real table; the others stay disabled here). */
const KNOWN = ["need-heal-500", "need-slow-60", "need-feign", ...CODES.map((code) => `has-${code}`), "finder-sort", "finder-clear"];

const replying = (document, ok = true) => async (url) => {
  replying.asked.push(url);
  return { ok, json: async () => document };
};
replying.asked = [];

const list = () => [...document.querySelectorAll("#finder-list li")];
const shown = () => list().filter((item) => !item.hidden).map((item) => item.querySelector("a").getAttribute("href").split("/")[2]);
const meta = (slug) => document.querySelector(`#finder-list a[href="/trio/${slug}/"]`).parentElement.querySelector(".meta");
const status = () => document.getElementById("finder-status").textContent;
const box = (id) => document.getElementById(id);

function choose(...ids) {
  for (const id of ids) box(id).checked = !box(id).checked;
  box(ids[0]).dispatchEvent(new Event("change", { bubbles: true }));
}

function pick(value) {
  box("finder-sort").value = value;
  box("finder-sort").dispatchEvent(new Event("change", { bubbles: true }));
}

async function open(search = "", reply = replying(table(TRIOS))) {
  document.body.innerHTML = MAIN;
  window.history.replaceState(null, "", `/trios/${search}`);
  replying.asked = [];
  await initFinder({ document, window, fetch: reply });
}

beforeEach(() => {
  document.body.innerHTML = "";
});

describe("the page before its table is in", () => {
  it("lists every trio, with every control disabled, as the page without a script does", () => {
    document.body.innerHTML = MAIN;
    expect(list()).toHaveLength(4);
    expect(status()).toBe("4 trios");
    for (const control of document.querySelectorAll("#finder-form input, #finder-form select, #finder-form button")) expect(control.disabled, control.id).toBe(true);
    expect(document.querySelectorAll("#finder-form input")).toHaveLength(15 + 16);
  });
});

describe("the page with its table", () => {
  it("fetches the one file the page names, enables the controls and shows every trio", async () => {
    await open();
    expect(replying.asked).toEqual(["/data/trios.json"]);
    for (const id of KNOWN) expect(box(id).disabled, id).toBe(false);
    expect(shown()).toEqual(ORDER);
    expect(status()).toBe("4 trios");
    expect(document.querySelectorAll(".meta")).toHaveLength(0); // (nothing is chosen: no trio has a line)
    expect(window.location.search).toBe("");
  });

  it("shows only the trios that pass every filter, names the class that does each thing, and says how many", async () => {
    await open();
    choose("need-slow-60");
    expect(shown()).toEqual(["pal-shd-nec", "pal-shd-shm", "war-clr-enc"]);
    expect(status()).toBe("3 of 4 trios");
    choose("need-heal-500");
    expect(shown()).toEqual(["pal-shd-nec", "pal-shd-shm", "war-clr-enc"]); // (the Paladin heals; the Cleric heals)
    choose("need-feign");
    expect(shown()).toEqual(["pal-shd-nec", "pal-shd-shm"]);
    expect(status()).toBe("2 of 4 trios");
    expect(meta("pal-shd-shm").textContent).toBe("heals: Paladin* (not yet double-checked), Shaman* (not yet double-checked) · slow: Shaman* (not yet double-checked) · feign death: Shadow Knight");
    expect(window.location.search).toBe("?need=heal-500,slow-60,feign");
  });

  it("marks a class that is not yet double-checked with a star for the eye and words for the ear", async () => {
    await open();
    choose("need-feign");
    const line = meta("pal-shd-nec");
    expect(line.querySelectorAll(".mark")).toHaveLength(1); // (the Necromancer; the Shadow Knight has been checked)
    expect(line.querySelector(".mark").getAttribute("aria-hidden")).toBe("true");
    expect(line.querySelector(".mark").textContent).toBe("*");
    expect(line.querySelector(".sr-only").textContent).toBe(" (not yet double-checked)");
  });

  it("shows only the trios that contain every class asked for", async () => {
    await open();
    choose("has-PAL");
    expect(shown()).toEqual(["pal-mnk-ber", "pal-shd-nec", "pal-shd-shm"]);
    choose("has-SHD");
    expect(shown()).toEqual(["pal-shd-nec", "pal-shd-shm"]);
    choose("has-WAR");
    expect(shown()).toEqual([]);
    expect(status()).toBe("No trio does all of that. Take one of the filters off.");
    expect(window.location.search).toBe("?has=war,pal,shd");
  });

  it("sorts by a gear number, most first, a trio with none last and the trios that tie in the order of the page, and names what the number is of", async () => {
    await open();
    pick("tank-hp");
    expect(list().map((item) => item.querySelector("a").getAttribute("href").split("/")[2])).toEqual(["pal-shd-nec", "pal-shd-shm", "pal-mnk-ber", "war-clr-enc"]); // (the two that tie keep the order of the page)
    expect(meta("pal-shd-nec").textContent).toBe("Hit points of the best Tank kit at +11: 3,400");
    pick("melee-atk");
    expect(list().map((item) => item.querySelector("a").getAttribute("href").split("/")[2])).toEqual(["pal-mnk-ber", "pal-shd-shm", "war-clr-enc", "pal-shd-nec"]);
    expect(meta("pal-shd-nec").textContent).toBe("Attack of the best Melee damage kit at +11: not offered");
    pick("name");
    expect(list().map((item) => item.querySelector("a").getAttribute("href").split("/")[2])).toEqual(ORDER);
    expect(meta("pal-shd-nec").hidden).toBe(true);
    expect(window.location.search).toBe("");
  });

  it("puts the filters and the number on one line, and writes the choice in the address", async () => {
    await open();
    choose("need-feign");
    pick("caster-mana");
    expect(meta("pal-shd-nec").textContent).toContain("Mana of the best Caster kit at +11: 2,000");
    expect(meta("pal-shd-nec").textContent).toContain("feign death: ");
    expect(window.location.search).toBe("?need=feign&sort=caster-mana");
  });

  it("clears every choice with its button", async () => {
    await open("?need=slow-60&has=shm&sort=tank-ac");
    expect(shown()).toEqual(["pal-shd-shm"]);
    box("finder-clear").click();
    expect(shown()).toHaveLength(4);
    expect(status()).toBe("4 trios");
    expect(window.location.search).toBe("");
    expect(box("need-slow-60").checked).toBe(false);
    expect(box("finder-sort").value).toBe("name");
  });
});

describe("while the table comes", () => {
  it("says so in the status line, which is the page's polite live region, and the table then replaces it", async () => {
    document.body.innerHTML = MAIN;
    window.history.replaceState(null, "", "/trios/");
    let arrive;
    const slow = () => new Promise((resolve) => (arrive = () => resolve({ ok: true, json: async () => table(TRIOS) })));
    const done = initFinder({ document, window, fetch: slow });
    expect(status()).toBe("Loading the filters…");
    expect(document.getElementById("finder-status").getAttribute("role")).toBe("status");
    arrive();
    await done;
    expect(status()).toBe("4 trios");
  });
});

describe("a trio the table has no row for", () => {
  it("is listed with the gear sort and says it is not offered, and the other trios sort as they should", async () => {
    await open("", replying(table(TRIOS.slice(0, 3))));
    expect(() => pick("tank-hp")).not.toThrow();
    expect(list().map((item) => item.querySelector("a").getAttribute("href").split("/")[2])).toEqual(["pal-shd-nec", "pal-shd-shm", "pal-mnk-ber", "war-clr-enc"]);
    expect(meta("war-clr-enc").textContent).toContain("not offered");
    expect(status()).toBe("4 trios");
  });
});

describe("the address", () => {
  it("is read when the page opens: the boxes, the order and the trios follow it, and it is written back as one spelling of its own keys", async () => {
    await open("?sort=tank-hp&has=SHM,pal&need=slow-60,nothing,slow-60&utm=x");
    expect(box("need-slow-60").checked).toBe(true);
    expect(box("has-PAL").checked && box("has-SHM").checked).toBe(true);
    expect(box("finder-sort").value).toBe("tank-hp");
    expect(shown()).toEqual(["pal-shd-shm"]);
    expect(window.location.search).toBe("?need=slow-60&has=pal,shm&sort=tank-hp&utm=x"); // (its own keys in one spelling, and a key that is not its own as it was)
  });

  it("keeps every other key of the query, after its own three", async () => {
    await open("?utm_source=x&need=slow-60&q=a%20b");
    expect(window.location.search).toBe("?need=slow-60&utm_source=x&q=a%20b");
    choose("need-feign");
    expect(window.location.search).toBe("?need=slow-60,feign&utm_source=x&q=a%20b");
  });

  it("keeps the fragment and the rest of the path", async () => {
    document.body.innerHTML = MAIN;
    window.history.replaceState(null, "", "/trios/?need=feign#top");
    await initFinder({ document, window, fetch: replying(table(TRIOS)) });
    expect(window.location.pathname + window.location.search + window.location.hash).toBe("/trios/?need=feign#top");
  });
});

describe("a table that cannot be had", () => {
  it("says so and leaves the list and the disabled controls as they were, when the file is not there", async () => {
    await open("", replying({}, false));
    expect(status()).toBe("The filters could not be loaded. The list below has every trio.");
    expect(list().every((item) => !item.hidden)).toBe(true);
    expect(box("finder-sort").disabled).toBe(true);
  });

  it("says so when the network fails", async () => {
    await open("", async () => {
      throw new Error("offline");
    });
    expect(status()).toBe("The filters could not be loaded. The list below has every trio.");
  });

  it("says so, and draws nothing, when the table is not the one the page reads", async () => {
    await open("", replying({ v: 2 }));
    expect(status()).toBe("The filters could not be loaded. The list below has every trio.");
    expect(box("need-slow-60").disabled).toBe(true);
  });

  it("asks for nothing when the page names another file", async () => {
    document.body.innerHTML = MAIN;
    document.getElementById("main").dataset.file = "https://example.test/data/trios.json";
    window.history.replaceState(null, "", "/trios/");
    replying.asked = [];
    await initFinder({ document, window, fetch: replying(table(TRIOS)) });
    expect(replying.asked).toEqual([]);
  });
});
