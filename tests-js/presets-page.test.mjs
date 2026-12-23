// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// The presets as the page code runs them: the contract copy of the trio page with the page script (trio.js), the chunk of the row (ui/presets.js), the chunk of the weights (ui/weights.js), the fake site of the
// engine tests and a stand-in for the optimizer's client that the test drives. A choice of a preset is a view like any other: the weights it sends are worked out here from the bundle's own file, never by the
// page's code, and the answer is given by the test (with the totals that a remote client gives apart from the result).

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it, vi } from "vitest";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";
import { sharePercent } from "../pipeline/trioforge/site/static/ui/presets.js";
import { BUNDLE_BYTES, makeSite, sha256, siteFetch } from "./engine-site-fixture.mjs";
import { REFERENCE } from "./best-kit-harness.mjs";
import { $, $$, mountPage } from "./upgrade-helpers.mjs";
import { fakeEngine } from "./upgrade-answer-helpers.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const CONTRACT = resolve(ROOT, "fixtures/site/contract");
const shardFile = (name) => JSON.parse(readFileSync(resolve(CONTRACT, `data/${name}.json`), "utf8"));
const BUNDLE = JSON.parse(BUNDLE_BYTES.toString("utf8"));
const OWN = (role) => BUNDLE.roles[role].weights;
const MAIN = "/engine-manifest.json";
const EVALUATOR = "/assets/engine/kitvalue-AAAAAAAA.js";
const encode = (value) => new TextEncoder().encode(JSON.stringify(value));
const SCRIPT = new TextEncoder().encode("// the evaluator of the tests: the module the page imports is the engine's own file\n");
const [AC2] = REFERENCE.cases;
const HEADING = "Solved for your settings";
/** The file of the presets as the build writes it (the test's own: two presets for the build the page opens on, the Tank). */
const FILE = (release) => ({
  v: 1,
  release,
  license: "CC BY-SA 4.0",
  attribution: "x",
  presets: [
    { id: "balanced", label: "Balanced", says: "The published kit.", sets: { tank: { p: {}, g: {}, words: "nothing moved" }, melee: { p: {}, g: {}, words: "nothing moved" } } },
    { id: "survive", label: "Survive hard hits", says: "Hit points and armor class count twice.", sets: { tank: { p: { hp: 2, ac: 2, atk: 0.5 }, g: {}, words: "hit points x2, armor class x2, attack x0.5" } } },
    { id: "regen", label: "Regen", says: "Regeneration counts twice.", sets: { tank: { p: {}, g: { regen: 2 }, words: "regeneration x2" } } },
  ],
});
/** What the service says of the totals of a kit (the names of the shards' totals). */
const TOTALS = { ac: 509, hp: 7213, mana: 1266, end: 4633, haste: 29, atk: 215, fire: 14, cold: 0, magic: 36, poison: 20, disease: 64, hpreg: 8, manareg: -3, endreg: 0 };

afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

function open({ engine = fakeEngine(), site = makeSite(), file = null, search = "", gate = null } = {}) {
  mountPage("");
  document.getElementById("main").dataset.ev = "wiki";
  window.history.replaceState(null, "", `/trio/pal-mnk-ber/${search}`);
  site.manifestJson.kitvalue = { path: EVALUATOR, bytes: SCRIPT.length, gzip: SCRIPT.length, sha256: sha256(SCRIPT) };
  site.files.set(MAIN, encode(site.manifestJson));
  site.files.set(EVALUATOR, SCRIPT);
  const net = siteFetch(site, {
    serve: (url) => (url.endsWith(EVALUATOR) ? new Response(site.files.get(EVALUATOR), { status: 200, headers: { "content-type": "text/javascript" } }) : undefined),
  });
  engine.consent = "granted";
  const calls = [];
  const release = document.getElementById("main").dataset.release;
  const fetchImpl = async (url, init) => {
    calls.push(String(url));
    const path = new URL(String(url), "https://trioforge.test").pathname;
    if (path === "/data/presets.json") {
      if (gate !== null) await gate; // (the row waits for this: the test lets the answer come first)
      return { ok: true, status: 200, json: async () => file ?? FILE(release) };
    }
    const view = /^\/data\/pal-mnk-ber\/(.+)\.json$/.exec(path);
    if (view === null) return net.fetchImpl(url, init);
    return { ok: true, status: 200, json: async () => structuredClone(shardFile(view[1])) };
  };
  const loadEngine = async (url) => (String(url).endsWith(EVALUATOR) ? import("../pipeline/trioforge/site/static/engine/kitvalue.js") : engine.loadEngine(url));
  const app = initTrio({ document, window, fetch: fetchImpl, reload: vi.fn(), loadEngine, presetsAhead: true });
  return { app, engine, calls };
}

