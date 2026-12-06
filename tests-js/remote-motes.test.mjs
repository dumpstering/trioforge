// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// Spend your motes with an evaluator that answers later, as the remote evaluator does (static/remote/kitvalue.js: the order is worked out by the service, so `bestBuffsOfKit` and `moteWalkOf` give promises).
// The page code, the section's code and the fake site are those of upgrade-motes.test.mjs; the evaluator is the browser's own with each function made to answer a moment later. The list on the page is the one
// Python recorded (fixtures/site/mote-orders.json), a number of motes is worked out once however fast the visitor types, and a walk that cannot be had is a line with Try again.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { bestBuffsOfKit, loadKitBundle, moteWalkOf, valueOfKit } from "../pipeline/trioforge/site/static/engine/kitvalue.js";
import { readItemTable } from "../pipeline/trioforge/site/static/engine/items.js";
import { parseManifest } from "../pipeline/trioforge/site/static/engine/manifest.js";
import { STARTUP_COMPILE_MS, STARTUP_STALL_MS } from "../pipeline/trioforge/site/static/engine/protocol.js";
import { displayInt, fmtInt, fmtSigned } from "../pipeline/trioforge/site/static/format.js";
import { CONSENT_WORDS } from "../pipeline/trioforge/site/static/remote/service.js";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";
import { createMotes } from "../pipeline/trioforge/site/static/ui/motes.js";
import { ITEMS_BYTES, makeSite, sha256, siteFetch } from "./engine-site-fixture.mjs";
import { addByName, equipStep, fakeEngine, kitOf, mountAnswer, words } from "./upgrade-answer-helpers.mjs";
import { $, $$, mountPage, type, wake } from "./upgrade-helpers.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const CONTRACT = resolve(HERE, "../fixtures/site/contract");
const MAIN = "/engine-manifest.json";
const KITVALUE_PATH = "/assets/engine/kitvalue-AAAAAAAA.js";
const KITVALUE_BYTES = new TextEncoder().encode("export const evaluator = true;\n");
const script = (bytes) => new Response(bytes, { status: 200, headers: { "content-type": "text/javascript; charset=utf-8" } });
const TABLE_JSON = JSON.parse(ITEMS_BYTES.toString("utf8"));
const { cases, extra } = JSON.parse(readFileSync(resolve(HERE, "../fixtures/site/mote-orders.json"), "utf8"));
// the item table of the fixture with the invented items of the runs added (the page's own table, in the tests that run the whole page, does not have them)
const WITH_RUNS = readItemTable({ ...TABLE_JSON, count: TABLE_JSON.items.length + extra.length, items: [...TABLE_JSON.items, ...extra] });
const NAMES = new Map([...TABLE_JSON.items, ...extra].map((item) => [item.id, item.name]));
const nameOf = (key) => NAMES.get(Number(key.slice(1))) ?? key;
const BAKED = cases.find((row) => row.name.startsWith("the best kit of the fixture's baked page"));
const EQUIP = cases[0]; // Equip now's kit of the first scenario, with a limit of 40 motes
const WEIGHTED = cases.find((row) => row.weights !== undefined && row.name.startsWith("under drawn weights"));
const OVERTAKE = cases.find((row) => row.name.startsWith("an ear of 25 haste behind a neck"));
const OVERTAKE_THREE = cases.find((row) => row.name.startsWith("the same, with three motes"));
const OVERTAKE_EIGHT = cases.find((row) => row.name.startsWith("the same, with eight motes"));
const PLATEAU = cases.find((row) => row.name.startsWith("a dagger of damage five"));
/** The browser's evaluator with every function answering later (a promise), as a remote one does. `calls` counts the walks. */
const later = (fn) => async (...args) => {
  await new Promise((resolve) => setTimeout(resolve, 5));
  return fn(...args);
};
const EVALUATOR = { moteWalkOf: later(moteWalkOf), bestBuffsOfKit: later(bestBuffsOfKit), loadKitBundle, valueOfKit: later(valueOfKit) };
const dataFile = (name) => JSON.parse(readFileSync(resolve(CONTRACT, `data/${name}.json`), "utf8"));
const serveShards = (url) => {
  if (!String(url).startsWith("/data/pal-mnk-ber/")) return undefined;
  const name = String(url).replace("/data/pal-mnk-ber/", "").replace(".json", "");
  return new Response(JSON.stringify(dataFile(name)), { status: 200, headers: { "content-type": "application/json" } });
};

