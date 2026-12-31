// @vitest-environment jsdom
//
// The festive season in the browser (static/season.js, read by static/boot.js before the page paints and by the page script and the 404 script): the window comes from the one file that
// the build reads too (static/season.json); the visitor's own date decides; `data-season` on the root element says the festive art is on, `data-season-window` that the date is inside the
// window; the choice to turn the art off is the one key `trioforge-season` in local storage ("off", or nothing), read the way the theme and the spoiler setting are, and every access is guarded.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { beforeEach, describe, expect, it } from "vitest";
import { initNotFound } from "../pipeline/trioforge/site/static/notfound.js";
import {
  LABEL,
  SEASON_KEY,
  EFFECTS,
  EFFECTS_KEY,
  EFFECTS_LABEL,
  EFFECT_WORDS,
  MOTION_KEY,
  MOTION_LABEL,
  applyEffect,
  applyMotion,
  applySeason,
  applyStoredSeason,
  bindSeasonToggle,
  inWindow,
  readMotion,
  readSeasonOff,
  readEffect,
  seasonOn,
  writeEffect,
  writeMotion,
  writeSeasonOff,
} from "../pipeline/trioforge/site/static/season.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const STATIC = resolve(HERE, "../pipeline/trioforge/site/static");
const DEFINITION = JSON.parse(readFileSync(resolve(STATIC, "season.json"), "utf8"));

/** A local date (the visitor's clock, not UTC), at noon. */
const on = (year, month, day, hour = 12) => new Date(year, month - 1, day, hour, 30);

function memoryStorage(initial = {}) {
  const map = new Map(Object.entries(initial));
  return {
    map,
    getItem: (key) => (map.has(key) ? map.get(key) : null),
    setItem: (key, value) => void map.set(key, String(value)),
    removeItem: (key) => void map.delete(key),
  };
}

const deniedStorage = {
  getItem() {
    throw new DOMException("denied", "SecurityError");
  },
  setItem() {
    throw new DOMException("denied", "SecurityError");
  },
  removeItem() {
    throw new DOMException("denied", "SecurityError");
  },
};

const root = () => document.documentElement;

beforeEach(() => {
  root().removeAttribute("data-season");
  root().removeAttribute("data-season-window");
  root().removeAttribute("data-effects");
  root().removeAttribute("data-motion");
  document.body.innerHTML =
    '<button type="button" id="season-toggle" class="theme-toggle season-toggle">Festive art: on</button><button type="button" id="motion-toggle" class="theme-toggle motion-toggle">Movement: off</button><button type="button" id="effects-toggle" class="theme-toggle effects-toggle">Effects: off</button>' +
    '<div class="foot-festive"><button type="button" class="theme-toggle season-toggle">Festive art: on</button><button type="button" class="theme-toggle motion-toggle">Movement: off</button><button type="button" class="theme-toggle effects-toggle">Effects: off</button></div>';
  window.localStorage.clear();
});

describe("the definition", () => {
  it("is the one file the build reads, and holds the winter festival from 14 December to 6 January", () => {
    expect(DEFINITION).toEqual({ yule: { first: [12, 14], last: [1, 6] } });
  });

  it("is what the script reads: the name of the season it sets is the definition's", () => {
    expect(seasonOn(on(2026, 12, 20))).toBe(Object.keys(DEFINITION)[0]);
  });
});

