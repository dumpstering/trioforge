// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// The words of the trio page that answer what players asked, as the page code runs them on the contract copy of the page and its data files (the scaffolding of tests-js/trio.test.mjs):
//
//   * the line by the build choice that points to Melee damage when the build shown scores no weapon damage or haste (a radio the build marks with `data-nomelee`), and goes when a build that does is shown;
//   * the line under the kit that points to the Upgrade section;
//   * the line about the backstab, for a trio with a Rogue (`data-piercing` on the page), drawn from the kit shown, whatever made it.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it } from "vitest";
import { drawPriorities } from "../pipeline/trioforge/site/static/priorities.js";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const CONTRACT = resolve(HERE, "../fixtures/site/contract");
const text = (name) => readFileSync(resolve(CONTRACT, name), "utf8");
const dataFile = (name) => JSON.parse(text(`data/${name}.json`));

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

afterEach(() => {
  document.body.innerHTML = "";
});

/** The page the build writes, changed by `shape` (a function of the document: what a build of another trio would have written), then started on the data files of the fixture (`shards` can change a file). */
function mount({ shape = () => {}, shards = (name, doc) => doc, search = "", hang = false } = {}) {
  document.body.innerHTML = text("trio-main.html");
  window.history.replaceState(null, "", `/trio/pal-mnk-ber/${search}`);
  shape(document);
  const calls = [];
  const fetch = async (url) => {
    calls.push(String(url));
    if (hang) return new Promise(() => {}); // (the data the address asks for is on its way: what the page shows until then is what it shows at its start)
    const name = String(url).replace("/data/pal-mnk-ber/", "").replace(".json", "");
    return { ok: true, status: 200, json: async () => shards(name, structuredClone(dataFile(name))) };
  };
  const app = initTrio({ document, window, fetch });
  return { app, calls };
}

function choose(selector) {
  const radio = $(selector);
  radio.checked = true;
  radio.dispatchEvent(new Event("change", { bubbles: true }));
}

// ---- the pointer to Melee damage -----------------------------------------------------------------------------------

const NO_MELEE = "This build scores no weapon damage or haste. For that, choose Melee damage.";
/** What the build writes for a trio whose default build scores no weapon damage: the mark on the radio of the build (here the contract's Tank stands in for it) and, by the hint, the line. */
const bakedNote = (doc) => {
  doc.querySelector("#role-tank").setAttribute("data-nomelee", "");
  const note = doc.createElement("p");
  note.className = "hint";
  note.id = "role-note";
  note.textContent = NO_MELEE;
  doc.querySelector("#role-hint").parentElement.after(note);
};

