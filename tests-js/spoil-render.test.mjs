// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// What the trio page's code draws, for the spoiler filter: every place it writes the name, the stats or the source of an item says which item it is (`data-item`, `data-item-also`), so that the filter can
// hide the new ones, and the rows it draws for another race, tier, build or setting are hidden the same way, with the list of the new items that the page fetches (static/spoil.js). Run in jsdom against the baked
// page of the contract and the data files of the fixture (committed under fixtures/site/contract/), with the real stylesheet rules that hide.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { initSpoil } from "../pipeline/trioforge/site/static/spoil.js";
import { SPOIL_KEY } from "../pipeline/trioforge/site/static/spoil-flag.js";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const CONTRACT = resolve(HERE, "../fixtures/site/contract");
const STATIC = resolve(HERE, "../pipeline/trioforge/site/static");
const text = (name) => readFileSync(resolve(CONTRACT, name), "utf8");
const dataFile = (name) => JSON.parse(text(`data/${name}.json`));
const RULES = /\/\* ---- the spoiler filter ---- \*\/([\s\S]*?)\/\* ---- header and footer ---- \*\//.exec(readFileSync(resolve(STATIC, "site.css"), "utf8"))[1];
const HEADER = `<header class="site-header"><div class="wrap bar"><a class="brand" href="/">TrioForge</a></div><p class="wrap data-strip">Data: 2026-10-14</p></header>`; // (the line of the data, at the end of which the page script puts the switch)

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const field = (row, name) => row.querySelector(`[data-f="${name}"]`);
const rowsOf = () => $$("#kit-body tr");

/** The kit of a scenario of a shard file: [key, name, ...] of each place, or null. */
function kitOf(name, race, role, tier, setup) {
  const doc = dataFile(name);
  const row = doc.rows.find((r) => r[0] === race && r[1] === role && r[2] === tier && r[3] === setup);
  return doc.kits[row[4]].map((i) => (i < 0 ? null : doc.items[i]));
}

let spoil = null;
let calls = [];
let newKeys = [];
beforeEach(() => {
  window.localStorage.clear();
  document.documentElement.removeAttribute("data-spoil");
  document.documentElement.removeAttribute("data-spoil-ready");
  document.head.innerHTML = `<title>The trio</title><style>${RULES}</style>`;
});
afterEach(() => {
  spoil?.turnOff();
  spoil = null;
  vi.restoreAllMocks();
  document.body.replaceChildren();
});

/** The page with the switch of the header, the page code and the filter, the list of new items being `keys`; the answers of the page's fetch are the fixture's files (and the list). */
function mount({ keys = [], on = true, search = "", prepare = null, shard = null } = {}) {
  newKeys = keys;
  if (on) window.localStorage.setItem(SPOIL_KEY, "1");
  document.body.innerHTML = `${HEADER}${text("trio-main.html")}`;
  prepare?.();
  window.history.replaceState(null, "", `/trio/pal-mnk-ber/${search}`);
  calls = [];
  const release = $("#main").dataset.release;
  const fetchFile = async (url, options) => {
    calls.push([String(url), options?.method ?? "GET"]);
    if (String(url) === "/data/spoilers.json") return { ok: true, status: 200, json: async () => ({ release, keys: newKeys }) };
    const name = String(url).replace("/data/pal-mnk-ber/", "").replace(".json", "");
    return { ok: true, status: 200, json: async () => (shard ? shard(structuredClone(dataFile(name))) : structuredClone(dataFile(name))) };
  };
  window.fetch = fetchFile;
  spoil = initSpoil({ document, window });
  const app = initTrio({ document, window, fetch: fetchFile, spoil });
  return { app };
}

const settle = async () => {
  for (let i = 0; i < 6; i += 1) await new Promise((resolve) => setTimeout(resolve, 0));
};
function change(element, value) {
  if (value !== undefined) element.value = value;
  element.dispatchEvent(new Event("change", { bubbles: true }));
}
const shown = (node) => {
  for (let at = node; at !== null && at !== document.documentElement; at = at.parentElement) {
    if (window.getComputedStyle(at).display === "none" || at.hidden) return false;
  }
  return true;
};
function readable() {
  const found = [];
  const walk = (node) => {
    if (node.nodeType === 3) found.push(node.textContent);
    else if (node.nodeType === 1 && window.getComputedStyle(node).display !== "none" && !node.hidden) {
      for (const name of ["aria-label", "title"]) if (node.getAttribute(name)) found.push(node.getAttribute(name));
      node.childNodes.forEach(walk);
    }
  };
  walk(document.body);
  return found.join(" ").replace(/\s+/g, " ");
}

