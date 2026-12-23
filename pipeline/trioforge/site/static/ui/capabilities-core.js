// What each class can do, and what three classes can do together: the table that the site writes (data/trios.json, made by trioforge/site/trios.py from rules/capabilities.json) read as a model, and the sums
// on it. Pure: no page, no network. The sums are those of trioforge/capabilities.py (combine, class_passes, trio_passes, swaps), and a test holds the two equal for every trio.
//
//   readTable(document)            -> the model, or an Error that says what is wrong with the table (nothing is drawn from a table that is not this one)
//   slugCodes(slug)                -> ["PAL", "MNK", "BER"] for "pal-mnk-ber", or null when it is not the address part of a trio
//   combine(model, codes)          -> a row for each capability: {cap, state: "covers" | "lacks" | "unknown", classes, cells, limited}
//   trioPasses(model, filter, codes), classPasses(model, code, condition)
//   swaps(model, codes, live, limit) -> {code: [{out, into, codes, slug, gains, losses, maybe}]}
//   coverLine(cap, cell), evidenceText(evidence, level)
//
// A trio is one character, so a row takes the BEST of the three classes (the classes that tie are all named, in the order of the classes) and never adds numbers across classes. A spell that works on
// animals, undead or summoned creatures only (`only` of its cell) never wins a row over one that works on every creature, passes no filter, and is shown with its restriction.

const KEY = /^[a-z][a-z_]*$/;
/** The words of a spell that works on some creatures only. */
const ONLY = ["animals", "undead", "summoned creatures"];
const CODE = /^[A-Z]{3}$/;
const SLUG = /^[a-z]{3}-[a-z]{3}-[a-z]{3}$/;
/** The most swaps offered for one class of a trio. */
export const MOST_SWAPS = 3;

function bad(what) {
  throw new Error(`the table of the trio finder is not the one this page reads (${what})`);
}

const isText = (value) => typeof value === "string" && value.length > 0 && value.length < 300;
const isWhole = (value) => Number.isInteger(value) && value >= 0 && value < 1e9;

function readEvidence(raw, where) {
  if (!Array.isArray(raw) || raw.length < 1 || raw.length > 12) bad(`${where}: evidence`);
  return raw.map((one) => {
    if (!Array.isArray(one) || !isText(one[0])) bad(`${where}: an evidence entry`);
    if (one[1] !== null) {
      if (!isWhole(one[1])) bad(`${where}: a spell level`);
      return { kind: "spell", name: one[0], level: one[1] };
    }
    if (!isWhole(one[2])) bad(`${where}: a skill cap`);
    return { kind: "skill", name: one[0], cap: one[2] };
  });
}

