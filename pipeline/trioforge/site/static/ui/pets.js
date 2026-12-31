// The section Pet gear of a trio page: the code the page loads the first time the section is opened, and not in the first load.
//
//   initPets(section, env) -> {ready(), destroy()}
//
// `section` is the details element #pets the page is made with (a summary, a status line #pets-status and an empty #pets-body). `env` is what the page script gives it:
//   doc, fetch(url, init)        the document and the page's fetch (it asks for the one file below and nothing else)
//   url                          the address of the trio's file (`data-pets` of the section: /data/<trio>/pets.json, made by the site build: trioforge/site/petgear.py says what is in it)
//   release                      the data release the page was built for: a file of another release is not used
//   view()                       the view the page shows: {tier}. The weapons are those of that tier, and they follow it when it changes
//   onView(callback)             says when the view the page shows has changed; returns a function that stops it
//   announce(text), onUpdated(), reload()   a live region (for a failure; a change of the tier is said by the page itself), what to do when the file is of another release than the page's, and a reload
//
// What it shows, in plain words and with no claim about damage per second: how many pets the trio has out at once and that one set of gear is shared by all of them, who can use what, the pet inventory
// slots (the wiki's figure), the best main hand, off hand and two-hander that every pet of the trio can use at the tier the page shows, each with its ratio of damage to delay, where it comes from and a link to
// its page, and an easier one where the best is a raid drop; one worn haste item; and what is not settled. The numbers and the words are the file's (the site build made them, with the tier rules of the
// pages of the items); this code lays them out. A row names its item by `data-item`, as every row the page draws does, so that the spoiler filter hides a new item here as it does elsewhere.
//
// Everything is text (textContent, never markup). The section adds nothing to the stylesheet every page loads: it uses the page's own classes. This file imports nothing: the page script and a chunk
// that is loaded on first use may not share a module (the build refuses a bundle that does).

/** What a file's address looks like (the page code asks for no other). */
const FILE = /^\/data\/[a-z]{3}-[a-z]{3}-[a-z]{3}\/pets\.json$/;
/** What the key of an item may be (the one pattern of an item key: a link to its page is never made of anything else). */
const ITEM_KEY = /^(?:w[1-9][0-9]{0,14}|r[a-z0-9][a-z0-9-]{0,99})$/;
const RATIO = /^[0-9]{1,5}\.[0-9]{2}$/;
const ITEM_BASE = "/item/";
const MOST_TEXT = 600;
const MOST_NAME = 200;
const MOST_ROWS = 12;
const MOST_TIER = 11;
/** The label of each row of the weapons, by the row code of the file (trioforge/site/petgear.py ROW_LABELS). */
const LABELS = { m: "Main hand", o: "Off hand", t: "Two-hander", em: "Easier to get, main hand", eo: "Easier to get, off hand", et: "Easier to get, two-hander" };
const LOADING = "Loading pet gear…";
const NOT_LOADED = "Couldn't load pet gear.";
const UPDATED = "Data updated, reload the page to see this section.";
const NO_WEAPONS = "No weapon that every pet of this trio can use is listed.";
const NO_HASTE = "No worn item with haste that every pet of this trio can use is listed.";
const NO_TIER = "Pet gear is not listed for this tier.";
const HASTE_HEAD = "Worn haste item every pet can use";
const UNSETTLED_HEAD = "What is not settled";
const RULES_NOTE = "Where these facts come from and how sure each one is:";
const RULES_LINK = "the Pet gear rules";

class Failure extends Error {}
class Updated extends Error {}

const isText = (value, most = MOST_TEXT) => typeof value === "string" && value.length <= most;
const isCount = (value, most) => Number.isInteger(value) && value >= 0 && value <= most;

/**
 * The file as the page reads it, or a Failure that says what is wrong: the version, the data release (a file of another release is an Updated), the words, the tiers, and for each tier the rows of
 * the weapons and the haste item, every one naming an item of the file's own list by a key that a link can be made of. Nothing the file holds is trusted for its shape.
 */
