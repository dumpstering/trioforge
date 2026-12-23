// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/zone/the-hole/"}
//
// The code of the pages of zones and of items (static/ui/zone.js, static/ui/item-use.js, static/ui/my-trio.js and static/trio-flag.js): the control For my trio of a zone page, the detail of the kits that wear an
// item, the readers that check a file before a page uses it, the one setting that is kept (the code of the visitor's trio, in local storage, in no address) and the words, which are the build's.
// Every name here is invented.

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { applyTrioFlag, readTrio, storageOf, TRIO_KEY, writeTrio } from "../pipeline/trioforge/site/static/trio-flag.js";
import { cellsText, classesOf, DataUpdated, gapText, gapWords, parseMarks, parseUse, ROLE_LABELS, trioCodeOf, trioName } from "../pipeline/trioforge/site/static/ui/my-trio.js";
import { drawUse, initUse, SHOWN, WORDS as USE_WORDS } from "../pipeline/trioforge/site/static/ui/item-use.js";
import { initZone, markWords, WORDS } from "../pipeline/trioforge/site/static/ui/zone.js";

const RELEASE = "data-r1";
const FILE = { roles: ["tank", "melee"], tiers: [0, 4, 10, 11] };

const marksDocument = (extra = {}) => ({
  v: 1,
  release: RELEASE,
  license: "CC BY-SA 4.0",
  attribution: "invented",
  trio: "pal-mnk-ber",
  roles: ["tank", "melee"],
  tiers: [0, 4, 10, 11],
  // tank is cells 0 to 3, melee cells 4 to 7: the helm is worn by Tank at every tier and by Melee damage at +11, the belt is a runner-up of Tank at +11 and +10
  items: { w1: [[0, 1, 2, 3, 7], []], w2: [[], [[3, 8], [2, 15]]], w4: [[3], [[7, 4]]] },
  ...extra,
});

const PAGE = `
<main id="main" data-page="zone" data-kits-release="${RELEASE}">
<p id="zone-count">2 of the 3 items here are in a published best kit.</p>
<section id="mine">
<select id="mine-c1" disabled><option value="">First class</option><option value="PAL">Paladin</option><option value="MNK">Monk</option><option value="BER">Berserker</option><option value="WAR">Warrior</option></select>
<select id="mine-c2" disabled><option value="">Second class</option><option value="PAL">Paladin</option><option value="MNK">Monk</option><option value="BER">Berserker</option><option value="WAR">Warrior</option></select>
<select id="mine-c3" disabled><option value="">Third class</option><option value="PAL">Paladin</option><option value="MNK">Monk</option><option value="BER">Berserker</option><option value="WAR">Warrior</option></select>
<button type="button" id="mine-clear" disabled>Clear</button>
<p id="mine-status" role="status" aria-live="polite"></p>
</section>
<ul class="zone-items plain">
<li><a href="/item/w1/">Helm of the Stoneward</a><span class="meta">Head</span><span class="mine"></span></li>
<li><a href="/item/w2/">Riverstone Buckle</a><span class="meta">Waist</span><span class="mine"></span></li>
<li><a href="/item/w3/">A Plain Cord</a><span class="meta">Waist</span></li>
<li><a href="/item/w4/">Wristguard</a><span class="meta">Wrist</span><span class="mine"></span></li>
</ul>
</main>`;

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const answer = (body, status = 200) => ({ ok: status < 400, status, json: async () => body });
const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

beforeEach(() => {
  window.localStorage.clear();
  document.documentElement.removeAttribute("data-trio");
  document.body.innerHTML = PAGE;
});
afterEach(() => {
  vi.restoreAllMocks();
});

const pick = (...codes) => {
  codes.forEach((code, at) => {
    const select = $(`#mine-c${at + 1}`);
    select.value = code;
    select.dispatchEvent(new window.Event("change"));
  });
};

// ---- the words ----------------------------------------------------------------------------------------------------------------------------------

