// @vitest-environment jsdom
//
// The plain words of the kit table, said by the page code (static/format.js and trio.js) as the generator (view.py) says them in the baked page: the words of when an item arrives at the tier that is shown,
// and of a total that is over its cap. pipeline/tests/test_site_plain_words.py runs these functions against the generator's for every arrival and tier.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { beforeEach, describe, expect, it } from "vitest";
import * as format from "../pipeline/trioforge/site/static/format.js";
import { arrivalRow, overSoftcapText } from "../pipeline/trioforge/site/static/format.js";

describe("arrivalRow: what a row says of when its item arrives, beside the tier it is shown at", () => {
  it.each([
    [4, 4, "+4"],
    [4, 10, "+4"],
    [0, 0, "+0"],
    [0, 11, "+0"],
    [4, 0, "+4 (from difficulty D4; stats shown at +0)"],
    [4, 3, "+4 (from difficulty D4; stats shown at +3)"],
    [null, 0, "spell rank"],
    [null, 11, "spell rank"],
  ])("%j shown at %j says %j", (arrival, tier, words) => {
    expect(arrivalRow(arrival, tier)).toBe(words);
  });

  it("never says that an item arrives at a tier above the one shown without saying what the stats are shown at", () => {
    for (let arrival = 1; arrival <= 4; arrival += 1) {
      for (let tier = 0; tier < arrival; tier += 1) expect(arrivalRow(arrival, tier)).toBe(`+${arrival} (from difficulty D${arrival}; stats shown at +${tier})`);
    }
  });
});

describe("the words of a total over its cap", () => {
  it("are said of the armor class alone, and say what past the softcap does", () => {
    expect(format.overCapText).toBeUndefined();
    expect(format.OVER_CAP).toBeUndefined();
    expect(overSoftcapText(500, 439)).toBe("over the softcap: the extra counts at a reduced rate");
    expect(overSoftcapText(439, 439)).toBe("");
    expect(overSoftcapText(100, Number.NaN)).toBe("");
  });
});

// ---- on the page ---------------------------------------------------------------------------------------------------------------------------
const HERE = dirname(fileURLToPath(import.meta.url));
const CONTRACT = resolve(HERE, "../fixtures/site/contract");

describe("the rows of the totals on the page", () => {
  beforeEach(async () => {
    document.body.innerHTML = readFileSync(resolve(CONTRACT, "trio-main.html"), "utf8");
    window.history.replaceState(null, "", "/trio/pal-mnk-ber/");
  });

  const cell = (name) => document.querySelector(`[data-f="t-${name}"]`).closest("td");

  it("get the words beside an armor class over its softcap and take them away when it is back inside, and none beside a regeneration or a resist (the buffs add to the regeneration past its gear cap, and all of it counts)", async () => {
    const { initTrio } = await import("../pipeline/trioforge/site/static/trio.js");
    const app = initTrio({ document, window, fetch: async () => ({ ok: false, status: 404, json: async () => ({}) }) });
    const capOf = (name) => Number.parseInt(document.querySelector(`[data-f="t-${name}"]`).closest("tr").cells[2].textContent.replace(/,/g, ""), 10);
    const totals = (changes) => ({ ac: 100, hp: 1000, mana: 500, end: 300, haste: 10, atk: 200, mr: 10, fr: 10, cr: 10, dr: 10, pr: 10, hpreg: 1, manareg: 1, endreg: 1, ...changes });
    app.paintTotals({ totals: totals({ hpreg: capOf("hpreg") + 24, manareg: capOf("manareg") + 6, fr: capOf("fr") + 1 }), value: 1, gain: 1 });
    expect(cell("hpreg").textContent.trim()).toBe(String(capOf("hpreg") + 24));
    expect(cell("manareg").textContent.trim()).toBe(String(capOf("manareg") + 6));
    expect(cell("fr").textContent.trim().replace(/,/g, "")).toBe(String(capOf("fr") + 1));
    expect(document.querySelectorAll(".over-cap")).toHaveLength(0);
    expect(document.body.textContent).not.toContain("does nothing");
    app.paintTotals({ totals: totals({ ac: capOf("ac") + 50 }), value: 1, gain: 1 });
    expect(document.querySelectorAll(".over-cap")).toHaveLength(1);
    expect(cell("ac").textContent.trim()).toBe(`${capOf("ac") + 50} over the softcap: the extra counts at a reduced rate`);
    app.paintTotals({ totals: totals({ ac: capOf("ac") }), value: 1, gain: 1 });
    expect(cell("ac").textContent.trim()).toBe(String(capOf("ac")));
    expect(document.querySelectorAll(".over-cap")).toHaveLength(0);
  });
});
