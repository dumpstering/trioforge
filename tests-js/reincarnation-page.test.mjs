// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// The select "Reincarnations" of the trio page as the page code runs it: the contract copy of the trio page with the page code (trio.js), the chunk it loads for a view no shard answers (ui/weights.js),
// the fake site of the engine tests, the data files of the page's own views, and a stand-in for the optimizer's client that the test drives (the scaffolding of tests-js/weights.test.mjs).
//
// A count above 0 raises the cap of every stat, which the shards (made for a player who has not reincarnated) do not know: the view is the optimizer's, in the visitor's browser, and its request names
// the count in the scenario. The address has `reinc` only for a count above 0, and a value the select does not have opens as 0. The other switches, the Upgrade section and the words of the page follow it.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";
import { makeSite, siteFetch } from "./engine-site-fixture.mjs";
import { REFERENCE } from "./best-kit-harness.mjs";
import { $, $$, mountPage } from "./upgrade-helpers.mjs";
import { VIEW, addByName, fakeEngine, flush, mountAnswer } from "./upgrade-answer-helpers.mjs";
import { given } from "./upgrade-more-helpers.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const CONTRACT = resolve(ROOT, "fixtures/site/contract");
const shardFile = (name) => JSON.parse(readFileSync(resolve(CONTRACT, `data/${name}.json`), "utf8"));
const MAIN = "/engine-manifest.json";
const encode = (value) => new TextEncoder().encode(JSON.stringify(value));
const WEIGHTS_CHUNK = "../pipeline/trioforge/site/static/ui/weights.js";
const HEADING = "Solved for your settings";
const [AC2] = REFERENCE.cases;

afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

/** The page with its code started, a site that serves the manifest, the item table and the page's own views, and the stand-in for the optimizer. */
function open({ search = "", engine = fakeEngine(), site = makeSite() } = {}) {
  mountPage("");
  document.getElementById("main").dataset.ev = "wiki";
  window.history.replaceState(null, "", `/trio/pal-mnk-ber/${search}`);
  site.files.set(MAIN, encode(site.manifestJson));
  const net = siteFetch(site);
  engine.consent = "granted";
  const fetchImpl = async (url, init) => {
    const path = new URL(String(url), "https://trioforge.test").pathname;
    const view = /^\/data\/pal-mnk-ber\/(.+)\.json$/.exec(path);
    if (view === null) return net.fetchImpl(url, init);
    return { ok: true, status: 200, json: async () => structuredClone(shardFile(view[1])) };
  };
  const chunk = vi.fn(() => import(WEIGHTS_CHUNK));
  const app = initTrio({ document, window, fetch: fetchImpl, reload: vi.fn(), loadEngine: engine.loadEngine, loadWeights: chunk });
  return { app, engine, site };
}

const ANNOUNCED = [];
let observer = null;
beforeEach(() => {
  ANNOUNCED.length = 0;
});
function listen() {
  observer?.disconnect();
  const live = $("#announce");
  observer = new MutationObserver(() => {
    if (live.textContent !== "") ANNOUNCED.push(live.textContent);
  });
  observer.observe(live, { childList: true, characterData: true, subtree: true });
}

const change = (element) => element.dispatchEvent(new Event("change", { bubbles: true }));
const pick = (count) => {
  $("#sw-reinc").value = String(count);
  change($("#sw-reinc"));
};
const result = (c = AC2, over = {}) => ({ kind: "scenario", mode: "best-kit", status: "optimal", proven: true, label: null, F: c.F, value: c.value, kit: [...c.kit], buffs: [...c.buffs], hasteAssumed: c.hasteAssumed, elapsedMs: 12, ...over });
const sent = (t, count) => vi.waitFor(() => expect(t.engine.runs).toHaveLength(count), { timeout: 4000, interval: 10 });
const text = (selector) => ($(selector)?.textContent ?? "").replace(/\s+/g, " ").trim();
const query = () => Object.fromEntries(new URLSearchParams(window.location.search));
const rowNames = () => $$("#kit-body tr").map((tr) => tr.querySelector('[data-f="name"]').textContent);
const NOT_COUNTED = ["abc", "-1", "03", "1.5", "", " 3", "3 ", "1e1", "0x3", "+3", "٣", "3a"];

