// The presets of the trio page: a row of plain choices for what a kit should be good at, drawn under the switches, and the words that say what a choice gave up and gained.
//
//   initPresets(host, env) -> {ready(), sync(), solved(answer), release()}
//
// `host` is the container the page is made with (`#presets`, with the expander "Adjust the weights yourself" already in it, which holds the page's own priorities); the row, the sentence and the result are drawn into it,
// before the expander. `env` is what the page gives (`doc`, `win`, `load(url)`: the page's reader of a JSON file, `release`, `groups`: the weight groups of the page in the order of its `w`, `own` and `ownP`: the values of
// the build's own weights (every slider at x1, every priority Normal), `view()`: the view the page shows (all of it: at least {role, weights, priorities}), `reveal()`: opens the expander when an address sets values no preset has, `onView(callback)`: told after the page has drawn a view (it gives back what takes the
// callback away), `choose({weights, priorities})`: applies those values to the page as any switch does and says when it has, `loadOwn()`: reads the build's own weights, `counted(role)`: for each stat of the control whether
// the build weighs it (null while that is not read), `baseline()`: the balanced kit of the view shown ({kit: [{key}|null], totals, value} of the shard, or null where no shard has one), `rows()`: the 22 rows of Wear
// this, `ownValue(answer)`: the value of the answered kit under the build's own weights, or null, `announce(text)` and `words: {fmtSigned}`).
//
// A preset is nothing but a position of the controls the page has: its values are the `w` (a character for each weight group: h for x0.5, 1, 2 for x2) and the `p` (a character for each of eight stats: 0 l n h t)
// that the page writes into the address, so choosing one asks the page for a view like any other, the page works the kit out as it does for any weights (asking the visitor first, with Stop), and a link to a preset is an
// ordinary weights link. This file makes those two strings from the multipliers of the file of the presets (`valuesOf`); the build's own makers (trioforge/site/presets.py `address_values`) make the same ones, and a
// test holds the two to the same strings. A stat that the build does not weigh is never a choice (the page makes it Normal), so a choice is made after the build's own weights are read, with those steps left Normal.
//
// The control is the row of radio buttons of the page's own kind (as the build choice is). The preset that stands is the one whose values the page shows for the build shown, whatever way they came (a click, an
// address, the controls under the expander): a page that shows other values stands at none, and says that they are the visitor's own. A preset that a build is not offered for, or that moves only what the trio does not weigh (`data-nomana` on the host: no mana pool), is out of sight for it, unless it is the
// one that stands; a build with no choice but Balanced has no row, and gives up the room kept for it (`data-bare`). After the kit is worked out the result says what it gives up and gains against the balanced kit of the same view (`describeChange`), marks the rows that differ, and, a moment after, what it is worth
// under the build's own weights as a share of the balanced kit's value (one more call, a short one: the value of a kit). The answers of presets are kept by the page's code for the page's life, so that going back to a
// preset asks the server for nothing.
//
// Everything is text (textContent, never markup).

