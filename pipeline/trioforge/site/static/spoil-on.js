// The spoiler filter while it is on: the part of it that hides, in a module of its own that the page script loads only when the filter is on (static/spoil.js, which holds the switch). A visitor who does not turn the
// filter on never loads it. What the stylesheet hides at the first paint needs nothing from here; this makes what the visitor sees in its place and what the page code draws.
//
// What the build marks (the pages keep every word: a search engine and a reader with no script see the page as it is) and what the code that draws a row marks:
//   data-new="<keys>"        an element that names or describes the new items of the keys (a space between): while the filter is on and a key is not shown, the element is out of the page and out of the
//                            accessibility tree (the stylesheet: display none, not only out of sight), and a placeholder stands before it, "New item (hidden)" with a real button "Show"
//   data-new-also="<keys>"   an element that is hidden and shown with one of those and has no placeholder of its own (the stats and the source of a line of which the name has it)
//   data-new-row="<key>"     the row of a table of items (Wear this): its name, deity, source, stats and worn haste are hidden, its slot, tier and arrival stay, and the placeholder stands before its name
//   data-new-page="<key>"    the main element of the page of a new item: the page hides what it says of the item (the facts, the tables, the sources and the credits) and its title, until it is shown
//   data-item, data-item-also, data-item-row
//                            what the code that draws a row says of it: the keys of the items the element names, new or not. This module works out which of them are new (from the list the page asks for) and
//                            sets data-new (data-new-also, data-new-row) to those, so the code that draws a row never reads the list. A row drawn again says its item again, with no key for an empty place.
//   data-where="<place>"     where an item is, for the name of its button ("Show the new item in Chest"); else the button is named by the place of its row, the term beside it or the heading above it
// What the visitor showed is on the page view alone (`data-shown`): it is never kept, and a reload hides it again.
//
// The one request this module makes is a GET of the page's own `data/spoilers.json` (the sorted keys of the new items of the item table and the release they were made for), only by a trio page, only while the filter
// is on, and with no body. A list that cannot be had (or is of another release, or is not in within LIST_WAIT_MS) hides every item that script draws until the visitor shows it or turns the filter off: a list that is
// missing never shows what it should have hidden. This module imports nothing: the page script and a module that is loaded on first use may not share one (the build refuses a bundle that does).

/** Where the list of the new items is, at a fixed address like the list of the pictures of the items. */
export const LIST_PATH = "/data/spoilers.json";
/** How long the page waits for the list: a request that hangs is a list that cannot be had. */
export const LIST_WAIT_MS = 8000;
export const HIDDEN_WORDS = "New item (hidden)";
export const HIDDEN_TITLE = "New item (hidden) | TrioForge";
export const HIDDEN_REPORT = "Problem with the page of a new item";
export const LIST_FAILED = "The list of new items could not be loaded, so every item the page draws stays hidden. Show them one at a time, or turn the filter off.";
const KEY = /^(?:w[1-9][0-9]{0,14}|r[a-z0-9][a-z0-9-]{0,99})$/;
const MAX_KEYS = 50000;
/** The elements that a placeholder is made of the same kind as (a list item among list items, a row among rows), by the name of their tag. */
const HOLD_TAGS = new Map([
  ["LI", "li"],
  ["DD", "dd"],
  ["TR", "tr"],
  ["P", "p"],
]);
/** What the code that draws says of an item, and what this module derives from it for the stylesheet. */
const DERIVED = [
  ["data-item", "data-new"],
  ["data-item-also", "data-new-also"],
  ["data-item-row", "data-new-row"],
];
const MARKS = ["data-new", "data-new-also", "data-new-row"];
const NAME = '[data-f="name"]';

/** The keys of the list the page asked for, or null when it is not a list of this release (the page's own, when it has one). */
export function parseList(parsed, release) {
  if (parsed === null || typeof parsed !== "object" || !Array.isArray(parsed.keys) || parsed.keys.length > MAX_KEYS) return null;
  if (typeof parsed.release !== "string" || (release !== null && release !== undefined && parsed.release !== release)) return null;
  if (!parsed.keys.every((key) => typeof key === "string" && KEY.test(key))) return null;
  return new Set(parsed.keys);
}

