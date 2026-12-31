// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-shd-ber/"}
//
// The section Pet gear on the trio page (trio.js and static/ui/pets.js), run in jsdom against the baked page of a trio of the fixture that has a pet class (fixtures/site/contract-pets/, made by the build and
// held to it by pipeline/tests/test_site_pets_build.py): a closed details element with a status line and an empty body. Nothing is fetched for it before it is opened; opening it loads the code and the
// trio's file once; it follows the tier the page shows (the switch is the page's: the tier it draws, not the state of the switch); a failure is said in the section; the spoiler filter hides a new weapon in
// it as it does in Wear this. A trio with no class that has a pet has none of it, and asks for nothing.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { initSpoil } from "../pipeline/trioforge/site/static/spoil.js";
import { SPOIL_KEY } from "../pipeline/trioforge/site/static/spoil-flag.js";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const STATIC = resolve(HERE, "../pipeline/trioforge/site/static");
const PETS = resolve(HERE, "../fixtures/site/contract-pets");
const PLAIN = resolve(HERE, "../fixtures/site/contract"); // (the page of the fixture's own trio, which has no class that has a pet, and its shards)
const RULES = /\/\* ---- the spoiler filter ---- \*\/([\s\S]*?)\/\* ---- header and footer ---- \*\//.exec(readFileSync(resolve(STATIC, "site.css"), "utf8"))[1];
const HEADER = `<header class="site-header"><div class="wrap bar"><a class="brand" href="/">TrioForge</a></div><p class="wrap data-strip">Data: 2026-10-14</p></header>`;
const PAGE = readFileSync(resolve(PETS, "trio-main.html"), "utf8");
const PLAIN_PAGE = readFileSync(resolve(PLAIN, "trio-main.html"), "utf8");
const FILE = JSON.parse(readFileSync(resolve(PETS, "data/pets.json"), "utf8"));
const URL = "/data/pal-shd-ber/pets.json";
const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const shard = (name) => JSON.parse(readFileSync(resolve(PLAIN, `data/${name}.json`), "utf8"));
/** Wait for what a test expects to be so, as long as it takes (a loaded machine is slow, and a count of ticks is no condition). */
const until = (check) => vi.waitFor(check, { timeout: 8000, interval: 5 });
const drawn = () => expect($("#pets-body h3")).not.toBeNull();
const textOf = (tier) => readFileSync(resolve(PETS, `text-${tier}.txt`), "utf8");

let spoil = null;
beforeEach(() => {
  window.localStorage.clear();
  document.documentElement.removeAttribute("data-spoil");
  document.documentElement.removeAttribute("data-spoil-ready");
  document.head.innerHTML = `<title>The trio</title><style>${RULES}</style>`;
});
afterEach(() => {
  spoil?.turnOff();
  spoil = null;
  vi.restoreAllMocks();
  document.body.replaceChildren();
});

/** The page's fetch: the trio's file and the shards of the fixture (the page of a copy of its trio reads the shards of the original), and a list of what was asked for. */
function makeFetch(calls, { petsAnswer } = {}) {
  return async (url) => {
    calls.push(String(url));
    if (url === URL) {
      if (petsAnswer) return petsAnswer();
      return { ok: true, status: 200, json: async () => structuredClone(FILE) };
    }
    const name = String(url).replace("/data/pal-shd-ber/", "").replace(".json", "");
    return { ok: true, status: 200, json: async () => structuredClone(shard(name)) };
  };
}

function mount({ html = PAGE, loadPets, search = "", fetchOptions, spoilKeys = null } = {}) {
  document.body.innerHTML = html;
  window.history.replaceState(null, "", `/trio/pal-shd-ber/${search}`);
  const calls = [];
  if (spoilKeys !== null) {
    window.localStorage.setItem(SPOIL_KEY, "1");
    document.body.insertAdjacentHTML("afterbegin", HEADER);
    const release = $("#main").dataset.release;
    window.fetch = vi.fn(async () => ({ ok: true, json: async () => ({ release, keys: spoilKeys }) }));
    spoil = initSpoil({ document, window });
  }
  const app = initTrio({ document, window, fetch: makeFetch(calls, fetchOptions), loadPets, spoil: spoil ?? undefined });
  return { app, calls };
}

