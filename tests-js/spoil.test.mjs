// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/?race=OGR&role=tank&tier=4"}
//
// The spoiler filter (static/spoil.js, static/spoil-flag.js and the part of static/site.css that hides): off until the visitor turns it on; on, what the build marked as naming or describing a new item is
// out of the page and out of the accessibility tree (display none, not only out of sight) with a placeholder and a real button in its place; one item or every item shown on request; the rows the page
// code draws are sorted by the list of the new items; the setting is the one key in local storage, in no address; and a store that throws, or a list that cannot be had, is no reason to show what was asked hidden.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { applySpoilFlag, readSpoilFlag, SPOIL_KEY, writeSpoilFlag } from "../pipeline/trioforge/site/static/spoil-flag.js";
import { CODE_FAILED, initSpoil } from "../pipeline/trioforge/site/static/spoil.js";
import { HIDDEN_TITLE, HIDDEN_WORDS, LIST_FAILED, LIST_PATH, LIST_WAIT_MS, parseList } from "../pipeline/trioforge/site/static/spoil-on.js"; // (the module that hides: the page script loads it when the filter is on, and these tests have it loaded)

const HERE = dirname(fileURLToPath(import.meta.url));
const STATIC = resolve(HERE, "../pipeline/trioforge/site/static");
const CSS = readFileSync(resolve(STATIC, "site.css"), "utf8");
const RULES = /\/\* ---- the spoiler filter ---- \*\/([\s\S]*?)\/\* ---- header and footer ---- \*\//.exec(CSS)[1];
const HELM = "Helm of the Stoneward";
const PIKE = "Ferryman's Pike";
const BAND = "Band of Quiet Lanterns";

/** The page of a trio as the build writes it for a trio with two new items (the head and the main hand) and one that is not (the finger): the header has the bar that the switch is put in. */
const PAGE = `
<header class="site-header"><div class="wrap bar"><a class="brand" href="/">TrioForge</a></div><p class="wrap data-strip">Data: 2026-10-14</p></header>
<main id="main" data-page="trio" data-release="data-r1">
<table id="kit"><tbody id="kit-body">
<tr data-new-row="w1"><th scope="row">Head</th><td><span class="name" data-f="name"><a href="/item/w1/">${HELM}</a></span> <span class="deity" data-f="deity" hidden></span><details class="kit-more" data-f="more"><summary>Stats</summary><p data-f="stats">AC 12</p></details></td><td><span data-f="tier">+4</span></td><td><span data-f="arrival">+0</span></td><td><span data-f="source">Fear (a keeper)</span></td></tr>
<tr><th scope="row">Finger 1</th><td><span class="name" data-f="name"><a href="/item/w3/">${BAND}</a></span> <span class="deity" data-f="deity" hidden></span><details class="kit-more" data-f="more"><summary>Stats</summary><p data-f="stats">AC 4</p></details></td><td><span data-f="tier">+4</span></td><td><span data-f="arrival">+0</span></td><td><span data-f="source">Plane of Hate</span></td></tr>
</tbody></table>
<dl id="w"><div><dt>Main hand</dt><dd data-f="w-main" data-new="w2">${PIKE}</dd></div><div><dt>Off hand</dt><dd data-f="w-off">${BAND}</dd></div></dl>
<ul id="w-others"><li data-new="w2 w4">Two-hander: ${PIKE} (+3)</li><li>1H: ${BAND} (+1)</li></ul>
<ol id="swaps"><li data-new="w5"><span data-f="r-name">Crown of the Tribunal</span> <span data-f="r-delta">+7</span></li></ol>
<div id="drawn"></div>
</main>`;

