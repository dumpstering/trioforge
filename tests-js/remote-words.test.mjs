// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// The sentences of the page that a remote build (the kit service answers what the shards do not) must not say as the default build does. In the default build the work is done by the optimizer in the
// visitor's browser, and the page says so ("re-solved in your browser", "The optimizer ...", "Nothing is sent"). In a remote build the calculation is done on TrioForge's server, so the same lines say
// "the calculation" for "the optimizer", and "on TrioForge's server" for "in your browser". The page code knows the build by the mark the build writes on the main element of a trio page
// (`data-engine="remote"`); a page with no mark says what it said. Every sentence that was changed is listed here, old and new; the exalt placement, which is done in the browser in both builds, is not.

import { readFileSync, readdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it, vi } from "vitest";
import { LIMITS } from "../pipeline/trioforge/site/static/engine/protocol.js";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";
import { createGearInput } from "../pipeline/trioforge/site/static/ui/upgrade-input.js";
import { createMotes } from "../pipeline/trioforge/site/static/ui/motes.js";
import { createRemember } from "../pipeline/trioforge/site/static/ui/remember.js";
import { createSharedKit } from "../pipeline/trioforge/site/static/ui/shared-kit.js";
import { dump, empty, keyRow } from "./dump-helpers.mjs";
import { BUNDLE_BYTES, makeSite, siteFetch } from "./engine-site-fixture.mjs";
import { addByName, fakeEngine, mountAnswer, table as itemsTable, textOf, words } from "./upgrade-answer-helpers.mjs";
import { $, mountPage, siteRecords, tableOf, wake } from "./upgrade-helpers.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = resolve(HERE, "..");
const STATIC = resolve(ROOT, "pipeline/trioforge/site/static");
const CONTRACT = resolve(ROOT, "fixtures/site/contract");
const TRIO = ["PAL", "MNK", "BER"];
const MAIN = "/engine-manifest.json";
const shardFile = (name) => JSON.parse(readFileSync(resolve(CONTRACT, `data/${name}.json`), "utf8"));
const encode = (value) => new TextEncoder().encode(JSON.stringify(value));
const BUNDLE = JSON.parse(BUNDLE_BYTES.toString("utf8"));
void BUNDLE;

/** The page is a remote build's: the build writes this mark on the main element of every trio page. */
const markRemote = () => document.getElementById("main").setAttribute("data-engine", "remote");

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
  document.body.innerHTML = "";
});

const failure = (code, message) => Object.assign(new Error(message), { code });
const waitFor = (check) => vi.waitFor(check, { timeout: 5000, interval: 10 });

// ---- the box that remembers the gear ----------------------------------------------------------------------------------------------------------------

describe("the Remember box", () => {
  function help(remote) {
    const root = mountPage('<p id="announce" class="sr-only" role="status" aria-live="polite"></p>');
    wake(root);
    if (remote) markRemote();
    const items = itemsTable();
    const gear = createGearInput(root, { items, trio: TRIO, doc: document, win: window, announce() {} });
    createRemember(root, { gear, records: items.records, storage: null, key: "trioforge-gear", stored: null, announce() {}, doc: document });
    return textOf("#upgrade-remember-help");
  }

  it("says that nothing is sent in the default build, and that the items are sent only when the visitor asks for an answer in a remote one", () => {
    expect(help(false)).toBe("Only the items, their tiers and how many are kept, in this browser. Nothing is sent.");
    document.body.innerHTML = "";
    expect(help(true)).toBe("Only the items, their tiers and how many are kept, in this browser. They are sent only when you ask for an answer.");
  });
});

// ---- the limit of the list ----------------------------------------------------------------------------------------------------------------------------

