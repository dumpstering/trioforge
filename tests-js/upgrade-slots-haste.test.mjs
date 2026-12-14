// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// Every slot where a swap does not wear the best haste the visitor owns. The rule `haste.wear_best` holds Equip now to the best worn haste the owned items can count, and Every slot values each swap as it is: so a
// swap that takes the haste item off can show a gain that is not a better kit of the owned items, even for an item the visitor has. The service marks such a swap (`belowHaste: true` in the page's message), and the
// page says so after what it says of the swap today: "does not wear the best haste you own", as a link to the rule. A swap that has no mark, or one that does not gain, reads exactly as it did.
// The optimizer's client is a stand-in that the test drives, with the answers held to protocol.js's own reader (the mark is the protocol's: true, and nothing else). Every name is invented.

import { afterEach, describe, expect, it, vi } from "vitest";
import { $, $$ } from "./upgrade-helpers.mjs";
import { flush, kitOf } from "./upgrade-answer-helpers.mjs";
import { answered, finishSlots, given, slotsDrawn, toggle } from "./upgrade-more-helpers.mjs";

afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

const WORDS = "does not wear the best haste you own";
const RULE = "/rules/#haste.wear_best";
const FILE = { kit: kitOf({ 0: "w80304@4", 4: "w80303@4", 8: "w80302@4", 11: "w80301@4" }) };

/** The section answered, and Every slot opened. */
async function withSlots(options) {
  const t = await answered(options);
  await toggle("upgrade-slots");
  await given(t, 2);
  return t;
}

const swapsOf = (index) => slotsDrawn()[index].swaps;
const itemOf = (index, at = 0) => $$("#upgrade-slots-table tbody tr")[index].querySelectorAll("ol.swaps > li")[at];

describe("a swap of Every slot that carries the mark of the service", () => {
  it("reads, after what it says today, 'does not wear the best haste you own', as a link to the rule that says so", async () => {
    const t = await withSlots(FILE);
    finishSlots(t.engine.runs[1], { 1: [{ ident: "w80305@4", delta: 120, belowHaste: true }, { ident: "w80307@4", delta: 40.4 }] });
    await flush();
    expect(swapsOf(1)).toEqual([
      { what: "Corbel Cap +4", delta: "+120", have: null, get: null, haste: WORDS },
      { what: "Sedge-woven Mantle +4", delta: "+40", have: null, get: null }, // (a swap without the mark has no such part)
    ]);
    const link = $("ol.swaps > li .swap-haste a", $$("#upgrade-slots-table tbody tr")[1]);
    expect([link.textContent, link.getAttribute("href")]).toEqual([WORDS, RULE]);
    expect($$("#upgrade-slots-table .swap-haste a")).toHaveLength(1);
  });

  it("says it after what is said of the copies the visitor has: the change in kit value, then 'you have it' or 'get another copy', then the words", async () => {
    const t = await withSlots({ ...FILE, gear: [["tarn signet", "4"], ["tarn signet", "4"], ["ashen gorget", "4"]] });
    finishSlots(t.engine.runs[1], { 12: [{ ident: "w80301@4", delta: 300, belowHaste: true }], 5: [{ ident: "w80308@4", delta: 12, belowHaste: true }] });
    await flush();
    const owned = itemOf(12);
    expect([...owned.children].map((child) => child.className)).toEqual(["swap-what", "delta", "owned-meta swap-have", "owned-meta swap-haste"]);
    expect(swapsOf(12)[0]).toMatchObject({ what: "Tarn Signet +4", delta: "+300", have: expect.stringContaining("you have it"), haste: WORDS });
    const away = itemOf(5);
    expect([...away.children].map((child) => child.className)).toEqual(["swap-what", "delta", "owned-meta swap-haste"]); // (an item the visitor does not have: nothing between the change and the words)
  });

  it("is decided by the sign of the exact change: a gain that rounds to nothing says it, a change of nothing or a loss does not, whatever the mark", async () => {
    const t = await withSlots(FILE);
    finishSlots(t.engine.runs[1], {
      1: [
        { ident: "w80305@4", delta: 0.3, belowHaste: true }, // (+<1: a gain all the same)
        { ident: "w80307@4", delta: 0, belowHaste: true },
        { ident: "w80306@4", delta: -0.2, belowHaste: true },
      ],
      2: [{ ident: "w80308@4", delta: -1234, belowHaste: true }],
    });
    await flush();
    expect(swapsOf(1).map((swap) => [swap.delta, swap.haste])).toEqual([["+<1", WORDS], ["0", undefined], ["−<1", undefined]]);
    expect(swapsOf(2).map((swap) => swap.haste)).toEqual([undefined]);
    expect($$("#upgrade-slots-table .swap-haste")).toHaveLength(1);
  });

  it("reads a swap with no mark exactly as it did, byte for byte, and a swap with the mark that does not gain the same", async () => {
    const t = await withSlots(FILE);
    finishSlots(t.engine.runs[1], { 1: [{ ident: "w80305@4", delta: 120 }, { ident: "w80307@4", delta: -3, belowHaste: true }] });
    await flush();
    // (a swap names an item, and says so for the spoiler filter: its item and its place; the rest of the markup is as it was)
    expect(itemOf(1, 0).outerHTML).toBe('<li data-item="w80305" data-where="Face"><span class="swap-what">Corbel Cap +4</span> <span class="delta">+120</span></li>');
    expect(itemOf(1, 1).outerHTML).toBe('<li data-item="w80307" data-where="Face"><span class="swap-what">Sedge-woven Mantle +4</span> <span class="delta">−3</span></li>');
  });

  it("is a mark that is true or nothing: the protocol refuses a swap that says false, so the page never draws one", async () => {
    const t = await withSlots(FILE);
    expect(() => finishSlots(t.engine.runs[1], { 1: [{ ident: "w80305@4", delta: 120, belowHaste: false }] })).toThrow(/protocol/);
  });
});
