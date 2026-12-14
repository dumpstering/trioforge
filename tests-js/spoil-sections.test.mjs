// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// The sections of a trio page that name items (the gear a visitor has and picks from, the answer of the Upgrade section, the section Effects to exalt) under the spoiler filter: each place that writes the name,
// the stats or the source of an item says which item it is, so that the filter hides the new ones; what is announced does not name a new item that is hidden; the picker lists no hidden item (a visitor who types a
// whole name has it); and an item a visitor adds by its name is theirs and is shown. Run in jsdom with the real rules of the stylesheet that hide, on the sections' own harnesses. Every name is invented.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { initSpoil } from "../pipeline/trioforge/site/static/spoil.js";
import { SPOIL_KEY } from "../pipeline/trioforge/site/static/spoil-flag.js";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";
import { costOf, equipStep, ended, flush, kitOf, mountAnswer, pathStep } from "./upgrade-answer-helpers.mjs";
import { addition, finishSet, finishSlots, given, toggle } from "./upgrade-more-helpers.mjs";
import { $, $$, press, type } from "./upgrade-helpers.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const STATIC = resolve(HERE, "../pipeline/trioforge/site/static");
const RULES = /\/\* ---- the spoiler filter ---- \*\/([\s\S]*?)\/\* ---- header and footer ---- \*\//.exec(readFileSync(resolve(STATIC, "site.css"), "utf8"))[1];
const HEADER = `<header class="site-header"><div class="wrap bar"><a class="brand" href="/">TrioForge</a></div><p class="wrap data-strip">Data: 2026-10-14</p></header>`; // (the line of the data, at the end of which the page script puts the switch)
// the invented items of the answer's tests (upgrade-answer-helpers.mjs): a signet (w80301), a bracer (w80302) and a helm (w80304)
const SIGNET = "Tarn Signet";
const HELM = "Dunmere Helm";
const BRACER = "Quillmark Bracer";

let spoil = null;
beforeEach(() => {
  window.localStorage.clear();
  document.documentElement.removeAttribute("data-spoil");
  document.documentElement.removeAttribute("data-spoil-ready");
  document.head.innerHTML = `<title>The trio</title><style>${RULES}</style>`;
});
afterEach(() => {
  spoil?.turnOff();
  spoil = null;
  vi.useRealTimers();
  vi.restoreAllMocks();
  document.body.replaceChildren();
});

/** The filter, on, for the page that is in the document: the list of new items is `keys`. What the sections are given is a handle that asks it (it is made before the page, as the page code makes it). */
function filter(keys, { on = true } = {}) {
  if (on) window.localStorage.setItem(SPOIL_KEY, "1");
  document.body.insertAdjacentHTML("afterbegin", HEADER);
  const release = $("#main").dataset.release;
  window.fetch = vi.fn(async () => ({ ok: true, json: async () => ({ release, keys }) }));
  spoil = initSpoil({ document, window });
  return spoil;
}
const handle = { hides: (key) => spoil?.hides(key) ?? false, reveal: (key) => spoil?.reveal(key) };
const settle = async () => {
  for (let i = 0; i < 6; i += 1) await new Promise((resolve) => setTimeout(resolve, 0));
};
const shown = (node) => {
  for (let at = node; at !== null && at !== document.documentElement; at = at.parentElement) {
    if (window.getComputedStyle(at).display === "none" || at.hidden) return false;
  }
  return true;
};
function readable(within = document.body) {
  const found = [];
  const walk = (node) => {
    if (node.nodeType === 3) found.push(node.textContent);
    else if (node.nodeType === 1 && window.getComputedStyle(node).display !== "none" && !node.hidden) {
      for (const name of ["aria-label", "title"]) if (node.getAttribute(name)) found.push(node.getAttribute(name));
      node.childNodes.forEach(walk);
    }
  };
  walk(within);
  return found.join(" ").replace(/\s+/g, " ");
}

