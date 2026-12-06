// The remote evaluator (static/remote/kitvalue.js): the functions the page calls for a shared kit, the best buffs, the exchange rates and the order of motes, with the service behind them. The answers it gives for
// the service's real answers are held to the browser's evaluator in remote-results.test.mjs; this holds what it does around them.

import { describe, expect, it } from "vitest";
import { Rational } from "../pipeline/trioforge/site/static/engine/rational.js";
import { cases } from "./remote-cases.mjs";
import { readJson, remoteKit, serviceFetch } from "./remote-harness.mjs";

const ANSWERS = readJson("fixtures/site/remote-answers.json");
const ALL = cases();
const caseNamed = (start) => ALL.find((c) => c.name.startsWith(start));
const VALUE = caseNamed("kit/value a bow");
const MOTES = caseNamed("kit/motes the order of motes of a small kit");
const answerOf = (c, at = 0) => ANSWERS.cases[c.name][at];
const refusal = (status, error) => new Response(JSON.stringify({ error }), { status, headers: { "content-type": "application/json" } });

describe("loadKitBundle", () => {
  it("loads nothing: the service has the data, and what comes back is the trio and the level the other functions read", async () => {
    const made = remoteKit();
    expect(await made.kit.loadKitBundle({ manifest: {}, trio: "pal-mnk-ber", level: 50, fetchImpl: () => { throw new Error("nothing is fetched"); } })).toEqual({ remote: true, trio: "pal-mnk-ber", level: 50 });
    expect(made.calls).toEqual([]);
  });

  it("takes the trio from a bundle of the site as well (the page holds one for the weights): its class codes", async () => {
    const made = remoteKit({ answers: () => answerOf(VALUE) });
    await made.kit.valueOfKit({ ...VALUE.args, bundle: { trio: ["PAL", "MNK", "BER"], level: 50, roles: {} } });
    expect(JSON.parse(made.calls[0].body)).toMatchObject({ trio: "pal-mnk-ber", level: 50 });
    const other = remoteKit({ answers: () => answerOf(VALUE) });
    await other.kit.valueOfKit({ ...VALUE.args, bundle: { remote: true, trio: "clr-shd-shm", level: 50 } });
    expect(JSON.parse(other.calls[0].body)).toMatchObject({ trio: "clr-shd-shm" });
  });
});

describe("the value of a shared kit", () => {
  it("is the browser's answer: what is left out is said by place and reason, and the Bow marker is named", async () => {
    const made = remoteKit({ answers: () => answerOf(VALUE) });
    const value = await made.kit.valueOfKit(structuredClone(VALUE.args));
    expect(Object.keys(value)).toEqual(["value", "F", "buffs", "counted", "left", "setup", "hasteAssumed", "exact", "evaluations", "named"]);
    expect(value.named).toBe(true);
    const plain = remoteKit({ answers: () => answerOf(caseNamed("kit/value an Ogre")) });
    const answer = await plain.kit.valueOfKit(structuredClone(caseNamed("kit/value an Ogre").args));
    expect("named" in answer).toBe(false); // (a kit with no marker has the keys it had)
    const left = ANSWERS.cases[caseNamed("kit/value clr-shd-shm").name][0].left;
    const shuffled = await remoteKit({ answers: () => answerOf(caseNamed("kit/value clr-shd-shm")) }).kit.valueOfKit(structuredClone(caseNamed("kit/value clr-shd-shm").args));
    expect(shuffled.left).toEqual(left.map(({ index, reason }) => ({ slotIndex: index, reason })));
  });

  it("is refused for an item the service's table does not have, in the service's words, and the error is a ServiceError of the same code the page reads", async () => {
    const words = "An item of the kit is not in the item table.";
    const made = remoteKit({ answers: () => refusal(400, { code: "unknown-item", message: words, field: "kit" }) });
    const error = await made.kit.bestBuffsOfKit(structuredClone(caseNamed("kit/best_buffs").args)).catch((e) => e);
    expect(error).toMatchObject({ code: "bad-request", message: words });
  });

  it("is a release that changed (409): the error says the data was updated, as the page says it for any other part", async () => {
    const made = remoteKit({ answers: () => refusal(409, { code: "release-changed", message: "x" }) });
    const error = await made.kit.ratesOfKit(structuredClone(caseNamed("kit/rates").args)).catch((e) => e);
    expect(error).toMatchObject({ code: "engine-load", dataUpdated: true });
  });

  it("is a service that cannot be reached: a plain sentence, and the page's own 'could not be worked out' stays", async () => {
    const made = remoteKit({
      answers: () => {
        throw new TypeError("Failed to fetch");
      },
    });
    expect(await made.kit.valueOfKit(structuredClone(VALUE.args)).catch((e) => e)).toMatchObject({ code: "unavailable", message: "The calculation is not available now." });
  });

  it("sends the release the page was built for and nothing of the bundle or the records", async () => {
    const made = remoteKit({ answers: () => answerOf(VALUE) });
    await made.kit.valueOfKit({ ...structuredClone(VALUE.args), records: new Map([["w1", { name: "an item" }]]) });
    const body = made.calls[0].body;
    expect(JSON.parse(body).expect_release).toBe("data-2026-10-14");
    expect(body).not.toContain("an item");
    expect(body).not.toContain("roles");
  });
});