// ---- the control ------------------------------------------------------------------------------------------------------------------------------------

describe("the select in the page as the generator writes it", () => {
  it("is switched off until the code runs, has a label that names it, and holds the counts 0 to 49 (the page is made with 0, the code makes the rest) with 0 chosen", async () => {
    mountPage();
    expect($("#sw-reinc").disabled).toBe(true);
    expect([...$("#sw-reinc").options].map((o) => o.value)).toEqual(["0"]);
    expect(document.querySelector('label[for="sw-reinc"]').textContent).toBe("Reincarnations at level 50");
    expect(document.querySelector('label[for="sw-reinc55"]').textContent).toBe("at level 55");
    expect($("#sw-reinc55").disabled).toBe(true);
    document.body.innerHTML = "";
    const t = open();
    await t.app.whenIdle();
    const select = $("#sw-reinc");
    expect(select.disabled).toBe(false);
    expect([...select.options].map((o) => o.value)).toEqual(Array.from({ length: 50 }, (_, n) => String(n)));
    expect(select.options[49].textContent).toBe("49");
    expect(select.value).toBe("0");
    expect(select.labels[0].textContent).toBe("Reincarnations at level 50");
    expect(query()).not.toHaveProperty("reinc");
    expect(t.engine.runs).toHaveLength(0);
    expect(text('[data-f="reinc-cap"]')).toBe("");
    expect($('[data-f="reinc-cap"]').hidden).toBe(true);
  });

  it("is a switch of the page: it is part of the line that says what is assumed only for a count above 0", async () => {
    const t = open();
    await t.app.whenIdle();
    expect(text('[data-f="s-assumes"]')).not.toMatch(/reincarnation/);
    expect(text("#assumes summary")).toMatch(/^Assumptions:/);
    pick(1);
    await sent(t, 1);
    expect(text('[data-f="s-assumes"]')).toMatch(/, 1 reincarnation$/); // (one: no plural)
    expect(text("#assumes summary")).toMatch(/^Assumptions changed:/);
    pick(7);
    await sent(t, 2);
    expect(text('[data-f="s-assumes"]')).toMatch(/, 7 reincarnations$/);
  });
});

// ---- the address ------------------------------------------------------------------------------------------------------------------------------------

