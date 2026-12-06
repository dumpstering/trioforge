// What the comments of the protocol say of the gain of a step and of a set is what its code does. A step of the farm path and a set may have a gain of any sign, 0 included, for a build that swings a weapon (its kit wears
// the best haste it can, whatever it costs: the rule `haste.wear_best`), and the protocol takes them (engine-scenario-modes-protocol.test.mjs holds the code to that). The comments said that a step gains something and that a
// set gains exactly when it adds something, which was what the code did before; none of those words may be left.

import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";

const SOURCE = readFileSync(resolve("pipeline/trioforge/site/static/engine/protocol.js"), "utf8");

describe("the comments of protocol.js", () => {
  it("do not say that a step gains something, or that a set that adds something gains something, or that the gain of a set is above 0 exactly when something is acquired", () => {
    for (const stale of ["above 0 exactly when something is acquired", "acquires an item the kit wears, gains something", "a set that adds something gains"]) {
      expect(SOURCE, stale).not.toContain(stale);
    }
  });

  it("say that the gain of a step and of a set is of any sign", () => {
    expect(SOURCE).toContain("of any sign (it is 0 when nothing is acquired");
    expect(SOURCE).toContain("has a gain that is exactly its value less the value before it (of any sign");
    expect(SOURCE).toContain("has a gain that\n * is exactly its value less the value of Equip now (of any sign)");
  });
});
