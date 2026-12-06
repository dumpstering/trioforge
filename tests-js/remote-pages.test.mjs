// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// What the page does with the trouble of a remote evaluator (static/remote/kitvalue.js): a release that changed (409) on the value of a shared kit gives the Reload offer there, as it does for the rates; and a
// call whose answer the page no longer wants (a newer valuation, the rates closed or followed to another kit) is ended through the signal the page gives it. The evaluator here is a stand-in that the test
// drives (the page's own code, the fake site of the engine tests and the contract copy of the trio page are the real ones: the scaffolding of upgrade-shared-kit.test.mjs and priorities-page.test.mjs).
// The consent line that a call waits for (the sentence and its button, where the answer would go) is held here for the shared kit and the rates, and in remote-motes.test.mjs for the motes panel; what the
// evaluator does without the yes is in remote-consent.test.mjs.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it, vi } from "vitest";
import { loadKitBundle } from "../pipeline/trioforge/site/static/engine/kitvalue.js";
import { CONSENT_WORDS } from "../pipeline/trioforge/site/static/remote/service.js";
import { encodeKit } from "../pipeline/trioforge/site/static/input/kitcode.js";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";
import { makeSite, sha256, siteFetch } from "./engine-site-fixture.mjs";
import { fakeEngine } from "./upgrade-answer-helpers.mjs";
import { $, $$, mountPage } from "./upgrade-helpers.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const CONTRACT = resolve(HERE, "../fixtures/site/contract");
const MAIN = "/engine-manifest.json";
const EVALUATOR = "/assets/engine/kitvalue-AAAAAAAA.js";
const SCRIPT = new TextEncoder().encode("export const evaluator = true;\n");
const script = (bytes) => new Response(bytes, { status: 200, headers: { "content-type": "text/javascript; charset=utf-8" } });
const encode = (value) => new TextEncoder().encode(JSON.stringify(value));
const dataFile = (name) => JSON.parse(readFileSync(resolve(CONTRACT, `data/${name}.json`), "utf8"));
const text = (selector) => ($(selector)?.textContent ?? "").replace(/\s+/g, " ").trim();
const waitFor = (check) => vi.waitFor(check, { timeout: 5000, interval: 10 });
const changed = () => Object.assign(new Error("The data was updated. Reload the page to use it."), { code: "engine-load", dataUpdated: true });
const KIT_SLOTS = [[0, 90001, 4], [1, 90006, 4], [2, 90007, 4], [4, 90011, 4], [6, 90016, 4], [10, 90023, 4], [13, 90029, 10], [14, 90030, 4], [20, 80923, 4], [21, 80113, 0]];
const payload = () => encodeKit({ v: 1, trio: "pal-mnk-ber", race: "OGR", level: 50, slots: KIT_SLOTS });

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  window.localStorage.clear();
  window.history.replaceState(null, "", "/trio/pal-mnk-ber/");
  document.body.replaceChildren();
});

/** The shards of the page (what a switch fetches) are asked for by a path of the page; the engine's files are the fake site's. */
const serveShards = (url) => {
  const name = /^\/data\/pal-mnk-ber\/(.+)\.json$/.exec(String(url))?.[1];
  return name === undefined ? undefined : new Response(JSON.stringify(dataFile(name)), { status: 200, headers: { "content-type": "application/json" } });
};

/** The page code on the contract page with a kit that came in the address, and the evaluator the test gives (a module of the functions the page calls). */
function openShared(evaluator) {
  mountPage();
  const made = makeSite();
  made.manifestJson.kitvalue = { path: EVALUATOR, bytes: SCRIPT.length, gzip: 20, sha256: sha256(SCRIPT) };
  made.files.set(MAIN, encode(made.manifestJson));
  const net = siteFetch(made, { serve: (url) => (new URL(url, "https://trioforge.test").pathname === EVALUATOR ? script(SCRIPT) : serveShards(new URL(url, "https://trioforge.test").pathname)) });
  const reload = vi.fn();
  const app = initTrio({ document, window, fetch: net.fetchImpl, reload, loadEngine: async () => ({ loadKitBundle, ...evaluator }), kit: { payload: payload(), source: "fragment", cleared: true } });
  return { app, net, reload };
}

const choose = (selector) => {
  const radio = $(selector);
  radio.checked = true;
  radio.dispatchEvent(new Event("change", { bubbles: true }));
};
const VALUE = { value: 1000, F: "1000/1", buffs: [], counted: 10, left: [], setup: "dw", hasteAssumed: 30, exact: true, evaluations: 1 };

