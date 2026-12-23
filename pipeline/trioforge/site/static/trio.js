// The trio page: the race, role, tier and assumption switches.
//
// The page arrives with its default answer already in it. This code changes nothing until a switch changes (or the address
// asks for another view); then it fetches the data file for that buff set (of the one evidence level the page is made from), picks the scenario, and writes the
// answer into the elements that are already there. Text goes in with textContent only (the name of an item in Wear this is a link to the page of the item where the page
// says its items have pages: one element, made with the DOM, holding that text). If a fetch fails, the answer on the
// page stays, the controls go back to what the page shows, and a message says so, says what went back, and offers to try again.
//
// What a visitor who cannot see the page is told: #status holds what went wrong or what was changed under the visitor's hands
// (it is always on the page, empty, so that the first message is announced), and #announce says what each change of a switch
// made of the view, with the kit value, so that two changes never sound alike. On a phone the switches hide behind one line that says
// what is shown and a Change button; the rest of the page reads the same whether they are open or not.
//
// Every data file names the release it was made from, and the page names the release it was built for. A file of another release (the
// site was published again while the page was open) is not used: the page says that the data was updated and offers a reload.
//
// The Upgrade section at the end of the page has its controls in the page, and its code (ui/upgrade-input.js and what it uses) is a chunk of its own that is not
// loaded until the section is used: the first focus or click on it, or a file dragged over or dropped on it. The code of the section then takes it from there; this code
// only keeps a file that comes before it, says in the page's own status when the data of the site is newer than the page, says in the section's own line (with a Reload button: a
// browser keeps a failed module fetch until the page is reloaded, so a Try again could not work) when the code of the section could not be had or would not start, and cancels,
// from the first moment and for good, every drag of a file (the browser would open it in place of the page).
// What the section needs of the page it is given when it starts: the view the page shows (`view`, and `onView`, which says when that changed), and the words of the kit (`words`:
// the code of the section is not allowed to import format.js, which the page script imports: the build would then load a shared chunk with the page).
//
// The section Get these first (a closed details below Wear this, with its summary and an empty container in the page) is drawn by `paintCommon` from the shard of the view the page shows: the items that
// the best kits of the roles have in common at that race and tier (ui/common-items.js works that out). It is drawn by the path that draws Wear this, so it follows the race, the tier and the shard, and
// not the role or the weapons (it is not drawn again for those); it is emptied, never left holding the list of another shard, while a shard it has not got is loading; and it says nothing when a shard
// does not load (it is closed again, with its summary as the page has it). The baked answer has no shard behind it, and nothing is fetched for the section before it is asked for: opening it loads the
// shard of the default view, unless a change of view has loaded one and drawn the section already.
//
// The sliders and the buff choices. The Buffs assumption offers the own buffs, the common group buffs and the full raid, and an Enchanter in the group; the Weights assumption has a slider for each weight
// group of the trio's bundle (its names are the `data-groups` of the page), with the positions x0.5, x1 and x2. The shards answer the own buffs and the common group buffs with every slider at x1 (the
// precomputed answers: `view.exact`); every other combination is worked out by the optimizer in the visitor's browser, for the view the page shows, and its kit takes the place of the shard's
// in Wear this. The code for that (ui/weights.js: the sliders, the request, the answer area, the item list the answer's names are read from) is a chunk of its own, loaded the first time
// one of the controls is used or the address asks for a combination the shards lack; the page script only keeps the state (`state.buffs`, one of own, group, group+enchanter and raid, and
// `state.weights`, a character for each group: h, 1 or 2), writes it in the address (`buffs` and `w`, which is left out when every slider is at x1) and in the lines that say what is assumed, and gives
// the chunk what it draws the answer with. The answer of the optimizer is announced through #announce, once, and never when it is for settings that are no longer shown.
//
// The reincarnations. A select under the buff choices (the count of times the player has reincarnated a full trio at level 50, 0 to 49; `state.reinc`, `reinc` in the address, left out when it is 0; a whole number
// above 49 opens as 49 and any other value the select does not have as 0; the page is made with the count 0 alone and the code makes the others) raises the cap of every attribute (STR, STA, AGI, DEX, WIS, INT, CHA), which the shards, made for a player who has not reincarnated, do not know: any count above 0 is a view no shard answers, and the
// optimizer works it out in the visitor's browser, as it does the sliders and the priorities (`scenario.reincarnations` of the request). The numbers of the cap are the select's own (`data-cap`, `data-step`,
// `data-limit`, which the build writes from the rule of the model), and the note under it says the cap a count makes.
//
// The backstab weapon. On a trio with a Rogue a select near the weapon choices (`#sw-stab`, `state.stab`: "" for no requirement, `any` or `main`; `stab` in the address, only when it is not off, and a word the select has not
// opens as off) asks that the kit hold a piercing weapon a Rogue can use, in the main hand, the off hand or an Any place (`any`) or in the main hand (`main`). A constraint, not a weight: the shards, made with no requirement, do not
// know it, so any other word is a view no shard answers and the optimizer works it out in the visitor's browser, as it does the sliders (`scenario.backstab` of the request, which the best kit alone takes), with no runner-ups.
// While it works, and after a stop or a failure, the table holds the kit with no requirement and the line of the answer area says so. The page has the option for no requirement alone (the code makes the other two).
//
// The priorities. A control under the choices (priorities.js: a select for each of eight stats, five steps each, drawn by this script at its start into room that the stylesheet keeps, so that nothing moves)
// sets how much each stat counts for the visitor: the role's own weight times 0, 0.5, 1, 2 or 4. A choice is part of the view as the sliders are (`state.priorities`, a character for each stat, `n` for Normal;
// `p` in the address, left out when every step is Normal, and a `p` that this page cannot take is ignored whole, with a word of it), and every step Normal is the page that was made: the shards answer it.
// Any other choice is worked out by the optimizer in the visitor's browser, by the chunk of the weights, with the choice's custom weights in the request (ui/priority-weights.js; the role's own weights it is made of
// are read from the bundle of the trio by that chunk, which `apply` waits for before it shows such a view), and the chunk says in one line near the kit that the kit is the browser's, with a Reset. The same chunk,
// when the visitor asks (the button under the control), says what one more point of a stat is worth on the kit that Wear this draws now (`kitForRates`, `drawn`).
//
// A line under the kit points to the Upgrade section ("Not there yet? Upgrade, below, works out your next pieces from what you own."): a player who asked for a path of upgrades had not found the section at the end of the page.
// It is made at the start (`drawUpgradePointer`), once, and its first word links to the heading of the section.
//
// The line about the backstab. A trio with a Rogue has `data-piercing` on its page (the places of the baked kit that hold a piercing weapon) and its shards have `piercing` (which of their items are piercing weapons: the stats a row
// says do not tell the skill, and the item table is the optimizer's to load). From either, or from the item table when the optimizer worked the kit out (ui/weights.js), the line under the kit says whether the kit holds a piercing
// weapon in the main hand, the off hand or an Any place and names it (`paintBackstab`); a kit of a file that does not say gets no line.
//
// The glance block (`#glance`, in the answer: above the kit table, and on a phone under it). The page is made with all of it for the view it opens on: the verdict on the weapons (which setup is best, by how much, and what
// the table shows), a button for each other setup, "Compare the setups", and the strip of the caps; view.py says the words and a test holds them to weapons.js. No script of the block is loaded as the page starts. The
// page script binds the buttons (a press of a setup button chooses it through the page's own setup control, so there is one way to change the weapons and one address; the strip's line opens and closes it), and loads the
// chunk of the block (ui/glance.js) when the block has to say something else than it was made with: when a view is drawn (a switch, or an address that asks for another view than the page's own) or when
// "Compare the setups" is opened. The chunk says the verdict again from the shard of the view (weapons.js `weaponsVerdict`, with the setup the page opens on as best) and draws the strip from the totals table and the rows of
// the kit, after they are drawn, and from nothing else, so that the two can never say different numbers. "Compare the setups" is a chunk of its own (ui/compare.js), loaded with the shard of the view the first time it is opened.
//
// Two things make the page load the code of the section at the start, without a first use: a kit link (a shared kit is shown at the top of the page, which needs the item table) and
// gear that the visitor asked the device to remember (it is restored into the list). The check for the second is one guarded read of the device, and nothing more is loaded
// for a page that has neither. The section is given the kit link that came in the address (`kit`, what first.js took out of it), where the gear is kept (`remember`: the key, the
// storage, which may be none, and what was stored, which may be nothing: the page script knows the key and no more of the format), and what a shared kit needs to be valued under the
// view the page shows (`valueView`: the role, buffs and evidence level of the view, the level being the one the page is made from, and no more: the kit's own hands give its weapon setup and its own items its haste, and the page's
// weapon switch and tier switch, which move the haste of the page's own answer, are not part of it; `words.raceName`, `words.viewText` and `words.setupText`).

import { getStorage } from "./theme.js";
import { DASH, EMPTY_NAME, EN_DASH, NO_UPGRADE_ARRIVAL, arrivalRow, arrivalText, deityText, displayInt, fmtInt, fmtSigned, hasteChip, hasteWords, negativesKitWords, overSoftcapText, reachText, reachWords, tierLabel } from "./format.js";
import { parseIcons, parseRobust, parseRunnerups, parseShard } from "./shard.js";
import { commonItems } from "./ui/common-items.js";
import { OWN_PRIORITIES, PRESET_ROLES, drawPriorities, parsePriorities, sayPriorities } from "./priorities.js";

const SWITCHES = '#sw-race, #sw-tier, input[name="role"], input[name="setup"], input[name="buffs"], #buffs-ench, #buffs-haste, #sw-reinc, #sw-reinc55, #sw-stab';
const EXTRAS = ["runnerups", "robust"];
const NOT_LOADED = "Couldn't load this view; try again.";
const UPDATED = "Data updated, reload the page to see the new data.";
const SECTION_UPDATED = "Data updated, reload the page to see this section.";
const NOT_LOADED_UPGRADE = "Couldn't load the Upgrade section. Reload the page to try again.";
const NOT_LOADED_WEIGHTS = "Couldn't load the weights. Reload the page to try again.";
/** The weights in the address (`w`) that this page cannot take: a character for each weight group, h (x0.5), 1 or 2 (x2), and no more or fewer. */
const BAD_WEIGHTS = "The weights in the address do not fit the sliders of this page, so the role's own weights are shown.";
const OWN_WEIGHTS = "role's own";
/** The priorities in the address (`p`) that this page cannot take: a character of 0 l n h t for each of the eight stats, and no more or fewer, given once. */
const BAD_PRIORITIES = "The priorities in the address do not fit this page, so every step is Normal.";
const YOUR_PRIORITIES = "your priorities";
const NOT_LOADED_PRIORITIES = "Couldn't load the code or the weights for the priorities.";
/** Every stat of the control Off (or not weighed by the build): the only weight left is charisma, which is nothing to optimise. */
const ALL_OFF = "Every priority is off: nothing to optimise. Raise one, or Reset.";
/** The first word of the folded line of the assumptions: it says so when one of them is not the page's own, without the line being opened. */
const ASSUMPTIONS = "Assumptions";
const ASSUMPTIONS_CHANGED = "Assumptions changed";
/** What the Weights line says of sliders that are moved until the code that knows their words has come. */
const CUSTOM_WEIGHTS = "custom";
const POSITIONS = /^[h12]+$/;
/** The buff sets the optimizer works out for the visitor: the full raid and the group with an Enchanter (the shards have the own buffs and the common group buffs). */
const ENCHANTER = "group+enchanter";
/** What the address says for it: a word, with no plus sign for a browser to read as a space. The older spelling, group+enchanter, is read too, escaped or not. */
const ENCHANTER_WORD = "enchanter";
/** The end of the key of a buff set that keeps the haste of the spells (`group+haste`): the bundle's twin of the set, which "I have a haste spell" solves with (HASTE_SUFFIX of engine/profile.js). The page holds the choice in the buff code, and the address says it with `haste=1`. */
const HASTE = "+haste";
const HASTE_PARAM = "haste";
/** The reincarnations in the address: the count, only when it is above 0 (the page writes no other), and only a count the select has. */
const REINC_PARAM = "reinc";
const REINC55_PARAM = "reinc55"; // (the reincarnations done at level 55, which give 11 points of cap where the others give 10: left out at 0, as the first is)
/** The backstab requirement in the address: the word, only when it is not off. The choices of the select after "No requirement", the word of the address and the words of the select (the page has none of them: the code makes them). */
const STAB_PARAM = "stab";
const STAB_CHOICES = [["any", "A piercer in a hand or an Any slot"], ["main", "A piercer in the main hand"]];
/** A whole number written as digits, with no sign, no point and no zero in front (0 itself is one). */
const WHOLE_COUNT = /^(?:0|[1-9][0-9]*)$/;
/** The attributes of the stats an answer of the optimizer says, in the order it says them (the evaluator's: CONSTANTS.attributes of engine/evaluate.js). */
const STAT_NAMES = ["STR", "STA", "AGI", "DEX", "WIS", "INT", "CHA"];
/** A buff code without the haste of the spells. */
const withoutHaste = (code) => (code.endsWith(HASTE) ? code.slice(0, -HASTE.length) : code);
/** What starts the Upgrade section: a focus or a click on one of its controls, or a file brought to it (the file input's own choice comes as a change). */
const UPGRADE_EVENTS = ["focusin", "click", "dragenter", "dragover", "drop", "change"];
const UPGRADE_CONTROLS = "input, select, button, label";
/** Where the gear a visitor asked the device to remember is kept (the format is the section's: this file reads nothing of it). */
const GEAR_KEY = "trioforge-gear";
const KIT_NOT_LOADED = "Couldn't load the shared kit. Reload the page to try again.";
const NOT_LOADED_EXALT = "Couldn't load the effects. Reload the page to try again.";
const NOT_LOADED_PETS = "Couldn't load pet gear. Reload the page to try again.";
const LOADING_PETS = "Loading pet gear…";
/** The two files of the section Effects to exalt, as the page names them: the shared one and the trio's (the section only fetches an address of this form). */
const EXALT_FILES = /^\/data\/(?:[a-z]{3}-[a-z]{3}-[a-z]{3}\/)?(?:effects|exalt)\.json$/;
const NO_KIT = Object.freeze({ payload: null, source: null, cleared: false });
/** What the sections are given of the spoiler filter when the page has none (the tests that start a page without it): nothing is hidden. */
const NO_SPOIL = Object.freeze({ hides: () => false, reveal: () => {}, active: () => false });
/** Where the pages of the items are. The build writes it as the `data-items` of the page when every item the page can show has a page, and the names the code paints are links only then. */
const ITEM_BASE = "/item/";
/** What the key of an item may be in an address: the one pattern of an item key (data.py: KEY_PATTERN, which the reader of the results and the build use as well), so that nothing a data file holds can steer a link elsewhere. */
const ITEM_KEY = /^(?:w[1-9][0-9]{0,14}|r[a-z0-9][a-z0-9-]{0,99})$/;
/** What a row says of an item whose stats the page does not have for the view (an item of the optimizer's answer that no shard of this page lists). */
const NOT_LOADED_COMPARE = "Couldn't load the comparison. Reload the page to try again.";
const STATS_ON_PAGE = "Its stats at this tier are on the page of the item.";
const STATS_MISSING = "Its stats are not on this page.";
/** The section Get these first: its summary as the page is made with it, and the line under it. */
const COMMON_SUMMARY = "Shared by the builds";
const COMMON_LOADING = "Loading…";
/** What the page says by the build choice when the build shown scores no weapon damage and no haste (its radio is marked `data-nomelee`) and the trio is offered Melee damage: these words, the label of that build and a full stop (view.py NO_MELEE_LEAD; a test holds the two equal). */
const NO_MELEE_LEAD = "This build scores no weapon damage or haste. For that, choose ";
/** The build the line points to (view.py WEAPON_ROLE). */
const WEAPON_BUILD = "melee";
/** The places of a kit where a piercing weapon makes a backstab (the game asks for one in the primary hand, the secondary hand or an Any slot): the index of the place and how the line names it, in the order the line names them (view.py BACKSTAB_PLACES; a test holds the two equal). */
const BACKSTAB_PLACES = [[20, "main hand"], [21, "off hand"], [18, "Any slot 1"], [19, "Any slot 2"]];
/** The line under the kit that points to the Upgrade section: it works out the next pieces from the gear the visitor has, which a visitor who asks for a path of upgrades has not found at the end of the page. The first word of it is the link. */
const UPGRADE_LEAD = "Not there yet? ";
const UPGRADE_TAIL = ", below, works out your next pieces from what you own.";
/** What the line about the backstab says of a kit with no piercing weapon in those places (the line that names piercers is made by `backstabWords`). */
const BACKSTAB_NONE = "Backstab: this kit has no piercing weapon that a Rogue can use. The game asks for one in the main hand, the off hand or an Any slot.";
/** What the page says of the bow setup beside its range line (view.py BOW_NOTE; a test holds the two equal). */
const BOW_NOTE = "In the Bow setup the range place holds a bow, scored on its own damage per delay, with no main-hand bonus; arrow damage is not counted.";
/** The same note for a page that names the assumed arrow and the quiver (the build writes them as data of the weapons section: view.py BOW_NOTE_SHOT, BOW_COUNTS and BOW_TIP; a test holds the words equal). */
const BOW_NOTE_SHOT = "In the Bow setup the range place holds a bow, scored on its shot per delay, with no main-hand bonus.";
const BOW_COUNTS = "The shot counts the assumed arrow and the quiver:";
const BOW_TIP = "Keep it in your first bag slot: only the first quiver counts.";
/** Where the arrow has the tier of the bow (the data of the arrow list its damage at every tier, a space apart; view.py BOW_ARROW_AT_TIER and BOW_ARROW_ENOUGH, which a test holds equal): its words at the tier of the view. */
const BOW_ARROW_AT_TIER = "{name} at the bow's tier ({damage} damage at {tier})";
const BOW_ARROW_ENOUGH = "; one arrow is enough, arrows are not used up.";
const arrowWords = ([name, damages], tier) => {
  const table = damages.split(" ");
  return table.length === 1 ? `${name}, ${damages} damage` : BOW_ARROW_AT_TIER.replace("{name}", () => name).replace("{damage}", () => table[Math.min(tier, table.length - 1)]).replace("{tier}", () => tierLabel(tier));
};
/** What a row of the table of runner-ups says when its slot has no swap (view.py NO_ALTERNATIVES; a test holds the two equal): the page is made with it in those rows only, and this code makes it where another view leaves a slot without one. */
const NO_ALTERNATIVES = "No close alternatives";
/** What the Upgrade section says when a backstab requirement is set: its answers (Equip now, the steps, the best sets, Every slot and the motes) are worked out for the gear the visitor owns, with no requirement. */
const UPGRADE_NO_STAB = "These answers do not apply the Backstab weapon choice.";
/** What the page says, in its status line and with no request, when the requirement is a piercer in the main hand and the setup shown has a two-hander there: no piercing weapon is one, so no kit can meet it. */
const STAB_TWO_HANDER = "A two-hander fills the main hand, and no piercing weapon is one. Choose another weapon setup, or a piercer in a hand or an Any slot.";
/** What the table holds while the page asks for no kit: the shard's, made for no reincarnations and no requirement, said in the words of the answer area's own line (`kitForNone` of ui/weights.js). */
const tableShowsKit = (state) => `The table shows the kit ${[...(state.reinc > 0 || state.reinc55 > 0 ? ["for no reincarnations"] : []), "with no requirement"].join(" and ")}.`;
const COMMON_NOTE = "The items the best kit of each build has in common at this race and tier: a list of what the builds share, not an order to get them in. Exalt advice differs by build: see Wear this. Each build uses its own best weapon setup.";