describe("the address", () => {
  it("opens on the count it names, which the optimizer works out: the select, the words and the request say so", async () => {
    const t = open({ search: "?reinc=3" });
    await sent(t, 1);
    expect($("#sw-reinc").value).toBe("3");
    expect(t.engine.runs[0].request.scenario).toMatchObject({ buffs: "own", reincarnations: 3 });
    expect(query()).toMatchObject({ buffs: "own", reinc: "3" });
    expect(text('[data-f="s-assumes"]')).toMatch(/3 reincarnations/);
    expect($('[data-f="reinc-cap"]').hidden).toBe(false);
    expect(text('[data-f="reinc-cap"]')).toBe("Attribute cap 540.");
  });

  it("takes the reincarnations done at level 55 as a second count: the address key reinc55, the request, the words and the cap of 11 points each", async () => {
    const t = open({ search: "?reinc=2&reinc55=1" });
    await sent(t, 1);
    expect($("#sw-reinc").value).toBe("2");
    expect($("#sw-reinc55").value).toBe("1");
    expect(t.engine.runs[0].request.scenario).toMatchObject({ reincarnations: 2, reincarnations_55: 1 });
    expect(query()).toMatchObject({ reinc: "2", reinc55: "1" });
    expect(text('[data-f="s-assumes"]')).toMatch(/2 reincarnations and 1 at level 55/);
    expect(text('[data-f="reinc-cap"]')).toBe("Attribute cap 541.");
    $("#sw-reinc55").value = "0";
    change($("#sw-reinc55"));
    await t.app.whenIdle();
    expect(query()).not.toHaveProperty("reinc55"); // (left out at 0, as the first is)
    expect(query().reinc).toBe("2");
    expect(text('[data-f="reinc-cap"]')).toBe("Attribute cap 530.");
    expect(text('[data-f="s-assumes"]')).toMatch(/, 2 reincarnations$/);
    document.body.innerHTML = "";
    const only = open({ search: "?reinc=2" });
    await sent(only, 1);
    expect(only.engine.runs[0].request.scenario).toMatchObject({ reincarnations: 2 });
    expect(only.engine.runs[0].request.scenario).not.toHaveProperty("reincarnations_55"); // (a request with the second count at 0 is the request it was)
  });

  it("asks again when only the second count changes before the first request is answered (the request in flight is another view)", async () => {
    const t = open();
    await t.app.whenIdle();
    pick(2);
    await sent(t, 1);
    expect(t.engine.runs[0].request.scenario).toMatchObject({ reincarnations: 2 });
    expect(t.engine.runs[0].request.scenario).not.toHaveProperty("reincarnations_55");
    $("#sw-reinc55").value = "1";
    change($("#sw-reinc55"));
    await sent(t, 2); // (the answer to (2, 0) is not the answer to (2, 1): the key of a request names both counts)
    expect(t.engine.runs[1].request.scenario).toMatchObject({ reincarnations: 2, reincarnations_55: 1 });
    expect(t.app.nearest("own", 0, "", 1)).toMatch(/no reincarnations/); // (and the words of the stand-in kit for a view with only the second count)
  });

  it("has the count only when it is above 0, and writes it when the select changes and takes it out when it goes back to 0", async () => {
    const t = open();
    await t.app.whenIdle();
    expect(query()).not.toHaveProperty("reinc");
    pick(16);
    await sent(t, 1);
    expect(query().reinc).toBe("16");
    expect(text('[data-f="reinc-cap"]')).toBe("Attribute cap 670.");
    pick(0);
    await t.app.whenIdle();
    expect(query()).not.toHaveProperty("reinc");
    expect($('[data-f="reinc-cap"]').hidden).toBe(true);
    expect(window.location.search).not.toMatch(/reinc/);
  });

  for (const bad of NOT_COUNTED) {
    it(`opens as 0 for ?reinc=${JSON.stringify(bad)}, and the address is written without it`, async () => {
      const t = open({ search: `?reinc=${encodeURIComponent(bad)}` });
      await t.app.whenIdle();
      expect($("#sw-reinc").value).toBe("0");
      expect(query()).not.toHaveProperty("reinc");
      expect(window.location.search).toMatch(/race=/);
      await new Promise((resolve) => setTimeout(resolve, 400)); // (the pause before a request: none is made for 0)
      expect(t.engine.runs).toHaveLength(0);
    });
  }

  it("opens as the most the select has for a whole number above it, and writes that in the address", async () => {
    for (const bad of ["50", "51", "100", "9999", "9".repeat(400)]) {
      const t = open({ search: `?reinc=${bad}` });
      await sent(t, 1);
      expect($("#sw-reinc").value, bad).toBe("49");
      expect(query().reinc, bad).toBe("49");
      expect(t.engine.runs[0].request.scenario.reincarnations, bad).toBe(49);
      expect(text('[data-f="reinc-cap"]'), bad).toBe("Attribute cap 1000.");
      document.body.innerHTML = "";
    }
    const t = open({ search: "?reinc=49" });
    await sent(t, 1);
    expect($("#sw-reinc").value).toBe("49");
  });

  it("opens as 0 for a count that is given twice (which of the two?), and for 0, which is the page that was made", async () => {
    for (const search of ["?reinc=3&reinc=4", "?reinc=0", "?reinc=0&reinc=0"]) {
      const t = open({ search });
      await t.app.whenIdle();
      expect($("#sw-reinc").value, search).toBe("0");
      expect(window.location.search, search).not.toMatch(/reinc/);
      expect(t.engine.runs, search).toHaveLength(0);
      document.body.innerHTML = "";
    }
  });

  it("keeps every other switch of the address with it, and they keep it", async () => {
    mountPage("");
    const other = [...$("#sw-race").options].map((o) => o.value).find((code) => code !== $("#sw-race").value); // (a race that is not the page's own)
    document.body.innerHTML = "";
    const t = open({ search: `?race=${other}&role=tank&tier=4&buffs=raid&haste=1&reinc=4` });
    await sent(t, 1);
    expect(t.engine.runs[0].request.scenario).toMatchObject({ race: other, role: "tank", buffs: "raid+haste", reincarnations: 4 });
    expect(t.engine.runs[0].request.tier).toBe(4);
    expect(query()).toEqual({ race: other, role: "tank", tier: "4", buffs: "raid", haste: "1", reinc: "4" });
    expect($("#sw-reinc").value).toBe("4");
    expect($("#buffs-haste").checked).toBe(true);
    // another switch changes: the count stays, in the address and in the next request
    $("#sw-tier").value = "10";
    change($("#sw-tier"));
    await sent(t, 2);
    expect(t.engine.runs[1].request.scenario.reincarnations).toBe(4);
    expect(t.engine.runs[1].request.tier).toBe(10);
    expect(query()).toMatchObject({ tier: "10", reinc: "4", haste: "1" });
  });

  it("carries the sliders and the count together", async () => {
    const t = open({ search: "?reinc=2&w=h1111" });
    await sent(t, 1);
    expect(t.engine.runs[0].request.scenario.reincarnations).toBe(2);
    expect(t.engine.runs[0].request.weights).toEqual({ multipliers: { AC: 0.5 } });
    expect(query()).toMatchObject({ reinc: "2", w: "h1111" });
  });
});

