// @vitest-environment jsdom
//
// The search box of the header and the page of the search (static/searchbox.js, the trigger in the first load; static/ui/search.js, the chunk it loads the first time the box is used) run in jsdom against the markup the frame
// writes. The box is the ARIA combobox with a popup listbox: the roles and the states, the arrow keys, Enter, Escape, the groups of options that are links, the line that says how many answers there are, the spoiler filter,
// and what happens when the index cannot be had. The matcher is held by search-core.test.mjs.

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { INDEX_WAIT_MS, initSearchBox } from "../pipeline/trioforge/site/static/searchbox.js";
import { initSpoil } from "../pipeline/trioforge/site/static/spoil.js";
import { SPOIL_KEY } from "../pipeline/trioforge/site/static/spoil-flag.js";
import { FAILED, FAILED_HERE, SAY_AFTER_MS, countText, startSearch } from "../pipeline/trioforge/site/static/ui/search.js";
import { ALIASES } from "../pipeline/trioforge/site/static/classwords.js";
import { readQuery } from "../pipeline/trioforge/site/static/picker.js";

const CLASSES = [
  ["WAR", "Warrior"], ["CLR", "Cleric"], ["PAL", "Paladin"], ["RNG", "Ranger"], ["SHD", "Shadow Knight"], ["DRU", "Druid"], ["MNK", "Monk"], ["BRD", "Bard"],
  ["ROG", "Rogue"], ["SHM", "Shaman"], ["NEC", "Necromancer"], ["WIZ", "Wizard"], ["MAG", "Magician"], ["ENC", "Enchanter"], ["BST", "Beastlord"], ["BER", "Berserker"],
]; // prettier-ignore

const RAW = {
  v: 1,
  release: "data-2026-12-12",
  license: "CC BY-SA 4.0",
  attribution: "x",
  classes: CLASSES,
  trios: ["pal-mnk-ber", "pal-shd-ber"],
  slots: ["Head", "Main hand", "Wrist"],
  items: [
    ["Bracer of the Iron Oath", "w101", 2],
    ["Crown of Rile", "w102", 0],
    ["Crown of the Tribunal", "w103", 0, 1],
    ["Ferryman's Pike", "w105", 1],
    ["<b>Bold</b> Ring", "w106", 0],
    ...Array.from({ length: 12 }, (_, at) => [`Staff ${at}`, `w${300 + at}`, 1]),
  ],
  zones: [
    ["Befallen", ["a keeper"]],
    ["Tribunal Vale", ["the Tribunal Warden"], 1],
  ],
};

/** The markup of the header the frame writes (templates/base.html.j2: a test of the build holds the two to one another), and a main. */
const PAGE = (page = "home") => `
<header class="site-header"><form id="site-search" class="site-search" role="search" action="/search/" method="get">
<label id="site-q-label" class="site-search-label" for="site-q">Search the site</label>
<div class="site-search-row"><div class="combo"><input id="site-q" name="q" type="search" autocomplete="off"></div><button type="submit" class="btn">Search</button></div>
</form><p class="data-strip"><input type="checkbox" id="spoil-toggle"></p></header>
<main id="main" data-page="${page}"><div id="search-results"></div></main>`;

const readClasses = (query, classes) => readQuery(query, classes, ALIASES, { prefixes: true, final: true });
const input = () => document.getElementById("site-q");
const form = () => document.getElementById("site-search");
const listbox = () => document.getElementById("site-results");
const status = () => document.getElementById("site-search-status");
const options = () => [...listbox().querySelectorAll('[role="option"]')];
const optionTexts = () => options().map((one) => one.textContent);
const hrefs = () => options().map((one) => one.getAttribute("href"));

let navigate;
let spoilOn;

function mount(raw = RAW, page = "home") {
  document.body.innerHTML = PAGE(page);
  navigate = vi.fn();
  spoilOn = false;
  return startSearch({ document, window, input: input(), form: form(), index: Promise.resolve(raw), spoil: { active: () => spoilOn }, readClasses, navigate });
}

function type(value) {
  input().value = value;
  input().dispatchEvent(new Event("input", { bubbles: true }));
}

function press(key, init = {}) {
  const event = new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...init });
  input().dispatchEvent(event);
  return event;
}

beforeEach(() => {
  vi.useFakeTimers();
  window.history.replaceState(null, "", "/");
});