describe("the walk of the motes", () => {
  it("gives each line as the browser's walk does (the exact values are Rationals), then null, and says how it ended", async () => {
    const made = remoteKit({ answers: () => answerOf(MOTES) });
    const walk = await made.kit.moteWalkOf(structuredClone(MOTES.args));
    const recorded = answerOf(MOTES);
    expect(walk.start).toBeInstanceOf(Rational);
    expect(walk.start.toString()).toBe(recorded.start);
    expect(walk.ending()).toBeNull();
    expect(walk.nextRun()).toBeNull();
    expect(walk.spent()).toBe(0);
    const total = recorded.spent;
    const lines = [];
    for (let step = walk.step(); step !== null; step = walk.step()) {
      lines.push(step);
      expect(walk.spent()).toBe(step.spent);
      expect(walk.left()).toBe(recorded.left + (total - step.spent));
      expect(step.gain.toNumber()).toBeTypeOf("number");
      expect(step.moved.every(([name, amount]) => typeof name === "string" && amount instanceof Rational)).toBe(true);
    }
    expect(lines.map((step) => step.index)).toEqual(lines.map((_step, at) => at + 1));
    expect(lines.map((step) => [step.place, step.key, step.from, step.to])).toEqual(recorded.steps.map((step) => [step.index, step.key, step.from, step.to]));
    expect(walk.ending()).toBe(recorded.ending);
    expect(walk.left()).toBe(recorded.left);
    expect(walk.step()).toBeNull(); // (it stays over)
  });

  it("is one request for the whole order: the page works through it in slices, with nothing more asked of the service", async () => {
    const made = remoteKit({ answers: () => answerOf(MOTES) });
    const walk = await made.kit.moteWalkOf(structuredClone(MOTES.args));
    while (walk.step() !== null);
    expect(made.calls).toHaveLength(1);
    expect(made.calls[0].path).toBe("/kit/motes");
  });

  it("asks for the buffs held fixed and the number of motes, and for no more than the page gave", async () => {
    const made = remoteKit({ answers: () => answerOf(MOTES) });
    await made.kit.moteWalkOf({ ...structuredClone(MOTES.args), chosen: [10, 20], motes: 8 });
    expect(JSON.parse(made.calls[0].body)).toMatchObject({ chosen: [10, 20], motes: 8 });
    const none = serviceFetch({ answers: () => answerOf(MOTES) });
    expect(none.calls).toEqual([]);
  });
});
