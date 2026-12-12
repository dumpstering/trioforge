// What the step into +11 costs, counted by the page's copy of the tier rules (engine/tiers.js) as the model counts it (model/tiers.py `cost_to_reach`): the experience of +11 is 2^11 - 1, its last point is the
// Void Fragment of the Beyond's (one for each item, the key `fragments` of that step and of no other), and the copies supply the rest. pipeline/tests/test_top_tier.py pins the same literal examples and runs this
// function over every rule, difficulty and tier against the model's.

import { describe, expect, it } from "vitest";
import { costToReach } from "../pipeline/trioforge/site/static/engine/tiers.js";

const TOP = { top: 11 };

describe("the cost of the step into +11", () => {
  it("is one Void Fragment and the copies of the rest of the experience, as the model counts it", () => {
    expect(costToReach("drop", 10, 11, { D: 4, top: 11 })).toEqual({ exp: 1024, copies_at_arrival: 64, potentials: 1, fragments: 1 }); // (1,023 of it from copies of D4, 16 each)
    expect(costToReach("fixed0", 0, 11, TOP)).toEqual({ exp: 2047, copies_at_arrival: 2046, potentials: 11, fragments: 1 }); // (a copy that arrives at +0 gives 1: the Fragment gives the last point)
    expect(costToReach("fixed0", 10, 11, TOP)).toEqual({ exp: 1024, copies_at_arrival: 1023, potentials: 1, fragments: 1 });
    expect(costToReach("spell", 4, 11, TOP)).toEqual({ exp: 2032, copies_at_arrival: 2031, potentials: 7, fragments: 1 });
  });

  it("has no Fragment in any other step, and the cost of a world of ten tiers is as it was", () => {
    for (const [from, to] of [[0, 10], [4, 10], [10, 10], [0, 0], [11, 11]]) expect(costToReach("fixed0", from, to, TOP), `${from} to ${to}`).not.toHaveProperty("fragments");
    expect(costToReach("drop", 4, 10)).toEqual({ exp: 1008, copies_at_arrival: 63, potentials: 6 });
    expect(costToReach("drop", 0, 10, { D: 4 })).toEqual({ exp: 1023, copies_at_arrival: 64, potentials: 10 });
  });
});