const tick = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const text = (selector) => ($(selector)?.textContent ?? "").replace(/\s+/g, " ").trim();
const query = () => Object.fromEntries(new URLSearchParams(window.location.search));
const rowNames = () => $$("#kit-body tr").map((tr) => tr.querySelector('[data-f="name"]').textContent);
const result = (over = {}) => ({ kind: "scenario", mode: "best-kit", status: "optimal", proven: true, label: null, F: AC2.F, value: AC2.value, kit: [...AC2.kit], buffs: [...AC2.buffs], hasteAssumed: AC2.hasteAssumed, elapsedMs: 12, ...over });
const sent = (t, count) => vi.waitFor(() => expect(t.engine.runs).toHaveLength(count), { timeout: 4000, interval: 10 });
const drawn = (t) => vi.waitFor(() => expect(text("#solve h3")).toBe(HEADING), { timeout: 4000, interval: 10 });
async function ready(t) {
  await vi.waitFor(() => expect($("#preset-set")).not.toBeNull(), { timeout: 4000, interval: 10 });
  await t.app.whenIdle();
}
/** The page is made from the strict level here, and a release's from the wiki's: a change event on the buffs it has makes it read the wiki view, whose kits are the ones a preset is compared with. */
async function wikiView(t) {
  const input = $("#buffs-own");
  input.checked = true;
  input.dispatchEvent(new Event("change", { bubbles: true }));
  await t.app.whenIdle();
}
const pick = (id) => {
  const input = $(`#preset-${id}`);
  input.checked = true;
  input.dispatchEvent(new Event("change", { bubbles: true }));
};
/** The run of the engine is given its totals (the remote client's own callback) and then its result. */
const answer = (run, totals = TOTALS) => {
  run.onTotals?.({ ...totals });
  run.finish(result());
};

describe("the row in the page", () => {
  it("is drawn once the page has shown, from the file, before the expander that holds the priorities, and asks for no optimizer", async () => {
    const t = open();
    await ready(t);
    expect($("#presets").firstElementChild.id).toBe("preset-set");
    expect($("#presets").lastElementChild.id).toBe("adjust");
    expect($("#adjust #prio"), "the priorities are drawn into the expander of a page that has the row").not.toBeNull();
    expect($(".controls #prio")).toBeNull();
    expect($$("#preset-set .seg-item:not([hidden]) label").map((label) => label.textContent)).toEqual(["Balanced", "Survive hard hits", "Regen"]);
    expect($("#preset-balanced").checked).toBe(true);
    expect(t.calls.filter((url) => url === "/data/presets.json")).toHaveLength(1);
    expect(t.engine.loaded).toEqual([]);
    expect(t.engine.runs).toEqual([]);
  });

  it("is not drawn when its file is of another release, and the page is as it was without it", async () => {
    const t = open({ file: FILE("data-2099-01-01") });
    await tick(900);
    await t.app.whenIdle();
    expect($("#preset-set")).toBeNull();
    expect($("#presets").hasAttribute("data-off")).toBe(true);
    expect($("#adjust #prio")).not.toBeNull();
  });
});