export function parsePets(document, release = null) {
  if (document === null || typeof document !== "object" || Array.isArray(document) || document.v !== 1) throw new Failure("not a file of this version");
  if (release !== null && release !== undefined && document.release !== release) throw new Updated();
  const lines = document.lines;
  if (lines === null || typeof lines !== "object") throw new Failure("no words");
  for (const name of ["count", "who", "slots", "ratio", "haste", "caveats"]) if (!isText(lines[name])) throw new Failure(`no ${name} line`);
  if (!Array.isArray(lines.kinds) || lines.kinds.length > 12 || !lines.kinds.every((line) => isText(line))) throw new Failure("no kinds of pet");
  const items = new Map();
  if (document.items === null || typeof document.items !== "object" || Array.isArray(document.items)) throw new Failure("no items");
  for (const [key, entry] of Object.entries(document.items)) {
    if (!ITEM_KEY.test(key) || !Array.isArray(entry) || entry.length !== 2 || !isText(entry[0], MOST_NAME) || entry[0] === "" || !isText(entry[1], MOST_NAME)) throw new Failure("an item is not what the site writes");
    items.set(key, { name: entry[0], where: entry[1] });
  }
  if (!Array.isArray(document.tiers) || !document.tiers.every((tier) => isCount(tier, MOST_TIER))) throw new Failure("no tiers");
  const weapons = new Map();
  const haste = new Map();
  for (const tier of document.tiers) {
    const rows = document.weapons?.[String(tier)];
    if (!Array.isArray(rows) || rows.length > MOST_ROWS) throw new Failure("no weapons for a tier");
    for (const row of rows) {
      if (!Array.isArray(row) || row.length !== 5) throw new Failure("a weapon is not what the site writes");
      const [code, key, damage, delay, ratio] = row;
      if (!Object.hasOwn(LABELS, code) || !items.has(key) || !isCount(damage, 99999) || damage < 1 || !isCount(delay, 99999) || delay < 1 || !RATIO.test(ratio)) throw new Failure("a weapon is not what the site writes");
    }
    weapons.set(tier, rows.map(([code, key, damage, delay, ratio]) => ({ code, key, damage, delay, ratio })));
    const found = document.haste?.[String(tier)];
    if (found !== undefined) {
      if (!Array.isArray(found) || found.length !== 2 || !items.has(found[0]) || !isCount(found[1], 999) || found[1] < 1) throw new Failure("a haste item is not what the site writes");
      haste.set(tier, { key: found[0], percent: found[1] });
    }
  }
  return { lines, items, tiers: document.tiers, weapons, haste };
}

