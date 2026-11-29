// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// The note under Your priorities that armor class also counts the evasion that agility gives, as the page code runs it: it is for a build in which agility counts, and not for the build that plays the
// Berserker stance (the Melee damage build of a trio with a Berserker), in which the model gives agility no share in the armor class and the evasion (`stance.berserker`: the radio of such a build is marked
// `data-noagi`, from the stance the bundle carries). The scaffolding is that of tests-js/priorities-page.test.mjs: the contract copy of the page, the fake site of the engine tests and a stand-in for the
// optimizer, which a raised step needs (a step that is chosen is worked out in the visitor's browser).

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it, vi } from "vitest";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";
import { makeSite, sha256, siteFetch } from "./engine-site-fixture.mjs";
import { $, mountPage } from "./upgrade-helpers.mjs";
import { fakeEngine } from "./upgrade-answer-helpers.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const CONTRACT = resolve(ROOT, "fixtures/site/contract");
const shardFile = (name) => JSON.parse(readFileSync(resolve(CONTRACT, `data/${name}.json`), "utf8"));
const MAIN = "/engine-manifest.json";
const EVALUATOR = "/assets/engine/kitvalue-AAAAAAAA.js";
const encode = (value) => new TextEncoder().encode(JSON.stringify(value));
const SCRIPT = new TextEncoder().encode("// the evaluator of the tests: the module the page imports is the engine's own file\n");
const SENTENCE = "Armor class also counts the evasion that agility gives, so an item with negative agility can lose here even at Top.";

afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

/** What the build writes for a trio with a Berserker (the contract page is one: its radio of Melee damage, the build that plays the stance, is marked `data-noagi` already; this says it again for a test that reads so). */
const berserker = (doc) => doc.querySelector("#role-melee").setAttribute("data-noagi", "");

/** The page with its code started, a site that serves the manifests, the bundle, the item table and the evaluator, the page's own views, and the stand-in for the optimizer. */
function open({ search = "", shape = () => {}, hang = false } = {}) {
  mountPage("");
  document.getElementById("main").dataset.ev = "wiki";
  shape(document);
  window.history.replaceState(null, "", `/trio/pal-mnk-ber/${search}`);
  const site = makeSite();
  const engine = fakeEngine();
  site.manifestJson.kitvalue = { path: EVALUATOR, bytes: SCRIPT.length, gzip: SCRIPT.length, sha256: sha256(SCRIPT) };
  site.files.set(MAIN, encode(site.manifestJson));
  site.files.set(EVALUATOR, SCRIPT);
  const net = siteFetch(site, { serve: (url) => (url.endsWith(EVALUATOR) ? new Response(site.files.get(EVALUATOR), { status: 200, headers: { "content-type": "text/javascript" } }) : undefined) });
  engine.consent = "granted";
  const fetchImpl = async (url, init) => {
    const path = new URL(String(url), "https://trioforge.test").pathname;
    const view = /^\/data\/pal-mnk-ber\/(.+)\.json$/.exec(path);
    if (view === null) return net.fetchImpl(url, init);
    if (hang) return new Promise(() => {}); // (the data the address asks for is on its way)
    return { ok: true, status: 200, json: async () => structuredClone(shardFile(view[1])) };
  };
  const loadEngine = async (url) => (String(url).endsWith(EVALUATOR) ? import("../pipeline/trioforge/site/static/engine/kitvalue.js") : engine.loadEngine(url));
  const app = initTrio({ document, window, fetch: fetchImpl, reload: vi.fn(), loadEngine });
  return { app, engine };
}

const change = (element) => element.dispatchEvent(new Event("change", { bubbles: true }));
const pick = (id, value) => {
  $(`#prio-${id}`).value = value;
  change($(`#prio-${id}`));
};
const choose = (selector) => {
  $(selector).checked = true;
  change($(selector));
};
const sent = (t, count) => vi.waitFor(() => expect(t.engine.runs).toHaveLength(count), { timeout: 4000, interval: 10 });
const note = () => $("#prio-ac-agility");
const shown = () => !note().hidden;
const described = () => ($("#prio-ac").getAttribute("aria-describedby") ?? "").split(" ").includes("prio-ac-agility");

describe("the note about armor class and agility on the page", () => {
  it("is shown for a Tank build with armor class raised, and not for the Melee damage build of a trio with a Berserker, at High or at Top", async () => {
    const t = open({ shape: berserker });
    await t.app.whenIdle();
    expect(shown()).toBe(false);
    pick("ac", "h");
    await sent(t, 1);
    expect(shown()).toBe(true);
    expect(note().textContent).toBe(SENTENCE);
    expect(described()).toBe(true);
    choose("#role-melee");
    await sent(t, 2);
    expect($("#prio-ac").value).toBe("h"); // (the step is still chosen: the note, not the choice, is what the build changes)
    expect(shown()).toBe(false);
    expect(described()).toBe(false);
    pick("ac", "t");
    await sent(t, 3);
    expect(shown()).toBe(false);
    choose("#role-tank");
    await sent(t, 4);
    expect($("#prio-ac").value).toBe("t");
    expect(shown()).toBe(true);
    expect(described()).toBe(true);
  });

  it("follows the build an address opens on: a raised armor class in the address shows it for a Tank build and not for the Melee damage build", async () => {
    const tank = open({ shape: berserker, search: "?role=tank&p=nhnnnnnn" });
    await sent(tank, 1);
    expect(shown()).toBe(true);
    document.body.innerHTML = "";
    const melee = open({ shape: berserker, search: "?role=melee&p=nhnnnnnn" });
    await sent(melee, 1);
    expect($("#prio-ac").value).toBe("h");
    expect(shown()).toBe(false);
    document.body.innerHTML = "";
    const top = open({ shape: berserker, search: "?role=melee&p=ntnnnnnn" });
    await sent(top, 1);
    expect(shown()).toBe(false);
  });

  it("is there from the page's start for the view the address asks for, before its data arrives, so that it does not push the kit down when the view does", () => {
    open({ shape: berserker, search: "?role=tank&p=nhnnnnnn", hang: true });
    expect($("#prio-ac").value).toBe("h");
    expect(shown()).toBe(true);
    document.body.innerHTML = "";
    open({ shape: berserker, search: "?role=melee&p=nhnnnnnn", hang: true });
    expect($("#prio-ac").value).toBe("h");
    expect(shown()).toBe(false);
  });

  it("is not shown when armor class is not raised, whatever the build", async () => {
    const t = open({ shape: berserker, search: "?role=tank" });
    await t.app.whenIdle();
    expect(shown()).toBe(false);
    pick("ac", "l");
    await sent(t, 1);
    expect(shown()).toBe(false);
  });

  it("is shown for the Melee damage build too when the page does not mark it (a trio with no Berserker, or a stance in which agility counts)", async () => {
    const t = open({ shape: (doc) => doc.querySelector("#role-melee").removeAttribute("data-noagi") }); // (the contract's trio has a Berserker, so its page marks the build)
    await t.app.whenIdle();
    choose("#role-melee");
    await t.app.whenIdle();
    pick("ac", "h");
    await sent(t, 1);
    expect(shown()).toBe(true);
  });
});
