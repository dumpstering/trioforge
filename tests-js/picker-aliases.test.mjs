// @vitest-environment jsdom
//
// The box of the home page and the search of every page read a class by more than its code and its name: by the short names and nicknames of the players (classwords.js) and by the start of a name that names one class
// (picker.js `readQuery`, with the aliases and `prefixes`; the search also reads the last word as it is, `final`). The box of the home page offers the search of the site for words that name no class, and finishes the
// word being typed when Enter is pressed. What it did before, with no aliases, is held by picker.test.mjs.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ALIASES } from "../pipeline/trioforge/site/static/classwords.js";
import { initPicker, readQuery } from "../pipeline/trioforge/site/static/picker.js";

const CLASSES = [
  ["WAR", "Warrior"], ["CLR", "Cleric"], ["PAL", "Paladin"], ["RNG", "Ranger"], ["SHD", "Shadow Knight"], ["DRU", "Druid"], ["MNK", "Monk"], ["BRD", "Bard"],
  ["ROG", "Rogue"], ["SHM", "Shaman"], ["NEC", "Necromancer"], ["WIZ", "Wizard"], ["MAG", "Magician"], ["ENC", "Enchanter"], ["BST", "Beastlord"], ["BER", "Berserker"],
].map(([code, name]) => ({ code, name })); // prettier-ignore

const HERE = dirname(fileURLToPath(import.meta.url));
const home = () => readFileSync(resolve(HERE, "../fixtures/site/contract/home-main.html"), "utf8");

const read = (query, options = { prefixes: true }) => readQuery(query, CLASSES, ALIASES, options);
const codes = (query, options) => read(query, options).codes;

describe("the nicknames", () => {
  it("name the class they are for, in any case", () => {
    const expected = {
      sk: "SHD", shd: "SHD", pally: "PAL", pal: "PAL", zerk: "BER", zerker: "BER", ber: "BER", bers: "BER", bl: "BST", bst: "BST", chanter: "ENC", ench: "ENC", necro: "NEC", nec: "NEC",
      mage: "MAG", mag: "MAG", wiz: "WIZ", druid: "DRU", dru: "DRU", shammy: "SHM", shm: "SHM", sham: "SHM", clr: "CLR", cleric: "CLR", war: "WAR", warr: "WAR", rng: "RNG", ranger: "RNG",
      rog: "ROG", rogue: "ROG", mnk: "MNK", monk: "MNK", brd: "BRD", bard: "BRD",
    }; // prettier-ignore
    expect({ ...ALIASES }).toEqual(expected);
    for (const [word, code] of Object.entries(expected)) {
      expect(codes(word, {}), word).toEqual([code]);
      expect(codes(word.toUpperCase(), {}), word).toEqual([code]);
    }
  });

  it("are all the nicknames of a table that names real classes, each word once", () => {
    const known = new Set(CLASSES.map((one) => one.code));
    for (const [word, code] of Object.entries(ALIASES)) {
      expect(known.has(code), word).toBe(true);
      expect(word).toMatch(/^[a-z]+$/);
    }
  });

  it("give the trio of three of them in any order", () => {
    for (const typed of ["sk pally zerk", "zerker pally sk", "pally shd bers", "pal sk zerk", "shadow knight pally berserker"]) {
      expect(codes(typed, {}).sort(), typed).toEqual(["BER", "PAL", "SHD"]);
    }
    expect(codes("chanter necro mage", {}).sort()).toEqual(["ENC", "MAG", "NEC"]);
  });

  it("are read only for the classes the reader is given", () => {
    expect(readQuery("sk pally", [{ code: "PAL", name: "Paladin" }], ALIASES).codes).toEqual(["PAL"]);
    expect(readQuery("sk pally", [{ code: "PAL", name: "Paladin" }], ALIASES).unknown).toEqual(["sk"]);
  });

  it("are not read when the reader is given none, as before", () => {
    expect(readQuery("sk pally zerk", CLASSES).codes).toEqual([]);
    expect(readQuery("sk pally zerk", CLASSES).unknown).toEqual(["sk", "pally", "zerk"]);
    expect(readQuery("sk pally", CLASSES, null).unknown).toEqual(["sk", "pally"]);
  });
});