describe("the names of a trio and of its classes", () => {
  it("makes the code of a trio from three different classes in the order of the site's classes, and refuses anything else", () => {
    expect(trioCodeOf(["BER", "PAL", "MNK"])).toBe("pal-mnk-ber");
    expect(trioCodeOf(["WAR", "CLR", "PAL"])).toBe("war-clr-pal");
    expect(trioCodeOf(["PAL", "PAL", "MNK"])).toBe(null);
    expect(trioCodeOf(["PAL", "MNK"])).toBe(null);
    expect(trioCodeOf(["PAL", "MNK", "XXX"])).toBe(null);
    expect(trioCodeOf("pal-mnk-ber")).toBe(null);
  });

  it("reads the classes back from a code only when the code is the one the three classes make", () => {
    expect(classesOf("pal-mnk-ber")).toEqual(["PAL", "MNK", "BER"]);
    expect(classesOf("ber-mnk-pal")).toBe(null); // (another order is not the page's address)
    expect(classesOf("pal-mnk-xxx")).toBe(null);
    expect(classesOf("pal-mnk")).toBe(null);
    expect(classesOf(null)).toBe(null);
    expect(trioName("shd-clr-shm")).toBe(null);
    expect(trioName("clr-shd-shm")).toBe("Cleric / Shadow Knight / Shaman");
  });

  it("says how far a runner-up is from the pick: behind, or, for an item that needs a deity and beats it, ahead with its deity", () => {
    expect(gapWords([8], true)).toBe("0.8% behind");
    expect(gapWords([8, 15], true)).toBe("0.8% behind at the closest");
    expect(gapWords([8, 15], false)).toBe("0.8% behind");
    expect(gapWords([-50], true)).toBe("5.0% ahead with its deity");
    expect(gapWords([-50, -20], true)).toBe("5.0% ahead with its deity at the most");
    expect(gapWords([4, -50], true)).toBe("0.4% behind, 5.0% ahead with its deity"); // (a gap behind and a gap ahead are both said, and never the one as the other)
    expect(gapWords([0], true)).toBe("under 0.1% behind");
    expect(gapWords([-1], true)).toBe("0.1% ahead with its deity");
  });

  it("says how far behind a runner-up is as the build says it", () => {
    expect([0, 1, 8, 99, 100, 124, 1000].map(gapText)).toEqual(["under 0.1%", "0.1%", "0.8%", "9.9%", "10%", "12%", "100%"]);
  });

  it("says cells in words: builds with the same tiers together, every tier as all tiers", () => {
    expect(cellsText([0, 1, 2, 3], FILE)).toBe("Tank, all tiers");
    expect(cellsText([0, 1, 2, 3, 4, 5, 6, 7], FILE)).toBe("Tank and Melee damage, all tiers");
    expect(cellsText([3, 7], FILE)).toBe("Tank and Melee damage +11");
    expect(cellsText([2, 3, 7], FILE)).toBe("Tank +10, +11; Melee damage +11");
    expect(cellsText([], FILE)).toBe("");
    expect(ROLE_LABELS.melee).toBe("Melee damage");
  });
});

// ---- the setting --------------------------------------------------------------------------------------------------------------------------------

describe("the trio a visitor keeps", () => {
  it("keeps the code under one key and reads back only a code", () => {
    const storage = window.localStorage;
    expect(readTrio(storage)).toBe(null);
    writeTrio(storage, "pal-mnk-ber");
    expect(storage.getItem(TRIO_KEY)).toBe("pal-mnk-ber");
    expect(readTrio(storage)).toBe("pal-mnk-ber");
    storage.setItem(TRIO_KEY, "<script>");
    expect(readTrio(storage)).toBe(null);
    writeTrio(storage, "not a code");
    expect(storage.getItem(TRIO_KEY)).toBe("<script>"); // (a value that is no code is not written)
    writeTrio(storage, null);
    expect(storage.getItem(TRIO_KEY)).toBe(null);
  });

  it("is the same on a store that throws or is not there: nothing is kept and nothing fails", () => {
    const refusing = { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); }, removeItem: () => { throw new Error("blocked"); } };
    expect(readTrio(refusing)).toBe(null);
    expect(() => writeTrio(refusing, "pal-mnk-ber")).not.toThrow();
    expect(() => writeTrio(refusing, null)).not.toThrow();
    expect(readTrio(null)).toBe(null);
    expect(storageOf({ get localStorage() { throw new Error("blocked"); } })).toBe(null);
  });

  it("marks the page, for the boot script, and takes the mark off", () => {
    applyTrioFlag(document, "pal-mnk-ber");
    expect(document.documentElement.hasAttribute("data-trio")).toBe(true);
    applyTrioFlag(document, null);
    expect(document.documentElement.hasAttribute("data-trio")).toBe(false);
  });
});