afterEach(() => {
  vi.useRealTimers();
});

describe("the box before it is started", () => {
  it("is a plain form: it goes to the page of the search with the words as q, and has no role of a combobox", () => {
    document.body.innerHTML = PAGE();
    expect(form().getAttribute("action")).toBe("/search/");
    expect(form().getAttribute("method")).toBe("get");
    expect(form().getAttribute("role")).toBe("search");
    expect(input().getAttribute("name")).toBe("q");
    expect(input().getAttribute("role")).toBeNull();
    expect(document.querySelector('label[for="site-q"]').textContent).toBe("Search the site");
  });
});

describe("the combobox", () => {
  it("is given the role, the states and the popup it is made of, and a live region", async () => {
    await mount();
    expect(input().getAttribute("role")).toBe("combobox");
    expect(input().getAttribute("aria-autocomplete")).toBe("list");
    expect(input().getAttribute("aria-expanded")).toBe("false");
    expect(input().getAttribute("aria-controls")).toBe("site-results");
    expect(input().hasAttribute("aria-activedescendant")).toBe(false);
    expect(listbox().getAttribute("role")).toBe("listbox");
    expect(listbox().getAttribute("aria-label")).toBe("Search results");
    expect(listbox().hidden).toBe(true);
    expect(status().getAttribute("role")).toBe("status");
    expect(status().getAttribute("aria-live")).toBe("polite");
    expect(status().classList.contains("sr-only")).toBe(true);
    expect(form().contains(listbox()) && form().contains(status())).toBe(true);
  });

  it("opens a list of groups of options as the visitor types, and says that it is open", async () => {
    await mount();
    type("crown");
    expect(listbox().hidden).toBe(false);
    expect(input().getAttribute("aria-expanded")).toBe("true");
    const groups = [...listbox().querySelectorAll('[role="group"]')];
    expect(groups.map((group) => group.getAttribute("aria-label"))).toEqual(["Items"]);
    expect(optionTexts()).toEqual(["Crown of Rile Head", "Crown of the Tribunal Head"]);
    expect(hrefs()).toEqual(["/item/w102/", "/item/w103/"]);
    expect(options().every((one) => one.tagName === "A" && one.getAttribute("tabindex") === "-1" && one.id.startsWith("site-opt-"))).toBe(true);
    expect(new Set(options().map((one) => one.id)).size).toBe(options().length);
    expect(groups[0].querySelector(".so-heading").getAttribute("aria-hidden")).toBe("true");
  });

  it("groups trios, items, zones and creatures, in that order", async () => {
    await mount();
    type("pal");
    expect([...listbox().querySelectorAll('[role="group"]')].map((group) => group.getAttribute("aria-label"))).toEqual(["Trios"]);
    expect(optionTexts()).toEqual(["Paladin / Monk / Berserker", "Paladin / Shadow Knight / Berserker"]);
    type("a");
    expect(listbox().hidden).toBe(true); // (one character is not looked for)
    type("tribunal");
    expect([...listbox().querySelectorAll('[role="group"]')].map((group) => group.getAttribute("aria-label"))).toEqual(["Items", "Zones", "Creatures"]);
    expect(hrefs()).toEqual(["/item/w103/", "/zone/tribunal-vale/", "/zone/tribunal-vale/#c-the-tribunal-warden"]);
  });

  it("closes the list when there is nothing to show, and when the box is emptied", async () => {
    await mount();
    type("crown");
    expect(listbox().hidden).toBe(false);
    type("zzzz");
    expect(listbox().hidden).toBe(true);
    expect(input().getAttribute("aria-expanded")).toBe("false");
    expect(options()).toEqual([]);
    type("crown");
    type("");
    expect(listbox().hidden).toBe(true);
  });

  it("shows the best eight of a group and a last option that goes to the page with every answer", async () => {
    await mount();
    type("staff");
    expect(options()).toHaveLength(9);
    expect(optionTexts().at(-1)).toBe("See all 12 items");
    expect(hrefs().at(-1)).toBe("/search/?q=staff");
    type("staff 1");
    expect(options().some((one) => one.textContent.startsWith("See all"))).toBe(false);
  });

  it("puts nothing that was typed or that the index says into the page but as text", async () => {
    await mount();
    type("bold ring");
    expect(listbox().querySelector("b")).toBeNull();
    expect(optionTexts()).toEqual(["<b>Bold</b> Ring Head"]);
    type("<img src=x onerror=alert(1)>");
    expect(document.querySelector("img")).toBeNull();
    type("a&b=c#d");
    expect(options()).toEqual([]);
  });
});

