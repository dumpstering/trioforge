// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// Who drops an item, in the rows the browser makes (branch mob-names): this module only draws what the item table says after a zone, as the exporter wrote it (`source.mobs`: the list of the one or two
// names, 1 for "various", 0 for the zone alone). The rule that decides it is Python's (`precompute.shards.zone_mobs`, which the Source column of a kit and the page of an item use too):
// pipeline/tests/test_drop_mobs.py runs this module over the whole catalog, for every zone and for every whole record, and holds it to the text of the column and of the page.

import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { sourceText } from "../pipeline/trioforge/site/static/ui/source-text.js";
import { $, $$, STATIC, tableOf } from "./upgrade-helpers.mjs";
import { addByName, costOf, equipStep, kitOf, mountAnswer, pathStep } from "./upgrade-answer-helpers.mjs";

afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

describe("the words after a zone", () => {
  it("name one or two creatures, say various for more and say nothing for none", () => {
    const said = (mobs, zones = ["Plane of Hate"]) => sourceText({ source: { drops: zones, mobs } });
    expect(said([["Innoruuk"]])).toBe("Plane of Hate (Innoruuk)");
    expect(said([["a ghoul lord", "the frenzied ghoul"]], ["Lower Guk"])).toBe("Lower Guk (a ghoul lord, the frenzied ghoul)");
    expect(said([1], ["Plane of Fear"])).toBe("Plane of Fear (various)");
    expect(said([0], ["Plane of Sky"])).toBe("Plane of Sky");
  });

  it("follow each zone of the table with its own entry, and count the zones that did not fit after them", () => {
    const record = { source: { drops: ["Plane of Fear", "Lower Guk", "Plane of Hate"], mobs: [1, ["a ghoul lord", "the frenzied ghoul"], 0], more: { drops: 4 } } };
    expect(sourceText(record)).toBe("Plane of Fear (various), Lower Guk (a ghoul lord, the frenzied ghoul), Plane of Hate and 4 more");
  });

  it("say the zones alone for a table that has no creatures (the release made before them), as they always did", () => {
    expect(sourceText({ source: { drops: ["The Hole"] } })).toBe("The Hole");
    expect(sourceText({ source: { drops: ["Plane of Fear", "Befallen", "Lower Guk"], more: { drops: 2 } } })).toBe("Plane of Fear, Befallen, Lower Guk and 2 more");
  });

  it("name creatures for a drop only, in the order of the Source column", () => {
    expect(sourceText({ source: { quests: ["Q"], mobs: [1] } })).toBe("quest: Q");
    expect(sourceText({ source: { sold: ["Freeport"] } })).toBe("vendor: Freeport");
    expect(sourceText({ source: { crafted: 2 } })).toBe("crafted");
    expect(sourceText({ source: { forage: ["Kithicor Forest"], more: { forage: 1 } } })).toBe("Foraged in Kithicor Forest and 1 more");
    expect(sourceText({ source: { drops: ["A"], mobs: [1], quests: ["Q"] } })).toBe("A (various)");
  });

  it("say nothing for a record with no source or a source that is no object", () => {
    for (const record of [undefined, null, {}, { source: null }, { source: "The Hole" }, { source: {} }]) expect(sourceText(record)).toBe("");
  });

  it("keep the creatures as the table spells them, with their marks and their case", () => {
    expect(sourceText({ source: { drops: ["The Overthere"], mobs: [["Dragoon V`Lask", "a Kunark rhino"]] } })).toBe("The Overthere (Dragoon V`Lask, a Kunark rhino)");
  });
});

describe("the two places that word a source with it", () => {
  it("import the one function, and neither has its own", () => {
    for (const file of ["ui/weights.js", "ui/upgrade-answer.js"]) {
      const code = readFileSync(resolve(STATIC, file), "utf8");
      expect(code, file).toMatch(/import \{ sourceText \} from "\.\/source-text\.js";/);
      expect(code, file).not.toMatch(/function sourceText/);
    }
  });

  it("show it in the steps of the Upgrade section, as text however a creature is spelt", async () => {
    const many = { drops: ["Plane of Fear", "Lower Guk"], mobs: [1, ["a ghoul lord", "<b>the frenzied ghoul</b>"]] };
    const items = [{ id: 80401, name: "Many Ring", slots: ["FINGER"], stats: { STR: 5 }, weight10: 10, tier_rule: "drop", evidence: { level: "strict" }, source: many }];
    const t = mountAnswer({ pauseMs: 0, items: tableOf(items) });
    addByName("many ring", "4");
    await vi.waitFor(() => expect(t.engine.runs).toHaveLength(1), { timeout: 5000, interval: 5 });
    t.engine.runs[0].onStep(equipStep({ kit: kitOf({ 11: "w80401@4" }) }));
    t.engine.runs[0].onStep(pathStep(1, { ident: "w80401@4", kind: "copy", cost: costOf(4, 4) }));
    expect($("#upgrade-next .step .step-source").textContent).toBe("Source: Plane of Fear (various), Lower Guk (a ghoul lord, <b>the frenzied ghoul</b>)");
    expect($$("#upgrade-results b, #upgrade-results script")).toHaveLength(0);
  });
});