// The panel carries a run on in slices of 12 ms of the clock it is given (window.performance.now: motes.js, pump) and gives the page a turn between two slices. A machine that is busy ends a slice
// earlier, so a short run that is one slice when the machine is idle came in two or three, and a test that read the list right after it typed a number, or the end of the list right after
// its last line, read half of a run; with every other test of the suite running at once it also meant a hop of the page for each slice, which took seconds. The clock of a test therefore
// stands still, which carries a run to its end in one slice whatever the load; the tests that are about the slices say their own clock (`slowClock`, and the one of "does not draw what a run").
beforeEach(() => {
  vi.spyOn(window.performance, "now").mockReturnValue(0);
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
  window.localStorage.clear();
  window.history.replaceState(null, "", "/trio/pal-mnk-ber/");
  document.body.replaceChildren();
});

/**
 * The page code on the contract page, with the section's code woken by a first focus on its pick box (or not woken: `wake: false`). `evaluator` is what the evaluator's script is, once the page has
 * fetched it and checked its SHA-256; the stand-in optimizer is the one of the answer's tests.
 */
function open({ wake: woken = true, evaluator = EVALUATOR, loadEvaluator, listed = true, bytes = KITVALUE_BYTES, reload = vi.fn() } = {}) {
  mountPage();
  const made = makeSite();
  if (listed) made.manifestJson.kitvalue = { path: KITVALUE_PATH, bytes: KITVALUE_BYTES.length, gzip: 20, sha256: sha256(KITVALUE_BYTES) };
  made.files.set(MAIN, new TextEncoder().encode(JSON.stringify(made.manifestJson)));
  const net = siteFetch(made, { serve: (url) => (new URL(url, "https://trioforge.test").pathname === KITVALUE_PATH ? script(bytes) : serveShards(url)) });
  const engine = fakeEngine();
  const loadEngine = vi.fn(async (url) => (String(url).includes("/kitvalue-") ? (loadEvaluator ? loadEvaluator() : evaluator) : engine.loadEngine(url)));
  const app = initTrio({ document, window, fetch: net.fetchImpl, loadEngine, reload });
  if (woken) $("#upgrade-pick").dispatchEvent(new FocusEvent("focusin", { bubbles: true }));
  return { app, net, engine, loadEngine, reload };
}

