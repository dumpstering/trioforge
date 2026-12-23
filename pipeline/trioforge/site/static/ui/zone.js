// The control For my trio of a zone page: the visitor says which three classes they play, and the items of the zone that the best kits of that trio wear, or have as a runner-up, are marked with the build and the tier.
//
// The page has the control in its markup, switched off (it needs this script); this turns it on. The three classes are kept as the code of the trio under `trioforge-trio` in local storage (trio-flag.js) and nowhere
// else, so that the next zone page has the trio already chosen. What the marks say is read from the file of the trio, `data/<trio>/marks.json`, which the build makes from the published kits (reverse.py); one request
// for it, a GET to this site, when a trio is chosen and when a page starts with one kept: the code of the trio is in the address of that request (as it is when the page of the trio is opened), and nothing else is sent,
// which the About page says. A row that some kit names has an empty line in the markup (`.mine`) for its mark, and the stylesheet keeps the line free from the first
// paint for a visitor who has a trio, so the marks do not move the page when they come. A mark is text of the row, which wraps: nothing of it is only in a title (a phone shows none).

import { applyTrioFlag, readTrio, storageOf, writeTrio } from "../trio-flag.js";
import { DataUpdated, cellsText, classesOf, gapWords, parseMarks, trioCodeOf, trioName } from "./my-trio.js";

const ITEM_HREF = /^\/item\/([^/]+)\/$/;

export const WORDS = {
  loading: (name) => `Looking for the best kits of ${name}...`,
  none: "No kits are published for this trio.",
  stale: "The site was published again while this page was open. Reload the page to see the kits of your trio.",
  failed: "The kits of this trio could not be loaded. Choose the classes again to try once more.",
  same: "Choose three different classes.",
  summary: (name, worn, runner) => `For ${name}: ${count(worn, "item")} here ${worn === 1 ? "is" : "are"} in its best kits and ${count(runner, "item")} ${runner === 1 ? "is" : "are"} a runner-up.`,
};

function count(number, noun) {
  return `${number.toLocaleString("en-US")} ${noun}${number === 1 ? "" : "s"}`;
}

/** The rows of the page that an item can be marked on: the key of the item (from the address of its link) and the line kept for its mark. */
function rowsOf(main) {
  const found = [];
  for (const li of main.querySelectorAll(".zone-items > li")) {
    const link = li.querySelector("a[href]");
    const key = link === null ? null : (ITEM_HREF.exec(link.getAttribute("href") ?? "") ?? [])[1];
    if (key) found.push({ key, slot: li.querySelector(".mine") });
  }
  return found;
}

function span(doc, className, text) {
  const node = doc.createElement("span");
  node.className = className;
  node.textContent = text;
  return node;
}

/** What a mark says: the builds and tiers that wear the item, and the ones that have it as a runner-up with how far behind the closest of them is (or, for an item that needs a deity and beats the pick, how far ahead). */
export function markWords(entry, file) {
  const parts = [];
  if (entry.worn.length > 0) parts.push(["mine-best", `Best kit: ${cellsText(entry.worn, file)}.`]);
  if (entry.runner.length > 0) {
    parts.push(["mine-next", `Runner-up: ${cellsText(entry.runner.map((pair) => pair[0]), file)} (${gapWords(entry.runner.map((pair) => pair[1]), true)}).`]);
  }
  return parts;
}

/**
 * Turn the control on. `env.document`, `env.window` and `env.fetch` are the page's. Returns `{choose, clear}` (what a choice of the three classes and the Clear button do), or null when the page has no control.
 */
export function initZone({ document: doc, window: win, fetch: fetchJson }) {
  const main = doc.getElementById("main");
  const selects = [1, 2, 3].map((number) => doc.getElementById(`mine-c${number}`));
  const clear = doc.getElementById("mine-clear");
  const status = doc.getElementById("mine-status");
  if (!main || !status || !clear || selects.some((select) => select === null)) return null;
  const release = main.dataset.kitsRelease ?? null; // (the data release the page was made for, which the file of a trio is held to: no page that has no call of the service says `data-release`)
  const storage = storageOf(win);
  const rows = rowsOf(main);
  const files = new Map(); // the code of a trio -> the promise of its file
  let token = 0;

  function load(code) {
    if (!files.has(code)) {
      const asked = fetchJson(`/data/${code}/marks.json`, { credentials: "same-origin" }).then(async (response) => {
        if (response.status === 404) return null;
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return parseMarks(await response.json(), code, release);
      });
      asked.catch(() => files.delete(code)); // (a failure is asked again the next time)
      files.set(code, asked);
    }
    return files.get(code);
  }

  function unmark() {
    for (const { slot } of rows) {
      if (slot === null) continue;
      slot.replaceChildren();
      slot.classList.remove("on");
    }
  }

  function mark(file, name) {
    const worn = new Set(); // (an item is under each creature that drops it, in more than one row: it is counted once)
    const runner = new Set();
    for (const { key, slot } of rows) {
      const entry = file.items.get(key);
      if (slot === null) continue;
      slot.replaceChildren();
      slot.classList.add("on");
      if (!entry) continue;
      const parts = markWords(entry, file);
      parts.forEach(([className, text], at) => slot.append(...(at > 0 ? [doc.createTextNode(" ")] : []), span(doc, className, text)));
      if (entry.worn.length > 0) worn.add(key);
      else if (entry.runner.length > 0) runner.add(key);
    }
    status.textContent = WORDS.summary(name, worn.size, runner.size);
  }

  async function show(code) {
    const mine = ++token;
    const name = trioName(code);
    status.textContent = WORDS.loading(name);
    applyTrioFlag(doc, code);
    let file;
    try {
      file = await load(code);
    } catch (error) {
      if (mine !== token) return;
      unmark();
      status.textContent = error instanceof DataUpdated ? WORDS.stale : WORDS.failed;
      return;
    }
    if (mine !== token) return; // (another choice was made while this one was on its way)
    if (file === null) {
      unmark();
      status.textContent = WORDS.none;
      return;
    }
    mark(file, name);
  }

  function choose() {
    const chosen = selects.map((select) => select.value).filter(Boolean);
    token += 1;
    if (chosen.length < 3) {
      unmark();
      status.textContent = "";
      return;
    }
    const code = trioCodeOf(chosen);
    if (code === null) {
      unmark();
      status.textContent = WORDS.same;
      return;
    }
    writeTrio(storage, code);
    return show(code);
  }

  function reset() {
    token += 1;
    for (const select of selects) select.value = "";
    writeTrio(storage, null);
    applyTrioFlag(doc, null);
    unmark();
    status.textContent = "";
  }

  for (const select of selects) {
    select.disabled = false;
    select.addEventListener("change", choose);
  }
  clear.disabled = false;
  clear.addEventListener("click", () => {
    reset();
    selects[0].focus();
  });
  const kept = readTrio(storage);
  const classes = kept === null ? null : classesOf(kept);
  if (classes !== null) {
    classes.forEach((code, at) => (selects[at].value = code));
    show(kept);
  } else if (kept !== null) {
    writeTrio(storage, null);
    applyTrioFlag(doc, null); // (the boot script marked the page for anything that has the shape of a code, and the lines it keeps for marks would stay blank)
  }
  return { choose, clear: reset };
}
