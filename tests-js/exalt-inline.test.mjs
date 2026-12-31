// @vitest-environment jsdom
//
// The exalt hints of Wear this (static/ui/exalt.js and what trio.js does for it): after the page has shown, the page loads the code of the section Effects to exalt and its two files
// without waiting for the section to be opened (when it is asked to: `exaltAhead`, which the page's own script gives), and under each place of the kit that the plan gives an effect
// there is one short line saying which effect to put on that item and which donor item it comes from. The lines follow the kit that is drawn, and are not there when the kit is being
// worked out, when the role has no plan, or when the files could not be had. Run against the committed contract of the section (fixtures/site/contract-exalt/), as exalt.test.mjs is.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PLACES, itemInfo, planKit } from "../pipeline/trioforge/site/static/ui/exalt-plan.js";
import { focusCeiling, focusMeaning, meaning } from "../pipeline/trioforge/site/static/ui/exalt.js";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";
import { REFERENCE } from "./best-kit-harness.mjs";
import { makeSite } from "./engine-site-fixture.mjs";
import { fakeEngine } from "./upgrade-answer-helpers.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const CONTRACT = resolve(HERE, "../fixtures/site/contract");
const WITH_EFFECTS = resolve(HERE, "../fixtures/site/contract-exalt");
const read = (path) => JSON.parse(readFileSync(resolve(path), "utf8"));
const EFFECTS = read(resolve(WITH_EFFECTS, "data/effects.json"));
const EXALT = read(resolve(WITH_EFFECTS, "data/exalt.json"));
const ITEMS = read(resolve(HERE, "../fixtures/site/results/items.json"));
const PAGE_HTML = readFileSync(resolve(WITH_EFFECTS, "trio-main.html"), "utf8");
const ITEM_PATH = "/assets/engine/data/items-0123456789ABCDEF.json";
const $ = (selector) => document.querySelector(selector);
const BODY = () => [...document.querySelectorAll("#kit-body tr")];
const ROW = (place) => BODY()[PLACES.indexOf(place)];
/** What a line says, without the popup of its effect and the link to the plan (they have their own tests). */
const lineText = (node) => {
  const copy = node.cloneNode(true);
  for (const extra of copy.querySelectorAll(".exalt-tip, .exalt-hint-plan")) extra.remove();
  return copy.textContent.replace(/\s+/g, " ").trim();
};
const hints = (place) => [...ROW(place).querySelectorAll(".exalt-hint")].map(lineText);
const describeEffect = (effect) => (effect.k === "focus" && effect.f ? focusMeaning(effect) : meaning(effect));
const allHints = () => [...document.querySelectorAll("#kit-body .exalt-hint")];
const effectName = new Map(EFFECTS.effects.map((row) => [row.id, row.n]));
const isFile = (path) => /effects\.json|exalt\.json/.test(path);

const waitFor = (check) => vi.waitFor(check, { timeout: 2000 });
const tick = () => new Promise((resolve) => setTimeout(resolve, 0));

/** A fetch that answers the files of the section, the manifest and the item list, keeps a list of what was asked for, and can hold a file back until the test lets it go. */
function makeFetch(calls, behaviour = {}, gates = {}, site = null) {
  return async (url) => {
    calls.push(String(url));
    const answer = (body) => ({ ok: true, status: 200, json: async () => structuredClone(body) });
    if (gates[url]) await gates[url];
    if (behaviour[url] === "offline") throw new TypeError("Failed to fetch");
    if (behaviour[url]?.json) return answer(behaviour[url].json);
    if (site !== null) {
      // a test with the optimizer: the manifest of the site (the section reads the same one for the item list) and the files it lists
      const path = new URL(String(url), "http://localhost:3000").pathname;
      if (path === "/engine-manifest.json") return new Response(JSON.stringify(site.manifestJson), { status: 200, headers: { "content-type": "application/json" } });
      const bytes = site.files.get(path);
      if (bytes !== undefined) return new Response(bytes, { status: 200, headers: { "content-type": "application/json" } });
    }
    if (url === "/data/effects.json") return answer(EFFECTS);
    if (url === "/data/pal-mnk-ber/exalt.json") return answer(EXALT);
    if (url === "/engine-manifest.json") return answer({ data_release: EXALT.release, items: { path: ITEM_PATH } });
    if (url === ITEM_PATH) return answer({ data_release: EXALT.release, defaults: ITEMS.defaults, items: ITEMS.items });
    if (String(url).startsWith("/data/pal-mnk-ber/")) return answer(read(resolve(CONTRACT, `data/${String(url).replace("/data/pal-mnk-ber/", "")}`)));
    throw new Error(`not asked for: ${url}`);
  };
}

let idle = [];
/** Run what the page asked the browser to do when it is idle. */
const runIdle = () => idle.splice(0).forEach((run) => run());

function mount({ behaviour = {}, gates = {}, html = PAGE_HTML, loadExalt, search = "", ahead = true, effects = null, weights = null, engine = null } = {}) {
  document.body.innerHTML = html;
  window.history.replaceState(null, "", `/trio/pal-mnk-ber/${search}`);
  const calls = [];
  const loads = [];
  const behaviours = effects ? { ...behaviour, "/data/pal-mnk-ber/exalt.json": { json: effects } } : behaviour;
  const site = engine === null ? null : makeSite(); // (a test with the stand-in for the optimizer's client: the page's code reads the manifest and the item list of this site)
  const app = initTrio({
    document,
    window,
    fetch: makeFetch(calls, behaviours, gates, site),
    exaltAhead: ahead,
    loadExalt: loadExalt ?? (() => (loads.push(1), import("../pipeline/trioforge/site/static/ui/exalt.js"))),
    loadWeights: weights ?? undefined,
    loadEngine: engine?.loadEngine,
  });
  return { app, calls, loads, engine, site };
}

/** Mount, let the page be idle, and wait for the hints. */
async function shown(options) {
  const made = mount(options);
  runIdle();
  await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
  return made;
}

/** Open the section, as a visitor does (the toggle event is what the page listens to), and wait for its plan. */
async function openSection() {
  const section = $("#exalt");
  section.open = true;
  section.dispatchEvent(new Event("toggle"));
  await waitFor(() => expect($("#exalt-plan-table")).not.toBeNull());
}

const change = (selector, value) => {
  const node = $(selector);
  node.value = value;
  node.dispatchEvent(new Event("change", { bubbles: true }));
};
const chooseRole = (value) => {
  const radio = $(`input[name="role"][value="${value}"]`);
  radio.checked = true;
  radio.dispatchEvent(new Event("change", { bubbles: true }));
};

beforeEach(() => {
  idle = [];
  delete window.IntersectionObserver;
  window.requestIdleCallback = (run) => idle.push(run);
});
afterEach(() => {
  document.documentElement.classList.remove("exalt-tip-open"); // (a page torn down with a text open leaves the mark: the next test starts clean)
  document.body.replaceChildren();
  delete window.requestIdleCallback;
});

describe("the load after the page has shown", () => {
  it("asks for nothing until the page is idle, then loads the code and the two files, once, without the section being opened", async () => {
    const { app, calls, loads } = mount();
    await app.whenIdle();
    expect(calls.filter(isFile)).toEqual([]);
    expect(loads).toEqual([]);
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    expect(loads).toHaveLength(1);
    expect(calls.filter(isFile).sort()).toEqual(["/data/effects.json", "/data/pal-mnk-ber/exalt.json"]);
    expect($("#exalt").open).toBe(false);
  });

  it("does nothing of the kind when the page does not ask for it", async () => {
    const { app, calls, loads } = mount({ ahead: false });
    runIdle();
    await app.whenIdle();
    await tick();
    expect(calls.filter(isFile)).toEqual([]);
    expect(loads).toEqual([]);
    expect(allHints()).toHaveLength(0);
  });

  it("uses a short timeout where the browser has no idle callback", async () => {
    delete window.requestIdleCallback;
    vi.useFakeTimers({ toFake: ["setTimeout"] });
    try {
      const { calls } = mount();
      expect(calls.filter(isFile)).toEqual([]);
      await vi.advanceTimersByTimeAsync(1000);
      vi.useRealTimers();
      await waitFor(() => expect(calls.filter(isFile).length).toBe(2));
    } finally {
      vi.useRealTimers();
    }
  });

  it("waits for the first view of an address that asks for another view to be drawn", async () => {
    const { app, calls } = mount({ search: "?race=TRL" });
    runIdle();
    await waitFor(() => expect(calls.filter(isFile)).toHaveLength(2));
    await app.whenIdle();
    const shard = calls.findIndex((url) => /strict-own\.json$/.test(url));
    expect(shard).toBeGreaterThanOrEqual(0);
    expect(calls.findIndex(isFile)).toBeGreaterThan(shard);
  });

  it("fetches each file once whether the inline hints load first or the section is opened first", async () => {
    const first = await shown();
    const section = $("#exalt");
    section.open = true;
    section.dispatchEvent(new Event("toggle"));
    await first.app.whenIdle();
    await tick();
    expect(first.loads).toHaveLength(1);
    expect(first.calls.filter(isFile)).toHaveLength(2);
    expect($("#exalt-plan-table")).not.toBeNull();
    document.body.replaceChildren();
    idle = [];
    const second = mount();
    const opened = $("#exalt");
    opened.open = true;
    opened.dispatchEvent(new Event("toggle"));
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    runIdle();
    await second.app.whenIdle();
    await tick();
    expect(second.loads).toHaveLength(1);
    expect(second.calls.filter(isFile)).toHaveLength(2);
  });
});

