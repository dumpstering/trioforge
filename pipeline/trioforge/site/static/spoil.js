// The spoiler filter: a visitor who does not want to see the items that are new can hide them, and show them one at a time or all at once.
//
// This file is the part that every page loads: the switch (made here, in the header of the page, or under the picker on the home page, so that no page has it in its markup: it needs this script, and a page without
// script has nothing to hide), the setting, and the loading of the rest. The rest (static/spoil-on.js: the placeholders, the buttons that show an item, the list of the new items that the rows drawn by script need)
// is a module that is loaded the first time the filter is on, and by a visitor who never turns it on, never. The stylesheet hides what the build marked from the first paint (the boot script marks the page before it is
// painted), so nothing shows while that module is on its way.
//
// The setting is `trioforge-spoilers` in local storage (spoil-flag.js), read before the first paint by the boot script. Nothing about it is sent, put in an address or in a kit link, or counted. A page that is
// shown again from the cache of the browser, and a tab that is told by another that the setting changed, read it again and follow it. While the rest is not loaded, the filter says that it keeps every item from being shown.

import { SPOIL_KEY, applySpoilFlag, hearSpoilFlag, readSpoilFlag, writeSpoilFlag } from "./spoil-flag.js";
import { getStorage } from "./theme.js";

/** What is said when the code that hides could not be had (the stylesheet hides what the build marked; nothing can show it until this works). */
export const CODE_FAILED = "The code that shows hidden items could not be loaded, so new items stay hidden. Reload the page, or turn the filter off.";

/** The switch of the filter: a checkbox, a button that shows every new item of the page while some are hidden, and a line for what could not be done (also said through the page's own live region: a page has two, and no more). */
function makeControl(doc, tag) {
  const control = doc.createElement(tag);
  control.className = "spoil-control";
  control.id = "spoil-control";
  const opt = doc.createElement("span");
  opt.className = "opt";
  const box = doc.createElement("input");
  box.type = "checkbox";
  box.id = "spoil-toggle";
  const label = doc.createElement("label");
  label.htmlFor = "spoil-toggle";
  const more = doc.createElement("span"); // (the last words of the label: on a phone, where the header has room for the shorter label only, the stylesheet keeps them for a screen reader alone)
  more.className = "spoil-more";
  more.textContent = " (spoilers)";
  label.append("Hide new items", more);
  opt.append(box, label);
  const all = doc.createElement("button");
  all.type = "button";
  all.id = "spoil-all";
  all.className = "btn-quiet";
  all.hidden = true;
  all.textContent = "Show all new items";
  const note = doc.createElement("span");
  note.id = "spoil-note";
  note.className = "spoil-note";
  control.append(opt, doc.createTextNode(" "), all, doc.createTextNode(" "), note);
  return control;
}

/** Put the switch where the page has room for it: at the end of the line of the header that says the data and the patch (a phone has the room on that line, so that the header is no taller and the page does not move
 * when this runs; the checkbox is as small as a target may be), or, on the home page, under the picker. A page with neither has none. */
function putControl(doc, main) {
  const found = doc.getElementById("spoil-control");
  if (found) return found;
  const picker = main?.dataset.page === "home" ? doc.getElementById("picker") : null;
  const strip = picker === null ? doc.querySelector(".site-header .data-strip") : null;
  if (picker === null && strip === null) return null;
  const control = makeControl(doc, picker === null ? "span" : "div");
  if (picker !== null) picker.after(control);
  else strip.append(" ", control);
  return control;
}

/**
 * Start the filter on the page. `env.load` gives the module that hides (default: the one beside this file, by a dynamic import). Returns `{hides, reveal, active, loaded, turnOn, turnOff, onChange}`: the sections of the page ask
 * `hides(key)` whether an item may be named (while the module is not loaded, none may), tell `reveal(key)` of an item that the visitor named, and ask `active()` whether the filter is on at all; `loaded()` is the
 * promise of the module for the filter as it is now (it is there when the filter is off too). `onChange(listener)` has `listener()` called whenever the filter turns on or off, however it came to (the switch, the storage
 * event of another tab, a page that comes back from the cache): a section that draws names by script (the page of the search) draws them again then, and does not wait for an event of the checkbox, which a script
 * that ticks the box never makes.
 */
