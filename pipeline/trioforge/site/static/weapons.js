// The weapons verdict and the caps strip of the trio page. Pure: no page, no network (the page script draws what these say).
//
// The verdict. For the build and tier shown, the shard has a kit for every weapon setup of the build; their kit values (F, in hit-point equivalents) are compared. The best setup is the highest value, the earlier
// setup of the page's order on a tie (`shard.bestSetup` says the same). "A is x% ahead of B" is `A / B - 1`, in percent, rounded half up to a tenth. Setups that are less than half a percent apart (as the
// figure is shown: a gap that shows as 0.5% is not one) are as good as each other. view.py (`weapons_verdict`) says the same words for the page that is baked, and a test holds the two equal, case by case.
//
// The caps strip. It reads the totals table of the page (the cells that `paintTotals` writes and the figures of the Cap column), and works out nothing a second way: the totals are the model's counted figures,
// so a resist or the haste is never above its cap (it is at the cap when more would add nothing), the regeneration total is the gear's (up to its cap) with the buffs on top, and the armour class figure is the sheet's,
// whose softcap the table gives before any shield. So "over" is told as the table's figure being above its cap, and what it means is said for each kind: the extra of a haste or a resist does nothing, the armour class
// past its softcap counts at a reduced rate, and a regeneration total over its cap has buffs on top of the gear's capped part. The haste of the best worn item is the one thing read from elsewhere: the chips of the rows of
// Wear this, which say it already.

export const TIE_TENTHS = 5;
/** A setup as the first words of a sentence, and in the middle of one. */
export const SETUP_LEAD = { "1h-shield": "A one-hander and shield", "2h": "A two-hander", dw: "Dual wield", stick: "A stat stick", ranged: "A bow" };
export const SETUP_AHEAD = { "1h-shield": "a one-hander and shield", "2h": "a two-hander", dw: "dual wield", stick: "a stat stick", ranged: "a bow" };
export const NO_WEAPON_SCORE = "This build scores no weapon damage or haste, so only the stats on the items count.";
export const PRECOMPUTED_ONLY = "This is the precomputed answer, not for your settings.";

/** The tenths of a percent by which `best` is ahead of `other` (both above zero): half up, as every figure of the page. */
export function aheadTenths(best, other) {
  return Math.floor((best / other - 1) * 1000 + 0.5);
}

/** Tenths of a percent as a figure: 31 is "3.1". */
export function tenthsText(tenths) {
  return `${Math.floor(tenths / 10)}.${tenths % 10}`;
}

/** Words as a list in the page's way: "a, b and c". */
function andList(parts) {
  return parts.length < 2 ? parts.join("") : parts.slice(0, -1).join(", ") + " and " + parts[parts.length - 1];
}

const nameOf = (item) => (item ? item.name : null);

/** The names of the items in the hands, as the line says them: "A and B", "A", or "nothing". */
function handsText(main, off) {
  const names = [nameOf(main), nameOf(off)].filter((name) => name !== null);
  return names.length === 0 ? "nothing" : andList(names);
}

/**
 * The setups of a build at a race and tier, in the page's order, each with its kit value and the items in the places that decide what it is: the two hands and the range. A setup the shard has no row for
 * is not in the list. `scenario(setup)` gives the shard's answer for it, or null.
 */
export function weaponOptions(setups, scenario) {
  const options = [];
  for (const setup of setups) {
    const found = scenario(setup);
    if (!found) continue;
    options.push({ setup, value: found.value, main: found.kit[20] ?? null, off: found.kit[21] ?? null, range: found.kit[17] ?? null });
  }
  return options;
}

/**
 * What the page says of the weapons. `options` come from `weaponOptions`; `shown` is the setup the table shows (a setup that is not among the options is read as the page's own); `defaultSetup` is the setup the page
 * opens on for this view (`view.best`: the page's own, never worked out here: the sentence names it as best); `noMelee` says that the build scores no weapon damage or haste; `exact` whether the table is
 * the precomputed answer (it is not while it stands in for an answer that the optimizer works out); `notPlayed` the setups the data says the build is not played with (the reason for a higher value that is not the pick).
 * Returns `{ text, names, keys, best, tied, shown }`: the sentence, the line about the weapons shown, the keys of the items that line names (for the spoiler filter), the page's own setup (as best), the setups that are as
 * good as it (it first) and the setup the line is about. Empty words when no setup has a value above zero. Where another setup has a higher kit value than the page's own, a second sentence says so.
 */