// ---- the readers --------------------------------------------------------------------------------------------------------------------------------

describe("the file of a trio and the file of an item are checked before a page uses them", () => {
  it("reads a file of the trio that was asked for, of the release of the page", () => {
    const file = parseMarks(marksDocument(), "pal-mnk-ber", RELEASE);
    expect([...file.items.keys()]).toEqual(["w1", "w2", "w4"]);
    expect(file.items.get("w2")).toEqual({ worn: [], runner: [[3, 8], [2, 15]] });
    expect(file.roles).toEqual(["tank", "melee"]);
  });

  it("refuses a file of another release as an update of the site, and any other fault as a file that is not ours", () => {
    expect(() => parseMarks(marksDocument({ release: "data-r2" }), "pal-mnk-ber", RELEASE)).toThrow(DataUpdated);
    expect(() => parseMarks(marksDocument(), "war-clr-pal", RELEASE)).toThrow(/not the file of this trio/);
    expect(() => parseMarks(marksDocument({ v: 2 }), "pal-mnk-ber", RELEASE)).toThrow();
    expect(() => parseMarks(marksDocument({ items: { w1: [[99], []] } }), "pal-mnk-ber", RELEASE)).toThrow(/bad item/); // (a cell the file has no build and tier for)
    expect(() => parseMarks(marksDocument({ items: { w1: [[0], [[1, 5000]]] } }), "pal-mnk-ber", RELEASE)).toThrow(/bad item/); // (a gap over a hundred percent)
    expect(() => parseMarks(marksDocument({ items: { w1: [[0], [[1, -1001]]] } }), "pal-mnk-ber", RELEASE)).toThrow(/bad item/); // (nor ahead by more than a hundred percent)
    expect(parseMarks(marksDocument({ items: { w1: [[], [[1, -50], [2, 4]]] } }), "pal-mnk-ber", RELEASE).items.get("w1")).toEqual({ worn: [], runner: [[1, -50], [2, 4]] }); // (a negative gap: ahead, for an item that needs a deity)
    const proto = JSON.parse(JSON.stringify(marksDocument()).replace('"items":{', '"items":{"__proto__":[[0],[]],')); // (a real key of that name: an object literal would set the prototype instead)
    expect(Object.keys(proto.items)).toContain("__proto__");
    expect(() => parseMarks(proto, "pal-mnk-ber", RELEASE)).toThrow(/bad item/);
    expect(() => parseMarks(marksDocument({ items: { "<b>": [[0], []] } }), "pal-mnk-ber", RELEASE)).toThrow(/bad item/);
    expect(() => parseMarks(marksDocument({ roles: [] }), "pal-mnk-ber", RELEASE)).toThrow();
    expect(() => parseMarks(null, "pal-mnk-ber", RELEASE)).toThrow();
  });

  it("reads the file of an item and refuses a trio that is not the code of one", () => {
    const document_ = { v: 1, release: RELEASE, key: "w1", roles: ["tank"], tiers: [11], trios: [["pal-mnk-ber", [0], []], ["war-clr-pal", [], [[0, 4]]]] };
    expect(parseUse(document_, "w1", RELEASE).trios).toEqual([{ code: "pal-mnk-ber", worn: [0], runner: [] }, { code: "war-clr-pal", worn: [], runner: [[0, 4]] }]);
    expect(() => parseUse({ ...document_, trios: [["ber-mnk-pal", [0], []]] }, "w1", RELEASE)).toThrow(/bad trio/);
    expect(() => parseUse(document_, "w2", RELEASE)).toThrow(/not the file of this item/);
    expect(() => parseUse({ ...document_, release: "data-r2" }, "w1", RELEASE)).toThrow(DataUpdated);
  });
});