let spoil = null;
beforeEach(() => {
  window.localStorage.clear();
  document.documentElement.removeAttribute("data-spoil");
  document.documentElement.removeAttribute("data-spoil-ready");
  document.head.innerHTML = `<title>The title</title><style>${RULES}</style>`;
  document.body.innerHTML = PAGE;
  window.history.replaceState(null, "", "/trio/pal-mnk-ber/?race=OGR&role=tank&tier=4");
});
afterEach(() => {
  spoil?.turnOff();
  spoil = null;
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];
const shown = (node) => {
  for (let at = node; at !== null && at !== document.documentElement; at = at.parentElement) {
    if (window.getComputedStyle(at).display === "none" || at.hidden) return false;
  }
  return true;
};

/** What a visitor can read, or a screen reader: the text of the elements that are drawn (display none leaves the page and the accessibility tree), and the accessible names and descriptions that they carry. */
function readable() {
  const found = [];
  const walk = (node) => {
    if (node.nodeType === 3) {
      found.push(node.textContent);
      return;
    }
    if (node.nodeType !== 1 || window.getComputedStyle(node).display === "none" || node.hidden) return;
    for (const name of ["aria-label", "title", "alt", "aria-description", "value"]) if (node.getAttribute(name)) found.push(node.getAttribute(name));
    for (const child of node.childNodes) walk(child);
  };
  walk(document.body);
  return found.join(" ").replace(/\s+/g, " ");
}

function start({ list = ["w1", "w2", "w4", "w5"], on = false, release = "data-r1" } = {}) {
  if (on) window.localStorage.setItem(SPOIL_KEY, "1");
  const fetchSpy = vi.fn(async () => ({ ok: true, json: async () => ({ release, keys: list }) }));
  vi.stubGlobal("fetch", fetchSpy);
  window.fetch = fetchSpy;
  spoil = initSpoil({ document, window });
  return fetchSpy;
}
const settle = async () => {
  await new Promise((resolve) => setTimeout(resolve, 0));
  await new Promise((resolve) => setTimeout(resolve, 0));
};
const toggle = async (on = true) => {
  const box = $("#spoil-toggle");
  box.checked = on;
  box.dispatchEvent(new Event("change", { bubbles: true }));
  await settle();
};

describe("the filter is off until the visitor turns it on", () => {
  it("leaves the page as it is, shows the switch unticked, and asks for nothing", async () => {
    const fetchSpy = start();
    await settle();
    expect(document.documentElement.hasAttribute("data-spoil")).toBe(false);
    expect($("#spoil-control").hidden).toBe(false);
    expect($("#spoil-toggle").checked).toBe(false);
    expect($$(".spoil-hold")).toHaveLength(0);
    expect(readable()).toContain(HELM);
    expect(readable()).toContain(PIKE);
    expect(fetchSpy).not.toHaveBeenCalled();
    expect(window.localStorage.getItem(SPOIL_KEY)).toBe(null);
  });

  it("is a real checkbox with the name the page promises, reachable by keyboard", () => {
    start();
    const box = $("#spoil-toggle");
    expect(box.type).toBe("checkbox");
    expect($(`label[for="spoil-toggle"]`).textContent).toBe("Hide new items (spoilers)");
    expect(box.tabIndex).toBe(0);
  });
});

describe("turned on", () => {
  it("hides what the build marked, out of the page and out of the accessibility tree, and keeps the slot, the tier and the rest", async () => {
    start();
    await toggle(true);
    const text = readable();
    expect(text).not.toContain(HELM);
    expect(text).not.toContain(PIKE);
    expect(text).not.toContain("Fear (a keeper)");
    expect(text).not.toContain("AC 12");
    expect(text).toContain(BAND); // (not new)
    expect(text).toContain("Head"); // (the slot)
    expect($$("#kit-body tr")[0].querySelector('[data-f="tier"]').textContent).toBe("+4");
    expect(shown($$("#kit-body tr")[0].querySelector('[data-f="tier"]'))).toBe(true);
    for (const node of $$("[data-new], [data-new-also]")) expect(window.getComputedStyle(node).display).toBe("none"); // (display none: nothing is only out of sight)
    const row = $("[data-new-row]");
    for (const part of ['[data-f="name"]', '[data-f="more"]', '[data-f="source"]']) expect(window.getComputedStyle(row.querySelector(part)).display, part).toBe("none");
    for (const part of ["th", '[data-f="tier"]', '[data-f="arrival"]']) expect(window.getComputedStyle(row.querySelector(part)).display, part).not.toBe("none");
    expect(document.documentElement.hasAttribute("data-spoil")).toBe(true);
    expect(window.localStorage.getItem(SPOIL_KEY)).toBe("1");
  });

  it("puts a placeholder with a real button where each hidden item was: the slot is in the name of the button", async () => {
    start();
    await toggle(true);
    const holds = $$(".spoil-hold");
    expect(holds.map((hold) => hold.tagName)).toEqual(["SPAN", "DD", "LI", "LI"]); // (a name, the main hand, the line of the other setups, the runner-up: of the kind of what they stand for)
    for (const hold of holds) {
      expect(hold.querySelector(".spoil-words").textContent).toBe(HIDDEN_WORDS);
      const button = hold.querySelector("button");
      expect(button.tagName).toBe("BUTTON");
      expect(button.type).toBe("button");
      expect(button.textContent).toBe("Show");
      expect(shown(button)).toBe(true);
    }
    expect(holds[0].querySelector("button").getAttribute("aria-label")).toBe("Show the new item in Head");
    expect(holds[1].querySelector("button").getAttribute("aria-label")).toBe("Show the new item in Main hand"); // (the weapons have their place in the term beside them)
    expect(holds[3].querySelector("button").getAttribute("aria-label")).toBe("Show the new item"); // (this page has no heading above the line: no place to say)
    expect(holds[0].nextElementSibling).toBe($('[data-new-row="w1"] [data-f="name"]')); // (the placeholder of a row stands before its name)
  });

  it("shows one item at a time, and its row alone: the others stay hidden, the focus goes to what was shown", async () => {
    start();
    await toggle(true);
    $$(".spoil-hold")[0].querySelector("button").click();
    await settle();
    const text = readable();
    expect(text).toContain(HELM);
    expect(text).toContain("Fear (a keeper)");
    expect(text).toContain("AC 12");
    expect(text).not.toContain(PIKE);
    expect($$(".spoil-hold")).toHaveLength(3);
    expect(document.activeElement).toBe($('[data-new-row="w1"] [data-f="name"]'));
    expect($('[data-new-row="w1"]').hasAttribute("data-shown")).toBe(true);
  });

  it("shows an item everywhere it is on the page, and a line that names two items only when both are shown", async () => {
    start();
    await toggle(true);
    $$(".spoil-hold")[1].querySelector("button").click(); // the main hand: w2
    await settle();
    expect(readable()).toContain(`Main hand ${PIKE}`);
    expect(readable()).not.toContain("Two-hander"); // (the line names w2 and w4: w4 is still hidden)
    expect($$(".spoil-hold")).toHaveLength(3);
  });

  it("has a button that shows every new item of the page, only while there is one hidden, and shows what is drawn after it", async () => {
    start();
    expect($("#spoil-all").hidden).toBe(true);
    await toggle(true);
    expect($("#spoil-all").hidden).toBe(false);
    $("#spoil-all").click();
    await settle();
    const text = readable();
    for (const name of [HELM, PIKE, "Crown of the Tribunal", "Fear (a keeper)"]) expect(text).toContain(name);
    expect($$(".spoil-hold")).toHaveLength(0);
    expect($("#spoil-all").hidden).toBe(true);
    // a view that comes later, with a new item in it, is shown as well: the visitor asked for every one
    $("#drawn").innerHTML = `<span id="later" data-item="w4">Later item</span>`;
    await settle();
    expect(shown($("#later"))).toBe(true);
    expect(document.activeElement).toBe($("#spoil-toggle"));
  });

  it("is not remembered: a page that is read again hides what was shown, and turning it off and on does too", async () => {
    start();
    await toggle(true);
    $("#spoil-all").click();
    await settle();
    expect(readable()).toContain(HELM);
    await toggle(false);
    expect(readable()).toContain(HELM);
    expect($$(".spoil-hold")).toHaveLength(0);
    await toggle(true);
    expect(readable()).not.toContain(HELM);
    expect($$(".spoil-hold")).toHaveLength(4);
    // a fresh page view with the setting in storage hides at once, with the switch ticked
    spoil.turnOff();
    document.body.innerHTML = PAGE;
    document.documentElement.removeAttribute("data-spoil");
    start();
    await settle();
    expect($("#spoil-toggle").checked).toBe(true);
    expect(readable()).not.toContain(HELM);
  });

  it("changes the title of an item page to the hidden one until the item is shown", async () => {
    document.body.innerHTML = `<header class="site-header"><p class="data-strip">Data: 2026-10-14</p></header><main id="main" data-page="item" data-new-page="w1"><h1><span data-new="w1">${HELM}</span></h1><dl class="pairs"><div><dt>Slot</dt><dd>Head</dd></div></dl><section aria-labelledby="stats-h"><h2 id="stats-h">Stats by tier</h2><p>AC 12</p></section><section aria-labelledby="sources-h"><h2 id="sources-h">Sources</h2><p>Fear (a keeper)</p></section><section aria-labelledby="best-h"><h2 id="best-h">Best for these trios</h2><p>Paladin / Monk / Berserker</p></section></main><footer><a id="report-link" href="https://github.com/owner/repo/issues/new?template=wrong-item.yml&title=Problem+with+the+page+of+Helm+of+the+Stoneward&page=https%3A%2F%2Ftrioforge.test%2Fitem%2Fw1%2F">Report a problem with this page</a></footer>`;
    const reported = $("#report-link").getAttribute("href");
    document.title = `${HELM} · TrioForge`;
    start();
    await toggle(true);
    expect(document.title).toBe(HIDDEN_TITLE);
    expect(HIDDEN_TITLE).toBe("New item (hidden) | TrioForge");
    const text = readable();
    for (const word of [HELM, "AC 12", "Fear (a keeper)", "Stats by tier", "Sources", "Head"]) expect(text, word).not.toContain(word);
    expect(text).toContain("Best for these trios"); // (what the item is best for is not the item: it stays)
    expect($("h1 .spoil-hold button").getAttribute("aria-label")).toBe("Show the new item");
    // the address of the link that reports a problem with the page has the item's name in the title of the issue: not while it is hidden
    const hiddenReport = $("#report-link").getAttribute("href");
    expect(hiddenReport).not.toContain("Helm");
    expect(hiddenReport).not.toContain(encodeURIComponent(HELM));
    expect(new URL(hiddenReport).searchParams.get("title")).toBe("Problem with the page of a new item");
    expect(new URL(hiddenReport).searchParams.get("page")).toBe("https://trioforge.test/item/w1/");
    $("h1 .spoil-hold button").click();
    await settle();
    expect(document.title).toBe(`${HELM} · TrioForge`);
    for (const word of [HELM, "AC 12", "Fear (a keeper)", "Stats by tier"]) expect(readable(), word).toContain(word);
    expect($("main").hasAttribute("data-shown")).toBe(true);
    expect($("#report-link").getAttribute("href")).toBe(reported); // (shown: the report link is as the page was made)
    await toggle(false);
    expect(document.title).toBe(`${HELM} · TrioForge`);
    expect($("main").hasAttribute("data-shown")).toBe(false);
  });
});

describe("what the page code draws", () => {
  it("is sorted by the list: an element that names a new item is marked, and one that names no new item, or none, is not", async () => {
    start({ on: true });
    await settle();
    $("#drawn").innerHTML = `<p id="a" data-item="w1 w9">named</p><p id="b" data-item="w9">other</p><p id="c" data-item="">empty</p><p id="d" data-item-also="w2">also</p>`;
    await settle();
    expect($("#a").getAttribute("data-new")).toBe("w1");
    expect($("#b").hasAttribute("data-new")).toBe(false);
    expect($("#c").hasAttribute("data-new")).toBe(false);
    expect($("#d").getAttribute("data-new-also")).toBe("w2");
    expect(shown($("#a"))).toBe(false);
    expect(shown($("#b"))).toBe(true);
    expect(readable()).not.toContain("named");
  });

  it("is held back until the list has come, so that a row drawn before it is never seen", async () => {
    let release;
    const pending = new Promise((resolve) => (release = resolve));
    window.localStorage.setItem(SPOIL_KEY, "1");
    window.fetch = vi.fn(async () => {
      await pending;
      return { ok: true, json: async () => ({ release: "data-r1", keys: ["w1"] }) };
    });
    spoil = initSpoil({ document, window });
    $("#drawn").innerHTML = `<span id="early" data-item="w7">Early</span>`;
    await settle();
    expect(shown($("#early"))).toBe(false); // (not sorted yet: kept back)
    expect(document.documentElement.hasAttribute("data-spoil-ready")).toBe(false);
    release();
    await settle();
    expect(document.documentElement.hasAttribute("data-spoil-ready")).toBe(true);
    expect(shown($("#early"))).toBe(true); // (w7 is not new)
  });

  it("makes the placeholders of what the build marked at once, and the button that shows every item with them: they need no list, and a page that waited for it would move when it came", async () => {
    window.localStorage.setItem(SPOIL_KEY, "1");
    window.fetch = vi.fn(() => new Promise(() => {})); // (a list that never comes)
    spoil = initSpoil({ document, window });
    await spoil.loaded();
    expect($$(".spoil-hold"), "as soon as the module that hides is in, and before anything else has happened").toHaveLength(4);
    expect($("#spoil-all").hidden).toBe(false);
    $("#drawn").innerHTML = `<span id="early" data-item="w7">Early</span>`;
    await settle();
    expect(document.documentElement.hasAttribute("data-spoil-ready")).toBe(false);
    expect($$(".spoil-hold")).toHaveLength(4); // (what is drawn has none until it is sorted)
    expect(shown($("#early"))).toBe(false);
  });

  it("gives up on a list that does not come: what the code draws stays hidden, with the note, as for a list that cannot be had", async () => {
    vi.useFakeTimers();
    try {
      window.localStorage.setItem(SPOIL_KEY, "1");
      window.fetch = vi.fn(() => new Promise(() => {}));
      spoil = initSpoil({ document, window });
      $("#drawn").innerHTML = `<span id="early" data-item="w7">Early</span>`;
      await vi.advanceTimersByTimeAsync(LIST_WAIT_MS - 1);
      expect(document.documentElement.hasAttribute("data-spoil-ready")).toBe(false);
      expect($("#spoil-note").textContent).toBe("");
      await vi.advanceTimersByTimeAsync(2);
      expect(document.documentElement.hasAttribute("data-spoil-ready")).toBe(true);
      expect($("#spoil-note").textContent).toBe(LIST_FAILED);
      expect(shown($("#early"))).toBe(false); // (it is hidden, with a placeholder, until the visitor shows it)
      expect($("#drawn .spoil-hold")).not.toBe(null);
    } finally {
      vi.useRealTimers();
    }
  });

  it("is loaded the first time the filter is on, and not before: a page that never turns it on asks for nothing", async () => {
    let loads = 0;
    const load = async () => {
      loads += 1;
      return import("../pipeline/trioforge/site/static/spoil-on.js");
    };
    window.fetch = vi.fn(async () => ({ ok: true, json: async () => ({ release: "data-r1", keys: ["w1"] }) }));
    spoil = initSpoil({ document, window, load });
    await settle();
    expect(loads).toBe(0);
    expect(window.fetch).not.toHaveBeenCalled();
    expect(spoil.hides("w1")).toBe(false);
    await toggle(true);
    expect(loads).toBe(1);
    expect(spoil.hides("w1")).toBe(true);
    await toggle(false);
    await toggle(true);
    expect(loads, "the module is asked for once").toBe(1);
    expect($$(".spoil-hold")).toHaveLength(4);
  });

  it("keeps every item hidden while the module that hides is on its way, and says so when it cannot be had", async () => {
    let fail;
    const pending = new Promise((resolve, reject) => (fail = reject));
    window.localStorage.setItem(SPOIL_KEY, "1");
    window.fetch = vi.fn(async () => ({ ok: true, json: async () => ({ release: "data-r1", keys: [] }) }));
    spoil = initSpoil({ document, window, load: () => pending });
    expect(spoil.hides("w1")).toBe(true); // (no list yet, no module: no item may be named)
    expect(spoil.hides("w3")).toBe(true);
    fail(new Error("offline"));
    await settle();
    expect($("#spoil-note").textContent).toBe(CODE_FAILED);
    expect(spoil.hides("w3")).toBe(true);
    expect(document.documentElement.hasAttribute("data-spoil")).toBe(true); // (what the stylesheet hides stays hidden)
    $("#spoil-toggle").checked = false;
    $("#spoil-toggle").dispatchEvent(new Event("change", { bubbles: true }));
    await settle();
    expect(spoil.hides("w1")).toBe(false);
    expect($("#spoil-note").textContent).toBe("");
  });

  it("follows a row that is drawn again for another item: the new item's row gives its mark and its placeholder back when it is not the item any more", async () => {
    start({ on: true });
    await settle();
    const row = document.createElement("span");
    row.id = "row";
    row.setAttribute("data-item", "w1");
    row.textContent = HELM;
    $("#drawn").append(row);
    await settle();
    expect($("#drawn .spoil-hold")).not.toBe(null);
    expect(shown(row)).toBe(false);
    row.textContent = BAND;
    row.setAttribute("data-item", "w3");
    await settle();
    expect(shown(row)).toBe(true);
    expect($("#drawn .spoil-hold")).toBe(null); // (the placeholder of the earlier item is gone)
    row.setAttribute("data-item", "w1");
    await settle();
    expect(shown(row)).toBe(false);
    expect($("#drawn .spoil-hold")).not.toBe(null);
  });

  it("asks for the list of this page's release, with one request that has no body", async () => {
    const fetchSpy = start({ on: true });
    await settle();
    expect(fetchSpy).toHaveBeenCalledTimes(1);
    expect(fetchSpy.mock.calls[0][0]).toBe(LIST_PATH);
    expect(fetchSpy.mock.calls[0][1]).toEqual({ credentials: "same-origin" });
  });

  it("hides every item the code draws, with a note, when the list cannot be had", async () => {
    window.localStorage.setItem(SPOIL_KEY, "1");
    window.fetch = vi.fn(async () => {
      throw new Error("offline");
    });
    spoil = initSpoil({ document, window });
    $("#drawn").innerHTML = `<span id="x" data-item="w999">Any item</span>`;
    await settle();
    expect(shown($("#x"))).toBe(false);
    expect($("#spoil-note").textContent).toBe(LIST_FAILED);
    expect($("#drawn .spoil-hold").querySelector("button").getAttribute("aria-label")).toBe("Show the new item");
    expect(readable()).not.toContain("Any item");
    $("#drawn .spoil-hold button").click();
    await settle();
    expect(readable()).toContain("Any item");
  });

  it("does the same for a list of another release, or one that is not a list", async () => {
    for (const body of [{ release: "data-other", keys: ["w1"] }, { release: "data-r1", keys: "w1" }, { release: "data-r1", keys: ["w1", "not a key"] }, null]) {
      window.localStorage.setItem(SPOIL_KEY, "1");
      document.body.innerHTML = PAGE;
      window.fetch = vi.fn(async () => ({ ok: true, json: async () => body }));
      spoil = initSpoil({ document, window });
      $("#drawn").innerHTML = `<span id="x" data-item="w999">Any item</span>`;
      await settle();
      expect(shown($("#x")), JSON.stringify(body)).toBe(false);
      spoil.turnOff();
    }
    expect(parseList({ release: "data-r1", keys: ["w1", "rsword"] }, "data-r1")).toEqual(new Set(["w1", "rsword"]));
    expect(parseList({ release: "data-r1", keys: [] }, null)).toEqual(new Set());
  });
});

describe("the setting", () => {
  it("is the one key of local storage, written as 1 and taken off with the filter", async () => {
    start();
    await toggle(true);
    expect(window.localStorage.length).toBe(1);
    expect(window.localStorage.getItem("trioforge-spoilers")).toBe("1");
    await toggle(false);
    expect(window.localStorage.length).toBe(0);
  });

  it("reads like the theme: only 1 is on, and a store that throws, or has none, is off", () => {
    const storage = (value) => ({ getItem: () => value });
    expect(readSpoilFlag(storage("1"))).toBe(true);
    for (const value of [null, "0", "true", "", "2", undefined]) expect(readSpoilFlag(storage(value))).toBe(false);
    expect(readSpoilFlag({ getItem: () => { throw new Error("blocked"); } })).toBe(false);
    expect(readSpoilFlag(null)).toBe(false);
    expect(() => writeSpoilFlag({ setItem: () => { throw new Error("full"); }, removeItem: () => { throw new Error("full"); } }, true)).not.toThrow();
    expect(() => writeSpoilFlag(null, false)).not.toThrow();
    const root = document.createElement("html");
    const fake = { documentElement: root };
    applySpoilFlag(fake, true);
    expect(root.hasAttribute("data-spoil")).toBe(true);
    root.setAttribute("data-spoil-ready", "");
    applySpoilFlag(fake, false);
    expect(root.hasAttribute("data-spoil") || root.hasAttribute("data-spoil-ready")).toBe(false);
  });

  it("works when storage throws on every access: the filter still turns on and off for the page, and nothing is lost", async () => {
    const original = Object.getOwnPropertyDescriptor(window, "localStorage") ?? Object.getOwnPropertyDescriptor(Object.getPrototypeOf(window), "localStorage");
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      get() {
        throw new DOMException("blocked", "SecurityError");
      },
    });
    try {
      expect(() => start()).not.toThrow();
      await settle();
      expect($("#spoil-toggle").checked).toBe(false);
      await toggle(true);
      expect(readable()).not.toContain(HELM);
      expect($$(".spoil-hold")).toHaveLength(4);
      await toggle(false);
      expect(readable()).toContain(HELM);
    } finally {
      Object.defineProperty(window, "localStorage", original);
    }
  });

  it("follows the setting of another tab: a change of the key in the storage turns the filter on or off here, and a change of another key does nothing", async () => {
    start();
    expect($("#spoil-toggle").checked).toBe(false);
    window.localStorage.setItem("another-key", "1");
    window.dispatchEvent(new window.StorageEvent("storage", { key: "another-key", newValue: "1" }));
    await settle();
    expect($("#spoil-toggle").checked).toBe(false);
    window.localStorage.setItem(SPOIL_KEY, "1");
    window.dispatchEvent(new window.StorageEvent("storage", { key: SPOIL_KEY, newValue: "1" }));
    await settle();
    expect($("#spoil-toggle").checked).toBe(true);
    expect(document.documentElement.hasAttribute("data-spoil")).toBe(true);
    expect(readable()).not.toContain(HELM);
    window.localStorage.removeItem(SPOIL_KEY);
    window.dispatchEvent(new window.StorageEvent("storage", { key: SPOIL_KEY, newValue: null }));
    await settle();
    expect($("#spoil-toggle").checked).toBe(false);
    expect(document.documentElement.hasAttribute("data-spoil")).toBe(false);
    expect(readable()).toContain(HELM);
    window.localStorage.setItem(SPOIL_KEY, "1");
    window.dispatchEvent(new window.StorageEvent("storage", { key: null, newValue: null })); // (the whole storage cleared or changed: read again)
    await settle();
    expect($("#spoil-toggle").checked).toBe(true);
  });

  it("tells what asked to be told when the filter turns on or off, by the switch, by another tab and by a page that comes back from the cache, and not when nothing changes", async () => {
    start();
    const told = vi.fn(() => spoil.active());
    spoil.onChange(told);
    await toggle(true);
    expect(told).toHaveBeenLastCalledWith();
    expect(told).toHaveReturnedWith(true);
    await toggle(false);
    expect(told).toHaveReturnedWith(false);
    expect(told).toHaveBeenCalledTimes(2);
    window.localStorage.setItem(SPOIL_KEY, "1");
    window.dispatchEvent(new window.StorageEvent("storage", { key: SPOIL_KEY, newValue: "1" }));
    await settle();
    expect(told).toHaveBeenCalledTimes(3);
    expect(told).toHaveLastReturnedWith(true);
    window.localStorage.removeItem(SPOIL_KEY);
    window.dispatchEvent(new window.PageTransitionEvent("pageshow", { persisted: true }));
    await settle();
    expect(told).toHaveBeenCalledTimes(4);
    expect(told).toHaveLastReturnedWith(false);
    window.dispatchEvent(new window.StorageEvent("storage", { key: "another-key", newValue: "1" }));
    window.dispatchEvent(new window.PageTransitionEvent("pageshow", { persisted: false }));
    await settle();
    expect(told).toHaveBeenCalledTimes(4);
  });

  it("reads the setting again when a page comes back from the cache of the browser (the Back button), and only then", async () => {
    start();
    window.localStorage.setItem(SPOIL_KEY, "1"); // (the visitor ticked the box on another page, and came Back to this one, which the browser kept as it was)
    window.dispatchEvent(new window.PageTransitionEvent("pageshow", { persisted: false }));
    await settle();
    expect($("#spoil-toggle").checked, "a page that is loaded again reads the setting as it starts, not from this event").toBe(false);
    window.dispatchEvent(new window.PageTransitionEvent("pageshow", { persisted: true }));
    await settle();
    expect($("#spoil-toggle").checked).toBe(true);
    expect(document.documentElement.hasAttribute("data-spoil")).toBe(true);
    expect(readable()).not.toContain(HELM);
    window.localStorage.removeItem(SPOIL_KEY);
    window.dispatchEvent(new window.PageTransitionEvent("pageshow", { persisted: true }));
    await settle();
    expect($("#spoil-toggle").checked).toBe(false);
    expect(readable()).toContain(HELM);
  });

  it("keeps a filter that was turned on for the page when the storage cannot be read and the page comes back from the cache", async () => {
    const original = Object.getOwnPropertyDescriptor(window, "localStorage");
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      get() {
        throw new Error("blocked");
      },
    });
    try {
      start();
      await toggle(true);
      window.dispatchEvent(new window.PageTransitionEvent("pageshow", { persisted: true }));
      window.dispatchEvent(new window.StorageEvent("storage", { key: SPOIL_KEY, newValue: null }));
      await settle();
      expect($("#spoil-toggle").checked).toBe(true);
      expect(readable()).not.toContain(HELM);
    } finally {
      Object.defineProperty(window, "localStorage", original);
    }
  });

  it("is in no address, no state of the history and no request but the one get of the list", async () => {
    const before = [window.location.href, window.history.state];
    const calls = [];
    const fetchSpy = start();
    await toggle(true);
    $$(".spoil-hold")[0].querySelector("button").click();
    await settle();
    $("#spoil-all").click();
    await settle();
    await toggle(false);
    expect([window.location.href, window.history.state]).toEqual(before);
    for (const [url, options] of fetchSpy.mock.calls) calls.push([url, options?.method ?? "GET", options?.body ?? null]);
    expect(calls).toEqual([[LIST_PATH, "GET", null]]);
    expect(window.location.href).not.toMatch(/spoil/i);
  });

  it("is named in no script that makes an address, a kit link or a request, and the scripts of the kit link never read it", () => {
    for (const name of ["spoil.js", "spoil-on.js", "spoil-flag.js"]) {
      const text = readFileSync(resolve(STATIC, name), "utf8").split("\n").filter((line) => !/^\s*(\/\/|\*|\/\*)/.test(line)).join("\n");
      for (const word of ["location", "history", "URLSearchParams", "sendBeacon", "XMLHttpRequest", "WebSocket", "document.cookie", "postMessage"]) expect(text, `${name}: ${word}`).not.toContain(word);
      expect([...text.matchAll(/(?<![\w$])fetch\(/g)].length, name).toBe(name === "spoil-on.js" ? 1 : 0);
    }
    for (const name of ["first.js", "input/kitcode.js", "input/kitdecode.js", "input/kitlocation.js", "ui/share.js", "ui/shared-kit.js", "canonical.js", "counter.js", "priorities.js"]) {
      const text = readFileSync(resolve(STATIC, name), "utf8");
      expect(text, name).not.toMatch(/spoil/i);
    }
  });
});