export function weaponsVerdict({ options, shown, defaultSetup = null, noMelee = false, exact = true, notPlayed = [] }) {
  const usable = options.filter((option) => Number.isFinite(option.value) && option.value > 0);
  if (usable.length === 0) return { text: "", names: "", keys: [], best: null, tied: [], shown: null };
  let top = usable[0];
  for (const option of usable) if (option.value > top.value) top = option;
  const best = usable.find((option) => option.setup === defaultSetup) ?? top;
  const others = usable.filter((option) => option !== best);
  const lower = others.filter((option) => option.value <= best.value).map((option) => ({ option, tenths: aheadTenths(best.value, option.value) }));
  const higher = others.filter((option) => option.value > best.value).map((option) => ({ option, tenths: aheadTenths(option.value, best.value) }));
  const near = (gap) => gap.tenths < TIE_TENTHS;
  const tied = [best, ...usable.filter((option) => [...lower, ...higher].some((gap) => gap.option === option && near(gap)))];
  const behind = lower.filter((gap) => !near(gap)).sort((a, b) => a.tenths - b.tenths);
  const above = higher.filter((gap) => !near(gap)).sort((a, b) => b.tenths - a.tenths);
  let text;
  if (usable.length === 1) {
    text = best.setup === "ranged" ? "This build plays one weapon setup, a bow." : `This build has one weapon setup: ${SETUP_AHEAD[best.setup]}.`;
  } else if (tied.length === 1) {
    text = behind.length === 0 ? `${SETUP_LEAD[best.setup]} is best here.` : `${SETUP_LEAD[best.setup]} is best here: ${andList(behind.map((gap) => `${tenthsText(gap.tenths)}% ahead of ${SETUP_AHEAD[gap.option.setup]}`))} in kit value.`;
  } else {
    text = `${andList(tied.map((option, at) => (at === 0 ? SETUP_LEAD : SETUP_AHEAD)[option.setup]))} are as good as each other here: within half a percent in kit value.`;
    const lowest = Math.min(...tied.map((option) => option.value)); // (what every one of the tied setups is at least ahead by)
    const reach = behind.map((gap) => ({ gap, tenths: aheadTenths(lowest, gap.option.value) })).filter((one) => one.tenths >= TIE_TENTHS); // (a setup that is that close to the lowest of them is no one that they are ahead of)
    if (reach.length > 0) text += ` ${tied.length === 2 ? "Both are" : "All are"} ${andList(reach.map((one) => `at least ${tenthsText(one.tenths)}% ahead of ${SETUP_AHEAD[one.gap.option.setup]}`))}.`;
  }
  if (above.length > 0) {
    const first = above[0];
    const reason = notPlayed.includes(first.option.setup) ? `this build is not played with ${SETUP_AHEAD[first.option.setup]}` : `the page opens on ${SETUP_AHEAD[best.setup]}`;
    text += ` ${SETUP_LEAD[first.option.setup]} scores ${tenthsText(first.tenths)}% higher in kit value, but ${reason}.`;
  }
  if (noMelee) text += " " + NO_WEAPON_SCORE;
  const current = usable.find((option) => option.setup === shown) ?? best;
  const hands = handsText(current.main, current.off);
  const lead = top !== current && current !== best && !tied.includes(current) && aheadTenths(top.value, current.value) >= TIE_TENTHS ? ` (${SETUP_AHEAD[top.setup]} is ${tenthsText(aheadTenths(top.value, current.value))}% ahead)` : "";
  let names;
  if (current.setup === "ranged") {
    const bow = nameOf(current.range) ?? "no bow";
    const withHands = hands === "nothing" ? "" : `, with ${hands} in the hands`;
    names = usable.length === 1 ? `The bow is ${bow}${withHands}.` : `Showing a bow${lead}: ${bow}${withHands}.`;
  } else {
    names = `Showing ${SETUP_AHEAD[current.setup]}${lead}: ${hands}.`;
  }
  if (!exact) names += " " + PRECOMPUTED_ONLY;
  const keys = [current.main, current.off, ...(current.setup === "ranged" ? [current.range] : [])].filter(Boolean).map((item) => item.key);
  return { text, names, keys, best: best.setup, tied: tied.map((option) => option.setup), shown: current.setup };
}

// ---- the caps -----------------------------------------------------------------------------------------------------------------------

/** The kinds of cap, by the fields of the totals table they read. */
export const CAP_KINDS = {
  haste: { fields: ["haste"] },
  ac: { fields: ["ac"] },
  resist: { fields: ["mr", "fr", "cr", "dr", "pr"] },
  regen: { fields: ["hpreg", "manareg", "endreg"] },
};

const MINUS = "−";