describe("the keys", () => {
  beforeEach(async () => {
    await mount();
    type("crown");
  });

  it("arrow down chooses the first answer, then the next, and wraps; arrow up goes back and wraps", () => {
    const [first, second] = options();
    const down = press("ArrowDown");
    expect(down.defaultPrevented).toBe(true);
    expect(first.getAttribute("aria-selected")).toBe("true");
    expect(input().getAttribute("aria-activedescendant")).toBe(first.id);
    press("ArrowDown");
    expect(second.getAttribute("aria-selected")).toBe("true");
    expect(first.hasAttribute("aria-selected")).toBe(false);
    expect(input().getAttribute("aria-activedescendant")).toBe(second.id);
    press("ArrowDown");
    expect(first.getAttribute("aria-selected")).toBe("true"); // (wraps)
    press("ArrowUp");
    expect(second.getAttribute("aria-selected")).toBe("true"); // (and wraps the other way)
    press("ArrowUp");
    expect(first.getAttribute("aria-selected")).toBe("true");
  });

  it("arrow up from no choice chooses the last answer", () => {
    press("ArrowUp");
    expect(options().at(-1).getAttribute("aria-selected")).toBe("true");
  });

  it("keeps the focus in the box: the answers are chosen by the state, and the box stays where the caret is", () => {
    input().focus();
    press("ArrowDown");
    expect(document.activeElement).toBe(input());
  });

  it("Enter goes to the chosen answer", () => {
    press("ArrowDown");
    press("ArrowDown");
    const enter = press("Enter");
    expect(enter.defaultPrevented).toBe(true);
    expect(navigate).toHaveBeenCalledTimes(1);
    expect(navigate).toHaveBeenCalledWith("/item/w103/");
  });

  it("Enter with no answer chosen leaves the form to go to the page of the search (and says nothing of its own)", () => {
    const enter = press("Enter");
    expect(enter.defaultPrevented).toBe(false);
    expect(navigate).not.toHaveBeenCalled();
    const submit = new Event("submit", { bubbles: true, cancelable: true });
    form().dispatchEvent(submit);
    expect(submit.defaultPrevented).toBe(false); // (two answers and none is the name: every answer is on the page of the search)
  });

  it("a submit with one clear answer goes to it", () => {
    type("ferryman");
    const submit = new Event("submit", { bubbles: true, cancelable: true });
    form().dispatchEvent(submit);
    expect(submit.defaultPrevented).toBe(true);
    expect(navigate).toHaveBeenCalledWith("/item/w105/");
  });

  it("a submit with three classes goes to the trio, however they are named", () => {
    for (const typed of ["sk pally zerk", "zerker sk pal", "Paladin Shadow-Knight Berserker"]) {
      navigate.mockClear();
      type(typed);
      const submit = new Event("submit", { bubbles: true, cancelable: true });
      form().dispatchEvent(submit);
      expect(submit.defaultPrevented, typed).toBe(true);
      expect(navigate, typed).toHaveBeenCalledWith("/trio/pal-shd-ber/");
    }
  });

  it("a submit with nothing typed is left to the form", () => {
    type("");
    const submit = new Event("submit", { bubbles: true, cancelable: true });
    form().dispatchEvent(submit);
    expect(submit.defaultPrevented).toBe(false);
  });

  it("Escape closes the list, and then clears the box", () => {
    press("ArrowDown");
    const first = press("Escape");
    expect(first.defaultPrevented).toBe(true);
    expect(listbox().hidden).toBe(true);
    expect(input().getAttribute("aria-expanded")).toBe("false");
    expect(input().hasAttribute("aria-activedescendant")).toBe(false);
    expect(input().value).toBe("crown");
    const second = press("Escape");
    expect(second.defaultPrevented).toBe(true);
    expect(input().value).toBe("");
    const third = press("Escape");
    expect(third.defaultPrevented).toBe(false); // (nothing left to close or clear: the key goes on to the page)
  });

  it("arrow down opens a closed list, and alt-arrow-down opens it without choosing", () => {
    press("Escape");
    expect(listbox().hidden).toBe(true);
    press("ArrowDown", { altKey: true });
    expect(listbox().hidden).toBe(false);
    expect(input().hasAttribute("aria-activedescendant")).toBe(false);
    press("Escape");
    press("ArrowDown");
    expect(listbox().hidden).toBe(false);
    expect(options()[0].getAttribute("aria-selected")).toBe("true");
  });

  it("leaves the keys alone while a word is being composed", () => {
    const event = new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true, isComposing: true });
    press("ArrowDown");
    input().dispatchEvent(event);
    expect(event.defaultPrevented).toBe(false);
    expect(navigate).not.toHaveBeenCalled();
  });

  it("closes when the focus leaves the box, and opens again when it comes back", () => {
    input().dispatchEvent(new FocusEvent("blur"));
    expect(listbox().hidden).toBe(true);
    input().dispatchEvent(new FocusEvent("focus"));
    expect(listbox().hidden).toBe(false);
    expect(options()).toHaveLength(2);
  });

  it("is closed when the page comes back from the cache of the browser", () => {
    expect(listbox().hidden).toBe(false);
    window.dispatchEvent(Object.assign(new Event("pageshow"), { persisted: false }));
    expect(listbox().hidden).toBe(false); // (a page that was loaded afresh is not touched)
    window.dispatchEvent(Object.assign(new Event("pageshow"), { persisted: true }));
    expect(listbox().hidden).toBe(true);
    expect(input().getAttribute("aria-expanded")).toBe("false");
  });

  it("does not take the focus from the box when the list is pressed", () => {
    const press = new MouseEvent("mousedown", { bubbles: true, cancelable: true });
    options()[0].dispatchEvent(press);
    expect(press.defaultPrevented).toBe(true);
  });
});

