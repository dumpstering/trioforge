// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// The line under the kit about an item whose negative stats grow with its tier (the rule tier.negatives_grow), as the page code draws it: the contract copy of the trio page with the two marks that
// the template writes where its world has such an item, `data-negatives` (the keys of the items of the item table that have the marker) and `data-negatives-baked` (`place:key` for each place of the baked kit that
// holds one). The baked kit's line is the page's own; the line of any other kit is made from the keys of the items of its rows. No marked item, no line (a page of the frozen world has neither mark).

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it, vi } from "vitest";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";
import { NEGATIVES_KIT_LINE, negativesKitWords } from "../pipeline/trioforge/site/static/format.js";
import { stayingWords } from "../pipeline/trioforge/site/static/ui/motes.js";
import { makeSite, siteFetch } from "./engine-site-fixture.mjs";
import { $, $$, mountPage, tableOf } from "./upgrade-helpers.mjs";
import { ITEMS, addByName, equipStep, fakeEngine, kitOf, mountAnswer } from "./upgrade-answer-helpers.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const CONTRACT = resolve(ROOT, "fixtures/site/contract");
const shardFile = (name) => JSON.parse(readFileSync(resolve(CONTRACT, `data/${name}.json`), "utf8"));
const encode = (value) => new TextEncoder().encode(JSON.stringify(value));

afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

/** The page with its code started; `marks` are the attributes of the main element (`data-negatives`, `data-negatives-baked`). */
async function open(marks = {}) {
  mountPage("");
  const main = document.getElementById("main");
  main.dataset.ev = "wiki";
  for (const [name, value] of Object.entries(marks)) main.setAttribute(name, value);
  const site = makeSite();
  site.files.set("/engine-manifest.json", encode(site.manifestJson));
  const net = siteFetch(site);
  const fetchImpl = async (url, init) => {
    const path = new URL(String(url), "https://trioforge.test").pathname;
    const view = /^\/data\/pal-mnk-ber\/(.+)\.json$/.exec(path);
    if (view === null) return net.fetchImpl(url, init);
    return { ok: true, status: 200, json: async () => structuredClone(shardFile(view[1])) };
  };
  const engine = fakeEngine();
  const app = initTrio({ document, window, fetch: fetchImpl, reload: vi.fn(), loadEngine: engine.loadEngine, loadWeights: vi.fn(() => import("../pipeline/trioforge/site/static/ui/weights.js")) });
  await app.whenIdle();
  return app;
}

const said = () => ($("#negatives") === null || $("#negatives").hidden ? null : $("#negatives").textContent);
const rowName = (index) => $$("#kit-body tr")[index].querySelector('[data-f="name"]').textContent;

describe("the words", () => {
  it("are the sentence of the spec, with the item's name and the tier of the kit", () => {
    expect(NEGATIVES_KIT_LINE).toBe("{item} costs more the higher it goes: its negative stats are counted at {tier}.");
    expect(negativesKitWords("Rod of Invented Costs", 11)).toBe("Rod of Invented Costs costs more the higher it goes: its negative stats are counted at +11.");
    expect(negativesKitWords("Tom's $& Rod", 4)).toBe("Tom's $& Rod costs more the higher it goes: its negative stats are counted at +4."); // (a name is text, not a pattern)
  });
});

describe("the line under the baked kit", () => {
  it("names the item of each place the page marks, at the tier the page opens on", async () => {
    await open({ "data-negatives": "w1 w2", "data-negatives-baked": "0:w1 5:w2" });
    const tier = Number($("#sw-tier").value);
    expect(said()).toBe(`${negativesKitWords(rowName(0), tier)} ${negativesKitWords(rowName(5), tier)}`);
    expect($("#negatives").className).toBe("hint");
    expect($("#kit").nextElementSibling === $("#negatives") || $("#kit").parentElement.contains($("#negatives"))).toBe(true);
  });

  it("is not there on a page of a world with no such item (the frozen world's page has neither mark)", async () => {
    await open();
    expect($("#negatives")).toBeNull();
  });

  it("is not there when the world has such items and the baked kit wears none", async () => {
    await open({ "data-negatives": "w1", "data-negatives-baked": "" });
    expect(said()).toBeNull();
  });

  it("is made again for the kit of a view the page paints from a shard, from the keys of the items of its rows, at that view's tier, and goes when that kit wears none", async () => {
    const [cap] = shardFile("wiki-own").items; // (the first item of the shard: key, name, tier rule, ...)
    await open({ "data-negatives": `${cap[0]} wno-such`, "data-negatives-baked": "" });
    const tier = $("#sw-tier");
    const seen = [];
    for (const value of ["0", "10", "4"]) {
      tier.value = value;
      tier.dispatchEvent(new Event("change", { bubbles: true }));
      await vi.waitFor(() => expect($("#tier-label, [data-f='tier']")).toBeTruthy());
      await new Promise((resolve) => setTimeout(resolve, 60));
      const names = $$("#kit-body tr").map((tr) => tr.querySelector('[data-f="name"]').textContent);
      seen.push(names.includes(cap[1]));
      if (names.includes(cap[1])) expect(said(), value).toBe(negativesKitWords(cap[1], Number(value)));
      else expect(said(), value).toBeNull();
    }
    expect(seen.some(Boolean)).toBe(true); // (the check above ran for a kit that wears it)
  });
});