describe("the note about the entries that were left out", () => {
  async function note(remote) {
    const many = Array.from({ length: LIMITS.maxOwnedEntries + 3 }, (_, i) => ({ ...siteRecords()[0], id: 100000 + i, key: undefined, name: `Testgem ${String(i).padStart(4, "0")}` }));
    const root = mountPage('<p id="announce" class="sr-only" role="status" aria-live="polite"></p>');
    wake(root);
    if (remote) markRemote();
    const gear = createGearInput(root, { items: tableOf(many.map(({ key: _key, ...rest }) => rest)), trio: TRIO, doc: document, win: window, announce() {} });
    const rows = many.map((r, i) => keyRow("Equipment", r.name, 900000 + i));
    await gear.readFile(new File([dump([empty("Any Slot")], rows)], "dump.txt"));
    return textOf("#upgrade-limits");
  }

  it("names the optimizer in the default build and the calculation in a remote one", async () => {
    expect(await note(false)).toBe("The optimizer takes at most 1,000 different items: 3 were left out.");
    document.body.innerHTML = "";
    expect(await note(true)).toBe("The calculation takes at most 1,000 different items: 3 were left out.");
  });
});

// ---- the answer of the Upgrade section ------------------------------------------------------------------------------------------------------------------

describe("the faults of the answer of the Upgrade section", () => {
  async function faulted(remote, error) {
    const t = mountAnswer({ pauseMs: 0 });
    if (remote) markRemote();
    addByName("tarn signet");
    await waitFor(() => expect(t.engine.runs).toHaveLength(1));
    t.engine.runs[0].fail(error);
    await waitFor(() => expect(textOf("#upgrade-fault .status-text")).not.toBe(""));
    return textOf("#upgrade-fault .status-text");
  }

  it("a request that was refused", async () => {
    expect(await faulted(false, failure("bad-request", "the owned set is too long"))).toBe("The optimizer would not take your gear list: the owned set is too long.");
    document.body.innerHTML = "";
    expect(await faulted(true, failure("bad-request", "the owned set is too long"))).toBe("The calculation would not take your gear list: the owned set is too long.");
  });

  it("a reply that was not what the protocol allows", async () => {
    expect(await faulted(false, failure("protocol", "x"))).toBe("Couldn't work out your answer. The optimizer sent something that was not expected, so it was stopped.");
    document.body.innerHTML = "";
    expect(await faulted(true, failure("protocol", "x"))).toBe("Couldn't work out your answer. The calculation gave something that was not expected, so it was stopped.");
  });

  it("the code of the client could not be had", async () => {
    for (const [remote, said] of [[false, "Couldn't load the optimizer. Reload the page to try again."], [true, "Couldn't load the calculation. Reload the page to try again."]]) {
      const engine = fakeEngine();
      engine.loadEngine = async () => {
        throw new TypeError("Failed to fetch dynamically imported module");
      };
      mountAnswer({ pauseMs: 0, engine });
      if (remote) markRemote();
      addByName("tarn signet");
      await waitFor(() => expect(textOf("#upgrade-fault .status-text")).toBe(said));
      document.body.innerHTML = "";
    }
  });
});

// ---- the kit that came in a link ----------------------------------------------------------------------------------------------------------------------

describe("the panel of a shared kit", () => {
  function lead(remote) {
    mountPage("");
    if (remote) markRemote();
    createSharedKit({ doc: document, win: window, announce() {}, words: words(), trio: "pal-mnk-ber", level: 50, payload: "x", valueView: () => ({}), onView() {}, loadEngine: async () => ({}), track() {}, reload() {} });
    return textOf("#shared-kit-lead");
  }

  it("says that this page works out the value in the default build and that TrioForge's server does in a remote one", () => {
    expect(lead(false)).toBe("This is a shared kit. Its link lists the items and the settings of the page it came from, and nothing else; this page works out its value.");
    document.body.innerHTML = "";
    expect(lead(true)).toBe("This is a shared kit. Its link lists the items and the settings of the page it came from, and nothing else; TrioForge's server works out its value.");
  });
});

// ---- the panel Spend your motes ---------------------------------------------------------------------------------------------------------------------------