describe("the switch on the home page", () => {
  it("is made by the page script under the picker, as the header's is, and works the same", async () => {
    document.body.innerHTML = `<header class="site-header"><p class="data-strip">Data: 2026-10-14</p></header><main id="main" data-page="home"><section id="picker" hidden><p>Pick</p></section><section id="live"><p>Trios</p></section></main>`;
    start();
    const control = $("#spoil-control");
    expect(control).not.toBe(null);
    expect(control.previousElementSibling).toBe($("#picker"));
    expect(control.hidden).toBe(false);
    expect($("label[for=spoil-toggle]").textContent).toBe("Hide new items (spoilers)");
    await toggle(true);
    expect(document.documentElement.hasAttribute("data-spoil")).toBe(true);
    expect(window.localStorage.getItem(SPOIL_KEY)).toBe("1");
  });

  it("has no switch, and no error, on a page that has no header to put it in (the 404 page has its own script, and never calls this)", () => {
    document.body.innerHTML = `<main id="main" data-page="notfound"><p>Not found</p></main>`;
    expect(() => start()).not.toThrow();
    expect($("#spoil-control")).toBe(null);
  });

  it("is made at the end of the line of the data in the header of a trio page or an item page, a real checkbox that is not ticked, and the button that shows every item is out of sight until some are hidden", () => {
    start();
    const control = $(".site-header .data-strip #spoil-control");
    expect(control).not.toBe(null);
    expect(control.hidden).toBe(false);
    expect($("#spoil-toggle").type).toBe("checkbox");
    expect($("#spoil-toggle").checked).toBe(false);
    expect($("#spoil-all").hidden).toBe(true);
    spoil.turnOff();
    spoil = initSpoil({ document, window }); // (a second start finds the switch and makes no other)
    expect(document.querySelectorAll("#spoil-control")).toHaveLength(1);
  });
});