describe("the window", () => {
  const WINDOW = { first: [12, 14], last: [1, 6] };

  it.each([
    [[2026, 12, 13], null], // the day before the first
    [[2026, 12, 14], "yule"], // the first day
    [[2026, 12, 25], "yule"],
    [[2026, 12, 31], "yule"], // the last day of the year
    [[2027, 1, 1], "yule"], // and the first of the next: the window crosses the end of the year
    [[2027, 1, 6], "yule"], // the last day
    [[2027, 1, 7], null], // the day after the last
    [[2026, 7, 1], null], // far outside
    [[2028, 2, 29], null], // a leap day
    [[2026, 1, 1], "yule"], // the year does not matter
  ])("%j is %s", (date, expected) => {
    expect(seasonOn(on(...date))).toBe(expected);
  });

  it("holds the first and the last hour of the first and the last day, by the visitor's own clock", () => {
    expect(seasonOn(on(2026, 12, 14, 0))).toBe("yule");
    expect(seasonOn(on(2026, 12, 13, 23))).toBeNull();
    expect(seasonOn(on(2027, 1, 6, 23))).toBe("yule");
    expect(seasonOn(on(2027, 1, 7, 0))).toBeNull();
  });

  it("is the same rule for a window inside one year, for a day-long one and for the first of several seasons that holds the day", () => {
    const harvest = { first: [9, 1], last: [10, 31] };
    expect([[8, 31], [9, 1], [10, 31], [11, 1], [1, 1]].map(([m, d]) => inWindow(harvest, m, d))).toEqual([false, true, true, false, false]);
    const one = { first: [3, 3], last: [3, 3] };
    expect([2, 3, 4].map((d) => inWindow(one, 3, d))).toEqual([false, true, false]);
    expect(inWindow(WINDOW, 12, 14) && inWindow(WINDOW, 1, 6) && !inWindow(WINDOW, 12, 13) && !inWindow(WINDOW, 1, 7)).toBe(true);
    const seasons = { a: { first: [6, 1], last: [6, 30] }, b: { first: [6, 15], last: [7, 15] } };
    expect([on(2026, 6, 20), on(2026, 7, 1), on(2026, 8, 1)].map((date) => seasonOn(date, seasons))).toEqual(["a", "b", null]);
  });

  it("is no season for a date that is not one", () => {
    expect(seasonOn(new Date(Number.NaN))).toBeNull();
  });
});

describe("the choice", () => {
  it("is off only when the stored text says off", () => {
    expect(readSeasonOff(memoryStorage())).toBe(false);
    expect(readSeasonOff(memoryStorage({ [SEASON_KEY]: "off" }))).toBe(true);
    for (const other of ["on", "1", "OFF", "", "true", "<script>"]) expect(readSeasonOff(memoryStorage({ [SEASON_KEY]: other })), other).toBe(false);
    expect(SEASON_KEY).toBe("trioforge-season");
  });

  it("is read from a storage that refuses, or that is not there, as on", () => {
    expect(readSeasonOff(deniedStorage)).toBe(false);
    expect(readSeasonOff(null)).toBe(false);
  });

  it("is written as off, and erased (nothing is stored) when the art is on again", () => {
    const storage = memoryStorage();
    writeSeasonOff(storage, true);
    expect(storage.map.get(SEASON_KEY)).toBe("off");
    writeSeasonOff(storage, false);
    expect(storage.map.size).toBe(0);
    expect(() => writeSeasonOff(deniedStorage, true)).not.toThrow();
    expect(() => writeSeasonOff(null, true)).not.toThrow();
  });
});

describe("the attributes of the root element, which the boot script sets before the first paint", () => {
  it("has both in the season and no other, and none out of it", () => {
    expect(applyStoredSeason(document, memoryStorage(), on(2026, 12, 20))).toBe("yule");
    expect(root().getAttribute("data-season")).toBe("yule");
    expect(root().getAttribute("data-season-window")).toBe("yule");
    expect(applyStoredSeason(document, memoryStorage(), on(2026, 7, 1))).toBeNull();
    expect(root().hasAttribute("data-season")).toBe(false);
    expect(root().hasAttribute("data-season-window")).toBe(false);
  });

  it("has only the window mark when the visitor turned the art off, so the control keeps its room and the art is not drawn", () => {
    applyStoredSeason(document, memoryStorage({ [SEASON_KEY]: "off" }), on(2026, 12, 20));
    expect(root().hasAttribute("data-season")).toBe(false);
    expect(root().getAttribute("data-season-window")).toBe("yule");
  });

  it("has none outside the window whatever is stored: the choice to turn off is only for the weeks it is about", () => {
    applyStoredSeason(document, memoryStorage({ [SEASON_KEY]: "off" }), on(2027, 3, 1));
    expect(root().hasAttribute("data-season") || root().hasAttribute("data-season-window")).toBe(false);
  });

  it("goes by the clock of the visitor's own computer when it is given no date", () => {
    const name = applyStoredSeason(document, memoryStorage());
    expect(name).toBe(seasonOn(new Date()));
  });

  it("stays on in a browser that refuses its storage (the art is on until the visitor turns it off, and that lasts until the page is closed)", () => {
    applyStoredSeason(document, deniedStorage, on(2026, 12, 20));
    expect(root().getAttribute("data-season")).toBe("yule");
  });

  it("is set and taken off by applySeason alone", () => {
    applySeason(document, "yule", true);
    expect([root().getAttribute("data-season"), root().getAttribute("data-season-window")]).toEqual(["yule", "yule"]);
    applySeason(document, "yule", false);
    expect([root().getAttribute("data-season"), root().getAttribute("data-season-window")]).toEqual([null, "yule"]);
    applySeason(document, null, true);
    expect([root().getAttribute("data-season"), root().getAttribute("data-season-window")]).toEqual([null, null]);
  });
});