/** Where the file is, by a fixed address (like the list of the pictures of the items). */
export const FILE = "/data/presets.json";
/** The stats of the page's priorities control, in its order, and the character of each step in the address's `p` (priorities.js, which this file may not import: a test holds the two equal). */
export const STAT_IDS = Object.freeze(["hp", "ac", "mana", "atk", "dex", "haste", "resists", "end"]);
const STEP_CHARACTER = new Map([[0, "0"], [0.5, "l"], [1, "n"], [2, "h"], [4, "t"]]);
const POSITION_CHARACTER = new Map([[0.5, "h"], [1, "1"], [2, "2"]]);
const NORMAL = "n";
const OWN_POSITION = "1";
/** The weights of the totals the result speaks of, in the order it says them, and what each is called. A resist is one of the five (see RESISTS). */
const SAYS = [["hp", "hit points"], ["ac", "armor class"], ["mana", "mana"], ["end", "endurance"], ["atk", "attack"], ["haste", "haste"], ["hpreg", "hit point regeneration"], ["manareg", "mana regeneration"], ["endreg", "endurance regeneration"]];
/** The five resists, as the totals of the page name them (the service's names for them are mapped by `fromService`). */
const RESISTS = [["fr", "fire"], ["cr", "cold"], ["mr", "magic"], ["pr", "poison"], ["dr", "disease"]];
const SERVICE_NAMES = Object.freeze({ fire: "fr", cold: "cr", magic: "mr", poison: "pr", disease: "dr" });
const MOST_SAID = 4;
/** A regeneration that moves by less than this is not worth a word (a point or two of regeneration is a rounding of the totals). */
const LEAST_REGEN = 8;
const LEGEND = "What should this kit be good at?";
/** What the row says when the values are no preset's: the control that sets them is named (the priorities are under the expander, the sliders under Assumptions, Weights). */
const OWN_PRIORITIES = "Your own priorities, set under Adjust the weights yourself.";
const OWN_SLIDERS = "Your own slider positions, set under Assumptions, Weights.";
const OWN_BOTH = "Your own priorities and slider positions: the priorities are under Adjust the weights yourself, the sliders under Assumptions, Weights.";
/** The button "Resists first" of the expander (priorities.js, which this file may not import: a test holds the two values equal): resists Top and armor class Low, a stronger choice than the preset Hard-instance resists. */
export const RESISTS_FIRST_P = "nlnnnntn";
const RESISTS_FIRST_SAYS = "Resists first, from the button under Adjust the weights yourself: resists at Top and armor class at Low.";
const NO_COMPARE = "The balanced kit of this view is not at hand, so no comparison is shown.";
const NOTHING_CHANGES = "This changes nothing for this kit:";
const SAME_KIT = `${NOTHING_CHANGES} the balanced kit is already the best under these weights.`;
const NOTHING_HERE = `${NOTHING_CHANGES} this build does not weigh what the preset moves.`;
const CHANGED = "changed";
const SPEAK_MS = 600;
const PLACES = 22;
/** The places of a kit that are a pair of one kind (the two ears, wrists, rings and Any places): the solver puts a pair's items in the order of their keys, so which of the two holds an item depends on the other items worn. */
export const PAIRS = Object.freeze([[2, 3], [8, 9], [11, 12], [18, 19]].map((pair) => Object.freeze(pair)));
/** The stats of the control that each slider group moves (a group that moves none of them, regeneration, is never taken to be moving nothing). */
const GROUP_STATS = Object.freeze({ AC: ["ac"], MANA: ["mana"], "ATK+HASTE": ["atk", "haste"], SV: ["resists"], regen: [] });

// ---- the data ------------------------------------------------------------------------------------------------------------------

const isTable = (value) => value !== null && typeof value === "object" && !Array.isArray(value);

/**
 * The presets of the file, in its order, each `{id, label, says, sets: Map<build, {p, g, words}>}`; a file that is not what the build writes (a version that is not 1, a stat or group or number that is not one of the
 * control, a build with no words) is refused as a whole, so that nothing of it is half used.
 */
export function parsePresets(document) {
  if (!isTable(document) || document.v !== 1 || !Array.isArray(document.presets) || document.presets.length === 0) throw new Error("not the file of the presets");
  const seen = new Set();
  return document.presets.map((entry) => {
    if (!isTable(entry) || typeof entry.id !== "string" || typeof entry.label !== "string" || typeof entry.says !== "string" || !isTable(entry.sets) || seen.has(entry.id)) throw new Error("not a preset");
    seen.add(entry.id);
    const sets = new Map();
    for (const [build, made] of Object.entries(entry.sets)) {
      if (!isTable(made) || !isTable(made.p) || !isTable(made.g) || typeof made.words !== "string") throw new Error("not what a preset sets");
      if (!Object.entries(made.p).every(([stat, multiplier]) => STAT_IDS.includes(stat) && STEP_CHARACTER.has(multiplier) && multiplier !== 1)) throw new Error("not a priority");
      if (!Object.entries(made.g).every(([, position]) => POSITION_CHARACTER.has(position) && position !== 1)) throw new Error("not a slider position");
      sets.set(build, { p: { ...made.p }, g: { ...made.g }, words: made.words });
    }
    return { id: entry.id, label: entry.label, says: entry.says, sets };
  });
}

/**
 * The address values of what a preset sets for a build: `weights` has a character for each weight group of the page (`groups`, in the page's order: h for x0.5, 1, 2 for x2) and `priorities` a character for each of
 * the eight stats (0 l n h t). With `counted` (for each stat, whether the build weighs it) a stat the build does not weigh stays Normal, as the page keeps it.
 */