describe("what is said to a screen reader", () => {
  it("counts the answers a moment after the last key, once", async () => {
    await mount();
    type("c");
    type("cr");
    type("crown");
    expect(status().textContent).toBe("");
    vi.advanceTimersByTime(SAY_AFTER_MS - 1);
    expect(status().textContent).toBe("");
    vi.advanceTimersByTime(2);
    expect(status().textContent).toBe("2 results: 2 items.");
    type("crown r");
    vi.advanceTimersByTime(SAY_AFTER_MS + 1);
    expect(status().textContent).toBe("1 result: 1 item.");
  });

  it("says that there is none, and that a trio is coming soon", async () => {
    await mount();
    type("zzzz");
    vi.advanceTimersByTime(SAY_AFTER_MS + 1);
    expect(status().textContent).toBe("No results.");
    type("pal mnk rog");
    vi.advanceTimersByTime(SAY_AFTER_MS + 1);
    expect(status().textContent).toBe("Paladin / Monk / Rogue: coming soon. There is no page for this trio yet.");
    type("");
    vi.advanceTimersByTime(SAY_AFTER_MS + 1);
    expect(status().textContent).toBe("");
  });

  it("counts by group", () => {
    expect(countText({ total: 5, soon: "", groups: [{ total: 1, one: "trio", label: "Trios" }, { total: 3, one: "item", label: "Items" }, { total: 1, one: "creature", label: "Creatures" }] })).toBe("5 results: 1 trio, 3 items, 1 creature.");
  });
});

describe("the spoiler filter", () => {
  it("keeps a new item, and a zone that only new items drop in, out of the list while it is on, and brings them back when it is off", async () => {
    await mount();
    type("tribunal");
    expect(optionTexts()).toEqual(["Crown of the Tribunal Head", "Tribunal Vale", "the Tribunal Warden Tribunal Vale"]);
    spoilOn = true;
    type("tribunal ");
    expect(options()).toEqual([]);
    expect(listbox().hidden).toBe(true);
    expect(listbox().textContent).not.toMatch(/Tribunal/);
    vi.advanceTimersByTime(SAY_AFTER_MS + 1);
    expect(status().textContent).toBe("No results.");
    type("crown");
    expect(optionTexts()).toEqual(["Crown of Rile Head"]);
    spoilOn = false;
    type("crown ");
    expect(optionTexts()).toEqual(["Crown of Rile Head", "Crown of the Tribunal Head"]);
  });

  it("is on from the start for a visitor who has it on", async () => {
    document.body.innerHTML = PAGE();
    spoilOn = true;
    navigate = vi.fn();
    await startSearch({ document, window, input: input(), form: form(), index: RAW, spoil: { active: () => spoilOn }, readClasses, navigate });
    type("tribunal");
    expect(options()).toEqual([]);
  });

  it("asks the filter of the page, and works as if it were off when the page has none", async () => {
    document.body.innerHTML = PAGE();
    await startSearch({ document, window, input: input(), form: form(), index: RAW, readClasses, navigate: vi.fn() });
    type("tribunal");
    expect(options()).toHaveLength(3);
  });
});

