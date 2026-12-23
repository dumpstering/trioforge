// The festive season: the part of the site that is drawn only in the weeks of a festival, and only for a visitor who has not turned it off.
//
// What a season is (its name and the first and last day of its window, as month and day) is in static/season.json, the one file that the build reads too (trioforge/site/season.py): this file
// writes none of it again, and esbuild puts the file's numbers into the scripts that need them. The browser decides, by the visitor's own date and nothing else: no request, no cookie, and nothing
// is counted. The boot script (static/boot.js) runs `applyStoredSeason` in the head, before the page paints, so that what the stylesheet draws under `data-season` is there from the first frame and
// nothing moves when the page script starts:
//   * `data-season` on the root element, with the season's name, says that the festive art is on: the date is inside the window and the visitor has not turned it off. Every seasonal rule of the
//     stylesheet, and every seasonal picture, is under it, so that a browser fetches a seasonal file only in the season and only while the art is on;
//   * `data-season-window` says that the date is inside the window, whether the art is on or not: the controls take their room from it.
// The one setting of the art is whether the visitor turned it off: `trioforge-season` in local storage, the text "off" or nothing, read the way the theme and the spoiler setting are (every access guarded, and a
// browser that refuses storage has the art on until the visitor turns it off, which then lasts until the page is closed).
// The effects are a choice of their own, off until the visitor chooses one: `trioforge-effects`, the text "snow" or "motes" or nothing, and `data-effects` on the root element with that word (set before the first paint
// too, in the weeks of a season). An effect is drawn only under the season's attribute and its own both, so with the festive art off there is none whatever the choice says; and the stylesheet shows the control of the
// effects only where an effect can be drawn (the art on, and movement allowed: by the system, or by the choice below), so a choice that is kept and cannot be drawn is not offered (for a visitor whose system asks for
// less motion the control keeps its room, out of sight, until movement is chosen, and the control of the movement comes before it, so that what appears is not where the visitor pressed). Turning movement on sets the
// effect to off: a choice kept from before it could be made drew nothing, and does not start by itself.
// For a visitor whose system asks for less motion nothing of the festive art moves, and the stylesheet shows one more control, the choice to let it move: `trioforge-motion`, the text "on" or nothing, and
// `data-motion="on"` on the root element (set before the first paint, only while the art is on: with the art off the system's request holds for the whole site, and no control is left to take the choice back).
// Every rule of the stylesheet that stops motion for such a visitor is for a root that does not have that mark. The control is in the page twice (the header's, and the footer's for a window where the header is a bar
// over the page); a script that finds a control by its class works both.

import SEASONS from "./season.json" with { type: "json" };

export const SEASON_KEY = "trioforge-season";
export const EFFECTS_KEY = "trioforge-effects";
export const MOTION_KEY = "trioforge-motion";
/** The choices of the effects button, in the order it goes round: nothing, snow, motes of light. */
export const EFFECTS = ["off", "snow", "motes"];
/** The word that the button says for each choice (the second is the motes of light, which the page calls sparks: a mote is a thing of the game's own, and the page has others of those): the choice itself is kept as its own name. */
export const EFFECT_WORDS = { off: "off", snow: "snow", motes: "sparks" };
/** The words of the control, before the state: "Festive art: on". */
export const LABEL = "Festive art";
/** The words of the control of the effects: "Effects: snow". */
export const EFFECTS_LABEL = "Effects";
/** The words of the control of the movement: "Movement: off". */
export const MOTION_LABEL = "Movement";

/** Whether a month and day (1 to 12, 1 to 31) are in a window `{first: [month, day], last: [month, day]}`, the first and the last day included. A window whose first day is after its last crosses the end of the year. */
export function inWindow(window, month, day) {
  const here = month * 100 + day;
  const first = window.first[0] * 100 + window.first[1];
  const last = window.last[0] * 100 + window.last[1];
  return first <= last ? here >= first && here <= last : here >= first || here <= last;
}

