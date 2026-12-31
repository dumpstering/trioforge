// The matcher of the search of the whole site: what the index file (data/search.json, made by pipeline/trioforge/site/search.py) holds, made ready to ask, and the answer to what was typed. It touches no page: the box and the
// page of the search (ui/search.js) draw what this gives, and tests ask it with no page at all.
//
// What a query finds, in four groups, in this order:
//   Trios       three classes in any order, named by their codes, their names or their nicknames and the start of them ("sk pally zerk"); fewer than three give the trios that have every class named. Only a trio of the
//               build is offered, and only when every word of the query names a class.
//   Items       every item that has a page: every word of the query is the start of a word of the name, in any order, with the case, the apostrophes and the marks on letters ignored ("crown rile" finds "Crown of Rile")
//   Zones       the zones the items with a page drop in, found as an item is
//   Creatures   the creatures that drop them, found as an item is, each with the zone it is in
// An item, a zone or a creature is looked for from `MIN_LENGTH` characters; the best matches come first (the name is the query, the name begins with it, the words are in the order typed, then the shortest name).
//
// The spoiler filter: while it is on (`options.hideNew`, which the page script answers from the switch of the header: static/spoil.js), a new item is not found, and neither is a zone or a creature that new items alone drop;
// the index marks them, so no name of a new thing is looked at, listed or counted. `isHidden` is the one rule.
//
// This module imports nothing: the page script and a module that is loaded on first use may not share one (the build refuses a bundle that does). Written for ES2021 and Safari 15.

export const FORMAT = 1;
/** The fewest characters of a query that an item, a zone or a creature is looked for with. */
export const MIN_LENGTH = 2;
/** The most answers of a group in the list under the box, and on the page of the search. */
export const MOST_UNDER_THE_BOX = 8;
export const MOST_ON_THE_PAGE = 200;
/** The longest query that is read (the `maxlength` of the box). */
export const MAX_QUERY = 200;
/** The groups, in the order they are shown, each with its name, the name of one of it and the name of its answer in the data. */
export const GROUPS = Object.freeze([
  { kind: "trios", label: "Trios", one: "trio" },
  { kind: "items", label: "Items", one: "item" },
  { kind: "zones", label: "Zones", one: "zone" },
  { kind: "creatures", label: "Creatures", one: "creature" },
]);