const text = (selector) => ($(selector)?.textContent ?? "").replace(/\s+/g, " ").trim();
const waitFor = (check, timeout = 5000) => vi.waitFor(check, { timeout, interval: 10 });
const lines = () => $$("#upgrade-motes-list > li").map((li) => li.querySelector(".step-what").textContent);
const factsOf = (li) => [...li.querySelectorAll(".owned-meta")].map((node) => node.textContent);
const tick = () => $("#upgrade-motes-open");
const slot = (index) => document.querySelectorAll("#kit-body tr th")[index].textContent;
/** A change in kit value as the page writes a difference (the section's own rule): half up, "+<1" for a gain that rounds to nothing. */
function signed(value) {
  const shown = displayInt(value);
  if (shown === 0 && value > 0) return "+<1";
  if (shown === 0 && value < 0) return `${fmtSigned(-1).slice(0, -1)}<1`;
  return fmtSigned(shown);
}
const number = (fraction) => Number(BigInt(fraction.split("/")[0])) / Number(BigInt(fraction.split("/")[1]));
const STATS = new Map([["HASTE", "Haste"], ["FIRE", "FR"], ["COLD", "CR"], ["MAGIC", "MR"], ["POISON", "PR"], ["DISEASE", "DR"], ["MANA", "Mana"], ["END", "End"], ["HPREG", "HP regen"], ["MANAREG", "Mana regen"], ["ENDREG", "End regen"], ["DMG", "Damage"]]); // prettier-ignore
/** The line of a step that Python recorded, as the page words it: "Chest: <item> +7 to +8, +142". */
const lineOf = (step) => `${slot(step.place)}: ${nameOf(step.key)} +${step.from} to +${step.to}, ${step.motes > 1 ? `${step.motes} motes, ` : ""}${signed(number(step.gain))}`;
const movedOf = (step) => step.moved.map(([name, amount]) => `${STATS.get(name) ?? name} ${signed(number(amount))}`).join(", ");
const valueOf = (step) => `kit value ${fmtInt(displayInt(number(step.F)))}`;
/** The motes spent so far, said once a run has made them differ from the number of the line. */
const spentOf = (step) => (step.spent === step.index ? [] : [`${step.spent} motes so far`]);
/** The list on the page is the first `count` steps Python recorded for the row: the line, the stats that moved and the kit value after the step. */
const check = (row, count = row.steps.length) => {
  expect(lines()).toEqual(row.steps.slice(0, count).map(lineOf));
  $$("#upgrade-motes-list > li").forEach((li, at) => {
    const step = row.steps[at];
    expect(factsOf(li), `step ${step.index}`).toEqual([...(step.moved.length === 0 ? [] : [movedOf(step)]), valueOf(step), ...spentOf(step)]);
  });
};
/** The visitor ticks the box (a click, which is what a pointer or the space key does to a check box). */
const tickBox = () => tick().click();
/** The kit of the page is drawn again at another tier, as a switch does (the rows of Wear this are written). */
function drawKit({ tier }) {
  for (const row of document.querySelectorAll("#kit-body tr")) {
    if (row.querySelector('[data-f="name"] a') !== null) row.querySelector('[data-f="tier"]').textContent = `+${tier}`;
  }
}
const choose = (selector) => {
  const radio = $(selector);
  radio.checked = true;
  radio.dispatchEvent(new Event("change", { bubbles: true }));
};