describe("an index that cannot be had", () => {
  it("leaves the box the plain form it is, and says so", async () => {
    document.body.innerHTML = PAGE();
    const result = await startSearch({ document, window, input: input(), form: form(), index: Promise.reject(new Error("offline")), spoil: { active: () => false }, readClasses, navigate: vi.fn() });
    expect(result).toBeNull();
    expect(status().textContent).toBe(FAILED);
    expect(input().getAttribute("role")).toBeNull();
    expect(listbox()).toBeNull();
    const submit = new Event("submit", { bubbles: true, cancelable: true });
    form().dispatchEvent(submit);
    expect(submit.defaultPrevented).toBe(false);
  });

  it("refuses an index of another format or with an entry no page could draw", async () => {
    for (const bad of [{ ...RAW, v: 9 }, { ...RAW, items: [["x", "../y", 0]] }, null, "text"]) {
      document.body.innerHTML = PAGE();
      expect(await startSearch({ document, window, input: input(), form: form(), index: bad, readClasses, navigate: vi.fn() })).toBeNull();
      expect(status().textContent).toBe(FAILED);
    }
  });

  it("says so on the page of the search too", async () => {
    window.history.replaceState(null, "", "/search/?q=crown");
    document.body.innerHTML = PAGE("search");
    await startSearch({ document, window, input: input(), form: form(), index: Promise.reject(new Error("x")), readClasses, navigate: vi.fn() });
    expect(document.getElementById("search-results").textContent).toMatch(/could not load/);
  });
});

describe("the page of the search", () => {
  const open = async (query, raw = RAW) => {
    window.history.replaceState(null, "", "/search/" + (query === null ? "" : "?q=" + encodeURIComponent(query)));
    document.body.innerHTML = PAGE("search");
    spoilOn = false;
    return startSearch({ document, window, input: input(), form: form(), index: raw, spoil: { active: () => spoilOn }, readClasses, navigate: vi.fn() });
  };
  const results = () => document.getElementById("search-results");

  it("shows every answer to the words in the address, in the groups, as links, and puts the words in the box", async () => {
    await open("tribunal");
    expect(input().value).toBe("tribunal");
    expect([...results().querySelectorAll("h2")].map((h) => h.textContent)).toEqual(["Items (1)", "Zones (1)", "Creatures (1)"]);
    expect([...results().querySelectorAll("a")].map((a) => a.getAttribute("href"))).toEqual(["/item/w103/", "/zone/tribunal-vale/", "/zone/tribunal-vale/#c-the-tribunal-warden"]);
    expect(results().querySelector("p").textContent).toBe('3 results for "tribunal".');
    expect(status().textContent).toBe("3 results: 1 item, 1 zone, 1 creature.");
    for (const section of results().querySelectorAll("section")) expect(section.getAttribute("aria-labelledby")).toBe(section.querySelector("h2").id);
  });

  it("shows all of a long group, with the words quoted as text", async () => {
    await open("staff");
    expect(results().querySelectorAll("li")).toHaveLength(12);
    await open("<b>x</b>");
    expect(results().querySelector("b")).toBeNull();
    expect(results().querySelector("p").textContent).toBe('Nothing matches "<b>x</b>".');
  });

  it("says that nothing matches, that a trio is coming soon, and says nothing when there are no words", async () => {
    await open("zzzz");
    expect(results().textContent).toBe('Nothing matches "zzzz".');
    await open("pal mnk rog");
    expect(results().textContent).toBe("Paladin / Monk / Rogue: coming soon. There is no page for this trio yet.");
    await open(null);
    expect(results().textContent).toBe("");
    await open("");
    expect(results().textContent).toBe("");
  });

  it("follows the switch of the spoiler filter", async () => {
    await open("tribunal");
    expect(results().querySelectorAll("li")).toHaveLength(3);
    spoilOn = true;
    document.getElementById("spoil-toggle").dispatchEvent(new Event("change", { bubbles: true }));
    expect(results().textContent).toBe('Nothing matches "tribunal".');
    expect(results().textContent).not.toMatch(/Crown/);
    spoilOn = false;
    document.getElementById("spoil-toggle").dispatchEvent(new Event("change", { bubbles: true }));
    expect(results().querySelectorAll("li")).toHaveLength(3);
  });

  it("reads no more of the address than the box takes", async () => {
    await open("x".repeat(3000));
    expect(input().value.length).toBe(200);
  });
});