/** Read the table the site writes. Throws an Error that says what is wrong when it is not that table. */
export function readTable(document) {
  if (document === null || typeof document !== "object" || document.v !== 1) bad("version");
  if (!isWhole(document.tier)) bad("tier");
  const classes = document.classes;
  if (!Array.isArray(classes) || classes.length !== 16) bad("classes");
  const order = new Map();
  const list = classes.map((entry, index) => {
    if (!Array.isArray(entry) || !CODE.test(entry[0]) || !isText(entry[1])) bad("a class");
    order.set(entry[0], index);
    return { code: entry[0], name: entry[1], checked: entry[2] === 1 };
  });
  if (order.size !== 16) bad("classes repeat");
  if (!Array.isArray(document.caps)) bad("capabilities");
  const capIndex = new Map();
  const caps = document.caps.map((entry, index) => {
    if (!Array.isArray(entry) || !KEY.test(entry[0]) || !isText(entry[1]) || !isText(entry[2]) || !(entry[3] === null || isText(entry[3])) || !isText(entry[4])) bad("a capability");
    capIndex.set(entry[0], index);
    return { key: entry[0], group: entry[1], covers: entry[2], detail: entry[3], lacks: entry[4] };
  });
  if (capIndex.size !== caps.length) bad("capabilities repeat");
  const cells = {};
  for (const { code } of list) {
    const raw = document.cells?.[code];
    if (raw === null || typeof raw !== "object") bad(`cells of ${code}`);
    const made = {};
    for (const [key, cell] of Object.entries(raw)) {
      if (!capIndex.has(key)) bad(`a cell for ${key}`);
      if (cell === 0) {
        made[key] = { has: false, value: null, selfOnly: false, only: null, evidence: [] };
        continue;
      }
      if (!Array.isArray(cell) || cell.length < 3 || cell.length > 4 || !(cell[0] === null || isWhole(cell[0])) || (cell[1] !== 0 && cell[1] !== 1)) bad(`a cell of ${code}`);
      if (cell.length === 4 && !ONLY.includes(cell[3])) bad(`the limit of a cell of ${code}`);
      made[key] = { has: true, value: cell[0], selfOnly: cell[1] === 1, only: cell.length === 4 ? cell[3] : null, evidence: readEvidence(cell[2], `${code} ${key}`) };
    }
    cells[code] = made;
  }
  const filters = (Array.isArray(document.filters) ? document.filters : bad("filters")).map((entry) => {
    if (!Array.isArray(entry) || !/^[a-z0-9-]{1,12}$/.test(entry[0]) || !isText(entry[1]) || !isText(entry[2]) || !Array.isArray(entry[3]) || entry[3].length < 1) bad("a filter");
    const conditions = entry[3].map((one) => {
      if (!Array.isArray(one) || !capIndex.has(one[0]) || !(one[1] === null || isWhole(one[1])) || (one[2] !== 0 && one[2] !== 1)) bad("a condition");
      return { capability: one[0], minimum: one[1], others: one[2] === 1 };
    });
    return { key: entry[0], label: entry[1], short: entry[2], conditions };
  });
  const sorts = (Array.isArray(document.sorts) ? document.sorts : bad("sorts")).map((entry) => {
    if (!Array.isArray(entry) || !/^[a-z-]{1,16}$/.test(entry[0]) || !isText(entry[1])) bad("a sort");
    return { key: entry[0], label: entry[1] };
  });
  const trios = (Array.isArray(document.trios) ? document.trios : bad("trios")).map((entry) => {
    if (!Array.isArray(entry) || !SLUG.test(entry[0]) || entry.length !== 1 + sorts.length - 1) bad("a trio");
    const codes = slugCodes(entry[0]);
    if (codes === null || codes.some((code) => !order.has(code))) bad("a trio's classes");
    const gear = entry.slice(1).map((value) => (value === null || isWhole(value) ? value : bad("a gear number")));
    return { slug: entry[0], codes, gear };
  });
  return { tier: document.tier, classes: list, order, caps, capIndex, cells, filters, sorts, trios, gearKeys: sorts.slice(1).map((sort) => sort.key) };
}

/** The codes of a trio's classes, upper case, in the order the address names them; null when the text is not the address part of a trio (three different classes written as three lower-case codes). */
export function slugCodes(slug) {
  if (typeof slug !== "string" || !SLUG.test(slug)) return null;
  const codes = slug.split("-").map((part) => part.toUpperCase());
  return new Set(codes).size === 3 ? codes : null;
}

/** The classes in the order of the classes (the order of the table). */
export function inOrder(model, codes) {
  return [...codes].sort((a, b) => model.order.get(a) - model.order.get(b));
}

/** The address part of a trio's page: the codes in the order of the classes, lower case, joined by hyphens. */
export function slugOf(model, codes) {
  return inOrder(model, codes)
    .map((code) => code.toLowerCase())
    .join("-");
}

/**
 * What the best of three classes is judged by: first whether the spell works on every creature (one for animals, undead or summoned creatures only never wins over one that does: a value is under a
 * billion), then the value (0 for a capability that has none), and between two of the same value a spell that works on others over one for its caster only.
 */
const rankOf = (cell) => (cell.only === null ? 1e10 : 0) + (cell.value ?? 0) * 2 + (cell.selfOnly ? 0 : 1);

/** How far a row has a capability: "full" (a class has it for every creature), "limited" (for some creatures only), "lacks" or "unknown". */
function levelOf(row) {
  return row.state === "covers" ? (row.limited ? "limited" : "full") : row.state;
}

/** A trio's rows, one for each capability, in the order of the table. `classes` and `cells` are those of the classes that have the best cell (all that tie), in the order of the classes. */
export function combine(model, codes) {
  const ordered = inOrder(model, codes);
  return model.caps.map((cap) => {
    const found = ordered.map((code) => [code, model.cells[code][cap.key] ?? null]);
    const have = found.filter(([, cell]) => cell !== null && cell.has);
    if (have.length > 0) {
      const best = Math.max(...have.map(([, cell]) => rankOf(cell)));
      const winners = have.filter(([, cell]) => rankOf(cell) === best);
      return { cap, state: "covers", classes: winners.map(([code]) => code), cells: winners.map(([, cell]) => cell), limited: winners[0][1].only !== null };
    }
    return { cap, state: found.every(([, cell]) => cell !== null) ? "lacks" : "unknown", classes: [], cells: [], limited: false };
  });
}