describe("the end of the list of motes", () => {
  const records = new Map([
    ["w1", { name: "Rod of Invented Costs", negatives: "grow", tier_rule: "drop" }],
    ["w2", { name: "Bracer of Invented Costs", negatives: "grow", tier_rule: "drop" }],
    ["w3", { name: "Cap of Plain Gains", tier_rule: "drop" }],
    ["w4", { name: "Ring that Stays", negatives: "grow", tier_rule: "never" }],
  ]);
  const name = (key) => records.get(key).name;
  const places = [
    { slotIndex: 0, key: "w1", tier: 4 },
    { slotIndex: 1, key: "w2", tier: 10 },
    { slotIndex: 2, key: "w3", tier: 4 },
    { slotIndex: 3, key: "w4", tier: 0 },
  ];

  it("says of an item with growing negatives that it stays where it is, at the tier the run left it at", () => {
    expect(stayingWords(places, [], records, name)).toBe(" Rod of Invented Costs stays at +4: another tier would gain nothing or cost more than it gives.");
    expect(stayingWords(places, [{ place: 0, to: 6 }, { place: 2, to: 10 }], records, name)).toBe(" Rod of Invented Costs stays at +6: another tier would gain nothing or cost more than it gives.");
  });

  it("names none that is at +10 or above, none that cannot be upgraded, and none that is not marked", () => {
    expect(stayingWords(places.slice(1), [], records, name)).toBe("");
    expect(stayingWords([{ slotIndex: 0, key: "w1", tier: 11 }], [], records, name)).toBe("");
    expect(stayingWords([], [], records, name)).toBe("");
  });

  it("names each one, in the order of the kit, and a hidden new item by the page's own words for it", () => {
    const two = [{ slotIndex: 0, key: "w1", tier: 0 }, { slotIndex: 1, key: "w2", tier: 9 }];
    expect(stayingWords(two, [], records, name)).toBe(
      " Rod of Invented Costs stays at +0: another tier would gain nothing or cost more than it gives. Bracer of Invented Costs stays at +9: another tier would gain nothing or cost more than it gives.",
    );
    expect(stayingWords(two.slice(0, 1), [], records, () => "A new item (hidden)")).toBe(" A new item (hidden) stays at +0: another tier would gain nothing or cost more than it gives.");
  });
});

describe("the Upgrade section", () => {
  const GROW = "is valued at the tier shown. Raising it makes its negative stats larger, so a raise can cost value; a step that would cost is not listed.";
  const marked = (changes) => tableOf(ITEMS.map((item) => (item.name in changes ? { ...item, ...changes[item.name] } : item)));
  const text = (selector) => ($(selector)?.textContent ?? "").replace(/\s+/g, " ").trim();
  async function owning(items) {
    const t = mountAnswer({ pauseMs: 0, items });
    addByName("tarn signet", "4");
    await vi.waitFor(() => expect(t.engine.runs).toHaveLength(1), { timeout: 5000, interval: 5 });
    return t;
  }

  it("says of an owned item with growing negatives that its figures are at the tier shown and a raise can cost value, once, with the item's name", async () => {
    const t = await owning(marked({ "Tarn Signet": { negatives: "grow" } }));
    t.engine.runs[0].onStep(equipStep({ kit: kitOf({ 11: "w80301@4" }) }));
    expect(text("#upgrade-negatives")).toBe(`Tarn Signet ${GROW}`);
    expect($("#upgrade-negatives").hidden).toBe(false);
    expect($("#upgrade-negatives").className).toBe("note");
  });

  it("says nothing for an item that is not marked, or that cannot be upgraded, and goes with the answer", async () => {
    const plain = await owning(marked({}));
    plain.engine.runs[0].onStep(equipStep({ kit: kitOf({ 11: "w80301@4" }) }));
    expect($("#upgrade-negatives").hidden).toBe(true);
    document.body.innerHTML = "";
    const fixed = await owning(marked({ "Tarn Signet": { negatives: "grow", tier_rule: "never" } }));
    fixed.engine.runs[0].onStep(equipStep({ kit: kitOf({ 11: "w80301@4" }) }));
    expect($("#upgrade-negatives").hidden).toBe(true);
    document.body.innerHTML = "";
    const t = await owning(marked({ "Tarn Signet": { negatives: "grow" } }));
    t.engine.runs[0].onStep(equipStep({ kit: kitOf({ 11: "w80301@4" }) }));
    expect($("#upgrade-negatives").hidden).toBe(false);
    $("#upgrade-owned button").click(); // Remove: the last row
    expect($("#upgrade-negatives").hidden).toBe(true);
    expect($("#upgrade-negatives").textContent).toBe("");
  });
});
