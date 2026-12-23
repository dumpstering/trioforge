// @vitest-environment jsdom
//
// The weapons verdict and the caps strip of the answer on the trio page (static/weapons.js, static/ui/glance.js, static/ui/compare.js, started by static/trio.js), run in jsdom against the baked page of the
// contract (fixtures/site/contract/) and its data files. The page is baked with the verdict, the buttons and the strip of its default view, and loads no script of the block as it starts; the code of the block comes
// when the view changes (and says the verdict and the strip again, from the shard the view came from and the table and rows the page drew), or when "Compare the setups" is opened.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it, vi } from "vitest";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const CONTRACT = resolve(HERE, "../fixtures/site/contract");
const text = (name) => readFileSync(resolve(CONTRACT, name), "utf8");
const dataFile = (name) => JSON.parse(text(`data/${name}.json`));
const PAGE = text("trio-main.html");
const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => [...document.querySelectorAll(selector)];

/** What the page must say of the fixture's default view (Ogre, Tank, +4, dual wield: strict-own), worked out by hand from its three setups: 10,720 (dual wield), 10,634.5 (two-hander), 10,579.75 (1H + shield). */
const BAKED = "Dual wield is best here: 0.8% ahead of a two-hander and 1.3% ahead of a one-hander and shield in kit value.";
const BAKED_NAMES = "Showing dual wield: Ferryman's Pike and Pellbrook Mallet.";
const MELEE_TIE = "A two-hander and dual wield are as good as each other here: within half a percent in kit value.";
const TIER_ZERO = "Dual wield is best here: 1.0% ahead of a two-hander and 1.6% ahead of a one-hander and shield in kit value."; // (tier +0: 9,000, 8,914.5 and 8,859.75)

/** The fetch of the page's data files, with the files in `gates` (a name to a promise) held back until the promise is kept. */
function makeFetch(calls, gates = {}) {
  return async (url) => {
    calls.push(String(url));
    const name = String(url).replace("/data/pal-mnk-ber/", "").replace(".json", "");
    if (gates[name]) await gates[name];
    return { ok: true, status: 200, json: async () => structuredClone(dataFile(name)) };
  };
}

/** The page, started and settled. Nothing of the block's code is loaded by the start: `loadGlance` and `loadCompare` may be given to see that. */
async function mount({ search = "", loadCompare, loadGlance, gates } = {}) {
  document.body.innerHTML = PAGE;
  document.documentElement.removeAttribute("data-spoil");
  window.history.replaceState(null, "", `/trio/pal-mnk-ber/${search}`);
  const calls = [];
  const more = { ...(loadCompare === undefined ? {} : { loadCompare }), ...(loadGlance === undefined ? {} : { loadGlance }) };
  const app = initTrio({ document, window, fetch: makeFetch(calls, gates), ...more });
  await app.whenIdle();
  return { app, calls };
}

const choose = (selector) => {
  const radio = $(selector);
  radio.checked = true;
  radio.dispatchEvent(new Event("change", { bubbles: true }));
};
const click = (node) => node.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
const verdict = () => $('#verdict [data-f="verdict"]').textContent;
const names = () => $('#verdict [data-f="verdict-weapons"]').textContent;
const switches = () => $$("#glance-actions .setup-switch");
const compareChunk = () => vi.fn(() => import("../pipeline/trioforge/site/static/ui/compare.js"));
const glanceChunk = () => vi.fn(() => import("../pipeline/trioforge/site/static/ui/glance.js"));

// the chips of the strip: a list item whose class is its state, with a link (the name and figure, the state and what goes with it) and the link to the rule
const chips = () => $$("#caps .caps-list > li");
const chipOf = (label) => chips().find((li) => li.querySelector("a > span:first-child > strong").textContent === label);
const nameOf = (li) => li.querySelector("a > span:first-child > strong").textContent;
const figureOf = (li) => li.querySelector("a > span:first-child > span").textContent;
const stateOf = (li) => li.querySelector("a > span:last-child > strong").textContent;
const ruleOf = (li) => li.querySelector("a + a");
const LABELS = ["Haste", "Armour class", "Resists", "HP regen", "Mana regen", "Endurance regen"];

/** The shape of an element as a reader of the page gets it: tags, attributes (but those the spoiler filter's code is the one to say) and words, with the runs of space as one and the space between blocks gone. */
function shape(node) {
  if (node.nodeType === 3) return node.textContent.replace(/\s+/g, " ").trim() === "" ? "" : node.textContent.replace(/\s+/g, " ");
  const attrs = [...node.attributes]
    .filter((attribute) => !/^data-(item|new|stale)/.test(attribute.name))
    .map((attribute) => `${attribute.name}=${attribute.value}`)
    .sort()
    .join(" ");
  return `<${node.tagName.toLowerCase()} ${attrs}>${[...node.childNodes].map(shape).join("")}</>`;
}

// ---- the baked page --------------------------------------------------------------------------------------------------------------