// ---- the answer -------------------------------------------------------------------------------------------------------------------------------------

describe("the answer for a count", () => {
  it("is the optimizer's, announced with the cap, and the count going back to 0 is the precomputed answer again, with no request", async () => {
    const t = open();
    await t.app.whenIdle();
    $("#buffs-own").checked = true; // (the page is made from the wiki level: the choice that it already has makes it read the shard of that view, the one it comes back to)
    change($("#buffs-own"));
    await t.app.whenIdle();
    listen();
    const shard = rowNames();
    pick(5);
    await sent(t, 1);
    expect(t.engine.runs[0].request.scenario).toEqual({ race: expect.any(String), role: expect.any(String), buffs: "own", evidence: "wiki", setup: expect.any(String), reincarnations: 5 });
    t.engine.runs[0].finish(result());
    await vi.waitFor(() => expect(text("#solve h3")).toBe(HEADING));
    expect(ANNOUNCED.join(" ")).toMatch(/Reincarnations 5, attribute cap 560\./);
    pick(0);
    await t.app.whenIdle();
    expect(rowNames()).toEqual(shard);
    expect(t.engine.runs).toHaveLength(1);
    expect(query()).not.toHaveProperty("reinc");
  });

  it("has a button back to the precomputed answer that takes the count back to 0 with the sliders and the priorities", async () => {
    const t = open({ search: "?reinc=3" });
    await sent(t, 1);
    t.engine.runs[0].finish(result());
    await vi.waitFor(() => expect(text("#solve h3")).toBe(HEADING));
    $$("#solve button")[0].click();
    await t.app.whenIdle();
    expect($("#sw-reinc").value).toBe("0");
    expect(query()).not.toHaveProperty("reinc");
    expect(t.engine.runs).toHaveLength(1);
  });

  it("is asked again for another count, and only the latest count is answered", async () => {
    const t = open();
    await t.app.whenIdle();
    pick(2);
    await sent(t, 1);
    pick(9);
    await sent(t, 2);
    expect(t.engine.runs.map((run) => run.request.scenario.reincarnations)).toEqual([2, 9]);
  });

  it("is not a precomputed view for any count above 0, even with every other switch at its own", async () => {
    const t = open({ search: "?buffs=group&reinc=1" });
    await sent(t, 1);
    expect(t.engine.runs[0].request.scenario.buffs).toBe("group");
  });
});