/** A data file of another release than the page's: the site was published again while the page was open. (`dataUpdated` is the flag the chunks of the page look for in a failure.) */
class DataUpdated extends Error {
  constructor(...rest) {
    super(...rest);
    this.dataUpdated = true;
  }
}

/** The code or the weights of the priorities could not be had: the line already says so with a Reload, and a Try again could not work. */
class WeightsNotLoaded extends Error {}

const field = (parent, name) => parent.querySelector('[data-f="' + name + '"]');

/**
 * Say which items an element names, for the spoiler filter (spoil.js reads it: `data-item`, the element that has the placeholder when the item is new, and `data-item-row` for a row of Wear this): the keys, with
 * a space between, and none (an empty place, an item with no key) takes the mark off. Whatever the code draws about an item says so, new or not: the code that draws never reads the list of the new items.
 */
function markItem(node, ...keys) {
  if (node) node.setAttribute("data-item", keys.filter((key) => typeof key === "string" && key !== "").join(" "));
}

/** The row of a kit names an item: its name, deity, source, stats and worn haste are hidden with it (the stylesheet knows which parts), and the placeholder stands before the name. */
function markRow(row, key) {
  row.setAttribute("data-item-row", key);
}

/** The line about the backstab for the piercing weapons a kit holds in the places that count: `found` is [name, place] for each, in the order of `BACKSTAB_PLACES`. */
function backstabWords(found) {
  if (found.length === 0) return BACKSTAB_NONE;
  const parts = found.map(([name, place]) => `${name} (${place})`);
  const list = parts.length === 1 ? parts[0] : parts.slice(0, -1).join(", ") + " and " + parts[parts.length - 1];
  return `Backstab: ${list} ${parts.length === 1 ? "is a piercer" : "are piercers"}.`;
}

/** What the haste row of the totals says when no haste spell is on offer (`HASTE_NOTE` of view.py). */
const HASTE_NOTE = "Only the highest worn haste counts.";

/** The notes about haste for a haste spell: the one beside the haste figure and the one beside the box "I have a haste spell" (`haste_notes` of view.py, word for word). `free` is the worn haste that counts without a spell; `pending` says that the box is ticked and the kit below is still the one without the spell (the solved kit is not drawn). */
function hasteNotes(name, percent, free, bonus, ticked, pending) {
  const room = Math.max(0, free - percent);
  const flat = bonus ? ` Unbound Alacrity adds a flat ${bonus} on top.` : "";
  const ticking = pending ? "The kit below is still the one without the spell." : "The kit below is chosen with the spell."; // (only once the solved kit is drawn is it the one with the spell)
  const rowTail = ticked ? ticking : 'Tick "I have a haste spell" to see that kit.';
  const boxTail = ticked ? ticking : "Tick the box to see that kit.";
  const [unit, verb] = room === 1 ? ["point", "counts"] : ["points", "count"];
  const rowWith = room > 0 ? `only ${room} ${unit} of worn haste ${verb} (${free} minus ${percent}), so a smaller haste item reaches the cap and its slot goes to stats.` : `no worn haste counts (the spell alone reaches the ${free} that count), so the slot of a haste item goes to stats.`;
  const box = room > 0 ? `${name} gives ${percent}% haste, so worn haste counts only up to ${room} ${unit}: a smaller haste item is enough, and its slot goes to stats.` : `${name} gives ${percent}% haste, so no worn haste counts: the slot of a haste item goes to stats.`;
  return [`${HASTE_NOTE} With no haste spell it counts in full, up to ${free}%. With ${name} (${percent}% haste) ${rowWith}${flat} ${rowTail}`, `${box}${flat} Without a spell the best worn haste counts in full, up to ${free}%. ${boxTail}`];
}

function setField(parent, name, text) {
  const node = field(parent, name);
  if (node) node.textContent = text;
}

/** The name of an item in its row: a link to the page of the item when it has an address (an element, an attribute and text, which replace whatever the name held), else plain text. */
function setName(row, text, href) {
  const node = field(row, "name");
  if (!node) return;
  if (href === null) {
    node.textContent = text;
    return;
  }
  const link = node.ownerDocument.createElement("a");
  link.setAttribute("href", href);
  link.textContent = text;
  node.replaceChildren(link);
}

const ARMOR_PICTURE = /^icon-(helm|chest|arms|legs|feet|hands)(?:-(?:cloth|leather|chain|plate))?$/;

/** The pictures that belong to a held row (the generator's thirteen pictures of the held things and the pouch; a test holds this to the generator's list): on a worn row an item has the place's picture instead. */
const HELD_PICTURE = /^icon-(idol|stone|horn|lantern|cup|scroll|rod|whip|claw|pick|polearm|charm|fishing-pole|pouch)$/;

/**
 * Where the held places begin among the 22 places of a kit: the range, the two any slots, the main hand and the off hand are the last five (site/data.py SLOT_INSTANCES; a test holds this number to it). A
 * held place holds whatever fits, so a row of it shows the item's own picture, else the pouch the file says for the place, and an empty one none.
 */
const HELD_FROM = 17;

/** The part of the body a picture of armor, or the picture of the place of a part, is of (`icon-chest-plate` and `icon-chest`: `chest`), or null for any other picture. */
function armorPart(name) {
  return typeof name === "string" ? (ARMOR_PICTURE.exec(name)?.[1] ?? null) : null;
}

/**
 * The picture beside the name of a place: the span the page is made with first in the cell of the place (`art art-icon-chest`, empty, hidden from a screen reader, no style of its own), drawn
 * again for the item the row shows. `name` is an icon of the file the item or the place came from (shard.js checks the name), or null for no picture; it is left alone where undefined (no file said).
 */
function setIcon(row, name) {
  if (name === undefined) return;
  const cell = row.querySelector("th");
  if (!cell) return;
  const first = cell.firstElementChild;
  const mark = first !== null && first.tagName === "SPAN" && first.classList.contains("art") ? first : null;
  if (name === null) {
    mark?.remove();
    return;
  }
  const wanted = "art art-" + name;
  if (mark !== null) {
    if (mark.className !== wanted) mark.className = wanted;
    return;
  }
  const span = cell.ownerDocument.createElement("span");
  span.className = wanted;
  span.setAttribute("aria-hidden", "true");
  cell.insertBefore(span, cell.firstChild);
}

export function initTrio(env = {}) {
  const doc = env.document ?? document;
  const win = env.window ?? window;
  const fetchJson = env.fetch ?? win.fetch.bind(win);
  const root = doc.getElementById("main");
  if (!root || root.dataset.page !== "trio") return null;
  const app = new TrioApp(
    root,
    doc,
    win,
    fetchJson,
    env.reload ?? (() => win.location.reload()),
    env.loadUpgrade ?? (() => import("./ui/upgrade-input.js")),
    env.loadEngine,
    env.kit ?? NO_KIT,
    env.loadWeights ?? (() => import("./ui/weights.js")),
    env.loadExalt ?? (() => import("./ui/exalt.js")),
    env.loadPets ?? (() => import("./ui/pets.js")),
    env.loadGlance ?? (() => import("./ui/glance.js")),
    env.loadCompare ?? (() => import("./ui/compare.js")),
  );
  app.spoil = env.spoil ?? NO_SPOIL; // the spoiler filter of the page (static/spoil.js): the sections ask it whether an item is kept from being shown, for what they announce, and tell it of an item the visitor named
  app.exaltAhead = env.exaltAhead === true; // the page's own script asks for the section's code and files to be loaded once the page has shown (tests of the older kind do not)
  app.loadPresets = env.loadPresets ?? (() => import("./ui/presets.js")); // the module of the row of presets (tests give another)
  app.presetsAhead = env.presetsAhead === true; // the page's own script has the row drawn once the page has shown (tests of the older kind do not)
  app.start();
  return app;
}

class TrioApp {
  constructor(root, doc, win, fetchJson, reload, loadUpgrade, loadEngine, kit, loadWeights, loadExalt, loadPets, loadGlance, loadCompare) {
    this.root = root;
    this.doc = doc;
    this.win = win;
    this.fetchJson = fetchJson;
    this.reload = reload;
    this.loadUpgrade = loadUpgrade; // gives the module of the Upgrade section (tests give another)
    this.loadEngine = loadEngine; // gives the module of the optimizer's client from an address (the section's own import when none is given; tests give another)
    this.kit = kit; // the kit link that came in the address: {payload, source, cleared} (first.js took it out)
    this.loadWeights = loadWeights; // gives the module of the sliders and of the answers for the settings no shard has (tests give another)
    this.loadExalt = loadExalt; // gives the module of the section Effects to exalt (tests give another)
    this.loadPets = loadPets; // gives the module of the section Pet gear (tests give another)
    this.pets = null; // what the module made of the section, once it was loaded
    this.wakingPets = false;
    this.loadGlance = loadGlance; // gives the module of the glance block under the controls (tests give another)
    this.loadCompare = loadCompare; // gives the module of "Compare the setups", which the glance block loads when it is opened (tests give another)
    this.glance = null; // what the module made of the block, once it was loaded: {paint, caps, toggleCompare}
    this.wakingGlance = null; // the request for it, while it is on its way
    this.spoil = NO_SPOIL;
    this.exalt = null; // what the module made of the section, once it was loaded
    this.wakingExalt = false;
    this.exaltAhead = false;
    this.common = null; // what the section Get these first was drawn from: {shard, race, tier}, or null when it holds nothing
    this.exaltDrawn = null; // what the section was last told that is true of what is drawn: where `exaltShown` goes back to when the view that was being loaded is not drawn
    this.fillToken = new Map(); // the count of the fills of each expander (a fill that is no longer the last has nothing to clear)
    this.exaltShown = null; // what the section is told of the view: {role, race, tier, exact, kit}, the kit drawn in Wear this (set when the page is started; `kit` is null while the page shows the answer it was made with, whose items the files name)
    this.exaltWatchers = new Set();
    this.presets = null; // what the module of the row of presets made, once it was drawn: {sync, solved}
    this.wakingPresets = false;
    this.solvedNow = null; // the answer of the optimizer that the rows show ({items, tier, value, totals}), or null: the row of presets is handed it when it comes after the answer
    this.presetLabel = ""; // the words of the preset the visitor chose last, which the announcement of the change says
    this.exaltWorking = true; // while the kit drawn is a stand-in: is something working the kit of the settings out (a solve runs, or the question about loading the optimizer is open)? A view drawn starts so (`paint`), and the chunk of the weights says when a request starts or is given up (`setExaltStandIn`)
    this.equipKit = null; // the kit of Equip now in the Upgrade section ({kit, record, defaults}), or null
    this.equipWatchers = new Set();
    this.weights = null; // what the module made, once it was loaded: {sync, text, settle, release}
    this.wakingWeights = null; // the promise of that, while it is being loaded
    this.groups = (root.dataset.groups ?? "").split(" ").filter(Boolean); // the weight groups of the trio's bundle, in its order: a slider and a character of `w` for each
    this.own = "1".repeat(this.groups.length); // every slider at x1: the role's own weights
    this.ownP = OWN_PRIORITIES; // every priority Normal: the role's own weights
    this.priorities = null; // the control of the priorities, once it was drawn (start): {read, sync}
    this.standIn = false; // is the kit that Wear this draws a stand-in for one the optimizer is working out (or has not worked out), and not the kit of the settings?
    this.warmed = false; // has the first touch of the control started the read of what the build weighs?
    this.allOffShown = null; // the choice, when every step is Off and the selects stand at it: the kit shown is then the build's own for the view (or the kit that was kept, for a change of a select alone)
    this.drawn = null; // the kit that Wear this draws now, `{kit, tier}`, once a view has drawn one (the baked answer has none, and the rates read the shard of its view)
    this.ench = root.querySelector("#buffs-ench"); // the Enchanter in the group
    this.haste = root.querySelector("#buffs-haste"); // a haste spell: the haste of the spells is in the buffs the kit is chosen with
    this.statsLine = null; // the line that says the stats of an answer for a player who has reincarnated, made when the first such answer is drawn
    this.reinc = root.querySelector("#sw-reinc"); // the reincarnations of the player: a select of the counts, whose numbers (`data-cap`, `data-step`, `data-limit`) make the cap of a count
    this.reinc55 = root.querySelector("#sw-reinc55"); // the ones done at level 55: a select of the same counts
    this.reincMost = this.fillReinc(); // the most it has: the page is made with the count 0 alone, and the others are made here
    this.stab = root.querySelector("#sw-stab"); // the backstab requirement (a page of a trio with a Rogue): the page has the choice of no requirement, and the others are made here
    this.fillStab();
    this.nomain = (this.stab?.dataset.nomain ?? "").split(" ").filter(Boolean); // the weapon setups whose main hand no piercing weapon can stand in (the build writes them from the rules of the weapons)
    this.stored = null; // what the device holds of the gear the visitor asked it to remember, read once at the start
    this.upgrade = null; // what the module made of the section, once it was loaded
    this.viewWatchers = new Set(); // what the Upgrade section wants to be told when the view the page shows has changed
    this.waking = false; // is the module being loaded?
    this.told = false; // has the visitor been told that it could not be loaded (and not that it has been since)?
    this.base = root.dataset.base;
    this.hastePerTier = Number(root.dataset.hasteTier); // the step of worn haste a tier (the rule's, as the build read it), for the chip of an item of an answer of the optimizer
    this.ampHaste = Number(root.dataset.ampHaste ?? 0); // the worn haste the Amplification adds at its tier (a world without the slot writes none: 0), and the tier that opens it
    this.ampHasteTier = Number(root.dataset.ampHasteTier ?? 0);
    this.release = root.dataset.release ?? null; // the data release the page was built for
    this.rulesVersion = root.dataset.rulesVersion ?? null; // the rules version it was made under (a remote build stamps it, no other build does): the files the page reads that say theirs are held to it
    this.reportBase = null; // the address of the link that reports a problem, as the build wrote it
    this.shards = new Map(); // "strict-own" -> Promise<Shard>
    this.settled = new Set(); // the names of the shards that have loaded (a name in `shards` may be a request still on its way)
    this.extraData = new Map(); // "runnerups/<build>" | "robust" -> Promise<parsed>
    this.pending = new Set();
    this.dirty = { runnerups: false, robust: false };
    this.token = 0;
    this.applying = 0; // the token of the change that is loading its view (nothing shown is for that view yet), or 0
    this.retries = new Map(); // the line of a message -> what its button does now (#status, and the line of the Upgrade section)
    this.focusAfterRetry = false; // a retry that works moves the focus to the answer, since the button goes away
    this.rows = [...root.querySelectorAll("#kit-body tr")];
    // what the page was built with in the panel of each row (the stats and the why line of the default view), kept to be put back when the view comes back to it
    this.bakedKit = this.rows.map((row) => ({ stats: field(row, "stats")?.textContent ?? "", why: field(row, "why")?.textContent ?? null, whyKeys: field(row, "why")?.getAttribute("data-new") ?? "" }));
    this.statIndex = new Map(); // item key -> {tier: text of its stats}, from every shard that was loaded: the stats of an item the optimizer's answer names
    this.places = null; // the picture of each of the 22 places (names or null: the pouch in a held place), from the first shard that has them: what a row shows for an item with no picture of its own
    this.openRows = new Set(); // the rows whose panel (stats and why) is open
    this.toggles = []; // the button of each row's panel, and the one that opens them all
    this.toggleAll = null;
    this.linkItems = root.dataset.items === ITEM_BASE; // the page says that every item it can show has a page of its own
    // the builds that have a runner-up file (it holds every tier of the run): nothing else is ever asked for
    this.runnerupFiles = new Set((root.querySelector("#runnerups")?.dataset.files ?? "").split(" ").filter(Boolean));
    this.config = this.readConfig();
    const d = this.config.defaults;
    this.exaltShown = { role: d.role, race: d.race, tier: d.tier, exact: false, kit: null }; // (the view of the address is not drawn yet: start() says whether it is the baked one)
    this.exaltDrawn = { role: d.role, race: d.race, tier: d.tier, exact: true, kit: null }; // (what the page is made with: the baked answer, which stands until another view is drawn)
    // what was asked for last and got. A setup of null means "the role's best": the visitor has not chosen one, so the view follows the
    // best of whatever role, tier and race comes next, and the address does not name a setup
    this.state = { race: d.race, role: d.role, tier: d.tier, ev: d.ev, buffs: d.buffs, setup: null, weights: this.own, priorities: this.ownP, reinc: 0, reinc55: 0, stab: "" };
    // the setup the visitor chose last, shown yet or not (a change made while a view loads must not lose it); null is "the role's best"
    this.wantedSetup = null;
    this.wantedWeights = this.own; // the same for the sliders
    this.wantedPriorities = this.ownP; // and for the priorities
    this.lastKind = false; // the switch the latest change was made with, which the answer of the optimizer is announced with
    // what the page shows (the baked answer to begin with)
    this.displayed = { ...d, weights: this.own, priorities: this.ownP, reinc: 0, reinc55: 0, stab: "", best: d.setup, offered: this.offeredFor(d.role) };
    this.shown = null;
  }

  // ---- reading the page -------------------------------------------------------------------------------------------------

  q(selector) {
    return this.root.querySelector(selector);
  }

  radios(name) {
    return [...this.root.querySelectorAll('input[name="' + name + '"]')];
  }

  checkedValue(name) {
    const radios = this.radios(name);
    return (radios.find((radio) => radio.checked) ?? radios[0])?.value;
  }

  /** The buff set the controls show: the own buffs, the common group buffs, the group with the Enchanter in it (the box is ticked while the group is chosen) or the full raid. */
  buffsValue() {
    const chosen = this.checkedValue("buffs");
    const base = chosen === "group" && this.ench?.checked ? ENCHANTER : chosen;
    return this.haste?.checked ? base + HASTE : base;
  }

  /** A buff set in words. */
  buffsPhrase(code) {
    const phrase = (list, one) => list.find((entry) => entry.code === one)?.phrase ?? one;
    const base = withoutHaste(code);
    const words = base === ENCHANTER ? phrase(this.config.buffs, "group") + " " + (this.ench?.dataset.phrase ?? "and an Enchanter") : phrase(this.config.buffs, base);
    return base === code ? words : words + ", " + (this.haste?.dataset.phrase ?? "with a haste spell");
  }

  /** The assumptions of the shards' answer nearest to a buff choice: the own buffs, or the common group buffs for every other, and the role's own weights (and no reincarnations, and no backstab requirement, for a view that has them). */
  nearest(buffs, reinc = 0, stab = "", reinc55 = 0) {
    const phrase = this.buffsPhrase(withoutHaste(buffs) === "own" ? "own" : "group");
    return this.andList([phrase, "the role's own weights", ...this.noneWords({ reinc, reinc55, stab })]);
  }

  /** What a view has that no shard, runner-up list or seal was made with, in words: "no reincarnations" for a count above 0, "no backstab requirement" for a requirement ([] for a view that has neither). Every note that says what to change back uses these. */
  noneWords(state) {
    return [...(state.reinc > 0 || state.reinc55 > 0 ? ["no reincarnations"] : []), ...(state.stab !== "" ? ["no backstab requirement"] : [])];
  }

  /** Words as a list in the page's way: "a, b and c" ("a and b", "a"). */
  andList(parts) {
    return parts.length < 2 ? parts.join("") : parts.slice(0, -1).join(", ") + " and " + parts[parts.length - 1];
  }

  /** A buff set as the address says it. */
  buffsWord(code) {
    const base = withoutHaste(code);
    return base === ENCHANTER ? ENCHANTER_WORD : base;
  }

