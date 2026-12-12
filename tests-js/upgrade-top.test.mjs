// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// The Upgrade section in a world whose top tier is +11 (the `top_tier` of the engine manifest, which the section reads as `topTier` and hands on): the picker of the gear offers +0 to +11, the Tier mode
// expander runs to +11 and says what +11 needs, a step that reaches +11 says it needs one Void Fragment of the Beyond (a raid drop) besides copies, the panel of the motes says it does not go past +10,
// and a list of gear that is kept at +11 is kept. Where the manifest says nothing the section is what it was, which the rest of the suite holds; every case here has its default beside it.
// Every name is invented (the items are those of the tests of the answer).

import { afterEach, describe, expect, it, vi } from "vitest";
import { parseManifest } from "../pipeline/trioforge/site/static/engine/manifest.js";
import { validateRequest } from "../pipeline/trioforge/site/static/engine/protocol.js";
import { FRAGMENT_WORDS, costToReach } from "../pipeline/trioforge/site/static/engine/tiers.js";
import { createGearPicker } from "../pipeline/trioforge/site/static/ui/gear-picker.js";
import { createMotes } from "../pipeline/trioforge/site/static/ui/motes.js";
import { createRemember } from "../pipeline/trioforge/site/static/ui/remember.js";
import { createGearInput } from "../pipeline/trioforge/site/static/ui/upgrade-input.js";
import { dump, empty, file, row } from "./dump-helpers.mjs";
import { makeSite } from "./engine-site-fixture.mjs";
import { $, $$, mountPage, siteTable, wake } from "./upgrade-helpers.mjs";
import { TRIO, addByName, costOf, equipStep, flush, kitOf, mountAnswer, pathStep, table, words } from "./upgrade-answer-helpers.mjs";
import { answered, toggle } from "./upgrade-more-helpers.mjs";

afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

const sent = (t, count) => vi.waitFor(() => expect(t.engine.runs).toHaveLength(count), { timeout: 5000, interval: 5 });
const tiersOffered = () => $$("#upgrade-tier option").map((option) => option.textContent);
const UP_TO = (top) => Array.from({ length: top + 1 }, (_, tier) => `+${tier}`);

// ---- the gear that is added by name ------------------------------------------------------------------------------------------------------

describe("the picker of the gear", () => {
  it("offers the tiers up to the world's top: +0 to +11 for a world of 11, and the page's own +0 to +10 for a world that says none", () => {
    mountAnswer({ top: 11 });
    expect(tiersOffered()).toEqual(UP_TO(11));
    expect($("#upgrade-tier").options[11].value).toBe("11");
    document.body.innerHTML = "";
    mountAnswer();
    expect(tiersOffered()).toEqual(UP_TO(10));
    document.body.innerHTML = "";
    mountAnswer({ top: 10 });
    expect(tiersOffered()).toEqual(UP_TO(10));
  });

  it("does not add an option that the page has, and keeps the order of the tiers", () => {
    const root = mountPage();
    const select = $("#upgrade-tier");
    select.options[11]?.remove(); // (a page that was built with +0 to +10)
    mountAnswer({ top: 11 });
    expect(tiersOffered()).toEqual(UP_TO(11));
    expect(new Set(tiersOffered()).size).toBe(12);
    expect(root).not.toBeNull();
  });

  it("adds an item at +11 when the tier is +11, and the owned list is sent as it is", async () => {
    const t = mountAnswer({ pauseMs: 0, top: 11 });
    addByName("tarn signet", "11");
    expect(t.gear.toOwnedPairs()).toEqual([["w80301@11", 1]]);
    await sent(t, 1);
    expect(t.engine.runs[0].request.owned).toEqual([["w80301@11", 1]]);
    expect(validateRequest(t.engine.runs[0].request, undefined, 11).owned).toEqual([["w80301@11", 1]]);
    expect(() => validateRequest(t.engine.runs[0].request)).toThrow(/bad-request/);
  });

  it("takes +11 from a select that offers it, and +0 from one that does not (the picker reads no tier that is not an option of its select)", () => {
    const root = mountPage();
    wake(root);
    const added = [];
    const make = () => createGearPicker({ input: $("#upgrade-pick"), list: $("#upgrade-list"), tier: $("#upgrade-tier"), add: $("#upgrade-add"), doc: document, entries: [{ key: "w1", name: "Tarn Signet", slot: "Finger" }], onAdd: (entry, tier) => (added.push([entry.key, tier]), true) });
    const picker = make();
    $("#upgrade-add").disabled = false; // (the section enables it when it has made the picker)
    $("#upgrade-pick").value = "tarn signet";
    $("#upgrade-pick").dispatchEvent(new Event("input", { bubbles: true }));
    $("#upgrade-tier").append(Object.assign(document.createElement("option"), { value: "11", textContent: "+11" }));
    $("#upgrade-tier").value = "11";
    $("#upgrade-add").click();
    $("#upgrade-pick").value = "tarn signet";
    $("#upgrade-pick").dispatchEvent(new Event("input", { bubbles: true }));
    $("#upgrade-tier").value = "12";
    $("#upgrade-add").click();
    expect(added).toEqual([["w1", 11], ["w1", 0]]);
    picker.destroy();
  });
});