const words = (text) => (text ?? "").split(" ").filter(Boolean);
/** The headings that name a place, and the words of one of them (up to a colon, on one line, with no count in brackets at its end: "Your gear (3)"). */
const HEADINGS = /^(?:H[2-6]|SUMMARY)$/;
const termWords = (node) => (node.textContent ?? "").split(":")[0].replace(/\s+/g, " ").replace(/\s*\([^)]*\)\s*$/, "").trim();

/** Set an attribute to a value, or take it off for no value, writing nothing when it is as it should be (a write that changes nothing would still wake the observer). */
function put(node, name, value) {
  if (value === "") {
    if (node.hasAttribute(name)) node.removeAttribute(name);
  } else if (node.getAttribute(name) !== value) node.setAttribute(name, value);
}

/**
 * The filter, for the page of `document`. `all`, `note` and `box` are the button that shows every new item, the line for what could not be done and the checkbox of the switch (the switch is the page script's).
 * Returns {on, off, hides, reveal, isNew, show, showAll, refresh, state}: `on` and `off` are what turning the filter on and off do here (the page script marks the page itself).
 */
export function createFilter({ document: doc, window: win, main = null, all = null, note = null, box = null }) {
  const root = doc.documentElement;
  const original = doc.title;
  const needsList = main?.dataset.page === "trio"; // (the other pages are marked by the build alone: nothing on them is drawn by script)
  const state = { on: false, keys: new Set(), unknown: false, showing: new Set(), every: false, observer: null, queued: false, token: 0 };

  const isNew = (key) => state.unknown || state.keys.has(key);
  const shownKeys = (keys) => state.every || keys.every((key) => state.showing.has(key));
  const scope = () => main ?? doc;
  const marked = () => scope().querySelectorAll(MARKS.map((name) => `[${name}]`).join(", "));
  const markOf = (node) => MARKS.find((name) => node.hasAttribute(name));

  /** data-item says which items an element names; data-new says which of them are new. */
  function derive() {
    for (const [from, to] of DERIVED) {
      for (const node of scope().querySelectorAll("[" + from + "]")) put(node, to, words(node.getAttribute(from)).filter(isNew).join(" "));
    }
  }

  function mark(node, keys) {
    if (shownKeys(keys)) {
      if (!node.hasAttribute("data-shown")) node.setAttribute("data-shown", "");
    } else if (node.hasAttribute("data-shown")) node.removeAttribute("data-shown");
  }

  /** `data-shown` is on what the visitor has shown: every key it names is shown. */
  function settle() {
    for (const node of marked()) mark(node, words(node.getAttribute(markOf(node))));
    const page = main?.getAttribute("data-new-page");
    if (page) mark(main, [page]);
  }

  /** Where the placeholder of a marked element stands: before the element itself, and before the name of a row. */
  const anchorOf = (node) => (node.hasAttribute("data-new-row") ? node.querySelector(NAME) : node);

  /**
   * Where an item is, for the name of the button that shows it, and never its name: said by the element; else the place of the row of a kit or of the runner-ups that it is in (a row of the sources
   * has its item's name there: never); else the term beside a weapon (Main hand); else the heading above it (the nearest one above the element or above what holds it, a summary counted, its words
   * before a colon: "Robust core", "Item data"); else nothing, which the page of an item and a page with no heading say.
   */
  function whereOf(node) {
    const said = node.getAttribute("data-where");
    if (said) return said;
    const row = node.hasAttribute("data-new-row") ? node : node.tagName === "TR" ? null : node.closest("#kit-body tr, #runnerups-body tr");
    if (row !== null) return (row.querySelector("th")?.textContent ?? "").trim();
    const term = node.tagName === "DD" ? node.parentElement?.querySelector(":scope > dt") : null;
    if (term) return termWords(term);
    for (let at = node; at !== null && at !== main && at !== doc.body; at = at.parentElement) {
      for (let before = at.previousElementSibling; before !== null; before = before.previousElementSibling) {
        if (HEADINGS.test(before.tagName) && termWords(before) !== "") return termWords(before);
      }
    }
    return "";
  }

  function makeHold(node, anchor) {
    const tag = HOLD_TAGS.get(anchor.tagName) ?? "span";
    const hold = doc.createElement(tag);
    hold.className = "spoil-hold";
    hold.setAttribute("data-hold", node.getAttribute(markOf(node)));
    const inner = tag === "tr" ? doc.createElement("td") : hold;
    if (tag === "tr") inner.colSpan = Math.max(1, node.cells?.length ?? node.children.length);
    const label = doc.createElement("span");
    label.className = "spoil-words";
    label.textContent = HIDDEN_WORDS;
    const button = doc.createElement("button");
    button.type = "button";
    button.className = "btn-quiet spoil-show";
    button.textContent = "Show";
    const where = whereOf(node);
    button.setAttribute("aria-label", where === "" ? "Show the new item" : "Show the new item in " + where);
    button.addEventListener("click", () => show(words(hold.getAttribute("data-hold")), hold));
    inner.append(label, doc.createTextNode(" "), button);
    if (inner !== hold) hold.append(inner);
    return hold;
  }

  /** The marked element that a placeholder before `target` is for, or null: the element itself, or the row whose name it is before. */
  function ownerOf(target) {
    if (target === null) return null;
    if (target.hasAttribute("data-new")) return target;
    const row = target.closest("[data-new-row]");
    return row !== null && anchorOf(row) === target ? row : null;
  }

  /** A placeholder before each element that is hidden and has the place for one, and none where its element is shown or gone. */
  function placeholders() {
    for (const hold of scope().querySelectorAll(".spoil-hold")) {
      const owner = ownerOf(hold.nextElementSibling);
      const fine = owner !== null && !owner.hasAttribute("data-shown") && owner.getAttribute(markOf(owner)) === hold.getAttribute("data-hold");
      if (!fine) hold.remove();
    }
    for (const node of scope().querySelectorAll("[data-new]:not([data-shown]), [data-new-row]:not([data-shown])")) {
      const anchor = anchorOf(node);
      if (anchor !== null && !anchor.previousElementSibling?.classList.contains("spoil-hold")) anchor.before(makeHold(node, anchor));
    }
  }

  const report = doc.getElementById("report-link");
  const reportAddress = report?.getAttribute("href") ?? null;

  /** The link that reports a problem with the page of an item has the item's name in the title of the issue it opens, in its address: while the item is hidden it says "a new item" there. */
  function reportLink(hidden) {
    if (report === null || reportAddress === null) return;
    let wanted = reportAddress;
    if (hidden) {
      try {
        const address = new URL(reportAddress);
        address.searchParams.set("title", HIDDEN_REPORT);
        wanted = address.toString();
      } catch {
        wanted = reportAddress;
      }
    }
    if (report.getAttribute("href") !== wanted) report.setAttribute("href", wanted);
  }

  function title() {
    const key = main?.getAttribute("data-new-page");
    if (!key) return;
    const hidden = state.on && !shownKeys([key]);
    if (hidden && doc.title !== HIDDEN_TITLE) doc.title = HIDDEN_TITLE;
    else if (!hidden && doc.title !== original) doc.title = original;
    reportLink(hidden);
  }

  /** The button that shows every new item is there while some placeholder is. */
  function button() {
    if (all) all.hidden = !scope().querySelector(".spoil-hold");
  }

  function refresh() {
    state.queued = false;
    if (!state.on) return;
    derive();
    settle();
    placeholders();
    button();
    title();
  }

  function queue() {
    if (state.queued || !state.on) return;
    state.queued = true;
    queueMicrotask(refresh);
  }

  /** Show the items of these keys on this page view (what is drawn later is shown too). The focus goes to what was shown, since the button that had it is gone. */
  function show(keys, from = null) {
    const target = from?.nextElementSibling ?? null;
    for (const key of keys) state.showing.add(key);
    refresh();
    const owner = ownerOf(target);
    if (target !== null && owner !== null && owner.hasAttribute("data-shown")) {
      if (!target.hasAttribute("tabindex") && !/^(A|BUTTON|INPUT|SELECT|TEXTAREA|SUMMARY)$/.test(target.tagName)) target.setAttribute("tabindex", "-1");
      target.focus();
    }
  }

  /** Every new item of the page, and of the views the visitor changes to, until the page is left or the filter is turned off. */
  function showAll() {
    state.every = true;
    refresh();
    box?.focus(); // (the button that had the focus is gone)
  }

  /** The keys of the list, or null: the answer of the page's own request, which is not one when it is not a list of this release, and nothing when it does not come within LIST_WAIT_MS. */
  async function ask() {
    let timer;
    const asked = (async () => {
      const response = await win.fetch(LIST_PATH, { credentials: "same-origin" });
      return response.ok ? parseList(await response.json(), main?.dataset.release ?? null) : null;
    })();
    asked.catch(() => {}); // (an answer that comes after the wait is of no use, and no error of it is left unheard)
    try {
      return await Promise.race([asked, new Promise((resolve) => (timer = setTimeout(resolve, LIST_WAIT_MS, null)))]);
    } catch {
      return null;
    } finally {
      clearTimeout(timer);
    }
  }

  async function loadList() {
    const token = ++state.token;
    const keys = await ask();
    if (token !== state.token || !state.on) return; // (turned off, or on again, while it was on its way)
    if (keys === null) {
      state.unknown = true;
      if (note) note.textContent = LIST_FAILED;
      const live = doc.getElementById("announce");
      if (live) live.textContent = LIST_FAILED;
    } else {
      state.keys = keys;
      state.unknown = false;
      if (note) note.textContent = "";
    }
    ready();
  }

  /** The list is in (or known to be missing): what the code drew is sorted out in this one step, so nothing of it shows before it is, and the stylesheet stops holding it back. */
  function ready() {
    derive();
    settle();
    placeholders();
    root.setAttribute("data-spoil-ready", "");
    refresh();
  }

  /** What the build marked needs no list: its placeholders (and the button that shows them all) are made as soon as the filter is on, so that the page does not change when the list comes. */
  function early() {
    settle();
    placeholders();
    button();
    title();
  }

  function on() {
    state.on = true;
    state.every = false;
    state.showing = new Set();
    state.unknown = false;
    state.observer ??= new (win.MutationObserver ?? MutationObserver)(queue);
    state.observer.observe(main ?? doc.body, { childList: true, subtree: true, attributes: true, attributeFilter: DERIVED.map(([from]) => from) });
    early();
    if (needsList) loadList();
    else ready();
  }

  function off() {
    state.on = false;
    state.token++;
    state.observer?.disconnect();
    root.removeAttribute("data-spoil-ready");
    for (const hold of scope().querySelectorAll(".spoil-hold")) hold.remove();
    for (const node of [...scope().querySelectorAll("[data-shown]"), ...(main?.hasAttribute("data-shown") ? [main] : [])]) node.removeAttribute("data-shown");
    if (all) all.hidden = true;
    if (note) note.textContent = "";
    if (doc.title !== original) doc.title = original;
    reportLink(false);
  }

  /** Does the filter keep the item of this key from being shown now (it is on, the item is new, and the visitor has not shown it)? What is announced or labelled with a name asks this, as the page does of what it draws. */
  const hides = (key) => state.on && isNew(key) && !shownKeys([key]);
  /** Show an item without the focus going anywhere (a visitor who added it by its name has seen the name: it is theirs). */
  const reveal = (key) => {
    if (!state.on) return;
    state.showing.add(key);
    queue();
  };
  return { on, off, hides, reveal, isNew, show, showAll, refresh, state };
}