  /** The sliders in words: the role's own, or the groups that are not at x1 (the words are the chunk's; until it has come they are only said to be something else). */
  weightsText(positions) {
    if (positions === this.own) return OWN_WEIGHTS;
    return this.weights ? this.weights.text(positions) : CUSTOM_WEIGHTS;
  }

  /**
   * The sliders and the priorities as a request carries them, `{multipliers?, custom?}`: the groups that are not at x1, and the custom weights of a choice of priorities (the role's own weight of each
   * stat that is not Normal, times its step: the chunk of the weights has them, once it has read the role's own weights, which `apply` waits for before it shows such a view); null for the role's own
   * (what the Upgrade section and the chunk ask with).
   */
  weightsTable(positions, priorities = this.ownP, role = this.displayed.role) {
    const table = {};
    const multipliers = {};
    this.groups.forEach((group, index) => {
      if (positions[index] !== "1") multipliers[group] = positions[index] === "h" ? 0.5 : 2;
    });
    if (Object.keys(multipliers).length > 0) table.multipliers = multipliers;
    const custom = priorities === this.ownP ? null : (this.weights?.custom(role, priorities) ?? null);
    if (custom !== null && Object.keys(custom).length > 0) table.custom = custom;
    return Object.keys(table).length === 0 ? null : table;
  }

  /** Whether the shards answer these settings: every slider at x1, every priority Normal, no reincarnation, no backstab requirement, and the own buffs or the common group buffs without the Enchanter. */
  isPrecomputed(settings) {
    return settings.weights === this.own && settings.priorities === this.ownP && settings.reinc === 0 && settings.reinc55 === 0 && settings.stab === "" && (settings.buffs === "own" || settings.buffs === "group");
  }

  /** The counts 1 to the one at which the cap reaches its limit, made in the select (the page has the count 0 alone: 49 more options would be 1 KB of markup); the most it has, or 0 for a page with no select. */
  fillReinc() {
    const box = this.reinc;
    if (box === null) return 0;
    const second = this.reinc55;
    const most = Math.ceil((Number(box.dataset.limit) - Number(box.dataset.cap)) / Number(box.dataset.step));
    for (let count = 1; count <= most; count += 1) {
      const option = this.doc.createElement("option");
      option.textContent = String(count);
      box.append(option);
      if (second !== null) second.append(option.cloneNode(true));
    }
    return most;
  }

  /** The two choices after "No requirement", made in the select (the page has that one alone: the words of the others are some 100 bytes of markup that a page of a trio with a Rogue has little room for). */
  fillStab() {
    if (this.stab === null) return;
    for (const [word, words] of STAB_CHOICES) {
      const option = this.doc.createElement("option");
      option.value = word;
      option.textContent = words;
      this.stab.append(option);
    }
  }

  /** The sentence at the top of the Upgrade section while a backstab requirement is set (made here, once, and out of sight otherwise): the section works its answers out for the gear the visitor owns, and the requirement is not part of its question. */
  paintUpgradeNote(word) {
    let line = this.doc.getElementById("upgrade-stab-note");
    if (word === "") {
      if (line) line.hidden = true;
      return;
    }
    const heading = this.q("#upgrade-h");
    if (!heading) return;
    if (!line) {
      line = this.doc.createElement("p");
      line.id = "upgrade-stab-note";
      line.className = "note";
      heading.after(line);
    }
    line.textContent = UPGRADE_NO_STAB;
    line.hidden = false;
  }

  /** The requirement in words, as the folded line of the assumptions says it ("a piercer in a hand or an Any slot"). */
  stabText(word) {
    const words = STAB_CHOICES.find(([one]) => one === word)?.[1] ?? "";
    return words.slice(0, 1).toLowerCase() + words.slice(1); // (the first letter only: "Any" is a name of the game)
  }

  /** The cap of every attribute for a count of reincarnations, from the numbers the select carries (the rule's: the hard cap, what each reincarnation adds, and the most it reaches). */
  statCap(count, count55 = 0) {
    const box = this.reinc;
    if (box === null) return 0; // (a page made with no select says no cap)
    return Math.min(Number(box.dataset.cap) + Number(box.dataset.step) * count + Number(box.dataset.step55) * count55, Number(box.dataset.limit));
  }

  /** The count in words, as the folded line of the assumptions says it ("3 reincarnations"). */
  reincText(count, count55 = 0) {
    const plural = (n) => n + (n === 1 ? " reincarnation" : " reincarnations");
    if (count55 === 0) return plural(count);
    return count === 0 ? plural(count55) + " at level 55" : plural(count) + " and " + count55 + " at level 55";
  }

  offeredFor(role) {
    const radio = this.radios("role").find((r) => r.value === role);
    return (radio?.dataset.setups ?? "").split(" ").filter(Boolean);
  }

  readConfig() {
    const labelled = (radios) => radios.map((r) => ({ code: r.value, label: r.dataset.label ?? "", phrase: r.dataset.phrase ?? "" }));
    return {
      races: [...this.q("#sw-race").options].map((o) => ({ code: o.value, name: o.dataset.label })),
      roles: this.radios("role").map((r) => ({ code: r.value, label: r.dataset.label, hint: r.dataset.hint })),
      tiers: [...this.q("#sw-tier").options].map((o) => ({ value: Number(o.value), label: o.dataset.label })),
      setups: labelled(this.radios("setup")),
      buffs: labelled(this.radios("buffs")),
      defaults: {
        race: this.q("#sw-race").value,
        role: this.checkedValue("role"),
        tier: Number(this.q("#sw-tier").value),
        setup: this.checkedValue("setup"),
        ev: this.root.dataset.ev ?? "wiki", // the one evidence level the page is made from (wiki, in a release): there is no choice of it, in the page or in the address
        buffs: this.checkedValue("buffs"),
      },
    };
  }

  /**
   * The view an address asks for, and whether it names a value that means nothing here (`malformed`: a race, role, tier, setup or buff set that is not one of the page's
   * own, an empty one included) and whether its `w` (the sliders) or its `p` (the priorities) is one that this page cannot take (`badWeights`, `badPriorities`). Anything it does not say clearly is left at the default.
   * An `ev` is taken and ignored, and never malformed: addresses written before wiki became the one evidence level carry it.
   */
  parseQuery(search) {
    const params = new URLSearchParams(search);
    let malformed = false;
    let badWeights = false;
    const known = (list, key, value) => {
      if (list.some((entry) => entry[key] === value)) return value;
      if (value !== null) malformed = true;
      return null;
    };
    const state = { ...this.state };
    state.race = known(this.config.races, "code", params.get("race")) ?? state.race;
    state.role = known(this.config.roles, "code", params.get("role")) ?? state.role;
    const tier = params.get("tier");
    state.tier = known(this.config.tiers, "value", tier !== null && /^\d{1,2}$/.test(tier) ? Number(tier) : tier) ?? state.tier;
    const spelled = params.get("buffs");
    const buffs = spelled === ENCHANTER_WORD || spelled === "group enchanter" ? ENCHANTER : spelled; // ("group enchanter" is the older spelling typed with a raw plus sign)
    state.buffs = known([...this.config.buffs, { code: ENCHANTER }], "code", buffs) ?? state.buffs;
    if (this.haste !== null) state.buffs = withoutHaste(state.buffs) + (params.get(HASTE_PARAM) === "1" ? HASTE : ""); // (the haste of the spells: in the address only when it is on; anything but 1 is off)
    state.setup = known(this.config.setups, "code", params.get("setup"));
    // the reincarnations: a whole number, given once. One the select has is the count (0 is the default and is not written); one above the most it has opens as the most, and the address is written with that; any other value,
    // a second one included, opens as 0, and the address is written without it
    const counts = params.getAll(REINC_PARAM);
    let redundant = false; // (a value that is the default, said: the address of a page that has none)
    state.reinc = 0;
    if (counts.length > 0) {
      if (counts.length === 1 && this.reinc !== null && WHOLE_COUNT.test(counts[0])) {
        state.reinc = Math.min(Number(counts[0]), this.reincMost);
        redundant = state.reinc === 0;
      } else malformed = true;
    }
    const counts55 = params.getAll(REINC55_PARAM); // (the second count, the same way)
    state.reinc55 = 0;
    if (counts55.length > 0) {
      if (counts55.length === 1 && this.reinc55 !== null && WHOLE_COUNT.test(counts55[0])) {
        state.reinc55 = Math.min(Number(counts55[0]), this.reincMost);
        redundant = redundant || state.reinc55 === 0;
      } else malformed = true;
    }
    // the backstab requirement: one word, given once. One the select has is the choice; any other word, a second one included, or a word for a page that has no select, opens as off, and the address is written without it
    const stabs = params.getAll(STAB_PARAM);
    state.stab = "";
    if (stabs.length > 0) {
      if (stabs.length === 1 && this.stab !== null && STAB_CHOICES.some(([word]) => word === stabs[0])) state.stab = stabs[0];
      else malformed = true;
    }
    // the sliders: a character for each group of the bundle. Anything else is not taken, and the page says so (a w given twice is not one the page can take: which of the two?)
    const weights = params.getAll("w");
    state.weights = this.own;
    if (weights.length > 0) {
      if (weights.length === 1 && weights[0].length === this.groups.length && POSITIONS.test(weights[0])) state.weights = weights[0];
      else badWeights = true;
    }
    // the priorities: a character for each stat, given once; anything else is ignored whole, and the page says so
    const priorities = params.getAll("p");
    let badPriorities = false;
    state.priorities = this.ownP;
    if (priorities.length > 0) {
      const taken = priorities.length === 1 ? parsePriorities(priorities[0]) : null;
      if (taken === null) badPriorities = true;
      else {
        state.priorities = taken;
        redundant = redundant || taken === this.ownP; // (every step Normal, said: the address of a page that has none)
      }
    }
    return { state, malformed, badWeights, badPriorities, redundant };
  }

  // ---- starting and waiting --------------------------------------------------------------------------------------------

  start() {
    // the page is made with every switch disabled (there is nothing to switch to without this code); they are enabled here, and the
    // weapon setups that the role has no scenario for stay out of reach
    for (const control of this.root.querySelectorAll(SWITCHES)) control.disabled = false;
    this.setControls(this.displayed);
    this.drawPriorities();
    this.bindChange();
    this.reportBase = this.doc.getElementById("report-link")?.getAttribute("href") ?? null;
    this.root.addEventListener("change", (event) => {
      const target = event.target;
      if (target && typeof target.matches === "function" && target.matches(SWITCHES)) this.onChange(target);
    });
    for (const name of EXTRAS) {
      const details = this.q("#" + name);
      if (!details) continue;
      const na = this.q("#" + name + "-na");
      if (na) na.dataset.original = na.textContent;
      details.addEventListener("toggle", () => {
        if (details.open && this.dirty[name]) this.track(this.fillExtra(name));
      });
    }
    const { state: asked, malformed, badWeights, badPriorities, redundant } = this.parseQuery(this.win.location.search);
    const d = this.config.defaults;
    // the baked answer is the role's best setup, so an address that names it asks for the best and not for a choice
    const baked = ["race", "role", "tier", "buffs"].every((key) => asked[key] === d[key]) && (asked.setup === null || asked.setup === d.setup) && asked.weights === this.own && asked.priorities === this.ownP && asked.reinc === 0 && asked.reinc55 === 0 && asked.stab === "";
    this.paintRoleRule(d.role); // (the baked view is a view too: the rule of its build is cited as it is for every view the page draws)
    this.paintRoleNote(asked.role ?? d.role); // (and its line that points to Melee damage is the build's own, or is taken away where there is nothing to point to; for the view an address asks for, from this moment, so that the line does not push the kit down when that view arrives)
    if (!baked) {
      this.priorities?.sync(asked.priorities); // (the same for the note under the priorities: the steps the address asks for are in the control from the start, and the note about agility with them)
      this.priorities?.setAgility(this.agilityCounts(asked.role));
    }
    this.drawUpgradePointer(); // (under the kit, before the line about the backstab, which goes between the two)
    this.paintNegatives(null, Number(d.tier)); // (a world with items whose negative stats grow: the baked kit's are the page's own, `data-negatives-baked`)
    this.paintBackstab(null); // (a trio with a Rogue: the baked kit's piercers are the page's own, `data-piercing`)
    this.exaltShown = { role: asked.role, race: asked.race, tier: asked.tier, exact: baked, kit: null }; // (the section is told only what is drawn: the baked answer, or nothing until the view of the address is)
    const notice = [badWeights ? BAD_WEIGHTS : null, badPriorities ? BAD_PRIORITIES : null].filter(Boolean).join(" ");
    if (!baked) this.track(this.apply(asked, { url: true, notice: notice === "" ? null : notice }));
    // the page shows the default answer for an address with a value that means nothing: the address says so too, at once, and without
    // fetching anything, so that a malformed link never passes for a link to the default view
    else if (malformed || badWeights || badPriorities || redundant) {
      this.writeUrl({ state: this.state }); // (an address that says every step Normal is written without it, as the page writes it)
      if (notice !== "") this.setStatus(notice);
    }
    this.bindWeights();
    this.bindUpgrade();
    this.enhanceKit();
    this.bindExalt();
    this.bindCommon();
    this.bindPets();
    this.bindPresets();
    this.bindGlance();
  }

  // ---- the section Pet gear: its code and its file come when it is opened ---------------------------------------------------------------------------------------------------------

  /**
   * The section is a closed details element that a trio with a class that has a pet is made with (its heading, a summary and an empty body: any other trio has none). Its code (ui/pets.js) is a chunk of its own
   * that is loaded the first time the section is opened, and it fetches the trio's file (`data-pets`) itself. It is told which tier the page shows (`displayed.tier`: the view that is drawn, not the state of the
   * switches) and, as the Upgrade section is, whenever a view is drawn.
   */
  bindPets() {
    const section = this.q("#pets");
    if (!section) return;
    section.addEventListener("toggle", () => section.open && this.wakePets(section));
    if (section.open) this.wakePets(section);
  }

  wakePets(section) {
    if (this.wakingPets || this.pets !== null) return;
    this.wakingPets = true;
    const status = section.querySelector("#pets-status");
    if (status) {
      status.hidden = false; // (the section says what it is doing from the moment it is opened: the code may be a while on its way)
      status.textContent = LOADING_PETS;
    }
    this.track(
      this.loadPets()
        .then((module) => {
          this.pets = module.initPets(section, {
            doc: this.doc,
            fetch: this.fetchJson,
            url: section.dataset.pets,
            release: this.release,
            view: () => ({ tier: this.displayed.tier }),
            onView: (callback) => {
              this.viewWatchers.add(callback);
              return () => this.viewWatchers.delete(callback);
            },
            announce: (text) => this.announce(text),
            onUpdated: () => this.dataUpdated(),
            reload: () => this.reload(),
          });
          if (this.pets === null) throw new Error("the section could not be made"); // (no place for it in the page, or an address that is no file of the trio: said like a code that could not be had)
          return this.pets.ready();
        })
        .catch(() => {
          // the code could not be had (a browser keeps a failed module fetch until the page is reloaded, so the way out is a reload), or would not start
          this.wakingPets = false;
          if (!status) return;
          status.hidden = false;
          status.textContent = NOT_LOADED_PETS;
          if (section.open) this.announce(NOT_LOADED_PETS);
        }),
    );
  }

  // ---- the presets: a row of plain choices for what a kit should be good at (ui/presets.js) ---------------------------------------------------

  /**
   * The container the page is made with (`#presets`) holds the expander that the priorities are drawn into. The row of choices is drawn into it by a chunk of its own, once the page has shown and the browser is idle
   * (the page's own script asks for that, `presetsAhead`; the room it takes is kept by the stylesheet, so that nothing moves when it comes). A choice is a view like any other: it sets the sliders and the priorities
   * to the values of the preset, writes them in the address (`w` and `p`, which an old link has as well), and the kit is worked out for them by the chunk of the weights, with its question, its Stop and its note.
   */
  bindPresets() {
    const host = this.q("#presets");
    if (!host || !this.presetsAhead) return;
    const idle = typeof this.win.requestIdleCallback === "function" ? (run) => this.win.requestIdleCallback(run, { timeout: 1500 }) : (run) => this.win.setTimeout(run, 200);
    // after the section of the effects, which is asked for in the same idle moment: its lines make the rows taller, and the row of presets, which takes no room of its own, waits until they have come
    idle(() => this.win.setTimeout(() => this.whenIdle().then(() => this.wakePresets(host)), 0));
  }

  /** Load the chunk of the row of presets and draw the row, once. A failure leaves the page as it is without the row (nothing else depends on it), and the room is given up. */
  wakePresets(host) {
    if (this.wakingPresets || this.presets !== null) return;
    this.wakingPresets = true;
    this.track(
      this.loadPresets()
        .then(async (module) => {
          const presets = module.initPresets(host, {
            doc: this.doc,
            win: this.win,
            load: (url) => this.loadJson(url),
            release: this.release,
            groups: this.groups,
            own: this.own,
            ownP: this.ownP,
            view: () => ({ ...this.displayed }), // (all of it: what a kit is worth is asked for the view as a whole)
            reveal: () => this.revealAdjust(),
            onView: (callback) => {
              this.viewWatchers.add(callback);
              return () => this.viewWatchers.delete(callback);
            },
            choose: (values, label) => this.choosePreset(values, label),
            loadOwn: () => this.loadOwnWeights(),
            counted: (role) => (this.weights?.hasOwn() ? this.weights.counted(role) : null),
            baseline: () => this.presetBaseline(),
            rows: () => this.rows,
            ownValue: (answer) => this.ownValueOf(answer),
            announce: (text) => this.announce(text),
            words: { fmtSigned },
          });
          await presets.ready();
          this.presets = presets;
          try {
            if (this.solvedNow !== null) presets.solved(this.solvedNow); // (the answer came before the row did: the row says its result now)
          } catch {
            // a fault in the words of a result is not a reason to take the row away
          }
        })
        .catch(() => {
          this.wakingPresets = false;
          host.setAttribute("data-off", ""); // (the room that the stylesheet kept is given up: the page works without the row)
          if (this.displayed.priorities !== this.ownP || this.displayed.weights !== this.own) this.revealAdjust(); // (and the state an address sets is shown all the same)
        }),
    );
  }

  /** The expander "Adjust the weights yourself" is opened, so that the priorities an address set are in sight. */
  revealAdjust() {
    const details = this.q("#adjust");
    if (details) details.open = true;
  }

  /** The visitor chose a preset: the sliders and the priorities take its values, as a change of any switch does. */
  choosePreset(values, label) {
    this.focusAfterRetry = false;
    this.presetLabel = label;
    return this.track(this.apply({ ...this.desired(this.wantedSetup), weights: values.weights, priorities: values.priorities }, { url: true, announce: "preset" }));
  }

  /**
   * The balanced kit of the view shown: the shard's kit of its race, build, tier and weapons, with its totals and value, when a shard has it (the own buffs or the common group buffs, no reincarnation and no backstab
   * requirement: the settings no shard answers have no balanced kit to compare with), else null.
   */
  presetBaseline() {
    const view = this.shown;
    if (view === null || !this.isPrecomputed({ ...view.state, weights: this.own, priorities: this.ownP })) return null;
    const scenario = view.scenario;
    return { kit: scenario.kit, totals: scenario.totals, value: scenario.value };
  }

  /** What an answer's kit is worth under the build's own weights, the figure that a preset's result compares with the balanced kit's, or null (the chunk of the weights works it out, with the same question as any answer). */
  async ownValueOf(answer) {
    const weights = await this.wakeWeights();
    return weights === null ? null : weights.valueUnderOwn(answer);
  }

  // ---- the section Effects to exalt: its code and its two files come once the page has shown (when the page's script asks for it), or when the section is opened or scrolled into view --------------------------------------------------------------