/** Whether a class meets a condition of a filter: it has the capability, at least `minimum` of it and, for `others`, as a spell that works on other players too. */
export function classPasses(model, code, condition) {
  const cell = model.cells[code][condition.capability] ?? null;
  if (cell === null || !cell.has || cell.only !== null) return false; // (a spell for animals, undead or summoned creatures only is no answer to a question about enemies)
  if (condition.minimum !== null && (cell.value ?? 0) < condition.minimum) return false;
  return !(condition.others && cell.selfOnly);
}

/** Whether a trio passes a filter: for each condition, some class of the trio meets it. */
export function trioPasses(model, filter, codes) {
  return filter.conditions.every((condition) => codes.some((code) => classPasses(model, code, condition)));
}

/** The classes of a trio that meet some condition of a filter, in the order of the classes. */
export function providers(model, filter, codes) {
  return inOrder(model, codes).filter((code) => filter.conditions.some((condition) => classPasses(model, code, condition)));
}

/**
 * For each class of the trio, up to `limit` swaps: the trios that keep the other two classes and gain a capability this trio lacks (or has for some creatures only), the best first. A swap is ranked by what it
 * gains less what it loses (a capability the trio has for every creature and the new trio is known to lack, or to have for some creatures only), then by what it gains, then by what it may lose (what the file
 * knows nothing of for the new class), then by the order of the classes. `live` is the set of the addresses of the trios that have a page (null:
 * every trio has one); a trio that has none is not offered.
 */
export function swaps(model, codes, live = null, limit = MOST_SWAPS) {
  const ordered = inOrder(model, codes);
  const before = new Map(combine(model, ordered).map((row) => [row.cap.key, levelOf(row)]));
  const found = {};
  for (const out of ordered) {
    const options = [];
    for (const { code: into } of model.classes) {
      if (ordered.includes(into)) continue;
      const next = inOrder(model, [...ordered.filter((code) => code !== out), into]);
      const slug = slugOf(model, next);
      if (live !== null && !live.has(slug)) continue;
      const after = new Map(combine(model, next).map((row) => [row.cap.key, levelOf(row)]));
      const keys = model.caps.map((cap) => cap.key);
      const gains = keys.filter((key) => ["lacks", "limited"].includes(before.get(key)) && after.get(key) === "full");
      if (gains.length === 0) continue;
      const losses = keys.filter((key) => before.get(key) === "full" && ["lacks", "limited"].includes(after.get(key)));
      const maybe = keys.filter((key) => before.get(key) === "full" && after.get(key) === "unknown");
      options.push({ out, into, codes: next, slug, gains, losses, maybe });
    }
    options.sort(
      (a, b) =>
        b.gains.length - b.losses.length - (a.gains.length - a.losses.length) ||
        b.gains.length - a.gains.length ||
        a.maybe.length - b.maybe.length ||
        model.order.get(a.into) - model.order.get(b.into),
    );
    found[out] = options.slice(0, limit);
  }
  return found;
}

/** The words of a line about a capability a trio covers, without the class: "Heals other players, up to 801 hit points in one cast" (the number's detail is the file's own words with {value} filled). */
export function coverLine(cap, cell) {
  const detail = cap.detail !== null && cell.value !== null ? cap.detail.replace("{value}", String(cell.value)) : null;
  return cap.covers + (detail !== null ? `, ${detail}` : "") + (cell.selfOnly ? ", for itself only" : "");
}

/** What a cell rests on, in words: "Healing Light, learned at level 45" for a spell, "Dual Wield, a skill with a cap of 230 at level 55" for a skill. */
export function evidenceText(evidence, skillLevel = 55) {
  return evidence.kind === "spell" ? `${evidence.name}, learned at level ${evidence.level}` : `${evidence.name}, a skill with a cap of ${evidence.cap} at level ${skillLevel}`;
}

/** The names of some classes, joined for a sentence: "Cleric", "Cleric and Shaman", "Cleric, Shaman and Bard". */
export function namesOf(model, codes) {
  const names = codes.map((code) => model.classes[model.order.get(code)].name);
  return names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} and ${names.at(-1)}`;
}

/** The name of a trio as the site writes it: "Paladin / Monk / Berserker". */
export function trioName(model, codes) {
  return inOrder(model, codes)
    .map((code) => model.classes[model.order.get(code)].name)
    .join(" / ");
}