describe("the control", () => {
  const button = () => document.getElementById("season-toggle");

  it("is shown in the season, says the art is on, and is a real button", () => {
    bindSeasonToggle(document, memoryStorage(), on(2026, 12, 20));
    expect(button().hasAttribute("data-live")).toBe(true);
    expect(button().textContent).toBe("Festive art: on");
    expect(button().tagName).toBe("BUTTON");
    expect(button().getAttribute("type")).toBe("button");
    expect(LABEL).toBe("Festive art");
  });

  it("stays out of sight, with its words and no mark on the page, out of the season", () => {
    bindSeasonToggle(document, memoryStorage(), on(2026, 7, 1));
    expect(button().hasAttribute("data-live")).toBe(false);
    expect(root().hasAttribute("data-season") || root().hasAttribute("data-season-window")).toBe(false);
  });

  it("turns the art off and on again, and keeps the choice", () => {
    const storage = memoryStorage();
    bindSeasonToggle(document, storage, on(2026, 12, 20));
    button().click();
    expect(button().textContent).toBe("Festive art: off");
    expect(root().hasAttribute("data-season")).toBe(false);
    expect(root().getAttribute("data-season-window")).toBe("yule");
    expect(storage.map.get(SEASON_KEY)).toBe("off");
    button().click();
    expect(button().textContent).toBe("Festive art: on");
    expect(root().getAttribute("data-season")).toBe("yule");
    expect(storage.map.size, "the choice is erased, not stored as on").toBe(0);
  });

  it("starts as the stored choice says, and shows it", () => {
    bindSeasonToggle(document, memoryStorage({ [SEASON_KEY]: "off" }), on(2026, 12, 20));
    expect(button().textContent).toBe("Festive art: off");
    expect(button().hasAttribute("data-live")).toBe(true);
    expect(root().hasAttribute("data-season")).toBe(false);
    button().click();
    expect(root().getAttribute("data-season")).toBe("yule");
  });

  it("still works when the storage refuses (the choice lasts until the page is closed)", () => {
    bindSeasonToggle(document, deniedStorage, on(2026, 12, 20));
    button().click();
    expect(button().textContent).toBe("Festive art: off");
    expect(root().hasAttribute("data-season")).toBe(false);
    button().click();
    expect(root().getAttribute("data-season")).toBe("yule");
    document.body.innerHTML = '<button type="button" id="season-toggle" class="theme-toggle season-toggle">Festive art: on</button>';
    bindSeasonToggle(document, null, on(2026, 12, 20));
    button().click();
    expect(button().textContent).toBe("Festive art: off");
  });

  it("does nothing on a page that has no control, and stores nothing until it is pressed", () => {
    document.body.innerHTML = "";
    const storage = memoryStorage();
    expect(() => bindSeasonToggle(document, storage, on(2026, 12, 20))).not.toThrow();
    bindSeasonToggle(document, storage, on(2026, 12, 20));
    expect(storage.map.size).toBe(0);
  });

  it("is reached and worked by the keyboard as any button is (it is a button of the same component as the theme's, and takes no tabindex of its own)", () => {
    bindSeasonToggle(document, memoryStorage(), on(2026, 12, 20));
    expect(button().hasAttribute("tabindex")).toBe(false);
    expect(button().classList.contains("theme-toggle")).toBe(true);
  });
});

