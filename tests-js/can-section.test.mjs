// @vitest-environment jsdom
//
// The section "What this trio can do" (static/can-open.js and static/ui/can.js) run in jsdom against the section the generator writes (tests-js/contract/can-section.html, which
// pipeline/tests/test_site_trios.py checks against the templates), with a table made up here. Opened for the first time it fetches the table and draws what the trio covers (the best of its three
// classes, the class named, never a sum), what it lacks, and for each class the trios that swap it for another and gain something; the spell or skill behind each line is shown on a button.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { wireCan } from "../pipeline/trioforge/site/static/can-open.js";
import { initCan } from "../pipeline/trioforge/site/static/ui/can.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const SECTION = readFileSync(resolve(HERE, "contract/can-section.html"), "utf8"); // (the trio pal-shd-shm)

const CODES = ["WAR", "CLR", "PAL", "RNG", "SHD", "DRU", "MNK", "BRD", "ROG", "SHM", "NEC", "WIZ", "MAG", "ENC", "BST", "BER"];
const NAMES = ["Warrior", "Cleric", "Paladin", "Ranger", "Shadow Knight", "Druid", "Monk", "Bard", "Rogue", "Shaman", "Necromancer", "Wizard", "Magician", "Enchanter", "Beastlord", "Berserker"];
const has = (value, ...evidence) => [value, 0, evidence];

const CELLS = Object.fromEntries(CODES.map((code) => [code, {}]));
CELLS.PAL = {
  heal_single: has(600, ["Superior Healing", 46]),
  slow: 0,
  mesmerize: 0,
  feign_death: 0,
  taunt: has(215, ["Taunt", null, 215]),
  dual_wield: 0,
};
CELLS.SHD = { heal_single: 0, slow: 0, mesmerize: 0, feign_death: has(null, ["Feign Death", 24]), taunt: has(215, ["Taunt", null, 215]), dual_wield: 0 };
CELLS.SHM = { heal_single: has(700, ["Healing Wave", 44]), slow: has(75, ["Togor's Insects", 38]), mesmerize: 0, feign_death: 0, dual_wield: 0 };
CELLS.NEC = { heal_single: 0, slow: has(65, ["Scent of Dusk", 12]), mesmerize: has(55, ["Screaming Terror", 22]), feign_death: has(null, ["Feign Death", 16]), dual_wield: 0 };
CELLS.WAR = { heal_single: 0, slow: 0, mesmerize: 0, feign_death: 0, taunt: has(215, ["Taunt", null, 215]), dual_wield: has(230, ["Dual Wield", null, 230]) };

function table(trios) {
  return {
    v: 1,
    tier: 11,
    classes: CODES.map((code, index) => [code, NAMES[index], ["CLR", "ENC", "SHD", "BRD"].includes(code) ? 1 : 0]),
    caps: [
      ["heal_single", "Healing", "Heals other players", "up to {value} hit points in one cast", "a heal for other players"],
      ["slow", "Debuffs", "Slows an enemy's attacks", "by {value} percent", "a slow"],
      ["mesmerize", "Crowd control", "Mesmerises enemies", "up to level {value}", "a mesmerise"],
      ["feign_death", "Travel and sneaking", "Feigns death", null, "feign death"],
      ["taunt", "Fighting", "Taunts enemies", "skill up to {value}", "taunt"],
      ["dual_wield", "Fighting", "Fights with a weapon in each hand", "skill up to {value}", "dual wield"],
    ],
    cells: CELLS,
    filters: [["slow-60", "Slows enemies by 60 percent or more", "slow", [["slow", 60, 0]]]],
    sorts: [["name", "Name"], ["tank-hp", "Hit points of the best Tank kit at +11"]],
    trios,
  };
}

const TRIOS = [["pal-shd-nec", 1], ["pal-shd-shm", 2], ["war-shd-shm", 3]];
const answer = (document, ok = true) => vi.fn(async () => ({ ok, json: async () => document }));
const flush = () => new Promise((done) => setTimeout(done, 0));