describe("the gear a visitor has", () => {
  it("is a row for each item, which names the item: the filter hides the row, its tier and its button, with a placeholder, and a row of another item stays", async () => {
    const t = mountAnswer({ pauseMs: 0, spoil: handle });
    filter(["w80301"]);
    await settle();
    t.gear.restore([["w80301", 4, 1], ["w80302", 0, 1]]);
    await settle();
    const rows = $$("#upgrade-owned > li.owned-row");
    expect(rows.map((li) => li.getAttribute("data-item"))).toEqual(["w80302", "w80301"]); // (by name: Quillmark, Tarn)
    expect(shown(rows[0])).toBe(true);
    expect(shown(rows[1])).toBe(false);
    expect(readable($("#upgrade"))).not.toContain(SIGNET);
    expect(readable($("#upgrade"))).toContain(BRACER);
    expect($("#upgrade-owned .spoil-hold button").getAttribute("aria-label")).toBe("Show the new item in Upgrade from the gear you have");
    expect($$("#upgrade-owned .spoil-hold")).toHaveLength(1);
    // the remove button of a hidden row is out of the accessibility tree with it
    expect([...$$("#upgrade-owned button")].filter(shown).map((b) => b.getAttribute("aria-label") ?? b.textContent)).toEqual([`Remove ${BRACER} +0`, "Show the new item in Upgrade from the gear you have"]);
  });

  it("does not name a hidden item in what it announces when a row is removed or an item is chosen", async () => {
    const t = mountAnswer({ pauseMs: 0, spoil: handle });
    filter(["w80301"]);
    await settle();
    t.gear.restore([["w80301", 4, 1], ["w80302", 0, 1]]);
    await settle();
    $$("#upgrade-owned > li.owned-row")[1].querySelector("button.btn-quiet").click();
    await settle();
    expect(t.said.at(-1)).toBe("Removed a new item (hidden) +4.");
    expect(t.said.join(" ")).not.toContain(SIGNET);
  });

  it("lists no hidden item to pick, counts none, and takes one whose whole name is typed, which it shows", async () => {
    const t = mountAnswer({ pauseMs: 0, spoil: handle });
    filter(["w80301"]);
    await settle();
    type($("#upgrade-pick"), "tarn");
    expect($$("#upgrade-list li")).toHaveLength(0);
    type($("#upgrade-pick"), "quill");
    expect($$("#upgrade-list li").map((li) => li.querySelector(".li-name").textContent)).toEqual([BRACER]);
    type($("#upgrade-pick"), "Tarn Signet");
    $("#upgrade-tier").value = "4";
    $("#upgrade-add").click();
    await settle();
    expect($$("#upgrade-owned > li.owned-row").map((li) => li.getAttribute("data-item"))).toEqual(["w80301"]);
    expect(shown($("#upgrade-owned > li.owned-row"))).toBe(true); // (typed by the visitor: theirs)
    expect(t.said.at(-1)).toContain(SIGNET);
    expect(spoil.hides("w80301")).toBe(false);
  });

  it("with the filter off, lists every item and hides nothing", async () => {
    const t = mountAnswer({ pauseMs: 0, spoil: handle });
    filter(["w80301"], { on: false });
    await settle();
    type($("#upgrade-pick"), "tarn");
    expect($$("#upgrade-list li")).toHaveLength(1);
    t.gear.restore([["w80301", 4, 1]]);
    await settle();
    expect(shown($("#upgrade-owned > li.owned-row"))).toBe(true);
  });
});

