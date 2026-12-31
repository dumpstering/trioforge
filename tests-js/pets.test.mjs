// @vitest-environment jsdom
//
// The code of the section Pet gear (static/ui/pets.js) on its own: what it accepts of the file the site writes and what it refuses, what it draws (the words and the order of the text that the build holds
// the page to: fixtures/site/contract-pets/text-<tier>.txt, made by trioforge/site/petgear.py render_text), what it does when the tier the page shows changes, and what it says when the file cannot be had or
// is of another release. The page around it (trio.js: when it is opened, which tier it is told) is tests-js/pets-page.test.mjs.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it, vi } from "vitest";
import { initPets, parsePets } from "../pipeline/trioforge/site/static/ui/pets.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const CONTRACT = resolve(HERE, "../fixtures/site/contract-pets");
const FILE = JSON.parse(readFileSync(resolve(CONTRACT, "data/pets.json"), "utf8"));
const text = (tier) => readFileSync(resolve(CONTRACT, `text-${tier}.txt`), "utf8");
const URL = "/data/pal-shd-ber/pets.json";
const RULES_LINE = "Where these facts come from and how sure each one is: the Pet gear rules.";

const SECTION = `<details id="pets" data-pets="${URL}"><summary>What every pet of this trio can use</summary><noscript><p class="note">Pet gear needs scripts to show.</p></noscript><p id="pets-status" class="note" hidden></p><div id="pets-body"></div></details>`;
const $ = (selector) => document.querySelector(selector);

afterEach(() => {
  document.body.replaceChildren();
  vi.restoreAllMocks();
});

/** What a section shows as lines of text, in order: each paragraph, heading and list item, with an empty line where the text of the build has one (a block of its own). */
function lines() {
  const out = [];
  for (const node of $("#pets-body").children) {
    if (node.tagName === "UL") for (const item of node.children) out.push(item.textContent);
    else out.push(node.textContent);
  }
  return out;
}

/** The text of the build for a tier, as the same list of lines (its empty lines left out: they are the gaps between blocks). */
const expected = (tier) => text(tier).split("\n").filter((line) => line !== "");

function mount({ file = FILE, tier = 4, release = FILE.release, fetchBehaviour } = {}) {
  document.body.innerHTML = SECTION;
  const section = $("#pets");
  section.open = true;
  const state = { tier, watchers: new Set() };
  const calls = [];
  const announced = [];
  const env = {
    doc: document,
    url: URL,
    release,
    fetch: async (url) => {
      calls.push(url);
      if (fetchBehaviour) return fetchBehaviour(url);
      return { ok: true, status: 200, json: async () => structuredClone(file) };
    },
    view: () => ({ tier: state.tier }),
    onView: (callback) => {
      state.watchers.add(callback);
      return () => state.watchers.delete(callback);
    },
    announce: (message) => announced.push(message),
    onUpdated: vi.fn(),
    reload: vi.fn(),
  };
  const pets = initPets(section, env);
  const change = (next) => {
    state.tier = next;
    for (const watcher of [...state.watchers]) watcher();
  };
  return { section: pets, env, calls, announced, change, state };
}

describe("the file", () => {
  it("is the one the build writes for the fixture, and is accepted", () => {
    const read = parsePets(structuredClone(FILE), FILE.release);
    expect(read.tiers).toEqual([0, 4, 10]);
    expect([...read.weapons.get(4).map((row) => row.code)]).toEqual(["m", "o", "t", "em"]);
    expect(read.haste.get(4)).toMatchObject({ percent: 19 });
    expect(read.items.size).toBeGreaterThan(0);
  });

  it("is refused when it is not of this version, not of the page's release, or not what the site writes", () => {
    const bad = (change) => {
      const copy = structuredClone(FILE);
      change(copy);
      return copy;
    };
    expect(() => parsePets(bad((d) => (d.v = 2)), FILE.release)).toThrow(/version/);
    expect(() => parsePets(null)).toThrow();
    expect(() => parsePets([])).toThrow();
    expect(() => parsePets(structuredClone(FILE), "data-2000-01-01")).toThrow(); // (another release: the page says the data was updated)
    expect(() => parsePets(bad((d) => delete d.lines.count), null)).toThrow(/count/);
    expect(() => parsePets(bad((d) => (d.lines.kinds = "x")), null)).toThrow(/kinds/);
    expect(() => parsePets(bad((d) => (d.lines.caveats = "x".repeat(601))), null)).toThrow(/caveats/);
    expect(() => parsePets(bad((d) => (d.weapons["4"][0][0] = "zz")), null)).toThrow(/weapon/);
    expect(() => parsePets(bad((d) => (d.weapons["4"][0][1] = "w1")), null)).toThrow(/weapon/); // (an item the file does not list)
    expect(() => parsePets(bad((d) => (d.weapons["4"][0][4] = "1.5")), null)).toThrow(/weapon/);
    expect(() => parsePets(bad((d) => (d.weapons["4"][0][2] = 0)), null)).toThrow(/weapon/);
    expect(() => parsePets(bad((d) => (d.weapons["4"][0] = d.weapons["4"][0].slice(1))), null)).toThrow(/weapon/);
    expect(() => parsePets(bad((d) => delete d.weapons["4"]), null)).toThrow(/weapons/);
    expect(() => parsePets(bad((d) => (d.haste["4"] = ["w1", 3])), null)).toThrow(/haste/);
    expect(() => parsePets(bad((d) => (d.items["javascript:alert(1)"] = ["x", ""])), null)).toThrow(/item/);
    expect(() => parsePets(bad((d) => (d.items[Object.keys(d.items)[0]] = ["", ""])), null)).toThrow(/item/);
    expect(() => parsePets(bad((d) => (d.tiers = [0, 12])), null)).toThrow(/tiers/);
  });
});