/** The name of the first season whose window holds the date by the visitor's own clock (its month and day, local), or null. A date that is not one is in no season. */
export function seasonOn(date, seasons = SEASONS) {
  const month = date.getMonth() + 1;
  const day = date.getDate();
  for (const [name, window] of Object.entries(seasons)) {
    if (inWindow(window, month, day)) return name; // (a date that is not one has no month or day, and every comparison with them is false)
  }
  return null;
}

/** What is kept under a key, or null: a missing value, a store that is not there and a store that throws are all nothing. */
function read(storage, key) {
  try {
    return storage ? storage.getItem(key) : null;
  } catch {
    return null;
  }
}

/** Keep a value under a key, or erase the key when there is none. A store that refuses is left alone: the choice lasts until the page is closed. */
function write(storage, key, value) {
  try {
    if (!storage) return;
    if (value) storage.setItem(key, value);
    else storage.removeItem(key);
  } catch {
    // blocked storage: the choice lasts until the page is closed
  }
}

/** Whether the visitor turned the festive art off: only the stored text "off" says so; a missing value, another value or a store that throws is on. */
export function readSeasonOff(storage) {
  return read(storage, SEASON_KEY) === "off";
}

/** Keep the choice: "off" when the art is off, nothing when it is on. */
export function writeSeasonOff(storage, off) {
  write(storage, SEASON_KEY, off ? "off" : null);
}

/** The effect the visitor chose ("snow" or "motes"), or null: only those two stored words say so; a missing value, another value or a store that throws is none. */
export function readEffect(storage) {
  const value = read(storage, EFFECTS_KEY);
  return value === "snow" || value === "motes" ? value : null;
}

/** Keep the choice of the effect: its word, or nothing when there is none. */
export function writeEffect(storage, effect) {
  write(storage, EFFECTS_KEY, effect);
}

/** Whether the visitor chose to let the festive art move although the system asks for less motion: only the stored text "on" says so; a missing value, another value or a store that throws is not. */
export function readMotion(storage) {
  return read(storage, MOTION_KEY) === "on";
}

/** Keep the choice: "on" when movement is allowed, nothing when it is not. */
export function writeMotion(storage, on) {
  write(storage, MOTION_KEY, on ? "on" : null);
}

/** Put an attribute on the root element with a value, or take it off when there is none. */
function mark(doc, attribute, value) {
  if (value) doc.documentElement.setAttribute(attribute, value);
  else doc.documentElement.removeAttribute(attribute);
}

/** Mark the root element: `data-season-window` for a date inside a season (`name`), and `data-season` too while the art is on. With no season, both are taken off. */
export function applySeason(doc, name, on) {
  mark(doc, "data-season-window", name);
  mark(doc, "data-season", name && on ? name : null);
}

/** Mark the root element for the effect: `data-effects` with its word ("snow" or "motes") while the date is inside a season (`name`) and one is chosen; taken off otherwise. */
export function applyEffect(doc, name, effect) {
  mark(doc, "data-effects", name && (effect === "snow" || effect === "motes") ? effect : null);
}

/** Mark the root element for the choice of movement: `data-motion="on"` while the date is inside a season (`name`), the festive art is on (`artOn`) and the visitor chose movement (`motion`); taken off otherwise. */
export function applyMotion(doc, name, artOn, motion) {
  mark(doc, "data-motion", name && artOn && motion ? "on" : null);
}

/**
 * What the boot script does in the head: mark the page for the date (`now`, the visitor's own clock by default) and the stored choices. Returns the name of the season the date is in, or null.
 * It is written out here, with the same meaning as `applySeason`, `applyEffect` and `applyMotion` with `readSeasonOff`, `readEffect` and `readMotion` (a test holds that the two give the same marks for every
 * date and every choice), and does not call them: the boot script is a small script in the head, and a test holds its size.
 */
export function applyStoredSeason(doc, storage, now = new Date()) {
  const name = seasonOn(now);
  const art = read(storage, SEASON_KEY) !== "off";
  const effect = read(storage, EFFECTS_KEY);
  mark(doc, "data-season-window", name);
  mark(doc, "data-season", name && art ? name : null);
  mark(doc, "data-effects", name && (effect === "snow" || effect === "motes") ? effect : null);
  mark(doc, "data-motion", name && art && read(storage, MOTION_KEY) === "on" ? "on" : null);
  return name;
}