const section = () => document.getElementById("can");
const body = () => document.getElementById("can-body");
const text = () => body().textContent;

function mount() {
  document.body.innerHTML = SECTION;
  window.history.replaceState(null, "", "/trio/pal-shd-shm/");
}

async function opened(reply = answer(table(TRIOS))) {
  mount();
  await initCan({ document, window, fetch: reply, section: section() });
  return reply;
}

beforeEach(() => {
  document.body.innerHTML = "";
  document.adoptedStyleSheets = [];
});

describe("the section before it is opened", () => {
  it("is closed, says it needs scripts and links to the trio finder", () => {
    mount();
    expect(section().open).toBe(false);
    expect(text()).toBe("This section needs JavaScript. The trio finder lists every trio.");
    expect(body().querySelector('a[href="/trios/"]')).not.toBeNull();
  });
});

describe("what a trio covers", () => {
  it("is the best of its three classes with the class named, grouped, and never a sum across classes", async () => {
    await opened();
    const lines = [...body().querySelectorAll(".can > ul > li")].map((li) => li.firstChild.textContent);
    expect(lines).toContain("Heals other players, up to 700 hit points in one cast (Shaman)"); // 700 beats the Paladin's 600: the larger, not 1,300
    expect(lines).toContain("Slows an enemy's attacks, by 75 percent (Shaman)");
    expect(lines).toContain("Feigns death (Shadow Knight)");
    expect(lines).toContain("Taunts enemies, skill up to 215 (Paladin and Shadow Knight)"); // (a tie names both)
    expect(lines.filter((line) => line.startsWith("Heals"))).toHaveLength(1);
    expect([...body().querySelectorAll(".can-group")].map((node) => node.textContent)).toEqual(["Healing", "Debuffs", "Travel and sneaking", "Fighting"]);
  });

  it("shows the spell or the skill behind each line only when asked, on a button that says its state", async () => {
    await opened();
    const proofs = [...body().querySelectorAll(".can-ev")];
    expect(proofs.length).toBeGreaterThan(3);
    expect(proofs.every((node) => node.hidden)).toBe(true);
    const button = document.getElementById("can-evidence");
    expect(button.getAttribute("aria-expanded")).toBe("false");
    button.click();
    expect(button.getAttribute("aria-expanded")).toBe("true");
    expect(button.textContent).toBe("Hide the spell or skill behind each line");
    expect(proofs.every((node) => !node.hidden)).toBe(true);
    expect(text()).toContain("Healing Wave, learned at level 44");
    expect(text()).toContain("Paladin: Taunt, a skill with a cap of 215 at level 55 / Shadow Knight: Taunt, a skill with a cap of 215 at level 55");
    button.click();
    expect(proofs.every((node) => node.hidden)).toBe(true);
  });
});

describe("a spell for some creatures only", () => {
  const limitedCells = (only) => ({ ...CELLS, NEC: { ...CELLS.NEC, slow: [65, 0, [["Shackle of Spirit", 38]], only] } });
  const forNecromancer = async (cells) => {
    mount();
    section().dataset.slug = "pal-shd-nec";
    await initCan({ document, window, fetch: answer({ ...table([...TRIOS]), cells }), section: section() });
  };

  it("is shown with the creatures it works on, in the line of its class", async () => {
    await forNecromancer(limitedCells("undead"));
    const lines = [...body().querySelectorAll(".can > ul > li")].map((li) => li.firstChild.textContent);
    expect(lines).toContain("Slows an enemy's attacks, by 65 percent (Necromancer, undead only)");
    expect([...body().querySelectorAll(".can-lacks li")].map((li) => li.textContent)).not.toContain("a slow"); // (the trio does not lack it: it has one for undead)
  });

  it("does not take the line of a spell that works on every creature", async () => {
    const cells = limitedCells("undead");
    cells.PAL = { ...cells.PAL, slow: has(40, ["Slow", 20]) };
    await forNecromancer(cells);
    const lines = [...body().querySelectorAll(".can > ul > li")].map((li) => li.firstChild.textContent);
    expect(lines).toContain("Slows an enemy's attacks, by 40 percent (Paladin)");
    expect(lines.filter((line) => line.startsWith("Slows"))).toHaveLength(1);
  });
});