// ---- the zone page ------------------------------------------------------------------------------------------------------------------------------

describe("the control For my trio", () => {
  it("is switched on by the code, and a choice of three classes asks for the file of the trio once and marks the rows that some kit names", async () => {
    const fetchJson = vi.fn(async () => answer(marksDocument()));
    const control = initZone({ document, window, fetch: fetchJson });
    expect(control).not.toBe(null);
    expect($$("#mine select").every((select) => !select.disabled) && !$("#mine-clear").disabled).toBe(true);
    pick("BER", "PAL", "MNK");
    await settle();
    expect(fetchJson).toHaveBeenCalledTimes(1);
    expect(fetchJson.mock.calls[0][0]).toBe("/data/pal-mnk-ber/marks.json");
    const marks = $$(".zone-items .mine").map((node) => node.textContent);
    expect(marks[0]).toBe("Best kit: Tank, all tiers; Melee damage +11.");
    expect(marks[1]).toBe("Runner-up: Tank +10, +11 (0.8% behind at the closest).");
    expect(marks[2]).toBe("Best kit: Tank +11. Runner-up: Melee damage +11 (0.4% behind).");
    expect($("#mine-status").textContent).toBe("For Paladin / Monk / Berserker: 2 items here are in its best kits and 1 item is a runner-up.");
    expect($$(".zone-items .mine.on").length).toBe(3);
    expect($$(".zone-items .mine").some((node) => node.hasAttribute("title")), "nothing of a mark is only in a title: a phone cannot show one").toBe(false);
    expect(window.localStorage.getItem(TRIO_KEY)).toBe("pal-mnk-ber");
    expect(document.documentElement.hasAttribute("data-trio")).toBe(true);
    expect($$(".zone-items li").filter((li) => li.querySelector(".mine") === null).length).toBe(1); // (the row no kit names has no place for a mark, and gets none)
  });

  it("counts an item once however many rows it is in (under each creature that drops it) and marks each row", async () => {
    document.body.innerHTML = PAGE.replace('<li><a href="/item/w3/">', '<li><a href="/item/w1/">Helm of the Stoneward</a><span class="meta">Head</span><span class="mine"></span></li><li><a href="/item/w3/">');
    expect($$(".zone-items li").length).toBe(5);
    initZone({ document, window, fetch: async () => answer(marksDocument()) });
    pick("PAL", "MNK", "BER");
    await settle();
    expect($("#mine-status").textContent).toBe("For Paladin / Monk / Berserker: 2 items here are in its best kits and 1 item is a runner-up.");
    expect($$(".zone-items .mine.on").filter((node) => node.textContent.startsWith("Best kit: Tank, all tiers")).length).toBe(2);
  });

  it("does not ask the same file twice and puts the trio's classes back in the choices when a trio is kept", async () => {
    window.localStorage.setItem(TRIO_KEY, "pal-mnk-ber");
    const fetchJson = vi.fn(async () => answer(marksDocument()));
    initZone({ document, window, fetch: fetchJson });
    await settle();
    expect([1, 2, 3].map((n) => $(`#mine-c${n}`).value)).toEqual(["PAL", "MNK", "BER"]);
    expect($$(".zone-items .mine.on").length).toBe(3);
    pick("PAL", "MNK", "BER");
    await settle();
    expect(fetchJson).toHaveBeenCalledTimes(1);
  });

  it("clears the marks, the choices and the kept trio, and takes the mark off the page", async () => {
    window.localStorage.setItem(TRIO_KEY, "pal-mnk-ber");
    initZone({ document, window, fetch: async () => answer(marksDocument()) });
    await settle();
    $("#mine-clear").click();
    expect($$(".zone-items .mine").map((node) => node.textContent)).toEqual(["", "", ""]);
    expect($$(".zone-items .mine.on").length).toBe(0);
    expect($("#mine-status").textContent).toBe("");
    expect([1, 2, 3].map((n) => $(`#mine-c${n}`).value)).toEqual(["", "", ""]);
    expect(window.localStorage.getItem(TRIO_KEY)).toBe(null);
    expect(document.documentElement.hasAttribute("data-trio")).toBe(false);
    expect(document.activeElement).toBe($("#mine-c1"));
  });

  it("says in words that a trio has no file, that a file is of another release, that it could not be had, and that three classes must differ", async () => {
    initZone({ document, window, fetch: async () => answer({}, 404) });
    pick("PAL", "MNK", "BER");
    await settle();
    expect($("#mine-status").textContent).toBe(WORDS.none);
    document.body.innerHTML = PAGE;
    initZone({ document, window, fetch: async () => answer(marksDocument({ release: "data-r2" })) });
    pick("PAL", "MNK", "BER");
    await settle();
    expect($("#mine-status").textContent).toBe(WORDS.stale);
    document.body.innerHTML = PAGE;
    initZone({ document, window, fetch: async () => { throw new Error("offline"); } });
    pick("PAL", "MNK", "BER");
    await settle();
    expect($("#mine-status").textContent).toBe(WORDS.failed);
    expect($$(".zone-items .mine.on").length).toBe(0);
    document.body.innerHTML = PAGE;
    initZone({ document, window, fetch: async () => answer(marksDocument()) });
    pick("PAL", "PAL", "MNK");
    await settle();
    expect($("#mine-status").textContent).toBe(WORDS.same);
  });

  it("keeps a failed ask to be made again, and the answer of the choice made last is the one shown", async () => {
    let calls = 0;
    const slow = [];
    const fetchJson = vi.fn(() => new Promise((resolve) => slow.push(resolve)));
    initZone({ document, window, fetch: fetchJson });
    pick("PAL", "MNK", "BER");
    pick("WAR", "MNK", "BER"); // (changed before the first answer came)
    slow[0](answer(marksDocument()));
    await settle();
    expect($("#mine-status").textContent).toBe(WORDS.loading("Warrior / Monk / Berserker")); // (the first answer is not shown: it is of a choice that is gone)
    expect($$(".zone-items .mine.on").length).toBe(0);
    slow[1](answer(marksDocument({ trio: "mnk-war-ber" })));
    await settle();
    calls = fetchJson.mock.calls.map((call) => call[0]);
    expect(calls).toEqual(["/data/pal-mnk-ber/marks.json", "/data/war-mnk-ber/marks.json"]);
  });

  it("forgets a kept value that has the shape of a code and is no trio, takes the room it kept off the page, and is no control where the page has none", () => {
    window.localStorage.setItem(TRIO_KEY, "ber-mnk-pal");
    document.documentElement.setAttribute("data-trio", ""); // (the boot script marked the page for anything that has the shape of a code)
    const fetchJson = vi.fn(async () => answer(marksDocument()));
    initZone({ document, window, fetch: fetchJson });
    expect(window.localStorage.getItem(TRIO_KEY)).toBe(null);
    expect(document.documentElement.hasAttribute("data-trio"), "the lines kept for marks that will not come are given up").toBe(false);
    expect(fetchJson).not.toHaveBeenCalled();
    document.body.innerHTML = "<main id=\"main\"></main>";
    expect(initZone({ document, window, fetch: async () => answer({}) })).toBe(null);
  });

  it("says a mark in the words of the build: the best kit first, the runner-up with how far behind", () => {
    expect(markWords({ worn: [0, 1, 2, 3], runner: [] }, FILE)).toEqual([["mine-best", "Best kit: Tank, all tiers."]]);
    expect(markWords({ worn: [], runner: [[3, 8]] }, FILE)).toEqual([["mine-next", "Runner-up: Tank +11 (0.8% behind)."]]);
    expect(markWords({ worn: [3], runner: [[7, 0], [6, 3]] }, FILE).map(([, text]) => text)).toEqual(["Best kit: Tank +11.", "Runner-up: Melee damage +10, +11 (under 0.1% behind at the closest)."]);
  });

  it("says a runner-up that beats the pick as ahead with its deity, and never as behind", () => {
    expect(markWords({ worn: [], runner: [[3, -50]] }, FILE)).toEqual([["mine-next", "Runner-up: Tank +11 (5.0% ahead with its deity)."]]);
    expect(markWords({ worn: [], runner: [[3, -50], [7, 4]] }, FILE).map(([, text]) => text)).toEqual(["Runner-up: Tank and Melee damage +11 (0.4% behind, 5.0% ahead with its deity)."]);
  });
});