/** A figure of the table as a number: "1,830", "62%", "−4". NaN for text that is none. */
export function parseFigure(text) {
  const plain = String(text ?? "").replace(/\s+/g, "").replace(/[,%]/g, "").replace(MINUS, "-");
  return /^-?\d+$/.test(plain) ? Number(plain) : Number.NaN;
}

/** The cap a Cap cell says: the figure the cell begins with ("1,780 softcap, reduced rate past it" is 1780, "85%" is 85), or null for "no cap" or a cell that begins with none. */
export function parseCap(text) {
  const found = /^\s*(\d[\d,]*)/.exec(String(text ?? ""));
  return found === null ? null : parseFigure(found[1]);
}

/** Where a figure stands against its cap: "under", "at" or "over", or null when there is no cap or no figure. */
export function capState(value, cap) {
  if (cap === null || cap === undefined || !Number.isFinite(value) || !Number.isFinite(cap)) return null;
  return value < cap ? "under" : value === cap ? "at" : "over";
}

/** What the states mean, said once for the strip and true of the figures the chips hold: what each kind of cap counts, and what "over" is for it. */
export const KEY_AT = "At the cap, more haste or resistance adds nothing.";
export const KEY_AC = "Armour class counts in full up to the softcap plus the armour class of a shield, and past that at a reduced rate.";
export const KEY_REGEN = "A regeneration cap is on the gear alone; buffs add on top of it.";
export const KEY_OPEN = "An open test is not settled.";
/** What the chip of the haste says for a build that scores no haste (the Shield caster, the Caster tank and the Caster: their weapons and their haste are not scored): the figure is the table's, and no state is told. */
export const UNSCORED_WORDS = "Not scored in this build";

/** The places of the kit that the strip reads (the rows of Wear this are in the order of the places): the off hand, where a shield is worn. */
export const OFF_HAND = 21;
/** The regenerations of the totals table, by the name an item's stats say them in. */
export const REGEN_STATS = { hpreg: "HP regen", manareg: "Mana regen", endreg: "End regen" };

/** The words of a state, for the cap of a kind ("softcap" for the armour class). */
export function stateWords(kind, state) {
  const cap = kind === "ac" ? "softcap" : "cap";
  return { under: `Under the ${cap}`, at: `At the ${cap}`, over: `Over the ${cap}` }[state];
}

/**
 * The stats of an item as a row of Wear this says them ("STA +5, HP regen +2, Haste +10%, Weight 3.5"): `{ ac, hpreg, manareg, endreg }` for an item the text is of, or null for a text that is none (the words that stand
 * in for the stats of an item the page has no figures of). The amounts are whole numbers with a sign.
 */
export function parseStats(text) {
  const plain = String(text ?? "").trim();
  if (plain !== "No stats" && !/(^|, )(Weight \d|Damage \d|[A-Za-z][A-Za-z ]* [+−-]\d)/.test(plain)) return null;
  const amount = (name) => {
    const found = new RegExp(`(?:^|, )${name} ([+−-]\\d+)(?=,|$)`).exec(plain);
    return found === null ? 0 : parseFigure(found[1].replace("+", ""));
  };
  return { ac: amount("AC"), hpreg: amount(REGEN_STATS.hpreg), manareg: amount(REGEN_STATS.manareg), endreg: amount(REGEN_STATS.endreg) };
}

/**
 * What the strip knows of the kit shown, from the rows of Wear this: `gear` (the regenerations the items give, before their caps and before any buff) and `off` (the armour class of what is in the off hand, 0 for an empty
 * hand). Both are null where a row has no figures to read (the stats of an item of an answer of the optimizer that no shard lists are not on the page), or where the page has no stats in its rows: the strip then says
 * no state that needs them.
 */
export function readKit(root) {
  const rows = [...root.querySelectorAll("#kit-body tr")];
  const gear = { hpreg: 0, manareg: 0, endreg: 0 };
  let off = 0;
  let known = rows.length > 0;
  rows.forEach((row, at) => {
    const panel = row.querySelector('[data-f="more"]');
    if (!panel) {
      known = false; // (a page with no stats in its rows)
      return;
    }
    if (panel.hidden) return; // (an empty place)
    const stats = parseStats(row.querySelector('[data-f="stats"]')?.textContent);
    if (stats === null) {
      known = false;
      return;
    }
    for (const name of Object.keys(REGEN_STATS)) gear[name] += stats[name];
    if (at === OFF_HAND) off = stats.ac;
  });
  return known ? { gear, off } : { gear: null, off: null };
}

