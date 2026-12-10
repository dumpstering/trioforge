// The held list in the remote client: the first part of an Upgrade stream (Equip now) may name the owned items that the service left out because the held list keeps them out of every kit (`held`: item keys, there only
// when some were left out: HELD_FIELD of service/schema.py). The client hands the keys to the page with Equip now, so that the page can say why an item on the owned list counts for nothing. A service that is older
// says no such thing (no field, no keys), and a page that is older ignores the field: the message the worker's checks see is the same with and without it.

import { describe, expect, it } from "vitest";
import { validateFromWorker } from "../pipeline/trioforge/site/static/engine/protocol.js";
import { HELD_FIELD, heldOf, stepMessage } from "../pipeline/trioforge/site/static/remote/service.js";
import { cases } from "./remote-cases.mjs";
import { comparable, readJson, remoteClient } from "./remote-harness.mjs";

const ANSWERS = readJson("fixtures/site/remote-answers.json");
const REQUESTS = readJson("fixtures/site/remote-requests.json");
const ALL = cases();
const caseNamed = (start) => ALL.find((c) => c.name.startsWith(start));
const PATH = caseNamed("farm-path/00");
const EQUIP = caseNamed("equip-now/00");
const bodyOf = (c) => REQUESTS.cases.find((one) => one.name === c.name).sends[0].body;
const partsOf = (c) => ANSWERS.cases[c.name][0];
const HELD = ["w90041", "r12-ab"];
/** The stream of a case with `held` on its first part (as the service makes it), or the recorded one. */
const streamOf = (c, held) => partsOf(c).map((part, at) => (at === 0 && held !== undefined ? { ...part, [HELD_FIELD]: held } : part));

async function run(c, held, onStep = () => {}) {
  const made = remoteClient({ answers: new Map([[bodyOf(c), streamOf(c, held)]]) });
  try {
    return await made.client.runScenario(structuredClone(c.request), { onStep });
  } finally {
    made.client.dispose();
  }
}

describe("the field", () => {
  it("is named as the service names it, and read only when it is a list of item keys", () => {
    expect(HELD_FIELD).toBe("held");
    expect(heldOf({ held: ["w90041"] })).toEqual({ held: ["w90041"] });
    expect(heldOf({ held: HELD })).toEqual({ held: HELD });
    for (const part of [{}, { held: [] }, { held: null }, { held: "w90041" }, { held: [1] }, { held: ["w90041@4"] }, { held: ["w90041", 7] }, { held: { 0: "w90041" } }, { held: Array(1001).fill("w1") }, null, undefined]) {
      expect(heldOf(part), JSON.stringify(part)).toEqual({});
    }
  });

  it("is no part of the message the worker's checks see: an older page, which reads only the fields it knows, meets it and is unchanged", () => {
    const first = partsOf(PATH)[0];
    const plain = stepMessage(first, 1);
    const named = stepMessage({ ...first, held: HELD }, 1);
    expect(named).toEqual(plain);
    expect(Object.keys(named)).not.toContain("held");
    expect(() => validateFromWorker(named, { id: 1, kind: "scenario", mode: "farm-path", steps: 3 })).not.toThrow();
  });
});

describe("the client", () => {
  it("hands the keys to the page with Equip now, on the first step only, and the rest of the path is the path it was", async () => {
    const without = [];
    const plain = await run(PATH, undefined, (step) => without.push(step));
    const named = [];
    const result = await run(PATH, HELD, (step) => named.push(step));
    expect(named[0].index).toBe(0);
    expect(named[0].held).toEqual(HELD);
    expect(named.slice(1).every((step) => !("held" in step))).toBe(true);
    expect(without.every((step) => !("held" in step)), "a service that says nothing of it gives no field").toBe(true);
    const bare = (steps) => comparable(steps.map(({ held: _held, ...step }) => step));
    expect(bare(named)).toEqual(bare(without));
    expect(comparable(result)).toEqual(comparable(plain));
  });

  it("gives the keys with the result of Equip now, and the result is otherwise the one it was", async () => {
    const plain = await run(EQUIP, undefined);
    const named = await run(EQUIP, HELD);
    expect(named.held).toEqual(HELD);
    expect("held" in plain).toBe(false);
    const { held: _held, ...rest } = named;
    expect(comparable(rest)).toEqual(comparable(plain));
  });

  for (const start of ["best-sets 2/00", "best-sets 3/00", "every-slot/00"]) {
    it(`gives the keys with the result of ${start.split("/")[0]}, whose Equip now is the first part of its stream as well, and the result is otherwise the one it was`, async () => {
      const c = caseNamed(start);
      const plain = await run(c, undefined);
      const named = await run(c, HELD);
      expect(named.held).toEqual(HELD);
      expect("held" in plain).toBe(false);
      const { held: _held, ...rest } = named;
      expect(comparable(rest)).toEqual(comparable(plain));
    });
  }

  it("drops a field that is not a list of item keys: the page is told nothing, and nothing fails", async () => {
    for (const bad of ["w90041", [1], ["w90041@4"], null]) {
      const steps = [];
      await run(PATH, bad, (step) => steps.push(step));
      expect(steps[0].index).toBe(0);
      expect("held" in steps[0], JSON.stringify(bad)).toBe(false);
    }
  });
});