describe("the place that the button of a placeholder names", () => {
  const SECTIONS = `
<header class="site-header"><p class="data-strip">Data: 2026-10-14</p></header>
<main id="main" data-page="trio" data-release="data-r1">
<section class="weapons" aria-labelledby="weapons-h"><h2 id="weapons-h">Weapons</h2>
<dl class="pairs"><div><dt>Main hand</dt><dd data-new="w2">${PIKE}</dd></div><div><dt>Off hand</dt><dd data-new="w4">${BAND}</dd></div><div class="bow-line"><dt>Range</dt><dd data-new="w5">Crown</dd></div></dl>
<h3>Other setups</h3><ul id="w-others"><li data-new="w2">Two-hander: ${PIKE}</li></ul>
</section>
<details id="robust"><summary>Robust core: picks that hold when the assumptions change</summary><ul id="robust-list"><li data-new="w2">${PIKE} in the main hand</li></ul></details>
<section aria-labelledby="up-h"><h2 id="up-h">Upgrade</h2><div id="steps"><h3>Next step</h3><ol><li data-new="w4">${BAND}</li></ol></div></section>
<h2>Item data</h2><p>Where it was read from</p><table><tbody><tr data-new="w2"><th scope="row"><a href="/item/w2/">${PIKE}</a></th><td>wiki</td></tr></tbody></table>
</main>`;

  it("is the term beside a weapon, the nearest heading above a list or a row, and the part of a summary before its colon", async () => {
    document.body.innerHTML = SECTIONS;
    start();
    await toggle(true);
    const labels = $$(".spoil-hold button").map((button) => button.getAttribute("aria-label"));
    expect(labels).toEqual([
      "Show the new item in Main hand",
      "Show the new item in Off hand",
      "Show the new item in Range",
      "Show the new item in Other setups",
      "Show the new item in Robust core",
      "Show the new item in Next step",
      "Show the new item in Item data",
    ]);
    for (const label of labels) for (const name of [PIKE, BAND, "Crown"]) expect(label).not.toContain(name);
  });

  it("is the place the element says, when it says one", async () => {
    document.body.innerHTML = SECTIONS.replace('<dd data-new="w2">', '<dd data-where="Chest" data-new="w2">');
    start();
    await toggle(true);
    expect($$(".spoil-hold button")[0].getAttribute("aria-label")).toBe("Show the new item in Chest");
  });
});