describe("a choice of a preset", () => {
  it("sends the weights of its multipliers as custom weights, writes the same values in the address as the controls do, and says what the kit gave up and gained when the answer is drawn", async () => {
    const t = open();
    await ready(t);
    await wikiView(t);
    const before = rowNames();
    pick("survive");
    await sent(t, 1);
    const own = OWN("tank");
    expect(t.engine.runs[0].request.weights).toEqual({ custom: { HP: own.HP * 2, AC: own.AC * 2, ATK: own.ATK * 0.5 } });
    expect(query().p).toBe("hhnlnnnn");
    expect(query().w).toBeUndefined();
    expect(Object.keys(query()).sort()).toEqual(["buffs", "p", "race", "role", "tier"]);
    expect($("#prio-hp").value).toBe("h");
    answer(t.engine.runs[0]);
    await drawn(t);
    const marked = $$("#kit-body tr").flatMap((row, at) => (row.hasAttribute("data-changed") ? [at] : []));
    const after = rowNames();
    // (no pair of the fixture's answer only swaps its two items, so the place that holds another item than the balanced kit's is the place marked)
    const absent = after.flatMap((name, at) => (name === before[at] ? [] : [at]));
    expect(marked).toEqual(absent);
    expect(marked.length).toBeGreaterThan(0);
    expect($$(".kit-changed")).toHaveLength(marked.length);
    expect(text("#preset-result")).toContain(`${marked.length} slots differ from the balanced kit.`);
    expect(text("#preset-result")).toMatch(/It gains .*It gives up|It gains|It gives up/);
    // the value of the kit under the build's own weights comes from the evaluator, a moment after, as one more figure
    await vi.waitFor(() => expect(text("#preset-result")).toMatch(/Under the build's own weights it is worth [0-9.]+% of the balanced kit\./), { timeout: 4000, interval: 20 });
  });

  it("sets the sliders a preset names, and a stat that is Normal stays Normal in the address", async () => {
    const t = open();
    await ready(t);
    pick("regen");
    await sent(t, 1);
    expect(t.engine.runs[0].request.weights).toEqual({ multipliers: { regen: 2 } });
    expect(query().w).toBe("1111" + "2");
    expect(query().p).toBeUndefined();
  });

  it("asks for Balanced nothing, and for a preset that was worked out once nothing again: the answer is kept in the page", async () => {
    const t = open();
    await ready(t);
    await wikiView(t);
    const balanced = rowNames();
    pick("survive");
    await sent(t, 1);
    answer(t.engine.runs[0]);
    await drawn(t);
    const preset = rowNames();
    expect(preset).not.toEqual(balanced);
    pick("balanced");
    await t.app.whenIdle();
    expect(rowNames()).toEqual(balanced);
    expect($("#solve").hidden).toBe(true);
    expect($$("tr[data-changed]")).toHaveLength(0);
    expect(text("#preset-result")).toBe("");
    expect(query().p).toBeUndefined();
    expect(t.engine.runs, "no call to go back").toHaveLength(1);
    pick("survive");
    await vi.waitFor(() => expect(rowNames()).toEqual(preset), { timeout: 4000, interval: 10 });
    expect(t.engine.runs, "the answer was kept").toHaveLength(1);
    await vi.waitFor(() => expect($$("tr[data-changed]").length).toBeGreaterThan(0), { timeout: 4000, interval: 10 });
    expect(text("#preset-result")).toContain("slots differ from the balanced kit.");
    expect(text("#solve h3")).toBe(HEADING);
  });

  it("is not kept when it ran out of time: asking for it again asks the server again", async () => {
    const t = open();
    await ready(t);
    pick("survive");
    await sent(t, 1);
    t.engine.runs[0].onTotals?.({ ...TOTALS });
    t.engine.runs[0].finish(result({ proven: false, label: "best found, not proven optimal" }));
    await drawn(t);
    pick("balanced");
    await t.app.whenIdle();
    pick("survive");
    await sent(t, 2);
  });

  it("stands at the preset when the page is opened on its values (a link of a preset is an ordinary weights link), asks for its kit once, and shows its values in the controls", async () => {
    const t = open({ search: "?race=OGR&role=tank&tier=4&buffs=own&p=hhnlnnnn" });
    await ready(t);
    expect($("#preset-survive").checked).toBe(true);
    expect($("#prio-hp").value).toBe("h");
    expect($("#prio-atk").value).toBe("l");
    await sent(t, 1);
    expect(t.engine.runs[0].request.weights).toEqual({ custom: { HP: OWN("tank").HP * 2, AC: OWN("tank").AC * 2, ATK: OWN("tank").ATK * 0.5 } });
    answer(t.engine.runs[0]);
    await drawn(t);
    expect(text("#preset-result")).toContain("slots differ from the balanced kit.");
    expect(t.engine.runs).toHaveLength(1);
  });

  it("stands at none for values that are no preset's, and says that they are the visitor's own", async () => {
    const t = open({ search: "?race=OGR&role=tank&tier=4&buffs=own&p=hhhlnnnn" });
    await ready(t);
    expect($$("#preset-set input:checked")).toHaveLength(0);
    expect(text("#preset-says")).toBe("Your own priorities, set under Adjust the weights yourself.");
  });
});


// ---- the fix round --------------------------------------------------------------------------------------------------------------

describe("an answer that is drawn before the row is", () => {
  it("is given to the row when it is ready: the result line, the marks and the value come as if the row had been there", async () => {
    let letIn;
    const gate = new Promise((resolve) => (letIn = resolve));
    const t = open({ search: "?race=OGR&role=tank&tier=4&buffs=own&p=hhnlnnnn", gate });
    await sent(t, 1);
    answer(t.engine.runs[0]);
    await drawn(t);
    expect($("#preset-set"), "the row is not there yet").toBeNull();
    letIn();
    await ready(t);
    expect($("#preset-survive").checked).toBe(true);
    await vi.waitFor(() => expect(text("#preset-result")).toContain("slots differ from the balanced kit."), { timeout: 4000, interval: 10 });
    expect($$("tr[data-changed]").length).toBeGreaterThan(0);
    expect($$(".kit-changed")).toHaveLength($$("tr[data-changed]").length);
    await vi.waitFor(() => expect(text("#preset-result")).toMatch(/Under the build's own weights it is worth [0-9.]+% of the balanced kit\./), { timeout: 4000, interval: 20 });
  });

  it("is not given to the row after the page moved on to another view: a kit of a view that is gone has no result", async () => {
    let letIn;
    const gate = new Promise((resolve) => (letIn = resolve));
    const t = open({ search: "?race=OGR&role=tank&tier=4&buffs=own&p=hhnlnnnn", gate });
    await sent(t, 1);
    answer(t.engine.runs[0]);
    await drawn(t);
    const race = $("#sw-race");
    race.value = [...race.options].find((option) => option.value !== "OGR").value;
    race.dispatchEvent(new Event("change", { bubbles: true }));
    await sent(t, 2); // (the other race's kit is being worked out: the answer on the page is not for the view)
    letIn();
    await ready(t);
    expect(text("#preset-result")).toBe("");
    expect($$("tr[data-changed]")).toHaveLength(0);
  });
});

describe("the controls under Adjust the weights yourself do not wait for the row", () => {
  it("are drawn when the page script starts, with the row still on its way: the container says that the script ran, and a choice of a priority works with no row", async () => {
    let letIn;
    const gate = new Promise((resolve) => (letIn = resolve));
    const t = open({ gate });
    await tick(50);
    expect($("#adjust #prio")).not.toBeNull();
    expect($("#presets").hasAttribute("data-on")).toBe(true);
    expect($("#presets").hasAttribute("data-ready")).toBe(false);
    expect($(".controls").hasAttribute("data-prio")).toBe(true);
    const select = $("#prio-hp");
    select.value = "h";
    select.dispatchEvent(new Event("change", { bubbles: true }));
    await sent(t, 1);
    expect(query().p).toBe("hnnnnnnn");
    letIn();
    await ready(t);
  });

  it("show the state an address sets that no preset has: the expander opens when the row is drawn, or when it cannot be", async () => {
    const t = open({ search: "?race=OGR&role=tank&tier=4&buffs=own&p=hhhlnnnn" });
    await ready(t);
    expect($("#adjust").open).toBe(true);
    const sliders = open({ search: "?race=OGR&role=tank&tier=4&buffs=own&w=1h111" });
    await ready(sliders);
    expect($("#adjust").open).toBe(true);
    const off = open({ search: "?race=OGR&role=tank&tier=4&buffs=own&p=hhhlnnnn", file: FILE("data-2099-01-01") });
    await vi.waitFor(() => expect($("#presets").hasAttribute("data-off")).toBe(true), { timeout: 4000, interval: 10 });
    expect($("#adjust").open).toBe(true);
    void off;
  });

  it("leave the expander closed for an address that sets a preset's values, or nothing", async () => {
    const t = open({ search: "?race=OGR&role=tank&tier=4&buffs=own&p=hhnlnnnn" });
    await ready(t);
    expect($("#adjust").open).toBe(false);
    const plain = open();
    await ready(plain);
    expect($("#adjust").open).toBe(false);
  });
});