describe("the start of a name", () => {
  it("names a class when it is the start of that class and of no other, from three letters, in any word but the last", () => {
    expect(codes("pala mon berserk war")).toEqual(["PAL", "MNK", "BER", "WAR"]);
    expect(codes("necr wiza clerc ")).toEqual(["NEC", "WIZ"]); // ("clerc" is the start of Cleric: it is the last word of what was typed here, and is still being typed)
    expect(codes("pala mnk ber")).toEqual(["PAL", "MNK", "BER"]);
  });

  it("is not a class when two classes begin so, or when it has fewer than three letters", () => {
    expect(read("sha pal mnk")).toMatchObject({ codes: ["PAL", "MNK"], unknown: ["sha"] }); // (a Shaman or a Shadow Knight)
    expect(read("pa mnk ber")).toMatchObject({ codes: ["MNK", "BER"], unknown: ["pa"] });
    expect(read("be pal mnk")).toMatchObject({ unknown: ["be"] });
  });

  it("leaves the word still being typed unfinished, and the first word of a name of two words as it was", () => {
    expect(read("pal mnk zer")).toMatchObject({ codes: ["PAL", "MNK"], unknown: [], partial: "zer", partialClass: true });
    expect(read("pal mnk shadow")).toMatchObject({ codes: ["PAL", "MNK"], partial: "shadow", partialClass: true });
    expect(read("pal mnk shadow k")).toMatchObject({ codes: ["PAL", "MNK"], partial: "shadow k" });
    expect(read("pal mnk shadow x")).toMatchObject({ unknown: ["shadow", "x"] });
    expect(read("shadow k pal")).toMatchObject({ codes: ["PAL"], unknown: ["shadow", "k"] });
  });

  it("is read as it is when the whole query is there (final): the last word is a class if it names one, and no word is unfinished", () => {
    const final = { prefixes: true, final: true };
    expect(codes("pal mnk zer", final)).toEqual(["PAL", "MNK", "BER"]);
    expect(codes("pal mnk shadow", final)).toEqual(["PAL", "MNK", "SHD"]);
    expect(codes("pal mnk shadow k", final)).toEqual(["PAL", "MNK", "SHD"]);
    expect(codes("pal mnk shadow knig", final)).toEqual(["PAL", "MNK", "SHD"]);
    expect(codes("shadow knight", final)).toEqual(["SHD"]);
    expect(read("pal mnk sha", final)).toMatchObject({ codes: ["PAL", "MNK"], unknown: ["sha"], partial: "" });
    expect(read("pal mnk zz", final)).toMatchObject({ unknown: ["zz"], partial: "" });
    expect(read("pal mnk shadow x", final)).toMatchObject({ unknown: ["x"] }); // ("x" is no start of "knight")
    expect(read("pal an", final)).toMatchObject({ codes: ["PAL"], unknown: [] }); // (the start of "and" is not a mistake)
  });

  it("is the same for a query of any length: no word is read past the limit", () => {
    expect(() => read("pal ".repeat(10000), { prefixes: true, final: true })).not.toThrow();
  });
});

describe("the box of the home page", () => {
  const LIVE = ["clr-pal-shd", "pal-mnk-ber", "pal-shd-ber"];
  let navigate;

  beforeEach(() => {
    document.body.innerHTML = home();
    document.getElementById("picker").dataset.live = LIVE.join(" ");
    navigate = vi.fn();
    window.history.replaceState(null, "", "/");
    initPicker(document, { navigate });
  });

  const search = () => document.getElementById("trio-search");
  const status = () => document.getElementById("picker-status");
  const links = () => [...status().querySelectorAll("a")];
  const chosen = () => [...document.querySelectorAll('#picker input[type="checkbox"]')].filter((box) => box.checked).map((box) => box.value);

  function type(value) {
    search().value = value;
    search().dispatchEvent(new Event("input", { bubbles: true }));
  }

  function press(key) {
    const event = new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true });
    search().dispatchEvent(event);
    return event;
  }

  it("takes the nicknames: the three classes are chosen and the page of the trio is offered", () => {
    type("sk pally zerk");
    expect(chosen()).toEqual(["PAL", "SHD", "BER"]);
    expect(links().map((a) => a.getAttribute("href"))).toEqual(["/trio/pal-shd-ber/"]);
    type("zerker, pally and shammy");
    expect(chosen()).toEqual(["PAL", "SHM", "BER"]);
    expect(status().textContent).toBe("Paladin / Shaman / Berserker: coming soon. There is no page for this trio yet.");
  });

  it("takes the start of a name of a class that no other begins like, but not the word still being typed", () => {
    type("pala mon zerk");
    expect(links().map((a) => a.getAttribute("href"))).toEqual(["/trio/pal-mnk-ber/"]);
    type("pala mnk zer");
    expect(chosen()).toEqual(["PAL", "MNK"]);
    expect(status().textContent).toBe("Pick 1 more class.");
  });

  it("finishes the word being typed when Enter is pressed, if that makes a trio that is built", () => {
    type("pala mnk zer");
    const enter = press("Enter");
    expect(enter.defaultPrevented).toBe(true);
    expect(navigate).toHaveBeenCalledWith("/trio/pal-mnk-ber/");
    navigate.mockClear();
    type("pal mnk sha");
    expect(press("Enter").defaultPrevented).toBe(false); // ("sha" is a Shaman or a Shadow Knight: it is not guessed)
    type("pal mnk rog");
    press("Enter");
    type("pal mnk");
    press("Enter");
    expect(navigate).not.toHaveBeenCalled();
  });

  it("offers the search of the site for words that name no class, and Enter goes there", () => {
    type("crown of rile");
    expect(status().textContent).toBe("Not classes: crown, of, rile. Search the site instead");
    expect(links().map((a) => a.getAttribute("href"))).toEqual(["/search/?q=crown%20of%20rile"]);
    expect(links()[0].textContent).toBe("Search the site instead");
    press("Enter");
    expect(navigate).toHaveBeenCalledWith("/search/?q=crown%20of%20rile");
  });

  it("puts what was typed into the address as it is encoded and into the page as text only, and takes only as much as the search box takes", () => {
    type("a&b=c#d? <b>x</b>");
    expect(links()[0].getAttribute("href")).toBe("/search/?q=" + encodeURIComponent("a&b=c#d? <b>x</b>"));
    expect(status().querySelector("b")).toBeNull();
    type("x".repeat(201));
    expect(links()).toEqual([]);
    type("x".repeat(200));
    expect(links()).toHaveLength(1);
  });

  it("offers it for no words that have a class among them, and for a word still being typed", () => {
    type("pal crown");
    expect(links()).toEqual([]);
    type("shadow");
    expect(links()).toEqual([]);
    type("");
    expect(links()).toEqual([]);
    expect(status().textContent).toBe("");
  });

  it("does not offer it for an address that was pasted", () => {
    type("https://example.org/crown");
    expect(links()).toEqual([]);
    expect(status().textContent).toBe("This is an address, not classes. Open it in the address bar of your browser.");
  });
});