export function initSpoil(env = {}) {
  const doc = env.document ?? document;
  const win = env.window ?? window;
  const main = doc.getElementById("main");
  const control = putControl(doc, main);
  const box = doc.getElementById("spoil-toggle");
  const all = doc.getElementById("spoil-all");
  const note = doc.getElementById("spoil-note");
  const storage = getStorage(win);
  const load = env.load ?? (() => import("./spoil-on.js"));
  const state = { on: false, filter: null, token: 0, named: new Set(), ready: Promise.resolve() };
  const told = []; // (what asked to be told when the filter turns on or off, by whatever made it: the switch, another tab, a page that comes back from the cache)
  const tell = () => told.forEach((listener) => listener());

  /** Said when the module that hides could not be had: in the line of the switch and through the page's own live region. */
  function failed() {
    if (note) note.textContent = CODE_FAILED;
    const live = doc.getElementById("announce");
    if (live) live.textContent = CODE_FAILED;
  }

  /** Load the module (once) and turn what it does on, unless the filter was turned off meanwhile. */
  async function start() {
    const mine = ++state.token;
    let made = state.filter;
    try {
      const module = made === null ? await load() : null;
      if (mine !== state.token || !state.on) return;
      made ??= state.filter = module.createFilter({ document: doc, window: win, main, all, note, box });
    } catch {
      if (mine === state.token && state.on) failed();
      return;
    }
    made.on();
    for (const key of state.named) made.reveal(key); // (items the visitor named while the module was on its way)
    state.named.clear();
  }

  function turnOn() {
    state.on = true;
    state.named.clear();
    applySpoilFlag(doc, true);
    state.ready = start();
    tell();
    return state.ready;
  }

  function turnOff() {
    state.on = false;
    state.token++;
    state.named.clear();
    state.filter?.off();
    applySpoilFlag(doc, false);
    if (all) all.hidden = true;
    if (note) note.textContent = "";
    tell();
  }

  /** Does the filter keep the item of this key from being shown now? While the module is on its way, it keeps every one. */
  const hides = (key) => state.on && (state.filter === null || state.filter.hides(key));
  /** Show an item without the focus going anywhere (a visitor who added it by its name has seen the name: it is theirs). */
  const reveal = (key) => {
    if (!state.on) return;
    if (state.filter === null) state.named.add(key);
    else state.filter.reveal(key);
  };

  if (box) {
    box.checked = readSpoilFlag(storage);
    box.addEventListener("change", () => {
      writeSpoilFlag(storage, box.checked);
      if (box.checked) turnOn();
      else turnOff();
    });
  }
  if (all) all.addEventListener("click", () => state.filter?.showAll());
  if (control) control.hidden = false;
  if (box?.checked) turnOn();

  /**
   * What the storage says now is what the visitor chose last, in this tab or in another: a tab that is told so (the storage event, for the key or for the whole storage) and a page that comes back from the
   * cache of the browser (the Back button shows it as it was left) read it again and follow it. A storage that cannot be read says nothing, and the filter stays as the page has it.
   */
  function follow() {
    if (!box?.isConnected) return;
    const stored = hearSpoilFlag(storage);
    if (stored === null || box.checked === stored) return;
    box.checked = stored;
    if (stored) turnOn();
    else turnOff();
  }
  win.addEventListener("storage", (event) => {
    if (event.key === null || event.key === SPOIL_KEY) follow();
  });
  win.addEventListener("pageshow", (event) => {
    if (event.persisted) follow();
  });
  return { hides, reveal, active: () => state.on, loaded: () => state.ready, turnOn, turnOff, onChange: (listener) => told.push(listener) };
}