describe("the baked page", () => {
  it("has the block in the answer, above its table in the page, with every word of it in the markup", () => {
    document.body.innerHTML = PAGE;
    const glance = $("#glance");
    expect(glance.tagName).toBe("DIV");
    expect(glance.getAttribute("role")).toBe("region");
    expect(glance.getAttribute("aria-label")).toBe("Weapons and caps at a glance");
    expect(glance.parentElement).toBe($('section.answer[aria-labelledby="wear-h"]'));
    expect(glance.compareDocumentPosition($("#kit")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(verdict()).toBe(BAKED);
    expect(names()).toBe(BAKED_NAMES);
    expect(switches().map((button) => [button.getAttribute("data-setup"), button.textContent])).toEqual([
      ["1h-shield", "Show 1H + shield"],
      ["2h", "Show two-hander"],
    ]);
    expect($("#glance-actions").getAttribute("role")).toBe("group");
    expect($("#glance-actions").getAttribute("aria-label")).toBe("Weapon setups");
    expect($("#compare-toggle").textContent).toBe("Compare the setups");
    expect($("#compare-toggle").getAttribute("aria-label")).toBe("Compare the setups");
    expect($("#compare").hidden).toBe(true);
    expect(chips().map(nameOf)).toEqual(LABELS);
    expect($("#caps-toggle").textContent).toMatch(/^Caps: haste \w+, AC \w+, resists \w+, regen \w+$/);
    expect($("#caps .caps-key").textContent.length).toBeGreaterThan(50);
  });

  it("loads no script of the block and asks for no data as it starts: a page that is opened and read costs none of it", async () => {
    const loadGlance = glanceChunk();
    const loadCompare = compareChunk();
    const { calls } = await mount({ loadGlance, loadCompare });
    expect(loadGlance).not.toHaveBeenCalled();
    expect(loadCompare).not.toHaveBeenCalled();
    expect(calls).toEqual([]);
    // the buttons it is made with, and the line of the strip, work with no more than the page script
    const toggle = $("#caps-toggle");
    click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect($("#caps").hasAttribute("data-open")).toBe(true);
    click(toggle);
    expect($("#caps").hasAttribute("data-open")).toBe(false);
    expect(loadGlance).not.toHaveBeenCalled();
  });

  it.each([
    ["a switch of the build", "?role=melee"],
    ["a switch of the tier", "?tier=0"],
    ["a switch of the weapons", "?setup=2h"],
    ["another set of buffs", "?buffs=group"],
  ])("loads the code of the block once when the address asks for another view than the page's own: %s", async (_, search) => {
    const loadGlance = glanceChunk();
    await mount({ search, loadGlance });
    expect(loadGlance).toHaveBeenCalledTimes(1);
  });

  it("loads it when a switch changes the view, once, and the words are then the code's own", async () => {
    const loadGlance = glanceChunk();
    const { app } = await mount({ loadGlance });
    choose("#role-melee");
    await app.whenIdle();
    expect(loadGlance).toHaveBeenCalledTimes(1);
    choose("#role-tank");
    await app.whenIdle();
    expect(loadGlance).toHaveBeenCalledTimes(1);
  });

  it("says, from the code, what the page is baked with: the markup of the block for the default view is the markup the code draws for it", async () => {
    await mount();
    const baked = shape($("#glance"));
    const { app } = await mount();
    choose("#role-melee");
    await app.whenIdle();
    expect(shape($("#glance"))).not.toBe(baked); // (another build says other words)
    choose("#role-tank");
    await app.whenIdle();
    expect(app.displayed.setup).toBe("dw");
    expect(shape($("#glance"))).toBe(baked);
  });

  it("keeps the words of the first view out of sight, with their room, when a view is drawn before the code of the block has come, and draws the view when it does", async () => {
    let release;
    const gate = new Promise((go) => {
      release = go;
    });
    const loadGlance = () => gate.then(() => import("../pipeline/trioforge/site/static/ui/glance.js"));
    document.body.innerHTML = PAGE;
    window.history.replaceState(null, "", "/trio/pal-mnk-ber/");
    const app = initTrio({ document, window, fetch: makeFetch([]), loadGlance });
    choose("#role-melee");
    await new Promise((go) => setTimeout(go, 50));
    expect($("#glance").hasAttribute("data-stale")).toBe(true);
    release();
    await app.whenIdle();
    expect($("#glance").hasAttribute("data-stale")).toBe(false);
    expect(verdict()).toBe(MELEE_TIE);
  });

  it("gives the words of the first view up when the code of the block cannot be had, and does not say words of another view", async () => {
    const loadGlance = vi.fn(() => Promise.reject(new Error("chunk")));
    document.body.innerHTML = PAGE;
    window.history.replaceState(null, "", "/trio/pal-mnk-ber/");
    const app = initTrio({ document, window, fetch: makeFetch([]), loadGlance });
    choose("#role-melee");
    await app.whenIdle();
    expect($("#glance").hasAttribute("data-failed")).toBe(true);
    expect($("#glance").hasAttribute("data-stale")).toBe(true); // (the stylesheet takes the block out of sight for good)
  });
});

describe("when the code of the block cannot be had", () => {
  it("says so where a press of Compare the setups would have opened it, and leaves the button as it was", async () => {
    const loadGlance = vi.fn(() => Promise.reject(new Error("chunk")));
    const { app } = await mount({ loadGlance });
    click($("#compare-toggle"));
    await app.whenIdle();
    expect($("#announce").textContent).toBe("Couldn't load the comparison. Reload the page to try again.");
    expect($("#compare-toggle").getAttribute("aria-expanded")).toBe("false");
    expect($("#compare").hidden).toBe(true);
  });

  it("takes the words of the block back when the next view's code comes", async () => {
    let fail = true;
    const loadGlance = vi.fn(() => (fail ? Promise.reject(new Error("chunk")) : import("../pipeline/trioforge/site/static/ui/glance.js")));
    const { app } = await mount({ loadGlance });
    choose("#role-melee");
    await app.whenIdle();
    expect($("#glance").hasAttribute("data-failed")).toBe(true);
    fail = false;
    choose("#role-tank");
    await app.whenIdle();
    expect($("#glance").hasAttribute("data-failed")).toBe(false);
    expect($("#glance").hasAttribute("data-stale")).toBe(false);
    expect(verdict()).toBe(BAKED);
  });
});

// ---- the verdict where the weapons are chosen ----------------------------------------------------------------------------------------

describe("the sentence of the verdict in the Change panel", () => {
  const mirror = () => $("#assume-weapons .verdict-mirror");

  it("is made from the sentence the page is baked with, directly under the name of the Weapons choice, and asks for nothing", async () => {
    const loadGlance = glanceChunk();
    const { calls } = await mount({ loadGlance });
    expect(mirror()).not.toBeNull();
    expect(mirror().previousElementSibling.tagName).toBe("LEGEND");
    expect(mirror().closest("fieldset").querySelector("legend").textContent).toBe("Weapons");
    expect(mirror().textContent).toBe(BAKED);
    expect(mirror().textContent).toBe(verdict());
    expect(loadGlance).not.toHaveBeenCalled(); // (a copy of the page's words: no script, no request)
    expect(calls).toEqual([]);
    expect($$('[data-f="verdict"]')).toHaveLength(1); // (the page's own names for its fields are those of the block alone)
  });

  it("says what the block says for the view shown: the default, a setup that is chosen, another tier, and a build with one setup", async () => {
    const { app } = await mount();
    expect(mirror().textContent).toBe(verdict());
    click(switches().find((button) => button.getAttribute("data-setup") === "2h"));
    await app.whenIdle();
    expect(app.displayed.setup).toBe("2h");
    expect(mirror().textContent).toBe(verdict());
    expect(mirror().textContent).toBe(BAKED);
    const tier = $("#sw-tier");
    tier.value = "0";
    tier.dispatchEvent(new Event("change", { bubbles: true }));
    await app.whenIdle();
    expect(mirror().textContent).toBe(TIER_ZERO);
    expect(mirror().textContent).toBe(verdict());
    choose("#role-melee");
    await app.whenIdle();
    expect(mirror().textContent).toBe(verdict());
    expect(mirror().textContent).toMatch(/^A two-hander is best here: /); // (the tier is +0 still: a gap of half a percent is one)
    // a build with one setup
    const view = app.shown;
    app.glance.paint({ ...view, offered: [view.scenario.setup] });
    expect(verdict()).toMatch(/^This build has one weapon setup: /);
    expect(mirror().textContent).toBe(verdict());
  });

  it("keeps out of sight with the block while the code of the block has not come for a view", async () => {
    let release;
    const gate = new Promise((go) => {
      release = go;
    });
    document.body.innerHTML = PAGE;
    window.history.replaceState(null, "", "/trio/pal-mnk-ber/");
    const app = initTrio({ document, window, fetch: makeFetch([]), loadGlance: () => gate.then(() => import("../pipeline/trioforge/site/static/ui/glance.js")) });
    choose("#role-melee");
    await new Promise((go) => setTimeout(go, 50));
    expect(mirror().hasAttribute("data-stale")).toBe(true);
    release();
    await app.whenIdle();
    expect(mirror().hasAttribute("data-stale")).toBe(false);
    expect(mirror().textContent).toBe(MELEE_TIE);
  });
});

// ---- the strip -------------------------------------------------------------------------------------------------------------------

/** The totals table as a reader sees it: for each field, the figure, the cap's first figure and the link of the rule. */
function table() {
  const out = {};
  for (const cell of $$('#totals [data-f^="t-"]')) {
    const row = cell.closest("tr");
    const tds = row.querySelectorAll("td");
    out[cell.getAttribute("data-f").slice(2)] = {
      label: row.querySelector("th").textContent.trim(),
      value: cell.textContent.trim(),
      cap: /^\s*(\d[\d,]*%?)/.exec(tds[1].textContent)?.[1] ?? null,
      href: tds[2].querySelector('a[href^="/rules/#"]')?.getAttribute("href"),
      open: row.querySelector(".open-test")?.textContent ?? null,
    };
  }
  return out;
}
const number = (shown) => Number(shown.replace(/[,%]/g, "").replace("−", "-"));
const wordsOf = (value, cap) => (value < cap ? "under" : value === cap ? "at" : "over");

/** The page after a switch has made it load the code of the block: the strip is then the code's. */
async function woken() {
  const { app, calls } = await mount();
  choose("#role-melee");
  await app.whenIdle();
  choose("#role-tank");
  await app.whenIdle();
  return { app, calls };
}

describe("the caps strip", () => {
  it("is in the page with a chip for the haste, the armour class, the resists and each regeneration, and a folded line for a phone", async () => {
    await mount();
    const toggle = $("#caps-toggle");
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(toggle.getAttribute("aria-controls")).toBe("caps-body");
    expect($("#caps-body > ul.caps-list")).not.toBeNull();
    expect($("#caps .caps-list").getAttribute("data-rules")).toBe([...new Set(chips().map((li) => li.querySelector("a + a").getAttribute("href").replace("/rules/#", "")))].join(" ")); // (the rules the figures follow, once each)
    expect(chips().map(nameOf)).toEqual(LABELS);
  });

  it("says the figure and the cap of the totals table, the state they stand in, and links the table and the rule of the row", async () => {
    await mount();
    const t = table();
    for (const [label, id] of [["Haste", "haste"], ["Armour class", "ac"]]) {
      const row = t[id];
      expect(figureOf(chipOf(label)), id).toBe(`${row.value} of ${row.cap}`);
      expect(chipOf(label).querySelector("a").getAttribute("href"), id).toBe("#totals");
      expect(ruleOf(chipOf(label)).getAttribute("href"), id).toBe(row.href);
      expect(ruleOf(chipOf(label)).getAttribute("aria-label")).toMatch(/^Rule: .+/);
    }
    // the fixture's kit is dual wield: no shield, so the cap of the armour class is the softcap and the figure is held to it
    expect(chipOf("Armour class").className).toBe(wordsOf(number(t.ac.value), number(t.ac.cap)));
    expect(chipOf("Haste").className).toBe(wordsOf(number(t.haste.value), number(t.haste.cap)));
    // the haste of the best worn item is said beside the haste that counts where the two differ: the rows of Wear this say it
    const worn = Math.max(0, ...$$("#kit-body .kit-haste").filter((one) => !one.hidden).map((one) => Number(/[0-9]+/.exec(one.textContent)[0])));
    const counted = number(t.haste.value);
    expect(chipOf("Haste").querySelector(".cap-worn")?.textContent ?? null).toBe(worn > 0 && worn !== counted ? `best worn item ${worn}%` : null);
    // the resists: the lowest and the highest of the five, as the table says them
    const five = ["mr", "fr", "cr", "dr", "pr"].map((field) => number(t[field].value));
    expect(figureOf(chipOf("Resists"))).toBe(`${Math.min(...five).toLocaleString("en-US")} to ${Math.max(...five).toLocaleString("en-US")} of ${t.mr.cap}`);
    expect(chipOf("Resists").className).toBe(wordsOf(Math.min(...five), number(t.mr.cap)));
  });

  it("says the gear's regeneration and its cap, and the state of the gear alone: a buff on top of it is not over the cap", async () => {
    await mount();
    const t = table();
    // the fixture's items give no regeneration: the gear is 0 of each cap, whatever the buffs add to the total
    for (const [label, id] of [["HP regen", "hpreg"], ["Mana regen", "manareg"], ["Endurance regen", "endreg"]]) {
      expect(figureOf(chipOf(label)), id).toBe(`gear 0 of ${t[id].cap}`);
      expect(chipOf(label).className, id).toBe("under");
      expect(ruleOf(chipOf(label)).getAttribute("href"), id).toBe(t[id].href);
    }
  });

  it("marks a cap that the rules call open with the open test of the table, and the key says it is not settled", async () => {
    await mount();
    const open = table().hpreg.open;
    expect(open, "the fixture's regeneration cap is an open rule").toMatch(/^open test /);
    for (const label of ["HP regen", "Mana regen", "Endurance regen"]) expect(chipOf(label).querySelector(".open-test").textContent, label).toBe(open);
    expect(chipOf("Haste").querySelector(".open-test")).toBeNull();
    expect($("#caps .caps-key").textContent).toContain("An open test is not settled.");
  });

  it("has a key that says what the states mean for the kinds of cap it shows, and says no more", async () => {
    await mount();
    const key = $("#caps .caps-key").textContent;
    expect(key).toContain("At the cap, more haste or resistance adds nothing.");
    expect(key).toContain("Armour class counts in full up to the softcap plus the armour class of a shield, and past that at a reduced rate.");
    expect(key).toContain("A regeneration cap is on the gear alone; buffs add on top of it.");
  });

  it("follows the table: another view's totals are the strip's numbers, in the same breath", async () => {
    const { app } = await mount();
    choose("#role-melee");
    await app.whenIdle();
    const t = table();
    expect(figureOf(chipOf("Haste"))).toBe(`${t.haste.value} of ${t.haste.cap}`);
    expect(figureOf(chipOf("Armour class"))).toBe(`${t.ac.value} of ${t.ac.cap}`); // (a two-hander wears no shield: the cap is the softcap)
  });

  it("says that the haste is not scored for a build that scores none (its radio is marked), and not for one that does", async () => {
    const { app } = await mount();
    expect(chipOf("Haste").className).not.toBe("unscored");
    $("#role-melee").setAttribute("data-nomelee", ""); // (the build writes the mark from the rules: the fixture's builds score weapons)
    choose("#role-melee");
    await app.whenIdle();
    expect(chipOf("Haste").className).toBe("unscored");
    expect(stateOf(chipOf("Haste"))).toBe("Not scored in this build");
    expect($("#caps-toggle").textContent).toContain("haste not scored");
    expect(figureOf(chipOf("Haste"))).toBe(`${table().haste.value} of ${table().haste.cap}`); // (the figure is the table's all the same)
    expect(verdict()).toContain("This build scores no weapon damage or haste, so only the stats on the items count.");
  });

  it("opens and closes its chips behind the folded line", async () => {
    await woken();
    const toggle = $("#caps-toggle");
    click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect($("#caps").hasAttribute("data-open")).toBe(true);
    click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect($("#caps").hasAttribute("data-open")).toBe(false);
  });

  describe("said from the rows the page drew", () => {
    it("holds a regeneration to the gear of the rows: a total over the cap with the gear under it is under", async () => {
      const { app } = await woken();
      const stats = $$("#kit-body [data-f=stats]");
      stats[0].textContent = "HP regen +12, Mana regen +15, Weight 1.0";
      stats[1].textContent = "HP regen +41, End regen +3, Weight 1.0";
      document.querySelector('[data-f="t-hpreg"]').textContent = "34"; // (a buff's 4 over a gear that is at its cap of 30: the total is over 30 and the gear is not over it)
      app.glance.caps();
      expect(figureOf(chipOf("HP regen"))).toBe("gear 53 of 30");
      expect(chipOf("HP regen").className).toBe("over");
      expect(figureOf(chipOf("Mana regen"))).toBe("gear 15 of 15");
      expect(chipOf("Mana regen").className).toBe("at");
      expect(chipOf("Endurance regen").className).toBe("under");
      stats[1].textContent = "End regen +3, Weight 1.0";
      app.glance.caps();
      expect(figureOf(chipOf("HP regen"))).toBe("gear 12 of 30");
      expect(chipOf("HP regen").className).toBe("under");
      expect($("#caps-toggle").textContent).toBe("Caps: haste under, AC over, resists under, regen mixed");
    });

    it("says no state, with the figure and the gear cap, where a row has no figures to add up", async () => {
      const { app } = await woken();
      $$("#kit-body [data-f=stats]")[2].textContent = "Its stats at this tier are on the page of the item.";
      document.querySelector('[data-f="t-hpreg"]').textContent = "54";
      app.glance.caps();
      expect(chipOf("HP regen").className).toBe("plain");
      expect(figureOf(chipOf("HP regen"))).toBe("54");
      expect(stateOf(chipOf("HP regen"))).toBe("Gear cap 30");
      expect($("#caps-toggle").textContent).not.toContain("regen");
    });

    it("holds the armour class to the softcap and the shield's own armour class, for a kit with a shield", async () => {
      const { app } = await mount();
      choose("#setup-1h-shield");
      await app.whenIdle();
      expect(app.displayed.setup).toBe("1h-shield");
      const total = document.querySelector('[data-f="t-ac"]');
      const softcap = number(table().ac.cap);
      $$("#kit-body [data-f=stats]")[21].textContent = "AC +35, STA +5, Weight 4.5";
      total.textContent = String(softcap + 25); // (between the softcap and the softcap and the shield's 35: a kit the model counts at the full rate)
      app.glance.caps();
      const ac = chipOf("Armour class");
      expect(ac.className).toBe("under");
      expect(stateOf(ac)).toBe("Under the softcap");
      expect(figureOf(ac)).toBe(`${softcap + 25} of ${softcap + 35}`);
      expect(ac.querySelector(".cap-note").textContent).toBe(`softcap ${softcap} and the shield's 35`);
      total.textContent = String(softcap + 35);
      app.glance.caps();
      expect(chipOf("Armour class").className).toBe("at");
      total.textContent = String(softcap + 36);
      app.glance.caps();
      expect(chipOf("Armour class").className).toBe("over");
      expect($("#caps-toggle").textContent).toContain("AC over");
    });

    it("says the haste of the best worn item beside the haste that counts, and names that item for the spoiler filter, so that the note is hidden with the item", async () => {
      const { app } = await woken();
      const rows = $$("#kit-body tr");
      const chip = rows[3].querySelector(".kit-haste") ?? Object.assign(document.createElement("span"), { className: "kit-haste" });
      chip.textContent = "Haste 70%";
      chip.hidden = false;
      if (!chip.parentElement) rows[3].querySelector("td").append(chip);
      rows[3].setAttribute("data-item-row", "w4242");
      document.querySelector('[data-f="t-haste"]').textContent = "57%";
      app.glance.caps();
      const worn = chipOf("Haste").querySelector(".cap-worn");
      expect(worn.textContent).toBe("best worn item 70%");
      expect(worn.getAttribute("data-item-also")).toBe("w4242"); // (the filter hides what carries the key of a new item, and shows it with the item)
      // a chip of a row the filter has hidden is not one a visitor can read: it does not make the note
      chip.hidden = true;
      app.glance.caps();
      expect(chipOf("Haste").querySelector(".cap-worn")?.textContent ?? "").not.toBe("best worn item 70%");
    });
  });
});

// ---- the control and the new verdict ----------------------------------------------------------------------------------------------

describe("the verdict follows the view and switches the weapons", () => {
  it("switches the setup through the page's own control: the radio is chosen, the table and the address follow, and the verdict says the new setup", async () => {
    const { app, calls } = await mount();
    click(switches().find((button) => button.getAttribute("data-setup") === "2h"));
    await app.whenIdle();
    expect($("#setup-2h").checked).toBe(true);
    expect($('[data-f="v-setup"]').textContent).toBe("Two-hander");
    expect(window.location.search).toContain("setup=2h");
    expect(calls).toEqual(["/data/pal-mnk-ber/strict-own.json"]);
    expect(verdict()).toBe(BAKED); // (the best is the same: it is only the setup shown that changed)
    expect(names()).toBe("Showing a two-hander (dual wield is 0.8% ahead): Gristmill Maul.");
    expect($('[data-f="w-main"]').textContent).toBe("Gristmill Maul"); // (the line says what the Weapons section says)
    expect(switches().map((button) => [button.getAttribute("data-setup"), button.textContent])).toEqual([
      ["1h-shield", "Show 1H + shield"],
      ["dw", "Show dual wield"],
    ]);
  });

  it("keeps the focus on the button that was pressed, which now names the setup that was left", async () => {
    const { app } = await mount();
    const second = switches()[1];
    second.focus();
    click(second);
    await app.whenIdle();
    expect(document.activeElement).toBe(switches()[1]);
    expect(switches()[1].getAttribute("data-setup")).toBe("dw");
  });

  it("says the tie of a build whose setups are as good as each other", async () => {
    const { app } = await mount();
    choose("#role-melee");
    await app.whenIdle();
    expect(verdict()).toBe(MELEE_TIE);
    expect(switches().map((button) => button.getAttribute("data-setup"))).toEqual(["dw"]); // (the two-hander is shown)
  });

  it("says it again for the tier, from the shard it has", async () => {
    const { app } = await mount();
    const tier = $("#sw-tier");
    tier.value = "0";
    tier.dispatchEvent(new Event("change", { bubbles: true }));
    await app.whenIdle();
    expect(verdict()).toBe(TIER_ZERO);
  });

  it("marks the line that names the weapons with their keys, for the spoiler filter, and the sentence with none", async () => {
    const { app } = await mount();
    click(switches()[1]);
    await app.whenIdle();
    expect($('#verdict [data-f="verdict-weapons"]').getAttribute("data-item")).toMatch(/^w\d+( w\d+)?$/);
    expect($('#verdict [data-f="verdict"]').hasAttribute("data-item")).toBe(false);
  });

  it("names the page's own setup as best, and says in a second sentence that another has the higher kit value", async () => {
    const { app } = await mount();
    choose("#role-melee");
    await app.whenIdle();
    const view = app.shown;
    // the shard of the page with dual wield's kit worth a tenth more than the two-hander's: the page still opens on the two-hander (what the page opens on is the data's choice, never the code's)
    const real = view.shard;
    const two = real.scenario(view.scenario.race, view.scenario.role, view.scenario.tier, "2h").value;
    const fake = { ...real, scenario: (race, role, tier, setup) => { const found = real.scenario(race, role, tier, setup); return found && setup === "dw" ? { ...found, value: two * 1.1 } : found; } };
    app.glance.paint({ ...view, shard: fake, best: "2h" });
    expect(verdict()).toBe("A two-hander is best here. Dual wield scores 10.0% higher in kit value, but the page opens on a two-hander.");
    expect(names()).toBe(`Showing a two-hander: ${view.scenario.kit[20].name}.`);
  });

  it("says that the table holds the precomputed answer where the settings are not one that a shard answers", async () => {
    const stub = { initWeights: () => ({ sync() {}, settle() {}, cancel() {}, release() {}, ratesChanged() {}, hasOwn: () => false, text: () => "custom", counted: () => null, loadOwn: async () => {} }) };
    document.body.innerHTML = PAGE;
    window.history.replaceState(null, "", "/trio/pal-mnk-ber/");
    const app = initTrio({ document, window, fetch: makeFetch([]), loadWeights: async () => stub });
    await app.whenIdle();
    choose("#buffs-group");
    $("#buffs-ench").checked = true;
    $("#buffs-ench").dispatchEvent(new Event("change", { bubbles: true }));
    await app.whenIdle();
    expect(names()).toMatch(/This is the precomputed answer, not for your settings\.$/);
  });

  it("closes the comparison with the buttons when the build has only one setup", async () => {
    const { app } = await mount({ loadCompare: compareChunk() });
    choose("#role-melee");
    await app.whenIdle();
    click($("#compare-toggle"));
    await app.whenIdle();
    expect($("#compare-toggle").getAttribute("aria-expanded")).toBe("true");
    const view = app.shown;
    app.displayed = { ...app.displayed, offered: [view.scenario.setup] };
    app.glance.paint({ ...view, offered: [view.scenario.setup] });
    expect($("#glance-actions").hidden).toBe(true);
    expect($("#compare").hidden).toBe(true);
    expect($("#compare-toggle").getAttribute("aria-expanded")).toBe("false");
  });
});

// ---- compare the setups -----------------------------------------------------------------------------------------------------------

describe("Compare the setups", () => {
  it("is a button that asks for nothing until it is pressed: no code, no data file", async () => {
    const loadCompare = compareChunk();
    const loadGlance = glanceChunk();
    const { calls } = await mount({ loadCompare, loadGlance });
    const toggle = $("#compare-toggle");
    expect(toggle.textContent).toBe("Compare the setups");
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    expect(toggle.getAttribute("aria-controls")).toBe("compare");
    expect($("#compare").hidden).toBe(true);
    expect(loadCompare).not.toHaveBeenCalled();
    expect(loadGlance).not.toHaveBeenCalled();
    expect(calls).toEqual([]);
  });

  it("loads its code and the shard of the view when it is pressed, and draws a row for each setup of the build", async () => {
    const loadCompare = compareChunk();
    const { app, calls } = await mount({ loadCompare });
    click($("#compare-toggle"));
    await app.whenIdle();
    expect(loadCompare).toHaveBeenCalledTimes(1);
    expect(calls).toEqual(["/data/pal-mnk-ber/strict-own.json"]);
    expect($("#compare-toggle").getAttribute("aria-expanded")).toBe("true");
    expect($("#compare").hidden).toBe(false);
    const rows = $$("#compare tbody tr");
    expect(rows.map((row) => row.querySelector("th").textContent)).toEqual(["Dual wield", "Two-hander", "1H + shield"]); // (the page's own first, then by value)
    const cell = (row, at) => row.querySelectorAll("td")[at].textContent;
    expect(cell(rows[1], 1)).toBe("10,635"); // the kit value, whole
    expect(cell(rows[0], 1)).toBe("10,720");
    expect(cell(rows[0], 2)).toBe("—");
    expect(cell(rows[1], 2)).toBe("−85 (0.8% behind)"); // 10,635 (10,634.5) against 10,720
    expect(cell(rows[2], 2)).toBe("−140 (1.3% behind)");
    expect(cell(rows[0], 3)).toBe("57%"); // the haste the kit counts (the totals table's: the weapons are scored at 66%)
    expect(cell(rows[0], 0)).toBe("Ferryman's Pike and Pellbrook Mallet");
    expect(cell(rows[0], 4)).toBe("None: this is the best kit"); // (nothing to differ from)
    expect(cell(rows[1], 4)).toContain("Main hand: Gristmill Maul");
    expect(cell(rows[1], 4)).toContain("Off hand: empty");
    expect($("#compare caption").textContent).toBe("Weapon setups for Ogre · Tank · +4, best first");
    expect(rows[0].getAttribute("aria-current")).toBe("true"); // (the row of the setup shown)
  });

  it("has the roles of a table, as the kit's and the totals' have, for a reader that is told no table on a phone", async () => {
    const { app } = await mount({ loadCompare: compareChunk() });
    click($("#compare-toggle"));
    await app.whenIdle();
    const roles = (selector) => [...new Set($$(selector).map((node) => node.getAttribute("role")))];
    expect(roles("#compare table")).toEqual(["table"]);
    expect(roles("#compare thead, #compare tbody")).toEqual(["rowgroup"]);
    expect(roles("#compare tr")).toEqual(["row"]);
    expect(roles("#compare thead th")).toEqual(["columnheader"]);
    expect(roles("#compare tbody th")).toEqual(["rowheader"]);
    expect(roles("#compare tbody td")).toEqual(["cell"]);
  });

  it("says that it is loading, and says when the comparison came, to a reader who cannot see it", async () => {
    let release;
    const gate = new Promise((go) => {
      release = go;
    });
    const { app } = await mount({ loadCompare: compareChunk(), gates: { "strict-own": gate } });
    click($("#compare-toggle"));
    await new Promise((go) => setTimeout(go, 30));
    expect($("#compare").textContent).toBe("Loading the comparison…");
    expect($("#announce").textContent).toBe("Loading the comparison…");
    release();
    await app.whenIdle();
    expect($$("#compare tbody tr")).toHaveLength(3);
  });

  it("shows a setup from its row, by the page's own control, and follows the view when it changes", async () => {
    const { app } = await mount({ loadCompare: compareChunk() });
    click($("#compare-toggle"));
    await app.whenIdle();
    const show = $$("#compare tbody tr")[1].querySelector("button");
    expect(show.textContent).toBe("Show");
    expect(show.getAttribute("aria-label")).toBe("Show two-hander");
    click(show);
    await app.whenIdle();
    expect($("#setup-2h").checked).toBe(true);
    const rows = $$("#compare tbody tr");
    expect(rows.map((row) => row.querySelector("th").textContent)).toEqual(["Dual wield", "Two-hander", "1H + shield"]);
    expect(rows[1].getAttribute("aria-current")).toBe("true");
    expect(rows[0].hasAttribute("aria-current")).toBe(false);
    // the view changes: the rows are those of the new build
    choose("#role-melee");
    await app.whenIdle();
    expect($$("#compare tbody tr").map((row) => row.querySelector("th").textContent)).toEqual(["Two-hander", "Dual wield"]);
  });

  it("keeps the focus in the comparison when Show is pressed: the button it was on is drawn again, so the focus goes to the table", async () => {
    const { app } = await mount({ loadCompare: compareChunk() });
    click($("#compare-toggle"));
    await app.whenIdle();
    const show = $$("#compare tbody tr")[1].querySelector("button");
    show.focus();
    expect(document.activeElement).toBe(show);
    click(show);
    await app.whenIdle();
    expect(document.activeElement).not.toBe(document.body);
    expect(document.activeElement).toBe($("#compare table"));
    // a table drawn while the focus is elsewhere does not take it
    $("#sw-tier").focus();
    choose("#role-melee");
    await app.whenIdle();
    expect(document.activeElement).toBe($("#sw-tier"));
  });

  it("does not draw one view's numbers under another view's caption when an older request comes late", async () => {
    let release;
    const gate = new Promise((go) => {
      release = go;
    });
    const { app, calls } = await mount({ loadCompare: compareChunk(), gates: { "strict-own": gate } });
    click($("#compare-toggle")); // (asks for the shard of the buffs the page opens on: held back)
    await new Promise((go) => setTimeout(go, 30));
    choose("#buffs-group"); // (another view, whose shard comes at once and is drawn)
    await new Promise((go) => setTimeout(go, 100));
    expect(calls).toContain("/data/pal-mnk-ber/strict-group.json");
    const own = Math.floor(dataFile("strict-own").rows.find((row) => row[0] === "OGR" && row[1] === "tank" && row[2] === 4 && row[3] === "dw")[5] + 0.5).toLocaleString("en-US");
    const group = Math.floor(dataFile("strict-group").rows.find((row) => row[0] === "OGR" && row[1] === "tank" && row[2] === 4 && row[3] === "dw")[5] + 0.5).toLocaleString("en-US");
    expect(group).not.toBe(own);
    const value = () => $$("#compare tbody tr")[0].querySelectorAll("td")[1].textContent;
    expect(value()).toBe(group);
    release(); // (the older request resolves late)
    await app.whenIdle();
    await new Promise((go) => setTimeout(go, 50));
    expect(value()).toBe(group);
    expect($("#compare").textContent).not.toContain(own);
  });

  it("names the items of a row by their keys for the spoiler filter, wherever a row names one", async () => {
    const { app } = await mount({ loadCompare: compareChunk() });
    click($("#compare-toggle"));
    await app.whenIdle();
    const keyed = $$("#compare [data-item]");
    expect(keyed.length).toBeGreaterThan(3);
    for (const node of keyed) {
      expect(node.getAttribute("data-item")).toMatch(/^w\d+( w\d+)*$/);
      expect(node.getAttribute("data-where"), "the button that shows an item says where it is").toBeTruthy();
      expect(node.tagName, "a cell of a row is no place for a placeholder: the names are in elements of their own").not.toBe("TD");
    }
  });

  it("closes again, and says so, with nothing else asked for", async () => {
    const loadCompare = compareChunk();
    const { app } = await mount({ loadCompare });
    click($("#compare-toggle"));
    await app.whenIdle();
    click($("#compare-toggle"));
    await app.whenIdle();
    expect($("#compare-toggle").getAttribute("aria-expanded")).toBe("false");
    expect($("#compare").hidden).toBe(true);
    click($("#compare-toggle"));
    await app.whenIdle();
    expect(loadCompare).toHaveBeenCalledTimes(1);
  });

  it("says so, with a way on, when its code could not be had, and announces it", async () => {
    const loadCompare = vi.fn(() => Promise.reject(new Error("chunk")));
    const { app } = await mount({ loadCompare });
    click($("#compare-toggle"));
    await app.whenIdle();
    expect($("#compare").hidden).toBe(false);
    expect($("#compare").textContent).toContain("Couldn't load the comparison");
    expect($("#compare button").textContent).toBe("Reload");
    expect($("#announce").textContent).toContain("Couldn't load the comparison");
  });
});
