// The remote client gives the page what the browser's engine client gives it, for a set of cases drawn from the fixtures that hold the engine to Python (tests-js/remote-cases.mjs): the best kits of
// whole-pool views with weights and buff choices and reincarnations, the four Upgrade modes under weights (Equip now, the farm path step by step, the best 2 and 3 sets, Every slot), and the kit math.
//
// The remote client is given the service's REAL answers (fixtures/site/remote-answers.json: made by pipeline/tests/remote_fixture.py with trioforge.service.engine, and held fresh by a test), through a
// fetch that stands for the service; the browser's engine client runs the same request on the real worker core and the real solver of the site fixture. The two results (and every step of a path) are equal in
// every field but the time (DIFFERENCES of remote-harness.mjs, the one list of what may differ). The kit math is held to the answers of the browser's evaluator that fixtures/site/kit-reference.json records.

import loadHighs from "highs";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { cases } from "./remote-cases.mjs";
import { engineClient } from "./remote-engine.mjs";
import { DIFFERENCES, comparable, driveRemote, readJson } from "./remote-harness.mjs";

vi.setConfig({ testTimeout: 180_000 });

const REQUESTS = readJson("fixtures/site/remote-requests.json");
const ANSWERS = readJson("fixtures/site/remote-answers.json");
const ALL = cases();

/** The service's recorded answers to the calls of a case, by the text of the body (what the fetch of the tests answers from). */
function answersOf(name) {
  const sent = REQUESTS.cases.find((c) => c.name === name);
  const recorded = ANSWERS.cases[name];
  return new Map(sent.sends.map((send, at) => [send.body, recorded[at]]));
}

/** The recorded answer as the service sends it: a refusal has its status, anything else is 200. */
const served = (name) => {
  const map = answersOf(name);
  return (path, body) => {
    const answer = map.get(body);
    if (answer !== undefined && !Array.isArray(answer) && answer.error !== undefined && answer.status !== undefined) {
      return new Response(JSON.stringify({ error: answer.error }), { status: answer.status, headers: { "content-type": "application/json" } });
    }
    return answer;
  };
};

let highs;
let browser;
beforeAll(async () => {
  highs = await loadHighs();
  browser = engineClient(highs);
});

describe("the case list", () => {
  it("has a recorded request and a recorded answer for every case, and no other", () => {
    expect(REQUESTS.cases.map((c) => c.name)).toEqual(ALL.map((c) => c.name));
    expect(Object.keys(ANSWERS.cases)).toEqual(ALL.map((c) => c.name));
    expect(new Set(ALL.map((c) => c.name)).size).toBe(ALL.length);
    expect(ANSWERS.release).toBe(REQUESTS.release);
  });

  it("names the one thing that may differ between the two clients' results: the time", () => {
    expect(DIFFERENCES).toEqual(["elapsedMs"]);
  });
});

describe("a scenario request: the remote client and the browser's engine client give the page the same result", () => {
  for (const c of ALL.filter((one) => one.call === "runScenario" && one.sentOnly !== true)) {
    it(c.name, async () => {
      const remote = await driveRemote(c, { answers: served(c.name) });
      expect(remote.error, remote.error?.message).toBeUndefined();
      const steps = [];
      const engine = await browser.runScenario(structuredClone(c.request), { onStep: (step) => steps.push(step) });
      expect(comparable(remote.result)).toEqual(comparable(engine));
      expect(comparable(remote.steps)).toEqual(comparable(steps));
      // what the page reads as the answer: the same fields, none more, whatever the service says besides
      expect(Object.keys(remote.result).sort()).toEqual(Object.keys(engine).sort());
      for (const [at, step] of remote.steps.entries()) expect(Object.keys(step).sort()).toEqual(Object.keys(steps[at]).sort());
      expect(remote.result.v).toBeUndefined();
      expect(remote.result.id).toBeUndefined();
    });
  }
});

describe("a request the fixture's engine has no data for (a trio with a Rogue): the service's answer reaches the page as a result of the same shape", () => {
  for (const c of ALL.filter((one) => one.sentOnly === true)) {
    it(c.name, async () => {
      const remote = await driveRemote(c, { answers: served(c.name) });
      expect(remote.error, remote.error?.message).toBeUndefined();
      expect(Object.keys(remote.result).sort()).toEqual(["F", "buffs", "elapsedMs", "hasteAssumed", "kind", "kit", "label", "mode", "proven", "status", "value"]);
      expect(remote.result).toMatchObject({ kind: "scenario", mode: "best-kit", status: "optimal", proven: true });
    });
  }
});

describe("the kit math: the remote evaluator gives what the browser's evaluator gives (kit-reference.json)", () => {
  for (const c of ALL.filter((one) => one.call !== "runScenario")) {
    it(c.name, async () => {
      const remote = await driveRemote(c, { answers: served(c.name) });
      expect(remote.error, remote.error?.message).toBeUndefined();
      const { browser: recorded } = c.reference;
      expect(remote.result).toEqual(recorded);
      if (c.findBuffs) expect(remote.steps[0]).toMatchObject({ buffs: recorded.buffs, exact: recorded.exact });
    });
  }
});