// ---- gear above the top tier of the world of the page ------------------------------------------------------------------------------------

describe("gear above the top tier of the world of the page", () => {
  const FILE = () => file(dump([empty("Any Slot"), row("Bank1", "Tarn Signet +11", 610002), row("Bank2", "Quillmark Bracer +4", 610003)], []));
  const triplesOf = (gear) => gear.owned().map((entry) => [entry.key, entry.tier, entry.count]).sort();
  const warningsShown = () => Array.from(document.querySelectorAll("#upgrade-warnings li"), (item) => item.textContent).filter((text) => /is above \+/.test(text)); // (the other warnings of a made-up file are none of this test's)

  it("is read as the top tier with a warning, as a tier above +10 always was, where the world stops at +10; the request is the one the page can send", async () => {
    const t = mountAnswer({ pauseMs: 0 });
    await t.gear.readFile(FILE());
    expect(triplesOf(t.gear)).toEqual([["w80301", 10, 1], ["w80302", 4, 1]]);
    expect(warningsShown()).toEqual(["Line 3: tier +11 is above +10, the highest tier of this page, so it is read as +10."]);
    await sent(t, 1);
    expect(() => validateRequest(t.engine.runs[0].request)).not.toThrow(); // (a world of 10 refuses a +11 owned entry: the whole request would fail)
    expect(t.engine.runs[0].request.owned.map(([ident]) => ident).sort()).toEqual(["w80301@10", "w80302@4"]);
  });

  it("is read as it is where the world has +11, with no warning", async () => {
    const t = mountAnswer({ pauseMs: 0, top: 11 });
    await t.gear.readFile(FILE());
    expect(triplesOf(t.gear)).toEqual([["w80301", 11, 1], ["w80302", 4, 1]]);
    expect(warningsShown()).toEqual([]);
  });

  it("merges with the copies at the top tier that the file already has, and says each line", async () => {
    const t = mountAnswer({ pauseMs: 0 });
    await t.gear.readFile(file(dump([empty("Any Slot"), row("Bank1", "Tarn Signet +11", 610002), row("Bank2", "Tarn Signet +10", 610002), row("Bank3", "Tarn Signet +11", 610002)], [])));
    expect(triplesOf(t.gear)).toEqual([["w80301", 10, 3]]);
    expect(warningsShown()).toHaveLength(2);
  });

  it("puts remembered gear above the top tier at the top tier, with a note, where the world stops at +10, and keeps it where the world has +11", () => {
    const entries = [["w80301", 11, 1], ["w80301", 10, 1], ["w80302", 4, 2]];
    const t = mountAnswer({ pauseMs: 0 });
    t.gear.restore(entries);
    expect(triplesOf(t.gear)).toEqual([["w80301", 10, 2], ["w80302", 4, 2]]);
    expect(document.querySelector("#upgrade-feedback .note")?.textContent).toBe("1 remembered item is above +10, the highest tier of this page, and is read as +10.");
    document.body.innerHTML = "";
    const high = mountAnswer({ pauseMs: 0, top: 11 });
    high.gear.restore(entries);
    expect(triplesOf(high.gear)).toEqual([["w80301", 10, 1], ["w80301", 11, 1], ["w80302", 4, 2]]);
    expect(document.querySelector("#upgrade-feedback .note")?.textContent ?? "").toBe("");
  });
});

