// The totals of a best kit, which the row of presets says a preset's kit gave up and gained: the service writes them with its answer, and the remote client gives them to the page apart from the result, in the
// callback `onTotals` of `runScenario` that only this client has. The result is what it was (the fields of the optimizer's result and none more: tests-js/remote-results.test.mjs holds that); here the totals
// are held to what the service said, and a total that is not what the service writes is left out whole.

import { describe, expect, it } from "vitest";
import { cases } from "./remote-cases.mjs";
import { readJson, remoteClient } from "./remote-harness.mjs";
import { TOTALS_NAMES, totalsOf } from "../pipeline/trioforge/site/static/remote/service.js";

const REQUESTS = readJson("fixtures/site/remote-requests.json");
const ANSWERS = readJson("fixtures/site/remote-answers.json");
const BEST = cases().filter((one) => one.call === "runScenario" && one.request.mode === "best-kit" && one.sentOnly !== true);

/** The recorded answers of a case, as the service sends them (the text of the body is the key). */
function served(name) {
  const sent = REQUESTS.cases.find((c) => c.name === name);
  const map = new Map(sent.sends.map((send, at) => [send.body, ANSWERS.cases[name][at]]));
  return (path, body) => map.get(body);
}

describe("the totals of the service's answer", () => {
  const one = ANSWERS.cases[BEST[0].name][0].totals;

  it("are the fourteen whole numbers of the shards' totals, by their names", () => {
    expect(TOTALS_NAMES).toEqual(["ac", "hp", "mana", "end", "haste", "atk", "fire", "cold", "magic", "poison", "disease", "hpreg", "manareg", "endreg"]);
    expect(totalsOf({ totals: one })).toEqual(one);
    expect(Object.keys(totalsOf({ totals: one }))).toEqual([...TOTALS_NAMES]);
  });

  it("are left out whole when they are not what the service writes: none, a missing total, an extra one, a number that is not whole, a table with a prototype", () => {
    expect(totalsOf({})).toBeNull();
    expect(totalsOf({ totals: null })).toBeNull();
    expect(totalsOf({ totals: [1, 2, 3] })).toBeNull();
    expect(totalsOf({ totals: { ...one, hp: undefined } })).toBeNull();
    const { hp, ...short } = one;
    expect(hp).toBeDefined();
    expect(totalsOf({ totals: short })).toBeNull();
    expect(totalsOf({ totals: { ...one, extra: 1 } })).toBeNull();
    expect(totalsOf({ totals: { ...one, hp: 1.5 } })).toBeNull();
    expect(totalsOf({ totals: { ...one, hp: "7" } })).toBeNull();
    expect(totalsOf({ totals: { ...one, hp: 1e9 } })).toBeNull();
    expect(totalsOf({ totals: Object.assign(Object.create({ hp: 1 }), { ...short }) })).toBeNull();
  });
});

describe("the remote client", () => {
  it("gives the totals of a best kit to onTotals before it resolves, and leaves them out of the result", async () => {
    const c = BEST[0];
    const made = remoteClient({ answers: served(c.name) });
    try {
      const heard = [];
      const result = await made.client.runScenario(structuredClone(c.request), { onTotals: (totals) => heard.push({ totals, resolved: false }) });
      expect(heard).toHaveLength(1);
      expect(heard[0].totals).toEqual(ANSWERS.cases[c.name][0].totals);
      expect(Object.keys(result)).not.toContain("totals");
    } finally {
      made.client.dispose();
    }
  });

  it("asks for nothing more and says nothing when no callback is given, and a callback that throws does not break the request", async () => {
    const c = BEST[0];
    const plain = remoteClient({ answers: served(c.name) });
    const throwing = remoteClient({ answers: served(c.name) });
    try {
      const without = await plain.client.runScenario(structuredClone(c.request), {});
      const broken = await throwing.client.runScenario(structuredClone(c.request), {
        onTotals: () => {
          throw new Error("a bug of the page");
        },
      });
      expect(Object.keys(broken)).toEqual(Object.keys(without));
      expect(broken.kit).toEqual(without.kit);
    } finally {
      plain.client.dispose();
      throwing.client.dispose();
    }
  });
});