describe("what a swap may give up", () => {
  it("is said in the line of the swap, apart from what it gives up", async () => {
    const cells = { ...CELLS, BER: { stun: has(55, ["Skull Bash", 30]) } };
    mount();
    section().dataset.slug = "pal-shd-shm";
    const doc = { ...table([["pal-shd-shm", 1], ["pal-shd-ber", 2]]), cells };
    doc.caps.push(["stun", "Crowd control", "Stuns enemies", null, "a stun"]);
    for (const code of CODES) if (cells[code] && cells[code].stun === undefined && code !== "BER") cells[code] = { ...cells[code], stun: 0 };
    await initCan({ document, window, fetch: answer(doc), section: section() });
    const line = body().querySelector('a[href="/trio/pal-shd-ber/"]').parentElement.textContent;
    expect(line).toMatch(/^Paladin \/ Shadow Knight \/ Berserker gains a stun/);
    expect(line).toMatch(/may give up .* \(nothing is known of the Berserker for it\)\.$/);
  });
});

describe("what a trio lacks", () => {
  it("is what none of its classes has, in plain words, and not what is unknown", async () => {
    await opened();
    const lacks = [...body().querySelectorAll(".can-lacks li")].map((li) => li.textContent);
    expect(lacks).toEqual(["a mesmerise", "dual wield"]);
  });

  it("is not said of a capability a class has no cell for", async () => {
    const cells = { ...CELLS, SHM: { ...CELLS.SHM } };
    delete cells.SHM.dual_wield; // the Shaman's dual wield is unknown: the trio neither covers nor lacks it
    await opened(answer({ ...table(TRIOS), cells }));
    expect([...body().querySelectorAll(".can-lacks li")].map((li) => li.textContent)).toEqual(["a mesmerise"]);
  });

  it("says which classes of the trio are not yet double-checked", async () => {
    await opened();
    expect(text()).toContain("Not yet double-checked against the wiki: Paladin and Shaman.");
  });
});

describe("swapping one class", () => {
  it("offers, for each class, the trios that have a page and keep the other two, with what each gains and gives up, and links to them", async () => {
    await opened();
    const headings = [...body().querySelectorAll("h4")].map((node) => node.textContent);
    expect(headings).toEqual(["Instead of the Paladin", "Instead of the Shaman"]); // (the Shadow Knight has no swap that has a page)
    const necromancer = body().querySelector('a[href="/trio/pal-shd-nec/"]');
    expect(necromancer.textContent).toBe("Paladin / Shadow Knight / Necromancer");
    expect(necromancer.parentElement.textContent).toBe("Paladin / Shadow Knight / Necromancer gains a mesmerise.");
    const warrior = body().querySelector('a[href="/trio/war-shd-shm/"]');
    expect(warrior.parentElement.textContent).toBe("Warrior / Shadow Knight / Shaman gains dual wield.");
  });

  it("names only trios that have a page: none, and it says so", async () => {
    await opened(answer(table([["pal-shd-shm", 2]])));
    expect(body().querySelectorAll(".can a").length).toBe(0);
    expect(text()).toContain("No other trio with a page here keeps two of these classes and gains something this one lacks.");
  });
});