describe("the best kit of the page, with an evaluator that answers later", () => {
  /** The panel is open on the page's kit (no gear): the list of the baked kit, all the way. */
  async function opened(options) {
    const run = open(options);
    await run.app.whenIdle();
    await waitFor(() => expect($("#upgrade-motes")).not.toBeNull());
    tickBox();
    await waitFor(() => expect($("#upgrade-motes-end").hidden).toBe(false));
    return run;
  }

  it("has its list the one Python recorded, line by line, and says it is working while the order comes", async () => {
    const run = open();
    await run.app.whenIdle();
    await waitFor(() => expect($("#upgrade-motes")).not.toBeNull());
    tickBox();
    expect(text("#upgrade-motes-state")).toBe("Working out the order of motes…");
    expect(lines()).toEqual([]);
    await waitFor(() => expect($("#upgrade-motes-end").hidden).toBe(false));
    expect(BAKED.steps.length).toBe(120);
    check(BAKED);
    expect(text("#upgrade-motes-end")).toBe("After these, no mote adds any kit value: 6 could still be spent, and none of them gains anything.");
    expect(text("#upgrade-motes-state")).toBe("");
  });

  it("works out each number of motes once, however fast the visitor types: the order for a number that is on its way is waited for, not asked for again", async () => {
    const walks = vi.fn(later(moteWalkOf));
    const run = open({ evaluator: { ...EVALUATOR, moteWalkOf: walks } });
    await run.app.whenIdle();
    await waitFor(() => expect($("#upgrade-motes")).not.toBeNull());
    type($("#upgrade-motes-n"), "3");
    tickBox();
    await waitFor(() => expect(lines()).toHaveLength(3));
    // three keys in a row for numbers whose order has not come yet, and a return to one that has
    type($("#upgrade-motes-n"), "10");
    type($("#upgrade-motes-n"), "2");
    type($("#upgrade-motes-n"), "10");
    type($("#upgrade-motes-n"), "");
    type($("#upgrade-motes-n"), "");
    await waitFor(() => expect(lines()).toHaveLength(120));
    check(BAKED);
    type($("#upgrade-motes-n"), "10");
    await waitFor(() => expect(lines()).toHaveLength(10));
    check(BAKED, 10);
    type($("#upgrade-motes-n"), "2");
    check(BAKED, 2);
    expect(walks).toHaveBeenCalledTimes(4); // 3, 10, 2 and the whole order: once each
  });

  it("shows the order of the number that is in the box when it comes, and not that of a number typed over", async () => {
    await opened();
    const box = $("#upgrade-motes-n");
    type(box, "7");
    type(box, "4");
    await waitFor(() => expect(lines()).toHaveLength(4));
    check(BAKED, 4);
    expect(text("#upgrade-motes-end")).toBe("These are the first 4 motes.");
  });

  it("says that the order could not be worked out when the service cannot, with Try again, and works when the retry can", async () => {
    let fail = true;
    const evaluator = { ...EVALUATOR, moteWalkOf: async (view) => (fail ? Promise.reject(new Error("no")) : EVALUATOR.moteWalkOf(view)) };
    const run = open({ evaluator });
    await run.app.whenIdle();
    await waitFor(() => expect($("#upgrade-motes")).not.toBeNull());
    tickBox();
    await waitFor(() => expect(text("#upgrade-motes-state")).toMatch(/^The order of motes could not be worked out here./));
    expect(lines()).toEqual([]);
    fail = false;
    $("#upgrade-motes-state button").click();
    await waitFor(() => expect(lines()).toHaveLength(120));
    expect(text("#upgrade-motes-state")).toBe("");
  });

  it("does not draw an order that comes for a kit that has gone: the view changes while it is on its way", async () => {
    let release = null;
    const slow = (fn) => (view) => new Promise((resolve) => (release = () => resolve(fn(view))));
    const run = open({ evaluator: { ...EVALUATOR, moteWalkOf: slow(moteWalkOf) } });
    await run.app.whenIdle();
    await waitFor(() => expect($("#upgrade-motes")).not.toBeNull());
    tickBox();
    await waitFor(() => expect(release).not.toBeNull());
    tickBox(); // closed: the session is over
    release();
    await new Promise((resolve) => setTimeout(resolve, 30));
    expect(lines()).toEqual([]);
    expect($("#upgrade-motes").hidden).toBe(true);
  });
});