describe("the line that points to Melee damage", () => {
  it("is not in a page where no build is marked, and is not made", async () => {
    const { app } = mount();
    await app.whenIdle();
    expect($("#role-note")).toBeNull();
    choose("#role-melee");
    await app.whenIdle();
    expect($("#role-note")).toBeNull();
  });

  it("stays as the build wrote it for the build it opens on, and goes when a build that scores weapons is shown, and comes back with the build", async () => {
    const { app } = mount({ shape: bakedNote });
    await app.whenIdle();
    const note = $("#role-note");
    expect(note.textContent).toBe(NO_MELEE);
    expect($$("#role-note")).toHaveLength(1);
    expect(note.hidden).toBe(false);
    choose("#role-melee");
    await app.whenIdle();
    expect($("#role-note").hidden).toBe(true);
    expect($$("#role-note")).toHaveLength(1);
    choose("#role-tank");
    await app.whenIdle();
    expect($("#role-note").hidden).toBe(false);
    expect($("#role-note").textContent).toBe(NO_MELEE);
    expect($$("#role-note")).toHaveLength(1);
  });

  it("never points a build to itself: Melee damage marked and shown has no line", async () => {
    const { app } = mount({ shape: (doc) => doc.querySelector("#role-melee").setAttribute("data-nomelee", "") });
    await app.whenIdle();
    expect($("#role-note")).toBeNull(); // (the default build scores weapons)
    choose("#role-melee");
    await app.whenIdle();
    // the build shown is the one the line would point to
    expect($("#role-note") === null || $("#role-note").hidden).toBe(true);
  });

  it("is shown when the visitor chooses a marked build, sits by the build choice, says the label of the build the radio carries, and is plain text", async () => {
    const { app } = mount({
      shape: (doc) => {
        doc.querySelector("#role-tank").setAttribute("data-nomelee", "");
        doc.querySelector("#role-melee").dataset.label = "Melee <b>damage</b>";
      },
      search: "?role=melee",
    });
    await app.whenIdle();
    expect($("#role-note").hidden).toBe(true); // (the address asks for Melee damage: the build the page was made on has its line, which the view then takes out of sight)
    choose("#role-tank");
    await app.whenIdle();
    const note = $("#role-note");
    expect(note.textContent).toBe("This build scores no weapon damage or haste. For that, choose Melee <b>damage</b>.");
    expect(note.querySelector("b")).toBeNull();
    expect(note.classList.contains("hint")).toBe(true);
    expect(note.previousElementSibling).toBe($("#role-hint").parentElement);
    expect(note.hidden).toBe(false);
  });

  it("is there from the page's start for the build the address asks for, and not for the baked build it leaves, before the data arrives (so that it does not push the kit down when the view does)", () => {
    // a page that opens on Melee damage, with the Tank marked: no line is baked, and the address asks for the Tank
    const flagTank = (doc) => {
      doc.querySelector("#role-melee").checked = true;
      doc.querySelector("#role-tank").checked = false;
      doc.querySelector("#role-tank").setAttribute("data-nomelee", "");
    };
    mount({ shape: flagTank, search: "?role=tank", hang: true });
    expect($("#role-note").hidden).toBe(false);
    expect($("#role-note").textContent).toBe(NO_MELEE);
    document.body.innerHTML = "";
    // and the other way: the line is baked for the Tank, and the address asks for Melee damage
    mount({ shape: (doc) => bakedNote(doc), search: "?role=melee", hang: true });
    expect($("#role-note").hidden).toBe(true);
  });

  it("goes back with the build when the data the address asks for does not come: the page still shows the build it was made on", async () => {
    const flagTank = (doc) => {
      doc.querySelector("#role-melee").checked = true;
      doc.querySelector("#role-tank").checked = false;
      doc.querySelector("#role-tank").setAttribute("data-nomelee", "");
    };
    const failing = mount({
      shape: flagTank,
      search: "?role=tank",
      shards: () => {
        throw new TypeError("Failed to fetch");
      },
    });
    await failing.app.whenIdle();
    expect($("#role-melee").checked).toBe(true); // (the controls went back to the build shown)
    expect($("#role-note") === null || $("#role-note").hidden).toBe(true);
  });

  it("says nothing when the trio is not offered Melee damage, whatever build is shown", async () => {
    const { app } = mount({
      shape: (doc) => {
        bakedNote(doc);
        doc.querySelector("#role-melee").remove();
      },
    });
    await app.whenIdle();
    // the build wrote a line, so the page code, which finds nothing to point to, takes it away
    expect($("#role-note").hidden).toBe(true);
  });
});

// ---- the note about armor class and agility under the priorities -----------------------------------------------------------

describe("the note about armor class and agility", () => {
  const SENTENCE = "Armor class also counts the evasion that agility gives, so an item with negative agility can lose here even at Top.";

  function draw() {
    document.body.innerHTML = '<section class="controls"></section>';
    const controls = document.querySelector(".controls");
    const handle = drawPriorities(document, controls, { onChange: () => {}, onReset: () => {}, onRates: () => {}, onPreset: () => {} });
    const ac = $("#prio-ac");
    const note = $("#prio-ac-agility");
    return { handle, ac, note };
  }
  const pick = (select, value) => {
    select.value = value;
    select.dispatchEvent(new Event("change", { bubbles: true }));
  };

  it("says the sentence in plain words, with no dash in it, in a paragraph of the control that is out of sight until armor class is raised", () => {
    const { note } = draw();
    expect(note.tagName).toBe("P");
    expect(note.classList.contains("prio-note")).toBe(true);
    expect(note.textContent).toBe(SENTENCE);
    expect(note.textContent).not.toMatch(/[—–-]/);
    expect(note.hidden).toBe(true);
    expect(note.closest("#prio")).not.toBeNull();
  });

  it("shows when armor class is High or Top and goes when it is Normal, Low or Off, and the select is described by it only while it shows", () => {
    const { ac, note } = draw();
    expect(ac.hasAttribute("aria-describedby")).toBe(false);
    for (const raised of ["h", "t"]) {
      pick(ac, raised);
      expect(note.hidden, raised).toBe(false);
      expect(ac.getAttribute("aria-describedby")).toBe(note.id);
    }
    for (const lowered of ["n", "l", "0"]) {
      pick(ac, "h");
      pick(ac, lowered);
      expect(note.hidden, lowered).toBe(true);
      expect(ac.hasAttribute("aria-describedby"), lowered).toBe(false);
    }
  });

  it("follows a choice that comes from the address or the preset button (sync), not only a change of the select", () => {
    const { handle, note } = draw();
    handle.sync("nhnnnnnn");
    expect(note.hidden).toBe(false);
    handle.sync("tnnnnnnn");
    expect(note.hidden).toBe(true); // (hit points Top, armor class Normal)
    handle.sync("ntnnnnnn");
    expect(note.hidden).toBe(false);
    handle.sync("nnnnnnnn");
    expect(note.hidden).toBe(true);
  });

  it("is not shown for a build that does not weigh armor class (the select is off at Normal, with the note of its own), and the select keeps the description it had", () => {
    const { handle, ac, note } = draw();
    pick(ac, "t");
    handle.setCounted([true, false, true, true, true, true, true, true]);
    expect(ac.disabled).toBe(true);
    expect(ac.value).toBe("n");
    expect(note.hidden).toBe(true);
    expect(ac.getAttribute("aria-describedby")).toBe("prio-ac-note");
    handle.setCounted(null);
    expect(ac.hasAttribute("aria-describedby")).toBe(false);
  });

  it("is not shown for a build in which agility counts for nothing, whatever armor class is set to, and is shown again when a build in which it counts is", () => {
    const { handle, ac, note } = draw();
    handle.setAgility(false);
    for (const raised of ["h", "t"]) {
      pick(ac, raised);
      expect(note.hidden, raised).toBe(true);
      expect(ac.hasAttribute("aria-describedby"), raised).toBe(false);
    }
    handle.sync("nhnnnnnn");
    expect(note.hidden).toBe(true);
    handle.setAgility(true);
    expect(note.hidden).toBe(false);
    expect(ac.getAttribute("aria-describedby")).toBe(note.id);
    handle.setAgility(false);
    expect(note.hidden).toBe(true);
    expect(ac.hasAttribute("aria-describedby")).toBe(false);
  });

  it("counts agility until the page says otherwise (a page that never says has the note)", () => {
    const { ac, note } = draw();
    pick(ac, "h");
    expect(note.hidden).toBe(false);
  });
});