describe("the section", () => {
  it.each([0, 4, 10])("says, at +%i, what the text of the build says, line for line", async (tier) => {
    const { section } = mount({ tier });
    await section.ready();
    expect(lines()).toEqual([...expected(tier), RULES_LINE]);
  });

  it("loads the file once, hides its status line and asks for nothing else", async () => {
    const { section, calls } = mount();
    expect($("#pets-status").textContent).toBe("Loading pet gear…");
    await section.ready();
    expect(calls).toEqual([URL]);
    expect($("#pets-status").hidden).toBe(true);
    expect($("#pets-status").textContent).toBe("");
  });

  it("names each item by a link to its page, in an element that says which item it is for the spoiler filter, as text only", async () => {
    const odd = structuredClone(FILE);
    const key = odd.weapons["4"][0][1];
    odd.items[key][0] = "<img src=x onerror=alert(1)> & Co";
    const { section } = mount({ file: odd });
    await section.ready();
    const rows = [...document.querySelectorAll("#pets-body li[data-item]")];
    expect(rows.length).toBeGreaterThan(2);
    const first = rows[0];
    expect(first.getAttribute("data-item")).toBe(key);
    expect(first.querySelector("a").getAttribute("href")).toBe(`/item/${key}/`);
    expect(first.querySelector("a").textContent).toBe("<img src=x onerror=alert(1)> & Co");
    expect(document.querySelectorAll("#pets-body img").length).toBe(0);
    expect(document.querySelector("#pets-body p[data-item] a").getAttribute("href")).toMatch(/^\/item\/w[0-9]+\/$/);
  });

  it("follows the tier the page shows and says nothing aloud of its own (the page says what a tier made of its view)", async () => {
    const t = mount({ tier: 0 });
    await t.section.ready();
    expect($("#pets-body h3").textContent).toBe("Weapons every pet can use, at +0");
    const before = $("#pets-body").firstElementChild;
    t.change(10);
    expect(lines()).toEqual([...expected(10), RULES_LINE]);
    expect($("#pets-body").firstElementChild).not.toBe(before); // (drawn again)
    const drawn = $("#pets-body").firstElementChild;
    t.change(10);
    expect($("#pets-body").firstElementChild).toBe(drawn); // (the same tier again: nothing to draw)
    $("#pets").open = false;
    t.change(4);
    expect($("#pets-body h3").textContent).toBe("Weapons every pet can use, at +4"); // (closed: drawn all the same, so that it is right when it is opened)
    expect(t.announced).toEqual([]);
  });

  it("says for a tier the file does not list what the build's text says of it, line for line", async () => {
    const { section } = mount({ tier: 7 });
    await section.ready();
    expect(lines()).toEqual([...expected(7), RULES_LINE]);
    expect(lines().filter((line) => line === "Pet gear is not listed for this tier.")).toHaveLength(2); // (the weapons and the haste item)
  });

  it("draws a tier that arrives before the file as soon as the file is in, and a tier the file lacks says so", async () => {
    let letGo;
    const held = new Promise((resolve) => (letGo = resolve));
    const t = mount({ tier: 4, fetchBehaviour: async () => (await held, { ok: true, status: 200, json: async () => structuredClone(FILE) }) });
    t.change(10); // (while the file is on its way)
    expect($("#pets-body").children.length).toBe(0);
    letGo();
    await t.section.ready();
    expect($("#pets-body h3").textContent).toBe("Weapons every pet can use, at +10");
    t.change(7);
    expect($("#pets-body").textContent).toContain("Pet gear is not listed for this tier.");
  });

  it("says what is not settled, that the count of slots is the wiki's, and nothing about damage per second but that it makes no claim", async () => {
    const { section } = mount({ tier: 4 });
    await section.ready();
    const all = $("#pets-body").textContent;
    expect(all).toContain("One set of pet gear is enough.");
    expect(all).toContain("Pet inventory:");
    expect(all).toContain("the wiki's figure");
    expect(all).toContain("not settled");
    expect(all.match(/per second/g)).toHaveLength(1);
    expect(all).toContain("no claim about damage per second");
  });

  it("says a tier with no weapon or no haste item in plain words", async () => {
    const empty = structuredClone(FILE);
    empty.weapons["4"] = [];
    delete empty.haste["4"];
    const { section } = mount({ file: empty });
    await section.ready();
    const all = lines();
    expect(all).toContain("No weapon that every pet of this trio can use is listed.");
    expect(all).toContain("No worn item with haste that every pet of this trio can use is listed.");
  });

  it("marks a second copy of the main hand weapon in the off hand", async () => {
    const same = structuredClone(FILE);
    const [main] = same.weapons["4"];
    same.weapons["4"][1] = ["o", main[1], main[2], main[3], main[4]];
    const { section } = mount({ file: same });
    await section.ready();
    expect(lines().find((line) => line.startsWith("Off hand:"))).toContain("(a second copy)");
  });
});