describe("the section when it cannot be drawn", () => {
  it("says so when the table is not there, with a real link to the trio finder, and says it to a screen reader", async () => {
    mount();
    document.body.insertAdjacentHTML("beforeend", '<p id="announce" class="sr-only" role="status" aria-live="polite"></p>');
    const done = await initCan({ document, window, fetch: answer({}, false), section: section() });
    expect(done).toBe(false);
    expect(text()).toBe("What this trio can do could not be loaded. Close the section and open it again to try once more, or use the trio finder.");
    expect(body().querySelector('a[href="/trios/"]').textContent).toBe("trio finder");
    expect(body().getAttribute("aria-busy")).toBeNull();
    expect(document.getElementById("announce").textContent).toBe("What this trio can do could not be loaded.");
  });

  it("says to a screen reader that it is loading and when it has arrived", async () => {
    mount();
    document.body.insertAdjacentHTML("beforeend", '<p id="announce" class="sr-only" role="status" aria-live="polite"></p>');
    const seen = [];
    const live = document.getElementById("announce");
    new MutationObserver(() => seen.push(live.textContent)).observe(live, { childList: true, characterData: true, subtree: true });
    expect(await initCan({ document, window, fetch: answer(table(TRIOS)), section: section() })).toBe(true);
    await flush();
    expect(seen[0]).toBe("Loading what this trio can do.");
    expect(live.textContent).toMatch(/^What this trio can do is shown: it covers \d+ things and lacks \d+\./);
  });

  it("says so for a table that is not the one the page reads", async () => {
    await opened(answer({ v: 3 }));
    expect(text()).toContain("could not be loaded");
  });

  it("asks for nothing when the page names another file or another trio", async () => {
    mount();
    section().dataset.file = "/elsewhere.json";
    const reply = answer(table(TRIOS));
    await initCan({ document, window, fetch: reply, section: section() });
    expect(reply).not.toHaveBeenCalled();
    mount();
    section().dataset.slug = "pal-pal-shd";
    await initCan({ document, window, fetch: reply, section: section() });
    expect(reply).not.toHaveBeenCalled();
  });

  it("fetches the table once, and adds its styles to the page as a constructed stylesheet when the browser has them", async () => {
    const reply = await opened();
    expect(reply).toHaveBeenCalledTimes(1);
    expect(reply.mock.calls[0][0]).toBe("/data/trios.json");
    expect(Array.isArray(document.adoptedStyleSheets)).toBe(true);
  });
});

describe("opening the section", () => {
  it("loads its code the first time it is opened and not before, once", async () => {
    mount();
    const load = vi.fn(async () => ({ initCan: vi.fn(async () => {}) }));
    wireCan(document, window, load);
    await flush();
    expect(load).not.toHaveBeenCalled();
    section().open = true;
    section().dispatchEvent(new Event("toggle"));
    await flush();
    section().open = false;
    section().dispatchEvent(new Event("toggle"));
    section().open = true;
    section().dispatchEvent(new Event("toggle"));
    await flush();
    expect(load).toHaveBeenCalledTimes(1);
  });

  it("starts at once when the page is made with the section open, and hands its code the page's own section", async () => {
    mount();
    section().open = true;
    const initialise = vi.fn(async () => {});
    wireCan(document, window, async () => ({ initCan: initialise }));
    await flush();
    expect(initialise).toHaveBeenCalledTimes(1);
    expect(initialise.mock.calls[0][0].section).toBe(section());
  });

  it("tries again the next time it is opened when the table could not be had, and not when it was drawn", async () => {
    mount();
    const initialise = vi.fn().mockResolvedValueOnce(false).mockResolvedValue(true);
    wireCan(document, window, async () => ({ initCan: initialise }));
    const toggle = async () => {
      section().open = true;
      section().dispatchEvent(new Event("toggle"));
      await flush();
    };
    await toggle();
    section().open = false;
    await toggle();
    expect(initialise).toHaveBeenCalledTimes(2);
    await toggle();
    section().open = false;
    await toggle();
    expect(initialise).toHaveBeenCalledTimes(2); // (drawn: not asked again)
  });

  it("tries again the next time it is opened when its code could not be loaded", async () => {
    mount();
    const load = vi.fn().mockRejectedValueOnce(new Error("offline")).mockResolvedValue({ initCan: vi.fn(async () => {}) });
    wireCan(document, window, load);
    section().open = true;
    section().dispatchEvent(new Event("toggle"));
    await flush();
    section().dispatchEvent(new Event("toggle"));
    await flush();
    expect(load).toHaveBeenCalledTimes(2);
  });

  it("does nothing on a page that has no such section", () => {
    document.body.innerHTML = "<main></main>";
    expect(() => wireCan(document, window, vi.fn())).not.toThrow();
  });
});