// ---- the line about the backstab ---------------------------------------------------------------------------------------------

describe("the line about the backstab", () => {
  const NONE = "Backstab: this kit has no piercing weapon that a Rogue can use. The game asks for one in the main hand, the off hand or an Any slot.";
  /** A shard that says which of its items are piercing weapons, by name (what the build writes for a trio with a Rogue: `piercing`, the places in `items` of the piercers). */
  const marks = (...names) => (_name, doc) => {
    doc.piercing = doc.items.flatMap((item, at) => (names.includes(item[1]) ? [at] : []));
    return doc;
  };
  const rogue = (value) => (doc) => doc.querySelector("#main").setAttribute("data-piercing", value);
  const line = () => $("#backstab");
  const said = () => (line() === null || line().hidden ? null : line().textContent);
  const pickTier = (value) => {
    $("#sw-tier").value = value;
    $("#sw-tier").dispatchEvent(new Event("change", { bubbles: true }));
  };

  it("is not on a page whose trio has no Rogue (no mark on the page), whatever the shards say", async () => {
    const { app } = mount({ shards: marks("Ferryman's Pike") });
    await app.whenIdle();
    expect(line()).toBeNull();
    pickTier("10");
    await app.whenIdle();
    expect(line()).toBeNull();
  });

  it("says, from the places the build marked, which hands or Any places of the baked kit hold a piercer, naming each", async () => {
    for (const [mark, words] of [
      ["20", "Backstab: Ferryman's Pike (main hand) is a piercer."],
      ["21", "Backstab: Pellbrook Mallet (off hand) is a piercer."],
      ["18", "Backstab: Signet of the Forgotten Court (Any slot 1) is a piercer."],
      ["21 20", "Backstab: Ferryman's Pike (main hand) and Pellbrook Mallet (off hand) are piercers."],
      ["20 21 18", "Backstab: Ferryman's Pike (main hand), Pellbrook Mallet (off hand) and Signet of the Forgotten Court (Any slot 1) are piercers."],
      ["", NONE],
    ]) {
      const { app } = mount({ shape: rogue(mark) });
      await app.whenIdle();
      expect(said(), mark).toBe(words);
      expect(line().classList.contains("hint"), mark).toBe(true);
      expect(line().previousElementSibling, mark).toBe($("#kit"));
      document.body.innerHTML = "";
    }
  });

  it("follows the kit a switch shows, from the piercers the shard names: any of the four places counts, the range does not, and an empty hand says nothing", async () => {
    const { app } = mount({ shape: rogue(""), shards: marks("Tinker's Awl", "<b>x</b>") });
    await app.whenIdle();
    expect(said()).toBe(NONE); // (the baked kit has no piercer: the marks of the shard are for the views it answers)
    pickTier("10");
    await app.whenIdle();
    expect(said()).toBe("Backstab: Tinker's Awl (main hand) is a piercer."); // (the bow in the range place is marked too, and is no piercer for the backstab; tier +10 plays the one-hander and the shield)
    choose("#setup-2h");
    await app.whenIdle();
    expect(said()).toBe(NONE); // (a two-hander and an empty off hand)
  });

  it("names a piercer in a main hand as plain text, never as markup", async () => {
    const renamed = (name, doc) => {
      const out = marks("Tinker's Awl")(name, doc);
      out.items = out.items.map((item) => (item[1] === "Tinker's Awl" ? [item[0], "<i>Awl</i>", ...item.slice(2)] : item));
      return out;
    };
    const { app } = mount({ shape: rogue(""), shards: renamed });
    await app.whenIdle();
    pickTier("10");
    await app.whenIdle();
    expect(said()).toBe("Backstab: <i>Awl</i> (main hand) is a piercer.");
    expect(line().querySelector("i")).toBeNull();
  });

  it("says nothing it cannot know: a shard that does not tell its piercers leaves the line out of sight", async () => {
    const { app } = mount({ shape: rogue("") });
    await app.whenIdle();
    expect(said()).toBe(NONE);
    pickTier("10");
    await app.whenIdle();
    expect(said()).toBeNull();
    expect(line().hidden).toBe(true);
  });

  it("draws the line from a kit that the optimizer worked out, by the mark of each of its items", async () => {
    const { app } = mount({ shape: rogue("") });
    await app.whenIdle();
    const item = (name, over = {}) => ({ key: "w1", name, rule: "drop", arrival: 4, source: "", evidence: "wiki", deity: [], haste: 0, icon: null, ...over });
    const kit = (hands) => Array.from({ length: 22 }, (_, at) => hands[at] ?? null);
    const draw = (hands) => app.drawSolved({ items: kit(hands), tier: 4, hasteAssumed: 30, value: 123, kind: "buffs" });
    expect(draw({ 20: item("Test Dirk", { pierce: true }), 21: item("Test Shield", { pierce: false }) })).toBe(true);
    expect(said()).toBe("Backstab: Test Dirk (main hand) is a piercer.");
    draw({ 20: item("Test Sword", { pierce: false }), 19: item("Test Stiletto", { pierce: true }) });
    expect(said()).toBe("Backstab: Test Stiletto (Any slot 2) is a piercer.");
    draw({ 20: item("Test Sword", { pierce: false }) });
    expect(said()).toBe(NONE);
    draw({ 20: item("Test Sword", { pierce: false }), 21: item("Unknown item") }); // (an item the table does not know has no mark)
    expect(said()).toBeNull();
  });
});

