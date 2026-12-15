// @vitest-environment jsdom
//
// The gear a visitor has, for an item that cannot be upgraded (the tier rule `never`): it is owned at +0 whatever tier is picked, restored or read from a file, and its row names no tier.
// The items are invented, made here beside the ordinary one that the section is held to.

import { describe, expect, it } from "vitest";
import { createGearInput } from "../pipeline/trioforge/site/static/ui/upgrade-input.js";
import { $, $$, mountPage, press, record, tableOf, type, wake } from "./upgrade-helpers.mjs";

const TRIO = ["PAL", "MNK", "BER"];
const TABLE = () =>
  tableOf([
    record(80401, "Quillmark Trinket", { slots: ["RANGE"], tier_rule: "never", classes: ["ALL"] }),
    record(80402, "Duskmark Trinket", { slots: ["RANGE"], tier_rule: "drop", classes: ["ALL"] }),
  ]);

function mount() {
  const root = mountPage('<p id="announce" class="sr-only" role="status" aria-live="polite"></p>');
  wake(root);
  const said = [];
  const gear = createGearInput(root, { items: TABLE(), trio: TRIO, doc: document, win: window, announce: (text) => said.push(text) });
  return { gear, said };
}

/** Add an item by name the way a visitor does: type, choose the first option with the keys, pick the tier, press Add. */
function addByName(name, tier) {
  const input = $("#upgrade-pick");
  type(input, name);
  press(input, "ArrowDown");
  press(input, "Enter");
  $("#upgrade-tier").value = String(tier);
  $("#upgrade-add").click();
}

const rows = () => $$("#upgrade-owned > li").map((li) => ({ ident: li.dataset.ident, name: li.querySelector(".owned-name").textContent, tier: li.querySelector(".owned-tier").textContent }));

describe("an item that cannot be upgraded in the gear", () => {
  it("is owned at +0 whatever tier is picked, and its row says it cannot be upgraded where another says its tier", () => {
    const { gear, said } = mount();
    addByName("Quillmark", 4);
    addByName("Duskmark", 4);
    const byKey = Object.fromEntries(gear.owned().map((entry) => [entry.key, entry.tier]));
    expect(byKey).toEqual({ w80401: 0, w80402: 4 });
    expect(gear.toOwnedPairs().map(([ident]) => ident).sort()).toEqual(["w80401@0", "w80402@4"]);
    const shown = Object.fromEntries(rows().map((row) => [row.name, row.tier]));
    expect(shown).toEqual({ "Quillmark Trinket": "cannot be upgraded", "Duskmark Trinket": "+4" });
    expect(said.some((text) => text.startsWith("Added Quillmark Trinket") && !text.includes("+"))).toBe(true);
    expect(said.some((text) => text.startsWith("Added Duskmark Trinket +4"))).toBe(true);
  });

  it("is one stack whatever tiers were picked, and counts its copies", () => {
    const { gear } = mount();
    addByName("Quillmark", 0);
    addByName("Quillmark", 7);
    expect(gear.owned()).toEqual([{ key: "w80401", tier: 0, count: 2, locations: [] }]);
  });

  it("is restored at +0 from a device that remembered another tier", () => {
    const { gear } = mount();
    gear.restore([["w80401", 6, 1], ["w80402", 6, 1]]);
    expect(Object.fromEntries(gear.owned().map((entry) => [entry.key, entry.tier]))).toEqual({ w80401: 0, w80402: 6 });
  });

  it("is removed by its row and the row says no tier", () => {
    const { gear, said } = mount();
    addByName("Quillmark", 3);
    const button = $("#upgrade-owned button");
    expect(button.getAttribute("aria-label")).toBe("Remove Quillmark Trinket");
    button.click();
    expect(gear.owned()).toEqual([]);
    expect(said.some((text) => text === "Removed Quillmark Trinket.")).toBe(true);
  });
});