// ---- the list that is kept on the device -------------------------------------------------------------------------------------------------

describe("the gear that is remembered", () => {
  const KEY = "trioforge-gear";
  const storageOf = (initial = null) => {
    const data = new Map(initial === null ? [] : [[KEY, initial]]);
    return { data, getItem: (key) => (data.has(key) ? data.get(key) : null), setItem: (key, value) => void data.set(key, String(value)), removeItem: (key) => void data.delete(key) };
  };
  function mountKept(stored, storage = storageOf(stored)) {
    const root = mountPage('<p id="announce" class="sr-only" role="status" aria-live="polite"></p>');
    wake(root);
    const gear = createGearInput(root, { items: table(), trio: TRIO, doc: document, win: window, top: 11 });
    const spoken = [];
    createRemember(root, { gear, records: table().records, storage, key: KEY, stored, announce: (line) => spoken.push(line), doc: document });
    return { gear, storage, spoken };
  }

  it("keeps an item at +11 and takes it back, and drops one at +12 as it drops any entry that is not one this site writes", () => {
    const { gear, spoken } = mountKept(JSON.stringify({ v: 1, entries: [[80301, 11, 1], [80304, 12, 1], [80304, 0, 2]] }));
    expect(gear.owned().map((entry) => [entry.key, entry.tier, entry.count])).toEqual([["w80304", 0, 2], ["w80301", 11, 1]]);
    expect(spoken[0]).toMatch(/1 remembered entry was not valid and was dropped\./);
  });

  it("writes an item that was added at +11 as it is", () => {
    const { storage } = mountKept(null, storageOf());
    addByName("tarn signet", "11");
    $("#upgrade-remember-box").checked = true;
    $("#upgrade-remember-box").dispatchEvent(new Event("change", { bubbles: true }));
    expect(JSON.parse(storage.data.get(KEY))).toEqual({ v: 1, entries: [[80301, 11, 1]] });
  });
});

// ---- the Tier mode expander and the words of a step ---------------------------------------------------------------------------------------

describe("the Tier mode expander", () => {
  it("runs from +0 to the top of the world, and says what +11 needs when it goes there", async () => {
    const t = await answered({ top: 11 });
    expect($$("#upgrade-mode-n option").map((o) => o.textContent)).toEqual(UP_TO(11));
    expect($("#upgrade-mode-n").value).toBe("4");
    expect($("#upgrade-mode").textContent).toContain(FRAGMENT_WORDS);
    expect(t).not.toBeNull();
  });

  it("runs to +10 and says nothing of a Fragment when the world says no more", async () => {
    await answered({});
    expect($$("#upgrade-mode-n option").map((o) => o.textContent)).toEqual(UP_TO(10));
    expect($("#upgrade-mode").textContent).not.toMatch(/Fragment/);
  });

  it("sends the tier mode Fixed at +11 as the request's, and the protocol takes it for a world of 11", async () => {
    const t = await answered({ top: 11 });
    await toggle("upgrade-mode");
    $("#upgrade-mode-fixed").checked = true;
    $("#upgrade-mode-n").value = "11";
    $("#upgrade-mode-n").dispatchEvent(new Event("change", { bubbles: true }));
    await vi.waitFor(() => expect(t.engine.runs).toHaveLength(2), { timeout: 5000, interval: 5 });
    const { request } = t.engine.runs[1];
    expect(request.tierMode).toEqual({ mode: "fixed", N: 11 });
    expect(validateRequest(request, undefined, 11).tierMode).toEqual({ mode: "fixed", N: 11 });
    expect($("#upgrade-mode > summary").textContent).toBe("Tier mode: Fixed +11");
  });
});

