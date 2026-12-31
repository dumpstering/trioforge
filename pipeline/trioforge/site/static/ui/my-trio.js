// What the pages of zones and of items say of a trio and of the published best kits (the files data/<trio>/marks.json and data/item/<key>.json): the names of the classes and of the builds, the words for a cell (a
// build at a tier) and for how far behind a runner-up is, and the readers that check a file before a page uses it. The words are the build's (trioforge/site/reverse.py and view.py hold the same tables, and a test says so).
//
// A cell is a build at a tier. The files number the cells: the place of the build in `roles` times the number of tiers, plus the place of the tier in `tiers`. A gap is in tenths of a percent of the value of the kit, behind the pick; an item that needs a deity can beat the pick, and its gap is negative (the size of how far ahead it is).

import { TRIO_CODE } from "../trio-flag.js";

/** The classes of the site in the order of its class codes (the order of the codes in the address of a trio's page). */
export const CLASS_NAMES = {
  WAR: "Warrior",
  CLR: "Cleric",
  PAL: "Paladin",
  RNG: "Ranger",
  SHD: "Shadow Knight",
  DRU: "Druid",
  MNK: "Monk",
  BRD: "Bard",
  ROG: "Rogue",
  SHM: "Shaman",
  NEC: "Necromancer",
  WIZ: "Wizard",
  MAG: "Magician",
  ENC: "Enchanter",
  BST: "Beastlord",
  BER: "Berserker",
};
export const CLASS_ORDER = Object.keys(CLASS_NAMES);

/** The builds, as a page says them (view.ROLE_LABELS). */
export const ROLE_LABELS = { tank: "Tank", shield: "Shield caster", melee: "Melee damage", ranged: "Archer", castertank: "Caster tank", caster: "Caster" };

/** The most cells a file may name, the most trios an item's file may name and the most items a trio's file may name: a file that has more is not ours. */
const MOST_CELLS = 96;
const MOST_TRIOS = 700;
const MOST_ITEMS = 5000;
const ITEM_KEY = /^(?:w[1-9][0-9]{0,14}|r[a-z0-9][a-z0-9-]{0,99})$/;

/** The code of a trio from three class codes (any order), or null when they are not three different classes of the site. */
export function trioCodeOf(classes) {
  if (!Array.isArray(classes) || classes.length !== 3 || new Set(classes).size !== 3) return null;
  if (!classes.every((code) => Object.hasOwn(CLASS_NAMES, code))) return null;
  return [...classes].sort((a, b) => CLASS_ORDER.indexOf(a) - CLASS_ORDER.indexOf(b)).map((code) => code.toLowerCase()).join("-");
}

/** The three class codes of the code of a trio ("pal-mnk-ber" is PAL, MNK, BER), or null when it is not the code of three different classes of the site. */
export function classesOf(code) {
  if (typeof code !== "string" || !TRIO_CODE.test(code)) return null;
  const classes = code.split("-").map((part) => part.toUpperCase());
  return trioCodeOf(classes) === code ? classes : null;
}

/** The name of a trio as the pages say it: "Paladin / Monk / Berserker". */
export function trioName(code) {
  const classes = classesOf(code);
  return classes === null ? null : classes.map((one) => CLASS_NAMES[one]).join(" / ");
}

/** The size of a gap, as a page says it (reverse.gap_text): the sign is said by the words around it (gapWords). */
export function gapText(tenths) {
  if (tenths < 1) return "under 0.1%";
  return tenths < 100 ? `${(tenths / 10).toFixed(1)}%` : `${Math.round(tenths / 10)}%`;
}

/**
 * How far a runner-up is from the pick, over the gaps of the cells that have it: "0.8% behind" (the closest of the gaps behind; with `many`, "at the closest" after it when there are several), and, for an item that needs a deity
 * and beats the pick in some cell (a negative gap), "5.0% ahead with its deity" (the most; "at the most" with `many` and several). Both are said when both are there, and one is never said as the other.
 */
export function gapWords(gaps, many = false) {
  const ahead = gaps.filter((gap) => gap < 0);
  const behind = gaps.filter((gap) => gap >= 0);
  const parts = [];
  if (behind.length > 0) parts.push(`${gapText(Math.min(...behind))} behind${many && behind.length > 1 ? " at the closest" : ""}`);
  if (ahead.length > 0) parts.push(`${gapText(-Math.min(...ahead))} ahead with its deity${many && ahead.length > 1 ? " at the most" : ""}`);
  return parts.join(", ");
}

