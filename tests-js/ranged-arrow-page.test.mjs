// @vitest-environment jsdom
//
// The note of the Bow setup that the page code makes when a visitor first picks the bow, for a page whose results count an assumed arrow and a quiver: the build writes their
// names and numbers as data of the weapons section (`data-arrow`, `data-quiver`), and the note names both with a link to each rule, one seal for the pair, and the tip about the
// quiver, as the generator's markup does (pipeline/tests/test_archery_site.py holds the markup to the same words). A page with no such data says what it always said
// (tests-js/ranged-page.test.mjs). The baked page is the committed contract of the frozen world, with the two attributes added.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { beforeEach, describe, expect, it } from "vitest";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const CONTRACT = resolve(HERE, "../fixtures/site/contract-ranged");
const SLUG = "pal-rng-ber";
const text = (name) => readFileSync(resolve(CONTRACT, name), "utf8");
const dataFile = (name) => JSON.parse(text(`data/${name}.json`));
const $ = (selector) => document.querySelector(selector);

function mount(attributes) {
  document.body.innerHTML = text("trio-main.html");
  for (const [name, value] of Object.entries(attributes)) $("#weapons").setAttribute(name, value);
  window.history.replaceState(null, "", `/trio/${SLUG}/`);
  const fetch = async (url) => ({ ok: true, status: 200, json: async () => structuredClone(dataFile(String(url).replace(`/data/${SLUG}/`, "").replace(".json", ""))) });
  return initTrio({ document, window, fetch });
}

async function pickTheBow(attributes) {
  const app = mount(attributes);
  const radio = $("#role-ranged");
  radio.checked = true;
  radio.dispatchEvent(new Event("change", { bubbles: true }));
  await app.whenIdle();
  return $(".bow-note");
}

beforeEach(() => {
  document.body.innerHTML = "";
});

describe("the note of the bow setup that names the arrow and the quiver", () => {
  const WORDS = { "data-arrow": "Shardwing Arrow|12", "data-quiver": "Fleeting Quiver|15" };

  it("names both with a link to each rule, one seal for the pair, the tip, and the link of the bow with its own seal", async () => {
    const note = await pickTheBow(WORDS);
    const [arrow, quiver, bow] = [...note.querySelectorAll("a")];
    expect([arrow.getAttribute("href"), arrow.textContent]).toEqual(["/rules/#archery.arrow", "Shardwing Arrow, 12 damage"]);
    expect([quiver.getAttribute("href"), quiver.textContent]).toEqual(["/rules/#archery.quiver", "Fleeting Quiver, cuts the bow's delay by 15%"]);
    expect([bow.getAttribute("href"), bow.textContent]).toEqual(["/rules/#weapons.ranged_factor", "How a bow is scored"]);
    expect(quiver.nextElementSibling.classList.contains("seal")).toBe(true); // (one seal after the pair: the arrow link is followed by the quiver's)
    expect(arrow.nextElementSibling).toBe(quiver);
    expect(bow.nextElementSibling.classList.contains("seal")).toBe(true);
    expect(note.querySelectorAll(".seal")).toHaveLength(2);
    const seal = $("#weapons p.hint a").nextElementSibling.textContent;
    expect([...note.querySelectorAll(".seal")].map((node) => node.textContent)).toEqual([seal, seal]); // (the seal of the weapons rule, which a test of the generator holds equal to the weaker of the two)
    const words = note.textContent.replace(/\s+/g, " ").trim();
    expect(words.startsWith("In the Bow setup the range place holds a bow, scored on its shot per delay, with no main-hand bonus. The shot counts the assumed arrow and the quiver: Shardwing Arrow, 12 damage, Fleeting Quiver, cuts the bow's delay by 15%")).toBe(true);
    expect(words).toContain("Keep it in your first bag slot: only the first quiver counts.");
    expect(words).not.toContain("arrow damage is not counted");
    expect(words.indexOf("Keep it in your first bag slot")).toBeLessThan(words.indexOf("How a bow is scored"));
  });

  it("is the note of a page with no such data when only one of the two is there (the sentence names both or neither)", async () => {
    for (const only of [{ "data-arrow": "Shardwing Arrow|12" }, { "data-quiver": "Fleeting Quiver|15" }]) {
      const note = await pickTheBow(only);
      expect(note.textContent).toContain("arrow damage is not counted");
      expect(note.querySelectorAll("a")).toHaveLength(1);
    }
  });

  it("is made once, whatever the visitor does next", async () => {
    const app = mount(WORDS);
    for (const id of ["#role-ranged", "#role-tank", "#role-ranged"]) {
      const radio = $(id);
      radio.checked = true;
      radio.dispatchEvent(new Event("change", { bubbles: true }));
      await app.whenIdle();
    }
    expect(document.querySelectorAll(".bow-note")).toHaveLength(1);
    expect($(".bow-note").textContent).toContain("Fleeting Quiver, cuts the bow's delay by 15%");
  });
});