describe("the rows of Wear this say which item each names, whatever view is drawn", () => {
  it("marks the name and what goes with it for the item of every place, and none for an empty place", async () => {
    const { app } = mount({ on: false });
    change($("#sw-tier"), "10");
    await app.whenIdle();
    const kit = kitOf("strict-own", "OGR", "tank", 10, "1h-shield");
    expect(kit.some((item) => item === null)).toBe(true); // (the fixture has an empty place at this view: it must be marked with no item)
    rowsOf().forEach((row, index) => {
      const key = kit[index] === null ? "" : kit[index][0];
      expect(row.getAttribute("data-item-row"), `row ${index}`).toBe(key); // (the one mark of a row: the stylesheet hides its name, deity, source, stats and worn haste with it)
      for (const part of ["name", "deity", "source", "more"]) expect(field(row, part).hasAttribute("data-item"), `${part} of row ${index}`).toBe(false);
    });
  });

  it("marks the row of another race, another build and another setting the same way", async () => {
    const { app } = mount({ on: false });
    change($("#sw-race"), "TRL");
    await app.whenIdle();
    const radio = $('input[name="role"]:not(:checked)');
    radio.checked = true;
    radio.dispatchEvent(new Event("change", { bubbles: true }));
    await app.whenIdle();
    const keys = rowsOf().map((row) => row.getAttribute("data-item-row"));
    expect(keys.filter(Boolean).length).toBeGreaterThan(10);
    expect(keys.every((key) => key === "" || /^w\d+$/.test(key))).toBe(true);
  });

  it("hides the new items of a view that is drawn after the filter is on: name, stats, source and the why panel, with a placeholder named by the slot", async () => {
    const kit = kitOf("strict-own", "OGR", "tank", 10, "1h-shield");
    const hidden = [kit[0], kit[14]]; // the head and the legs (the chest is in the baked robust core of this page, which the contract fixture has no mark on: a build with the catalog marks it)
    const { app } = mount({ keys: hidden.map((item) => item[0]) });
    await settle();
    change($("#sw-tier"), "10");
    await app.whenIdle();
    await settle();
    const text = readable();
    for (const item of hidden) expect(text).not.toContain(item[1]);
    const rows = rowsOf();
    for (const index of [0, 14]) {
      expect(shown(field(rows[index], "source"))).toBe(false);
      expect(shown(field(rows[index], "name"))).toBe(false);
      const hold = rows[index].querySelector(".spoil-hold");
      expect(hold).not.toBe(null);
      expect(hold.querySelector("button").getAttribute("aria-label")).toBe(`Show the new item in ${rows[index].querySelector("th").textContent}`);
      expect(shown(field(rows[index], "more"))).toBe(false);
      expect(shown(field(rows[index], "tier"))).toBe(true); // (the tier and the slot stay)
    }
    expect(text).toContain(kit[1][1]); // (an item that is not new is drawn as it was)
    expect($$("#kit-body .spoil-hold")).toHaveLength(2);
    // shown, one at a time
    rows[0].querySelector(".spoil-hold button").click();
    await settle();
    expect(readable()).toContain(kit[0][1]);
    expect(readable()).not.toContain(kit[14][1]);
  });

  it("draws a new item in a row that was drawn for an item that is not new, and the other way round", async () => {
    const first = kitOf("strict-own", "OGR", "tank", 10, "1h-shield");
    const { app } = mount({ keys: [first[0][0]] });
    await settle();
    change($("#sw-tier"), "10");
    await app.whenIdle();
    await settle();
    expect(shown(field(rowsOf()[0], "name"))).toBe(false);
    change($("#sw-tier"), "4");
    await app.whenIdle();
    await settle();
    const four = kitOf("strict-own", "OGR", "tank", 4, "dw");
    expect(shown(field(rowsOf()[0], "name"))).toBe(four[0][0] !== first[0][0] ? true : false);
    expect($$("#kit-body .spoil-hold").length).toBe(rowsOf().filter((row) => row.hasAttribute("data-new-row")).length);
  });
});