const MAX_ITEMS = 50000;
const MAX_ZONES = 5000;
const MAX_CREATURES = 100000;
const MAX_NAME = 200;
const KEY = /^[a-z0-9][a-z0-9-]{0,99}$/;
const TRIO = /^[a-z]{3}-[a-z]{3}-[a-z]{3}$/;
const CODE = /^[A-Z]{3}$/;
const MARKS = /[̀-ͯ]/g;
const APOSTROPHES = /['‘’ʼ`´]/g;
const NOT_ALNUM = /[^a-z0-9]+/g;
const BEYOND_THE_CLASSES = /[0-9]|[^\x00-\x7f]/;

/** The words of a name as the search reads them (the rule of search.py's `fold`): apostrophes taken out (before anything is taken apart: the acute accent is one), marks on letters taken off, lower case, every other run of characters that is not a letter or a digit one space. */
export function fold(text) {
  return String(text ?? "").replace(APOSTROPHES, "").normalize("NFKD").replace(MARKS, "").toLowerCase().replace(NOT_ALNUM, " ").trim();
}

/** The address part of the page of a zone, and the anchor of a creature on it after `c-` (slugs.py): lower case, every run of characters that are not a letter or a digit one hyphen. */
export function slugOf(name) {
  return String(name ?? "").toLowerCase().replace(NOT_ALNUM, "-").replace(/^-+|-+$/g, "");
}

/** The one rule of the spoiler filter: an answer that the index marks as new is hidden while the filter is on, and an answer that it does not is never. */
export function isHidden(entry, filterOn) {
  return filterOn === true && entry.spoiler === true;
}

const fail = (what) => {
  throw new Error("the search index is not one this page reads: " + what);
};

/** A name as the index writes it, a string or `[name, address part]`: the name and its address part (the page's rule when the index gives none). */
function named(entry, what) {
  const name = Array.isArray(entry) ? entry[0] : entry;
  const slug = Array.isArray(entry) ? entry[1] : slugOf(name);
  if (typeof name !== "string" || name === "" || name.length > MAX_NAME) fail(what + " has a name that is not text of a sensible length");
  if (typeof slug !== "string" || !KEY.test(slug)) fail(what + " has no address");
  return { name, slug };
}

/**
 * The index, made ready: the document the build writes (`v`, `classes`, `trios`, `slots`, `items`, `zones`: see search.py), checked and given what the matcher needs (the folded name and its words of each answer, the
 * address it goes to, whether the spoiler filter hides it). A document that is not one of this format, or has an entry the pages could not draw, is an Error: a search that is wrong is worse than the plain form.
 */
export function prepare(raw) {
  if (raw === null || typeof raw !== "object" || raw.v !== FORMAT) fail("another format");
  const { classes, trios, slots, items, zones } = raw;
  if (![classes, trios, slots, items, zones].every(Array.isArray)) fail("a part of it is missing");
  if (items.length > MAX_ITEMS || zones.length > MAX_ZONES) fail("it is too long");
  const names = new Map();
  const classList = classes.map((one) => {
    if (!Array.isArray(one) || !CODE.test(one[0]) || typeof one[1] !== "string") fail("a class is not a code and a name");
    names.set(one[0], one[1]);
    return { code: one[0], name: one[1] };
  });
  const built = trios.map((slug) => {
    if (typeof slug !== "string" || !TRIO.test(slug) || !slug.split("-").every((code) => names.has(code.toUpperCase()))) fail("a trio is not three classes");
    return { slug, label: slug.split("-").map((code) => names.get(code.toUpperCase())).join(" / "), codes: slug.split("-").map((code) => code.toUpperCase()), folded: "", words: [] };
  });
  const place = (entry) => {
    const folded = fold(entry.label);
    return { ...entry, folded, words: folded === "" ? [] : folded.split(" ") };
  };
  const itemList = items.map((entry) => {
    if (!Array.isArray(entry) || typeof entry[0] !== "string" || entry[0].length > MAX_NAME || typeof entry[1] !== "string" || !KEY.test(entry[1])) fail("an item is not a name and a key");
    if (!Number.isInteger(entry[2]) || entry[2] < 0 || entry[2] >= slots.length || typeof slots[entry[2]] !== "string") fail("an item has no slot");
    return place({ kind: "items", label: entry[0], meta: slots[entry[2]], href: "/item/" + entry[1] + "/", spoiler: entry[3] === 1 });
  });
  const zoneList = [];
  const creatureList = [];
  for (const entry of zones) {
    if (!Array.isArray(entry) || !Array.isArray(entry[1])) fail("a zone is not a name and its creatures");
    if (creatureList.length > MAX_CREATURES) fail("it has too many creatures");
    const zone = named(entry[0], "a zone");
    const zoneHidden = entry[2] === 1;
    const hiddenCreatures = new Set(Array.isArray(entry[3]) ? entry[3] : []);
    zoneList.push(place({ kind: "zones", label: zone.name, meta: "", href: "/zone/" + zone.slug + "/", spoiler: zoneHidden }));
    entry[1].forEach((one, at) => {
      const creature = named(one, "a creature");
      creatureList.push(place({ kind: "creatures", label: creature.name, meta: zone.name, href: "/zone/" + zone.slug + "/#c-" + creature.slug, spoiler: zoneHidden || hiddenCreatures.has(at) }));
    });
  }
  return { classes: classList, trios: built, items: itemList, zones: zoneList, creatures: creatureList };
}

/** Does every word of the query begin a word of the name? */
function matches(words, wanted) {
  return wanted.every((start) => words.some((word) => word.startsWith(start)));
}

/** How well a name matches: 0 it is the query, 1 it begins with it, 2 its words begin with the query's words in the order typed, 3 in some other order. */
function rank(entry, folded, wanted) {
  if (entry.folded === folded) return 0;
  if (entry.folded.startsWith(folded)) return 1;
  let from = 0;
  for (const start of wanted) {
    const at = entry.words.findIndex((word, index) => index >= from && word.startsWith(start));
    if (at < 0) return 3;
    from = at + 1;
  }
  return 2;
}

/** The answers of a list that match, best first; each is `{entry, rank}`. A hidden answer is not one. */
function collect(list, folded, wanted, hideNew) {
  const found = [];
  list.forEach((entry, index) => {
    if (isHidden(entry, hideNew) || !matches(entry.words, wanted)) return;
    found.push({ entry, rank: rank(entry, folded, wanted), index });
  });
  return found.sort((a, b) => a.rank - b.rank || a.entry.folded.length - b.entry.folded.length || (a.entry.folded < b.entry.folded ? -1 : a.entry.folded > b.entry.folded ? 1 : 0) || a.index - b.index);
}

/** The built trios that have every one of these classes, in the order of the build. */
function triosWith(prepared, codes) {
  return prepared.trios.filter((trio) => codes.every((code) => trio.codes.includes(code)));
}

const shown = (entry) => ({ kind: entry.kind, label: entry.label, meta: entry.meta, href: entry.href, folded: entry.folded });

/**
 * The answer to a query: `{query, groups, total, clear, soon}`. `groups` are the groups that have an answer, in order, each `{kind, label, one, total, entries, more}`: `entries` are the best `options.limit` answers (the
 * list under the box has `MOST_UNDER_THE_BOX`, the page of the search `MOST_ON_THE_PAGE`), `total` the number of answers and `more` how many of them are not in `entries`. An entry is `{kind, label, meta, href, folded}`.
 * `total` is the number of answers in all. `clear` is the one answer that Enter goes to when none is chosen: the only answer there is, or the trio that three classes name, or the one item, zone or creature whose name is the query,
 * and null when there is none such. `soon` is the name of the trio that three classes name when it is not built (it has no page yet), else "".
 * `options.readClasses(query, classes)` reads the classes a query names (picker.js `readQuery`, with the nicknames and the starts of names, as the home page's box does: `{codes, unknown}`); with none, no trio is offered.
 * `options.hideNew` is whether the spoiler filter is on.
 */
export function search(prepared, query, options = {}) {
  const limit = Number.isInteger(options.limit) && options.limit > 0 ? options.limit : MOST_UNDER_THE_BOX;
  const hideNew = options.hideNew === true;
  const text = String(query ?? "").slice(0, MAX_QUERY).trim();
  const folded = fold(text);
  const wanted = folded === "" ? [] : folded.split(" ");
  const answers = { trios: [], items: [], zones: [], creatures: [] };
  let exact = null;
  let soon = "";
  // (the reader of the classes drops a digit and a letter outside a to z, so a query that has one is not read for classes: "pal mnk ber 2" names no trio)
  if (typeof options.readClasses === "function" && text !== "" && !BEYOND_THE_CLASSES.test(text)) {
    const read = options.readClasses(text, prepared.classes);
    if (read.codes.length > 0 && read.unknown.length === 0 && read.codes.length <= 3) {
      answers.trios = triosWith(prepared, read.codes).map((trio) => ({ entry: { kind: "trios", label: trio.label, meta: "", href: "/trio/" + trio.slug + "/", folded: trio.label.toLowerCase() }, rank: 0 }));
      if (read.codes.length === 3) {
        if (answers.trios.length === 1) exact = answers.trios[0].entry;
        else soon = prepared.classes.filter((one) => read.codes.includes(one.code)).map((one) => one.name).join(" / ");
      }
    }
  }
  if (folded.length >= MIN_LENGTH) {
    answers.items = collect(prepared.items, folded, wanted, hideNew);
    answers.zones = collect(prepared.zones, folded, wanted, hideNew);
    answers.creatures = collect(prepared.creatures, folded, wanted, hideNew);
  }
  const groups = [];
  let total = 0;
  for (const group of GROUPS) {
    const found = answers[group.kind];
    if (found.length === 0) continue;
    const entries = found.slice(0, limit).map(({ entry }) => shown(entry));
    groups.push({ kind: group.kind, label: group.label, one: group.one, total: found.length, entries, more: found.length - entries.length });
    total += found.length;
  }
  let clear = null;
  if (total === 1) clear = groups[0].entries[0];
  else if (exact !== null) clear = shown(exact);
  else if (folded !== "") {
    const same = ["items", "zones", "creatures"].flatMap((kind) => answers[kind].filter(({ entry }) => entry.folded === folded).map(({ entry }) => entry));
    if (same.length === 1) clear = shown(same[0]);
  }
  return { query: text, groups, total, clear, soon };
}
