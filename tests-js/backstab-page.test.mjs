// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// The select "Backstab weapon" of the trio page as the page code runs it: the contract copy of the trio page (which has no Rogue, so no select) with the markup that the template gives a trio with a Rogue put in it
// (fixtures/site/stab-markup.html, which pipeline/tests/test_site_feedback.py holds to the template's own output), the page code (trio.js), the chunk it loads for a view no shard answers (ui/weights.js), the fake site
// of the engine tests, and a stand-in for the optimizer's client that the test drives (the scaffolding of tests-js/reincarnation-page.test.mjs).
//
// A requirement that the kit hold a piercing weapon is a constraint of the optimizer's model that no shard was made with: the view is the optimizer's, in the visitor's browser, and its request names the word in the
// scenario (`backstab`). The address has `stab` only for a word the select has, and every other value opens as no requirement. The table holds the kit with no requirement until the answer comes, and says so.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";
import { ITEMS_BYTES, makeSite, siteFetch } from "./engine-site-fixture.mjs";
import { REFERENCE } from "./best-kit-harness.mjs";
import { $, $$, mountPage } from "./upgrade-helpers.mjs";
import { VIEW, addByName, fakeEngine, flush, mountAnswer } from "./upgrade-answer-helpers.mjs";
import { given } from "./upgrade-more-helpers.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const CONTRACT = resolve(ROOT, "fixtures/site/contract");
const MARKUP = readFileSync(resolve(ROOT, "fixtures/site/stab-markup.html"), "utf8");
const shardFile = (name) => JSON.parse(readFileSync(resolve(CONTRACT, `data/${name}.json`), "utf8"));
const MAIN = "/engine-manifest.json";
const encode = (value) => new TextEncoder().encode(JSON.stringify(value));
const WEIGHTS_CHUNK = "../pipeline/trioforge/site/static/ui/weights.js";
const HEADING = "Solved for your settings";
const [AC2] = REFERENCE.cases;
const HINT = "Backstab needs a piercing weapon that a Rogue can use, in the main hand, the off hand or an Any slot. Choosing one works the kit out in your browser.";
const NONE = "Backstab: this kit has no piercing weapon that a Rogue can use. The game asks for one in the main hand, the off hand or an Any slot.";

afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

/** The page of a trio with a Rogue: the contract page with the template's markup for the select in the Weapons assumption, and the mark the page of a trio with a Rogue has. */
function rogue() {
  mountPage("");
  document.getElementById("main").dataset.ev = "wiki";
  document.getElementById("main").setAttribute("data-piercing", "");
  $("#assume-weapons fieldset").append(document.createRange().createContextualFragment(MARKUP));
}

/** The item table of the fixture with some records changed (`changes`: the key of an item to its new fields). */
function tableWith(changes) {
  const table = JSON.parse(ITEMS_BYTES.toString("utf8"));
  for (const record of table.items) {
    const key = record.key ?? `w${record.id}`;
    if (key in changes) Object.assign(record, changes[key](record));
  }
  return encode(table);
}