  /**
   * The section is a details element the page is made with (closed), whose summary gets aria-expanded here. Its code (ui/exalt.js and the matcher it uses) is a chunk of its own, and its
   * two files are fetched by that code. The page's own script (`exaltAhead`) has it loaded when the browser is idle after the first view is drawn, because the hints under the places of Wear
   * need it; otherwise nothing of it is asked for until the section is opened or its summary comes near the window. Either way the first load and the first view are what they were without it,
   * and the code and each file are fetched once. The section is told which kit Wear this draws (`exaltShown`) and which kit Equip now draws in the Upgrade section (`equipKit`), whenever they change.
   */
  bindExalt() {
    const section = this.q("#exalt");
    if (!section) return;
    const summary = section.querySelector("summary");
    summary?.setAttribute("aria-expanded", String(section.open));
    section.addEventListener("toggle", () => {
      summary?.setAttribute("aria-expanded", String(section.open));
      if (section.open) this.wakeExalt(section);
    });
    if (this.exaltAhead) {
      // after the first view is drawn, and when the browser is idle: the lines under the places of Wear this need the section's code and its two files
      const idle = typeof this.win.requestIdleCallback === "function" ? (run) => this.win.requestIdleCallback(run, { timeout: 4000 }) : (run) => this.win.setTimeout(run, 300);
      idle(() => this.whenIdle().then(() => this.wakeExalt(section, true)));
    }
    if (section.open) this.wakeExalt(section);
    else if (typeof this.win.IntersectionObserver === "function") {
      const watcher = new this.win.IntersectionObserver(
        (entries) => {
          if (!entries.some((entry) => entry.isIntersecting)) return;
          watcher.disconnect();
          this.wakeExalt(section);
        },
        { rootMargin: "300px" },
      );
      watcher.observe(section);
    }
  }

  wakeExalt(section, background = false) {
    if (this.wakingExalt || this.exalt !== null) return;
    const { effects, exalt } = section.dataset;
    if (!EXALT_FILES.test(effects ?? "") || !EXALT_FILES.test(exalt ?? "")) return;
    this.wakingExalt = true;
    const status = section.querySelector("#exalt-status");
    if (status && status.textContent === NOT_LOADED_EXALT) {
      status.hidden = true; // (the message of an earlier try: this one says its own)
      status.textContent = "";
    }
    this.track(
      this.loadExalt()
        .then((module) => {
          this.exalt = module.initExalt(section, {
            doc: this.doc,
            win: this.win,
            fetch: this.fetchJson,
            release: this.release,
            rulesVersion: this.rulesVersion,
            effectsUrl: effects,
            exaltUrl: exalt,
            view: () => this.exaltShown,
            onView: (callback) => {
              this.exaltWatchers.add(callback);
              return () => this.exaltWatchers.delete(callback);
            },
            equipKit: () => this.equipKit,
            onEquipKit: (callback) => {
              this.equipWatchers.add(callback);
              return () => this.equipWatchers.delete(callback);
            },
            words: {
              slotLabel: (index) => this.slotLabel(index),
              raceName: (code) => this.raceName(code),
              roleLabel: (code) => this.roleLabel(code),
              tierLabel,
              itemHref: (key) => this.itemHref(key),
              spoil: this.spoil,
            },
            announce: (text) => this.announce(text),
            onUpdated: () => this.dataUpdated(),
            reload: () => this.reload(),
            kitRows: () => this.rows,
            background,
          });
          return this.exalt.ready();
        })
        .catch(() => {
          // the code could not be had (a browser keeps a failed module fetch until the page is reloaded, so the way out is a reload)
          this.wakingExalt = false;
          if (status) {
            status.hidden = false;
            status.textContent = NOT_LOADED_EXALT;
            if (section.open) this.announce(NOT_LOADED_EXALT); // (a closed section has not been asked for: the line says it where it will be seen)
          }
        }),
    );
  }

  /**
   * Tell the section what Wear this draws: the kit, the view it is of, and whether it is the kit the section's files were made for (the files have the plan for that kit). `standIn` says that the kit is the
   * shard's for the nearest settings, drawn in place of one that no shard has.
   */
  setExaltView(scenario, exact, standIn = false) {
    const d = this.config.defaults;
    // the files' plan is for the default race's kit at the default tier, in the default view (evidence, buffs, weights) and the role's best setup; the role may be any the file has
    this.showExalt({
      role: this.displayed.role,
      race: this.displayed.race,
      tier: scenario.tier,
      setup: scenario.setup ?? this.displayed.setup, // (the weapon setup the kit is drawn under: a proc is placed on the hands that swing under it)
      exact: exact && this.displayed.race === d.race && scenario.tier === d.tier && this.displayed.ev === d.ev && this.displayed.buffs === d.buffs && this.displayed.weights === this.own && this.displayed.priorities === this.ownP && this.displayed.reinc === 0 && this.displayed.reinc55 === 0 && this.displayed.stab === "",
      kit: scenario.kit.map((item) => (item ? { key: item.key, name: item.name } : null)),
      standIn,
    });
  }

  /**
   * The one place that says whether a kit drawn is `pending` for the section (no line, no plan: it waits): a stand-in is, while something works the kit of the settings out (`exaltWorking`: a solve runs, or the
   * question about loading the optimizer is open). A stand-in that nothing works out is shown for what it is, matched in the browser like any other kit that is not the files' own.
   */
  showExalt(view) {
    this.exaltShown = this.exaltDrawn = { ...view, pending: view.standIn === true && this.exaltWorking };
    this.tellExalt();
  }

  /**
   * Something works the kit of the settings out (`working`: a request starts, the question is asked, Try again), or nothing does any more (the visitor said no, pressed Stop, the optimizer failed, the code of the
   * optimizer could not be had, or the settings cannot be met). It is about the stand-in in the table, so it changes and tells nothing for a view that is not one (the answer the page was made with, a view
   * not drawn yet, a kit the optimizer drew). A view drawn afterwards starts as working again (`paint`).
   */
  setExaltStandIn(working) {
    const shown = this.exaltShown;
    if (shown === null || shown.standIn !== true) return;
    this.exaltWorking = working;
    if (shown.pending !== working) this.showExalt(shown);
  }

  /** The view that was being loaded is not drawn (it could not be had, or there was nothing to optimise for it): the section is told what is drawn, as it was before the view was asked for. */
  restoreExaltView() {
    this.exaltShown = this.exaltDrawn;
    this.tellExalt();
  }

  tellExalt() {
    for (const watcher of [...this.exaltWatchers]) {
      try {
        watcher();
      } catch {
        // a bug in the section is the section's, not the view's
      }
    }
  }

  /** The kit that Equip now draws (or null: none), as the Upgrade section tells it. */
  setEquipKit(kit) {
    this.equipKit = kit;
    for (const watcher of [...this.equipWatchers]) {
      try {
        watcher();
      } catch {
        // as above
      }
    }
  }

  // ---- the stats and the why of the rows of Wear this ----------------------------------------------------------------------------

  /**
   * Each row has a panel of its own (`data-f="more"`: a details element the page is made with, closed, whose summary is the button that opens it, so that it works without script and the
   * page does not move when this code starts). Here the summary is given what a disclosure button of this page has (aria-expanded and a name that says whose stats), and one button
   * of the title bar (`#kit-stats-all`, made disabled and out of sight, like the Change button) opens or closes all the rows.
   */
  enhanceKit() {
    const panels = this.rows.map((row) => field(row, "more"));
    if (!panels.some(Boolean)) return;
    this.rows.forEach((row, index) => {
      const panel = panels[index];
      const summary = panel?.querySelector("summary");
      if (!panel || !summary) return;
      summary.setAttribute("aria-expanded", String(panel.open));
      summary.className = "kit-toggle";
      this.toggles[index] = summary;
      if (panel.open) this.openRows.add(index);
      panel.addEventListener("toggle", () => this.syncRow(index));
      this.labelToggle(index, field(row, "name")?.textContent ?? "", Boolean(this.bakedKit[index].why));
    });
    const all = this.doc.getElementById("kit-stats-all");
    if (all) {
      all.disabled = false;
      all.addEventListener("click", () => {
        const open = !this.allOpen();
        this.rows.forEach((row, index) => {
          const panel = field(row, "more");
          if (panel && !panel.hidden) panel.open = open;
        });
        this.rows.forEach((row, index) => this.syncRow(index));
      });
      this.toggleAll = all;
    }
  }

  /** Are all the rows that have a panel open? */
  allOpen() {
    const shown = this.rows.map((row, index) => [field(row, "more"), index]).filter(([panel]) => panel && !panel.hidden);
    return shown.length > 0 && shown.every(([panel]) => panel.open);
  }

  /** Take the state of a row from its panel: the choice of a visitor (the browser opens and closes a details element itself). */
  syncRow(index) {
    const panel = field(this.rows[index], "more");
    if (!panel) return;
    if (panel.open) this.openRows.add(index);
    else this.openRows.delete(index);
    this.toggles[index]?.setAttribute("aria-expanded", String(panel.open));
    this.toggleAll?.setAttribute("aria-expanded", String(this.allOpen()));
  }

  labelToggle(index, name, why = false) {
    this.toggles[index]?.setAttribute("aria-label", (why ? "Stats and why for " : "Stats for ") + name);
  }

  /** Is the view the one the page was built with (the answer of the default view, which the why lines and the next best items are worked out for)? */
  isBaked(view) {
    const d = this.config.defaults;
    const s = view.scenario;
    return view.exact === true && view.state.weights === this.own && view.state.priorities === this.ownP && view.state.ev === d.ev && view.state.buffs === d.buffs && s.race === d.race && s.role === d.role && s.tier === d.tier && s.setup === d.setup;
  }

  /** The stats of an item at a tier: the shard's own, else those of another shard that lists the item, else nothing. */
  statsOf(item, tier) {
    return item.stats?.[tier] ?? this.statIndex.get(item.key)?.[tier] ?? null;
  }

  /** Keep the stats the shard carries, for the items an answer of the optimizer names (its own items have none). */
  indexStats(shard) {
    for (const item of shard.items) {
      if (item.stats) this.statIndex.set(item.key, { ...this.statIndex.get(item.key), ...item.stats });
    }
  }

  /** The panel of each row: the stats of the item at the tier shown and, for the view the page was built with, its why line; any other view has the note instead. */
  paintDetails(scenario, baked) {
    const note = this.q("#why-note");
    this.rows.forEach((row, index) => {
      const panel = field(row, "more");
      if (!panel) return;
      const item = scenario.kit[index] ?? null;
      const stats = field(panel, "stats");
      const why = field(panel, "why");
      let chip = row.querySelector(".kit-haste");
      let text = "";
      let haste = "";
      if (item) {
        const known = baked ? this.bakedKit[index].stats : this.statsOf(item, scenario.tier);
        text = known ?? (this.itemHref(item.key) !== null ? STATS_ON_PAGE : STATS_MISSING);
        haste = hasteChip(known) || hasteWords(item.haste); // (the worn haste the row's own stats say, beside the name, so that it is seen without opening them; an item of an answer of the optimizer that no shard lists has its haste at the answer's tier in `haste`)
      }
      if (!chip && haste !== "") {
        // the page is made with a chip only in a row that has worn haste: another view that has some in a row that had none is given one, where the page puts it (before the panel)
        chip = this.doc.createElement("span");
        chip.className = "kit-haste";
        panel.before(chip);
      }
      if (chip) {
        chip.textContent = haste;
        chip.hidden = haste === "";
      }
      if (stats) stats.textContent = text;
      if (why) {
        const kept = baked && item ? this.bakedKit[index].why : null;
        why.textContent = kept ?? "";
        why.hidden = kept === null || kept === "";
        markItem(why, ...(kept === null ? [] : this.bakedKit[index].whyKeys.split(" "))); // (the line names the next best item as well: the keys of the new ones among them are what the page was made with)
      }
      panel.hidden = !item; // (a place left empty has nothing to open)
      if (item) this.labelToggle(index, item.name, baked && why !== null && !why.hidden);
    });
    this.toggleAll?.setAttribute("aria-expanded", String(this.allOpen()));
    if (note) note.hidden = baked;
  }

  // ---- the Upgrade section: its code comes with the first use ---------------------------------------------------------------------------------

  /**
   * The controls of the section that wait for this code are enabled (the page is made with them off: without script there is nothing behind them), and the first focus, click or
   * file on the section loads its code. A file that comes before the code does is kept (the last one), and the code is given it. The browser would open a file dropped on a page in
   * place of the page, so a drag of a file is taken here, from the first moment and for good, whatever happens to the code of the section: it is always cancelled, so that no file
   * dropped on the page can open in place of it (the gear entered would be lost, and the name of the file, which the game gives after the character and the server, would be in the
   * address and the history). Over the section the drop effect is the section's to set; anywhere else it is none. A drag of text or a link is left alone.
   */
  bindUpgrade() {
    const refuse = (event) => {
      const transfer = event.dataTransfer;
      if (!transfer || !Array.from(transfer.types ?? []).includes("Files")) return;
      event.preventDefault(); // (the section does too, but its handlers may be gone, or never have been made)
      const target = event.target;
      if (target && typeof target.closest === "function" && target.closest("#upgrade") !== null) return; // over the section the effect is the section's
      try {
        transfer.dropEffect = "none";
      } catch {
        // a transfer that cannot say what it will do is refused all the same
      }
    };
    const view = this.doc.defaultView ?? this.win; // (the window of the page: `win` may be a stand-in that only has an address and a history)
    view.addEventListener("dragover", refuse);
    view.addEventListener("drop", refuse);
    const section = this.q("#upgrade");
    if (!section) return;
    for (const control of section.querySelectorAll("[data-wake]")) control.disabled = false;
    const files = [];
    const onEvent = (event) => {
      const transfer = event.dataTransfer;
      const target = event.target;
      if (event.type === "dragenter" || event.type === "dragover" || event.type === "drop") {
        if (!transfer || !Array.from(transfer.types ?? []).includes("Files")) return; // text or a link dragged over the section: none of its business
        event.preventDefault();
        if (event.type === "drop" && transfer.files.length > 0) files.splice(0, files.length, ...transfer.files);
      } else {
        const control = target && typeof target.closest === "function" ? target.closest(UPGRADE_CONTROLS) : null;
        if (control === null || control.closest("#upgrade-load") !== null) return; // a click on the words of the section is not a use of it, nor is the button of its message (it has its own go)
        if (event.type === "change" && target.type === "file" && target.files.length > 0) {
          files.splice(0, files.length, ...target.files);
          target.value = "";
        }
      }
      this.wakeUpgrade(section, onEvent, files);
    };
    for (const type of UPGRADE_EVENTS) section.addEventListener(type, onEvent, true);
    // a kit to show and gear to restore do not wait for a first use of the section; nothing else is loaded for a page that has neither
    this.stored = this.readStoredGear();
    if (this.kit.payload !== null || this.stored !== null) this.wakeUpgrade(section, onEvent, files);
  }

  /** What the device holds of the remembered gear, or null: one read, guarded (the device may be missing, blocked or full). */
  readStoredGear() {
    try {
      return getStorage(this.win)?.getItem(GEAR_KEY) ?? null;
    } catch {
      return null;
    }
  }

  wakeUpgrade(section, onEvent, files) {
    if (this.waking || this.upgrade !== null) return;
    this.waking = true;
    const line = this.q("#upgrade-load");
    this.track(
      this.loadUpgrade()
        .then((module) => {
          this.setStatus("", undefined, undefined, line, "#upgrade-h"); // the message of an earlier use is cleared; the focus, if it was on its button, goes to the heading of the section
          this.upgrade = module.initUpgrade(section, {
            doc: this.doc,
            win: this.win,
            fetch: this.fetchJson,
            release: this.release,
            rulesVersion: this.rulesVersion,
            files: files.slice(),
            onUpdated: () => this.dataUpdated(),
            reload: () => this.reload(),
            announce: (text) => this.announce(text),
            track: (promise) => this.track(promise),
            loadEngine: this.loadEngine,
            kit: this.kit.payload === null ? null : this.kit,
            remember: { key: GEAR_KEY, storage: getStorage(this.win), stored: this.stored },
            valueView: () => this.valueView(),
            shareQuery: () => this.shareQuery(), // (the switches of the view the page shows: the link of a shared kit carries them)
            onEquipKit: (kit) => this.setEquipKit(kit),
            // the panel of the kit is code of a chunk of its own: when it cannot be had, the page says so at the top, where the kit would be shown
            onKitFailed: () => this.setStatus(KIT_NOT_LOADED, () => this.reload(), "Reload"),
            // the view the page shows, not the state of the switches (a view that could not be loaded is not shown); its setup is the one shown, never none
            view: () => ({ race: this.displayed.race, role: this.displayed.role, buffs: this.displayed.buffs, evidence: this.displayed.ev, setup: this.displayed.setup, weights: this.weightsTable(this.displayed.weights, this.displayed.priorities, this.displayed.role), ...this.reincOf(this.displayed), ...(this.displayed.stab === "" ? {} : { backstab: this.displayed.stab }) }),
            onView: (callback) => {
              this.viewWatchers.add(callback);
              return () => this.viewWatchers.delete(callback);
            },
            words: {
              tierLabel,
              arrivalText,
              reachWords,
              fmtInt,
              fmtSigned,
              displayInt,
              emptyName: EMPTY_NAME,
              slotLabel: (index) => this.slotLabel(index),
              raceName: (code) => this.raceName(code),
              viewText: () => this.viewText(),
              setupText: (code) => this.setupPhrase(code),
              spoil: this.spoil,
            },
          });
          // handed over: the section has its own handlers now. A start that fails leaves these where they are, so that a file given afterwards is still kept for the next use
          for (const type of UPGRADE_EVENTS) section.removeEventListener(type, onEvent, true);
          this.told = false;
          return this.upgrade.ready();
        })
        .catch(() => {
          // the code could not be fetched (or would not start). The next use of a control tries again, silently (a browser that does not keep a failed fetch then has the section), but
          // the visitor is told once, with the one thing that always works: a reload
          this.waking = false;
          this.sayUpgrade(NOT_LOADED_UPGRADE, !this.told);
          this.told = true;
          // a shared kit is shown at the top of the page, and the section's own line is far from it
          if (this.kit.payload !== null) this.setStatus(KIT_NOT_LOADED, () => this.reload(), "Reload");
        }),
    );
  }

  /** A message in the line of the Upgrade section, near its controls (the status at the top of the page is far from them), with a Reload button, and said to a screen reader as well. */
  sayUpgrade(text, speak = true) {
    this.setStatus(text, () => this.reload(), "Reload", this.q("#upgrade-load"), "#upgrade-h");
    if (speak) this.announce(text);
  }

  /** On a narrow screen the switches are folded away behind a line that says what is shown; the Change button opens them. */
  bindChange() {
    const button = this.q("#switches-toggle");
    const panel = this.q("#switches");
    if (!button || !panel) return;
    button.disabled = false; // the line is in the page from the start, with the button drawn invisible; there is something to open once this code runs
    this.q("#view-bar")?.setAttribute("data-ready", ""); // a browser that does not know the scripting media query shows the line by this mark
    button.addEventListener("click", () => {
      const open = !panel.hasAttribute("data-open");
      panel.toggleAttribute("data-open", open);
      button.setAttribute("aria-expanded", String(open));
    });
  }