export function valuesOf(made, groups, counted = null) {
  const weights = groups.map((group) => POSITION_CHARACTER.get(made.g[group] ?? 1) ?? OWN_POSITION).join("");
  const priorities = STAT_IDS.map((stat, index) => (counted !== null && counted[index] === false ? NORMAL : (STEP_CHARACTER.get(made.p[stat] ?? 1) ?? NORMAL))).join("");
  return { weights, priorities };
}

// ---- what a choice gave up and gained --------------------------------------------------------------------------------------------

/** The totals of an answer of the service, named as the page names them (the resists are fr, cr, mr, pr and dr there, and fire ... disease in the service's answer). Fresh. */
export function fromService(totals) {
  const made = {};
  for (const [name, value] of Object.entries(totals)) made[SERVICE_NAMES[name] ?? name] = value;
  return made;
}

const signed = (words, number) => words.fmtSigned(number);

/**
 * What changed in the totals, as the parts of a sentence: `gains` and `gives` (each a list of "+361 hit points" ...), the biggest change of a stat first (a change counts by its share of the stat it changes, so that a
 * few points of mana do not stand before hundreds of hit points), at most MOST_SAID of each. The five resists are one part when they move by the same amount ("+38 to each resist"), a range when they all move
 * one way ("+31 to +52 on the five resists"), and apart when they do not.
 */
export function describeChange(before, after, words) {
  const gains = [];
  const gives = [];
  const put = (list, size, text) => list.push({ size, text });
  const take = (name) => (Number.isFinite(after[name]) && Number.isFinite(before[name]) ? after[name] - before[name] : 0);
  for (const [name, label] of SAYS) {
    const change = take(name);
    if (change === 0 || (name.endsWith("reg") && Math.abs(change) < LEAST_REGEN)) continue;
    const text = name === "haste" ? `${change > 0 ? "+" : "−"}${Math.abs(change)}% haste` : `${signed(words, change)} ${label}`;
    put(change > 0 ? gains : gives, Math.abs(change) / Math.max(1, Math.abs(before[name])), text);
  }
  const moved = RESISTS.map(([name, label]) => [label, take(name), Math.abs(before[name] ?? 0)]);
  const some = moved.filter(([, change]) => change !== 0);
  if (some.length > 0) {
    const share = Math.max(...some.map(([, change, was]) => Math.abs(change) / Math.max(1, was)));
    const ups = moved.filter(([, change]) => change > 0);
    const downs = moved.filter(([, change]) => change < 0);
    if (moved.every(([, change]) => change === moved[0][1])) put(moved[0][1] > 0 ? gains : gives, share, `${signed(words, moved[0][1])} to each resist`);
    else if (downs.length === 0 && ups.length > 0) {
      const changes = moved.map(([, change]) => change);
      put(gains, share, `${signed(words, Math.min(...changes))} to ${signed(words, Math.max(...changes))} on the five resists`);
    } else if (ups.length === 0 && downs.length > 0) {
      const changes = moved.map(([, change]) => change);
      put(gives, share, `${signed(words, Math.max(...changes))} to ${signed(words, Math.min(...changes))} on the five resists`);
    } else {
      for (const [label, change, was] of some) put(change > 0 ? gains : gives, Math.abs(change) / Math.max(1, was), `${signed(words, change)} ${label} resist`);
    }
  }
  const order = (list) => list.sort((a, b) => b.size - a.size).slice(0, MOST_SAID).map((entry) => entry.text);
  return { gains: order(gains), gives: order(gives) };
}

/** A share of a value as the result says it: a whole number from 10, a tenth below, and never over 100 (a kit that scores the same under another set of weights is the same kit's worth). */
export function sharePercent(ratio) {
  if (!Number.isFinite(ratio) || ratio <= 0) return null;
  const percent = Math.min(100, ratio * 100);
  const tenth = Math.round(percent * 10) / 10;
  return `${Number.isInteger(tenth) ? tenth : tenth.toFixed(1)}%`;
}

/**
 * The places of the answered kit that hold an item the balanced kit does not have there, in the order of the table (by item key; an empty place is a place). Of a pair of one kind (`PAIRS`) the two places count
 * together: a place that holds what it held is unchanged, and of the rest an item that the balanced kit wore in the other place of the pair only changed ear, which is not a change.
 */