describe("the effects", () => {
  const button = () => document.getElementById("effects-toggle");

  it("are one choice of their own among off, snow and motes, off until the visitor chooses, and the words say which", () => {
    expect(EFFECTS_KEY).toBe("trioforge-effects");
    expect(EFFECTS_LABEL).toBe("Effects");
    expect(EFFECTS).toEqual(["off", "snow", "motes"]);
    bindSeasonToggle(document, memoryStorage(), on(2026, 12, 20));
    expect(button().hasAttribute("data-live")).toBe(true);
    expect(button().textContent).toBe("Effects: off");
    expect(root().hasAttribute("data-effects")).toBe(false);
    expect(root().getAttribute("data-season")).toBe("yule");
  });

  it("are chosen by the button, which goes round off, snow, motes and off again, and kept as the one word, erased when it is off", () => {
    const storage = memoryStorage();
    bindSeasonToggle(document, storage, on(2026, 12, 20));
    button().click();
    expect(button().textContent).toBe("Effects: snow");
    expect(root().getAttribute("data-effects")).toBe("snow");
    expect(storage.map.get(EFFECTS_KEY)).toBe("snow");
    button().click();
    expect(button().textContent).toBe("Effects: sparks");
    expect(root().getAttribute("data-effects")).toBe("motes");
    expect(storage.map.get(EFFECTS_KEY)).toBe("motes");
    button().click();
    expect(button().textContent).toBe("Effects: off");
    expect(root().hasAttribute("data-effects")).toBe(false);
    expect(storage.map.size).toBe(0);
  });

  it("are on from the first frame when they are remembered, and read only from the two words", () => {
    expect(readEffect(memoryStorage({ [EFFECTS_KEY]: "snow" }))).toBe("snow");
    expect(readEffect(memoryStorage({ [EFFECTS_KEY]: "motes" }))).toBe("motes");
    expect(readEffect(memoryStorage())).toBeNull();
    for (const other of ["off", "on", "1", "SNOW", "", "rain", "<script>"]) expect(readEffect(memoryStorage({ [EFFECTS_KEY]: other })), other).toBeNull();
    expect(readEffect(deniedStorage)).toBeNull();
    expect(readEffect(null)).toBeNull();
    applyStoredSeason(document, memoryStorage({ [EFFECTS_KEY]: "motes" }), on(2026, 12, 20));
    expect(root().getAttribute("data-effects")).toBe("motes");
    bindSeasonToggle(document, memoryStorage({ [EFFECTS_KEY]: "snow" }), on(2026, 12, 20));
    expect(button().textContent).toBe("Effects: snow");
  });

  it("are never marked out of the weeks, whatever is remembered, and the button stays out of sight", () => {
    applyStoredSeason(document, memoryStorage({ [EFFECTS_KEY]: "snow" }), on(2026, 7, 1));
    expect(root().hasAttribute("data-effects")).toBe(false);
    bindSeasonToggle(document, memoryStorage({ [EFFECTS_KEY]: "snow" }), on(2026, 7, 1));
    expect(button().hasAttribute("data-live")).toBe(false);
  });

  it("are independent of the art: turning the art off leaves the choice as it is, and the stylesheet draws an effect only under both", () => {
    const storage = memoryStorage();
    bindSeasonToggle(document, storage, on(2026, 12, 20));
    button().click();
    document.getElementById("season-toggle").click();
    expect(root().hasAttribute("data-season")).toBe(false);
    expect(root().getAttribute("data-effects")).toBe("snow");
    expect(storage.map.get(SEASON_KEY)).toBe("off");
    expect(storage.map.get(EFFECTS_KEY)).toBe("snow");
    expect(button().textContent).toBe("Effects: snow");
  });

  it("still work when the storage refuses, and write nothing until the button is pressed", () => {
    bindSeasonToggle(document, deniedStorage, on(2026, 12, 20));
    button().click();
    expect(root().getAttribute("data-effects")).toBe("snow");
    expect(() => writeEffect(deniedStorage, "snow")).not.toThrow();
    expect(() => writeEffect(null, "motes")).not.toThrow();
    const storage = memoryStorage();
    bindSeasonToggle(document, storage, on(2026, 12, 20));
    expect(storage.map.size).toBe(0);
  });

  it("are set and taken off by applyEffect alone, only inside a season, and only for a name that is one", () => {
    applyEffect(document, "yule", "motes");
    expect(root().getAttribute("data-effects")).toBe("motes");
    applyEffect(document, "yule", null);
    expect(root().hasAttribute("data-effects")).toBe(false);
    applyEffect(document, null, "snow");
    expect(root().hasAttribute("data-effects")).toBe(false);
    applyEffect(document, "yule", "rain");
    expect(root().hasAttribute("data-effects")).toBe(false);
  });

  it("have a button of the theme's own component, in the page, and nothing is done where the page has none", () => {
    expect(button().tagName).toBe("BUTTON");
    expect(button().classList.contains("theme-toggle")).toBe(true);
    document.body.innerHTML = '<button type="button" id="season-toggle" class="theme-toggle season-toggle">Festive art: on</button>';
    expect(() => bindSeasonToggle(document, memoryStorage(), on(2026, 12, 20))).not.toThrow();
  });
});