  /** The priorities control is drawn at the start, by script, into the expander "Adjust the weights yourself" (closed, so that nothing moves), or into the section of the choices of a page that has none; its code is this script's, and nothing is fetched for it. */
  drawPriorities() {
    const controls = (this.presetsAhead ? this.q("#adjust") : null) ?? this.q(".controls"); // (the expander is for a page that draws the row of presets: the others keep the control in the section of the choices)
    if (!controls) return;
    this.priorities = drawPriorities(this.doc, controls, {
      onChange: (next) => this.choosePriorities(next),
      onReset: () => {
        this.choosePriorities(this.ownP);
        this.priorities?.focus(); // (the button goes off with the choice: the focus goes to the first of the steps)
      },
      onPreset: (next) => this.choosePriorities(next),
      onRates: () => this.track(this.wakeWeights().then((weights) => weights?.showRates())),
      onWarm: () => this.warmPriorities(),
    });
    this.priorities.sync(this.displayed.priorities);
    this.priorities.setPreset(PRESET_ROLES.includes(this.displayed.role));
    this.priorities.setAgility(this.agilityCounts(this.displayed.role));
    if (this.presetsAhead) {
      this.q("#presets")?.setAttribute("data-on", ""); // (the page script has drawn the control: the stylesheet shows the expander, and the boot script no longer gives the room up)
      this.q(".controls")?.setAttribute("data-prio", ""); // (and the gap that a browser without `:has` kept in the choices goes, as it goes on a page that draws the control there)
    }
  }

  /** Whether agility counts for a build (it does not in the Berserker stance: the radio of the build is marked `data-noagi` from the stance the bundle carries). */
  agilityCounts(role) {
    return !this.radios("role").find((radio) => radio.value === role)?.hasAttribute("data-noagi");
  }

  /**
   * The first touch of the control (a focus in it, a moment before a step is chosen) reads what the build weighs, from the chunk of the weights and the bundle of the trio, so that the selects of the
   * stats it does not weigh are disabled before they can be used. It is read for a page that is touched and for none that is not. A failure is not said here (a step that is then chosen says it), and the
   * next change of a step re-arms it (a focus alone does not read twice).
   */
  warmPriorities() {
    this.track(
      this.wakeWeights()
        .then((weights) => {
          if (weights === null) throw new WeightsNotLoaded(NOT_LOADED_WEIGHTS); // (the code did not come: a failure like any other, and the next touch asks again)
          return weights.loadOwn();
        })
        .then(() => this.syncCounted())
        .catch(() => this.priorities?.rearm()),
    );
  }

  /** The selects of the stats that the build of the view shown does not weigh are disabled (once the build is read). */
  syncCounted() {
    this.priorities?.setCounted(this.weights?.hasOwn() ? this.weights.counted(this.displayed.role) : null);
  }

  /** The visitor chose steps, or put them all back: the page applies the new view, as it does for any other switch. */
  choosePriorities(next) {
    this.focusAfterRetry = false;
    this.track(this.apply({ ...this.desired(this.wantedSetup), priorities: next }, { url: true, announce: "priorities" }));
  }

  /** The chunk of the weights, loaded, with the role's own weights read: a choice of priorities is made of them. */
  async loadOwnWeights() {
    const weights = await this.wakeWeights();
    if (weights === null) throw new WeightsNotLoaded(NOT_LOADED_PRIORITIES);
    try {
      await weights.loadOwn();
    } catch (error) {
      if (error?.dataUpdated === true) throw new DataUpdated(); // (the site was released again: the one line of every page that meets that, and no Try again that could never work)
      throw error;
    }
  }

  /**
   * What the exchange rates are worked out for: the kit that Wear this draws now and the view it is for (`{places, view}`, the shapes the evaluator takes), or null when the page has no kit to read. The
   * baked answer has no kit in a script's hands: it is read from the shard of its view, as the section Get these first reads it.
   */
  async kitForRates() {
    if (this.standIn) return { pending: true }; // (the kit drawn stands in for one the optimizer is working out, or did not work out: it is not the kit of the settings)
    let drawn = this.drawn;
    if (drawn === null) {
      const d = this.config.defaults;
      const shard = await this.loadShard(d.ev, withoutHaste(d.buffs) === "own" ? "own" : "group");
      const scenario = shard.scenario(d.race, d.role, d.tier, d.setup);
      if (!scenario) return null;
      drawn = { kit: scenario.kit, tier: scenario.tier };
    }
    const shown = this.displayed;
    const places = drawn.kit.flatMap((item, slotIndex) => (item ? [{ slotIndex, key: item.key, tier: drawn.tier }] : []));
    return {
      places,
      steps: shown.priorities !== this.ownP,
      view: { race: shown.race, role: shown.role, buffs: shown.buffs, evidence: shown.ev, setup: shown.setup, weights: this.weightsTable(shown.weights, shown.priorities, shown.role), ...this.reincOf(shown) },
    };
  }

  /** The sliders are drawn by their chunk, which comes the first time the Weights assumption is opened. */
  bindWeights() {
    const details = this.q("#assume-weights");
    if (details) details.addEventListener("toggle", () => details.open && this.wakeWeights());
  }

  /**
   * Load the chunk of the sliders and the answers for the settings the shards lack, once. A browser keeps a failed module fetch until the page is reloaded, so the visitor is told with
   * a Reload button; the next use tries again all the same (a browser that does not keep it then has the code). Resolves to what the chunk made, or null.
   */
  wakeWeights() {
    if (this.weights !== null) return Promise.resolve(this.weights);
    this.wakingWeights ??= this.loadWeights()
      .then((module) => {
        this.weights = module.initWeights(this, { fmtInt, displayInt });
        if (this.q("#status .status-text")?.textContent.startsWith(NOT_LOADED_WEIGHTS)) this.setStatus(""); // (the sentence, and what the table shows after it)
        this.paintAssumptions(this.displayed); // the words for the sliders are the chunk's: the lines that say them are drawn again
        if (this.shown && !this.shown.exact && !this.impossibleStab(this.shown)) this.weights.settle(this.shown, this.lastKind); // what the page shows is worked out now, whenever the code came
        return this.weights;
      })
      .catch(() => {
        this.wakingWeights = null;
        // the table then shows the shards' answer nearest to the choice (the common group buffs for the raid), and the line says so
        const view = this.shown;
        const standIn = view && !view.exact ? ` The table shows the precomputed answer for ${this.nearest(view.state.buffs, view.state.reinc, view.state.stab, view.state.reinc55)}, not for your settings.` : "";
        this.setExaltStandIn(false); // (nothing will work the settings out until the code is had: the kit in the table is the one the lines and the plan are for)
        this.setStatus(NOT_LOADED_WEIGHTS + standIn, () => this.reload(), "Reload");
        return null;
      });
    this.track(this.wakingWeights);
    return this.wakingWeights;
  }

  /**
   * Whether the view asks for what no kit can be: a piercer in the main hand under a setup whose main hand takes two-handers alone (`data-nomain` of the select). The page knows it, so it asks nothing: no request, no
   * question about the download. It says so in its status line, as the plain words they are and not as a failure, and the table holds the kit with no requirement.
   */
  impossibleStab(view) {
    return view.state.stab === "main" && this.nomain.includes(view.scenario.setup);
  }

  /** Tell the chunk, if it is there or is needed, which view the page shows now, and the switch whose change the answer is announced with. */
  settle(view, kind) {
    if (this.impossibleStab(view)) {
      this.weights?.cancel(); // (an answer that was being worked out for the view before is not drawn, and the answer area says nothing of it)
      this.setExaltStandIn(false); // (nothing is worked out for it: the kit in the table is all there will be)
      this.weights?.ratesChanged(false); // (and the line of the rates, if it is open, says that none is worked out)
      this.setStatus([this.q("#status .status-text")?.textContent, STAB_TWO_HANDER, tableShowsKit(view.state)].filter(Boolean).join(" "));
      return;
    }
    if (this.weights !== null) {
      this.weights.settle(view, kind);
      return;
    }
    if (!view.exact) this.wakeWeights(); // (the code settles the view that is shown when it comes)
  }

  /** The data was published again since the page was made. */
  dataUpdated() {
    this.setStatus(UPDATED, () => this.reload(), "Reload");
  }

  track(promise) {
    this.pending.add(promise);
    const done = () => this.pending.delete(promise);
    promise.then(done, done);
    return promise;
  }

  /** Resolves when nothing is being loaded or drawn. */
  async whenIdle() {
    while (this.pending.size > 0) await Promise.allSettled([...this.pending]);
  }

  /** Draw the shown view again from the data, extras included. For tests, which compare it with the baked page. */
  async refresh() {
    await this.track(this.apply({ ...this.state, priorities: this.allOffShown ?? this.state.priorities }, { force: true }));
    await this.whenIdle();
  }

  onChange(target) {
    this.focusAfterRetry = false; // a new choice of the visitor's own ends the retry
    if (target.name === "buffs" && this.ench) this.ench.disabled = target.value !== "group"; // (the box goes with the group choice at once, not when the view has loaded)
    const kind = target.id === "sw-race" ? "race" : target.id === "sw-tier" ? "tier" : target.id === "buffs-ench" || target.id === "buffs-haste" ? "buffs" : target.id === "sw-reinc55" ? "reinc" : target.name; // race, tier, role, setup, buffs or reinc (the two counts of the reincarnations are one switch in the words)
    this.track(this.apply(this.desired(target.name === "setup" ? target.value : this.wantedSetup), { url: true, announce: kind }));
  }

  /** What the controls ask for: the switches as they are, the setup as given (null is the role's best) and the sliders as the visitor last left them. */
  desired(setup) {
    return {
      race: this.q("#sw-race").value,
      role: this.checkedValue("role"),
      tier: Number(this.q("#sw-tier").value),
      ev: this.state.ev,
      buffs: this.buffsValue(),
      setup,
      weights: this.wantedWeights,
      priorities: this.wantedPriorities,
      reinc: this.reinc === null ? 0 : Number(this.reinc.value),
      reinc55: this.reinc55 === null ? 0 : Number(this.reinc55.value),
      stab: this.stab === null ? "" : this.stab.value,
    };
  }

  // ---- loading ------------------------------------------------------------------------------------------------------------

  loadJson(url) {
    return this.fetchJson(url, { credentials: "same-origin" }).then((response) => {
      if (!response.ok) throw new Error("HTTP " + response.status);
      return response.json();
    });
  }

  /** A file that is made for another release than the page's is refused (a file that is no data file at all failed to parse before this). */
  sameRelease(parsed) {
    if (this.release !== null && parsed.release !== this.release) throw new DataUpdated();
    return parsed;
  }

  loadShard(evidence, buffs) {
    const key = evidence + "-" + buffs;
    if (!this.shards.has(key)) {
      const promise = this.loadJson(this.base + key + ".json")
        .then(parseShard)
        .then((shard) => {
          this.sameRelease(shard);
          this.indexStats(shard);
          this.places ??= shard.places;
          this.settled.add(key);
          return shard;
        });
      promise.catch(() => {
        if (this.shards.get(key) === promise) this.shards.delete(key);
      });
      this.shards.set(key, promise);
    }
    return this.shards.get(key);
  }

  loadExtra(key, path, parse) {
    if (!this.extraData.has(key)) {
      const promise = this.loadJson(this.base + path + ".json").then(parse).then((parsed) => this.sameRelease(parsed));
      promise.catch(() => {
        if (this.extraData.get(key) === promise) this.extraData.delete(key);
      });
      this.extraData.set(key, promise);
    }
    return this.extraData.get(key);
  }

  /** The runner-ups file of a role (every tier of the run is in it, so it is fetched once and the tier is read from it), or null when there is none. */
  async loadRunnerups(role) {
    if (!this.runnerupFiles.has(role)) return null;
    return this.loadExtra("runnerups/" + role, "runnerups/" + role, parseRunnerups);
  }

  // ---- the work -----------------------------------------------------------------------------------------------------------

  async apply(desired, { url = false, announce = false, force = false, notice = null } = {}) {
    const token = ++this.token;
    this.applying = token; // an answer of the optimizer for the view that is leaving is not drawn from here until this view is shown (or could not be)
    this.wantedSetup = desired.setup;
    this.wantedWeights = desired.weights;
    this.wantedPriorities = desired.priorities;
    // the shards have the own buffs and the common group buffs: the other buff sets are shown with the shard of the group until the optimizer's answer takes its place
    const buffs = withoutHaste(desired.buffs) === "own" ? "own" : "group";
    let shard;
    try {
      // a retry keeps its button (and the focus on it) while the view loads again
      if (!this.settled.has(desired.ev + "-" + buffs)) {
        this.clearCommon(); // (a shard is coming, or is on its way from an earlier request: the section holds nothing of the one that is leaving)
        this.setStatus("Loading this view…", this.focusAfterRetry ? this.retries.get(this.q("#status")) : undefined);
      }
      shard = await this.loadShard(desired.ev, buffs);
      // a choice of priorities is made of the role's own weights, which the chunk of the weights reads from the bundle of the trio: the view waits for them, so that every request, and the Upgrade section, has the choice's weights
      if (desired.priorities !== this.ownP && !this.weights?.hasOwn()) {
        this.setStatus("Loading this view…", this.focusAfterRetry ? this.retries.get(this.q("#status")) : undefined);
        await this.loadOwnWeights();
      }
    } catch (error) {
      if (token === this.token) this.fail(desired, { url, announce, force, notice }, error);
      return;
    }
    if (token !== this.token) return;
    const view = this.resolve(shard, desired);
    if (!view) {
      this.fail(desired, { url, announce, force, notice });
      return;
    }
    let off = null; // the choice, while every step is Off and the view is another than the one shown
    if (desired.priorities !== this.ownP && this.weights?.hasOwn()) {
      // the steps of the stats that the build of this role does not weigh are never a choice (they are Normal here, and in the address); with nothing left to weigh there is nothing to optimise
      const fixed = this.weights.normalize(view.scenario.role, view.state.priorities);
      if (fixed !== view.state.priorities) {
        view.state = { ...view.state, priorities: fixed };
        view.exact = this.isPrecomputed(view.state);
      }
      if (this.weights.allOff(view.scenario.role, fixed)) {
        if (!this.differsFromShown(view) && !this.tableIsNotTheShards()) {
          this.nothingToWeigh(fixed, { view, url, notice });
          return;
        }
        // another race, role, tier, weapons, buffs or sliders than the ones shown, or the table holds an answer of the optimizer (or a stand-in for one) for steps that are gone: the kit shown must be the one
        // asked for, so it is the build's own for that view (the precomputed one, as if every step were Normal; for a view that no shard answers the stand-in, and the optimizer's answer for it, which the
        // end of this function asks for as for any other view), with the selects left at Off and the words saying why
        off = fixed;
        view.state = { ...view.state, priorities: this.ownP };
        view.exact = this.isPrecomputed(view.state);
      }
    }
    this.allOffShown = off;
    this.paint(view);
    this.state = view.state;
    this.wantedSetup = view.state.setup;
    this.wantedWeights = view.state.weights;
    this.wantedPriorities = off ?? view.state.priorities;
    this.lastKind = announce;
    this.setStatus([off === null ? null : ALL_OFF, view.notice, notice].filter(Boolean).join(" "));
    this.updateReport(view);
    if (url) this.writeUrl(view);
    if (announce && view.exact) this.say(view, announce); // (the answer of the optimizer is announced when it is there)
    if (this.focusAfterRetry) {
      // the Try again button is gone now: the focus goes to the answer, a place that is always there
      this.focusAfterRetry = false;
      this.q("#wear-h")?.focus();
    }
    this.renderExtras(force);
    this.applying = 0;
    this.settle(view, announce);
  }

  /** Does the table hold something other than the shard's own kit of the view: an answer of the optimizer, or the stand-in that waits for one? */
  tableIsNotTheShards() {
    return this.standIn || this.root.classList.contains("solved");
  }

  /**
   * Every stat of the control is Off, or not weighed by the build, the view is the one shown and the table holds the shard's own kit of it (`apply` draws the view's own kit when it does not): no kit is worked out (the only weight left would be charisma, and the page would call a kit of the most
   * charisma "solved for your settings"). The page says so (with the notice of the address, if it had one), keeps the kit it shows, tells the section what it shows, disables the selects of what the
   * build does not weigh, and writes the address with every step Off, as it does for any other view, so that a reload returns to the same state; the selects stay as they were set, so that raising one is the
   * way on (or Reset). An answer still on its way for steps that are gone is not drawn: under this line it would say "Solved for your settings". (For another view the kit shown is the build's own for it: see `apply`.)
   */
  nothingToWeigh(fixed, { view, url = false, notice = null }) {
    this.allOffShown = fixed;
    this.wantedPriorities = fixed;
    this.priorities?.sync(fixed);
    this.applying = 0;
    this.weights?.cancel(); // (the settings that were wanted are not any more: no answer for them is drawn, and the answer area says nothing of them)
    this.restoreExaltView();
    this.syncCounted();
    this.setStatus([ALL_OFF, notice].filter(Boolean).join(" "));
    if (url) this.writeUrl(view);
  }

  /** Is the view that was resolved another than the one the page shows: the race, role, tier, weapons, buffs or sliders? */
  differsFromShown(view) {
    const s = view.scenario;
    const shown = this.displayed;
    return s.race !== shown.race || s.role !== shown.role || s.tier !== shown.tier || s.setup !== shown.setup || view.state.buffs !== shown.buffs || view.state.weights !== shown.weights || view.state.reinc !== shown.reinc || view.state.reinc55 !== shown.reinc55 || view.state.stab !== shown.stab;
  }

  /** Turn what was asked for into a scenario that exists. A setup the role does not have falls back to its best; so does a setup that is the best. */
  resolve(shard, desired) {
    const d = this.config.defaults;
    const pick = (set, wanted, fallback) => (set.has(wanted) ? wanted : set.has(fallback) ? fallback : [...set][0]);
    const race = pick(shard.races, desired.race, d.race);
    const role = pick(shard.roles, desired.role, d.role);
    const tier = pick(shard.tiers, desired.tier, d.tier);
    const offered = shard.setupsFor(role);
    const best = shard.bestSetup(race, role, tier);
    let setup = desired.setup;
    let notice = null;
    if (setup !== null && !offered.includes(setup)) {
      notice = this.setupLabel(setup) + " is not available for this role. Showing its best setup instead: " + this.setupLabel(best) + ".";
      setup = null;
    } else if (setup === best) setup = null; // choosing the best, or naming it in the address, is following it
    const scenario = shard.scenario(race, role, tier, setup ?? best);
    if (!scenario) return null;
    const state = { race, role, tier, ev: desired.ev, buffs: desired.buffs, setup, weights: desired.weights, priorities: desired.priorities, reinc: desired.reinc, reinc55: desired.reinc55, stab: desired.stab };
    return { shard, scenario, best, offered, notice, state, exact: this.isPrecomputed(state) };
  }

  setupLabel(code) {
    return this.config.setups.find((s) => s.code === code)?.label ?? code;
  }

  fail(desired, options, error) {
    this.wantedSetup = this.state.setup;
    this.wantedWeights = this.state.weights;
    this.wantedPriorities = this.allOffShown ?? this.state.priorities;
    this.setControls(this.displayed);
    this.applying = 0;
    this.weights?.release(); // (an answer for the view still shown that waited for this one is drawn now)
    this.restoreExaltView(); // (the page still shows what it showed: the section is told so, and not the view that was asked for)
    const common = this.q("#common");
    if (common) common.open = false; // (the section was emptied for the shard that did not come: closed, with its summary, and no word of it)
    if (error instanceof WeightsNotLoaded) {
      // the line of the weights said it with a Reload at the first failure: a failed module fetch is kept until the page is reloaded, so a Try again here could never work
      this.setStatus(NOT_LOADED_WEIGHTS + " " + this.revertNote(desired), () => this.reload(), "Reload");
      return;
    }
    if (error instanceof DataUpdated) {
      // the same file would come again: the way out is the page that goes with the data
      this.setStatus(UPDATED + " " + this.revertNote(desired), () => this.reload(), "Reload");
      return;
    }
    this.setStatus(NOT_LOADED + " " + this.revertNote(desired), () => {
      this.focusAfterRetry = true;
      this.track(this.apply(desired, options));
    });
  }