describe("the value of a shared kit, from an evaluator that answers later", () => {
  it("is a release that changed (409): the panel says that the data was updated, with the Reload that the section offers for a kit, and the page says it too", async () => {
    const { app, reload } = openShared({ valueOfKit: async () => Promise.reject(changed()) });
    await waitFor(() => expect(text("#shared-kit-state")).toContain("Data updated, reload the page to see this kit."));
    await app.whenIdle();
    expect($$("#shared-kit-state button").map((button) => button.textContent)).toEqual(["Reload"]);
    expect($("#shared-kit-value").hidden).toBe(true);
    expect(text("#status")).toContain("Data updated, reload the page to see the new data.");
    expect($$("#status button").map((button) => button.textContent)).toEqual(["Reload"]);
    $("#shared-kit-state button").click();
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("is a time-out (the evaluator ran out of its 35 seconds): the page's own 'could not be worked out', with Try again, which asks again", async () => {
    let fail = true;
    const calls = vi.fn(async () => (fail ? Promise.reject(Object.assign(new Error("The server did not answer in time, and the request was stopped."), { code: "watchdog" })) : VALUE));
    openShared({ valueOfKit: calls });
    await waitFor(() => expect(text("#shared-kit-state")).toContain("The value could not be worked out here."));
    expect($$("#shared-kit-state button").map((button) => button.textContent)).toEqual(["Try again"]);
    fail = false;
    $("#shared-kit-state button").click();
    await waitFor(() => expect(text("#shared-kit-value")).toContain("Kit value 1,000"));
    expect(calls).toHaveBeenCalledTimes(2);
  });

  it("ends the call whose answer is no longer wanted: a newer valuation (another view) takes the place of one that is still on its way, through the signal it was given", async () => {
    const signals = [];
    const valueOfKit = vi.fn((_view, options) => {
      signals.push(options?.signal);
      return new Promise((resolve, reject) => {
        options?.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")), { once: true });
        if (signals.length >= 2) resolve(VALUE);
      });
    });
    const { app } = openShared({ valueOfKit });
    await waitFor(() => expect(signals).toHaveLength(1));
    expect(signals[0]).toBeInstanceOf(AbortSignal);
    expect(signals[0].aborted).toBe(false);
    choose('input[name="role"][value="melee"]'); // (the view changes: the value of the first is not wanted)
    await app.whenIdle();
    await waitFor(() => expect(signals).toHaveLength(2));
    expect(signals[0].aborted).toBe(true);
    expect(signals[1].aborted).toBe(false);
    await waitFor(() => expect(text("#shared-kit-value")).toContain("Kit value 1,000"));
    expect(text("#shared-kit-state")).toBe(""); // (the ended call is no fault: nothing of it is said)
  });
});

// ---- the exchange rates ---------------------------------------------------------------------------------------------------------------------------------------

/** The page with its code started and the evaluator the test gives for the rates (and the stand-in for the optimizer's client for everything else). */
function openRates(evaluator) {
  mountPage("");
  document.getElementById("main").dataset.ev = "wiki";
  window.history.replaceState(null, "", "/trio/pal-mnk-ber/");
  const site = makeSite();
  site.manifestJson.kitvalue = { path: EVALUATOR, bytes: SCRIPT.length, gzip: SCRIPT.length, sha256: sha256(SCRIPT) };
  site.files.set(MAIN, encode(site.manifestJson));
  site.files.set(EVALUATOR, SCRIPT);
  const net = siteFetch(site, { serve: (url) => (url.endsWith(EVALUATOR) ? script(SCRIPT) : undefined) });
  const engine = fakeEngine();
  const fetchImpl = async (url, init) => {
    const shard = serveShards(new URL(String(url), "https://trioforge.test").pathname);
    return shard === undefined ? net.fetchImpl(url, init) : { ok: true, status: 200, json: async () => JSON.parse(await shard.text()) };
  };
  const reload = vi.fn();
  const app = initTrio({ document, window, fetch: fetchImpl, reload, loadEngine: async (url) => (String(url).endsWith(EVALUATOR) ? evaluator : engine.loadEngine(url)) });
  return { app, engine, reload };
}
const RATES = { F: "1000/1", exact: true, rates: { STA: "5/1", STR: "4/1", WIS: "3/1", INT: "0/1", AC: "2/1", FIRE: "1/1", COLD: "1/1", MAGIC: "1/1", POISON: "1/1", DISEASE: "1/1", HASTE: "1/1", ATK: "1/1", MANA: "1/1" } };

describe("the exchange rates, from an evaluator that answers later", () => {
  it("are a release that changed (409): the line says they could not be worked out, and the page says the data was updated", async () => {
    const t = openRates({ ratesOfKit: async () => Promise.reject(changed()) });
    await t.app.whenIdle();
    $("#prio-rates-show").click();
    await waitFor(() => expect(text("#status")).toContain("Data updated, reload the page to see the new data."));
    expect(text("#prio-rates-text")).toMatch(/could not be worked out/i);
  });

  it("end the call when the visitor closes them: the signal the page gave it fires", async () => {
    const signals = [];
    const ratesOfKit = vi.fn((_view, options) => {
      signals.push(options?.signal);
      return new Promise((_resolve, reject) => options?.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")), { once: true }));
    });
    const t = openRates({ ratesOfKit });
    await t.app.whenIdle();
    $("#prio-rates-show").click();
    await waitFor(() => expect(signals).toHaveLength(1));
    expect(signals[0].aborted).toBe(false);
    $("#prio-rates-show").click(); // (closed: the answer is not wanted)
    await t.app.whenIdle();
    expect(signals[0].aborted).toBe(true);
    expect($("#prio-rates-text").hidden).toBe(true);
  });

  it("end the call that is on its way when they are asked for again (a newer work), and never say that of it as a fault", async () => {
    const signals = [];
    let answer = null;
    const ratesOfKit = vi.fn((_view, options) => {
      signals.push(options?.signal);
      return new Promise((resolve, reject) => {
        options?.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")), { once: true });
        answer = () => resolve(RATES);
      });
    });
    const t = openRates({ ratesOfKit });
    await t.app.whenIdle();
    $("#prio-rates-show").click();
    await waitFor(() => expect(signals).toHaveLength(1));
    choose('input[name="role"][value="melee"]'); // (the page draws another kit: the rates follow it, and the first answer is not wanted)
    await waitFor(() => expect(signals.length).toBeGreaterThanOrEqual(2));
    expect(signals[0].aborted).toBe(true);
    expect(text("#prio-rates-text")).not.toMatch(/could not be worked out/i);
    answer?.();
  });
});

// ---- the consent every call waits for -----------------------------------------------------------------------------------------------------------------------------

/** What the remote evaluator says of the visitor's yes (kitvalue.js: `consent`): has the visitor agreed, the button that says yes, and the words. */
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
const buttons = (selector) => $$(`${selector} button`).map((button) => button.textContent);
const RATE_FIGURES = { STA: 5, STR: 4, WIS: 3, INT: 0, AC: 2, DEX: 1, HASTE: 1, MANA: 1, END: 1, resist: 1 };
const OWN_SENTENCE = "To work this out, the items and counts you enter are sent to TrioForge's server. They are not stored.";
const KIT_SENTENCE = "To work this out, the items of this kit are sent to TrioForge's server. They are not stored.";

describe("nothing leaves the page before the visitor has agreed: a shared kit", () => {
  it("shows its items as it does, and where the value goes the consent line for the kit of a link with its button; the evaluator is asked nothing until the button is pressed", async () => {
    const consent = consentOf();
    const valueOfKit = vi.fn(async () => VALUE);
    const { app } = openShared({ valueOfKit, consent });
    await waitFor(() => expect(text("#shared-kit-state")).toContain(KIT_SENTENCE));
    await app.whenIdle();
    expect($$("#shared-kit-table tbody tr")).toHaveLength(22); // (the kit is shown: the consent is asked for the value only)
    expect($("#shared-kit-table").hidden).toBe(false);
    expect(text("#shared-kit-state .status-text")).toBe(KIT_SENTENCE);
    expect(buttons("#shared-kit-state")).toEqual(["Work it out on the server"]);
    expect($("#shared-kit-value").hidden).toBe(true);
    expect(valueOfKit).not.toHaveBeenCalled();
    $("#shared-kit-state button").click();
    expect(consent.grant).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(text("#shared-kit-value")).toContain("Kit value 1,000"));
    expect(valueOfKit).toHaveBeenCalledTimes(1);
    expect(text("#shared-kit-state")).toBe("");
    // the next change of the view asks nothing again
    choose('input[name="role"][value="melee"]');
    await app.whenIdle();
    await waitFor(() => expect(valueOfKit).toHaveBeenCalledTimes(2));
    expect(text("#shared-kit-state")).toBe("");
  });

  it("asks nothing of a visitor who has agreed already (the next visit in the session): the value comes at once, with no line and no button", async () => {
    const valueOfKit = vi.fn(async () => VALUE);
    const { app } = openShared({ valueOfKit, consent: consentOf(true) });
    await waitFor(() => expect(text("#shared-kit-value")).toContain("Kit value 1,000"));
    await app.whenIdle();
    expect(buttons("#shared-kit-state")).toEqual([]);
    expect(text("#shared-kit-state")).toBe("");
    expect(valueOfKit).toHaveBeenCalledTimes(1);
  });

  it("is a page with the browser's evaluator, which has no consent: no line, as it was", async () => {
    const { app } = openShared({ valueOfKit: async () => VALUE });
    await waitFor(() => expect(text("#shared-kit-value")).toContain("Kit value 1,000"));
    await app.whenIdle();
    expect(buttons("#shared-kit-state")).toEqual([]);
  });
});

describe("nothing leaves the page before the visitor has agreed: the exchange rates", () => {
  it("say, where the rates go, the consent line for the visitor's own gear and settings with its button, and ask the evaluator nothing until it is pressed", async () => {
    const consent = consentOf();
    const ratesOfKit = vi.fn(async () => ({ F: "1000/1", exact: true, rates: RATE_FIGURES }));
    const t = openRates({ ratesOfKit, consent });
    await t.app.whenIdle();
    $("#prio-rates-show").click();
    await waitFor(() => expect(text("#prio-rates-text")).toContain(OWN_SENTENCE));
    await t.app.whenIdle();
    expect(buttons("#prio-rates-text")).toEqual(["Work it out on the server"]);
    expect(ratesOfKit).not.toHaveBeenCalled();
    expect($("#prio-rates-show").getAttribute("aria-expanded")).toBe("true");
    $("#prio-rates-text button").click();
    expect(consent.grant).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(text("#prio-rates-text")).toContain("A point more on this kit is worth about"));
    expect(ratesOfKit).toHaveBeenCalledTimes(1);
    expect(buttons("#prio-rates-text")).toEqual([]);
    // closed and opened again: no question
    $("#prio-rates-show").click();
    $("#prio-rates-show").click();
    await waitFor(() => expect(ratesOfKit).toHaveBeenCalledTimes(2));
    expect(buttons("#prio-rates-text")).toEqual([]);
  });

  it("are worked out at once for a visitor who has agreed already", async () => {
    const ratesOfKit = vi.fn(async () => ({ F: "1000/1", exact: true, rates: RATE_FIGURES }));
    const t = openRates({ ratesOfKit, consent: consentOf(true) });
    await t.app.whenIdle();
    $("#prio-rates-show").click();
    await waitFor(() => expect(text("#prio-rates-text")).toContain("A point more on this kit is worth about"));
    expect(buttons("#prio-rates-text")).toEqual([]);
  });
});

// ---- a gate that cannot be read: a remote build never falls through to a call ----------------------------------------------------------------------------------------

/** The same pages with the marker that a remote build puts on the main element (`data-engine="remote"`), which is what tells the page that the evaluator it was given ought to have a consent gate. */
const markRemote = () => {
  document.getElementById("main").dataset.engine = "remote";
};
function openSharedRemote(evaluator) {
  mountPage();
  markRemote();
  const made = makeSite();
  made.manifestJson.kitvalue = { path: EVALUATOR, bytes: SCRIPT.length, gzip: 20, sha256: sha256(SCRIPT) };
  made.files.set(MAIN, encode(made.manifestJson));
  const net = siteFetch(made, { serve: (url) => (new URL(url, "https://trioforge.test").pathname === EVALUATOR ? script(SCRIPT) : serveShards(new URL(url, "https://trioforge.test").pathname)) });
  const app = initTrio({ document, window, fetch: net.fetchImpl, reload: vi.fn(), loadEngine: async () => ({ loadKitBundle, ...evaluator }), kit: { payload: payload(), source: "fragment", cleared: true } });
  return { app };
}
function openRatesRemote(evaluator) {
  mountPage("");
  markRemote();
  document.getElementById("main").dataset.ev = "wiki";
  window.history.replaceState(null, "", "/trio/pal-mnk-ber/");
  const site = makeSite();
  site.manifestJson.kitvalue = { path: EVALUATOR, bytes: SCRIPT.length, gzip: SCRIPT.length, sha256: sha256(SCRIPT) };
  site.files.set(MAIN, encode(site.manifestJson));
  site.files.set(EVALUATOR, SCRIPT);
  const net = siteFetch(site, { serve: (url) => (url.endsWith(EVALUATOR) ? script(SCRIPT) : undefined) });
  const engine = fakeEngine();
  const fetchImpl = async (url, init) => {
    const shard = serveShards(new URL(String(url), "https://trioforge.test").pathname);
    return shard === undefined ? net.fetchImpl(url, init) : { ok: true, status: 200, json: async () => JSON.parse(await shard.text()) };
  };
  const app = initTrio({ document, window, fetch: fetchImpl, reload: vi.fn(), loadEngine: async (url) => (String(url).endsWith(EVALUATOR) ? evaluator : engine.loadEngine(url)) });
  return { app };
}

/** What a gate that cannot be read can be: none at all, not an object, no `granted`, one that throws, one that says something that is not a yes, and one with no words or no button to say yes with. */
const BROKEN = [
  ["none at all", undefined],
  ["null", null],
  ["a string", "granted"],
  ["an empty object", {}],
  ["a granted that is no function", { granted: true, grant() {}, words: CONSENT_WORDS }],
  ["a granted that throws", { granted: () => { throw new Error("the gate is broken"); }, grant() {}, words: CONSENT_WORDS }],
  ["a granted that says nothing", { granted: () => undefined, grant() {}, words: CONSENT_WORDS }],
  ["no words", { granted: () => false, grant() {} }],
  ["words that are not text", { granted: () => false, grant() {}, words: { own: 5, kit: null, button: {} } }],
  ["no grant", { granted: () => false, words: CONSENT_WORDS }],
];

describe("a remote build whose gate cannot be read sends nothing and says the consent line", () => {
  it.each(BROKEN)("for the value of a shared kit, with %s: the evaluator is asked nothing, the sentence is where the value goes, and there is no button that cannot work", async (_name, consent) => {
    const valueOfKit = vi.fn(async () => VALUE);
    const { app } = openSharedRemote({ valueOfKit, ...(consent === undefined ? {} : { consent }) });
    await waitFor(() => expect(text("#shared-kit-state")).toContain(KIT_SENTENCE));
    await app.whenIdle();
    expect(valueOfKit).not.toHaveBeenCalled();
    expect($("#shared-kit-value").hidden).toBe(true);
    expect(text("#shared-kit-state .status-text")).toBe(KIT_SENTENCE);
    expect(buttons("#shared-kit-state").length).toBeLessThanOrEqual(1);
  });

  it.each(BROKEN)("for the rates, with %s: the evaluator is asked nothing and the line says what is sent", async (_name, consent) => {
    const ratesOfKit = vi.fn(async () => ({ F: "1000/1", exact: true, rates: RATE_FIGURES }));
    const t = openRatesRemote({ ratesOfKit, ...(consent === undefined ? {} : { consent }) });
    await t.app.whenIdle();
    $("#prio-rates-show").click();
    await waitFor(() => expect(text("#prio-rates-text")).toContain(OWN_SENTENCE));
    await t.app.whenIdle();
    expect(ratesOfKit).not.toHaveBeenCalled();
    expect(buttons("#prio-rates-text").length).toBeLessThanOrEqual(1);
  });

  it("is still the consent line, with the button that works, when the gate has what it needs and the visitor has not agreed; and the call goes when the gate says yes", async () => {
    const consent = consentOf();
    const valueOfKit = vi.fn(async () => VALUE);
    const { app } = openSharedRemote({ valueOfKit, consent });
    await waitFor(() => expect(buttons("#shared-kit-state")).toEqual(["Work it out on the server"]));
    $("#shared-kit-state button").click();
    await waitFor(() => expect(text("#shared-kit-value")).toContain("Kit value 1,000"));
    await app.whenIdle();
    expect(valueOfKit).toHaveBeenCalledTimes(1);
    const again = vi.fn(async () => VALUE);
    document.body.replaceChildren();
    const { app: next } = openSharedRemote({ valueOfKit: again, consent: consentOf(true) });
    await waitFor(() => expect(text("#shared-kit-value")).toContain("Kit value 1,000"));
    await next.whenIdle();
    expect(again).toHaveBeenCalledTimes(1);
  });

  it("is no change for a page that is not a remote build's: the browser's evaluator has no gate, and the call goes as it did", async () => {
    const valueOfKit = vi.fn(async () => VALUE);
    openShared({ valueOfKit });
    await waitFor(() => expect(text("#shared-kit-value")).toContain("Kit value 1,000"));
    expect(valueOfKit).toHaveBeenCalledTimes(1);
  });

  it("says in the words of the evaluator's own consent line what the page says when it cannot read the gate (a test holds the two apart from drifting)", async () => {
    const { FALLBACK } = await import("../pipeline/trioforge/site/static/ui/gate.js");
    expect(FALLBACK.own).toBe(CONSENT_WORDS.own);
    expect(FALLBACK.kit).toBe(CONSENT_WORDS.kit);
  });
});