// ---- the detail on an item page -----------------------------------------------------------------------------------------------------------------

const ORDER = ["war", "clr", "pal", "rng", "shd", "dru", "mnk", "brd", "rog", "shm", "nec", "wiz", "mag", "enc", "bst", "ber"];
/** The codes of the first `count` trios of the site, as the addresses of their pages say them. */
const codesOf = (count) => {
  const found = [];
  for (let a = 0; a < ORDER.length; a += 1) for (let b = a + 1; b < ORDER.length; b += 1) for (let c = b + 1; c < ORDER.length; c += 1) found.push(`${ORDER[a]}-${ORDER[b]}-${ORDER[c]}`);
  return found.slice(0, count);
};

const itemFile = (trios = [["pal-mnk-ber", [3, 7], []], ["war-clr-pal", [], [[3, 8], [2, 15]]]]) => ({
  v: 1,
  release: RELEASE,
  key: "w1",
  roles: ["tank", "melee"],
  tiers: [0, 4, 10, 11],
  trios,
});

const ITEM_PAGE = `<main id="main" data-page="item" data-kits-release="${RELEASE}"><section id="use"><details id="use-more" open data-src="/data/item/w1.json"><summary>Which trios</summary><p id="use-status" role="status"></p><div id="use-body"></div></details></section></main>`;