/**
 * The cap the armour class is held to, from the softcap of the table and the kit: the softcap, and with a shield in the off hand the shield's own armour class on top (the model adds it to the softcap, and counts everything up
 * to it at the full rate). A weapon setup says whether the off hand holds a shield: the one-hander and shield does (what it holds there is one), the two-hander and dual wield do not; the stat stick and the bow may. Returns
 * `{ cap, from, to }`: `cap` is the cap where the setup says it (the armour class of what is in the off hand being known), and else null with `from` and `to` the cap's least (the softcap) and its most (the softcap and what is
 * in the off hand: null when that is not known).
 */
export function acCap(softcap, setup, off) {
  if (setup === "dw" || setup === "2h") return { cap: softcap, from: softcap, to: softcap };
  if (setup === "1h-shield") return off === null ? { cap: null, from: softcap, to: null } : { cap: softcap + off, from: softcap, to: softcap + off };
  return { cap: null, from: softcap, to: off === null ? null : softcap + off };
}

/** The haste of the best worn item, as the rows of Wear this say it (the chip "Haste 52%" beside an item that has some): the highest of those a visitor can see, with the keys of the items that carry it (for the spoiler filter), or 0 for a kit that wears none. */
export function wornHaste(root) {
  let best = 0;
  let keys = [];
  for (const chip of root.querySelectorAll("#kit-body .kit-haste")) {
    if (chip.hidden) continue;
    const found = /^Haste (\d+)%$/.exec((chip.textContent ?? "").trim());
    if (found === null) continue;
    const row = chip.closest("tr");
    const key = row?.getAttribute("data-item-row") || row?.getAttribute("data-new-row") || "";
    const worn = Number(found[1]);
    if (worn > best) {
      best = worn;
      keys = [];
    }
    if (worn === best && key !== "") keys.push(key);
  }
  return { value: best, keys };
}

/**
 * The totals table as the strip reads it: for each field of CAP_KINDS, `{ value, cap, shown, capShown, label, href, rule, open }` (the figure and the cap as numbers, the figure and the cap as the table says them,
 * the row's label, the address of the row's rule and its title, and the words "open test B7" when the rule of the row is an open one), or null for a row the page does not have.
 */
export function readTotals(root) {
  const table = {};
  for (const kind of Object.values(CAP_KINDS)) {
    for (const name of kind.fields) {
      const cell = root.querySelector(`[data-f="t-${name}"]`);
      const row = cell?.closest("tr") ?? null;
      if (row === null) {
        table[name] = null;
        continue;
      }
      const cells = row.querySelectorAll("td");
      const capText = cells[1]?.textContent ?? "";
      const link = cells[2]?.querySelector('a[href^="/rules/#"]') ?? null;
      const capShown = /^\s*(\d[\d,]*%?)/.exec(capText);
      table[name] = {
        value: parseFigure(cell.textContent),
        cap: parseCap(capText),
        shown: (cell.textContent ?? "").trim(),
        capShown: capShown === null ? null : capShown[1],
        label: (row.querySelector("th")?.textContent ?? "").trim(),
        href: link?.getAttribute("href") ?? null,
        rule: (link?.textContent ?? "").trim(),
        open: (row.querySelector(".open-test")?.textContent ?? "").trim() || null,
      };
    }
  }
  if (table.haste) {
    const worn = wornHaste(root); // (the haste that counts is the table's; the best worn item's own is the rows': they differ by the flat haste of a Monk's trio, and by a haste spell)
    table.haste.worn = worn.value;
    table.haste.wornKeys = worn.keys;
  }
  return table;
}

/** A figure with thousands separators, as the table says it. */
const grouped = (number) => (Number.isFinite(number) ? number.toLocaleString("en-US") : "");

/**
 * The strip, as chips (`scoresHaste` false for a build that scores no haste: its haste chip says so and tells no state; `kit` what `readKit` says of the rows; `setup` the weapon setup shown): one for the haste, one for
 * the armour class, one for the five resists (the lowest and the highest) and one for each of the three regenerations, each `{ id, kind, label, figure, state, words, href, rule, open, worn, wornKeys }` (a chip whose rows the page
 * lacks, or whose cap is none, is left out). The state of a regeneration is the gear's alone (the cap is on gear, and buffs add on top): where the rows do not give the gear, the chip has the table's figure and the
 * gear cap and no state ("plain"). The armour class is held to the softcap and a shield's own armour class (`acCap`); where the setup does not say whether a shield is worn, a state comes only from a figure that is
 * under the softcap or over it with the most a shield could add, and else the chip has no state ("plain"). `groups`: the line a phone shows folded, `{ id, label, state }` for the haste, the armour class, the resists and
 * the regenerations (the state of the group: the lowest resist's; the regenerations' when they agree, else "mixed"; a chip with no state is left out); and `key`, what the states mean for the kinds of cap the strip has.
 */
