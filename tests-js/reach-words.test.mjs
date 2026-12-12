// The words of what reaching a tier costs are said by two programs: the generator (view.py `reach_text`, which writes the rows of the pages) and the page (format.js `reachText`, which redraws them and
// words the steps of the Upgrade answer). They must say the same in every case, and the step into +11 says the Void Fragment of the Beyond in both. The examples below are the ones that
// pipeline/tests/test_top_tier.py pins on the generator's side (the same literal lines), and that test also runs this file's function over every arrival and tier against the generator's.

import { describe, expect, it } from "vitest";
import { FRAGMENT_TIER as COST_FRAGMENT_TIER, MOTE_TOP, costToReach } from "../pipeline/trioforge/site/static/engine/tiers.js";
import { FRAGMENT_TIER, copiesToReach, reachText, reachWords } from "../pipeline/trioforge/site/static/format.js";

/** [arrival, tier, words]: the examples of both sides. */
const EXAMPLES = [
  [0, 4, "16 copies to reach +4"],
  [4, 10, "64 copies to reach +10"],
  [0, 10, "1,024 copies to reach +10"],
  [4, 11, "128 copies and one Void Fragment of the Beyond to reach +11"],
  [3, 11, "256 copies and one Void Fragment of the Beyond to reach +11"],
  [0, 11, "2,047 copies and one Void Fragment of the Beyond to reach +11"], // (the item and the 2,046 copies that arrive at +0: the Fragment gives the last point)
  [10, 11, "2 copies and one Void Fragment of the Beyond to reach +11"],
  [4, 4, ""],
  [4, 0, ""],
  [11, 11, ""],
  [null, 11, ""],
  [null, 4, ""],
];

describe("the words of what reaching a tier costs", () => {
  it.each(EXAMPLES)("%j to %j say %j", (arrival, tier, words) => {
    expect(reachText(arrival, tier)).toBe(words);
  });

  it("keeps the words that the page has always had for the steps up to +10, which a test of the generator's site content looks for", () => {
    for (let tier = 1; tier <= 10; tier += 1) expect(reachText(0, tier)).toMatch(/^[\d,]+ copies to reach \+\d+$/);
  });

  it("names the Fragment for the step into +11 and for no other, and never says how many are got a week", () => {
    expect(FRAGMENT_TIER).toBe(11);
    expect(FRAGMENT_TIER).toBe(MOTE_TOP + 1); // (the step past the motes' top)
    expect(COST_FRAGMENT_TIER).toBe(FRAGMENT_TIER); // (the cost of a step, engine/tiers.js, and its words)
    for (let arrival = 0; arrival <= 11; arrival += 1) {
      for (let tier = 0; tier <= 11; tier += 1) {
        const words = reachText(arrival, tier);
        expect(words.includes("Void Fragment of the Beyond"), `${arrival} to ${tier}`).toBe(tier >= FRAGMENT_TIER && tier > arrival);
        expect(words).not.toMatch(/week|raid/i);
      }
    }
  });

  it("words a count that is not a power of two as well (the copies that an upgrade takes), with the singular for one", () => {
    expect(reachWords(12, 4)).toBe("12 copies to reach +4");
    expect(reachWords(1, 4)).toBe("1 copy to reach +4");
    expect(reachWords(64, 11)).toBe("64 copies and one Void Fragment of the Beyond to reach +11");
    expect(reachWords(1, 11)).toBe("1 copy and one Void Fragment of the Beyond to reach +11");
    expect(reachWords(1024, 10)).toBe("1,024 copies to reach +10");
  });

  it("counts what the model counts: the item and the copies of costToReach from the tier it arrives at, and the Fragment when the cost says one, for every arrival and tier", () => {
    for (const [rule, D] of [["fixed0", 4], ["spell", 4], ["drop", 0], ["drop", 1], ["drop", 2], ["drop", 3], ["drop", 4]]) {
      const arrival = rule === "drop" ? D : 0;
      for (let tier = arrival + 1; tier <= 11; tier += 1) {
        const cost = costToReach(rule, arrival, tier, { D, top: 11 });
        expect(copiesToReach(arrival, tier), `${rule} D${D} to ${tier}`).toBe(cost.copies_at_arrival + 1);
        expect(reachText(arrival, tier), `${rule} D${D} to ${tier}`).toBe(reachWords(cost.copies_at_arrival + 1, tier));
        expect(reachText(arrival, tier).includes("Void Fragment"), `${rule} D${D} to ${tier}`).toBe(cost.fragments === 1);
      }
    }
  });
});