describe("the detail of the kits that wear an item", () => {
  it("draws the trios that wear the item and the trios that have it as a runner-up, each a link to its page", () => {
    document.body.innerHTML = ITEM_PAGE;
    drawUse(document, $("#use-body"), parseUse(itemFile(), "w1", RELEASE), null);
    const headings = $$("#use-body h3").map((node) => node.textContent);
    expect(headings).toEqual(["Best in slot for 1 trio", "Runner-up for 1 trio"]);
    const links = $$("#use-body a").map((node) => [node.textContent, node.getAttribute("href")]);
    expect(links).toEqual([["Paladin / Monk / Berserker", "/trio/pal-mnk-ber/"], ["Warrior / Cleric / Paladin", "/trio/war-clr-pal/"]]);
    expect($$("#use-body li .meta").map((node) => node.textContent)).toEqual(["Tank and Melee damage +11", "Tank +10, +11 (0.8% behind)"]);
  });

  it("says a runner-up that beats the pick as ahead with its deity, in the list and in the line of the visitor's own trio", () => {
    document.body.innerHTML = ITEM_PAGE;
    const file = parseUse(itemFile([["pal-mnk-ber", [], [[3, -50]]], ["war-clr-pal", [], [[3, 8], [2, 15]]]]), "w1", RELEASE);
    drawUse(document, $("#use-body"), file, "pal-mnk-ber");
    expect($(".mine-line").textContent).toBe("Your trio, Paladin / Monk / Berserker: a runner-up in Tank +11 (5.0% ahead with its deity).");
    expect($$("#use-body li .meta").map((node) => node.textContent)).toEqual(["Tank +11 (5.0% ahead with its deity)", "Tank +10, +11 (0.8% behind)"]);
    expect($("#use-body").textContent).not.toMatch(/under 0[.]1%|5[.]0% behind/);
  });

  it("draws the first of a long list and the rest on a button, and says its own trio first when the visitor has kept one", () => {
    document.body.innerHTML = ITEM_PAGE;
    const listed = ["pal-mnk-ber", ...codesOf(SHOWN + 4).filter((code) => code !== "pal-mnk-ber")];
    const many = parseUse(itemFile(listed.map((code) => [code, [3], []])), "w1", RELEASE);
    drawUse(document, $("#use-body"), many, "pal-mnk-ber");
    expect($(".mine-line").textContent).toBe("Your trio, Paladin / Monk / Berserker: best in slot in Tank +11.");
    expect($$("#use-body ul li").length).toBe(SHOWN);
    const button = $("#use-body button");
    expect(button.textContent).toBe(`Show all ${listed.length} trios`);
    button.click();
    expect($$("#use-body ul li").length).toBe(listed.length);
    expect($("#use-body button")).toBe(null);
  });

  it("moves the focus to the first trio that Show all adds, since the button that had it is gone, and says in the status line that the whole list is there", () => {
    document.body.innerHTML = ITEM_PAGE;
    const listed = codesOf(SHOWN + 4);
    drawUse(document, $("#use-body"), parseUse(itemFile(listed.map((code) => [code, [3], []])), "w1", RELEASE), null, $("#use-status"));
    $("#use-body button").focus();
    expect(document.activeElement).toBe($("#use-body button"));
    $("#use-body button").click();
    const links = $$("#use-body ul li a");
    expect(links.length).toBe(listed.length);
    expect(document.activeElement).toBe(links[SHOWN]);
    expect($("#use-status").textContent).toBe(USE_WORDS.shown(listed.length));
  });

  it("keeps the list out of every live region and says loading, failure and the list being there in a status line of its own", async () => {
    document.body.innerHTML = ITEM_PAGE;
    let answerLater;
    const wait = new Promise((resolve) => (answerLater = resolve));
    const started = initUse({ document, window, fetch: () => wait });
    expect($("#use-status").textContent).toBe(USE_WORDS.loading);
    expect($("#use-body").textContent).toBe("");
    answerLater(answer(itemFile()));
    await started;
    expect($("#use-status").textContent).toBe(USE_WORDS.listed(1, 1));
    expect($("#use-body").closest("[aria-live], [role=status], [role=alert]"), "the list is in no live region: a screen reader is not read all of it").toBe(null);
    expect($("#use-body").querySelector("[aria-live]")).toBe(null);
    expect($("#use-status").getAttribute("role")).toBe("status");
    document.body.innerHTML = ITEM_PAGE;
    await initUse({ document, window, fetch: async () => answer({}, 500) });
    expect($("#use-status").textContent).toBe(USE_WORDS.failed);
    expect($("#use-body").textContent).toBe("");
  });

  it("fetches the file named by the page when it is started and says it in words when the file cannot be had", async () => {
    document.body.innerHTML = ITEM_PAGE;
    const fetchJson = vi.fn(async () => answer(itemFile()));
    await initUse({ document, window, fetch: fetchJson });
    expect(fetchJson).toHaveBeenCalledWith("/data/item/w1.json", { credentials: "same-origin" });
    expect($("#use-body h3")).not.toBe(null);
    document.body.innerHTML = ITEM_PAGE;
    await initUse({ document, window, fetch: async () => answer({}, 500) });
    expect($("#use-status").textContent).toBe("The list could not be loaded. Reload the page to try again.");
    document.body.innerHTML = ITEM_PAGE;
    await initUse({ document, window, fetch: async () => answer({ ...itemFile(), release: "data-r2" }) });
    expect($("#use-status").textContent).toContain("published again");
    document.body.innerHTML = ITEM_PAGE.replace("/data/item/w1.json", "/data/item/../../x.json");
    const never = vi.fn();
    await initUse({ document, window, fetch: never });
    expect(never).not.toHaveBeenCalled(); // (an address that is not the file of an item is not asked for)
  });
});