describe("nothing leaves the page before the visitor has agreed", () => {
  const SENTENCE = "To work this out, the items and counts you enter are sent to TrioForge's server. They are not stored.";
  /** What the remote evaluator says of the visitor's yes (kitvalue.js: `consent`). */
  function consentOf(given = false) {
    const consent = {
      given,
      granted: vi.fn(() => consent.given),
      grant: vi.fn(() => {
        consent.given = true;
      }),
      words: CONSENT_WORDS,
    };
    return consent;
  }

  it("says, where the order goes, the consent line for the visitor's own gear and settings with its button, and asks the evaluator nothing until it is pressed; then the order is the one Python recorded", async () => {
    const consent = consentOf();
    const buffs = vi.fn(later(bestBuffsOfKit));
    const walks = vi.fn(later(moteWalkOf));
    const run = open({ evaluator: { ...EVALUATOR, bestBuffsOfKit: buffs, moteWalkOf: walks, consent } });
    await run.app.whenIdle();
    await waitFor(() => expect($("#upgrade-motes")).not.toBeNull());
    tickBox();
    await waitFor(() => expect(text("#upgrade-motes-state")).toContain(SENTENCE));
    await run.app.whenIdle();
    expect($("#upgrade-motes-state .status-text").textContent).toBe(SENTENCE);
    expect($$("#upgrade-motes-state button").map((button) => button.textContent)).toEqual(["Work it out on the server"]);
    expect(buffs).not.toHaveBeenCalled();
    expect(walks).not.toHaveBeenCalled();
    expect(lines()).toEqual([]);
    $("#upgrade-motes-state button").click();
    expect(consent.grant).toHaveBeenCalledTimes(1);
    await waitFor(() => expect($("#upgrade-motes-end").hidden).toBe(false));
    check(BAKED);
    expect(text("#upgrade-motes-state")).toBe("");
  });

  it("asks nothing of a visitor who has agreed already: the order comes with no line and no button", async () => {
    const run = open({ evaluator: { ...EVALUATOR, consent: consentOf(true) } });
    await run.app.whenIdle();
    await waitFor(() => expect($("#upgrade-motes")).not.toBeNull());
    tickBox();
    await waitFor(() => expect($("#upgrade-motes-end").hidden).toBe(false));
    check(BAKED);
    expect($$("#upgrade-motes-state button")).toEqual([]);
  });
});

describe("an evaluator that meets trouble, as a remote one does", () => {
  const changed = () => Object.assign(new Error("The data was updated. Reload the page to use it."), { code: "engine-load", dataUpdated: true });

  it("says that the data was updated, with a Reload, when the release changed while the best buffs or the order were asked for (409), and the page says it too", async () => {
    for (const [name, evaluator] of [
      ["the best buffs", { ...EVALUATOR, bestBuffsOfKit: async () => Promise.reject(changed()) }],
      ["the order", { ...EVALUATOR, moteWalkOf: async () => Promise.reject(changed()) }],
    ]) {
      const run = open({ evaluator });
      await run.app.whenIdle();
      await waitFor(() => expect($("#upgrade-motes")).not.toBeNull());
      tickBox();
      await waitFor(() => expect(text("#upgrade-motes-state")).toContain("Data updated, reload the page to see this order."));
      expect($$("#upgrade-motes-state button").map((button) => button.textContent), name).toEqual(["Reload"]);
      expect(lines(), name).toEqual([]);
      expect(text("#status"), name).toContain("Data updated, reload the page to see the new data.");
      $("#upgrade-motes-state button").click();
      expect(run.reload, name).toHaveBeenCalledTimes(1);
      document.body.replaceChildren();
    }
  });

  it("ends the calls of an order that is not wanted any more: the panel is closed while the best buffs, or the order, are on their way", async () => {
    const signals = { buffs: [], walks: [] };
    const hang = (list, fn) => (view, options) => {
      list.push(options?.signal);
      return new Promise((resolve, reject) => {
        options?.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")), { once: true });
        if (list.length > 1) resolve(fn(view));
      });
    };
    open({ evaluator: { ...EVALUATOR, bestBuffsOfKit: hang(signals.buffs, bestBuffsOfKit), moteWalkOf: hang(signals.walks, moteWalkOf) } });
    await waitFor(() => expect($("#upgrade-motes")).not.toBeNull());
    tickBox();
    await waitFor(() => expect(signals.buffs).toHaveLength(1)); // (the best buffs are on their way)
    expect(signals.buffs[0].aborted).toBe(false);
    tickBox(); // closed: the order is not wanted
    await waitFor(() => expect(signals.buffs[0].aborted).toBe(true));
    expect(text("#upgrade-motes-state")).toBe("");
    tickBox();
    await waitFor(() => expect(signals.buffs).toHaveLength(2)); // (asked again: the best buffs come, and the walk begins)
    await waitFor(() => expect(signals.walks).toHaveLength(1));
    expect(signals.walks[0].aborted).toBe(false);
    tickBox(); // closed while the walk is on its way
    await waitFor(() => expect(signals.walks[0].aborted).toBe(true));
    expect(lines()).toEqual([]);
  });
});