/** Open the section the way a visitor does and wait until `done` holds: the section is drawn, unless the test says what it waits for instead. */
const open = async (app, done = drawn) => {
  const box = $("#pets");
  box.open = true;
  box.dispatchEvent(new Event("toggle"));
  await app.whenIdle();
  await until(done);
};
const showing = (tier) => () => expect($("#pets-body h3")?.textContent).toBe(`Weapons every pet can use, at +${tier}`);
const pick = async (app, tier) => {
  const select = $("#sw-tier");
  select.value = String(tier);
  select.dispatchEvent(new Event("change", { bubbles: true }));
  await app.whenIdle();
  await until(showing(tier));
};
const failed = () => expect($("#pets-status").hidden).toBe(false);
const body = () => $("#pets-body").textContent;
const lines = () => $$("#pets-body > *").flatMap((node) => (node.tagName === "UL" ? [...node.children].map((li) => li.textContent) : [node.textContent]));
const wanted = (tier) => textOf(tier).split("\n").filter((line) => line !== "");
const RULES_LINE = "Where these facts come from and how sure each one is: the Pet gear rules.";

describe("the page of a trio that has a pet class", () => {
  it("has a closed section with a heading and a status line, and asks for nothing of it before it is opened", async () => {
    const { app, calls } = mount();
    await app.whenIdle();
    expect($("#pets-h").textContent).toBe("Pet gear");
    expect($("#pets").open).toBe(false);
    expect($("#pets-status").hidden).toBe(true); // (a visitor with scripts is never told that they are needed: that is said by the page to a visitor with none)
    expect($("#pets-status").textContent).toBe("");
    expect($("#pets noscript").textContent).toContain("Pet gear needs scripts to show."); // (a script-less visitor's line: a browser with scripts on keeps it as text it does not show)
    expect(calls).toEqual([]);
    expect($("#pets-body").children.length).toBe(0);
  });

  it("says at once, while the code is on its way, that the pet gear is loading", async () => {
    let arrive;
    const held = new Promise((resolve) => (arrive = resolve));
    const { app } = mount({ loadPets: () => held });
    const box = $("#pets");
    box.open = true;
    box.dispatchEvent(new Event("toggle"));
    expect($("#pets-status").hidden).toBe(false);
    expect($("#pets-status").textContent).toBe("Loading pet gear…");
    arrive(await import("../pipeline/trioforge/site/static/ui/pets.js"));
    await app.whenIdle();
    await until(drawn);
    expect($("#pets-status").hidden).toBe(true);
  });

  it("says that it could not be loaded when the code starts and makes nothing of the section", async () => {
    const { app } = mount({ loadPets: async () => ({ initPets: () => null }) });
    await open(app, failed);
    expect($("#pets-status").textContent).toBe("Couldn't load pet gear. Reload the page to try again.");
    expect($("#pets-body").children.length).toBe(0);
  });

  it("loads the code and the file when the section is opened, once, and draws the tier the page shows", async () => {
    const { app, calls } = mount();
    await open(app);
    expect(calls).toEqual([URL]);
    expect(lines()).toEqual([...wanted(4), RULES_LINE]); // (the fixture's default tier is +4)
    expect($("#pets-status").hidden).toBe(true);
    $("#pets").open = false;
    $("#pets").dispatchEvent(new Event("toggle"));
    await open(app); // (closed and opened again: nothing is asked for again)
    expect(calls).toEqual([URL]);
  });

  it("is loaded at once for a page whose section is open when the code starts", async () => {
    document.body.innerHTML = PAGE.replace('<details class="expander" id="pets"', '<details class="expander" id="pets" open');
    const calls = [];
    const app = initTrio({ document, window, fetch: makeFetch(calls) });
    await app.whenIdle();
    await until(showing(4));
    expect(calls).toEqual([URL]);
  });

  it("follows the tier of the switch: the section is drawn again with the weapons of that tier", async () => {
    const { app } = mount();
    await open(app);
    expect($("#pets-body h3").textContent).toBe("Weapons every pet can use, at +4");
    await pick(app, 10);
    expect(lines()).toEqual([...wanted(10), RULES_LINE]);
    expect(wanted(10)).not.toEqual(wanted(4)); // (the numbers of the weapons are those of the tier)
    await pick(app, 0);
    expect(lines()).toEqual([...wanted(0), RULES_LINE]);
  });

  it("is drawn for the tier of the address when the page opens on another", async () => {
    const { app } = mount({ search: "?tier=10" });
    await app.whenIdle();
    await until(() => expect($("#sw-tier").value).toBe("10"));
    await open(app, showing(10));
  });

  it("says, in the section, that the code could not be had, and a reload is the way out", async () => {
    const loadPets = vi.fn(() => Promise.reject(new TypeError("Failed to fetch dynamically imported module")));
    const { app, calls } = mount({ loadPets });
    await open(app, failed);
    expect($("#pets-status").textContent).toBe("Couldn't load pet gear. Reload the page to try again.");
    expect(calls).toEqual([]);
    // the next opening tries again, silently
    const before = loadPets.mock.calls.length;
    expect(before).toBeGreaterThanOrEqual(1);
    $("#pets").dispatchEvent(new Event("toggle"));
    await app.whenIdle();
    expect(loadPets).toHaveBeenCalledTimes(before + 1);
  });

  it("says that the file could not be had, and tries again on the button", async () => {
    let fail = true;
    const { app } = mount({ fetchOptions: { petsAnswer: () => (fail ? Promise.reject(new TypeError("Failed to fetch")) : { ok: true, status: 200, json: async () => structuredClone(FILE) }) } });
    await open(app, failed);
    expect($("#pets-status").textContent).toContain("Couldn't load pet gear.");
    fail = false;
    $("#pets-status button").click();
    await app.whenIdle();
    await until(() => expect(body()).toContain("Pet inventory:"));
  });

  it("says the data was updated when the file is of another release", async () => {
    const other = { ...structuredClone(FILE), release: "data-2000-01-01" };
    const { app } = mount({ fetchOptions: { petsAnswer: () => ({ ok: true, status: 200, json: async () => other }) } });
    await open(app, failed);
    expect($("#pets-status").textContent).toContain("Data updated, reload the page to see this section.");
    expect($("#status").textContent).toContain("Data updated"); // (the page's own line says it too)
  });
});