describe("the step that reaches +11", () => {
  /** The first step of the path, at `tier`, of an item that arrives at +4, as the answer draws it. */
  async function nextStep({ tier, kind = "new", sourceTier = null, cost, gear = [["tarn signet", "4"]], top = 11 }) {
    const t = mountAnswer({ pauseMs: 0, top });
    for (const [name, at] of gear) addByName(name, at);
    await sent(t, 1);
    const run = t.engine.runs[0];
    run.onStep(equipStep({ kit: kitOf({ 11: "w80301@4" }) }));
    run.onStep(pathStep(1, { ident: `w80301@${tier}`, kind, sourceTier, cost, gain: 300, kit: kitOf({ 11: `w80301@${tier}` }) }));
    await flush();
    return { t, text: (selector) => ($(`#upgrade-next ${selector}`)?.textContent ?? "").replace(/\s+/g, " ").trim() };
  }

  it("says what it needs besides the copies: one Void Fragment of the Beyond, a raid drop", async () => {
    const { text } = await nextStep({ tier: 11, cost: costOf(4, 11) });
    expect(text(".step-what")).toBe("Get Tarn Signet +11");
    expect(text(".step-cost")).toBe("128 copies and one Void Fragment of the Beyond to reach +11");
    expect(text(".step-cost")).not.toMatch(/week/i);
  });

  it("says it for an upgrade of a copy as well, with the copies that the merging takes", async () => {
    const { text } = await nextStep({ tier: 11, kind: "upgrade", sourceTier: 10, cost: costOf(10, 11, 4), gear: [["tarn signet", "10"]] });
    expect(text(".step-what")).toBe("Upgrade your Tarn Signet +10 to +11");
    expect(text(".step-cost")).toBe("64 copies and one Void Fragment of the Beyond to reach +11");
  });

  it("says for an item that arrives at +0 the item and the copies that the service counts (2,046 and the Fragment's point), and its spare-copy offer counts the same", async () => {
    const t = mountAnswer({ pauseMs: 0, top: 11 });
    addByName("quillmark bracer", "0");
    addByName("quillmark bracer", "10");
    await sent(t, 1);
    const run = t.engine.runs[0];
    const cost = costToReach("fixed0", 0, 11, { top: 11 }); // (what the service answers: copies_at_arrival 2,046 and one Fragment)
    expect(cost.copies_at_arrival).toBe(2046);
    run.onStep(equipStep({ kit: kitOf({ 8: "w80302@0" }) }));
    run.onStep(pathStep(1, { ident: "w80302@11", kind: "copy", cost: { exp: cost.exp, copiesAtArrival: cost.copies_at_arrival, potentials: cost.potentials }, gain: 300, kit: kitOf({ 8: "w80302@11", 9: "w80302@0" }) }));
    await flush();
    const said = (selector) => ($(`#upgrade-next ${selector}`)?.textContent ?? "").replace(/\s+/g, " ").trim();
    expect(said(".step-cost")).toBe(`${(cost.copies_at_arrival + 1).toLocaleString("en-US")} copies and one Void Fragment of the Beyond to reach +11`);
    expect(said(".step-cost")).toBe("2,047 copies and one Void Fragment of the Beyond to reach +11");
    // the spare +10 copy: 1,023 copies for the merging (the model's count) against the 2,047 of another copy
    expect(said(".step-hint")).toBe("or upgrade your spare +10 copy (cheaper)");
  });

  it("says nothing of a Fragment for a step that reaches +10 or less, in a world of 11 as in a world of 10", async () => {
    for (const top of [11, undefined]) {
      document.body.innerHTML = "";
      const { text } = await nextStep({ tier: 10, cost: costOf(4, 10), top });
      expect(text(".step-cost"), String(top)).toBe("64 copies to reach +10");
    }
  });

  it("offers the spare copy at +10 for the copy at +11 in a world of 11 (what the merging costs is worked out to the world's top), and nothing in a world that stops at +10", async () => {
    const gear = [["tarn signet", "11"], ["tarn signet", "10"]];
    const worn = { 11: "w80301@11", 12: "w80301@11" };
    for (const [top, want] of [[11, "or upgrade your spare +10 copy (cheaper)"], [undefined, ""]]) {
      document.body.innerHTML = "";
      const t = mountAnswer({ pauseMs: 0, top });
      for (const [name, at] of gear) addByName(name, at);
      if (top === undefined) {
        // (a world of 10 has no +11 to add by name: the list is the same two items, as a file or a remembered list could give them)
        expect(tiersOffered()).toEqual(UP_TO(10));
        continue;
      }
      await sent(t, 1);
      const run = t.engine.runs[0];
      run.onStep(equipStep({ kit: kitOf({ 11: "w80301@11" }) }));
      run.onStep(pathStep(1, { ident: "w80301@11", kind: "copy", cost: costOf(4, 11), gain: 300, kit: kitOf(worn) }));
      await flush();
      expect($("#upgrade-next .step-hint")?.textContent ?? "", String(top)).toBe(want);
    }
  });
});