describe("the answer of the Upgrade section", () => {
  async function answerWith(keys) {
    const t = mountAnswer({ pauseMs: 0, spoil: handle });
    filter(keys);
    await settle();
    t.gear.restore([["w80301", 4, 1]]);
    await given(t, 1);
    return t;
  }

  it("marks each place of Equip now with its item, and hides a new one, its tier and its note, but not the slot", async () => {
    const t = await answerWith(["w80301"]);
    const run = t.engine.runs[0];
    run.onStep(equipStep({ kit: kitOf({ 11: "w80301@4", 12: "w80302@0" }) }));
    run.finish(ended("no-gain", 0));
    await flush();
    await settle();
    const rows = $$("#upgrade-equip tbody tr");
    const finger = rows[11];
    expect(finger.querySelector(".owned-name").getAttribute("data-item")).toBe("w80301");
    expect(finger.querySelector(".owned-name").getAttribute("data-where")).toBe(finger.querySelector("th").textContent);
    expect(shown(finger.querySelector(".owned-name"))).toBe(false);
    expect(shown(finger.querySelector("th"))).toBe(true);
    expect(finger.querySelector(".spoil-hold button").getAttribute("aria-label")).toBe(`Show the new item in ${finger.querySelector("th").textContent}`);
    expect(shown(rows[12].querySelector(".owned-name"))).toBe(true);
    expect(readable($("#upgrade-equip"))).toContain(BRACER);
    expect(readable($("#upgrade-equip"))).not.toContain(SIGNET);
  });

  it("marks the next step and each step after it with its item (the name has the placeholder, the gain, the source and the cost go with it), and does not name a hidden item in what it says", async () => {
    const t = await answerWith(["w80304"]);
    const run = t.engine.runs[0];
    run.onStep(equipStep({ kit: kitOf({ 11: "w80301@4" }) }));
    run.onStep(pathStep(1, { ident: "w80304@4", kit: kitOf({ 0: "w80304@4" }), cost: { exp: 15, copiesAtArrival: 1, potentials: 0 } }));
    run.onStep(pathStep(2, { ident: "w80302@0", kit: kitOf({ 0: "w80304@4", 2: "w80302@0" }) }));
    run.finish(ended("no-gain", 2));
    await flush();
    await settle();
    const first = $("#upgrade-next .step");
    expect(first.querySelector(".step-what").getAttribute("data-item")).toBe("w80304");
    for (const part of first.querySelectorAll(".step-gain, .step-source, .step-cost")) expect(part.getAttribute("data-item-also"), part.className).toBe("w80304");
    expect(readable($("#upgrade-next"))).not.toContain(HELM);
    expect(readable($("#upgrade-next"))).not.toContain("Plane of Fear");
    expect($("#upgrade-next .spoil-hold")).not.toBe(null);
    const second = $("#upgrade-then-list > li");
    expect(second.querySelector(".step-what").getAttribute("data-item")).toBe("w80302");
    expect(readable($("#upgrade-then-list"))).toContain(BRACER);
    expect(t.spoken.join(" ")).toContain("Next step: a new item (hidden).");
    expect(t.spoken.join(" ")).not.toContain(HELM);
    // shown, the name is there
    $("#upgrade-next .spoil-hold button").click();
    await settle();
    expect(readable($("#upgrade-next"))).toContain(HELM);
  });

  it("marks the additions of a best set with their items", async () => {
    const t = await answerWith(["w80304", "w80301"]);
    const run = t.engine.runs[0];
    run.onStep(equipStep({ kit: kitOf({ 11: "w80301@4" }) }));
    run.finish(ended("no-gain", 0));
    await flush();
    await toggle("upgrade-sets");
    await given(t, 2);
    finishSet(t.engine.runs[1], { acquired: [addition("w80304@4", "new", costOf(4, 4)), addition("w80305@4", "new", costOf(0, 4))], kit: kitOf({ 0: "w80304@4", 4: "w80305@4" }), gain: 120 });
    await flush();
    await settle();
    const lines = $$("#upgrade-sets .steps > li");
    expect(lines).toHaveLength(2);
    expect(lines[0].querySelector(".step-what").getAttribute("data-item")).toBe("w80304");
    expect(lines[1].querySelector(".step-what").getAttribute("data-item")).toBe("w80305");
    expect(readable($("#upgrade-sets"))).not.toContain(HELM);
    expect(readable($("#upgrade-sets"))).toContain("Corbel Cap");
  });

  it("marks the item Equip now wears in a place and each swap of Every slot with its item, and the place that is asked about is in the name of the button", async () => {
    const t = await answerWith(["w80304", "w80301"]);
    const run = t.engine.runs[0];
    run.onStep(equipStep({ kit: kitOf({ 11: "w80301@4" }) }));
    run.finish(ended("no-gain", 0));
    await flush();
    await toggle("upgrade-slots");
    await given(t, 2);
    finishSlots(t.engine.runs[1], { 11: [{ ident: "w80302@4", delta: 50 }, { ident: "w80304@4", delta: 30 }] });
    await flush();
    await settle();
    const swaps = $$("#upgrade-slots-table .swaps > li:not(.spoil-hold)");
    expect(swaps.map((li) => li.getAttribute("data-item"))).toEqual(["w80302", "w80304"]);
    expect(swaps[0].getAttribute("data-where")).toBe(swaps[0].closest("tr").querySelector("th").textContent);
    expect(shown(swaps[0])).toBe(true); // (w80302 is not new)
    expect(shown(swaps[1])).toBe(false);
    expect($$("#upgrade-slots-table .slot-now [data-item]").map((n) => n.getAttribute("data-item"))).toEqual(["w80301"]);
    expect(readable($("#upgrade-slots-table"))).toContain(BRACER);
    expect(readable($("#upgrade-slots-table"))).not.toContain(HELM);
    expect(readable($("#upgrade-slots-table"))).not.toContain(SIGNET); // (the item that Equip now wears there is new, and is hidden)
  });
});