export function capsStrip(table, { scoresHaste = true, kit = null, setup = null } = {}) {
  const chips = [];
  const chip = (id, kind, label, row, figure, state, words, extra = {}) =>
    chips.push({ id, kind, label, figure, state, words, href: row.href, rule: row.rule, open: row.open, worn: null, wornKeys: [], note: null, ...extra });
  const row = (name) => {
    const found = table[name];
    return found && found.cap !== null && Number.isFinite(found.value) ? found : null;
  };
  const haste = row("haste");
  if (haste) {
    const state = scoresHaste ? capState(haste.value, haste.cap) : "unscored";
    const worn = haste.worn > 0 && haste.worn !== haste.value;
    chip("haste", "haste", "Haste", haste, `${haste.shown} of ${haste.capShown}`, state, scoresHaste ? stateWords("haste", state) : UNSCORED_WORDS, worn ? { worn: haste.worn, wornKeys: haste.wornKeys ?? [] } : {});
  }
  const ac = row("ac");
  if (ac) {
    const { cap, from, to } = acCap(ac.cap, setup, kit?.off ?? null);
    const state = cap !== null ? capState(ac.value, cap) : ac.value < from ? "under" : to !== null && ac.value > to ? "over" : null;
    const shield = cap !== null && cap !== from ? { note: `softcap ${grouped(from)} and the shield's ${grouped(cap - from)}` } : {};
    if (state !== null) chip("ac", "ac", "Armour class", ac, `${ac.shown} of ${grouped(cap ?? from)}`, state, stateWords("ac", state), shield);
    else chip("ac", "ac", "Armour class", ac, `${ac.shown} of ${grouped(from)}`, "plain", `Softcap ${grouped(from)}, more with a shield`);
  }
  // the resists: one chip, led by the lowest (the one with room) and naming the highest
  const resists = CAP_KINDS.resist.fields.map((name) => table[name]).filter((one) => one && one.cap !== null && Number.isFinite(one.value));
  if (resists.length > 0) {
    const low = resists.reduce((a, b) => (b.value < a.value ? b : a));
    const high = resists.reduce((a, b) => (b.value > a.value ? b : a));
    const state = capState(low.value, low.cap);
    chip("resist", "resist", "Resists", low, `${low.shown} to ${high.shown} of ${low.capShown}`, state, stateWords("resist", state));
  }
  for (const name of Object.keys(REGEN_STATS)) {
    const regen = row(name);
    if (!regen) continue;
    const gear = kit?.gear?.[name];
    if (Number.isFinite(gear)) {
      const state = capState(gear, regen.cap);
      chip(name, "regen", regen.label, regen, `gear ${grouped(gear)} of ${regen.capShown}`, state, stateWords("regen", state));
    } else chip(name, "regen", regen.label, regen, regen.shown, "plain", `Gear cap ${regen.capShown}`);
  }
  const byId = (id) => chips.find((one) => one.id === id);
  const told = (one) => (one && ["under", "at", "over"].includes(one.state) ? one.state : null);
  const regens = ["hpreg", "manareg", "endreg"].map((id) => told(byId(id))).filter(Boolean);
  const regenState = regens.length === 0 ? null : regens.every((state) => state === regens[0]) ? regens[0] : "mixed";
  const groups = [
    ["haste", "Haste", byId("haste")?.state === "unscored" ? "unscored" : told(byId("haste"))],
    ["ac", "AC", told(byId("ac"))],
    ["resist", "Resists", told(byId("resist"))],
    ["regen", "Regen", regenState],
  ]
    .filter(([, , state]) => state !== null)
    .map(([id, label, state]) => ({ id, label, state }));
  const kinds = new Set(chips.map((one) => one.kind));
  const key = [kinds.has("haste") || kinds.has("resist") ? KEY_AT : null, kinds.has("ac") ? KEY_AC : null, kinds.has("regen") ? KEY_REGEN : null, chips.some((one) => one.open) ? KEY_OPEN : null].filter(Boolean).join(" ");
  return { chips, groups, key };
}

/** The line of a folded strip: "Caps: haste at, AC over, resists under, regen mixed" (commas: a reader that is told to say the marks says no more than the words). */
export function groupsLine(groups) {
  return "Caps: " + groups.map((group) => `${group.label.toLowerCase() === "ac" ? "AC" : group.label.toLowerCase()} ${group.state === "unscored" ? "not scored" : group.state}`).join(", ");
}