// ---- a request that is not the number shown ----------------------------------------------------------------------------------------------------------------------------------

describe("a request for a number that is not the one in the box", () => {
  /** The panel is open with the whole order drawn, and `moteWalkOf` is the one the test gives (the browser's, answering later, for what it does not hold back). */
  async function openedWith(walkOf, { remote = false } = {}) {
    const agreed = { granted: () => true, grant() {}, words: CONSENT_WORDS }; // (a remote build's evaluator has the gate, and the visitor has agreed)
    const run = open({ evaluator: { ...EVALUATOR, moteWalkOf: walkOf, ...(remote ? { consent: agreed } : {}) } });
    if (remote) $("main").dataset.engine = "remote"; // (the mark that a remote build puts on the main element)
    await run.app.whenIdle();
    await waitFor(() => expect($("#upgrade-motes")).not.toBeNull());
    tickBox();
    await waitFor(() => expect($("#upgrade-motes-end").hidden).toBe(false));
    return run;
  }

  it("that fails after a newer number was answered is forgotten: the answer stays, and the panel does not say that the order could not be worked out", async () => {
    let failFive = null;
    const walk = (view, options) => (view.motes === 5 ? new Promise((_resolve, reject) => (failFive = reject)) : later(moteWalkOf)(view, options));
    await openedWith(walk);
    type($("#upgrade-motes-n"), "5");
    await waitFor(() => expect(failFive).not.toBeNull());
    type($("#upgrade-motes-n"), "3");
    await waitFor(() => expect(lines()).toHaveLength(3));
    check(BAKED, 3);
    failFive(new Error("the service did not answer"));
    await new Promise((resolve) => setTimeout(resolve, 60));
    expect(lines()).toHaveLength(3);
    check(BAKED, 3);
    expect(text("#upgrade-motes-state")).toBe("");
    expect($$("#upgrade-motes-state button")).toEqual([]);
    expect(text("#upgrade-motes-end")).toBe("These are the first 3 motes.");
  });

  it("that fails while it is the number shown still fails the panel, with Try again, as it did", async () => {
    let failFive = null;
    const walk = (view, options) => (view.motes === 5 ? new Promise((_resolve, reject) => (failFive = reject)) : later(moteWalkOf)(view, options));
    await openedWith(walk);
    type($("#upgrade-motes-n"), "5");
    await waitFor(() => expect(failFive).not.toBeNull());
    failFive(new Error("the service did not answer"));
    await waitFor(() => expect(text("#upgrade-motes-state")).toMatch(/^The order of motes could not be worked out here./));
    expect($$("#upgrade-motes-state button").map((button) => button.textContent)).toEqual(["Try again"]);
  });

  it("is asked for once the visitor has stopped typing, in a remote build: a number typed over is never asked for, and one whose order is known is shown at once", async () => {
    const walks = vi.fn(later(moteWalkOf));
    await openedWith(walks, { remote: true });
    expect(walks).toHaveBeenCalledTimes(1);
    const box = $("#upgrade-motes-n");
    type(box, "7");
    type(box, "4");
    expect(walks).toHaveBeenCalledTimes(1); // (typing: nothing is asked)
    await new Promise((resolve) => setTimeout(resolve, 100));
    expect(walks).toHaveBeenCalledTimes(1); // (the pause of the sliders is not over)
    await waitFor(() => expect(lines()).toHaveLength(4));
    check(BAKED, 4);
    expect(walks).toHaveBeenCalledTimes(2);
    expect(walks.mock.calls.map(([view]) => view.motes)).toEqual([null, 4]);
    type(box, "");
    check(BAKED); // (the whole order is known: it is shown at once, with no pause)
    expect(walks).toHaveBeenCalledTimes(2);
  });

  it("is asked for at the pause of the sliders, the same one", () => {
    const weights = readFileSync(resolve(HERE, "../pipeline/trioforge/site/static/ui/weights.js"), "utf8").match(/^const PAUSE_MS = (\d+);/m);
    const motes = readFileSync(resolve(HERE, "../pipeline/trioforge/site/static/ui/motes.js"), "utf8").match(/^const ASK_PAUSE_MS = (\d+);/m);
    expect(weights).not.toBeNull();
    expect(motes).not.toBeNull();
    expect(Number(motes[1])).toBe(Number(weights[1]));
  });

  it("is ended at once, in a remote build, when the box shows another number: the call for the number that is gone has its signal ended, and the one for the number that is shown is not", async () => {
    const signals = new Map();
    const hang = (view, options) => {
      if (view.motes === null) return later(moteWalkOf)(view, options);
      signals.set(view.motes, options?.signal);
      return new Promise((_resolve, reject) => options?.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")), { once: true }));
    };
    await openedWith(hang, { remote: true });
    const box = $("#upgrade-motes-n");
    type(box, "9");
    await waitFor(() => expect(signals.has(9)).toBe(true));
    expect(signals.get(9).aborted).toBe(false);
    type(box, "2");
    expect(signals.get(9).aborted).toBe(true); // (at once: the pause of the new number has not passed)
    await waitFor(() => expect(signals.has(2)).toBe(true));
    expect(signals.get(2).aborted).toBe(false);
    expect(text("#upgrade-motes-state")).not.toMatch(/could not be worked out/);
    type(box, "9"); // (the number comes back: it is asked for again, since its call was ended)
    await waitFor(() => expect(signals.get(9).aborted).toBe(false));
    expect(signals.get(2).aborted).toBe(true);
  });

  it("is not ended in a build that is not a remote one's: the browser's evaluator ignores the signal, and each number is asked for once as it was", async () => {
    const seen = [];
    const walk = (view, options) => {
      seen.push(options?.signal);
      return later(moteWalkOf)(view, options);
    };
    await openedWith(walk);
    const box = $("#upgrade-motes-n");
    type(box, "10");
    type(box, "2");
    await waitFor(() => expect(lines()).toHaveLength(2));
    expect(seen.slice(1).every((signal) => signal.aborted === false)).toBe(true);
  });
});

// ---- a gate that cannot be read ------------------------------------------------------------------------------------------------------------------------------------------------

describe("a remote build whose gate cannot be read sends nothing", () => {
  const BROKEN = [undefined, null, {}, { granted: true }, { granted: () => { throw new Error("broken"); } }, { granted: () => false, grant() {} }, { granted: () => false, words: CONSENT_WORDS }];

  it.each(BROKEN.map((gate, at) => [at, gate]))("says the consent line for the visitor's own gear and asks the evaluator nothing (gate %i)", async (_at, gate) => {
    const buffs = vi.fn(later(bestBuffsOfKit));
    const walks = vi.fn(later(moteWalkOf));
    const run = open({ evaluator: { ...EVALUATOR, bestBuffsOfKit: buffs, moteWalkOf: walks, ...(gate === undefined ? {} : { consent: gate }) } });
    $("main").dataset.engine = "remote";
    await run.app.whenIdle();
    await waitFor(() => expect($("#upgrade-motes")).not.toBeNull());
    tickBox();
    await waitFor(() => expect(text("#upgrade-motes-state")).toContain("To work this out, the items and counts you enter are sent to TrioForge's server. They are not stored."));
    await run.app.whenIdle();
    expect(buffs).not.toHaveBeenCalled();
    expect(walks).not.toHaveBeenCalled();
    expect(lines()).toEqual([]);
    expect($$("#upgrade-motes-state button").length).toBeLessThanOrEqual(1);
  });
});