/** Whether the festive art is on now, by the page's own mark. */
function isOn(doc) {
  return doc.documentElement.hasAttribute("data-season");
}

/**
 * The overlay of an effect, three layers of tiles over the window (a div of the classes `<season>-fx` and `<season>-<effect>`, and a span `<season>-<effect>-<n>` for each layer: the stylesheet draws them, only under the season's
 * attribute and the effect's own, and names them with the season's name, which this file does not write), made when the visitor has chosen the effect and not before: no page carries it all year for the few weeks and the few
 * visitors that have it. It is out of the page's flow (fixed over the window), so that making it moves nothing.
 */
function layersOf(doc, season, effect) {
  const named = `${season}-${effect}`;
  if (!effect || !doc.body || doc.getElementsByClassName(named).length > 0) return;
  const overlay = doc.createElement("div");
  overlay.className = `${season}-fx ${named}`;
  overlay.setAttribute("aria-hidden", "true");
  for (const layer of [1, 2, 3]) {
    const span = doc.createElement("span");
    span.className = `${named}-${layer}`;
    overlay.append(span);
  }
  doc.body.prepend(overlay);
}

/**
 * Make the controls of the festival work and show them (buttons of the theme's own kind, beside the theme button; the stylesheet gives them no box outside the weeks of a season, and keeps their room, out of sight, until this has marked them
 * `data-live`; each is in the page once, in the header, in the menu's column on a wide window and in a row of its own under the menu on a narrow one, and the script works every button that has the class):
 * the one that turns the festive art off and on, whose words say the state ("Festive art: on" or "Festive art: off"); the one that chooses an effect, which goes round "Effects: off", "Effects: snow" and "Effects: sparks";
 * and the one that lets the festive art move for a visitor whose system asks for less motion ("Movement: off", "Movement: on").
 * `now` stands in for the visitor's clock (tests give it).
 */
export function bindSeasonToggle(doc, storage, now = new Date()) {
  const name = applyStoredSeason(doc, storage, now);
  if (name === null) return;
  let motion = readMotion(storage); // (kept here too, so that a store that refuses does not forget it before the page is closed)
  const found = (kind) => [...doc.getElementsByClassName(kind)];
  const effectNow = () => doc.documentElement.getAttribute("data-effects") ?? "off";
  const words = {
    "season-toggle": () => `${LABEL}: ${isOn(doc) ? "on" : "off"}`,
    "effects-toggle": () => `${EFFECTS_LABEL}: ${EFFECT_WORDS[effectNow()]}`,
    "motion-toggle": () => `${MOTION_LABEL}: ${motion ? "on" : "off"}`,
  };
  const show = () => {
    for (const [kind, say] of Object.entries(words)) for (const button of found(kind)) button.textContent = say();
  };
  /** Choose an effect (null for none): the mark on the root, the store and the layers. */
  const choose = (effect) => {
    applyEffect(doc, name, effect);
    writeEffect(storage, effect);
    layersOf(doc, name, effect);
  };
  const clicks = {
    "season-toggle": () => {
      const off = isOn(doc);
      applySeason(doc, name, !off);
      writeSeasonOff(storage, off);
      applyMotion(doc, name, !off, motion);
    },
    "effects-toggle": () => {
      const next = EFFECTS[(EFFECTS.indexOf(effectNow()) + 1) % EFFECTS.length];
      choose(next === "off" ? null : next);
    },
    "motion-toggle": () => {
      motion = !motion;
      writeMotion(storage, motion);
      applyMotion(doc, name, isOn(doc), motion);
      if (motion) choose(null); // (an effect kept from before the visitor could choose movement drew nothing, and does not start by itself now: the visitor chooses one)
    },
  };
  layersOf(doc, name, doc.documentElement.getAttribute("data-effects"));
  for (const [kind, click] of Object.entries(clicks)) {
    for (const button of found(kind)) {
      button.setAttribute("data-live", "");
      button.addEventListener("click", () => {
        click();
        show();
      });
    }
  }
  show();
}