const tierText = (tier) => `+${tier}`;

/**
 * Cells in words: the builds that have the same tiers are said together, a build that has every tier says "all tiers". `{roles, tiers}` are those of the file.
 * Returns "Tank and Melee damage, all tiers; Caster +11" ("" for no cell).
 */
export function cellsText(cells, { roles, tiers }) {
  const byRole = new Map();
  for (const cell of cells) {
    const role = roles[Math.floor(cell / tiers.length)];
    if (!byRole.has(role)) byRole.set(role, []);
    byRole.get(role).push(tiers[cell % tiers.length]);
  }
  const groups = new Map();
  for (const [role, found] of byRole) {
    const key = found.slice().sort((a, b) => a - b).join(" ");
    if (!groups.has(key)) groups.set(key, { roles: [], tiers: found.slice().sort((a, b) => a - b) });
    groups.get(key).roles.push(ROLE_LABELS[role] ?? role);
  }
  return [...groups.values()]
    .map((group) => `${group.roles.join(" and ")}${group.tiers.length === tiers.length ? ", all tiers" : " " + group.tiers.map(tierText).join(", ")}`)
    .join("; ");
}

/** A file of the kits that is of another release than the page's: the site was published again while the page was open. */
export class DataUpdated extends Error {
  constructor(...rest) {
    super(...rest);
    this.dataUpdated = true;
  }
}

const isWhole = (value, most) => Number.isInteger(value) && value >= 0 && value < most;
const isGap = (value) => Number.isInteger(value) && value >= -1000 && value <= 1000;

function dimensions(doc, release) {
  if (doc === null || typeof doc !== "object" || doc.v !== 1) throw new Error("not a file of the kits");
  if (release && doc.release !== release) throw new DataUpdated();
  const { roles, tiers } = doc;
  if (!Array.isArray(roles) || !Array.isArray(tiers) || roles.length === 0 || tiers.length === 0) throw new Error("no cells");
  if (!roles.every((role) => typeof role === "string" && role.length < 20) || !tiers.every((tier) => isWhole(tier, 100))) throw new Error("bad cells");
  if (roles.length * tiers.length > MOST_CELLS) throw new Error("too many cells");
  return { roles, tiers, cells: roles.length * tiers.length };
}

const cellList = (value, cells) => Array.isArray(value) && value.length <= cells && value.every((cell) => isWhole(cell, cells));
const gapList = (value, cells) =>
  Array.isArray(value) && value.length <= cells && value.every((pair) => Array.isArray(pair) && pair.length === 2 && isWhole(pair[0], cells) && isGap(pair[1]));

/** The file of a trio read for a page (`code` is the trio asked for, `release` the data release of the page): `{roles, tiers, items}`, `items` a Map from the key of an item to `{worn: [cell], runner: [[cell, gap]]}`. */
export function parseMarks(doc, code, release) {
  const { roles, tiers, cells } = dimensions(doc, release);
  if (doc.trio !== code || doc.items === null || typeof doc.items !== "object" || Array.isArray(doc.items)) throw new Error("not the file of this trio");
  const entries = Object.entries(doc.items);
  if (entries.length > MOST_ITEMS) throw new Error("too many items");
  const items = new Map();
  for (const [key, value] of entries) {
    if (!ITEM_KEY.test(key) || !Array.isArray(value) || value.length !== 2 || !cellList(value[0], cells) || !gapList(value[1], cells)) throw new Error("bad item");
    items.set(key, { worn: value[0], runner: value[1] });
  }
  return { roles, tiers, items };
}

/** The file of an item read for a page: `{roles, tiers, totals, trios}`, `trios` a list of `{code, worn: [cell], runner: [[cell, gap]]}` in the order of the file. */
export function parseUse(doc, key, release) {
  const { roles, tiers, cells } = dimensions(doc, release);
  if (doc.key !== key || !Array.isArray(doc.trios) || doc.trios.length > MOST_TRIOS) throw new Error("not the file of this item");
  const trios = doc.trios.map((row) => {
    if (!Array.isArray(row) || row.length !== 3 || classesOf(row[0]) === null || !cellList(row[1], cells) || !gapList(row[2], cells)) throw new Error("bad trio");
    return { code: row[0], worn: row[1], runner: row[2] };
  });
  return { roles, tiers, trios };
}