/** The page with its code started (a Rogue's page unless `plain`), a site that serves the manifest, the item table and the page's own views, and the stand-in for the optimizer. */
function open({ search = "", engine = fakeEngine(), site = makeSite(), plain = false, nomain = true } = {}) {
  if (plain) {
    mountPage("");
    document.getElementById("main").dataset.ev = "wiki";
  } else rogue();
  if (!nomain) $("#sw-stab")?.removeAttribute("data-nomain");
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
  const app = initTrio({ document, window, fetch: fetchImpl, reload: vi.fn(), loadEngine: engine.loadEngine, loadWeights: vi.fn(() => import(WEIGHTS_CHUNK)) });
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
const pick = (word) => {
  $("#sw-stab").value = word;
  change($("#sw-stab"));
};
const result = (c = AC2, over = {}) => ({ kind: "scenario", mode: "best-kit", status: "optimal", proven: true, label: null, F: c.F, value: c.value, kit: [...c.kit], buffs: [...c.buffs], hasteAssumed: c.hasteAssumed, elapsedMs: 12, ...over });
const sent = (t, count) => vi.waitFor(() => expect(t.engine.runs).toHaveLength(count), { timeout: 4000, interval: 10 });
const text = (selector) => ($(selector)?.textContent ?? "").replace(/\s+/g, " ").trim();
const query = () => Object.fromEntries(new URLSearchParams(window.location.search));
const rowNames = () => $$("#kit-body tr").map((tr) => tr.querySelector('[data-f="name"]').textContent);
const said = () => ($("#backstab") === null || $("#backstab").hidden ? null : $("#backstab").textContent);
const NOT_WORDS = ["", "ANY", "Main", "all", "off", "any ", " main", "1", "main,any", "anyone"];

// ---- the control ------------------------------------------------------------------------------------------------------------------------------------

describe("the select in the page as the generator writes it", () => {
  it("is in the Weapons assumption after the setups, has a label that names it, one hint that describes it, and the choice of no requirement alone until the code runs", () => {
    rogue();
    const select = $("#sw-stab");
    expect(select.disabled).toBe(true);
    expect([...select.options].map((o) => [o.value, o.textContent])).toEqual([["", "No requirement"]]);
    expect(document.querySelector('label[for="sw-stab"]').textContent).toBe("Backstab weapon");
    expect(select.getAttribute("aria-describedby")).toBe("stab-note");
    expect(text("#stab-note")).toBe(HINT);
    expect(select.closest("fieldset")).toBe($("#assume-weapons fieldset"));
    const order = [...$("#assume-weapons fieldset").querySelectorAll('input[name="setup"], #sw-stab')].map((node) => node.id);
    expect(order.at(-1)).toBe("sw-stab"); // (after every setup)
  });

  it("is made complete by the code: the choices of a piercer in a hand or an Any slot and of one in the main hand, with the words of the address, and the select is switched on with no request", async () => {
    const t = open();
    await t.app.whenIdle();
    const select = $("#sw-stab");
    expect(select.disabled).toBe(false);
    expect([...select.options].map((o) => [o.value, o.textContent])).toEqual([["", "No requirement"], ["any", "A piercer in a hand or an Any slot"], ["main", "A piercer in the main hand"]]);
    expect(select.value).toBe("");
    expect(select.labels[0].textContent).toBe("Backstab weapon");
    expect(query()).not.toHaveProperty("stab");
    expect(t.engine.runs).toHaveLength(0);
  });

  it("is a switch of the page: it is part of the line that says what is assumed only when it is on", async () => {
    const t = open();
    await t.app.whenIdle();
    expect(text('[data-f="s-assumes"]')).not.toMatch(/backstab/);
    expect(text("#assumes summary")).toMatch(/^Assumptions:/);
    pick("any");
    await sent(t, 1);
    expect(text('[data-f="s-assumes"]')).toMatch(/, backstab: a piercer in a hand or an Any slot$/);
    expect(text("#assumes summary")).toMatch(/^Assumptions changed:/);
    pick("main");
    await sent(t, 2);
    expect(text('[data-f="s-assumes"]')).toMatch(/, backstab: a piercer in the main hand$/);
  });

  it("is told to a visitor who cannot see the page, with the answer's own words once", async () => {
    const t = open();
    await t.app.whenIdle();
    listen();
    pick("main");
    await sent(t, 1);
    t.engine.runs[0].finish(result());
    await vi.waitFor(() => expect(text("#solve h3")).toBe(HEADING));
    expect(ANNOUNCED.join(" ")).toMatch(/Backstab weapon a piercer in the main hand\. Solved for your settings\./);
  });
});

describe("a page of a trio with no Rogue", () => {
  it("has no select, and a stab in the address is no choice there: the page opens as it was made, the address is written without it, and nothing is asked", async () => {
    for (const search of ["?stab=any", "?stab=main"]) {
      const t = open({ search, plain: true });
      await t.app.whenIdle();
      expect($("#sw-stab"), search).toBeNull();
      expect(window.location.search, search).not.toMatch(/stab/);
      await new Promise((resolve) => setTimeout(resolve, 400));
      expect(t.engine.runs, search).toHaveLength(0);
      document.body.innerHTML = "";
    }
  });
});

// ---- the address ------------------------------------------------------------------------------------------------------------------------------------

describe("the address", () => {
  for (const word of ["any", "main"]) {
    it(`opens on ?stab=${word}, which the optimizer works out: the select, the words and the request say so`, async () => {
      const t = open({ search: `?stab=${word}` });
      await sent(t, 1);
      expect($("#sw-stab").value).toBe(word);
      expect(t.engine.runs[0].request.scenario).toMatchObject({ buffs: "own", backstab: word });
      expect(t.engine.runs[0].request.scenario).not.toHaveProperty("reincarnations");
      expect(t.engine.runs[0].request.mode).toBe("best-kit");
      expect(query()).toMatchObject({ buffs: "own", stab: word });
      expect(text('[data-f="s-assumes"]')).toMatch(word === "any" ? /backstab: a piercer in a hand or an Any slot/ : /backstab: a piercer in the main hand/);
    });
  }

  it("has the word only when it is on, writes it when the select changes and takes it out when it goes back to no requirement", async () => {
    const t = open();
    await t.app.whenIdle();
    expect(query()).not.toHaveProperty("stab");
    pick("main");
    await sent(t, 1);
    expect(query().stab).toBe("main");
    pick("");
    await t.app.whenIdle();
    expect(query()).not.toHaveProperty("stab");
    expect(window.location.search).not.toMatch(/stab/);
    expect(t.engine.runs).toHaveLength(1); // (no request for the page that was made)
  });

  for (const bad of NOT_WORDS) {
    it(`opens as no requirement for ?stab=${JSON.stringify(bad)}, and the address is written without it`, async () => {
      const t = open({ search: `?stab=${encodeURIComponent(bad)}` });
      await t.app.whenIdle();
      expect($("#sw-stab").value).toBe("");
      expect(query()).not.toHaveProperty("stab");
      expect(window.location.search).toMatch(/race=/);
      await new Promise((resolve) => setTimeout(resolve, 400));
      expect(t.engine.runs).toHaveLength(0);
    });
  }

  it("opens as no requirement for a word that is given twice (which of the two?)", async () => {
    for (const search of ["?stab=any&stab=main", "?stab=main&stab=main"]) {
      const t = open({ search });
      await t.app.whenIdle();
      expect($("#sw-stab").value, search).toBe("");
      expect(window.location.search, search).not.toMatch(/stab/);
      expect(t.engine.runs, search).toHaveLength(0);
      document.body.innerHTML = "";
    }
  });

  it("keeps every other switch of the address with it, and they keep it: the sliders, the count of reincarnations, the buffs", async () => {
    const t = open({ search: "?role=tank&tier=4&buffs=raid&haste=1&reinc=2&stab=any&w=h1111" });
    await sent(t, 1);
    expect(t.engine.runs[0].request.scenario).toMatchObject({ role: "tank", buffs: "raid+haste", reincarnations: 2, backstab: "any" });
    expect(t.engine.runs[0].request.weights).toEqual({ multipliers: { AC: 0.5 } });
    expect(query()).toEqual({ race: expect.any(String), role: "tank", tier: "4", buffs: "raid", haste: "1", reinc: "2", stab: "any", w: "h1111" });
    $("#sw-tier").value = "10";
    change($("#sw-tier"));
    await sent(t, 2);
    expect(t.engine.runs[1].request.scenario.backstab).toBe("any");
    expect(query()).toMatchObject({ tier: "10", stab: "any" });
  });
});

// ---- the answer -------------------------------------------------------------------------------------------------------------------------------------

describe("the answer for a requirement", () => {
  it("is the optimizer's, and the word going back to none is the precomputed answer again, with no request", async () => {
    const t = open();
    await t.app.whenIdle();
    $("#buffs-own").checked = true; // (the page is made from the wiki level: the choice that it already has makes it read the shard of that view, the one it comes back to)
    change($("#buffs-own"));
    await t.app.whenIdle();
    const shard = rowNames();
    pick("main");
    await sent(t, 1);
    expect(t.engine.runs[0].request.scenario).toEqual({ race: expect.any(String), role: expect.any(String), buffs: "own", evidence: "wiki", setup: expect.any(String), backstab: "main" });
    t.engine.runs[0].finish(result());
    await vi.waitFor(() => expect(text("#solve h3")).toBe(HEADING));
    pick("");
    await t.app.whenIdle();
    expect(rowNames()).toEqual(shard);
    expect(t.engine.runs).toHaveLength(1);
    expect(query()).not.toHaveProperty("stab");
  });

  it("has a button back to the precomputed answer that puts the requirement back to none, with the count, the sliders and the priorities", async () => {
    const t = open({ search: "?reinc=3&stab=any" });
    await sent(t, 1);
    t.engine.runs[0].finish(result());
    await vi.waitFor(() => expect(text("#solve h3")).toBe(HEADING));
    $$("#solve button")[0].click();
    await t.app.whenIdle();
    expect($("#sw-stab").value).toBe("");
    expect($("#sw-reinc").value).toBe("0");
    expect(query()).not.toHaveProperty("stab");
    expect(query()).not.toHaveProperty("reinc");
    expect(t.engine.runs).toHaveLength(1);
  });

  it("is asked again for another word, and only the latest word is answered", async () => {
    const t = open();
    await t.app.whenIdle();
    pick("any");
    await sent(t, 1);
    pick("main");
    await sent(t, 2);
    expect(t.engine.runs.map((run) => run.request.scenario.backstab)).toEqual(["any", "main"]);
  });

  it("is not a precomputed view for a word, even with every other switch at its own", async () => {
    const t = open({ search: "?buffs=group&stab=any" });
    await sent(t, 1);
    expect(t.engine.runs[0].request.scenario).toMatchObject({ buffs: "group", backstab: "any" });
  });

  it("is said to have no kit when the optimizer proved that none meets the settings (an answer with no kit and a proof, not a time that ran out)", async () => {
    const t = open({ search: "?stab=main" });
    await sent(t, 1);
    t.engine.runs[0].finish({ ...result(), status: "infeasible", proven: true, F: null, value: null, kit: null, buffs: [], hasteAssumed: null });
    await vi.waitFor(() => expect(text("#solve")).toContain("No kit meets these settings."));
    expect(text("#solve")).toContain("The table shows the kit with no requirement.");
    expect(text("#solve")).not.toContain("not found in time");
  });
});

// ---- the Upgrade section ----------------------------------------------------------------------------------------------------------------------------

describe("the Upgrade section", () => {
  const NOTE = "These answers do not apply the Backstab weapon choice.";
  const note = () => ($("#upgrade-stab-note") === null || $("#upgrade-stab-note").hidden ? null : text("#upgrade-stab-note"));

  it("says that its answers do not apply the choice, from the moment a requirement is set, and says nothing when there is none", async () => {
    const t = open();
    await t.app.whenIdle();
    expect(note(), "no requirement, no sentence").toBeNull();
    pick("any");
    await sent(t, 1);
    expect(note()).toBe(NOTE);
    expect($("#upgrade-h").nextElementSibling).toBe($("#upgrade-stab-note")); // (under the heading of the section)
    pick("main");
    await sent(t, 2);
    expect(note()).toBe(NOTE);
    pick("");
    await t.app.whenIdle();
    expect(note()).toBeNull();
  });

  it("says it at once for an address that names a requirement, before the code of the section has been asked for", async () => {
    const t = open({ search: "?stab=main" });
    await sent(t, 1);
    expect(t.app.upgrade).toBeNull();
    expect(note()).toBe(NOTE);
  });

  it("asks for its answers with no requirement: no request of the section carries the field, while the request for the page's own kit does", async () => {
    const t = open({ search: "?stab=any" });
    await sent(t, 1);
    $("#upgrade-pick").dispatchEvent(new FocusEvent("focusin", { bubbles: true })); // (wakes the code of the section)
    await vi.waitFor(() => expect(t.app.upgrade).not.toBeNull(), { timeout: 5000, interval: 20 });
    await vi.waitFor(() => expect($("#upgrade-add").disabled).toBe(false), { timeout: 5000, interval: 20 });
    addByName("pellbrook mallet", "4");
    await vi.waitFor(() => expect(t.engine.runs.filter((run) => run.request.mode === "farm-path")).not.toHaveLength(0), { timeout: 5000, interval: 20 });
    const upgrade = t.engine.runs.filter((run) => run.request.mode !== "best-kit");
    expect(upgrade.length).toBeGreaterThan(0);
    for (const run of upgrade) expect(run.request.scenario, run.request.mode).not.toHaveProperty("backstab");
    expect(t.engine.runs.filter((run) => run.request.mode === "best-kit").every((run) => run.request.scenario.backstab === "any")).toBe(true);
    // a change of the requirement is no reason to ask the section's question again: its answer is the same
    const before = t.engine.runs.length;
    pick("main");
    await sent(t, before + 1); // (the page's own kit, for the new word)
    await new Promise((resolve) => setTimeout(resolve, 900));
    expect(t.engine.runs.length).toBe(before + 1);
  });
});

// ---- the table is the kit with no requirement until the answer comes ------------------------------------------------------------------------------------

describe("the kit that stands in for the answer", () => {
  const NONE_WORDS = "the kit with no requirement";

  it("is said to be the one with no requirement while the optimizer works, and the words go with the answer", async () => {
    const t = open();
    await t.app.whenIdle();
    pick("any");
    await sent(t, 1);
    expect(text("#solve")).toContain("Working out the kit for these settings…");
    expect(text("#solve")).toContain(`Until then the table shows ${NONE_WORDS}.`);
    t.engine.runs[0].finish(result());
    await vi.waitFor(() => expect(text("#solve h3")).toBe(HEADING));
    expect(text("#solve")).not.toContain("Until then");
  });

  it("says both when the view has a count of reincarnations and a requirement", async () => {
    const t = open({ search: "?reinc=2&stab=main" });
    await sent(t, 1);
    expect(text("#solve")).toContain("Until then the table shows the kit for no reincarnations and with no requirement.");
    t.engine.runs[0].fail(Object.assign(new Error("The optimizer stopped working."), { code: "worker-failed" }));
    await vi.waitFor(() => expect(text("#solve")).toContain("The optimizer stopped working."));
    expect(text("#solve")).toContain("The table shows the kit for no reincarnations and with no requirement.");
  });

  it("is not said for a view that has no requirement (the sliders say what they always said)", async () => {
    const t = open({ search: "?w=h1111" });
    await sent(t, 1);
    expect(text("#solve")).toContain("Working out the kit for these settings…");
    expect(text("#solve")).not.toMatch(/requirement/);
  });

  it("is said in the line of a request that was stopped, and it says what the precomputed answer is for, with no backstab requirement", async () => {
    const t = open();
    await t.app.whenIdle();
    pick("main");
    await sent(t, 1);
    $$("#solve button")[0].click(); // Stop
    await vi.waitFor(() => expect(text("#solve")).toContain("Stopped."));
    expect(text("#solve")).toMatch(/The table shows the precomputed answer for your own buffs, the role's own weights and no backstab requirement, not for your settings\./);
  });

  it("is said when the visitor declined the question", async () => {
    const t = open();
    await t.app.whenIdle();
    pick("main");
    await sent(t, 1);
    t.engine.runs[0].fail(Object.assign(new Error("declined"), { code: "declined" }));
    await vi.waitFor(() => expect(text("#solve")).toContain("The optimizer was not loaded"));
    expect(text("#solve")).toContain("the precomputed answer for your own buffs, the role's own weights and no backstab requirement, not for your settings.");
  });

  it("is said when the optimizer failed", async () => {
    const t = open();
    await t.app.whenIdle();
    pick("any");
    await sent(t, 1);
    t.engine.runs[0].fail(Object.assign(new Error("The optimizer stopped working."), { code: "worker-failed" }));
    await vi.waitFor(() => expect(text("#solve")).toContain("The optimizer stopped working."));
    expect(text("#solve")).toContain(`The table shows ${NONE_WORDS}.`);
  });

  it("is said in the engine's own sentence, with the choices to change, and no framing of a failure and no Try again, when the pool has no piercer that can stand where the requirement counts one", async () => {
    const t = open({ search: "?stab=main&setup=dw" });
    await sent(t, 1);
    const message = "No piercing weapon that a Rogue can use fits the main hand with this race, build and weapon setup.";
    t.engine.runs[0].fail(Object.assign(new Error(message), { code: "bad-request" }));
    await vi.waitFor(() => expect(text("#solve .solve-text")).toContain(message));
    expect(text("#solve .solve-text")).toBe(`${message} Choose another race, build or weapon setup, or no requirement. The table shows the kit with no requirement.`);
    expect(text("#solve .solve-text")).not.toMatch(/Couldn't work out|would not take|Try again/);
    expect($$("#solve button").filter((button) => !button.hidden), "a choice that no retry can change has no button").toHaveLength(0);
    expect($("#solve").classList.contains("solving")).toBe(false);
  });

  it("keeps the framing and the button for every other refusal of a view that has a requirement (the weights are refused, say)", async () => {
    const t = open({ search: "?stab=any" });
    await sent(t, 1);
    t.engine.runs[0].fail(Object.assign(new Error("The weight of a slider is not one the bundle has."), { code: "bad-request" }));
    await vi.waitFor(() => expect(text("#solve")).toContain("The optimizer would not take them"));
    expect(text("#solve")).toContain("Couldn't work out the kit for these settings.");
    expect($$("#solve button").map((button) => button.textContent)).toEqual(["Try again"]);
  });

  it("is not said for a failure of a view with no requirement", async () => {
    const t = open({ search: "?w=h1111" });
    await sent(t, 1);
    t.engine.runs[0].fail(Object.assign(new Error("The optimizer stopped working."), { code: "worker-failed" }));
    await vi.waitFor(() => expect(text("#solve")).toContain("The optimizer stopped working."));
    expect(text("#solve")).not.toMatch(/requirement/);
  });

  it("makes the line for the baked kit, and hides it for a kit that is not the baked one and whose file names no piercer (the line never describes a kit that is not shown)", async () => {
    const plain = open();
    await plain.app.whenIdle();
    expect(said(), "the baked kit of a page with the mark data-piercing and no place in it: the line says there is none").toBe(NONE);
    document.body.innerHTML = "";
    const t = open({ search: "?stab=any" });
    await sent(t, 1);
    const line = $("#backstab");
    expect(line, "the line was made (for the baked kit, and then for the kit shown)").not.toBeNull();
    expect(line.hidden, "the kit shown is a shard's, which says nothing of its piercers: no line").toBe(true);
    expect(said()).toBeNull();
  });
});

// ---- a choice the page can know is impossible ------------------------------------------------------------------------------------------------------------

describe("a piercer in the main hand under a setup whose main hand takes two-handers alone", () => {
  const SAID = "A two-hander fills the main hand, and no piercing weapon is one. Choose another weapon setup, or a piercer in a hand or an Any slot. The table shows the kit with no requirement.";
  const status = () => text("#status .status-text");
  const quiet = async (t, ms = 450) => {
    await t.app.whenIdle();
    await new Promise((resolve) => setTimeout(resolve, ms)); // (the pause before a request is sent)
  };
  const noDownload = (t) => {
    expect(t.engine.runs, "no request").toHaveLength(0);
    expect(t.engine.loaded, "the optimizer's code was not asked for").toEqual([]);
    expect(document.querySelector(".engine-consent"), "no question about the download").toBeNull();
    expect($("#solve") === null || $("#solve").hidden, "nothing in the answer area (the chunk that makes it was not even asked for)").toBe(true);
  };

  it("says so at once for an address that asks for it, as an ordinary status line with no button, and asks nothing", async () => {
    const t = open({ search: "?stab=main&setup=2h" });
    await quiet(t);
    expect($("#sw-stab").value).toBe("main");
    expect(query()).toMatchObject({ stab: "main", setup: "2h" });
    expect(status()).toBe(SAID);
    expect($("#status button"), "not a failure: no Try again").toBeNull();
    expect($("#status").classList.contains("quiet")).toBe(false);
    noDownload(t);
  });

  it("says the table is for no reincarnations too when a count of them is also set, in the words of the answer area's own line", async () => {
    const t = open({ search: "?stab=main&setup=2h&reinc=3" });
    await quiet(t);
    expect(query()).toMatchObject({ stab: "main", setup: "2h", reinc: "3" });
    const said = "A two-hander fills the main hand, and no piercing weapon is one. Choose another weapon setup, or a piercer in a hand or an Any slot. The table shows the kit for no reincarnations and with no requirement.";
    expect(status()).toBe(said);
    expect($("#status button"), "not a failure: no Try again").toBeNull();
    noDownload(t);
    // the same words as the line of a refusal for this view (the engine's sentence, what to change, and the table)
    document.body.innerHTML = "";
    const refused = open({ search: "?stab=main&reinc=3" });
    await sent(refused, 1);
    refused.engine.runs[0].fail(Object.assign(new Error("No piercing weapon that a Rogue can use fits the main hand with this race, build and weapon setup."), { code: "bad-request" }));
    await vi.waitFor(() => expect(text("#solve .solve-text")).toContain("The table shows the kit"));
    expect(text("#solve .solve-text")).toMatch(/ The table shows the kit for no reincarnations and with no requirement\.$/);
  });

  it("says so when the visitor chooses the requirement under that setup, or the setup under the requirement, and takes it back with the choice", async () => {
    const t = open();
    await t.app.whenIdle();
    $("#setup-2h").checked = true;
    change($("#setup-2h"));
    await t.app.whenIdle();
    pick("main");
    await quiet(t);
    expect(status()).toBe(SAID);
    noDownload(t);
    $("#setup-dw").checked = true; // another setup: the request goes out
    change($("#setup-dw"));
    await sent(t, 1);
    expect(text("#status .status-text")).not.toContain("A two-hander");
    expect(t.engine.runs[0].request.scenario).toMatchObject({ setup: "dw", backstab: "main" });
    $("#setup-2h").checked = true; // and back: the answer of the request is not drawn, and the line says it again
    change($("#setup-2h"));
    await quiet(t);
    expect(status()).toBe(SAID);
    expect($("#solve").hidden).toBe(true); // (the chunk is there now, and its answer area is cleared)
    pick("any"); // a piercer in a hand or an Any slot can be met there (an Any slot)
    await sent(t, 2);
    expect(t.engine.runs[1].request.scenario).toMatchObject({ setup: "2h", backstab: "any" });
    expect(text("#status .status-text")).not.toContain("A two-hander");
  });

  it("is a choice of the select the page was made with: a select that names no such setup leaves the request to the optimizer", async () => {
    const t = open({ search: "?stab=main&setup=2h", nomain: false });
    await sent(t, 1);
    expect(t.engine.runs[0].request.scenario).toMatchObject({ setup: "2h", backstab: "main" });
  });

  it("holds the Upgrade sentence and the rest of the page's words as for any other requirement", async () => {
    const t = open({ search: "?stab=main&setup=2h" });
    await quiet(t);
    expect(text("#upgrade-stab-note")).toBe("These answers do not apply the Backstab weapon choice.");
    expect(text('[data-f="s-assumes"]')).toMatch(/backstab: a piercer in the main hand$/);
  });
});

// ---- the notes that name what to change back ------------------------------------------------------------------------------------------------------------

describe("the notes of the runner-ups and of the robustness checks", () => {
  const openDetails = (selector) => {
    $(selector).open = true;
    $(selector).dispatchEvent(new Event("toggle"));
  };
  const RUNNERUPS = "Runner-ups are shown for the default assumptions only (your own buffs, the role's best weapon setup";

  it("name the requirement among what to change back, and say it with the words of the note a count of reincarnations gets", async () => {
    const t = open({ search: "?stab=any" });
    await sent(t, 1);
    openDetails("#runnerups");
    await vi.waitFor(() => expect($("#runnerups-na").hidden).toBe(false));
    expect(text("#runnerups-na")).toBe(`${RUNNERUPS}, the role's own weights and no backstab requirement). Change the assumptions back to see them.`);
    openDetails("#robust");
    await vi.waitFor(() => expect($("#robust-na").hidden).toBe(false));
    await t.app.whenIdle();
    expect(text("#robust-na")).toMatch(/^Not computed for this view\. The checks were made with .+, the role's own weights and no backstab requirement\. Change the assumptions back to see them\.$/);
  });

  it("name the count of reincarnations too, and both when a view has both, in one sentence each", async () => {
    const t = open({ search: "?reinc=2" });
    await sent(t, 1);
    openDetails("#runnerups");
    await vi.waitFor(() => expect($("#runnerups-na").hidden).toBe(false));
    expect(text("#runnerups-na")).toBe(`${RUNNERUPS}, the role's own weights and no reincarnations). Change the assumptions back to see them.`);
    document.body.innerHTML = "";
    const both = open({ search: "?reinc=2&stab=main" });
    await sent(both, 1);
    openDetails("#runnerups");
    await vi.waitFor(() => expect($("#runnerups-na").hidden).toBe(false));
    expect(text("#runnerups-na")).toBe(`${RUNNERUPS}, the role's own weights, no reincarnations and no backstab requirement). Change the assumptions back to see them.`);
    openDetails("#robust");
    await vi.waitFor(() => expect($("#robust-na").hidden).toBe(false));
    await both.app.whenIdle();
    expect(text("#robust-na")).toMatch(/, the role's own weights, no reincarnations and no backstab requirement\. Change the assumptions back to see them\.$/);
  });

  it("are what they were for a view that has neither (the sliders, say), and for the page that was made", async () => {
    const t = open({ search: "?w=h1111" });
    await sent(t, 1);
    openDetails("#runnerups");
    await vi.waitFor(() => expect($("#runnerups-na").hidden).toBe(false));
    expect(text("#runnerups-na")).toBe(`${RUNNERUPS} and the role's own weights). Change the assumptions back to see them.`);
  });
});

// ---- the flag of the best setup ---------------------------------------------------------------------------------------------------------------------------

describe("the flag of the setup that is best for the role", () => {
  const flags = () => $$("#assume-weapons .best-flag").filter((flag) => !flag.hidden && !flag.closest(".opt").hidden).map((flag) => flag.closest(".opt").querySelector("input").value);

  it("is the best with no requirement, so it is not shown while a requirement is set, and comes back with the choice", async () => {
    const t = open();
    await t.app.whenIdle();
    expect(flags()).toHaveLength(1);
    pick("any");
    await sent(t, 1);
    expect(flags()).toEqual([]);
    pick("");
    await t.app.whenIdle();
    expect(flags()).toHaveLength(1);
  });
});

// ---- the line about the backstab describes the kit shown ---------------------------------------------------------------------------------------------------

describe("the line about the backstab", () => {
  const MAIN_KEY = AC2.kit[20].slice(0, AC2.kit[20].lastIndexOf("@"));
  const OFF_KEY = AC2.kit[21].slice(0, AC2.kit[21].lastIndexOf("@"));
  const skill = (skillName, classes) => (record) => ({ weapon: { ...record.weapon, skill: skillName }, ...(classes === undefined ? {} : { classes }) });

  async function solve(changes, search = "?stab=any") {
    const t = open({ search, site: makeSite({ items: tableWith(changes) }) });
    await sent(t, 1);
    t.engine.runs[0].finish(result());
    await vi.waitFor(() => expect(text("#solve h3")).toBe(HEADING));
    return t;
  }

  it("names the piercer of the kit the optimizer worked out for the requirement", async () => {
    await solve({ [MAIN_KEY]: skill("1H Piercing") });
    expect(said()).toBe("Backstab: Ferryman's Pike (main hand) is a piercer.");
  });

  it("does not count a piercer that no Rogue can use: the backstab is the Rogue's (the same rule as the model's)", async () => {
    await solve({ [MAIN_KEY]: skill("1H Piercing", ["WAR", "PAL"]) });
    expect(said()).toBe(NONE);
    document.body.innerHTML = "";
    await solve({ [MAIN_KEY]: skill("1H Piercing", ["ROG", "BRD"]), [OFF_KEY]: skill("Piercing", ["ALL"]) });
    expect(said()).toBe("Backstab: Ferryman's Pike (main hand) and Pellbrook Mallet (off hand) are piercers.");
  });

  it("does not count a weapon whose page lists no damage or no delay (the model has no weapon for it)", async () => {
    await solve({ [MAIN_KEY]: (record) => ({ weapon: { ...record.weapon, skill: "1H Piercing", dmg: null } }) });
    expect(said()).toBe(NONE);
    document.body.innerHTML = "";
    await solve({ [MAIN_KEY]: (record) => ({ weapon: { ...record.weapon, skill: "1H Piercing", delay: null } }) });
    expect(said()).toBe(NONE);
  });
});