describe("the trigger in the first load", () => {
  const index = () => Promise.resolve({ ok: true, json: () => Promise.resolve(RAW) });

  beforeEach(() => vi.useRealTimers());

  it("does nothing on a page with no box", () => {
    document.body.innerHTML = '<main id="main"></main>';
    expect(initSearchBox({ document, window })).toBeNull();
  });

  it("asks for nothing until the box has the focus, then for the code and the index, once", async () => {
    document.body.innerHTML = PAGE();
    const fetch = vi.fn(index);
    const load = vi.fn(() => import("../pipeline/trioforge/site/static/ui/search.js"));
    const box = initSearchBox({ document, window, fetch, load, spoil: { active: () => false }, navigate: vi.fn() });
    expect(fetch).not.toHaveBeenCalled();
    expect(load).not.toHaveBeenCalled();
    expect(input().getAttribute("role")).toBeNull();
    input().dispatchEvent(new FocusEvent("focus"));
    input().dispatchEvent(new FocusEvent("focus"));
    await box.start();
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(fetch).toHaveBeenCalledWith("/data/search.json", { credentials: "same-origin" });
    expect(load).toHaveBeenCalledTimes(1);
    expect(input().getAttribute("role")).toBe("combobox");
    type("crown rile");
    expect(optionTexts()).toEqual(["Crown of Rile Head"]);
  });

  it("starts at once on the page of the search", async () => {
    window.history.replaceState(null, "", "/search/?q=pike");
    document.body.innerHTML = PAGE("search");
    const fetch = vi.fn(index);
    const box = initSearchBox({ document, window, fetch, spoil: { active: () => false }, navigate: vi.fn() });
    await box.start();
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(document.getElementById("search-results").querySelectorAll("a")).toHaveLength(1);
  });

  it("reads the classes with the nicknames, the starts of names and the words of the home page's box", async () => {
    document.body.innerHTML = PAGE();
    const navigateTo = vi.fn();
    const box = initSearchBox({ document, window, fetch: vi.fn(index), spoil: { active: () => false }, navigate: navigateTo });
    await box.start();
    type("sk pally zerk");
    expect(optionTexts()).toEqual(["Paladin / Shadow Knight / Berserker"]);
    form().dispatchEvent(new Event("submit", { bubbles: true, cancelable: true }));
    expect(navigateTo).toHaveBeenCalledWith("/trio/pal-shd-ber/");
  });

  it("leaves the plain form when the index answers with an error or does not answer", async () => {
    for (const fetch of [vi.fn(() => Promise.resolve({ ok: false, status: 404 })), vi.fn(() => Promise.reject(new Error("offline"))), vi.fn(() => Promise.resolve({ ok: true, json: () => Promise.reject(new Error("not json")) }))]) {
      document.body.innerHTML = PAGE();
      const box = initSearchBox({ document, window, fetch, navigate: vi.fn() });
      await box.start();
      expect(input().getAttribute("role")).toBeNull();
      expect(status().textContent).toBe(FAILED);
    }
  });

  it("leaves the plain form when the code cannot be loaded", async () => {
    document.body.innerHTML = PAGE();
    const box = initSearchBox({ document, window, fetch: vi.fn(index), load: () => Promise.reject(new Error("chunk")), navigate: vi.fn() });
    await expect(box.start()).resolves.toBeNull();
    expect(input().getAttribute("role")).toBeNull();
  });
});