describe("the panel Spend your motes", () => {
  function said(remote, view) {
    const root = mountPage("");
    wake(root);
    if (remote) markRemote();
    const items = itemsTable();
    createMotes(root, { records: items.records, listed: {}, trio: "pal-mnk-ber", level: 50, view: () => ({ race: "HUM", role: "tank", buffs: "own", evidence: "wiki", setup: "dw", ...view }), onView: () => () => {}, words: words(), announce() {}, doc: document, win: window, fetchImpl: async () => new Response("no"), base: "https://trioforge.test/", stallMs: 100, bodyMs: 100 });
    $("#upgrade-motes-open").click();
    return textOf("#upgrade-motes-state");
  }

  it("calls the kit of weights or buffs the page has no shard for the answer of the optimizer, or the calculation", () => {
    expect(said(false, { weights: { AC: 2 } })).toBe("The kit shown here is the optimizer's answer for these buffs or weights, not a published one. Choose your gear, or the own or group buffs with the role's own weights.");
    document.body.innerHTML = "";
    expect(said(true, { weights: { AC: 2 } })).toBe("The kit shown here is the calculation's answer for these buffs or weights, not a published one. Choose your gear, or the own or group buffs with the role's own weights.");
  });

  it("says the same of a view with reincarnations", () => {
    expect(said(false, { reincarnations: 5 })).toBe("The kit shown here is the optimizer's answer for these settings, not a published one. Choose your gear, or the own or group buffs with the role's own weights and no reincarnations.");
    document.body.innerHTML = "";
    expect(said(true, { reincarnations: 5 })).toBe("The kit shown here is the calculation's answer for these settings, not a published one. Choose your gear, or the own or group buffs with the role's own weights and no reincarnations.");
  });
});

// ---- the sliders, the priorities and the best kit ----------------------------------------------------------------------------------------------------------------

/** The page with its code started, the fake site, and the stand-in for the optimizer's client (as the page tests of the sliders have it). */
function open({ search = "", remote = false, engine = fakeEngine() } = {}) {
  mountPage("");
  document.getElementById("main").dataset.ev = "wiki";
  if (remote) markRemote();
  window.history.replaceState(null, "", `/trio/pal-mnk-ber/${search}`);
  const site = makeSite();
  site.files.set(MAIN, encode(site.manifestJson));
  const net = siteFetch(site);
  engine.consent = "granted";
  const fetchImpl = async (url, init) => {
    const path = new URL(String(url), "https://trioforge.test").pathname;
    const view = /^\/data\/pal-mnk-ber\/(.+)\.json$/.exec(path);
    if (view === null) return net.fetchImpl(url, init);
    return { ok: true, status: 200, json: async () => structuredClone(shardFile(view[1])) };
  };
  const app = initTrio({ document, window, fetch: fetchImpl, reload: vi.fn(), loadEngine: engine.loadEngine });
  return { app, engine };
}
const sent = (t, count) => waitFor(() => expect(t.engine.runs).toHaveLength(count));

describe("the answer for settings no shard answers", () => {
  const NOTICE = "Your priorities: re-solved in your browser; no runner-ups or robustness labels for this kit.";

  it("says that a choice of priorities is re-solved in the browser in the default build and on TrioForge's server in a remote one", async () => {
    for (const [remote, said] of [[false, NOTICE], [true, NOTICE.replace("in your browser", "on TrioForge's server")]]) {
      const t = open({ search: "?p=hnnnnnnn", remote });
      await sent(t, 1);
      expect(textOf("#solve .solve-prio")).toContain(said);
      document.body.innerHTML = "";
    }
  });

  async function faulted(remote, run) {
    const t = open({ search: "?w=h1111", remote });
    await sent(t, 1);
    run(t.engine.runs[0]);
    await waitFor(() => expect(textOf("#solve .solve-text")).toMatch(/Couldn.t work out/));
    const said = textOf("#solve .solve-text");
    document.body.innerHTML = "";
    return said;
  }
  const NO_KIT = { kind: "scenario", mode: "best-kit", status: "time_limit", proven: false, label: "not found in time", F: null, value: null, kit: null, buffs: [], hasteAssumed: 0, elapsedMs: 1 };

  it("a best kit that was not found", async () => {
    expect(await faulted(false, (run) => run.finish(NO_KIT))).toBe("Couldn't work out the kit for these settings. The optimizer found no kit (not found in time).");
    expect(await faulted(true, (run) => run.finish(NO_KIT))).toBe("Couldn't work out the kit for these settings. The calculation found no kit (not found in time).");
  });

  it("a request that was refused, and a reply that was not what the protocol allows", async () => {
    expect(await faulted(false, (run) => run.fail(failure("bad-request", "The weights are not what was expected.")))).toBe("Couldn't work out the kit for these settings. The optimizer would not take them: The weights are not what was expected.");
    expect(await faulted(true, (run) => run.fail(failure("bad-request", "The weights are not what was expected.")))).toBe("Couldn't work out the kit for these settings. The calculation would not take them: The weights are not what was expected.");
    expect(await faulted(false, (run) => run.fail(failure("protocol", "x")))).toBe("Couldn't work out the kit for these settings. The optimizer sent something that was not expected, so it was stopped.");
    expect(await faulted(true, (run) => run.fail(failure("protocol", "x")))).toBe("Couldn't work out the kit for these settings. The calculation gave something that was not expected, so it was stopped.");
  });
});