describe("the 404 page", () => {
  it("has the control working too, from the same script", () => {
    document.body.innerHTML = `<button type="button" id="theme-toggle" class="theme-toggle" hidden>Theme</button>
<button type="button" id="season-toggle" class="theme-toggle season-toggle">Festive art: on</button>
<main id="main" data-page="notfound" data-trios="pal-mnk-ber"><h1>Page not found</h1><p class="lead">x</p><p id="notfound-hint" hidden></p></main>`;
    const location = { pathname: "/nothing/", search: "", hash: "", replace() {} };
    initNotFound({ document, window, location, now: on(2026, 12, 20) });
    const control = document.getElementById("season-toggle");
    expect(control.hasAttribute("data-live")).toBe(true);
    expect(control.textContent).toBe("Festive art: on");
    expect(root().getAttribute("data-season")).toBe("yule");
    control.click();
    expect(control.textContent).toBe("Festive art: off");
    expect(window.localStorage.getItem(SEASON_KEY)).toBe("off");
  });
});

describe("the movement", () => {
  const button = () => document.getElementById("motion-toggle");
  const foot = (kind) => document.querySelector(`.foot-festive .${kind}`);

  it("is a choice of its own, off until the visitor chooses it, kept as the one word on and erased when it is off", () => {
    expect(MOTION_KEY).toBe("trioforge-motion");
    expect(MOTION_LABEL).toBe("Movement");
    const storage = memoryStorage();
    bindSeasonToggle(document, storage, on(2026, 12, 20));
    expect(button().hasAttribute("data-live")).toBe(true);
    expect(button().textContent).toBe("Movement: off");
    expect(root().hasAttribute("data-motion")).toBe(false);
    button().click();
    expect(button().textContent).toBe("Movement: on");
    expect(root().getAttribute("data-motion")).toBe("on");
    expect(storage.map.get(MOTION_KEY)).toBe("on");
    button().click();
    expect(button().textContent).toBe("Movement: off");
    expect(root().hasAttribute("data-motion")).toBe(false);
    expect(storage.map.size, "off: nothing is kept").toBe(0);
  });

  it("is read only from the one word, and is on from the first frame when it is remembered", () => {
    expect(readMotion(memoryStorage({ [MOTION_KEY]: "on" }))).toBe(true);
    expect(readMotion(memoryStorage())).toBe(false);
    for (const other of ["off", "ON", "1", "true", "", "yes"]) expect(readMotion(memoryStorage({ [MOTION_KEY]: other })), other).toBe(false);
    expect(readMotion(deniedStorage)).toBe(false);
    expect(readMotion(null)).toBe(false);
    applyStoredSeason(document, memoryStorage({ [MOTION_KEY]: "on" }), on(2026, 12, 20));
    expect(root().getAttribute("data-motion")).toBe("on");
    bindSeasonToggle(document, memoryStorage({ [MOTION_KEY]: "on" }), on(2026, 12, 20));
    expect(button().textContent).toBe("Movement: on");
  });

  it("is never marked out of the weeks, whatever is remembered, and the button stays out of sight", () => {
    applyStoredSeason(document, memoryStorage({ [MOTION_KEY]: "on" }), on(2026, 7, 1));
    expect(root().hasAttribute("data-motion")).toBe(false);
    bindSeasonToggle(document, memoryStorage({ [MOTION_KEY]: "on" }), on(2026, 7, 1));
    expect(button().hasAttribute("data-live")).toBe(false);
  });

  it("is marked only while the festive art is on: with the art off the system's request holds for the whole site, and no button is left to take the choice back", () => {
    const storage = memoryStorage({ [MOTION_KEY]: "on", [SEASON_KEY]: "off" });
    applyStoredSeason(document, storage, on(2026, 12, 20));
    expect(root().hasAttribute("data-motion")).toBe(false);
    bindSeasonToggle(document, storage, on(2026, 12, 20));
    expect(button().textContent, "the choice is still there").toBe("Movement: on");
    document.getElementById("season-toggle").click(); // the art on again: the choice comes back
    expect(root().getAttribute("data-motion")).toBe("on");
    document.getElementById("season-toggle").click(); // and off again: it goes
    expect(root().hasAttribute("data-motion")).toBe(false);
    expect(storage.map.get(MOTION_KEY), "and is kept").toBe("on");
    expect(applyMotion).toBeTypeOf("function");
  });

  it("is set and taken off by applyMotion alone, only inside a season, with the art on and the choice made", () => {
    applyMotion(document, "yule", true, true);
    expect(root().getAttribute("data-motion")).toBe("on");
    applyMotion(document, "yule", true, false);
    expect(root().hasAttribute("data-motion")).toBe(false);
    applyMotion(document, "yule", false, true);
    expect(root().hasAttribute("data-motion")).toBe(false);
    applyMotion(document, null, true, true);
    expect(root().hasAttribute("data-motion")).toBe(false);
  });

  it("still works when the storage refuses, and writes nothing until the button is pressed", () => {
    bindSeasonToggle(document, deniedStorage, on(2026, 12, 20));
    button().click();
    expect(root().getAttribute("data-motion")).toBe("on");
    expect(() => writeMotion(deniedStorage, true)).not.toThrow();
    expect(() => writeMotion(null, false)).not.toThrow();
    const storage = memoryStorage();
    bindSeasonToggle(document, storage, on(2026, 12, 20));
    expect(storage.map.size).toBe(0);
  });

  it("is worked from the footer's button as from the header's: every button that has the class is live, says the state, and sets the same", () => {
    const storage = memoryStorage();
    bindSeasonToggle(document, storage, on(2026, 12, 20));
    for (const kind of ["season-toggle", "effects-toggle", "motion-toggle"]) {
      expect(foot(kind).hasAttribute("data-live"), kind).toBe(true);
      expect(document.querySelectorAll(`.${kind}`).length).toBe(2);
    }
    foot("motion-toggle").click();
    expect([button().textContent, foot("motion-toggle").textContent]).toEqual(["Movement: on", "Movement: on"]);
    expect(root().getAttribute("data-motion")).toBe("on");
    foot("effects-toggle").click();
    expect([document.getElementById("effects-toggle").textContent, foot("effects-toggle").textContent]).toEqual(["Effects: snow", "Effects: snow"]);
    foot("season-toggle").click();
    expect([document.getElementById("season-toggle").textContent, foot("season-toggle").textContent]).toEqual(["Festive art: off", "Festive art: off"]);
    expect(root().hasAttribute("data-season")).toBe(false);
    expect(root().hasAttribute("data-motion"), "with the art off the choice is not on the page").toBe(false);
  });

  it("does not start an effect that was kept before movement could be chosen: turning movement on sets the effect off, in the page and in the store, and makes no layer; an effect chosen after that works", () => {
    const layers = () => [...document.querySelectorAll(".yule-fx")];
    const storage = memoryStorage({ [EFFECTS_KEY]: "snow" }); // (kept by an earlier version, which offered the button to everyone and drew nothing for a visitor whose system asks for less motion)
    bindSeasonToggle(document, storage, on(2026, 12, 20));
    expect(root().getAttribute("data-effects"), "kept, and drawn by nothing yet").toBe("snow");
    const before = layers();
    button().click(); // the first "Movement: on"
    expect(button().textContent).toBe("Movement: on");
    expect(root().getAttribute("data-motion")).toBe("on");
    expect(root().hasAttribute("data-effects"), "the effect does not start by itself").toBe(false);
    expect(storage.map.has(EFFECTS_KEY), "and is not kept").toBe(false);
    expect([document.getElementById("effects-toggle").textContent, foot("effects-toggle").textContent]).toEqual(["Effects: off", "Effects: off"]);
    expect(layers(), "no layer is made by the press").toEqual(before);
    document.getElementById("effects-toggle").click(); // the visitor chooses one
    expect(root().getAttribute("data-effects")).toBe("snow");
    expect(storage.map.get(EFFECTS_KEY)).toBe("snow");
    expect(document.getElementById("effects-toggle").textContent).toBe("Effects: snow");
    expect(layers().map((node) => node.className), "the layers are there once, as for any choice").toEqual(["yule-fx yule-snow"]);
    document.getElementById("effects-toggle").click();
    expect(root().getAttribute("data-effects")).toBe("motes");
    expect(storage.map.get(EFFECTS_KEY)).toBe("motes");
  });

  it.each([
    ["the header's", () => button()],
    ["the footer's", () => foot("motion-toggle")],
  ])("makes no layer when the kept effect has none yet, whether it is %s button that turns movement on", (_which, press) => {
    const storage = memoryStorage({ [EFFECTS_KEY]: "motes" });
    bindSeasonToggle(document, storage, on(2026, 12, 20));
    document.querySelectorAll(".yule-fx").forEach((node) => node.remove()); // (the page's own start made the layers of a kept effect; here there are none, to see what the press does)
    press().click();
    expect(root().getAttribute("data-motion")).toBe("on");
    expect(root().hasAttribute("data-effects")).toBe(false);
    expect(storage.map.has(EFFECTS_KEY)).toBe(false);
    expect(document.querySelectorAll(".yule-fx").length, "nothing is made by the press").toBe(0);
  });

  it("takes the choice back without touching the effect, and every later turning on starts from off again", () => {
    const storage = memoryStorage();
    bindSeasonToggle(document, storage, on(2026, 12, 20));
    button().click(); // on
    document.getElementById("effects-toggle").click(); // snow
    button().click(); // off: nothing about the effect changes (the stylesheet draws none without movement)
    expect(root().hasAttribute("data-motion")).toBe(false);
    expect(root().getAttribute("data-effects")).toBe("snow");
    expect(storage.map.get(EFFECTS_KEY)).toBe("snow");
    button().click(); // on again: the effect does not start by itself
    expect(root().getAttribute("data-motion")).toBe("on");
    expect(root().hasAttribute("data-effects")).toBe(false);
    expect(storage.map.has(EFFECTS_KEY)).toBe(false);
  });

  it("does not change what a visitor who already has movement on has kept: the page starts with both, as they were chosen", () => {
    const storage = memoryStorage({ [MOTION_KEY]: "on", [EFFECTS_KEY]: "snow" });
    bindSeasonToggle(document, storage, on(2026, 12, 20));
    expect([root().getAttribute("data-motion"), root().getAttribute("data-effects")]).toEqual(["on", "snow"]);
    expect(storage.map.get(EFFECTS_KEY)).toBe("snow");
  });
});

