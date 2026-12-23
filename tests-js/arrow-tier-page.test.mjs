// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// What the page says of the assumed arrow where it has the tier of the bow (the rule `archery.arrow`, `tier` "bow"): the note of the Bow setup names it at the tier of the view, with the damage it has there, and says
// one arrow is enough; the Upgrade section and the list of motes say the shot counts the arrow at the tier of the bow, and the last tier of the arrow is a step of its own. The page gives the arrow as data of its weapons
// section, "name|damage damage ..." from +0 up (an arrow counted at +0 at every tier is one number, and keeps the words it had: tests-js/ranged-arrow-page.test.mjs). The words equal view.py's (pipeline/tests/test_arrow_tier.py).

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";
import { addByName, equipStep, kitOf, mountAnswer } from "./upgrade-answer-helpers.mjs";
import { arrowOf, moteArrowWords, upgradeArrowWords } from "../pipeline/trioforge/site/static/ui/arrow-words.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const CONTRACT = resolve(HERE, "../fixtures/site/contract-ranged");
const SLUG = "pal-rng-ber";
const SHARDWING = [12, 13, 14, 15, 16, 18, 19, 20, 21, 22, 24, 25];
const text = (name) => readFileSync(resolve(CONTRACT, name), "utf8");
const dataFile = (name) => JSON.parse(text(`data/${name}.json`));
const $ = (selector) => document.querySelector(selector);
const WORDS = { "data-arrow": `Shardwing Arrow|${SHARDWING.join(" ")}`, "data-quiver": "Fleeting Quiver|15" };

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
  return { app, note: $(".bow-note") };
}

beforeEach(() => {
  document.body.innerHTML = "";
});

describe("the note of the Bow setup, where the arrow has the tier of the bow", () => {
  it("names the arrow at the tier of the view with its damage there, says one arrow is enough, and keeps the quiver's link and the tip", async () => {
    const { note } = await pickTheBow(WORDS);
    const [arrow, quiver, bow] = [...note.querySelectorAll("a")];
    expect(arrow.getAttribute("href")).toBe("/rules/#archery.arrow");
    const found = /^Shardwing Arrow at the bow's tier \((\d+) damage at \+(\d+)\)$/.exec(arrow.textContent);
    expect(found, arrow.textContent).not.toBeNull();
    expect(Number(found[1])).toBe(SHARDWING[Number(found[2])]);
    expect(quiver.textContent).toBe("Fleeting Quiver, cuts the bow's delay by 15%");
    expect(bow.textContent).toBe("How a bow is scored");
    const words = note.textContent.replace(/\s+/g, " ").trim();
    expect(words).toContain("; one arrow is enough, arrows are not used up. Fleeting Quiver, cuts the bow's delay by 15%");
    expect(words).toContain("Keep it in your first bag slot: only the first quiver counts.");
    expect(words).not.toContain("arrow damage is not counted");
  });

  it("is the old words for an arrow of one number", async () => {
    const { note } = await pickTheBow({ "data-arrow": "Shardwing Arrow|12", "data-quiver": "Fleeting Quiver|15" });
    expect(note.querySelector("a").textContent).toBe("Shardwing Arrow, 12 damage");
    expect(note.textContent).not.toContain("one arrow is enough");
  });
});

describe("the words of the Upgrade section and of the list of motes", () => {
  const page = (data) => {
    document.body.innerHTML = `<section id="weapons"${data === null ? "" : ` data-arrow="${data}"`}></section>`;
    return arrowOf(document);
  };

  it("read the arrow from the data of the weapons section: the name and the damage at each tier, or nothing for one number or none", () => {
    expect(page(`Shardwing Arrow|${SHARDWING.join(" ")}`)).toEqual({ name: "Shardwing Arrow", table: SHARDWING });
    expect(page("Shardwing Arrow|12")).toBeNull();
    expect(page(null)).toBeNull();
    expect(page("Shardwing Arrow|12 x 14")).toBeNull();
    expect(upgradeArrowWords(null, 10)).toBe("");
    expect(moteArrowWords(null)).toBe("");
  });

  it("say the shot counts the arrow at the tier of the bow, with the top tier's damage against the one at +0, and the arrow's own Void Fragment for the last tier", () => {
    const arrow = { name: "Shardwing Arrow", table: SHARDWING };
    expect(upgradeArrowWords(arrow, 10)).toBe(
      "The shot counts a Shardwing Arrow at the tier of your bow. If your arrow is lower, the shot is weaker than shown (at +11: 25 damage against 12 for an arrow at +0)." +
        " The arrow needs its own Void Fragment for the last tier; at +10 it has 24 damage and not 25.",
    );
    expect(upgradeArrowWords({ name: "Shardwing Arrow", table: SHARDWING.slice(0, 11) }, 10)).toBe(
      "The shot counts a Shardwing Arrow at the tier of your bow. If your arrow is lower, the shot is weaker than shown (at +10: 24 damage against 12 for an arrow at +0).",
    ); // (a world that tops out at +10 has no last tier of its own)
    expect(moteArrowWords(arrow)).toBe("A step on the bow counts the arrow at the bow's new tier. The arrow is an item of its own: bring it up with the bow. Its motes are not in this list.");
  });
});

describe("the Upgrade section", () => {
  const WORDS_AT_TOP =
    "The shot counts a Shardwing Arrow at the tier of your bow. If your arrow is lower, the shot is weaker than shown (at +11: 25 damage against 12 for an arrow at +0)." +
    " The arrow needs its own Void Fragment for the last tier; at +10 it has 24 damage and not 25.";

  async function owning(setup, arrow = `Shardwing Arrow|${SHARDWING.join(" ")}`) {
    const t = mountAnswer({ pauseMs: 0 });
    if (arrow !== null) document.getElementById("weapons").setAttribute("data-arrow", arrow);
    t.setView({ setup });
    addByName("tarn signet", "4");
    await vi.waitFor(() => expect(t.engine.runs).toHaveLength(1), { timeout: 5000, interval: 5 });
    t.engine.runs[0].onStep(equipStep({ kit: kitOf({ 11: "w80301@4" }) }));
    return t;
  }
  const note = () => document.getElementById("upgrade-arrow");

  it("says under the answer of a bow that the shot counts the arrow at the tier of the bow, and that its last tier needs its own fragment", async () => {
    await owning("ranged");
    expect(note().textContent).toBe(WORDS_AT_TOP);
    expect(note().hidden).toBe(false);
    expect(note().className).toBe("note");
  });

  it("says nothing under the answer of any other setup, nor where the page has no arrow with a table", async () => {
    await owning("dw");
    expect(note().hidden).toBe(true);
    expect(note().textContent).toBe("");
    document.body.innerHTML = "";
    await owning("ranged", "Shardwing Arrow|12");
    expect(note().hidden).toBe(true);
    document.body.innerHTML = "";
    await owning("ranged", null);
    expect(note().hidden).toBe(true);
  });
});