// ---- no sentence is left behind ---------------------------------------------------------------------------------------------------------------------------------

/** Every string literal of the page code (its own words: not the comments, and not the engine's own modules) that names the optimizer, or says that the work is in the browser or that nothing is sent. */
function sentencesOf(file) {
  const text = readFileSync(resolve(STATIC, file), "utf8");
  const found = [];
  for (const line of text.split("\n")) {
    if (/^\s*(\/\/|\*|\/\*)/.test(line)) continue;
    const code = line.replace(/\s\/\/ .*$/, "");
    for (const match of code.matchAll(/(["'`])((?:\\.|(?!\1).)*)\1/g)) {
      if (/optimizer|in your browser|Nothing is sent|nothing is sent/i.test(match[2])) found.push(match[2]);
    }
  }
  return found;
}

describe("the page code", () => {
  /**
   * The sentences of the page code that name the optimizer or say where the work is done. A remote build says each of them in other words (above), but for the ones whose work really is done in the browser in both
   * builds (the exalt placement) and the default's own words, which the page says only when it asks the optimizer (the words a client supplies: waiting, not run, run).
   */
  const KNOWN = new Map([
    ["trio.js", []],
    ["ui/exalt.js", ["the kit in Equip now, matched in your browser", "the kit shown in Wear this (${where}), matched in your browser"]],
    ["ui/motes.js", ["the optimizer's"]], // (the two sentences are made with it, or with "the calculation's" in a remote build)
    ["ui/remember.js", ["Only the items, their tiers and how many are kept, in this browser. Nothing is sent."]],
    [
      "ui/upgrade-answer.js",
      [
        "The optimizer was not loaded, so there is no answer for your gear yet.",
        "Couldn't load the optimizer. Reload the page to try again.",
        "Couldn't work out your answer. The optimizer sent something that was not expected, so it was stopped.",
        "${remote() ? \"The calculation\" : \"The optimizer\"} would not take your gear list: ${detail.endsWith(\".\") ? detail.slice(0, -1) : detail}.",
        "Load the optimizer",
      ],
    ],
    ["ui/upgrade-input.js", ["The optimizer"]], // (and "The calculation" in a remote build: the note about the entries that were left out)
    [
      "ui/weights.js",
      [
        "The optimizer is waiting for your answer to the question below.",
        "Your priorities: re-solved in your browser; no runner-ups or robustness labels for this kit.",
        "The optimizer was not loaded",
        "Load the optimizer",
        "The optimizer", // (the subject of the sentences below in the default build: "The calculation" in a remote one)
        "${optimizer} found no kit (${result.label ?? \"not found in time\"}).",
        "${COULD_NOT} ${optimizer} would not take them: ${detail.endsWith(\".\") ? detail.slice(0, -1) : detail}.",
        "${COULD_NOT} ${remote ? \"The calculation gave\" : \"The optimizer sent\"} something that was not expected, so it was stopped.",
      ],
    ],
  ]);

  it("names the optimizer or the browser only in the sentences this file knows, each of which a remote build says in other words (or does not say at all)", () => {
    const files = ["trio.js", ...readdirSync(resolve(STATIC, "ui")).filter((name) => name.endsWith(".js")).map((name) => `ui/${name}`), "first.js", "boot.js", "priorities.js", "picker.js", "app.js"];
    const unknown = [];
    for (const file of files) {
      const known = KNOWN.get(file) ?? [];
      for (const sentence of sentencesOf(file)) if (!known.includes(sentence)) unknown.push(`${file}: ${sentence}`);
    }
    expect(unknown).toEqual([]);
  });
});