describe("the layers of an effect", () => {
  const overlays = () => [...document.querySelectorAll(".yule-fx")];

  it("are not in the page until the visitor has chosen the effect, and are three layers in one overlay that nothing reads", () => {
    bindSeasonToggle(document, memoryStorage(), on(2026, 12, 20));
    expect(overlays()).toEqual([]);
    document.getElementById("effects-toggle").click(); // snow
    expect(overlays().map((node) => node.className)).toEqual(["yule-fx yule-snow"]);
    const [overlay] = overlays();
    expect(overlay.getAttribute("aria-hidden")).toBe("true");
    expect([...overlay.children].map((node) => [node.tagName, node.className, node.textContent])).toEqual([
      ["SPAN", "yule-snow-1", ""],
      ["SPAN", "yule-snow-2", ""],
      ["SPAN", "yule-snow-3", ""],
    ]);
    expect(document.body.firstElementChild).toBe(overlay);
    document.getElementById("effects-toggle").click(); // motes
    expect(overlays().map((node) => node.className).sort()).toEqual(["yule-fx yule-motes", "yule-fx yule-snow"]);
    document.getElementById("effects-toggle").click(); // off: nothing more is made, and the stylesheet hides what there is
    expect(overlays().length).toBe(2);
  });

  it("are made once, however many times the same effect is chosen, and from the footer's button as well", () => {
    bindSeasonToggle(document, memoryStorage(), on(2026, 12, 20));
    for (let round = 0; round < 2; round += 1) {
      for (let n = 0; n < 3; n += 1) document.querySelector(".foot-festive .effects-toggle").click();
    }
    expect(overlays().map((node) => node.className).sort()).toEqual(["yule-fx yule-motes", "yule-fx yule-snow"]);
  });

  it("are there as the page starts when the effect is remembered, and out of the weeks they are never made", () => {
    bindSeasonToggle(document, memoryStorage({ [EFFECTS_KEY]: "motes" }), on(2026, 12, 20));
    expect(overlays().map((node) => node.className)).toEqual(["yule-fx yule-motes"]);
    document.body.innerHTML = "";
    bindSeasonToggle(document, memoryStorage({ [EFFECTS_KEY]: "snow" }), on(2026, 7, 1));
    expect(overlays()).toEqual([]);
  });

  it("are made from the page's own nodes (no markup is written into the page)", () => {
    const text = readFileSync(resolve(STATIC, "season.js"), "utf8");
    expect(text).not.toMatch(/innerHTML|insertAdjacentHTML|outerHTML|document\.write/);
  });
});