// ---- the Upgrade section ----------------------------------------------------------------------------------------------------------------------------

describe("the Upgrade section", () => {
  it("asks with the count of the view, and with none (a scenario of five choices, as it always was) for a player who has not reincarnated", async () => {
    const t = mountAnswer({ pauseMs: 0 });
    addByName("tarn signet", "4");
    await given(t, 1);
    expect(t.engine.runs[0].request.scenario).toEqual({ race: VIEW.race, role: VIEW.role, buffs: VIEW.buffs, evidence: VIEW.evidence, setup: VIEW.setup });
    t.setView({ reincarnations: 3 });
    await given(t, 2);
    expect(t.engine.runs[1].request.scenario).toEqual({ race: VIEW.race, role: VIEW.role, buffs: VIEW.buffs, evidence: VIEW.evidence, setup: VIEW.setup, reincarnations: 3 });
    t.setView({ reincarnations: undefined });
    await given(t, 3);
    expect(t.engine.runs[2].request.scenario).not.toHaveProperty("reincarnations");
    await flush();
  });
});

// ---- the table is the kit for no reincarnations until the answer comes ----------------------------------------------------------------------------------

describe("the kit that stands in for the answer", () => {
  const NONE = "the kit for no reincarnations";

  it("is said to be the one for no reincarnations while the optimizer works, and the words go with the answer", async () => {
    const t = open();
    await t.app.whenIdle();
    pick(3);
    await sent(t, 1);
    expect(text("#solve")).toContain("Working out the kit for these settings…");
    expect(text("#solve")).toContain(`Until then the table shows ${NONE}.`);
    t.engine.runs[0].finish(result());
    await vi.waitFor(() => expect(text("#solve h3")).toBe(HEADING));
    expect(text("#solve")).not.toContain("Until then");
  });

  it("is not said for a view that has no reincarnation (the sliders say what they always said)", async () => {
    const t = open({ search: "?w=h1111" });
    await sent(t, 1);
    expect(text("#solve")).toContain("Working out the kit for these settings…");
    expect(text("#solve")).not.toContain("reincarnation");
  });

  it("is said in the line of a request that was stopped, and it says what the precomputed answer is for, with no reincarnations", async () => {
    const t = open();
    await t.app.whenIdle();
    pick(2);
    await sent(t, 1);
    $$("#solve button")[0].click(); // Stop
    await vi.waitFor(() => expect(text("#solve")).toContain("Stopped."));
    expect(text("#solve")).toMatch(/The table shows the precomputed answer for your own buffs, the role's own weights and no reincarnations, not for your settings\./);
  });

  it("is said in the stopped and the declined sentences for a view that has only the second count (a count at level 55 stands in for no reincarnations too)", async () => {
    const t = open();
    await t.app.whenIdle();
    $("#sw-reinc55").value = "2";
    change($("#sw-reinc55"));
    await sent(t, 1);
    $$("#solve button")[0].click(); // Stop
    await vi.waitFor(() => expect(text("#solve")).toContain("Stopped."));
    expect(text("#solve")).toMatch(/The table shows the precomputed answer for your own buffs, the role's own weights and no reincarnations, not for your settings\./);
    document.body.innerHTML = "";
    const declined = open();
    await declined.app.whenIdle();
    $("#sw-reinc55").value = "2";
    change($("#sw-reinc55"));
    await sent(declined, 1);
    declined.engine.runs[0].fail(Object.assign(new Error("declined"), { code: "declined" }));
    await vi.waitFor(() => expect(text("#solve")).toContain("The optimizer was not loaded"));
    expect(text("#solve")).toContain("the precomputed answer for your own buffs, the role's own weights and no reincarnations, not for your settings.");
  });

  it("is said when the visitor declined the question", async () => {
    const t = open();
    await t.app.whenIdle();
    pick(2);
    await sent(t, 1);
    t.engine.runs[0].fail(Object.assign(new Error("declined"), { code: "declined" }));
    await vi.waitFor(() => expect(text("#solve")).toContain("The optimizer was not loaded"));
    expect(text("#solve")).toContain("the precomputed answer for your own buffs, the role's own weights and no reincarnations, not for your settings.");
  });

  it("is said when the optimizer failed", async () => {
    const t = open();
    await t.app.whenIdle();
    pick(2);
    await sent(t, 1);
    t.engine.runs[0].fail(Object.assign(new Error("The optimizer stopped working."), { code: "worker-failed" }));
    await vi.waitFor(() => expect(text("#solve")).toContain("The optimizer stopped working."));
    expect(text("#solve")).toContain(`The table shows ${NONE}.`);
  });

  it("is not said for a failure of a view with no reincarnation", async () => {
    const t = open({ search: "?w=h1111" });
    await sent(t, 1);
    t.engine.runs[0].fail(Object.assign(new Error("The optimizer stopped working."), { code: "worker-failed" }));
    await vi.waitFor(() => expect(text("#solve")).toContain("The optimizer stopped working."));
    expect(text("#solve")).not.toContain("reincarnation");
  });
});

// ---- the stats ---------------------------------------------------------------------------------------------------------------------------------------

describe("what the answer says of the stats", () => {
  const STATS = { cap: 540, totals: [560, 100, 99, 541, 200, 150, 0], counted: [544, 100, 99, 540, 200, 150, 0] };

  it("is one line under the kit: the cap, and each stat that is past it with what it counts as", async () => {
    const t = open();
    await t.app.whenIdle();
    expect($("#reinc-stats"), "the page is made without it").toBeNull();
    pick(3);
    await sent(t, 1);
    t.engine.runs[0].finish(result(AC2, { stats: STATS }));
    await vi.waitFor(() => expect(text("#solve h3")).toBe(HEADING));
    expect(text("#reinc-stats")).toBe("Attribute cap 540. Past it: STR 560 counts as 544, DEX 541 counts as 540.");
    expect($("#kit").nextElementSibling).toBe($("#reinc-stats")); // (under the kit)
    expect($("#reinc-stats").hidden).toBe(false);
  });

  it("says that no stat is past the cap, when none is", async () => {
    const t = open();
    await t.app.whenIdle();
    pick(1);
    await sent(t, 1);
    t.engine.runs[0].finish(result(AC2, { stats: { cap: 520, totals: [100, 100, 100, 100, 100, 100, 100], counted: [100, 100, 100, 100, 100, 100, 100] } }));
    await vi.waitFor(() => expect(text("#solve h3")).toBe(HEADING));
    expect(text("#reinc-stats")).toBe("Attribute cap 520. No attribute is past it.");
  });

  it("goes with the answer: it is out of sight for the shard's kit, and for a new answer that has none", async () => {
    const t = open();
    await t.app.whenIdle();
    pick(2);
    await sent(t, 1);
    t.engine.runs[0].finish(result(AC2, { stats: STATS }));
    await vi.waitFor(() => expect($("#reinc-stats")).not.toBeNull());
    pick(0);
    await t.app.whenIdle();
    expect($("#reinc-stats").hidden).toBe(true);
    pick(2);
    await sent(t, 2);
    t.engine.runs[1].finish(result(AC2)); // (an answer with no stats: the line of the one before is not left under it)
    await vi.waitFor(() => expect(text("#solve h3")).toBe(HEADING));
    expect($("#reinc-stats").hidden).toBe(true);
  });

  it("names the seven stats in the order the evaluator's totals have them", () => {
    const source = readFileSync(resolve(ROOT, "pipeline/trioforge/site/static/trio.js"), "utf8");
    expect(source).toContain('const STAT_NAMES = ["STR", "STA", "AGI", "DEX", "WIS", "INT", "CHA"];');
    const evaluator = readFileSync(resolve(ROOT, "pipeline/trioforge/site/static/engine/evaluate.js"), "utf8");
    expect(evaluator).toContain('const ATTRIBUTES = names("STR", "STA", "AGI", "DEX", "WIS", "INT", "CHA");');
  });
});