export function changedPlaces(baseKit, items) {
  const key = (kit, at) => kit[at]?.key ?? null;
  const paired = new Set(PAIRS.flat());
  const out = [];
  for (let at = 0; at < PLACES; at += 1) {
    if (!paired.has(at) && key(baseKit, at) !== key(items, at)) out.push(at);
  }
  for (const pair of PAIRS) {
    const left = new Map();
    for (const at of pair) left.set(key(baseKit, at), (left.get(key(baseKit, at)) ?? 0) + 1);
    const moved = pair.filter((at) => key(items, at) !== key(baseKit, at)); // (the places that hold what they held take it out of what is left)
    for (const at of pair) if (!moved.includes(at)) left.set(key(items, at), left.get(key(items, at)) - 1);
    for (const at of moved) {
      const now = key(items, at);
      if ((left.get(now) ?? 0) > 0) left.set(now, left.get(now) - 1);
      else out.push(at);
    }
  }
  return out.sort((a, b) => a - b);
}

/** What a preset moves for a build, as the stats of the control (a slider group is the stats it moves). */
function movedStats(made) {
  return [...Object.keys(made.p), ...Object.keys(made.g).flatMap((group) => GROUP_STATS[group] ?? [])];
}

/** Whether a preset moves nothing that the trio weighs (`unweighed`: the stats it does not): such a preset cannot change a kit. Balanced moves nothing at all and is never this. */
export function movesNothing(made, unweighed) {
  const moved = movedStats(made);
  const slid = Object.keys(made.g).some((group) => (GROUP_STATS[group] ?? []).length === 0);
  return !slid && moved.length > 0 && moved.every((stat) => unweighed.includes(stat));
}

/** The sentence that says the result: how many slots differ, what it gains and gives up in the totals, and what the kit is worth under the build's own weights against the balanced kit (when that is known). */
export function resultText({ changed, change, share, pending }) {
  const places = changed === 1 ? "1 slot differs" : `${changed} slots differ`;
  const parts = [`${places} from the balanced kit.`];
  if (change !== null) {
    if (change.gains.length > 0) parts.push(`It gains ${change.gains.join(", ")}.`);
    if (change.gives.length > 0) parts.push(`It gives up ${change.gives.join(", ")}.`);
    if (change.gains.length === 0 && change.gives.length === 0) parts.push("Its totals are the same.");
  }
  if (share !== null) parts.push(`Under the build's own weights it is worth ${share} of the balanced kit.`);
  else if (pending === true) parts.push("What it is worth under the build's own weights is being worked out.");
  return parts.join(" ");
}

// ---- the control -------------------------------------------------------------------------------------------------------------