describe("the weapons, the runner-ups, the robust core and Shared by the builds", () => {
  it("marks the hands and the other setups", async () => {
    const { app } = mount({ on: false });
    change($("#sw-tier"), "10");
    await app.whenIdle();
    const kit = kitOf("strict-own", "OGR", "tank", 10, "1h-shield");
    expect(field(document, "w-main").getAttribute("data-item")).toBe(kit[20] ? kit[20][0] : "");
    expect(field(document, "w-off").getAttribute("data-item")).toBe(kit[21] ? kit[21][0] : "");
    const lines = $$("#w-others li");
    expect(lines.length).toBeGreaterThan(0);
    for (const li of lines) expect(li.hasAttribute("data-item")).toBe(true);
  });

  it("marks each swap of the runner-ups and each line of the robust core with the item it names", async () => {
    const { app } = mount({ on: false });
    change($("#sw-tier"), "10");
    await app.whenIdle();
    $("#runnerups").open = true;
    $("#runnerups").dispatchEvent(new Event("toggle"));
    $("#robust").open = true;
    $("#robust").dispatchEvent(new Event("toggle"));
    await app.whenIdle();
    const swaps = $$("#runnerups-body li");
    expect(swaps.length).toBeGreaterThan(0);
    for (const li of swaps) expect(li.getAttribute("data-item")).toMatch(/^w\d+$/);
    const robust = $$("#robust-list li");
    for (const li of robust) expect(li.getAttribute("data-item") ?? "").toMatch(/^(w\d+)?$/);
  });

  it("hides a runner-up that is a new item, as a line of its own with its figure, and says which place it is for", async () => {
    mount({ on: false });
    const doc = dataFile("runnerups/tank");
    const firstItem = doc.items[0];
    const { app } = mount({ keys: [firstItem[0]] });
    await settle();
    change($("#sw-tier"), "10");
    await app.whenIdle();
    $("#runnerups").open = true;
    $("#runnerups").dispatchEvent(new Event("toggle"));
    await app.whenIdle();
    await settle();
    const lines = $$("#runnerups-body li").filter((li) => li.getAttribute("data-item") === firstItem[0]);
    expect(lines.length).toBeGreaterThan(0);
    for (const li of lines) expect(shown(li)).toBe(false);
    expect(readable()).not.toContain(firstItem[1]);
  });

  it("marks the line of Shared by the builds with the item and the place, and hides it with the rest", async () => {
    const { app } = mount({ on: false });
    $("#common").open = true;
    $("#common").dispatchEvent(new Event("toggle"));
    await app.whenIdle();
    change($("#sw-tier"), "10");
    await app.whenIdle();
    const items = $$("#common-body li[data-item]");
    for (const li of items) {
      expect(li.getAttribute("data-item")).toMatch(/^w\d+$/);
      expect(li.getAttribute("data-where")).not.toBe("");
    }
  });
});

describe("the line about the backstab of a trio with a Rogue", () => {
  /** What the build writes for a Rogue trio whose baked kit holds a piercing weapon in the main hand: the place on the page, and the mark of the row when the weapon is a new item. */
  function bakedPiercer(markRowToo = true) {
    let key = "";
    const prepare = () => {
      const row = rowsOf()[20];
      key = field(row, "name").querySelector("a").getAttribute("href").split("/")[2];
      $("#main").setAttribute("data-piercing", "20");
      if (markRowToo) row.setAttribute("data-new-row", key);
    };
    return { prepare, key: () => key };
  }

  it("is hidden whole while the piercer of the baked kit is a new item that is not shown, and says its name once it is", async () => {
    const baked = bakedPiercer();
    mount({ keys: [], on: true, prepare: baked.prepare });
    newKeys = [baked.key()];
    spoil.turnOff();
    spoil.turnOn();
    await settle();
    const name = field(rowsOf()[20], "name").textContent;
    const line = $("#backstab");
    expect(line.textContent).toContain(name);
    expect(shown(field(rowsOf()[20], "name"))).toBe(false);
    expect(shown(line), "the line names the hidden weapon").toBe(false);
    expect(readable()).not.toContain(`${name} (main hand)`);
    $$(".spoil-hold button")
      .find((button) => button.getAttribute("aria-label").includes("Main hand"))
      ?.click();
    await settle();
    expect(shown(line)).toBe(true);
    expect(readable()).toContain(`${name} (main hand)`);
  });

  it("is shown as it was when the piercer of the baked kit is not new", async () => {
    const baked = bakedPiercer(false);
    mount({ keys: [], on: true, prepare: baked.prepare });
    await settle();
    expect(shown($("#backstab"))).toBe(true);
  });

  it("is hidden whole while the piercer of a kit that is drawn is a new item that is not shown", async () => {
    const { app } = mount({
      keys: [],
      on: true,
      prepare: () => $("#main").setAttribute("data-piercing", ""),
      shard: (doc) => ({ ...doc, piercing: doc.items.map((_, at) => at) }),
    });
    change($("#sw-tier"), "10");
    await app.whenIdle();
    await settle();
    const [key, name] = kitOf("strict-own", "OGR", "tank", 10, "1h-shield")[20];
    expect($("#backstab").textContent).toContain(name);
    expect(shown($("#backstab")), "no new item yet").toBe(true);
    newKeys = [key];
    spoil.turnOff();
    spoil.turnOn();
    await settle();
    expect(shown($("#backstab"))).toBe(false);
    expect(readable()).not.toContain(`${name} (main hand)`);
  });
});