  /** Why the switches look as they did before: what the visitor changed went back, and what the page still shows. */
  revertNote(desired) {
    const shown = this.displayed;
    const changes = [];
    if (desired.race !== shown.race) changes.push(["race", "is", this.raceName(shown.race)]);
    if (desired.role !== shown.role) changes.push(["role", "is", this.roleLabel(shown.role)]);
    if (desired.tier !== shown.tier) changes.push(["tier", "is", tierLabel(shown.tier)]);
    if (desired.setup !== null && desired.setup !== shown.setup) changes.push(["weapons", "are", this.setupLabel(shown.setup)]);
    if (desired.buffs !== shown.buffs) changes.push(["buffs", "are", this.buffsPhrase(shown.buffs)]);
    if (desired.weights !== shown.weights) changes.push(["weights", "are", this.weightsText(shown.weights)]);
    if (desired.reinc !== shown.reinc || desired.reinc55 !== shown.reinc55) changes.push(["reincarnations", "are", this.reincText(shown.reinc, shown.reinc55)]);
    if (desired.stab !== shown.stab) changes.push(["backstab weapon", "is", shown.stab === "" ? "no requirement" : this.stabText(shown.stab)]);
    const standing = this.allOffShown ?? shown.priorities; // (the selects as they stand: with every step Off the kit shown is the build's own)
    if (desired.priorities !== standing) changes.push(["priorities", "are", sayPriorities(standing)]);
    if (changes.length === 1) return "The " + changes[0][0] + " " + changes[0][1] + " back at " + changes[0][2] + ".";
    return "Still showing " + this.summaryOf(shown) + ".";
  }

  summaryOf(shown) {
    return this.raceName(shown.race) + ", " + this.roleLabel(shown.role) + ", " + tierLabel(shown.tier) + ", " + this.setupLabel(shown.setup);
  }

  // ---- writing to the page --------------------------------------------------------------------------------------------------

  /**
   * The message of #status (or of the line `status` that is given, with `home` the selector of the heading the focus goes to), with a Try again button (or another, named by
   * `label`) when there is something to try. The button is made once and stays while the message goes on (a retry that fails again must not take it from under the
   * visitor's focus); it goes when the message does, and the focus goes to the answer then. An empty #status is hidden from the eye and not from the accessibility tree.
   */
  setStatus(text, retry, label = "Try again", status = this.q("#status"), home = "#wear-h") {
    if (!status) return;
    let words = status.querySelector(".status-text");
    let button = status.querySelector("button");
    if (text) {
      if (!words) {
        words = this.doc.createElement("span");
        words.className = "status-text";
        status.prepend(words);
      }
      if (words.textContent !== text) words.textContent = text; // (the same words are not written twice: a live region says them again for every write)
    } else if (words) words.remove();
    if (retry) {
      this.retries.set(status, retry);
      if (!button) {
        button = this.doc.createElement("button");
        button.setAttribute("type", "button");
        button.className = "btn";
        button.addEventListener("click", () => this.retries.get(status)?.());
        status.append(button);
      }
      button.textContent = label;
    } else if (button) {
      const held = this.doc.activeElement === button;
      button.remove();
      if (held) this.q(home)?.focus();
    }
    status.classList.toggle("quiet", !text && !retry);
  }

  /** Say something to a visitor who cannot see the page. */
  announce(text) {
    const live = this.q("#announce");
    if (live) live.textContent = text;
  }

  /** The words that name the switch a change was made with (`kind`: race, role, tier, setup, buffs, weights, reinc, stab, priorities, preset or back), with what it was set to; undefined for no switch. */
  kindLead(view, kind) {
    const s = view.scenario;
    return {
      race: "Race " + this.raceName(s.race),
      role: "Role " + this.roleLabel(s.role),
      tier: "Tier " + tierLabel(s.tier),
      setup: "Weapons " + this.setupLabel(s.setup),
      buffs: "Buffs " + this.buffsPhrase(view.state.buffs),
      weights: "Weights " + this.weightsText(view.state.weights),
      reinc: "Reincarnations " + this.reincText(view.state.reinc, view.state.reinc55).replace(/ reincarnations?/, "") + ", attribute cap " + this.statCap(view.state.reinc, view.state.reinc55),
      stab: "Backstab weapon " + (view.state.stab === "" ? "no requirement" : this.stabText(view.state.stab)),
      priorities: "Priorities " + sayPriorities(this.allOffShown ?? view.state.priorities), // (every step Off: the choice, which the selects and the status line say, not the steps of the build's own kit that is asked for)
      preset: "Preset " + this.presetLabel,
      back: "Back at the precomputed answer",
    }[kind];
  }

  /** Tell a visitor who cannot see the page what a change did when no answer of the optimizer will come for it: the switch, then what the table shows (`text`). */
  sayStandIn(kind, text) {
    const node = this.q("#announce");
    if (!node || !this.shown) return;
    const lead = this.kindLead(this.shown, kind);
    node.textContent = (lead ? lead + ". " : "") + text;
  }

  /**
   * Tell a visitor who cannot see the page what a change of a switch did: which switch, what is shown now, and what it is worth. The answer of the optimizer (`solved`: its kit value) says so,
   * and is told once, when it is there.
   */
  say(view, kind, solved = null) {
    const node = this.q("#announce");
    if (!node) return;
    const s = view.scenario;
    const lead = this.kindLead(view, kind);
    const value = solved === null ? s.value : solved.value;
    node.textContent =
      (lead ? lead + ". " : "") +
      (solved === null ? "" : "Solved for your settings. ") +
      "Showing " +
      this.summaryOf({ race: s.race, role: s.role, tier: s.tier, setup: s.setup }) +
      ". Kit value " +
      fmtInt(displayInt(value)) +
      ".";
  }

  raceName(code) {
    return this.config.races.find((r) => r.code === code)?.name ?? code;
  }

  roleLabel(code) {
    return this.config.roles.find((r) => r.code === code)?.label ?? code;
  }

  /** The address of the view. The weapon setup is in it only if the visitor chose one: the role's best is not a choice, and writing it
   * down would turn it into one on the next visit. The address holds only the page's own parameters (that is its canonical form), so a
   * parameter that belongs to someone else, a campaign tag say, is dropped when it is written; the fragment (`#...`) is the visitor's own
   * and stays. */
  writeUrl(view) {
    const state = view.state;
    const params = new URLSearchParams({ race: state.race, role: state.role, tier: String(state.tier) });
    if (state.setup !== null) params.set("setup", state.setup);
    params.set("buffs", this.buffsWord(state.buffs));
    if (state.buffs.endsWith(HASTE)) params.set(HASTE_PARAM, "1");
    if (state.reinc !== 0) params.set(REINC_PARAM, String(state.reinc)); // (the reincarnations; with none it is the page that was made, which is not written either)
    if (state.reinc55 !== 0) params.set(REINC55_PARAM, String(state.reinc55)); // (the ones done at level 55, the same)
    if (state.stab !== "") params.set(STAB_PARAM, state.stab); // (the backstab requirement, the same)
    if (state.weights !== this.own) params.set("w", state.weights); // (the sliders; with every one at x1 it is the role's own, which is not written)
    const priorities = this.allOffShown ?? state.priorities; // (the selects as they stand: with every step Off the kit is the build's own and the address says Off, so that a reload returns to the same state)
    if (priorities !== this.ownP) params.set("p", priorities); // (the priorities; with every one Normal it is the role's own, which is not written either)
    try {
      // the entry keeps the state it has: something else may hold a state there (a link to a kit), and rewriting the address is not the place to drop it
      this.win.history.replaceState(this.win.history.state, "", "?" + params.toString() + this.win.location.hash);
    } catch {
      // a sandboxed frame may refuse; the page itself is right either way
    }
  }

  /**
   * The switches of the view the page shows, as the address writes them (``race=OGR&role=tank&tier=11&buffs=own``, with no question mark), for the link of a shared kit: a link that opens
   * the page on the sharer's race, build and tier. It is the page's own address, with the parts of the query that are not the page's left out (a campaign tag, say), or nothing while the page shows the
   * view it was made with (the address of such a page has no switch, and the link then needs none). The fragment is never in it.
   */
  shareQuery() {
    const own = new Set(["race", "role", "tier", "setup", "buffs", HASTE_PARAM, REINC_PARAM, REINC55_PARAM, STAB_PARAM, "w", "p"]);
    const kept = new URLSearchParams();
    for (const [key, value] of new URLSearchParams(this.win.location.search)) if (own.has(key)) kept.append(key, value);
    return kept.toString();
  }

  /** The link of the footer that reports a problem names the answer that the table shows, so that a report can be looked at as it was seen: the precomputed answer nearest to the settings
   * (the own buffs or the common group buffs, the role's own weights) until the answer of the optimizer for the settings is drawn, and the settings then (`solved`). The build writes
   * it for the view the page opens on; here its `page` (the address of the page, with the view as the query) follows what is shown. (The address of the page itself names the settings
   * the visitor asked for, so that a reload works them out again.) */
  updateReport(view, solved = false) {
    const link = this.doc.getElementById("report-link");
    if (!link || this.reportBase === null) return;
    let url;
    let page;
    try {
      url = new URL(this.reportBase);
      page = new URL(url.searchParams.get("page"));
    } catch {
      return; // not an address: left as the build wrote it
    }
    const s = view.scenario;
    const shown = view.exact || solved; // (else the table shows the shard of the nearest settings)
    const buffs = shown || withoutHaste(view.state.buffs) === "own" ? view.state.buffs : "group";
    const asked = { race: s.race, role: s.role, tier: String(s.tier), setup: s.setup, buffs: this.buffsWord(buffs) };
    if (shown && buffs.endsWith(HASTE)) asked[HASTE_PARAM] = "1";
    if (shown && view.state.reinc !== 0) asked[REINC_PARAM] = String(view.state.reinc);
    if (shown && view.state.reinc55 !== 0) asked[REINC55_PARAM] = String(view.state.reinc55);
    if (shown && view.state.stab !== "") asked[STAB_PARAM] = view.state.stab;
    if (shown && view.state.weights !== this.own) asked.w = view.state.weights;
    if (shown && view.state.priorities !== this.ownP) asked.p = view.state.priorities;
    page.search = new URLSearchParams(asked).toString();
    url.searchParams.set("page", page.href);
    link.setAttribute("href", url.href);
  }

  /** Put the switches in the state the page shows. */
  setControls(shown) {
    this.q("#sw-race").value = shown.race;
    this.q("#sw-tier").value = String(shown.tier);
    for (const radio of this.radios("role")) radio.checked = radio.value === shown.role;
    // the Enchanter is a box under the group choice: it goes with the group, and keeps what the visitor left in it while the own buffs or the raid are chosen
    const base = withoutHaste(shown.buffs);
    const chosen = base === ENCHANTER ? "group" : base;
    for (const radio of this.radios("buffs")) radio.checked = radio.value === chosen;
    if (this.ench) {
      if (chosen === "group") this.ench.checked = base === ENCHANTER;
      this.ench.disabled = chosen !== "group";
    }
    if (this.haste) this.haste.checked = base !== shown.buffs; // (a haste spell goes with any buff set)
    if (this.reinc) this.reinc.value = String(shown.reinc);
    if (this.reinc55) this.reinc55.value = String(shown.reinc55);
    if (this.stab) this.stab.value = shown.stab;
    this.paintUpgradeNote(shown.stab);
    this.weights?.sync(shown.weights);
    this.priorities?.sync(this.allOffShown ?? shown.priorities);
    this.priorities?.setPreset(PRESET_ROLES.includes(shown.role)); // ("Resists first" is for the builds that stand in front)
    this.priorities?.setAgility(this.agilityCounts(shown.role)); // (the note about armor class and agility is for a build in which agility counts)
    this.paintRoleNote(shown.role); // (the line that points to Melee damage is for the build shown, and goes back with the controls when a view does not load)
    for (const radio of this.radios("setup")) {
      const offered = shown.offered.includes(radio.value);
      const wrapper = radio.closest(".opt");
      radio.hidden = !offered;
      radio.disabled = !offered;
      if (wrapper) wrapper.hidden = !offered;
      radio.checked = radio.value === shown.setup;
      const flag = wrapper?.querySelector(".best-flag");
      if (flag) flag.hidden = !(offered && radio.value === shown.best && shown.stab === ""); // (the setup that is best is the best with no requirement: it says nothing while a requirement is set)
    }
    // an arrow key moves the focus with the choice; when the choice goes back the focus goes back with it, not left on a button
    // that is no longer the one that is on
    const held = this.doc.activeElement;
    if (held && typeof held.matches === "function" && held.matches('input[type="radio"]') && !held.checked) {
      this.radios(held.name).find((radio) => radio.checked && !radio.disabled)?.focus();
    }
  }

  paint(view) {
    const s = view.scenario;
    const state = view.state;
    this.displayed = { race: s.race, role: s.role, tier: s.tier, ev: state.ev, buffs: state.buffs, weights: state.weights, priorities: state.priorities, reinc: state.reinc, reinc55: state.reinc55, stab: state.stab, setup: s.setup, best: view.best, offered: view.offered };
    this.setControls(this.displayed);
    this.shown = view;
    this.paintStats(null);
    this.root.classList.remove("solved"); // (the kit of the shard is drawn: an answer of the optimizer is drawn again when it is there)
    this.solvedNow = null;

    setField(this.root, "v-race", this.raceName(s.race));
    setField(this.root, "v-role", this.roleLabel(s.role));
    setField(this.root, "v-tier", tierLabel(s.tier));
    setField(this.root, "v-setup", this.setupLabel(s.setup));
    const hint = this.q("#role-hint");
    if (hint) hint.textContent = this.config.roles.find((r) => r.code === s.role)?.hint ?? "";
    this.paintRoleRule(s.role);
    setField(this.root, "assume-haste", s.hasteAssumed + "%");
    setField(this.root, "s-race", this.raceName(s.race));
    setField(this.root, "s-role", this.roleLabel(s.role));
    setField(this.root, "s-tier", tierLabel(s.tier));
    this.paintAssumptions(this.displayed);

    this.paintKit(s, this.isBaked(view));
    this.exaltWorking = true; // (a view no shard answers is worked out: the chunk of the weights, which `settle` hands it to, says when nothing works it out any more)
    this.setExaltView(s, view.exact === true && s.setup === view.best, view.exact !== true);
    this.paintTotals(s);
    this.paintWeapons(view);
    if (this.glance !== null) this.glance.paint(view);
    else {
      this.q("#glance")?.setAttribute("data-stale", ""); // (the code of the block has not come: the words of the page are for the view it was made for, and the module draws the view when it does)
      this.q(".verdict-mirror")?.setAttribute("data-stale", ""); // (and so is the copy of the sentence)
      this.wakeGlance();
    }
    for (const watcher of [...this.viewWatchers]) {
      try {
        watcher();
      } catch {
        // a bug in the Upgrade section is the section's, not the view's
      }
    }
    this.paintCommon(view.shard, s.race, s.tier);
    this.standIn = view.exact !== true; // (the kit drawn is the shard's: for a choice that no shard answers it stands in for the optimizer's, which is not drawn yet)
    this.syncCounted();
    this.weights?.ratesChanged(view.exact === true);
  }

  // ---- the section Get these first --------------------------------------------------------------------------------------------

  /** The section draws itself when it is opened (and whenever the page draws a view). */
  bindCommon() {
    const box = this.q("#common");
    if (!box) return;
    box.addEventListener("toggle", () => box.open && this.showCommon(box));
    if (box.open) this.showCommon(box); // (opened before this code ran: no toggle will come for it)
  }

  /**
   * The section was opened. A view is loading: that view draws it. It holds what it says already: nothing to do. The page shows a view: the section is drawn from its shard. The page still shows the baked answer, which has
   * no shard behind it: the shard of that view is loaded now (the body says "Loading…" meanwhile), and the section is drawn from it, unless a change of view has come first. A shard that does not load is
   * not said: the section is closed again, empty (unless a change of view has come first: the section is then that view's).
   */
  showCommon(box) {
    if (this.applying !== 0 || this.common !== null) return; // (a view is loading, or the section holds what it says already: opened again, it is as it was)
    if (this.shown !== null) {
      this.paintCommon(this.shown.shard, this.shown.scenario.race, this.shown.scenario.tier);
      return;
    }
    const d = this.config.defaults;
    const current = () => this.shown === null && this.applying === 0;
    this.q("#common-body")?.replaceChildren(this.makeCommon("p", COMMON_LOADING, "note"));
    this.track(
      this.loadShard(d.ev, withoutHaste(d.buffs) === "own" ? "own" : "group").then(
        (shard) => (current() ? this.paintCommon(shard, d.race, d.tier) : undefined),
        (error) => {
          if (error instanceof DataUpdated) this.dataUpdated(); // (the site was released again: the one line of every page that meets that)
          if (!current()) return;
          this.clearCommon();
          box.open = false;
        },
      ),
    );
  }