export function initPresets(host, env) {
  const { doc, win, words } = env;
  const el = (tag, attributes = {}, ...children) => {
    const node = doc.createElement(tag);
    for (const [name, value] of Object.entries(attributes)) {
      if (name === "text") node.textContent = value;
      else node.setAttribute(name, value === true ? "" : value);
    }
    node.append(...children);
    return node;
  };

  let list = [];
  let drawn = false;
  let noEffect = null; // a preset that was chosen and changes nothing for this build ({id, role}): it stands while the page shows the balanced values
  let made = 0; // the number of the latest view or answer: a value that comes after another is not drawn
  let started = false; // whether the row has been put in the state of the view once (the first time is the page's own moment, not the visitor's)
  const worth = new Map(); // what a kit is worth under the build's own weights, for the view and the kit it was asked for (a preset chosen again is not asked about again)

  const radios = new Map();
  const wrappers = new Map();
  const set = el("fieldset", { class: "control seg", id: "preset-set" }, el("legend", { text: LEGEND }));
  const items = el("div", { class: "seg-items" });
  set.append(items);
  const says = el("p", { class: "hint", id: "preset-says" });
  const result = el("p", { class: "hint", id: "preset-result" });
  set.setAttribute("aria-describedby", "preset-says preset-result");

  /** The stats that the trio has no use for whatever the build (a trio with no mana pool: the page is made with the mark `data-nomana`), which a preset that moves only these cannot change the kit by. */
  const unweighed = () => (host.hasAttribute("data-nomana") ? ["mana"] : []);

  /** Whether a build is offered a preset: the file has it for the build, and it moves something that the trio weighs (a preset that cannot change the kit is not offered, with no call to find out). */
  const offered = (preset, role) => preset.sets.has(role) && !movesNothing(preset.sets.get(role), unweighed());

  /** The values a preset sets for a build now: the page's own steps, with the stats the build does not weigh left Normal (the page keeps them so). */
  const valuesFor = (preset, role) => valuesOf(preset.sets.get(role), env.groups, env.counted(role));

  /** The preset that stands for the view the page shows: the one whose values for this build are the page's (every preset is tried, Balanced first), or null. */
  function standing(view) {
    const own = view.weights === env.own && view.priorities === env.ownP;
    if (noEffect !== null && noEffect.role === view.role && own) return noEffect.id;
    for (const preset of list) {
      if (!offered(preset, view.role)) continue;
      const values = valuesFor(preset, view.role);
      if (values.weights === view.weights && values.priorities === view.priorities) return preset.id;
    }
    return null;
  }

  function draw(rest) {
    list = rest;
    for (const preset of list) {
      const input = el("input", { type: "radio", name: "preset", id: `preset-${preset.id}`, value: preset.id });
      radios.set(preset.id, input);
      const wrapper = el("span", { class: "seg-item" }, input, el("label", { for: input.id, text: preset.label }));
      wrappers.set(preset.id, wrapper);
      items.append(wrapper);
    }
    set.addEventListener("change", (event) => {
      const id = event.target?.value;
      const preset = list.find((one) => one.id === id);
      if (preset !== undefined && event.target.checked) choose(preset);
    });
    host.prepend(set, says, result);
  }

  /** The words under the row: the sentence of the preset that stands, and what it sets for the build shown. */
  function paintSays(view, id) {
    const preset = list.find((one) => one.id === id);
    if (preset === undefined) {
      const steps = view.priorities !== env.ownP;
      const sliders = view.weights !== env.own;
      if (steps && !sliders && view.priorities === RESISTS_FIRST_P) says.textContent = RESISTS_FIRST_SAYS;
      else says.textContent = steps && sliders ? OWN_BOTH : sliders ? OWN_SLIDERS : OWN_PRIORITIES;
      return;
    }
    const made = preset.sets.get(view.role);
    const moved = made !== undefined && preset.id !== "balanced" && !(noEffect !== null && noEffect.id === preset.id);
    says.textContent = moved ? `${preset.says} It sets ${made.words}.` : preset.says;
  }

  /** Put the row in the state the page shows: the preset that stands is checked, a preset the build is not offered for is out of sight, and what an earlier answer said goes with the kit it was for. */
  function sync() {
    if (!drawn) return;
    const view = env.view();
    const id = standing(view);
    for (const preset of list) {
      radios.get(preset.id).checked = preset.id === id;
      wrappers.get(preset.id).hidden = !offered(preset, view.role) && preset.id !== id;
    }
    // a build that is offered no choice but Balanced has no row at all, and gives up the room that was kept for it
    const bare = (id === null || id === "balanced") && !list.some((preset) => preset.id !== "balanced" && offered(preset, view.role));
    for (const node of [set, says, result]) node.hidden = bare;
    host.toggleAttribute("data-bare", bare);
    paintSays(view, id);
    // the room of the result is kept while a preset stands (see the stylesheet); a view the visitor moves on to with none standing gives it up (a move of the visitor is no layout shift)
    const chosen = id !== null && id !== "balanced";
    if (chosen) host.setAttribute("data-chosen", "");
    else if (started) host.removeAttribute("data-chosen");
    started = true;
    made += 1; // (an answer or a value for the view before is not drawn)
    result.textContent = "";
    clearMarks();
    if (noEffect !== null) {
      if (noEffect.role === view.role && id === noEffect.id) {
        result.textContent = NOTHING_HERE;
        announceLater(NOTHING_HERE, made);
      } else noEffect = null;
    }
  }

  /** The visitor chose a preset: the page is asked for the view of its values (Balanced is the shard's, and no server is asked). */
  async function choose(preset) {
    const view = env.view();
    if (!offered(preset, view.role)) return;
    host.toggleAttribute("data-chosen", preset.id !== "balanced"); // (in the moment of the click: the room of the result is kept before its words come, which is seconds later, and given up for Balanced)
    noEffect = null;
    try {
      if (preset.id !== "balanced") await env.loadOwn();
    } catch {
      sync();
      return; // (the page says that the weights could not be had)
    }
    const values = preset.id === "balanced" ? { weights: env.own, priorities: env.ownP } : valuesFor(preset, view.role);
    if (preset.id !== "balanced" && values.weights === env.own && values.priorities === env.ownP) noEffect = { id: preset.id, role: view.role };
    await env.choose(values, preset.label);
  }

  // ---- the rows that changed -------------------------------------------------------------------------------------------------

  function clearMarks() {
    for (const row of env.rows()) {
      row.removeAttribute("data-changed");
      row.querySelector(".kit-changed")?.remove();
    }
  }

  function mark(places) {
    clearMarks();
    const rows = env.rows();
    for (const at of places) {
      const row = rows[at];
      if (row === undefined) continue;
      row.setAttribute("data-changed", "");
      row.querySelector('[data-f="name"]')?.after(el("span", { class: "kit-changed", text: CHANGED })); // (beside the name of the item, in no text of its own: the stylesheet gives it its space)
    }
  }

  // ---- the answer --------------------------------------------------------------------------------------------------------------------

  /**
   * The page drew the optimizer's answer for the view it shows (`items`: the 22 places in the page's own shape, `tier`, `value`, and `totals` when the answer has them): if the values are a preset's, the result says
   * what it gave up and gained against the balanced kit of the same view, marks the rows that differ, and a moment later says what the kit is worth under the build's own weights.
   */
  function solved(answer) {
    if (!drawn) return;
    const view = env.view();
    const id = standing(view);
    if (id === null || id === "balanced") return;
    const base = env.baseline();
    const mine = made;
    if (base === null) {
      result.textContent = NO_COMPARE;
      announceLater(NO_COMPARE, mine);
      return;
    }
    const places = changedPlaces(base.kit, answer.items);
    mark(places);
    if (places.length === 0) {
      result.textContent = SAME_KIT;
      announceLater(result.textContent, mine);
      return;
    }
    const change = isTable(answer.totals) && isTable(base.totals) ? describeChange(base.totals, fromService(answer.totals), words) : null;
    const say = (share, pending) => {
      result.textContent = resultText({ changed: places.length, change, share, pending });
    };
    say(null, true);
    announceLater(result.textContent, mine);
    const asked = worthKey(view, answer);
    Promise.resolve()
      .then(() => (worth.has(asked) ? worth.get(asked) : env.ownValue(answer)))
      .then((value) => {
        if (typeof value === "number") worth.set(asked, value);
        if (mine !== made) return;
        const share = typeof value === "number" && base.value > 0 ? sharePercent(value / base.value) : null;
        say(share, false);
        announceLater(result.textContent, mine);
      })
      .catch(() => {
        if (mine !== made) return;
        say(null, false);
        announceLater(result.textContent, mine);
      });
  }

  /** What a value of a kit is asked for: the view (all of it, as the page gives it) and the kit with its tier. */
  function worthKey(view, answer) {
    return JSON.stringify([view, answer.tier, answer.items.map((item) => item?.key ?? null)]);
  }

  /** Said to a screen reader a moment after the page's own announcement of the change (the page has one live region), and only while it is still the latest. */
  function announceLater(text, mine) {
    win.setTimeout(() => {
      if (mine === made && result.textContent === text) env.announce(text);
    }, SPEAK_MS);
  }

  /** Load the file and draw the row; resolves when it is drawn (or fails, quietly: the page works without it). */
  async function ready() {
    const document = await env.load(FILE);
    if (env.release !== null && env.release !== undefined && document?.release !== env.release) throw new Error("the file is of another release");
    draw(parsePresets(document));
    drawn = true;
    host.setAttribute("data-ready", "");
    sync();
    // an address that sets values no preset has: the state it sets is shown (the expander opens), as the page shows any state an address sets
    const view = env.view();
    if (standing(view) === null && (view.weights !== env.own || view.priorities !== env.ownP)) env.reveal?.();
  }

  const stop = env.onView(sync);
  return { ready, sync, solved, release: () => stop() };
}
