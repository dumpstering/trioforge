// The detail of the kits that wear an item, on the page of the item: which trios, in which builds and tiers, and how far behind the pick the item is where it is a runner-up.
//
// The page has the counts by build and tier in its markup (a table for the kits that wear the item and one for the kits that have it as a runner-up) and, under them, a details element that is empty but for a status line.
// When the visitor opens it the page script loads this module, which fetches the file of the item, `data/item/<key>.json` (one request, a GET, made when the detail is opened and not before; it names no trio of the visitor's),
// checks it and draws the lists. If the visitor has kept a trio (trio-flag.js, the same setting as the zone pages), what the file says of that trio is the first line.
// The list is in no live region (a screen reader would read all of it, up to 700 trios): the status line, `#use-status`, says loading, failure, that the list is there and that all of it is, and nothing else. A button that is
// pressed and goes (Show all) leaves the focus on the first thing it added.

import { readTrio, storageOf } from "../trio-flag.js";
import { DataUpdated, cellsText, gapWords, parseUse, trioName } from "./my-trio.js";

/** How many trios a list draws before it offers the rest behind a button. */
export const SHOWN = 30;

export const WORDS = {
  loading: "Loading the list...",
  listed: (worn, runner) => `Listed below: best in slot for ${count(worn)}, runner-up for ${count(runner)}.`,
  shown: (total) => `All ${total.toLocaleString("en-US")} trios are listed.`,
  stale: "The site was published again while this page was open. Reload the page to see the list.",
  failed: "The list could not be loaded. Reload the page to try again.",
  worn: (count) => `Best in slot for ${count.toLocaleString("en-US")} trio${count === 1 ? "" : "s"}`,
  runner: (count) => `Runner-up for ${count.toLocaleString("en-US")} trio${count === 1 ? "" : "s"}`,
  all: (count) => `Show all ${count.toLocaleString("en-US")} trios`,
  mineWorn: (name, text) => `Your trio, ${name}: best in slot in ${text}.`,
  mineRunner: (name, text, gap) => `Your trio, ${name}: a runner-up in ${text} (${gap}).`,
  mineNone: (name) => `Your trio, ${name}: no published kit of it wears this or has it as a runner-up.`,
};

const count = (number) => `${number.toLocaleString("en-US")} trio${number === 1 ? "" : "s"}`;

function el(doc, tag, className, text) {
  const node = doc.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/** A list of trios: the first SHOWN, each a link to its page with what it says after it, and a button for the rest (`say` is what the status line is told when it is pressed). */
function list(doc, rows, say) {
  const ul = el(doc, "ul", "plain use-list");
  const draw = (row) => {
    const li = el(doc, "li");
    const link = el(doc, "a", "", trioName(row.code));
    link.setAttribute("href", `/trio/${row.code}/`);
    li.append(link, el(doc, "span", "meta", row.text));
    return li;
  };
  rows.slice(0, SHOWN).forEach((row) => ul.append(draw(row)));
  const wrap = el(doc, "div");
  wrap.append(ul);
  if (rows.length > SHOWN) {
    const more = el(doc, "button", "btn-quiet", WORDS.all(rows.length));
    more.type = "button";
    more.addEventListener("click", () => {
      const first = draw(rows[SHOWN]);
      ul.append(first, ...rows.slice(SHOWN + 1).map(draw));
      more.remove();
      first.querySelector("a").focus(); // (the button that had the focus is gone: it goes to the first trio that was added)
      say(WORDS.shown(rows.length));
    });
    wrap.append(more);
  }
  return wrap;
}

/** Draw the file of the item into `body`: the line for the visitor's trio (when it has one), then the trios that wear the item, then the trios that have it as a runner-up. `status` is the status line, or null. */
export function drawUse(doc, body, file, mine, status = null) {
  const say = (text) => {
    if (status !== null) status.textContent = text;
  };
  body.replaceChildren();
  if (mine !== null) {
    const found = file.trios.find((trio) => trio.code === mine);
    const name = trioName(mine);
    let words = WORDS.mineNone(name);
    if (found && found.worn.length > 0) words = WORDS.mineWorn(name, cellsText(found.worn, file));
    else if (found && found.runner.length > 0) words = WORDS.mineRunner(name, cellsText(found.runner.map((pair) => pair[0]), file), gapWords(found.runner.map((pair) => pair[1])));
    body.append(el(doc, "p", "mine-line", words));
  }
  const worn = file.trios.filter((trio) => trio.worn.length > 0).map((trio) => ({ code: trio.code, text: cellsText(trio.worn, file) }));
  const runner = file.trios
    .filter((trio) => trio.worn.length === 0 && trio.runner.length > 0)
    .map((trio) => ({ code: trio.code, text: `${cellsText(trio.runner.map((pair) => pair[0]), file)} (${gapWords(trio.runner.map((pair) => pair[1]))})` }));
  if (worn.length > 0) body.append(el(doc, "h3", "", WORDS.worn(worn.length)), list(doc, worn, say));
  if (runner.length > 0) body.append(el(doc, "h3", "", WORDS.runner(runner.length)), list(doc, runner, say));
  say(WORDS.listed(worn.length, runner.length));
}

/** Fetch the file of the item and draw it. `env.document`, `env.window` and `env.fetch` are the page's. */
export async function initUse({ document: doc, window: win, fetch: fetchJson }) {
  const more = doc.getElementById("use-more");
  const body = doc.getElementById("use-body");
  const status = doc.getElementById("use-status");
  const main = doc.getElementById("main");
  if (!more || !body || !main) return;
  const say = (text) => {
    if (status !== null) status.textContent = text;
  };
  const address = more.getAttribute("data-src") ?? "";
  const key = /^\/data\/item\/([^/]+)\.json$/.exec(address)?.[1];
  if (!key) return;
  body.replaceChildren(); // (what the page says for a browser that runs no script goes)
  say(WORDS.loading);
  try {
    const response = await fetchJson(address, { credentials: "same-origin" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const file = parseUse(await response.json(), key, main.dataset.kitsRelease ?? null);
    drawUse(doc, body, file, readTrio(storageOf(win)), status);
  } catch (error) {
    body.replaceChildren();
    say(error instanceof DataUpdated ? WORDS.stale : WORDS.failed);
  }
}