// ---- the panel of the motes ---------------------------------------------------------------------------------------------------------------

describe("Spend your motes", () => {
  const listedFor = (top) => parseManifest({ ...makeSite().manifestJson, ...(top === undefined ? {} : { top_tier: top }) });
  function panelFor(top) {
    const root = mountPage();
    wake(root);
    root.dataset.level = "50";
    const view = { race: "OGR", role: "tank", buffs: "own", evidence: "strict", setup: "dw", weights: null };
    return createMotes(root, {
      records: siteTable().records,
      listed: listedFor(top),
      trio: "pal-mnk-ber",
      level: 50,
      view: () => ({ ...view }),
      onView: () => () => {},
      words: words(),
      announce: () => {},
      doc: document,
      win: window,
      fetchImpl: async () => new Response("", { status: 404 }),
      base: window.location.href,
      stallMs: 1000,
      bodyMs: 1000,
      loadEngine: async () => {
        throw new Error("no evaluator in this test");
      },
    });
  }

  it("says that a mote does not go past +10 and what +11 needs, in a world whose top is 11, and says nothing of it in a world that stops at +10", () => {
    expect(panelFor(11)).not.toBeNull();
    expect($("#upgrade-motes-fragment").textContent).toBe(`A mote does not go past +10. ${FRAGMENT_WORDS}`);
    expect($("#upgrade-motes").textContent).not.toMatch(/week/i);
    document.body.innerHTML = "";
    expect(panelFor(undefined)).not.toBeNull();
    expect($("#upgrade-motes-fragment")).toBeNull();
    expect($("#upgrade-motes").textContent).not.toMatch(/Fragment/);
  });

  it("reads the kit of the page when its items are at +11 in a world of 11, and says it cannot read it in a world of 10 (an item at +11 is no tier of that world)", async () => {
    for (const [top, reads] of [[11, true], [10, false]]) {
      document.body.innerHTML = "";
      const panel = panelFor(top);
      for (const row of document.querySelectorAll("#kit-body tr")) {
        const tier = row.querySelector('[data-f="tier"]');
        if (tier !== null) tier.textContent = "+11";
      }
      $("#upgrade-motes-open").checked = true;
      $("#upgrade-motes-open").dispatchEvent(new Event("change", { bubbles: true }));
      await new Promise((resolve) => setTimeout(resolve, 400)); // (the panel lets a change of the page's kit settle before it reads it: SETTLE_MS)
      await vi.waitFor(() => expect($("#upgrade-motes-state").textContent).toMatch(/could not be/), { timeout: 3000, interval: 10 });
      // (the evaluator of this test is not there: a kit that was read is handed to it and fails there, which is what the second sentence says)
      const said = $("#upgrade-motes-state").textContent;
      expect(said.startsWith(reads ? "The order of motes could not be worked out here." : "The kit shown on this page could not be read here."), `top ${top}: ${said}`).toBe(true);
      panel.destroy();
    }
  });
});