// ---- the line that points to the Upgrade section ------------------------------------------------------------------------------

describe("the line that points to the Upgrade section", () => {
  const WORDS = "Not there yet? Upgrade, below, works out your next pieces from what you own.";
  const pickTierTo = (value) => {
    $("#sw-tier").value = value;
    $("#sw-tier").dispatchEvent(new Event("change", { bubbles: true }));
  };

  it("is under the kit, in plain words, with the name of the section as the link to its heading", async () => {
    const { app } = mount();
    await app.whenIdle();
    const line = $("#upgrade-pointer");
    expect($$("#upgrade-pointer")).toHaveLength(1);
    expect(line.textContent).toBe(WORDS);
    expect(line.textContent).not.toMatch(/[—–]/);
    expect(line.tagName).toBe("P");
    expect(line.classList.contains("hint")).toBe(true);
    expect(line.previousElementSibling).toBe($("#kit"));
    const link = line.querySelector("a");
    expect(link.textContent).toBe("Upgrade");
    expect(link.getAttribute("href")).toBe("#upgrade-h");
    expect($("#upgrade-h").textContent).toBe("Upgrade from the gear you have"); // (the link goes to a heading the page has)
    expect(line.hidden).toBe(false);
  });

  it("is said once: the page says nothing else of it, and a change of view does not make another", async () => {
    const { app } = mount();
    await app.whenIdle();
    expect(document.body.textContent.split("works out your next pieces").length - 1).toBe(1);
    pickTierTo("10");
    await app.whenIdle();
    choose("#role-melee");
    await app.whenIdle();
    expect($$("#upgrade-pointer")).toHaveLength(1);
  });

  it("goes after the line about the backstab, so that the lines under the kit read: kit, backstab, upgrade", async () => {
    const { app } = mount({ shape: (doc) => doc.querySelector("#main").setAttribute("data-piercing", "") });
    await app.whenIdle();
    const siblings = [...$("#kit").parentElement.children];
    const at = siblings.indexOf($("#kit"));
    expect(siblings.slice(at, at + 3).map((node) => node.id)).toEqual(["kit", "backstab", "upgrade-pointer"]);
  });

  it("is not made for a page that has no Upgrade section to point to", async () => {
    const { app } = mount({ shape: (doc) => doc.querySelector("#upgrade-h")?.setAttribute("id", "other") });
    await app.whenIdle();
    expect($("#upgrade-pointer")).toBeNull();
  });
});