describe("the section Effects to exalt", () => {
  const WITH_EFFECTS = resolve(HERE, "../fixtures/site/contract-exalt");
  const CONTRACT = resolve(HERE, "../fixtures/site/contract");
  const read = (path) => JSON.parse(readFileSync(path, "utf8"));
  const EFFECTS = read(resolve(WITH_EFFECTS, "data/effects.json"));
  const EXALT = read(resolve(WITH_EFFECTS, "data/exalt.json"));
  const ITEMS = read(resolve(HERE, "../fixtures/site/results/items.json"));
  const ITEM_PATH = "/assets/engine/data/items-0123456789ABCDEF.json";

  it("marks the name of a host and of a donor, what goes with them, the donor list and the lines under the places of Wear this", async () => {
    document.body.innerHTML = readFileSync(resolve(WITH_EFFECTS, "trio-main.html"), "utf8");
    const answer = (body) => ({ ok: true, status: 200, json: async () => structuredClone(body) });
    const fetchFile = async (url) => {
      if (url === "/data/effects.json") return answer(EFFECTS);
      if (url === "/data/pal-mnk-ber/exalt.json") return answer(EXALT);
      if (url === "/engine-manifest.json") return answer({ data_release: EXALT.release, items: { path: ITEM_PATH } });
      if (url === ITEM_PATH) return answer({ data_release: EXALT.release, defaults: ITEMS.defaults, items: ITEMS.items });
      if (url === "/data/spoilers.json") return answer({ release: $("#main").dataset.release, keys: [] });
      return answer(read(resolve(CONTRACT, `data/${String(url).replace("/data/pal-mnk-ber/", "")}`)));
    };
    window.fetch = fetchFile;
    const app = initTrio({ document, window, fetch: fetchFile, spoil: handle });
    const section = $("#exalt");
    section.open = true;
    section.dispatchEvent(new Event("toggle"));
    await app.whenIdle();
    await new Promise((resolve) => setTimeout(resolve, 0));
    await app.whenIdle();
    const hosts = $$("#exalt-plan-table tbody tr th").map((th) => th.querySelector("[data-item]"));
    expect(hosts.length).toBeGreaterThan(0);
    for (const host of hosts) expect(host.getAttribute("data-item")).toMatch(/^w\d+$/);
    for (const th of $$("#exalt-plan-table tbody tr th")) expect(th.querySelector(".exalt-line").getAttribute("data-item-also")).toBe(th.querySelector("[data-item]").getAttribute("data-item"));
    for (const line of $$("#exalt-plan-table .exalt-line[data-item]")) {
      expect(line.textContent.startsWith("From ")).toBe(true);
      expect(line.querySelector("[data-item]")?.getAttribute("data-item")).toBe(line.getAttribute("data-item"));
    }
    for (const li of $$("#exalt-donors > li")) expect(li.getAttribute("data-item")).toMatch(/^w\d+$/);
    const hints = $$(".exalt-hint");
    expect(hints.length).toBeGreaterThan(0);
    for (const hint of hints) {
      // a line under a place of Wear this is about two items: the donor it names and the item of the place (that item may be a new one that the row hides: the line goes with it)
      const row = hint.closest("#kit-body tr");
      const hostKey = row.querySelector('[data-f="name"] a').getAttribute("href").split("/")[2];
      expect(hint.getAttribute("data-item").split(" ")).toHaveLength(2);
      expect(hint.getAttribute("data-item").split(" ")[1]).toBe(hostKey);
      expect(hint.getAttribute("data-item")).toMatch(/^w\d+ w\d+$/);
    }
  });
});