describe("the spoiler filter", () => {
  const newKey = () => FILE.weapons["4"][0][1];

  it("hides a new weapon in the section behind a placeholder with a Show button, as it hides one in Wear this, and shows it when asked", async () => {
    const { app } = mount({ spoilKeys: [newKey()] });
    await until(() => expect(document.documentElement.hasAttribute("data-spoil-ready")).toBe(true));
    await open(app, () => expect($("#pets-body .spoil-hold")).not.toBeNull());
    const mark = $$("#pets-body [data-item]").find((node) => node.getAttribute("data-item") === newKey());
    expect(mark.getAttribute("data-new")).toBe(newKey());
    expect(window.getComputedStyle(mark).display).toBe("none");
    const hold = $("#pets-body .spoil-hold");
    expect(hold.querySelector(".spoil-words").textContent).toBe("New item (hidden)");
    expect(hold.querySelector("button").getAttribute("aria-label")).toBe("Show the new item in Weapons every pet can use, at +4");
    // the other weapons stay
    const others = $$("#pets-body li[data-item]").filter((node) => node.getAttribute("data-item") !== newKey());
    expect(others.length).toBeGreaterThan(1);
    expect(others.every((node) => window.getComputedStyle(node).display !== "none")).toBe(true);
    hold.querySelector("button").click();
    await until(() => expect($("#pets-body .spoil-hold")).toBeNull());
    expect(window.getComputedStyle(mark).display).not.toBe("none");
  });

  it("hides it in the tier the visitor changes to, and draws nothing about a new item that is not hidden when the filter is off", async () => {
    const { app } = mount({ spoilKeys: [newKey()] });
    await until(() => expect(document.documentElement.hasAttribute("data-spoil-ready")).toBe(true));
    await open(app, () => expect($("#pets-body .spoil-hold")).not.toBeNull());
    await pick(app, 10);
    await until(() => expect($("#pets-body .spoil-hold")).not.toBeNull()); // (drawn again for the tier, and sorted by the filter)
    const mark = $$("#pets-body [data-item]").find((node) => node.getAttribute("data-item") === newKey());
    expect(window.getComputedStyle(mark).display).toBe("none");
    spoil.turnOff();
    await until(() => expect($("#pets-body .spoil-hold")).toBeNull());
    expect(window.getComputedStyle(mark).display).not.toBe("none");
  });
});

describe("the page of a trio with no class that has a pet", () => {
  it("has no section, and the code asks for nothing and says nothing", async () => {
    const loadPets = vi.fn();
    document.body.innerHTML = PLAIN_PAGE;
    window.history.replaceState(null, "", "/trio/pal-mnk-ber/");
    const calls = [];
    const app = initTrio({ document, window, fetch: async (url) => (calls.push(String(url)), { ok: true, status: 200, json: async () => ({}) }), loadPets });
    await app.whenIdle();
    expect($("#pets")).toBeNull();
    expect($("#pets-h")).toBeNull();
    expect(document.body.textContent).not.toContain("Pet gear");
    expect(loadPets).not.toHaveBeenCalled();
    expect(calls.filter((url) => url.includes("pets"))).toEqual([]);
  });
});