describe("the lines under the places of Wear this", () => {
  it("say which effect goes on the item, from which donor, how hard the donor is to get, and what to level", async () => {
    await shown();
    // the Back place: a click effect from a donor that has to be upgraded too
    expect(hints("BACK")).toEqual(["Exalt: Superior Healing (click, +2) from Mossgrey Wrap (Vendor); level both to +2"]);
    // the Head: a donor that needs no tier
    expect(hints("HEAD")).toEqual(["Exalt: Spell Haste II (focus, +1) from Crown of the Vanguard (Vendor); level this item to +1"]);
    // the Neck: a donor that needs the tier too
    expect(hints("NECK")).toEqual(["Exalt: Heritage of Mistmoore (worn, +3) from Choker of Seven Pebbles (Quest or crafted); level both to +3"]);
    // a place with two effects has a line for each, in the order of the plan
    expect(hints("CHEST")).toEqual([
      "Exalt: Improved Healing III (focus, +1) from Mantle of the Faithful (Raid drop); level this item to +1",
      "Exalt: Ultravision (worn, +3) from Breastplate of Warding (Drop); level this item to +3",
    ]);
    // a place with no effect has no line
    expect(hints("FACE")).toEqual([]);
  });

  it("are put after the name of the item in its cell, before the stats, and are made with the DOM (a name is text, never markup)", async () => {
    await shown();
    const range = ROW("RANGE").cells[1]; // (the item called <b>x</b>: a name, and no proc goes on an item of the range place, which swings nothing)
    expect(range.textContent).toContain("<b>x</b>");
    expect(range.querySelector("b")).toBeNull();
    expect(range.querySelector(".exalt-hint")).toBeNull();
    const cell = ROW("BACK").cells[1];
    expect(lineText(cell.querySelector(".exalt-hint"))).toContain("Superior Healing (click, +2) from Mossgrey Wrap");
    expect(cell.querySelector("b")).toBeNull();
    const position = (node) => [...cell.querySelectorAll("*")].indexOf(node);
    expect(position(cell.querySelector(".exalt-hints"))).toBeLessThan(position(cell.querySelector('[data-f="more"]')));
    expect(cell.querySelector('[data-f="name"]')).not.toBeNull();
    expect(cell.querySelectorAll(".exalt-hints")).toHaveLength(1);
  });

  it("say nothing when the effect is already on the item", async () => {
    await shown();
    const onItem = EXALT.roles.tank.plan.filter((row) => row.d === row.h);
    expect(onItem.length).toBeGreaterThan(3);
    for (const row of onItem) expect(hints(row.p).join(" ")).not.toContain(effectName.get(row.e));
    expect(hints("EAR1")).toEqual([]);
    expect(allHints()).toHaveLength(EXALT.roles.tank.plan.filter((row) => row.d !== row.h).length);
  });

  it("are marked as secondary: a block of their own in the cell, readable in reading order, each with a link to the plan", async () => {
    await shown();
    const line = ROW("BACK").querySelector(".exalt-hint");
    const link = line.querySelector("a.exalt-hint-plan");
    expect(link).not.toBeNull();
    expect(link.textContent).toBe("In the plan");
    expect(link.getAttribute("aria-label")).toContain("Superior Healing");
    expect(link.getAttribute("href")).toMatch(/^#exalt/);
    expect(line.querySelectorAll("[aria-hidden]")).toHaveLength(0);
    expect(lineText(line).startsWith("Exalt: ")).toBe(true);
    // the section's own plan is drawn when the link opens it
    const section = $("#exalt");
    expect($("#exalt-plan-table")).toBeNull();
    link.click();
    expect(section.open).toBe(true);
    await waitFor(() => expect($("#exalt-plan-table")).not.toBeNull());
  });

  it("go to the plan row of the effect and open the section when the link is used", async () => {
    await shown();
    const link = ROW("BACK").querySelector(".exalt-hint a.exalt-hint-plan");
    const event = new MouseEvent("click", { bubbles: true, cancelable: true });
    link.dispatchEvent(event);
    expect(event.defaultPrevented).toBe(true);
    expect($("#exalt").open).toBe(true);
    await waitFor(() => expect(document.activeElement?.id).toBe(link.getAttribute("href").slice(1)));
    const target = document.activeElement;
    expect(target.textContent).toContain("Superior Healing");
    expect(target.closest("#exalt-plan-table")).not.toBeNull();
  });
});

describe("the lines follow the kit that is drawn", () => {
  const records = new Map(ITEMS.items.map((record) => [record.key ?? `w${record.id}`, record]));
  const donors = new Map(
    Object.entries(EFFECTS.items).map(([key, [, , slots, classes, twoHand, arrival]]) => [
      key,
      itemInfo({ slots: slots.split(" "), classes: classes.split(" "), weapon: { skill: twoHand ? "2H" : "" }, tier_rule: arrival === 4 ? "drop" : arrival === 0 ? "fixed0" : "spell" }),
    ]),
  );
  const infos = (key) => (records.has(key) ? itemInfo(records.get(key), ITEMS.defaults) : (donors.get(key) ?? null));
  const matched = (role, kit, tier, setup) => planKit({ options: EXALT.roles[role], kit, items: infos, effects: new Map(EFFECTS.effects.map((row) => [row.id, row])), mass: EFFECTS.mass, classes: EXALT.classes, tier, setup });

  it("change with the role: the plan of the other role, from the file", async () => {
    await shown();
    chooseRole("melee");
    await waitFor(() => expect(hints("BACK")).toEqual(["Exalt: Alacrity (click, +2) from Harrowgate Shawl (Quest or crafted); level both to +2"]));
    const melee = EXALT.roles.melee.plan.filter((row) => row.d !== row.h);
    expect(allHints()).toHaveLength(melee.length);
  });

  it("are the matcher's lines for the kit of another tier, read from the item list once, and gone at a tier where no socket is open", async () => {
    const { app, calls } = await shown();
    change("#sw-tier", "0");
    await waitFor(() => expect(app.exaltShown.tier).toBe(0));
    await waitFor(() => (runIdle(), expect(calls).toContain(ITEM_PATH)));
    await waitFor(() => expect(allHints()).toHaveLength(0)); // (nothing opens at +0)
    change("#sw-tier", "10");
    await waitFor(() => (runIdle(), expect(allHints().length).toBeGreaterThan(0)));
    const shard = read(resolve(CONTRACT, "data/strict-own.json"));
    const row = shard.rows.find((r) => r[0] === "OGR" && r[1] === "tank" && r[2] === 10 && r[3] === app.shown.scenario.setup);
    const kit = shard.kits[row[4]].map((index, place) => (index < 0 ? null : { place: PLACES[place], key: shard.items[index][0] })).filter(Boolean);
    const want = matched("tank", kit, 10, app.shown.scenario.setup).rows.filter((r) => r.d !== r.h);
    expect(want.length).toBeGreaterThan(0);
    expect(allHints().map((node) => node.querySelector(".exalt-eff button").textContent).sort()).toEqual(want.map((r) => effectName.get(r.e)).sort());
    for (const r of want) expect(hints(r.p).some((text) => text.includes(effectName.get(r.e)))).toBe(true);
    change("#sw-tier", "4");
    await waitFor(() => (runIdle(), expect(hints("BACK")).toEqual(["Exalt: Superior Healing (click, +2) from Mossgrey Wrap (Vendor); level both to +2"])));
    expect(calls.filter((c) => c === ITEM_PATH)).toHaveLength(1);
  });

  it("are not there while a kit is being matched: the lines of the kit that left are removed at once, and never stay under another kit", async () => {
    let release;
    const gate = new Promise((resolve) => (release = resolve));
    const made = mount({ gates: { "/engine-manifest.json": gate } });
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    const before = allHints().length;
    expect(before).toBeGreaterThan(0);
    change("#sw-tier", "10");
    await waitFor(() => expect(made.app.exaltShown.tier).toBe(10));
    await tick();
    await tick();
    expect(made.calls).not.toContain("/engine-manifest.json"); // (the section is closed: the item list waits for the browser to be idle)
    expect(allHints()).toHaveLength(0);
    runIdle();
    await waitFor(() => expect(made.calls).toContain("/engine-manifest.json")); // (the plan for this kit is being made: the item list has been asked for and is held back)
    expect(allHints()).toHaveLength(0);
    release();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
  });

  it("are not there while the optimizer works the kit out, and come back for the kit it drew", async () => {
    const made = mount({ weights: () => new Promise(() => {}) }); // (the chunk of the optimizer never comes: the kit shown stays the shard's stand-in)
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    $("#buffs-raid").checked = true;
    $("#buffs-raid").dispatchEvent(new Event("change", { bubbles: true }));
    await waitFor(() => expect(made.app.exaltShown.pending).toBe(true));
    await tick();
    await tick();
    expect(allHints()).toHaveLength(0);
    const kit = made.app.shown.scenario.kit;
    expect(made.app.drawSolved({ items: kit, tier: 4, hasteAssumed: 0, value: 0, kind: "buffs" })).toBe(true);
    expect(made.app.exaltShown.pending).toBe(false);
    await waitFor(() => (runIdle(), expect(allHints().length).toBeGreaterThan(0)));
  });

  it("are not there for a role the file has no plan for", async () => {
    const odd = structuredClone(EXALT);
    delete odd.roles.melee;
    await shown({ effects: odd });
    chooseRole("melee");
    await waitFor(() => expect(allHints()).toHaveLength(0));
    chooseRole("tank");
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
  });

  it("are not there for a view that is not drawn yet (an address that asks for another race), and come when it is", async () => {
    const made = mount({ search: "?race=TRL" });
    runIdle();
    await waitFor(() => expect(made.app.exaltShown.race).toBe("TRL"));
    await waitFor(() => expect(made.calls.filter(isFile)).toHaveLength(2));
    await made.app.whenIdle();
    await waitFor(() => expect(made.app.exaltShown.kit).not.toBeNull());
    const shard = read(resolve(CONTRACT, "data/strict-own.json"));
    const row = shard.rows.find((r) => r[0] === "TRL" && r[1] === "tank" && r[2] === 4 && r[3] === made.app.shown.scenario.setup);
    const kit = shard.kits[row[4]].map((index, place) => (index < 0 ? null : { place: PLACES[place], key: shard.items[index][0] })).filter(Boolean);
    const want = matched("tank", kit, 4, made.app.shown.scenario.setup).rows.filter((r) => r.d !== r.h);
    await waitFor(() => (runIdle(), expect(allHints()).toHaveLength(want.length)));
  });
});

describe("a load that fails leaves the kit table as it is", () => {
  const snapshot = () => $("#kit-body").innerHTML;

  it("for a file that cannot be had: no line, no error text in the table, nothing said aloud, and the section's own retry stays", async () => {
    const behaviour = { "/data/effects.json": "offline" };
    const { app } = mount({ behaviour });
    const before = snapshot();
    runIdle();
    await waitFor(() => expect($("#exalt-status").hidden).toBe(false));
    await app.whenIdle();
    expect(snapshot()).toBe(before);
    expect(allHints()).toHaveLength(0);
    expect($("#kit").textContent).not.toMatch(/Couldn't/);
    expect($("#announce").textContent).toBe("");
    expect($("#exalt-status").textContent).toContain("Couldn't load the effects");
    // the retry of the section is what it was
    delete behaviour["/data/effects.json"];
    $("#exalt-status button").click();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    expect($("#exalt-status").hidden).toBe(true);
  });

  it("for a chunk that cannot be had", async () => {
    const { app } = mount({ loadExalt: () => Promise.reject(new Error("no chunk")) });
    const before = snapshot();
    runIdle();
    await app.whenIdle();
    await tick();
    expect(snapshot()).toBe(before);
    expect(allHints()).toHaveLength(0);
    expect($("#announce").textContent).toBe("");
    expect($("#kit").textContent).not.toMatch(/Couldn't|Reload the page/);
  });

  it("for a file of another release: the page is told, the table is not changed", async () => {
    const other = { ...structuredClone(EFFECTS), release: "data-2020-01-01" };
    const { app } = mount({ behaviour: { "/data/effects.json": { json: other } } });
    const before = snapshot();
    runIdle();
    await waitFor(() => expect($("#status").textContent).toContain("Data updated"));
    await app.whenIdle();
    expect(snapshot()).toBe(before);
    expect(allHints()).toHaveLength(0);
  });
});

describe("the donor items to farm", () => {
  const donorsOf = () => [...document.querySelectorAll("#exalt-donors li")].map((li) => li.textContent);

  it("lists each donor item of the plan that is not in the kit, once, with how hard it is to get and the tier it needs, in the order of the plan", async () => {
    await shown();
    await openSection();
    expect(donorsOf()).toEqual([
      "Crown of the Vanguard: Vendor, no level needed",
      "Mantle of the Faithful: Raid drop, no level needed",
      "Mossgrey Wrap: Vendor, needs +2",
      "Pauldrons of the Vanguard: Drop, no level needed",
      "Choker of Seven Pebbles: Quest or crafted, needs +3",
      "Breastplate of Warding: Drop, no level needed",
    ]); // (the Short Bow of the Fallen was a donor for a proc that went on the item of the range place: nothing swings there, so that proc has no host and the bow no line)
    const heading = $("#exalt-donors-h");
    expect(heading.textContent).toBe("Donor items to farm");
    expect($("#exalt-plan").firstElementChild.id).toBe("exalt-donors-h"); // (at the top of the plan)
    expect(new Set(donorsOf()).size).toBe(donorsOf().length);
  });

  it("has no duplicates and skips a donor that is in the kit, even when it is not the host", async () => {
    const odd = structuredClone(EXALT);
    const plan = odd.roles.tank.plan;
    plan[1].d = plan[0].d; // (one donor for two effects: listed once)
    plan[2].d = "w80712"; // (an item that is in the kit, on another place than the host: not to be farmed)
    await shown({ effects: odd });
    await openSection();
    const names = donorsOf();
    expect(new Set(names).size).toBe(names.length);
    expect(names.filter((text) => text.startsWith("Crown of the Vanguard"))).toHaveLength(1);
    expect(names.some((text) => text.startsWith("Weaver's Evening Drape"))).toBe(false);
    expect(names.some((text) => text.startsWith("Rune-etched Earring"))).toBe(false);
  });

  it("asks for the highest tier a donor needs when it serves two effects", async () => {
    const odd = structuredClone(EXALT);
    const plan = odd.roles.tank.plan;
    const shawl = plan.find((row) => row.k === "click" && row.u === 1);
    const other = plan.find((row) => row.k === "click" && row.u === 0); // (after the shawl's row in the plan)
    other.d = shawl.d;
    other.u = 0;
    await shown({ effects: odd });
    await openSection();
    const lines = donorsOf().filter((text) => text.startsWith("Mossgrey Wrap"));
    expect(lines).toEqual(["Mossgrey Wrap: Vendor, needs +2"]);
  });
});

describe("the section's words", () => {
  it("has the summary 'Exalt plan: effects to move onto this kit' and keeps the planning-aid note", () => {
    document.body.innerHTML = PAGE_HTML;
    expect($("#exalt > summary").textContent).toBe("Exalt plan: effects to move onto this kit");
    expect($("#exalt > .note").textContent).toContain("A planning aid, not a measured best-in-slot");
  });
});

// ---- what an effect does, on hover, on focus and on a tap -------------------------------------------------------------------------------------------------------

describe("the description of an effect", () => {
  const eff = (scope) => scope.querySelector(".exalt-eff");
  const tip = (wrap) => wrap.querySelector(".exalt-tip");
  const button = (wrap) => wrap.querySelector("button");
  const enter = (node) => node.dispatchEvent(new MouseEvent("mouseenter"));
  const leave = (node) => node.dispatchEvent(new MouseEvent("mouseleave"));
  const escape = (node) => node.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  const cap = EFFECTS.cap ?? 50;
  const ceilingOf = (effect) => (effect.k === "focus" && effect.f ? focusCeiling(effect, cap) : "");
  const notes = (wrap) => [...tip(wrap).querySelectorAll(".exalt-tip-note")].map((n) => n.textContent).filter((t) => !t.startsWith("Unverified"));

  async function plan() {
    const made = await shown();
    const section = $("#exalt");
    section.open = true;
    section.dispatchEvent(new Event("toggle"));
    await waitFor(() => expect($("#exalt-plan-table")).not.toBeNull());
    return made;
  }

  it("is on every effect name of the inline lines, with the text of the section's own words for it", async () => {
    await shown();
    const lines = allHints();
    expect(lines.length).toBeGreaterThan(5);
    let ceilings = 0;
    for (const line of lines) {
      const wrap = eff(line);
      const effect = EFFECTS.effects.find((e) => `#exalt-row-${e.id}` === line.querySelector("a.exalt-hint-plan").getAttribute("href"));
      expect(effect).toBeDefined();
      expect(button(wrap).textContent).toBe(effect.n);
      expect(tip(wrap).querySelector(".exalt-tip-text").textContent).toBe(describeEffect(effect));
      const ceiling = ceilingOf(effect);
      expect(notes(wrap)).toEqual(ceiling ? [ceiling] : []);
      if (ceiling) ceilings += 1;
    }
    expect(ceilings).toBeGreaterThan(0); // (the fixture has a focus with a ceiling: the note is checked on a real one)
    expect(tip(eff(ROW("HEAD").querySelector(".exalt-hint"))).textContent).toContain("faster casts");
  });

  it("is on every effect name of the table of the plan, in the cell of the effect, and the name stays the text of its own element", async () => {
    await plan();
    const rows = [...document.querySelectorAll("#exalt-plan-table tbody tr")];
    expect(rows).toHaveLength(EXALT.roles.tank.plan.length);
    for (const row of rows) {
      const wrap = eff(row.cells[1]);
      expect(wrap).not.toBeNull();
      const name = row.cells[1].querySelector(".exalt-name");
      const effect = EFFECTS.effects.find((e) => `exalt-row-${e.id}` === row.id);
      expect(name.tagName).toBe("BUTTON");
      expect(name.textContent).toBe(effect.n);
      expect(name.textContent).toBe(button(wrap).textContent);
      expect(tip(wrap).querySelector(".exalt-tip-text").textContent).toBe(describeEffect(effect));
    }
  });

  it("is on the effects of the no-room line", async () => {
    await plan();
    const wraps = [...document.querySelectorAll("#exalt-noroom .exalt-eff")];
    expect(wraps).toHaveLength(EXALT.roles.tank.noroom.length);
    wraps.forEach((wrap, index) => {
      const effect = EFFECTS.effects.find((e) => e.id === EXALT.roles.tank.noroom[index].e);
      expect(button(wrap).textContent).toBe(effect.n);
      expect(tip(wrap).querySelector(".exalt-tip-text").textContent).toBe(describeEffect(effect));
    });
    expect($("#exalt-noroom").textContent).toContain("No room for");
  });

  it("adds the note of an unverified effect where the lists show one", async () => {
    await plan();
    const marked = EFFECTS.effects.filter((row) => row.x.length > 0).map((row) => row.n);
    expect(marked.length).toBeGreaterThan(0);
    const all = [...document.querySelectorAll("#exalt-plan-table .exalt-eff")];
    const shownMarked = all.filter((wrap) => marked.includes(button(wrap).textContent));
    expect(shownMarked.length).toBeGreaterThan(0);
    for (const wrap of shownMarked) expect(tip(wrap).textContent).toContain("Unverified");
    for (const wrap of all.filter((wrap) => !marked.includes(button(wrap).textContent))) expect(tip(wrap).textContent).not.toContain("Unverified");
  });

  it("is hidden until asked for, and a screen reader reads it as the description of the name", async () => {
    await shown();
    const wrap = eff(ROW("BACK").querySelector(".exalt-hint"));
    expect(tip(wrap).hidden).toBe(true);
    expect(button(wrap).hasAttribute("aria-expanded")).toBe(false); // (a tooltip trigger is not a disclosure: no "collapsed" is read)
    expect(button(wrap).getAttribute("aria-describedby")).toBe(tip(wrap).id);
    expect(tip(wrap).getAttribute("role")).toBe("tooltip");
    expect(button(wrap).getAttribute("type")).toBe("button");
    expect(button(wrap).hasAttribute("title")).toBe(false);
    const ids = [...document.querySelectorAll(".exalt-tip")].map((n) => n.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("shows on hover and goes when the pointer leaves", async () => {
    await shown();
    const wrap = eff(ROW("BACK").querySelector(".exalt-hint"));
    enter(wrap);
    expect(tip(wrap).hidden).toBe(false);
    expect(button(wrap).hasAttribute("aria-expanded")).toBe(false);
    // the description is read once, as the description of the name: the open text is not read again in the page's own order
    expect(tip(wrap).getAttribute("aria-hidden")).toBe("true");
    expect(button(wrap).getAttribute("aria-describedby")).toBe(tip(wrap).id);
    leave(wrap);
    expect(tip(wrap).hidden).toBe(true);
    expect(tip(wrap).hasAttribute("aria-hidden")).toBe(false);
  });

  it("shows on keyboard focus and goes on blur", async () => {
    await shown();
    const wrap = eff(ROW("BACK").querySelector(".exalt-hint"));
    button(wrap).focus();
    expect(tip(wrap).hidden).toBe(false);
    button(wrap).blur();
    expect(tip(wrap).hidden).toBe(true);
  });

  it("shows on a tap (click), stays while the pointer moves away, and a second tap closes it", async () => {
    await shown();
    const wrap = eff(ROW("BACK").querySelector(".exalt-hint"));
    button(wrap).click();
    expect(tip(wrap).hidden).toBe(false);
    leave(wrap);
    expect(tip(wrap).hidden).toBe(false);
    button(wrap).click();
    expect(tip(wrap).hidden).toBe(true);
  });

  it("closes on Escape (the focus stays), and a tap elsewhere closes it too", async () => {
    await shown();
    const wrap = eff(ROW("BACK").querySelector(".exalt-hint"));
    button(wrap).focus();
    expect(tip(wrap).hidden).toBe(false);
    escape(button(wrap));
    expect(tip(wrap).hidden).toBe(true);
    expect(document.activeElement).toBe(button(wrap));
    button(wrap).click();
    expect(tip(wrap).hidden).toBe(false);
    document.body.dispatchEvent(new Event("pointerdown", { bubbles: true }));
    expect(tip(wrap).hidden).toBe(true);
    // a tap inside the popup's own name is not "elsewhere"
    button(wrap).click();
    button(wrap).dispatchEvent(new Event("pointerdown", { bubbles: true }));
    expect(tip(wrap).hidden).toBe(false);
  });

  it("keeps the browser from scrolling the page while a text is open (the text is in the flow: a scroll would move the name from under the pointer and close it again)", async () => {
    await shown();
    const wrap = eff(ROW("BACK").querySelector(".exalt-hint"));
    expect(document.documentElement.classList.contains("exalt-tip-open")).toBe(false);
    enter(wrap);
    expect(document.documentElement.classList.contains("exalt-tip-open")).toBe(true);
    leave(wrap);
    expect(document.documentElement.classList.contains("exalt-tip-open")).toBe(false);
  });

  it("does not leave the mark on the page when the line with an open text is taken off", async () => {
    await shown();
    const wrap = eff(ROW("BACK").querySelector(".exalt-hint"));
    enter(wrap);
    expect(document.documentElement.classList.contains("exalt-tip-open")).toBe(true);
    chooseRole("melee");
    await waitFor(() => expect(hints("BACK")[0]).toContain("Alacrity"));
    expect(wrap.isConnected).toBe(false);
    expect(document.documentElement.classList.contains("exalt-tip-open")).toBe(false);
    // and when the lines go away for good (a tier with no open socket)
    const again = eff(ROW("BACK").querySelector(".exalt-hint"));
    enter(again);
    expect(document.documentElement.classList.contains("exalt-tip-open")).toBe(true);
    change("#sw-tier", "0");
    await waitFor(() => expect(allHints()).toHaveLength(0));
    expect(document.documentElement.classList.contains("exalt-tip-open")).toBe(false);
  });

  it("starts closed on a line drawn again for a new kit", async () => {
    await shown();
    button(eff(ROW("BACK").querySelector(".exalt-hint"))).click();
    chooseRole("melee");
    await waitFor(() => expect(hints("BACK")[0]).toContain("Alacrity"));
    expect(tip(eff(ROW("BACK").querySelector(".exalt-hint"))).hidden).toBe(true);
  });
});

// ---- what runs while the section is closed ------------------------------------------------------------------------------------------------------------------

describe("a closed section costs nothing but the hints", () => {
  const drawnCount = () => document.querySelectorAll("#exalt-plan > *").length + document.querySelectorAll("#exalt-lists > *").length;

  it("computes the hints for the default kit without the item table, and draws nothing of the section", async () => {
    const { calls } = await shown();
    expect(calls).not.toContain("/engine-manifest.json");
    expect(calls).not.toContain(ITEM_PATH);
    expect(drawnCount()).toBe(0);
    expect($("#exalt-plan-table")).toBeNull();
  });

  it("does not ask for the item table while the control's change is handled: it comes when the browser is idle, once, and the section stays undrawn", async () => {
    const { app, calls } = await shown();
    change("#sw-tier", "10");
    await waitFor(() => expect(app.exaltShown.tier).toBe(10));
    await tick();
    await tick();
    expect(calls).not.toContain("/engine-manifest.json"); // (nothing is fetched before the browser is idle)
    expect(calls).not.toContain(ITEM_PATH);
    expect(allHints()).toHaveLength(0); // (and no line of the kit that left stays)
    expect(idle.length).toBeGreaterThan(0);
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    expect(calls.filter((c) => c === ITEM_PATH)).toHaveLength(1);
    expect(drawnCount()).toBe(0); // (no draw of the section ran for any of this)
    // another view: the table is not asked for again
    change("#sw-tier", "4");
    await waitFor(() => expect(app.exaltShown.tier).toBe(4));
    change("#sw-tier", "10");
    await waitFor(() => expect(app.exaltShown.tier).toBe(10));
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    expect(calls.filter((c) => c === ITEM_PATH)).toHaveLength(1);
    expect(drawnCount()).toBe(0);
  });

  it("draws the section for the view that is shown when it is opened, and keeps it current after", async () => {
    const { app } = await shown();
    change("#sw-tier", "10");
    await waitFor(() => expect(app.exaltShown.tier).toBe(10));
    expect(drawnCount()).toBe(0);
    await openSection();
    await waitFor(() => expect($("#exalt-plan-lead").textContent).toContain("matched in your browser"));
    change("#sw-tier", "4");
    await waitFor(() => expect($("#exalt-plan-lead").textContent).toContain("as the site worked it out"));
  });

  it("does nothing for a kit that is being worked out, in the open section as well: no item table, no plan for the stand-in", async () => {
    const made = mount({ weights: () => new Promise(() => {}) });
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    await openSection();
    $("#buffs-raid").checked = true;
    $("#buffs-raid").dispatchEvent(new Event("change", { bubbles: true }));
    await waitFor(() => expect(made.app.exaltShown.pending).toBe(true));
    await waitFor(() => expect($("#exalt-plan-lead").textContent).toContain("Waiting"));
    expect($("#exalt-plan-table")).toBeNull();
    expect(allHints()).toHaveLength(0);
    runIdle();
    await tick();
    expect(made.calls).not.toContain(ITEM_PATH);
    expect(made.calls).not.toContain("/engine-manifest.json");
  });
});

describe("the link of a line when the section shows another kit", () => {
  it("switches the section to Wear this and goes to the row of the plan for that kit", async () => {
    const { app } = await shown();
    await openSection();
    const records = new Map(ITEMS.items.map((record) => [record.key ?? `w${record.id}`, record]));
    const hosts = [...new Set(EXALT.roles.tank.plan.map((row) => row.h))];
    const kit = Array.from({ length: 22 }, () => null);
    hosts.forEach((key, index) => (kit[index] = { key, name: `Mine ${index}`, tier: 4 }));
    app.setEquipKit({ kit, record: (key) => records.get(key) ?? null, defaults: ITEMS.defaults, setup: app.displayed.setup });
    await waitFor(() => expect($(".exalt-source").hidden).toBe(false));
    $('input[name="exalt-source"][value="equip"]').click();
    await waitFor(() => expect($("#exalt-plan-lead").textContent).toContain("Equip now"));
    const link = ROW("BACK").querySelector(".exalt-hint a.exalt-hint-plan");
    link.click();
    await waitFor(() => expect($("#exalt-plan-lead").textContent).toContain("Wear this"));
    expect($('input[name="exalt-source"][value="wear"]').checked).toBe(true);
    await waitFor(() => expect(document.activeElement?.id).toBe(link.getAttribute("href").slice(1)));
    expect(document.activeElement.closest("#exalt-plan-table")).not.toBeNull();
    expect(document.activeElement.textContent).toContain("Superior Healing");
  });
});

describe("the donor list when the item table could not be had", () => {
  it("is made against the kit the plan on show was made for, not the kit the visitor changed to", async () => {
    // the plan of the file (default kit) names an item as a donor that is not in the default kit but is in the kit the visitor changed to (the tier 10 kit has w90033)
    const odd = structuredClone(EXALT);
    odd.roles.tank.plan[1].d = "w90033";
    const { app } = await shown({ effects: odd, behaviour: { "/engine-manifest.json": "offline" } });
    await openSection();
    change("#sw-tier", "10");
    await waitFor(() => expect(app.exaltShown.tier).toBe(10));
    expect([...document.querySelectorAll("#kit-body a")].some((a) => a.getAttribute("href") === "/item/w90033/")).toBe(true);
    await waitFor(() => expect($("#exalt-plan-lead").textContent).toContain("Couldn't load the item list"));
    const donors = [...document.querySelectorAll("#exalt-donors li")].map((li) => li.textContent);
    expect(donors.some((text) => text.startsWith("w90033"))).toBe(true); // (the plan on show needs it, and the default kit does not have it)
    expect(donors).toHaveLength(6);
  });
});

// ---- the kit in the table when no solve is working on the settings ----------------------------------------------------------------------------------------------
//
// A setting that no shard answers (the haste box, the raid, a step of the priorities, a backstab requirement) draws the shard's kit as a stand-in, and the lines and the plan wait while the optimizer
// works the kit out (or the question about loading it is open). When the visitor says no, presses Stop, the optimizer fails, or the setting cannot be met, nothing works it out any more: the kit in the
// table stays, and the lines and the plan are for that kit, matched in the browser, with the words that say it is not the kit of the settings.

describe("the lines and the plan for the kit in the table when nothing works the settings out", () => {
  const records = new Map(ITEMS.items.map((record) => [record.key ?? `w${record.id}`, record]));
  const donors = new Map(
    Object.entries(EFFECTS.items).map(([key, [, , slots, classes, twoHand, arrival]]) => [
      key,
      itemInfo({ slots: slots.split(" "), classes: classes.split(" "), weapon: { skill: twoHand ? "2H" : "" }, tier_rule: arrival === 4 ? "drop" : arrival === 0 ? "fixed0" : "spell" }),
    ]),
  );
  const infos = (key) => (records.has(key) ? itemInfo(records.get(key), ITEMS.defaults) : (donors.get(key) ?? null));
  const matched = (role, kit, tier, setup) => planKit({ options: EXALT.roles[role], kit, items: infos, effects: new Map(EFFECTS.effects.map((row) => [row.id, row])), mass: EFFECTS.mass, classes: EXALT.classes, tier, setup });
  /** The matcher's rows for a kit that an item has to be put on (the rows of the plan that are not on the item already), made here from the data and not by the page. */
  const rowsFor = (role, kit, tier, setup) => matched(role, kit, tier, setup).rows.filter((row) => row.d !== row.h);
  /** The kit of a view of a shard of the page's own data (the one the page draws for the settings that no shard answers), in the shape the matcher takes. */
  const shardKit = (file, race, role, tier, setup) => {
    const shard = read(resolve(CONTRACT, `data/${file}.json`));
    const row = shard.rows.find((r) => r[0] === race && r[1] === role && r[2] === tier && r[3] === setup);
    return shard.kits[row[4]].map((index, place) => (index < 0 ? null : { place: PLACES[place], key: shard.items[index][0] })).filter(Boolean);
  };
  /** A kit of idents as the optimizer answers it, in the shape the matcher takes. */
  const identKit = (idents) => idents.map((ident, place) => (ident === null ? null : { place: PLACES[place], key: ident.slice(0, ident.lastIndexOf("@")) })).filter(Boolean);
  /** What is under the places of Wear this is exactly what the matcher says of the kit: the effects, and the place of each. */
  const expectHints = (rows) => {
    expect(rows.length).toBeGreaterThan(0);
    expect(allHints().map((node) => node.querySelector(".exalt-eff button").textContent).sort()).toEqual(rows.map((row) => effectName.get(row.e)).sort());
    for (const row of rows) expect(hints(row.p).some((text) => text.includes(effectName.get(row.e)))).toBe(true);
  };
  const [AC2] = REFERENCE.cases;
  const answer = (c = AC2) => ({ kind: "scenario", mode: "best-kit", status: "optimal", proven: true, label: null, F: c.F, value: c.value, kit: [...c.kit], buffs: [...c.buffs], hasteAssumed: c.hasteAssumed, elapsedMs: 12 });
  const NOT_FOR_SETTINGS = "precomputed answer, not for your settings";
  const NO_PLAN_YET = "Waiting for the kit to be worked out.";
  const DECLINED = "The optimizer was not loaded: the visitor chose to keep the precomputed answers.";

  /** The page with the stand-in for the optimizer's client, which answers the question as the real client does: a request after a no fails at once, with the code `declined`. */
  function working({ consent = "granted", ...options } = {}) {
    const engine = fakeEngine();
    engine.consent = consent;
    const run = engine.client.runScenario;
    engine.client.runScenario = (request, callbacks) => (engine.consent === "declined" ? Promise.reject(Object.assign(new Error(DECLINED), { code: "declined" })) : run(request, callbacks));
    return mount({ ...options, engine });
  }
  /** The visitor says no to the question: the requests that wait for the answer fail with the code `declined`. */
  function sayNo(engine) {
    engine.consent = "declined";
    for (const run of engine.runs) if (!run.settled) run.fail(Object.assign(new Error(DECLINED), { code: "declined" }));
  }
  const requests = (t, count) => vi.waitFor(() => expect(t.engine.runs).toHaveLength(count), { timeout: 4000, interval: 10 });
  const tickHaste = () => {
    $("#buffs-haste").checked = true;
    $("#buffs-haste").dispatchEvent(new Event("change", { bubbles: true }));
  };
  const idleHints = () => waitFor(() => (runIdle(), expect(allHints().length).toBeGreaterThan(0)));
  /** The page shown, with the hints of its first kit, and the haste box ticked: the kit in the table stands in for one the optimizer has to work out, and the lines are gone. */
  async function ticked(options) {
    const t = working(options);
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    tickHaste();
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(true));
    await requests(t, 1);
    expect(allHints()).toHaveLength(0);
    return t;
  }
  const standIn = (t) => shardKit("strict-own", "OGR", "tank", 4, t.app.shown.scenario.setup);

  it("after the visitor says no: the lines are the matcher's for the kit in the table, and the plan is for that kit, with words that say it is not for the settings", async () => {
    const t = working({ consent: "unknown" });
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    await openSection();
    tickHaste();
    await requests(t, 1);
    await waitFor(() => expect($("#exalt-plan-lead").textContent).toBe(NO_PLAN_YET)); // (the question is open: nothing is shown, as before)
    expect(allHints()).toHaveLength(0);
    expect($("#exalt-plan-table")).toBeNull();
    sayNo(t.engine);
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await waitFor(() => (runIdle(), expect($("#exalt-plan-table")).not.toBeNull()));
    expectHints(rowsFor("tank", standIn(t), 4, t.app.shown.scenario.setup));
    const lead = $("#exalt-plan-lead").textContent;
    expect(lead).not.toContain("Waiting");
    expect(lead).toContain("matched in your browser");
    expect(lead).toContain(NOT_FOR_SETTINGS);
    const planned = [...document.querySelectorAll("#exalt-plan-table tbody tr")].map((tr) => tr.cells[1].querySelector(".exalt-name").textContent);
    expect(planned.sort()).toEqual(matched("tank", standIn(t), 4, t.app.shown.scenario.setup).rows.map((row) => effectName.get(row.e)).sort());
  });

  it("after Stop: the same", async () => {
    const t = await ticked();
    const stop = [...document.querySelectorAll("#solve button")].find((button) => button.textContent === "Stop");
    stop.click();
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    expectHints(rowsFor("tank", standIn(t), 4, t.app.shown.scenario.setup));
    expect($("#solve .solve-text").textContent).toContain("Stopped");
  });

  it.each([
    ["a request the optimizer would not take", { code: "bad-request", message: "The weights are not what was expected." }],
    ["something the optimizer sent that was not expected", { code: "protocol", message: "x" }],
    ["a worker that failed", { code: "worker-failed", message: "The worker stopped." }],
    ["an error with no code", { code: undefined, message: "Something broke." }],
  ])("after an engine fault (%s): the same", async (_, { code, message }) => {
    const t = await ticked();
    t.engine.runs[0].fail(Object.assign(new Error(message), { code }));
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    expectHints(rowsFor("tank", standIn(t), 4, t.app.shown.scenario.setup));
    expect($("#solve .solve-text").textContent).toMatch(/Couldn't work out the kit/);
  });

  it("after an answer with no kit: the same", async () => {
    const t = await ticked();
    t.engine.runs[0].finish({ ...answer(), kit: null, status: "infeasible" });
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    expectHints(rowsFor("tank", standIn(t), 4, t.app.shown.scenario.setup));
    expect($("#solve .solve-text").textContent).toContain("The optimizer found no kit");
  });

  it("is hidden again by Try again (the settings are worked out again), and the lines come for the kit that is drawn", async () => {
    const t = await ticked();
    t.engine.runs[0].fail(Object.assign(new Error("The worker stopped."), { code: "worker-failed" }));
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    $("#solve button").click(); // Try again
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(true));
    await requests(t, 2);
    expect(allHints()).toHaveLength(0);
    t.engine.runs[1].finish(answer());
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    expectHints(rowsFor("tank", identKit(AC2.kit), 4, t.app.shown.scenario.setup)); // (the kit the optimizer drew, not the stand-in)
  });

  it("is hidden again when the visitor loads the optimizer after a no, and comes back for the kit the optimizer drew", async () => {
    const t = working({ consent: "unknown" });
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    tickHaste();
    await requests(t, 1);
    sayNo(t.engine);
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    expect($("#solve button").textContent).toBe("Load the optimizer");
    t.engine.consent = "granted";
    $("#solve button").click();
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(true));
    await requests(t, 2);
    expect(allHints()).toHaveLength(0);
    t.engine.runs[1].finish(answer());
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    expectHints(rowsFor("tank", identKit(AC2.kit), 4, t.app.shown.scenario.setup));
  });

  it("stays hidden while the optimizer works, and while the question is open", async () => {
    const t = working({ consent: "unknown" });
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    tickHaste();
    await requests(t, 1);
    await tick();
    expect(t.app.exaltShown.pending).toBe(true);
    expect(allHints()).toHaveLength(0);
    t.engine.agree(); // the visitor says yes: the request is sent, and the kit is worked out
    await waitFor(() => expect($("#solve .solve-text").textContent).toContain("Working out"));
    runIdle();
    await tick();
    expect(t.app.exaltShown.pending).toBe(true);
    expect(allHints()).toHaveLength(0);
  });

  it("after a no, a change of tier with the setting still on shows the lines for the new kit in the table, and not a plan that waits for ever", async () => {
    const t = working({ consent: "unknown" });
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    tickHaste();
    await requests(t, 1);
    sayNo(t.engine);
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    expectHints(rowsFor("tank", standIn(t), 4, t.app.shown.scenario.setup));
    change("#sw-tier", "10");
    await waitFor(() => expect(t.app.exaltShown.tier).toBe(10));
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false)); // (the request the new tier makes is refused at once, as the real client refuses it)
    await idleHints();
    expect(t.app.shown.state.buffs).toBe("own+haste"); // (the setting is still on)
    expectHints(rowsFor("tank", shardKit("strict-own", "OGR", "tank", 10, t.app.shown.scenario.setup), 10, t.app.shown.scenario.setup));
  });

  it("after Resists first and a no to the question (the visitor's report): the lines are for the kit in the table, and Reset priorities puts back those of the page's own kit", async () => {
    const t = working({ consent: "unknown" });
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    const baked = EXALT.roles.tank.plan.filter((row) => row.d !== row.h).length;
    expect(allHints()).toHaveLength(baked);
    $("#prio-preset-resists").click();
    await requests(t, 1);
    expect(t.app.exaltShown.pending).toBe(true);
    expect(allHints()).toHaveLength(0);
    sayNo(t.engine);
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    expect(t.app.shown.state.priorities).not.toBe(t.app.ownP); // (the steps are still chosen)
    expectHints(rowsFor("tank", standIn(t), 4, t.app.shown.scenario.setup));
    $("#prio-reset").click();
    await waitFor(() => expect(t.app.exaltShown.standIn).toBe(false));
    await idleHints();
    expect(allHints()).toHaveLength(baked);
  });

  it("does nothing for the answer the page was made with (it has no kit to match): the section is told nothing, and the lines stay", async () => {
    const made = working({ weights: () => new Promise(() => {}) });
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    const told = vi.fn();
    made.app.exaltWatchers.add(told);
    const before = made.app.exaltShown;
    expect(before.kit).toBeNull(); // (the answer the page was made with: the files name its items)
    made.app.setExaltStandIn(false);
    made.app.setExaltStandIn(true);
    expect(made.app.exaltShown).toBe(before);
    expect(told).not.toHaveBeenCalled();
    expect(allHints().length).toBeGreaterThan(0);
  });

  it("does nothing for a view that is not drawn yet either", async () => {
    const gate = new Promise(() => {}); // (the data of the view the address asks for never comes)
    const made = working({ search: "?race=TRL", gates: { "/data/pal-mnk-ber/strict-own.json": gate } });
    expect(made.app.exaltShown.race).toBe("TRL");
    expect(made.app.exaltShown.kit).toBeNull();
    const before = made.app.exaltShown;
    made.app.setExaltStandIn(false);
    made.app.setExaltStandIn(true);
    expect(made.app.exaltShown).toBe(before);
  });

  it("holds for a trio with a Rogue: a piercer in the main hand under a two-hander setup is impossible, and the lines stay for the kit in the table, with the status line's own sentence", async () => {
    const markup = readFileSync(resolve(HERE, "../fixtures/site/stab-markup.html"), "utf8");
    const at = PAGE_HTML.indexOf('id="assume-weapons"');
    const end = PAGE_HTML.indexOf("</fieldset>", at);
    const rogue = (PAGE_HTML.slice(0, end) + markup + PAGE_HTML.slice(end)).replace(/(<main id="main"[^>]*?)(>)/, "$1 data-piercing$2");
    const t = working({ html: rogue, search: "?stab=main&setup=2h" });
    runIdle();
    const status = () => $("#status .status-text")?.textContent ?? "";
    await waitFor(() => expect(status()).toContain("A two-hander fills the main hand"));
    expect(status()).toContain("The table shows the kit with no requirement.");
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    expect(t.app.shown.scenario.setup).toBe("2h");
    expectHints(rowsFor("tank", shardKit("strict-own", "OGR", "tank", 4, "2h"), 4, "2h"));
    expect(status()).toContain("A two-hander fills the main hand"); // (still said)
    expect(t.engine.runs).toHaveLength(0); // (nothing was asked of the optimizer)
  });

  // ---- the repair round: the question asked again, a chunk that comes late, the answer that is already no, the words ---------------------------------------------------------------

  const WEIGHTS_CHUNK = "../pipeline/trioforge/site/static/ui/weights.js";
  const rates = () => $("#prio-rates-text").textContent;
  const RATES_YET = "No rate for these settings yet: the kit shown is not worked out for them.";
  const RATES_FINAL = "No rate for these settings: the kit shown is not worked out for them.";
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const WAITING_FOR_ANSWER = "The optimizer is waiting for your answer to the question below.";

  it("while the question is asked again (Load the optimizer after a no), the lines and the plan wait for its answer, and a no brings them back", async () => {
    const t = working({ consent: "unknown" });
    let resolveAsk;
    t.engine.client.askConsent = vi.fn(() => new Promise((resolve) => (resolveAsk = resolve))); // (the visitor has not answered)
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    await openSection();
    tickHaste();
    await requests(t, 1);
    sayNo(t.engine);
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await waitFor(() => (runIdle(), expect($("#exalt-plan-table")).not.toBeNull()));
    expectHints(rowsFor("tank", standIn(t), 4, t.app.shown.scenario.setup));
    $("#solve button").click(); // Load the optimizer: the question is open again
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(true));
    await waitFor(() => expect($("#exalt-plan-lead").textContent).toBe(NO_PLAN_YET));
    expect(allHints()).toHaveLength(0);
    expect($("#exalt-plan-table")).toBeNull();
    expect($("#solve .solve-text").textContent).toBe(WAITING_FOR_ANSWER); // (the line says what is true at this moment, and not that the optimizer was not loaded)
    const aloudAfterNo = [];
    new MutationObserver(() => aloudAfterNo.push($("#announce").textContent)).observe($("#announce"), { childList: true, characterData: true, subtree: true });
    resolveAsk(false); // no again
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await waitFor(() => (runIdle(), expect($("#exalt-plan-table")).not.toBeNull()));
    expectHints(rowsFor("tank", standIn(t), 4, t.app.shown.scenario.setup));
    expect($("#exalt-plan-lead").textContent).toContain(NOT_FOR_SETTINGS);
    expect($("#solve .solve-text").textContent).toContain("The optimizer was not loaded"); // (and the line of a no is back, with its button)
    expect([...document.querySelectorAll("#solve button")].map((button) => button.textContent)).toEqual(["Load the optimizer"]);
    expect(aloudAfterNo).toEqual([]); // (the visitor has just said it: nothing is said again for the view that was shown)
    $("#solve button").click(); // and once more, now with a yes
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(true));
    expect(allHints()).toHaveLength(0);
    t.engine.consent = "granted";
    resolveAsk(true);
    await requests(t, 2);
    expect(t.app.exaltShown.pending).toBe(true);
    t.engine.runs[1].finish(answer());
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    expectHints(rowsFor("tank", identKit(AC2.kit), 4, t.app.shown.scenario.setup));
  });

  /** The page after a no, with the question asked again and not yet answered: `resolve(answer)` answers it. */
  async function asked() {
    const t = working({ consent: "unknown" });
    const door = {};
    t.engine.client.askConsent = vi.fn(() => new Promise((resolve) => (door.resolve = resolve)));
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    tickHaste();
    await requests(t, 1);
    sayNo(t.engine);
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    $("#solve button").click(); // Load the optimizer: the question is open again
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(true));
    return { t, door };
  }

  it("a change of view while the question is asked again: the lines of the new view wait for the answer, and a yes works out the kit of the view that is shown", async () => {
    const { t, door } = await asked();
    change("#sw-tier", "10");
    await waitFor(() => expect(t.app.exaltShown.tier).toBe(10));
    expect(t.app.exaltShown.pending).toBe(true); // (the question is open: the lines of the view shown wait for its answer)
    expect($("#solve .solve-text").textContent).toBe(WAITING_FOR_ANSWER);
    await wait(450); // (longer than the pause before a request goes out)
    expect(t.engine.runs).toHaveLength(1); // (nothing is asked of the client while the question is open: it would be refused)
    expect(allHints()).toHaveLength(0);
    t.engine.consent = "granted";
    door.resolve(true); // yes
    await requests(t, 2);
    expect(t.engine.runs[1].request.tier).toBe(10); // (the kit of the settings that are shown now, not of the view the question was asked for)
    expect(t.app.exaltShown.pending).toBe(true);
    expect($("#solve .solve-text").textContent).not.toContain("not loaded");
    t.engine.runs[1].finish(answer());
    await waitFor(() => expect($("#solve h3")?.textContent).toBe("Solved for your settings"));
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    expectHints(rowsFor("tank", identKit(AC2.kit), 10, t.app.shown.scenario.setup));
  });

  it("a change of view while the question is asked again: a no shows the lines of the view that is shown, and says it once, naming that view", async () => {
    const { t, door } = await asked();
    change("#sw-tier", "10");
    await waitFor(() => expect(t.app.exaltShown.tier).toBe(10));
    expect(t.app.exaltShown.pending).toBe(true);
    const aloud = [];
    new MutationObserver(() => aloud.push($("#announce").textContent)).observe($("#announce"), { childList: true, characterData: true, subtree: true });
    door.resolve(false); // no
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    expectHints(rowsFor("tank", shardKit("strict-own", "OGR", "tank", 10, t.app.shown.scenario.setup), 10, t.app.shown.scenario.setup));
    expect($("#solve .solve-text").textContent).toContain("The optimizer was not loaded");
    expect([...document.querySelectorAll("#solve button")].map((button) => button.textContent)).toEqual(["Load the optimizer"]);
    expect(aloud).toHaveLength(1);
    expect(aloud[0]).toContain("Tier +10");
    expect(aloud[0]).toContain("The optimizer was not loaded");
    expect(t.engine.runs).toHaveLength(1);
  });

  it("after a chunk of the weights that could not be had, the lines are for the kit in the table, and wait again when a later load of the chunk starts working the settings out", async () => {
    let attempts = 0;
    const t = working({ weights: () => ((attempts += 1) === 1 ? Promise.reject(new Error("no chunk")) : import(WEIGHTS_CHUNK)) });
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    tickHaste();
    await waitFor(() => expect($("#status").textContent).toContain("precomputed answer")); // (the status line says the table is the precomputed one)
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    expectHints(rowsFor("tank", standIn(t), 4, t.app.shown.scenario.setup));
    $("#assume-weights").open = true; // a later use of the control asks for the chunk again, and it comes
    $("#assume-weights").dispatchEvent(new Event("toggle"));
    await requests(t, 1);
    expect(attempts).toBe(2);
    expect(t.app.exaltShown.pending).toBe(true);
    expect(allHints()).toHaveLength(0);
    t.engine.runs[0].finish(answer());
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    expectHints(rowsFor("tank", identKit(AC2.kit), 4, t.app.shown.scenario.setup));
  });

  it("a view drawn while the chunk of the weights is on its way waits for it, whatever the last view ended in", async () => {
    let attempts = 0;
    const t = working({ weights: () => ((attempts += 1) === 1 ? Promise.reject(new Error("no chunk")) : new Promise(() => {})) }); // (the second try never comes)
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    tickHaste();
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false)); // (the chunk could not be had: the lines are the table's)
    change("#sw-tier", "10");
    await waitFor(() => expect(t.app.exaltShown.tier).toBe(10));
    expect(attempts).toBe(2);
    expect(t.app.exaltShown.pending).toBe(true);
    await tick();
    expect(allHints()).toHaveLength(0);
  });

  it("after a no, a later change does not start a request to be refused: no Working out, no Stop, one thing said aloud that names the new view, and the lines are for the new kit at once", async () => {
    const t = working({ consent: "unknown" });
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    tickHaste();
    await requests(t, 1);
    sayNo(t.engine);
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await idleHints();
    const solveTexts = [];
    new MutationObserver(() => solveTexts.push($("#solve").textContent)).observe($("#solve"), { childList: true, characterData: true, subtree: true });
    const aloud = [];
    new MutationObserver(() => aloud.push($("#announce").textContent)).observe($("#announce"), { childList: true, characterData: true, subtree: true });
    change("#sw-tier", "10");
    await waitFor(() => expect(t.app.exaltShown.tier).toBe(10));
    expect(t.app.exaltShown.pending).toBe(false); // (at once: no wait for a request that the client refuses)
    await wait(450); // (longer than the pause before a request goes out)
    expect(t.engine.runs).toHaveLength(1);
    expect(solveTexts.filter((text) => text.includes("Working out"))).toEqual([]);
    expect([...document.querySelectorAll("#solve button")].map((button) => button.textContent)).toEqual(["Load the optimizer"]);
    expect($("#solve .solve-text").textContent).toContain("The optimizer was not loaded");
    expect(aloud).toHaveLength(1); // (exactly one: the change is told, once, to a visitor who cannot see the table)
    expect(aloud[0]).toContain("Tier +10"); // (it names the new view, and not only what the last one was told)
    expect(aloud[0]).toContain("The optimizer was not loaded");
    expect(aloud.concat(solveTexts).filter((text) => text.includes("Working out"))).toEqual([]);
    await idleHints();
    expectHints(rowsFor("tank", shardKit("strict-own", "OGR", "tank", 10, t.app.shown.scenario.setup), 10, t.app.shown.scenario.setup));
  });

  it("says something true while the plan for the kit in the table is being matched: not that the kit is waited for", async () => {
    let release;
    const gate = new Promise((resolve) => (release = resolve));
    const t = working({ consent: "unknown", gates: { "/engine-manifest.json": gate } }); // (the item list of the site is slow)
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    await openSection();
    tickHaste();
    await requests(t, 1);
    await waitFor(() => expect($("#exalt-plan-lead").textContent).toBe(NO_PLAN_YET));
    sayNo(t.engine);
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await waitFor(() => expect($("#exalt-plan-lead").textContent).toBe("Matching the plan to the kit shown…"));
    expect(t.calls).toContain("/engine-manifest.json"); // (it is the item list that is waited for)
    release();
    await waitFor(() => expect($("#exalt-plan-lead").textContent).toContain(NOT_FOR_SETTINGS));
  });

  it("words the stand-in lead with the page's own term, for every state that nothing works out", async () => {
    const t = working({ consent: "unknown" });
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    await openSection();
    tickHaste();
    await requests(t, 1);
    sayNo(t.engine);
    await waitFor(() => expect(t.app.exaltShown.pending).toBe(false));
    await waitFor(() => (runIdle(), expect($("#exalt-plan-table")).not.toBeNull()));
    expect($("#exalt-plan-lead").textContent).toBe("For the kit shown in Wear this (Tank, Ogre, +4), matched in your browser. It is the precomputed answer, not for your settings.");
    expect($("#exalt-plan-lead").textContent).not.toMatch(/precomputed kit|the one for your/);
  });

  it("the rates line says that there is no rate for the settings, and not that there is none yet, once nothing works them out (a no, a Stop, a fault), and says yet while the question is open or a solve runs", async () => {
    const t = working({ consent: "unknown" });
    runIdle();
    await waitFor(() => expect(allHints().length).toBeGreaterThan(0));
    tickHaste();
    await requests(t, 1);
    $("#prio-rates-show").click();
    await waitFor(() => expect(rates()).toBe(RATES_YET)); // (the question is open)
    sayNo(t.engine);
    await waitFor(() => expect(rates()).toBe(RATES_FINAL)); // (a no)
    t.engine.consent = "granted";
    $("#solve button").click(); // Load the optimizer
    await requests(t, 2);
    await waitFor(() => expect(rates()).toBe(RATES_YET)); // (a solve runs)
    [...document.querySelectorAll("#solve button")].find((button) => button.textContent === "Stop").click();
    await waitFor(() => expect(rates()).toBe(RATES_FINAL)); // (a Stop)
    $("#solve button").click(); // Try again
    await requests(t, 3);
    await waitFor(() => expect(rates()).toBe(RATES_YET));
    t.engine.runs[2].fail(Object.assign(new Error("The worker stopped."), { code: "worker-failed" }));
    await waitFor(() => expect(rates()).toBe(RATES_FINAL)); // (a fault)
  });

  it("the rates line says it too for a backstab requirement that no kit can meet", async () => {
    const markup = readFileSync(resolve(HERE, "../fixtures/site/stab-markup.html"), "utf8");
    const at = PAGE_HTML.indexOf('id="assume-weapons"');
    const end = PAGE_HTML.indexOf("</fieldset>", at);
    const rogue = (PAGE_HTML.slice(0, end) + markup + PAGE_HTML.slice(end)).replace(/(<main id="main"[^>]*?)(>)/, "$1 data-piercing$2");
    const t = working({ html: rogue, search: "?stab=main&setup=2h" });
    runIdle();
    await waitFor(() => expect($("#status .status-text")?.textContent ?? "").toContain("A two-hander fills the main hand"));
    $("#prio-rates-show").click();
    await waitFor(() => expect(rates()).toBe(RATES_FINAL));
    expect(t.engine.runs).toHaveLength(0);
    // and when the requirement is made impossible while the line is open and a request works: the line changes with it
    document.body.replaceChildren();
    const open = working({ html: rogue, search: "?stab=any&setup=2h" });
    await requests(open, 1);
    $("#prio-rates-show").click();
    await waitFor(() => expect(rates()).toBe(RATES_YET));
    $("#sw-stab").value = "main";
    $("#sw-stab").dispatchEvent(new Event("change", { bubbles: true }));
    await waitFor(() => expect(rates()).toBe(RATES_FINAL));
  });
});
