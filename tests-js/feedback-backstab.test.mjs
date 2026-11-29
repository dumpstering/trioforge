// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// The line about the backstab for a kit that the optimizer worked out in the visitor's browser, through the real chunk of the weights (ui/weights.js) and the item table of the site: the chunk gives each item
// of the kit the mark `pierce` from the weapon skill of its record ("Piercing" or "1H Piercing"; "2H Piercing" and every other skill are not piercers), and the page draws the line from the kit it shows. The
// scaffolding is that of tests-js/reincarnation-page.test.mjs (the stand-in for the optimizer's client that the test drives). Every name in the item table is invented.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Shard } from "../pipeline/trioforge/site/static/shard.js";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";
import { ITEMS_BYTES, makeSite, siteFetch } from "./engine-site-fixture.mjs";
import { REFERENCE } from "./best-kit-harness.mjs";
import { $, $$, mountPage } from "./upgrade-helpers.mjs";
import { fakeEngine } from "./upgrade-answer-helpers.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const CONTRACT = resolve(ROOT, "fixtures/site/contract");
const shardFile = (name) => JSON.parse(readFileSync(resolve(CONTRACT, `data/${name}.json`), "utf8"));
const encode = (value) => new TextEncoder().encode(JSON.stringify(value));
const [AC2] = REFERENCE.cases;
const HEADING = "Solved for your settings";
const NONE = "Backstab: this kit has no piercing weapon that a Rogue can use. The game asks for one in the main hand, the off hand or an Any slot.";

afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

/** The item table of the fixture with the weapon skills of some records changed (`skills`: the key of an item to its new skill). */
function tableWith(skills) {
  const table = JSON.parse(ITEMS_BYTES.toString("utf8"));
  for (const record of table.items) {
    const key = record.key ?? `w${record.id}`;
    if (key in skills) record.weapon = { ...record.weapon, skill: skills[key] };
  }
  return encode(table);
}

/** The page of a trio with a Rogue (it has `data-piercing`), its code started, a site with the item table asked for, and the stand-in for the optimizer. */
function open({ skills = {}, search = "?reinc=3" } = {}) {
  mountPage("");
  document.getElementById("main").dataset.ev = "wiki";
  document.getElementById("main").setAttribute("data-piercing", "");
  window.history.replaceState(null, "", `/trio/pal-mnk-ber/${search}`);
  const site = makeSite({ items: tableWith(skills) });
  const engine = fakeEngine();
  site.files.set("/engine-manifest.json", encode(site.manifestJson));
  const net = siteFetch(site);
  engine.consent = "granted";
  const fetchImpl = async (url, init) => {
    const path = new URL(String(url), "https://trioforge.test").pathname;
    const view = /^\/data\/pal-mnk-ber\/(.+)\.json$/.exec(path);
    if (view === null) return net.fetchImpl(url, init);
    return { ok: true, status: 200, json: async () => structuredClone(shardFile(view[1])) };
  };
  const app = initTrio({ document, window, fetch: fetchImpl, reload: vi.fn(), loadEngine: engine.loadEngine, loadWeights: vi.fn(() => import("../pipeline/trioforge/site/static/ui/weights.js")) });
  return { app, engine };
}

const result = () => ({ kind: "scenario", mode: "best-kit", status: "optimal", proven: true, label: null, F: AC2.F, value: AC2.value, kit: [...AC2.kit], buffs: [...AC2.buffs], hasteAssumed: AC2.hasteAssumed, elapsedMs: 12 });
const sent = (t, count) => vi.waitFor(() => expect(t.engine.runs).toHaveLength(count), { timeout: 4000, interval: 10 });
const said = () => ($("#backstab") === null || $("#backstab").hidden ? null : $("#backstab").textContent);
const MAIN = AC2.kit[20].slice(0, AC2.kit[20].lastIndexOf("@")); // (the item of the main hand of the answer, and the one in the off hand)
const OFF = AC2.kit[21].slice(0, AC2.kit[21].lastIndexOf("@"));

async function solve(skills) {
  const t = open({ skills });
  await sent(t, 1);
  t.engine.runs[0].finish(result());
  await vi.waitFor(() => expect($("#solve h3").textContent).toBe(HEADING));
  return t;
}

describe("the line about the backstab for a kit the optimizer worked out", () => {
  it("names the piercer of the main hand by the skill of its record in the item table", async () => {
    await solve({ [MAIN]: "1H Piercing" });
    expect($$("#kit-body tr")[20].querySelector('[data-f="name"]').textContent).toBe("Ferryman's Pike");
    expect(said()).toBe("Backstab: Ferryman's Pike (main hand) is a piercer.");
  });

  it("names both hands when both hold a piercer, and counts the plain label 'Piercing' as the other", async () => {
    await solve({ [MAIN]: "Piercing", [OFF]: "1H Piercing" });
    expect(said()).toBe("Backstab: Ferryman's Pike (main hand) and Pellbrook Mallet (off hand) are piercers.");
  });

  it("says the kit has no piercing weapon for a two-hander of piercing and for every other skill", async () => {
    await solve({ [MAIN]: "2H Piercing", [OFF]: "1H Blunt" });
    expect(said()).toBe(NONE);
  });

  it("gives the line back to the shard's kit when the page goes back to the precomputed answer, whose items the shard names", async () => {
    const t = await solve({ [MAIN]: "1H Piercing" });
    expect(said()).toBe("Backstab: Ferryman's Pike (main hand) is a piercer.");
    $$("#solve button")[0].click();
    await t.app.whenIdle();
    // the shard of the page (as the fixture was made: no Rogue, so no `piercing` in it) says nothing of the piercers of its kit
    expect(said()).toBeNull();
  });
});

describe("the reader of a shard", () => {
  const document = (extra = {}) => ({ ...shardFile("wiki-own"), ...extra });
  const items = shardFile("wiki-own").items.length;

  it("gives every item a mark when the file names its piercers, and none when it does not", () => {
    const plain = new Shard(document());
    expect(plain.items.every((item) => item.pierce === undefined)).toBe(true);
    const marked = new Shard(document({ piercing: [0, items - 1] }));
    expect(marked.items.map((item) => item.pierce)).toEqual(marked.items.map((_, at) => at === 0 || at === items - 1));
    const empty = new Shard(document({ piercing: [] }));
    expect(empty.items.every((item) => item.pierce === false)).toBe(true);
  });

  it("refuses a list that is not places in the file's items, whole numbers, each once", () => {
    for (const bad of ["0", {}, [-1], [items], [1.5], ["0"], [0, 0], [null], 0]) {
      expect(() => new Shard(document({ piercing: bad })), JSON.stringify(bad)).toThrow("bad piercing");
    }
  });
});