describe("the page of the search follows the state of the spoiler filter, however it changes", () => {
  // the real filter of the page script (static/spoil.js), with the module that hides stubbed: it turns on and off by the switch, by the storage event of another tab and by a page that comes back from the cache
  const FILTER = { on() {}, off() {}, hides: () => false, reveal() {}, showAll() {} };
  const results = () => document.getElementById("search-results");
  let filter;

  const open = async (query, { on = false } = {}) => {
    window.localStorage.clear();
    if (on) window.localStorage.setItem(SPOIL_KEY, "1");
    document.documentElement.removeAttribute("data-spoil");
    window.history.replaceState(null, "", "/search/?q=" + encodeURIComponent(query));
    document.body.innerHTML = PAGE("search").replace('<p class="data-strip"><input type="checkbox" id="spoil-toggle"></p>', '<p class="data-strip">Data</p>');
    filter = initSpoil({ document, window, load: async () => ({ createFilter: () => FILTER }) });
    navigate = vi.fn();
    await startSearch({ document, window, input: input(), form: form(), index: RAW, spoil: filter, readClasses, navigate });
    await Promise.resolve();
  };
  const away = (on) => {
    if (on) window.localStorage.setItem(SPOIL_KEY, "1");
    else window.localStorage.removeItem(SPOIL_KEY);
  };

  afterEach(() => {
    filter?.turnOff();
    window.localStorage.clear();
  });

  it("hides the new items when another tab turns the filter on, and brings them back when it turns it off (the storage event)", async () => {
    await open("tribunal");
    expect(results().textContent).toContain("Crown of the Tribunal");
    expect(status().textContent).toBe("3 results: 1 item, 1 zone, 1 creature.");
    away(true);
    window.dispatchEvent(new StorageEvent("storage", { key: SPOIL_KEY, newValue: "1" }));
    expect(document.getElementById("spoil-toggle").checked).toBe(true);
    expect(results().textContent).toBe('Nothing matches "tribunal".');
    expect(results().textContent).not.toMatch(/Tribunal Vale|Warden/);
    expect(status().textContent).toBe("No results.");
    away(false);
    window.dispatchEvent(new StorageEvent("storage", { key: SPOIL_KEY, newValue: null }));
    expect(results().textContent).toContain("Crown of the Tribunal");
    expect(results().querySelectorAll("li")).toHaveLength(3);
  });

  it("does the same when the page comes back from the cache of the browser (pageshow)", async () => {
    await open("tribunal");
    away(true);
    window.dispatchEvent(Object.assign(new Event("pageshow"), { persisted: true }));
    expect(results().textContent).toBe('Nothing matches "tribunal".');
    away(false);
    window.dispatchEvent(Object.assign(new Event("pageshow"), { persisted: true }));
    expect(results().querySelectorAll("li")).toHaveLength(3);
  });

  it("is on from the start for a visitor who has it on, and still follows the switch", async () => {
    await open("tribunal", { on: true });
    expect(results().textContent).toBe('Nothing matches "tribunal".');
    away(false);
    window.dispatchEvent(new StorageEvent("storage", { key: SPOIL_KEY, newValue: null }));
    expect(results().querySelectorAll("li")).toHaveLength(3);
  });

  it("closes a list that is open when the filter turns on, so that no new name is left in it", async () => {
    await open("tribunal");
    input().value = "tribunal";
    input().dispatchEvent(new Event("input", { bubbles: true }));
    expect(listbox().textContent).toContain("Tribunal");
    away(true);
    window.dispatchEvent(new StorageEvent("storage", { key: SPOIL_KEY, newValue: "1" }));
    expect(listbox().textContent).not.toMatch(/Tribunal/);
  });
});