describe("what the boot script does in the head", () => {
  it("gives the same marks as the helpers do, for every date, every choice and every kind of storage", () => {
    const states = [
      {},
      { [SEASON_KEY]: "off" },
      { [EFFECTS_KEY]: "snow" },
      { [EFFECTS_KEY]: "motes" },
      { [EFFECTS_KEY]: "rain" },
      { [MOTION_KEY]: "on" },
      { [MOTION_KEY]: "off" },
      { [SEASON_KEY]: "off", [EFFECTS_KEY]: "motes", [MOTION_KEY]: "on" },
      { [SEASON_KEY]: "on", [EFFECTS_KEY]: "snow", [MOTION_KEY]: "on" },
    ];
    const marks = () => [...root().attributes].map((attribute) => `${attribute.name}=${attribute.value}`).sort().join(" ");
    for (const date of [on(2026, 7, 1), on(2026, 12, 13), on(2026, 12, 14), on(2026, 12, 31), on(2027, 1, 6), on(2027, 1, 7), new Date(Number.NaN)]) {
      for (const stored of [...states, "denied", "none"]) {
        const storage = stored === "denied" ? deniedStorage : stored === "none" ? null : memoryStorage(stored);
        for (const name of ["data-season", "data-season-window", "data-effects", "data-motion"]) root().removeAttribute(name);
        const returned = applyStoredSeason(document, storage, date);
        const written = marks();
        for (const name of ["data-season", "data-season-window", "data-effects", "data-motion"]) root().removeAttribute(name);
        const name = seasonOn(date);
        applySeason(document, name, !readSeasonOff(storage));
        applyEffect(document, name, readEffect(storage));
        applyMotion(document, name, !readSeasonOff(storage), readMotion(storage));
        expect([returned, written], `${date} with ${JSON.stringify(stored)}`).toEqual([name, marks()]);
      }
    }
  });
});

describe("the word of the second effect", () => {
  it("is sparks on the button, and the choice is kept and marked as motes", () => {
    expect(EFFECT_WORDS).toEqual({ off: "off", snow: "snow", motes: "sparks" });
    const storage = memoryStorage();
    bindSeasonToggle(document, storage, on(2026, 12, 20));
    document.getElementById("effects-toggle").click();
    document.getElementById("effects-toggle").click();
    expect(document.getElementById("effects-toggle").textContent).toBe("Effects: sparks");
    expect(root().getAttribute("data-effects")).toBe("motes");
    expect(storage.map.get(EFFECTS_KEY)).toBe("motes");
  });
});