describe("the pictures that go with an item", () => {
  const visible = (node) => window.getComputedStyle(node).visibility !== "hidden" && shown(node);

  it("hides the picture of the place of a new item with its name (the picture is of its kind of armor or weapon), and keeps the picture of the others", async () => {
    document.body.innerHTML = PAGE.replace('<th scope="row">Head</th>', '<th scope="row"><span class="art art-icon-plate" aria-hidden="true"></span>Head</th>').replace(
      '<th scope="row">Finger 1</th>',
      '<th scope="row"><span class="art art-icon-ring" aria-hidden="true"></span>Finger 1</th>',
    );
    const [head, finger] = $$("#kit-body .art");
    start();
    expect(visible(head), "off").toBe(true);
    await toggle(true);
    expect(visible(head), "on, hidden").toBe(false);
    expect(visible(finger)).toBe(true);
    $("#kit-body .spoil-hold button").click();
    await settle();
    expect(visible(head), "shown").toBe(true);
  });

  it("hides the picture of a row that is drawn until the list has come, and keeps the room it has", async () => {
    document.body.innerHTML = PAGE.replace('<th scope="row">Finger 1</th>', '<th scope="row"><span class="art art-icon-ring" aria-hidden="true"></span>Finger 1</th>').replace(
      "</tbody>",
      '<tr data-item-row="w3"><th scope="row"><span class="art art-icon-plate" aria-hidden="true"></span>Chest</th><td><span class="name" data-f="name">Plain Mail</span></td></tr></tbody>',
    );
    document.documentElement.setAttribute("data-spoil", "");
    expect(visible($("#kit-body [data-item-row] .art")), "held back").toBe(false);
    document.documentElement.removeAttribute("data-spoil");
    start({ list: [] });
    await toggle(true);
    expect(visible($("#kit-body [data-item-row] .art")), "the list has come: the item is not new").toBe(true);
  });

  it("hides the picture before the title of the page of a new item until the item is shown", async () => {
    document.body.innerHTML = `<header class="site-header"><p class="data-strip">Data: 2026-10-14</p></header><main id="main" data-page="item" data-new-page="w1"><h1><span class="art art-icon-plate" aria-hidden="true"></span><span data-new="w1">${HELM}</span></h1><dl><div><dt>Slot</dt><dd>Head</dd></div></dl></main>`;
    start();
    await toggle(true);
    expect(visible($("h1 .art"))).toBe(false);
    $("h1 .spoil-hold button").click();
    await settle();
    expect(visible($("h1 .art"))).toBe(true);
  });
});