export function initPets(section, env) {
  const { doc } = env;
  const body = section.querySelector("#pets-body");
  const status = section.querySelector("#pets-status");
  if (!body || !FILE.test(env.url ?? "")) return null;
  let file = null; // what parsePets made of the file, once it is loaded
  let shown = null; // the tier that is drawn
  let loading = null;
  let stopped = false;
  status?.setAttribute("tabindex", "-1"); // (so that it can hold the focus while a button that had it is made again)

  const make = (tag, text, className) => {
    const node = doc.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  };
  const tierNow = () => {
    const tier = env.view?.()?.tier;
    return Number.isInteger(tier) ? tier : null;
  };

  /** Whether the focus is in the status line (on its button, or on the line itself): a visitor who pressed Try again has it there, and one who went elsewhere has not. */
  const holdsFocus = () => status !== null && doc.activeElement !== null && (status === doc.activeElement || status.contains(doc.activeElement));

  /** The line under the summary; with a button when there is something to try again. The focus is kept where the visitor had it: the button that is pressed is made again, so it goes to the line, and to the new button when the try fails. */
  function say(text, retry = null, spoken = false) {
    if (spoken && text && section.open) env.announce?.(text);
    if (!status) return;
    const held = holdsFocus();
    status.replaceChildren();
    status.hidden = !text;
    if (!text) return;
    status.append(text);
    let button = null;
    if (retry) {
      button = make("button", retry.label, "btn");
      button.type = "button";
      button.addEventListener("click", retry.run);
      status.append(" ", button);
    }
    if (held) (button ?? status).focus();
  }

  /** A name that is a link to the page of the item, in an element that says which item it names for the spoiler filter. */
  function named(node, key, entry) {
    node.setAttribute("data-item", key);
    const link = make("a", entry.name);
    link.setAttribute("href", ITEM_BASE + key + "/");
    return link;
  }

  function weaponRow(row, entry, mainKey) {
    const item = make("li");
    const again = row.code === "o" && row.key === mainKey ? " (a second copy)" : "";
    item.append(make("strong", LABELS[row.code] + ":"), " ", named(item, row.key, entry), `${again}, ratio ${row.ratio} (damage ${row.damage}, delay ${row.delay}).${entry.where ? " " + entry.where + "." : ""}`);
    return item;
  }

  function paint(tier) {
    const { lines, items } = file;
    const weapons = file.weapons.get(tier);
    const kinds = make("ul", undefined, "plain");
    for (const line of lines.kinds) kinds.append(make("li", line));
    const parts = [make("p", lines.count), make("p", lines.who), kinds, make("p", lines.slots), make("h3", `Weapons every pet can use, at +${tier}`), make("p", lines.ratio, "note")];
    if (weapons === undefined) parts.push(make("p", NO_TIER));
    else if (weapons.length === 0) parts.push(make("p", NO_WEAPONS));
    else {
      const list = make("ul", undefined, "plain");
      const main = weapons.find((row) => row.code === "m");
      for (const row of weapons) list.append(weaponRow(row, items.get(row.key), main?.key ?? null));
      parts.push(list);
    }
    parts.push(make("h3", HASTE_HEAD));
    const found = file.haste.get(tier);
    if (found === undefined) parts.push(make("p", weapons === undefined ? NO_TIER : NO_HASTE));
    else {
      const entry = items.get(found.key);
      const paragraph = make("p");
      paragraph.append(named(paragraph, found.key, entry), `, ${found.percent}% haste at +${tier}.${entry.where ? " " + entry.where + "." : ""}`);
      parts.push(paragraph);
    }
    parts.push(make("p", lines.haste, "note"), make("h3", UNSETTLED_HEAD), make("p", lines.caveats, "note"));
    const rules = make("p", `${RULES_NOTE} `, "note");
    const link = make("a", RULES_LINK);
    link.setAttribute("href", "/rules/#pets-rules");
    rules.append(link, ".");
    parts.push(rules);
    body.replaceChildren(...parts);
    shown = tier;
  }

  /** Draw the file for the tier the page shows (nothing before the file is in, and nothing again for a tier that is drawn). The page says aloud what a change of the tier made of its view, and this follows it as the
   * other sections do, with nothing of its own to say: a second sentence in the same live region would only cut the first short. */
  function sync() {
    if (file === null || stopped) return;
    const tier = tierNow();
    if (tier === null || tier === shown) return;
    paint(tier);
  }

  async function getJson() {
    const response = await env.fetch(env.url, { credentials: "same-origin" });
    if (!response.ok) throw new Failure(`HTTP ${response.status}`);
    return response.json();
  }

  function load() {
    loading ??= (async () => {
      say(LOADING);
      try {
        file = parsePets(await getJson(), env.release ?? null);
      } catch (error) {
        loading = null;
        if (stopped) return;
        if (error instanceof Updated) {
          env.onUpdated?.();
          say(UPDATED, { label: "Reload", run: () => env.reload?.() }, true);
        } else say(NOT_LOADED, { label: "Try again", run: () => load() }, true);
        return;
      }
      if (stopped) return;
      const refocus = holdsFocus(); // (a visitor who pressed Try again: the line goes, and the focus goes to the weapons)
      say("");
      shown = null;
      sync();
      const heading = refocus ? body.querySelector("h3") : null;
      heading?.setAttribute("tabindex", "-1");
      heading?.focus();
    })();
    return loading;
  }

  const off = env.onView?.(() => sync()) ?? (() => {});
  load();
  return {
    ready: () => loading ?? Promise.resolve(),
    destroy() {
      stopped = true;
      off();
    },
  };
}