describe("a page whose code or index does not come", () => {
  const results = () => document.getElementById("search-results");
  const mountPage = () => {
    window.history.replaceState(null, "", "/search/?q=crown");
    document.body.innerHTML = PAGE("search").replace('<div id="search-results"></div>', '<p id="search-loading" class="note" hidden>Finding matches...</p><div id="search-results"></div>');
  };

  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("says that it is finding matches while the code and the index are on their way", async () => {
    mountPage();
    const box = initSearchBox({ document, window, fetch: () => new Promise(() => {}), spoil: { active: () => false }, navigate: vi.fn() });
    box.start();
    expect(document.getElementById("search-loading").hidden).toBe(false);
  });

  it("says that the search could not be loaded when the code does not come, on the page of the search", async () => {
    mountPage();
    const box = initSearchBox({ document, window, fetch: () => Promise.resolve({ ok: true, json: () => Promise.resolve(RAW) }), load: () => Promise.reject(new Error("chunk")), spoil: { active: () => false }, navigate: vi.fn() });
    await box.start();
    expect(document.getElementById("search-loading").hidden).toBe(true);
    expect(results().textContent).toBe(FAILED_HERE);
    expect(FAILED_HERE).not.toMatch(/Press Enter/);
  });

  it("gives up on an index that does not come, after a few seconds, and says so", async () => {
    mountPage();
    const box = initSearchBox({ document, window, fetch: () => new Promise(() => {}), spoil: { active: () => false }, navigate: vi.fn() });
    const started = box.start();
    await vi.advanceTimersByTimeAsync(INDEX_WAIT_MS - 1);
    expect(results().textContent).toBe("");
    await vi.advanceTimersByTimeAsync(2);
    await started;
    expect(results().textContent).toBe(FAILED_HERE);
    expect(document.getElementById("search-loading").hidden).toBe(true);
  });

  it("tries again when the box gets the focus after a failure", async () => {
    document.body.innerHTML = PAGE("home");
    const fetch = vi.fn().mockRejectedValueOnce(new Error("offline")).mockResolvedValue({ ok: true, json: () => Promise.resolve(RAW) });
    initSearchBox({ document, window, fetch, spoil: { active: () => false }, navigate: vi.fn() });
    input().dispatchEvent(new FocusEvent("focus"));
    await vi.advanceTimersByTimeAsync(10);
    expect(input().getAttribute("role")).toBeNull();
    input().dispatchEvent(new FocusEvent("focus"));
    await vi.advanceTimersByTimeAsync(10);
    expect(fetch).toHaveBeenCalledTimes(2);
    expect(input().getAttribute("role")).toBe("combobox");
  });
});

describe("a box that has the focus before the page script has run", () => {
  it("starts the search at once", async () => {
    vi.useRealTimers();
    document.body.innerHTML = PAGE();
    input().focus();
    expect(document.activeElement).toBe(input());
    const fetch = vi.fn(() => Promise.resolve({ ok: true, json: () => Promise.resolve(RAW) }));
    const box = initSearchBox({ document, window, fetch, spoil: { active: () => false }, navigate: vi.fn() });
    await box.start();
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(input().getAttribute("role")).toBe("combobox");
  });
});

describe("the list while the focus moves", () => {
  beforeEach(async () => {
    await mount();
    type("crown");
  });

  it("stays open while the focus goes into the list (a screen reader on a phone moves it there) and closes when it leaves the box and the list", () => {
    const first = options()[0];
    input().dispatchEvent(new FocusEvent("blur", { relatedTarget: first }));
    expect(listbox().hidden).toBe(false);
    listbox().dispatchEvent(new FocusEvent("focusout", { bubbles: true, relatedTarget: options()[1] }));
    expect(listbox().hidden).toBe(false);
    listbox().dispatchEvent(new FocusEvent("focusout", { bubbles: true, relatedTarget: input() }));
    expect(listbox().hidden).toBe(false);
    listbox().dispatchEvent(new FocusEvent("focusout", { bubbles: true, relatedTarget: document.body }));
    expect(listbox().hidden).toBe(true);
  });

  it("Escape in the list closes it and puts the focus back in the box", () => {
    options()[0].dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }));
    expect(listbox().hidden).toBe(true);
    expect(document.activeElement).toBe(input());
  });
});

describe("a query that was never run", () => {
  const results = () => document.getElementById("search-results");
  const open = async (query) => {
    window.history.replaceState(null, "", "/search/?q=" + encodeURIComponent(query));
    document.body.innerHTML = PAGE("search");
    await startSearch({ document, window, input: input(), form: form(), index: RAW, spoil: { active: () => false }, readClasses, navigate: vi.fn() });
  };

  it("is not said to match nothing: one letter is asked for more, with the list of that letter when it is one", async () => {
    await open("a");
    expect(results().querySelector("p").textContent).toBe("Type at least 2 letters of a name.");
    expect(results().textContent).not.toMatch(/Nothing matches/);
    expect(results().querySelector("a").getAttribute("href")).toBe("/items/a/");
    await open("7");
    expect(results().querySelector("p").textContent).toBe("Type at least 2 letters of a name.");
    expect(results().querySelector("a")).toBeNull();
    await open("zz");
    expect(results().textContent).toBe('Nothing matches "zz".');
  });
});