describe("where the focus goes when the visitor tries again", () => {
  const flaky = (outcomes) => {
    let at = 0;
    return async () => {
      const outcome = outcomes[Math.min(at++, outcomes.length - 1)];
      if (outcome === "fail") throw new TypeError("Failed to fetch");
      return { ok: true, status: 200, json: async () => structuredClone(FILE) };
    };
  };
  const wait = (check) => vi.waitFor(check, { timeout: 8000, interval: 5 });

  it("stays in the section while it loads: the button that had it is gone, so the status line takes it", async () => {
    const t = mount({ fetchBehaviour: flaky(["fail", "fail"]) });
    await t.section.ready();
    const button = $("#pets-status button");
    button.focus();
    expect(document.activeElement).toBe(button);
    button.click();
    expect(document.activeElement).toBe($("#pets-status")); // (not the page's body)
    expect($("#pets-status").getAttribute("tabindex")).toBe("-1");
    await wait(() => expect($("#pets-status button")).not.toBeNull());
    expect(document.activeElement).toBe($("#pets-status button")); // (it fails again: the new button has the focus)
  });

  it("goes to the heading of the weapons when the retry works", async () => {
    const t = mount({ fetchBehaviour: flaky(["fail", "ok"]) });
    await t.section.ready();
    $("#pets-status button").focus();
    $("#pets-status button").click();
    await wait(() => expect($("#pets-body h3")).not.toBeNull());
    expect(document.activeElement).toBe($("#pets-body h3"));
    expect($("#pets-body h3").getAttribute("tabindex")).toBe("-1");
  });

  it("does not take the focus from a visitor who went elsewhere while it loaded", async () => {
    const t = mount({ fetchBehaviour: flaky(["fail", "ok"]) });
    await t.section.ready();
    $("#pets-status button").focus();
    $("#pets-status button").click();
    const elsewhere = document.createElement("input");
    document.body.append(elsewhere);
    elsewhere.focus();
    await wait(() => expect($("#pets-body h3")).not.toBeNull());
    expect(document.activeElement).toBe(elsewhere);
  });
});

describe("when the file cannot be had", () => {
  it("says so with a Try again button that asks again and draws the section when it works", async () => {
    let fail = true;
    const t = mount({ fetchBehaviour: async () => (fail ? Promise.reject(new TypeError("Failed to fetch")) : { ok: true, status: 200, json: async () => structuredClone(FILE) }) });
    await t.section.ready();
    expect($("#pets-status").hidden).toBe(false);
    expect($("#pets-status").textContent).toContain("Couldn't load pet gear.");
    expect(t.announced).toEqual(["Couldn't load pet gear."]);
    fail = false;
    $("#pets-status button").click();
    await t.section.ready();
    await vi.waitFor(() => expect($("#pets-status").hidden).toBe(true), { timeout: 8000, interval: 5 });
    expect(lines()).toEqual([...expected(4), RULES_LINE]);
  });

  it("treats an answer that is not ok, and one that is not the file, as a failure with nothing drawn", async () => {
    for (const behaviour of [async () => ({ ok: false, status: 404, json: async () => ({}) }), async () => ({ ok: true, status: 200, json: async () => ({ v: 1, release: FILE.release }) })]) {
      const t = mount({ fetchBehaviour: behaviour });
      await t.section.ready();
      expect($("#pets-status").textContent).toContain("Couldn't load pet gear.");
      expect($("#pets-body").children.length).toBe(0);
    }
  });

  it("says the data was updated, with a Reload button, when the file is of another release", async () => {
    const t = mount({ release: "data-2000-01-01" });
    await t.section.ready();
    expect(t.env.onUpdated).toHaveBeenCalledTimes(1);
    expect($("#pets-status").textContent).toContain("Data updated, reload the page to see this section.");
    $("#pets-status button").click();
    expect(t.env.reload).toHaveBeenCalledTimes(1);
    expect($("#pets-body").children.length).toBe(0);
  });
});

describe("what it will not start for", () => {
  it("is a section with no body, or an address that is not a file of a trio", () => {
    document.body.innerHTML = `<details id="pets"></details>`;
    expect(initPets($("#pets"), { doc: document, url: URL, fetch: async () => ({}) })).toBeNull();
    document.body.innerHTML = SECTION;
    for (const url of ["/data/pal-shd-ber/exalt.json", "https://elsewhere.test/data/pal-shd-ber/pets.json", "/data/../pets.json", undefined]) {
      const fetch = vi.fn();
      expect(initPets($("#pets"), { doc: document, url, fetch })).toBeNull();
      expect(fetch).not.toHaveBeenCalled();
    }
  });
});