  /** An element of the section: its tag, its text (as text) and its class. */
  makeCommon(tag, text, className) {
    const node = this.doc.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  /** The section holds nothing and says only what the page is made with. (A section that is hidden stays hidden, and one that is open stays open: both are not for this to undo.) */
  clearCommon() {
    this.common = null;
    this.q("#common-body")?.replaceChildren();
    const summary = this.q("#common > summary");
    if (summary) summary.textContent = COMMON_SUMMARY;
  }

  /**
   * Draw the section from a shard, for a race and a tier: not again for the same three (a change of role or weapons draws the same words), and never throwing (it is not the view's business). Hidden when
   * nothing is in common or the trio has fewer than two roles; the summary then says how many items each group has.
   */
  paintCommon(shard, race, tier) {
    const box = this.q("#common");
    const body = this.q("#common-body");
    const had = this.common;
    if (!box || !body || (had !== null && had.shard === shard && had.race === race && had.tier === tier)) return;
    this.clearCommon();
    try {
      const found = commonItems(shard, race, tier);
      const groups = [
        ["every", "Every build", found.every],
        ["most", "Most builds", found.most],
      ].filter(([, , list]) => list.length > 0);
      this.common = { shard, race, tier };
      box.hidden = groups.length === 0;
      if (groups.length === 0) return;
      const [n, m] = [found.every.length, found.most.length];
      const count = (k, noun) => k + " " + (noun ? (k === 1 ? "item " : "items ") : "");
      box.querySelector("summary").textContent = COMMON_SUMMARY + ": " + [n ? count(n, true) + "every build wears" : "", m ? count(m, n === 0) + "most builds wear" : ""].filter(Boolean).join(", ");
      const make = (tag, text, className) => this.makeCommon(tag, text, className);
      const parts = [make("p", COMMON_NOTE, "note")];
      for (const [code, heading, list] of groups) {
        const ul = make("ul", undefined, "plain");
        ul.setAttribute("data-group", code);
        ul.append(...list.map((entry) => this.commonRow(entry, tier, make)));
        parts.push(make("h3", heading), ul);
      }
      body.replaceChildren(...parts);
    } catch {
      this.clearCommon(); // (what could not be drawn is left out, with no word of it)
    }
  }

  /** A row of the section: the item's name (a link where the kit rows link it), 2x when the roles that wear it wear two, what it needs and which roles lack it, then its slot and how it is had, in the words of the kit rows. */
  commonRow({ item, place, elsewhere, copies, missing }, tier, make) {
    const li = make("li");
    markItem(li, item.key);
    li.setAttribute("data-where", this.slotLabel(place));
    const href = this.itemHref(item.key);
    const name = make(href === null ? "span" : "a", item.name, href === null ? "common-name" : undefined);
    if (href !== null) name.setAttribute("href", href);
    li.append(name);
    const lack = missing.map((code) => this.roleLabel(code).replace(/ \(.*/, "")); // (the label without its gloss: "Caster (healing or nuking)" is "Caster" here)
    const reach = item.rule === "never" ? "" : reachText(item.arrival, tier);
    for (const [text, className] of [
      [copies > 1 ? copies + "x" : "", "common-n"],
      [deityText(item.deity), "deity"],
      [lack.length > 0 ? "not " + (lack.length > 1 ? lack.slice(0, -1).join(", ") + " or " : "") + lack.at(-1) : "", "common-miss"],
    ]) {
      if (text !== "") li.append(" ", make("span", text, className));
    }
    // the place most of the builds use, and where the others put it (an item that most builds wear on the wrist and one build wears on the arms is not an arms item)
    const others = elsewhere.map(([other, roles]) => this.slotLabel(other) + " in " + roles.map((code) => this.roleLabel(code).replace(/ \(.*/, "")).join(" and "));
    li.append(make("span", "Slot: " + this.slotLabel(place) + (others.length > 0 ? " (" + others.join("; ") + ")" : "") + (item.rule === "never" ? ". " + NO_UPGRADE_ARRIVAL : ". Arrives at: " + arrivalText(item.arrival) + (reach === "" ? "" : ", " + reach)) + ". Source: " + item.source, "common-how"));
    return li;
  }

  /**
   * The two answers about haste, in words, beside the haste figure of the totals and beside the box "I have a haste spell": for the buffs of the view, the trio's best haste spell (the box carries
   * them in `data-spells`, by buff choice) and what it leaves of the cap for worn haste. A choice with no haste spell has the plain note of the row and no note beside the box. The words are
   * those of `haste_notes` in view.py, which writes them into the baked page; a test holds the two to each other.
   */
  paintHasteNotes(shown) {
    const box = this.haste;
    const note = this.q("#haste-spell-note");
    if (!box || !note) return;
    this.hasteSpells ??= JSON.parse(box.dataset.spells ?? "{}");
    const base = withoutHaste(shown.buffs); // (the buffs of the view carry the haste of the spells when the box is ticked)
    const spell = this.hasteSpells[base];
    const pending = !this.root.classList.contains("solved"); // (the kit drawn is the solved one only once `drawSolved` has drawn it: until then, and when the solve fails, it is the shard's, without the spell)
    const [row, text] = spell === undefined ? [HASTE_NOTE, ""] : hasteNotes(spell[0], spell[1], Number(box.dataset.free), Number(box.dataset.bonus), base !== shown.buffs, pending);
    setField(this.root, "haste-note", row);
    note.textContent = text;
    note.hidden = text === "";
  }

  /**
   * What the answer of the optimizer says of the stats of a player who has reincarnated, in one line under the kit: the cap, and each stat that is past it with what it counts as ("Attribute cap 540. Past it: STR 560 counts as 548."), or that none is.
   * The line is made here, the first time (the page has none for a player who has not reincarnated), and is out of sight for a view with no such answer.
   */
  paintStats(stats) {
    let line = this.statsLine;
    if (stats === null || stats === undefined) {
      if (line) line.hidden = true;
      return;
    }
    const past = STAT_NAMES.flatMap((name, at) => (stats.totals[at] > stats.cap ? [`${name} ${fmtInt(stats.totals[at])} counts as ${fmtInt(stats.counted[at])}`] : []));
    if (!line) {
      line = this.doc.createElement("p");
      line.id = "reinc-stats";
      line.className = "hint";
      this.q("#kit")?.after(line);
      this.statsLine = line;
    }
    line.hidden = false;
    line.textContent = `Attribute cap ${stats.cap}. ` + (past.length === 0 ? "No attribute is past it." : `Past it: ${past.join(", ")}.`);
  }

  /** The cap that the count of reincarnations makes, said after the line under the select ("Attribute cap 540."), and out of sight for none: the line then says the rule alone, as the page was made. */
  paintReinc(shown) {
    const note = field(this.root, "reinc-cap");
    if (!note || !this.reinc) return;
    const none = shown.reinc === 0 && shown.reinc55 === 0;
    note.hidden = none;
    note.textContent = none ? "" : "Attribute cap " + this.statCap(shown.reinc, shown.reinc55) + ".";
  }

  /**
   * The lines that say what is assumed: the buffs, the weapons and the weights, in the Assumptions panel, in its folded line and in the line of a phone's switches (the last two say the same
   * words). The folded line says in its first word when an assumption is not the page's own (the buffs, a setup that is not the role's best, sliders that are not at x1), and the panel is marked.
   */
  paintAssumptions(shown) {
    const phrase = (list, code) => list.find((entry) => entry.code === code)?.phrase ?? code;
    const weights = this.weightsText(shown.weights);
    setField(this.root, "assume-buffs", this.buffsPhrase(shown.buffs));
    setField(this.root, "assume-setup", phrase(this.config.setups, shown.setup));
    const stance = this.radios("role").find((r) => r.value === shown.role)?.dataset.stance ?? ""; // the stance the build plays (the Berserker's), said in the Assumptions beside the weapons
    setField(this.root, "assume-stance", stance === "" ? "" : ", " + stance);
    const bow = shown.setup === "ranged"; // (the stance's factor is the swing of the hands: a bow has its own sentence)
    for (const note of this.root.querySelectorAll("#stance-note")) note.hidden = stance === "" || bow;
    for (const note of this.root.querySelectorAll("#stance-note-bow")) note.hidden = stance === "" || !bow;
    setField(this.root, "assume-weights", weights);
    this.paintHasteNotes(shown);
    const line = [phrase(this.config.setups, shown.setup), ...(stance === "" ? [] : [stance]), this.buffsPhrase(shown.buffs)];
    if (shown.weights !== this.own) line.push(weights);
    if (shown.priorities !== this.ownP) line.push(YOUR_PRIORITIES);
    if (shown.reinc !== 0 || shown.reinc55 !== 0) line.push(this.reincText(shown.reinc, shown.reinc55));
    if (shown.stab !== "") line.push("backstab: " + this.stabText(shown.stab));
    for (const node of this.root.querySelectorAll('[data-f="s-assumes"]')) node.textContent = line.join(", ");
    this.paintReinc(shown);
    const changed = shown.buffs !== this.config.defaults.buffs || shown.weights !== this.own || shown.priorities !== this.ownP || shown.reinc !== 0 || shown.reinc55 !== 0 || shown.stab !== "" || (shown.best !== undefined && shown.setup !== shown.best);
    setField(this.root, "a-lead", changed ? ASSUMPTIONS_CHANGED : ASSUMPTIONS);
    this.q("#assumes")?.toggleAttribute("data-changed", changed);
  }

  /**
   * The answer of the optimizer, in the rows of Wear this in place of the shard's kit (`items`: the shard's own shape, a kit of 22 places at the tier of the view), and said once. What the shard
   * says of its kit and the page cannot work out for this one (the totals and the weapon setups) is out of sight; the haste the weapons were scored at is the answer's. The answer is for the view
   * the page shows (the chunk keeps one that is for another from getting here), and not while another view is loading: then the page still shows the view the answer is for, but a visitor who
   * has just chosen another would see the kit of the one they left under their choice. It says whether it drew; the chunk keeps an answer that was not drawn until the page has a view.
   */
  drawSolved({ items, tier, hasteAssumed, value, kind, stats = null, totals = null }) {
    if (this.applying !== 0) return false;
    this.paintKit({ kit: items, tier }, false);
    this.paintStats(stats);
    this.setExaltView({ kit: items, tier }, false);
    setField(this.root, "assume-haste", hasteAssumed + "%");
    this.root.classList.add("solved");
    this.paintHasteNotes(this.displayed); // (the kit with the spell is drawn: the notes may say so)
    if (this.shown) {
      this.updateReport(this.shown, true);
      this.say(this.shown, kind, { value });
    }
    this.standIn = false;
    this.weights?.ratesChanged(true);
    this.solvedNow = { items, tier, value, totals };
    this.presets?.solved(this.solvedNow); // (what the kit gives up and gains against the balanced kit, if the values are a preset's)
    return true;
  }

  /** The address of the page of an item, or null: only where the page says its items have pages, and only for a key that is an item key. */
  itemHref(key) {
    return this.linkItems && typeof key === "string" && ITEM_KEY.test(key) ? ITEM_BASE + key + "/" : null;
  }

  /**
   * The picture beside a place for the item in it, the rule of `art.row_icon` (the generator's, held to this by the tests); `item.icon` is the item's character in the file (its own picture, else the pouch if
   * it fits a held place, else the picture of its page heading): in a worn place the item's own picture, else the place's, whatever other places the item fits, but never a picture of the held things, which
   * stay on a held row (the place's picture instead), and a picture of armor stays in the place of its own part (a chest picture is never on the legs row); in the main hand, the off hand and the range the
   * item's character, else the pouch the file gives the place, so that no filled row of them is without a picture and no sword or bow stands in; in an any row (the file has no picture for it: it takes
   * whatever fits) the item's character and nothing else, so a robe has its heading's picture, an item that fits a held place the pouch, and an item the file does not know none. An empty worn place has the
   * picture of its place, an empty held place none. With no shard loaded yet, nothing is said (undefined) and the row keeps the page's.
   */
  rowIcon(item, index) {
    if (this.places === null) return undefined;
    const place = this.places[index] ?? null;
    const own = item !== null && typeof item.icon === "string" ? item.icon : null;
    if (index >= HELD_FROM) return item === null ? null : (own ?? place);
    if (place === null) return own;
    if (own === null || HELD_PICTURE.test(own)) return place;
    const part = armorPart(own);
    return part !== null && part !== armorPart(place) ? place : own;
  }

  /** The pictures a file names beside its items (shard.js `parseIcons`), for the code of the Upgrade and Weights sections, which may not import it (a chunk may not import what the page script does). */
  readIcons(document, count) {
    return parseIcons(document, count);
  }

  paintKit(scenario, baked = false) {
    this.drawn = { kit: scenario.kit, tier: scenario.tier };
    this.rows.forEach((row, index) => {
      const item = scenario.kit[index] ?? null;
      setIcon(row, this.rowIcon(item, index));
      if (!item) {
        setName(row, EMPTY_NAME, null);
        setField(row, "deity", "");
        for (const name of ["tier", "arrival", "source"]) setField(row, name, DASH);
        setField(row, "reach", "");
        markRow(row, "");
      } else {
        setName(row, item.name, this.itemHref(item.key));
        setField(row, "deity", deityText(item.deity));
        const fixed = item.rule === "never"; // (an item that cannot be upgraded has no tier to show, no arrival tier and nothing to reach: it stays at +0 in a kit of any tier)
        setField(row, "tier", fixed ? DASH : tierLabel(scenario.tier));
        setField(row, "arrival", fixed ? NO_UPGRADE_ARRIVAL : arrivalRow(item.arrival, scenario.tier));
        setField(row, "reach", fixed ? "" : reachText(item.arrival, scenario.tier));
        setField(row, "source", item.source);
        markRow(row, item.key);
      }
      const deity = field(row, "deity");
      if (deity) deity.hidden = !(item && item.deity.length > 0);
    });
    this.paintDetails(scenario, baked);
    this.paintNegatives(scenario.kit, scenario.tier);
    this.paintBackstab(scenario.kit);
  }

  /**
   * The line under the kit about the items whose negative stats grow with their tier (the page has `data-negatives`, the keys of those of the item table, only where its world has any; `data-negatives-baked`, `place:key`
   * for each place of the baked kit that holds one): one sentence for each such item the kit wears, at the tier of the kit, saying it costs more the higher it goes. An item that cannot be upgraded is left out (nothing of
   * it grows). The baked kit (`kit` is null) is the page's own; any other is the rows of a shard or of the optimizer, by the keys of their items. No such item, no line. Plain text, as the lines beside it.
   */
  paintNegatives(kit, tier) {
    const list = this.root.dataset.negatives;
    if (list === undefined) return;
    const marked = new Set(list.split(" ").filter(Boolean));
    const found = []; // ([name, key] of each, in the order of the kit)
    if (kit === null) {
      for (const pair of (this.root.dataset.negativesBaked ?? "").split(" ").filter(Boolean)) {
        const at = pair.indexOf(":");
        const index = Number(pair.slice(0, at));
        found.push([field(this.rows[index], "name")?.textContent ?? "", pair.slice(at + 1)]);
      }
    } else {
      for (const item of kit) {
        if (item && marked.has(item.key) && item.rule !== "never") found.push([item.name, item.key]);
      }
    }
    let line = this.doc.getElementById("negatives");
    if (found.length === 0) {
      if (line) line.hidden = true;
      return;
    }
    if (!line) {
      line = this.doc.createElement("p");
      line.id = "negatives";
      line.className = "hint";
      this.q("#kit")?.after(line);
    }
    const words = found.map(([name]) => negativesKitWords(name, tier)).join(" ");
    if (line.textContent !== words) line.textContent = words;
    markItem(line, ...found.map(([, key]) => key));
    line.hidden = false;
  }

  /**
   * The line under the kit that points to the Upgrade section, which works out the next pieces from the gear the visitor owns and is at the end of the page (the page had no word of it above that). The name of the
   * section is a link to its heading. Made once, at the start, for a page that has the heading; plain text and no live region, as the lines beside it are.
   */
  drawUpgradePointer() {
    const kit = this.q("#kit");
    if (!kit || !this.q("#upgrade-h") || this.doc.getElementById("upgrade-pointer")) return; // (the line is made here, so a page does not have it to be looked up)
    const line = this.doc.createElement("p");
    line.id = "upgrade-pointer";
    line.className = "hint";
    const link = this.doc.createElement("a");
    link.setAttribute("href", "#upgrade-h");
    link.textContent = "Upgrade";
    line.append(UPGRADE_LEAD, link, UPGRADE_TAIL);
    kit.after(line);
  }

  /**
   * The line under the kit about the backstab, for a trio with a Rogue (the page has `data-piercing`, the places of the baked kit that hold a piercing weapon, and no other page has it): whether the kit holds a
   * piercing weapon (skill "Piercing" or "1H Piercing", not "2H Piercing") in the main hand, the off hand or an Any place, and naming each. It is made from the kit the rows show: the baked kit (`kit` is null: the
   * page's own places, and the names in its rows), a kit of a shard (`pierce` of its items, from the shard's `piercing`) or one the optimizer worked out (`pierce` of the items, from the item table). A kit whose items
   * in those places have no mark (a file that does not say, an item the table does not know) gets no line: the page does not say what it does not know. Plain text, as the line about the reincarnations under the table.
   */
  paintBackstab(kit) {
    const marked = this.root.dataset.piercing;
    if (marked === undefined) return;
    let found = [];
    const keys = []; // (the keys of the weapons the line names, for the spoiler filter: the line is hidden, whole, while one of them is a new item that is not shown)
    if (kit === null) {
      const held = new Set(marked.split(" ").filter(Boolean).map(Number));
      found = BACKSTAB_PLACES.filter(([index]) => held.has(index)).map(([index, place]) => [field(this.rows[index], "name")?.textContent ?? "", place]);
      for (const [index] of BACKSTAB_PLACES) {
        if (held.has(index)) keys.push(...(this.rows[index].getAttribute("data-new-row") ?? "").split(" ")); // (the mark is the row's: the build writes it on the row, not on the name)
      }
    } else {
      for (const [index, place] of BACKSTAB_PLACES) {
        const item = kit[index] ?? null;
        if (item === null) continue;
        if (typeof item.pierce !== "boolean") {
          found = null;
          break;
        }
        if (item.pierce) {
          found.push([item.name, place]);
          keys.push(item.key);
        }
      }
    }
    let line = this.doc.getElementById("backstab"); // (made here, for a trio with a Rogue)
    if (found === null) {
      if (line) line.hidden = true;
      return;
    }
    if (!line) {
      line = this.doc.createElement("p");
      line.id = "backstab";
      line.className = "hint";
      this.q("#kit")?.after(line);
    }
    const words = backstabWords(found);
    if (line.textContent !== words) line.textContent = words;
    markItem(line, ...keys);
    line.hidden = false;
  }

  paintTotals(scenario) {
    const t = scenario.totals;
    const text = {
      "t-ac": fmtInt(t.ac),
      "t-hp": fmtInt(t.hp),
      "t-mana": fmtInt(t.mana),
      "t-end": fmtInt(t.end),
      "t-haste": t.haste + "%",
      "t-atk": fmtInt(t.atk),
      "t-mr": fmtInt(t.mr),
      "t-fr": fmtInt(t.fr),
      "t-cr": fmtInt(t.cr),
      "t-dr": fmtInt(t.dr),
      "t-pr": fmtInt(t.pr),
      "t-hpreg": fmtInt(t.hpreg),
      "t-manareg": fmtInt(t.manareg),
      "t-endreg": fmtInt(t.endreg),
    };
    for (const [name, value] of Object.entries(text)) setField(this.root, name, value);
    // the armor class over its softcap says what that does in words (the softcap is the number the row's cap cell starts with); no other total has words: haste and the resists are counted up to their caps, and the regeneration past its gear cap is all counted
    this.paintOverCap("ac", overSoftcapText(t.ac, this.capOf("ac")));
    const value = this.q("#kit-value");
    if (value) value.textContent = fmtInt(displayInt(scenario.value));
    const gain = this.q("#kit-gain");
    if (gain) gain.textContent = fmtSigned(displayInt(scenario.gain));
    this.glance?.caps();
  }

  /** The cap of a row of the totals: the number its cap cell starts with ("439 softcap, reduced rate past it", "77%", "1,000"), or NaN for a row with no cap ("no cap"). */
  capOf(name) {
    const cell = field(this.root, `t-${name}`)?.closest("tr")?.cells[2];
    const found = cell ? /^[\d,]+/.exec(cell.textContent.trim()) : null;
    return found === null || found === undefined ? Number.NaN : Number(found[0].replace(/,/g, ""));
  }

  /** The words of a total that is over its cap, after its value in the cell (made when there are some and taken away, with the space before them, when there are none). */
  paintOverCap(name, words) {
    const value = field(this.root, `t-${name}`);
    if (!value) return;
    let note = field(this.root, `over-${name}`);
    if (words === "") {
      if (!note) return;
      const gap = note.previousSibling;
      note.remove();
      if (gap && gap.nodeType === 3 && gap.textContent === " ") gap.remove();
      return;
    }
    if (!note) {
      note = this.doc.createElement("span");
      note.className = "over-cap";
      note.setAttribute("data-f", `over-${name}`);
      value.after(" ", note);
    }
    if (note.textContent !== words) note.textContent = words;
  }

  /**
   * The line by the build choice for a build that scores no weapon damage and no haste (the Caster, the Caster tank and the Shield caster: the build marks their radios `data-nomelee` from the rules): it says so and
   * points to Melee damage, which does score them, when the trio is offered it (it has a radio) and it is not marked itself. The page is made with the line (the second paragraph of hints) when it opens on such a build, so
   * that nothing moves; the code makes it for a build the visitor chooses, says it with the label the radio carries, and takes it out of sight when the build shown is not one it is for. Plain text; it is not a live
   * region, as the line of the role's hint beside it is not: the change of the switch is said through #announce.
   */
  paintRoleNote(role) {
    const radios = this.radios("role");
    const shown = radios.find((radio) => radio.value === role);
    const target = radios.find((radio) => radio.value === WEAPON_BUILD);
    const on = shown !== undefined && target !== undefined && shown.hasAttribute("data-nomelee") && !target.hasAttribute("data-nomelee");
    let note = this.doc.getElementById("role-note"); // (made by the page for a build that opens on one that scores no weapon, and by this code for another: not every page has it)
    if (!on) {
      if (note) note.hidden = true;
      return;
    }
    if (!note) {
      const hint = this.q("#role-hint")?.parentElement;
      if (!hint) return;
      note = this.doc.createElement("p");
      note.id = "role-note";
      note.className = "hint";
      hint.after(note);
    }
    const words = NO_MELEE_LEAD + (target.dataset.label ?? target.value) + ".";
    if (note.textContent !== words) note.textContent = words;
    note.hidden = false;
  }

  /**
   * The rule behind the weights of the role, cited beside the templates in the four notes that cite them (the line under the role, the line under the best race, the
   * line under the runner-ups and the line of "How roles weigh stats" in Why this kit). The Ranged role's weights are the Melee template with the factors of a rule of their own (the radio of the role names it: `data-rule` and
   * `data-rule-title`), so for that role the notes name that rule too, with the seal that the templates have (both are judgments, a test of the generator holds the two seals
   * equal), and for every other role they name the templates alone. Made here, not written in the page, so that a page pays for it only in the one radio.
   */
  paintRoleRule(role) {
    const radio = this.radios("role").find((r) => r.value === role);
    const id = radio?.dataset.rule ?? null;
    const boxes = [this.q("#role-hint")?.parentElement, this.q("#best-race-rules"), this.q("#runnerups-rules"), this.q("#why .kit-line")];
    for (const box of boxes) {
      if (!box) continue;
      for (const old of box.querySelectorAll(".role-rule")) old.remove();
      const base = box.querySelector('a[href$="roles.templates"]'); // (the link of the templates: the address of a rule ends in its id)
      if (id === null || !base) continue;
      const added = this.doc.createElement("span");
      added.className = "role-rule";
      const link = base.cloneNode(true);
      link.setAttribute("href", `/rules/#${id}`);
      link.textContent = radio.dataset.ruleTitle ?? id;
      added.append(" and ", link);
      const seal = base.nextElementSibling;
      if (seal && seal.classList.contains("seal")) added.append(" ", seal.cloneNode(true));
      const after = seal && seal.classList.contains("seal") ? seal : base;
      after.after(added);
    }
  }

  /**
   * The range line and the note of the bow setup. They are not in the markup of a page whose first answer is not the bow's (the markup pays for the controls of the setup and for nothing else, and a trio
   * page has little room), so they are made the first time the bow setup is shown, with the same words as the generator's (view.py BOW_NOTE), and are out of sight in any other setup.
   */
  paintBow(show, name, key, tier) {
    let row = this.q(".bow-line");
    let note = this.q(".bow-note");
    const list = this.q("#weapons dl.pairs");
    if (show && !row && list !== null) {
      const term = this.doc.createElement("dt");
      term.textContent = "Range";
      const value = this.doc.createElement("dd");
      value.setAttribute("data-f", "w-range");
      row = this.doc.createElement("div");
      row.className = "bow-line";
      row.append(term, value);
      list.append(row);
    }
    if (show && !note) {
      const after = this.q("#weapons p.hint");
      if (after !== null) {
        const link = this.doc.createElement("a");
        link.setAttribute("href", "/rules/#weapons.ranged_factor");
        link.textContent = "How a bow is scored";
        note = this.doc.createElement("p");
        note.className = "hint bow-note";
        const seal = after.querySelector("a")?.nextElementSibling; // (the seal of the line above, "How weapons are scored": a test of the generator holds it equal to the bow rule's, and to the weaker of the arrow's and the quiver's)
        const stamp = () => (seal && seal.classList.contains("seal") ? [" ", seal.cloneNode(true)] : []);
        const section = this.q("#weapons");
        const [arrow, quiver] = [section?.dataset.arrow, section?.dataset.quiver].map((text) => (text ? text.split("|") : null)); // ("name|number": the build writes them where the results count the arrow and the quiver)
        if (arrow && quiver) {
          const rule = (id, text) => {
            const anchor = link.cloneNode(false); // (a link like the one of the bow's rule, with its own address and words)
            anchor.setAttribute("href", `/rules/#${id}`);
            anchor.textContent = text;
            return anchor;
          };
          note.append(BOW_NOTE_SHOT + " " + BOW_COUNTS + " ", rule("archery.arrow", arrowWords(arrow, tier)), arrow[1].includes(" ") ? BOW_ARROW_ENOUGH + " " : ", ", rule("archery.quiver", `${quiver[0]}, cuts the bow's delay by ${quiver[1]}%`), ...stamp(), " " + BOW_TIP + " ", link);
        } else note.append(BOW_NOTE + " ", link);
        note.append(...stamp());
        after.after(note);
      }
    }
    if (row) {
      row.hidden = !show;
      if (show) {
        row.lastElementChild.textContent = name; // (the value of the line: the line is made here or baked with the value last)
        markItem(row.lastElementChild, key);
      }
    }
    if (note) note.hidden = !show;
    const [arrowLink, arrowData] = [note?.querySelector('a[href*="archery.arrow"]'), this.q("#weapons")?.dataset.arrow];
    if (show && arrowLink && arrowData) arrowLink.textContent = arrowWords(arrowData.split("|"), tier); // (the arrow of the tier of the view: the markup and the first note are for the tier they were made at)
  }

  paintWeapons(view) {
    const s = view.scenario;
    const [main, off, range] = [s.kit[20], s.kit[21], s.kit[17]];
    setField(this.root, "w-setup", this.setupLabel(s.setup));
    setField(this.root, "w-haste", s.hasteAssumed + "%");
    setField(this.root, "w-main", main ? main.name : "Empty");
    markItem(field(this.root, "w-main"), main?.key);
    setField(this.root, "w-off", off ? off.name : "Empty");
    markItem(field(this.root, "w-off"), off?.key);
    this.paintBow(s.setup === "ranged", range ? range.name : "Empty", range?.key, s.tier);
    const list = this.q("#w-others");
    if (!list) return;
    list.replaceChildren();
    for (const setup of view.offered) {
      if (setup === s.setup) continue;
      const other = view.shard.scenario(s.race, s.role, s.tier, setup);
      if (!other) continue;
      const [m, o, r] = [other.kit[20], other.kit[21], other.kit[17]];
      const hands = (m ? m.name : "nothing") + (o ? " + " + o.name : "");
      const pair = setup === "ranged" ? (r ? r.name : "nothing") + " with " + hands : hands; // (the bow, and the hands as for the others)
      const li = this.doc.createElement("li");
      li.textContent = this.setupLabel(setup) + ": " + pair + " (" + fmtSigned(displayInt(other.value - s.value)) + ")";
      markItem(li, m?.key, o?.key, ...(setup === "ranged" ? [r?.key] : []));
      list.append(li);
    }
    const box = this.q("#other-setups");
    if (box) box.hidden = list.children.length === 0;
  }

  // ---- the glance block: the verdict on the weapons, the caps and "Compare the setups" ---------------------------------------------------

  /** Whether the build scores no weapon damage or haste (its radio is marked `data-nomelee`: the build writes it from the rules). */
  noMelee(role) {
    return this.radios("role").find((radio) => radio.value === role)?.hasAttribute("data-nomelee") ?? false;
  }

  /** Choose a weapon setup with the page's own control: the radio is chosen and its change is handled where every change of a switch is (the address, the table, the announcement). */
  chooseSetup(setup) {
    const radio = this.radios("setup").find((one) => one.value === setup);
    if (!radio || radio.disabled) return;
    radio.checked = true;
    radio.dispatchEvent(new Event("change", { bubbles: true }));
  }

  /**
   * The buttons of the block that the page is made with work with no more code than this: a setup button chooses the setup, and the line of the strip on a phone opens and closes it. The comparison's button asks for the
   * code of the block (and for the comparison's) and opens it there.
   */
  bindGlance() {
    const block = this.q("#glance");
    if (!block) return;
    // on a phone the block is under the table, far from the choice of the weapons: the sentence of the verdict is copied, from the page's own markup, to where they are chosen (the Weapons assumption of the Change panel; the
    // stylesheet shows it on a phone only, where the block is under the table). It is no markup of the page and no request: the code of the block says its words again with the verdict's, for every view.
    const sentence = this.q('#verdict [data-f="verdict"]');
    const legend = this.q("#assume-weapons legend");
    if (sentence && legend) {
      const copy = this.doc.createElement("p");
      copy.className = "hint verdict-mirror";
      copy.textContent = sentence.textContent;
      legend.after(copy);
    }
    block.addEventListener("click", (event) => {
      const target = event.target instanceof this.win.Element ? event.target.closest("button") : null;
      if (target === null || !block.contains(target)) return;
      if (target.classList.contains("setup-switch")) this.chooseSetup(target.getAttribute("data-setup"));
      else if (target.id === "caps-toggle") {
        const box = this.q("#caps");
        const now = !box.hasAttribute("data-open");
        box.toggleAttribute("data-open", now);
        target.setAttribute("aria-expanded", String(now));
      } else if (target.id === "compare-toggle") {
        this.track(
          this.wakeGlance().then(() => {
            if (this.glance !== null) this.glance.toggleCompare();
            else this.announce(NOT_LOADED_COMPARE); // (the code of the block could not be had: the button says so, where it would have opened)
          }),
        );
      }
    });
  }

  /**
   * Load the code of the block (once), when the block has to say something else than the page was made with: the module draws the verdict of the view shown and the strip (a view that is not drawn yet is drawn when it is).
   * Gives the request; a block whose code cannot be had stays as the page was made, and says that it is not for the view shown (`data-failed`: the stale words are taken out of sight, with the room they kept).
   */
  wakeGlance() {
    if (this.glance !== null) return Promise.resolve();
    if (this.wakingGlance !== null) return this.wakingGlance;
    if (!this.q("#glance")) return Promise.resolve();
    this.wakingGlance = this.loadGlance()
      .then((module) => {
        this.glance = module.initGlance(this, { fmtInt, displayInt, fmtSigned, tierLabel, loadCompare: this.loadCompare });
        this.glance.paint(this.shown); // (null while the baked answer is shown: the page has its words)
        this.glance.caps();
      })
      .catch(() => {
        this.wakingGlance = null; // (the block stays as the page was made, for the view the page was made for)
        const block = this.q("#glance");
        if (block !== null && block.hasAttribute("data-stale")) {
          block.setAttribute("data-failed", "");
          this.q(".verdict-mirror")?.setAttribute("data-failed", "");
        }
      });
    this.track(this.wakingGlance);
    return this.wakingGlance;
  }

  // ---- runner-ups and the robust core: fetched when opened ----------------------------------------------------------------------

  renderExtras(force) {
    for (const name of EXTRAS) {
      const details = this.q("#" + name);
      if (!details) continue;
      if (force || details.open) this.track(this.fillExtra(name));
      else this.dirty[name] = true;
    }
  }

  /** What an expander shows, by the nodes that hold it. */
  extraNodes(name) {
    const ids = name === "runnerups" ? ["runnerups-table", "runnerups-na"] : ["robust-summary", "robust-list", "robust-na"];
    return ids.map((id) => this.q("#" + id)).filter(Boolean);
  }

  /** The runner-ups and the robust core describe the view they were made for. While the file for another view comes, what they show is
   * not that view's, so it is taken off the page and a note says that it is coming (the expander is marked busy meanwhile). */
  markLoading(name) {
    const details = this.q("#" + name);
    const note = this.q("#" + name + "-loading");
    if (!details || !note) return;
    for (const node of this.extraNodes(name)) node.hidden = true;
    note.hidden = false;
    details.setAttribute("aria-busy", "true");
  }

  doneLoading(name) {
    const note = this.q("#" + name + "-loading");
    if (note) note.hidden = true;
    this.q("#" + name)?.removeAttribute("aria-busy");
  }

  async fillExtra(name) {
    const view = this.shown;
    const mine = (this.fillToken.get(name) ?? 0) + 1;
    this.fillToken.set(name, mine);
    this.dirty[name] = false;
    this.markLoading(name);
    // the view moved on before the file came: what this fill marked is cleared unless a later fill is the one that waits now (it clears it when it is done)
    const moved = () => {
      if (this.fillToken.get(name) === mine) this.doneLoading(name);
    };
    try {
      if (name === "runnerups") {
        // runner-ups exist for the default assumptions only: the buffs the page started with and the role's best setup
        const s = view.scenario;
        const d = this.config.defaults;
        const standard = view.exact && view.state.ev === d.ev && view.state.buffs === d.buffs && s.setup === view.best;
        const data = standard ? await this.loadRunnerups(s.role) : null;
        if (view !== this.shown) return moved();
        const found = data ? data.view(s.tier, s.race) : null;
        this.doneLoading(name);
        this.paintRunnerups(found && found.setup === s.setup ? found : null, data, view.state);
      } else {
        const data = await this.loadExtra("robust", "robust", parseRobust);
        if (view !== this.shown) return moved();
        const s = view.scenario;
        // the seals describe the kit of the view they were made for (the race, the weapon setup, the evidence level and the buffs):
        // for any other view they would describe a kit that is not shown
        const sealed = data.race === s.race ? data.view(s.role, s.tier) : null;
        const same = view.exact && sealed !== null && sealed.setup === s.setup && sealed.ev === view.state.ev && sealed.buffs === view.state.buffs;
        this.doneLoading(name);
        this.paintRobust(same ? sealed.labels : null, s, sealed, view.state);
      }
    } catch (error) {
      // a failure that comes after the visitor has moved on belongs to a view that is no longer shown (the success paths above say the
      // same): the shown view's section is the business of the fill that was started for it
      if (view !== this.shown) return moved();
      this.dirty[name] = true;
      this.extraFailed(name, error);
    }
  }

  extraFailed(name, error) {
    this.doneLoading(name);
    const na = this.q("#" + name + "-na");
    if (!na) return;
    na.textContent = error instanceof DataUpdated ? SECTION_UPDATED : "Couldn't load this section; close it and open it again to try again.";
    na.hidden = false;
    for (const id of name === "runnerups" ? ["runnerups-table"] : ["robust-summary", "robust-list"]) {
      const node = this.q("#" + id);
      if (node) node.hidden = true;
    }
  }

  restoreNote(name) {
    const na = this.q("#" + name + "-na");
    if (na && na.dataset.original) na.textContent = na.dataset.original;
  }

  paintRunnerups(view, data, state) {
    const na = this.q("#runnerups-na");
    const table = this.q("#runnerups-table");
    this.restoreNote("runnerups");
    if (!view) {
      if (na) {
        // the lists were made for the default assumptions, which have no count of reincarnations and no requirement: the note names them among what to change back, as the one of the checks does
        const none = this.noneWords(state);
        const tail = " and the role's own weights)";
        if (none.length > 0 && na.textContent.includes(tail)) na.textContent = na.textContent.replace(tail, ", " + this.andList(["the role's own weights", ...none]) + ")");
      }
      if (na) na.hidden = false;
      if (table) table.hidden = true;
      return;
    }
    if (na) na.hidden = true;
    if (table) table.hidden = false;
    this.root.querySelectorAll("#runnerups-body tr").forEach((row, index) => {
      const list = field(row, "swaps");
      list.replaceChildren();
      const swaps = view.slots[index] ?? [];
      for (const [itemIndex, delta] of swaps) {
        const item = data.items[itemIndex];
        const li = this.doc.createElement("li");
        markItem(li, item.key);
        li.append(this.span("r-name", item.name), this.doc.createTextNode(" "), this.span("r-delta", fmtSigned(displayInt(delta))));
        if (item.deity.length > 0) li.append(this.doc.createTextNode(" "), this.span("r-deity", deityText(item.deity), "deity"));
        list.append(li);
      }
      list.hidden = swaps.length === 0;
      const none = field(row, "r-none"); // (the page has it in the rows that have no swap, shown; the other rows have none)
      if (swaps.length !== 0) none?.remove();
      else if (!none) list.after(this.span("r-none", NO_ALTERNATIVES, "muted"));
    });
  }

  span(name, text, className) {
    const node = this.doc.createElement("span");
    node.setAttribute("data-f", name);
    if (className) node.className = className;
    node.textContent = text;
    return node;
  }

  paintRobust(labels, scenario, sealed, state) {
    const summary = this.q("#robust-summary");
    const list = this.q("#robust-list");
    const na = this.q("#robust-na");
    this.restoreNote("robust");
    if (!labels) {
      if (summary) summary.hidden = true;
      if (list) list.hidden = true;
      if (na) {
        // seals exist for this race, role and tier but for other assumptions: say which, so the visitor can go back to them
        if (sealed) na.textContent = this.notComputed(sealed, state);
        na.hidden = false;
      }
      return;
    }
    const depending = labels.map((label, index) => [index, label]).filter(([, label]) => label !== "robust");
    const held = labels.length - depending.length;
    let sentence;
    if (depending.length === 0) sentence = "All " + labels.length + " picks hold in every check.";
    else
      sentence =
        held + " of " + labels.length + " picks hold in every check. The other " + depending.length + (depending.length === 1 ? " depends" : " depend") + " on an assumption:";
    if (summary) {
      summary.textContent = sentence;
      summary.hidden = false;
    }
    if (list) {
      list.replaceChildren();
      for (const [index, label] of depending) {
        const item = scenario.kit[index];
        const li = this.doc.createElement("li");
        li.textContent = this.slotLabel(index) + ": " + (item ? item.name : "empty") + " " + EN_DASH + " " + label;
        markItem(li, item?.key);
        list.append(li);
      }
      list.hidden = depending.length === 0;
    }
    if (na) na.hidden = true;
  }

  /** The note for a view whose assumptions are not the ones the seals were made for. */
  notComputed(sealed, state) {
    const phrase = (list, code) => list.find((entry) => entry.code === code)?.phrase ?? code;
    const made = [phrase(this.config.setups, sealed.setup), this.buffsPhrase(sealed.buffs), "the role's own weights", ...this.noneWords(state)];
    return "Not computed for this view. The checks were made with " + this.andList(made) + ". Change the assumptions back to see them.";
  }

  slotLabel(index) {
    return this.rows[index]?.querySelector("th")?.textContent ?? "";
  }

  /** The view the page shows, as a kit that came in a link is valued under it: the role, the buffs and the evidence level. Not the weapons and not the haste: the kit's hands and items give those. */
  valueView() {
    const shown = this.displayed;
    return { role: shown.role, buffs: shown.buffs, evidence: shown.ev, ...this.reincOf(shown) };
  }

  /** The reincarnations of a view as the requests and the evaluator take them: `{reincarnations: n}` for a count above 0, and nothing for none (the views of a player who has not reincarnated are what they were). */
  reincOf(shown) {
    return { ...(shown.reinc === 0 ? {} : { reincarnations: shown.reinc }), ...(shown.reinc55 === 0 ? {} : { reincarnations_55: shown.reinc55 }) };
  }

  /** The view in words, without the race (a kit has its own) and without the weapons (nor): the role, then the buffs, as the line under the title of the page says them. */
  viewText() {
    return this.roleLabel(this.displayed.role) + ", " + this.buffsPhrase(this.displayed.buffs) + (this.displayed.reinc === 0 && this.displayed.reinc55 === 0 ? "" : ", " + this.reincText(this.displayed.reinc, this.displayed.reinc55));
  }

  /** A weapon setup in the page's words ("dual wield", "two-hander"), or nothing when the page has no such weapon setup among its switches (the section has words of its own for it). */
  setupPhrase(code) {
    return this.config.setups.find((s) => s.code === code)?.phrase;
  }
}
