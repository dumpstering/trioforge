// The level a page asks the service about is the level its data says (the `level` of the request that a section gives the client, the `level` of the bundle of the trio that the evaluator is given), never a number of the
// client's own: the page doubles of the suite (fixtures/site/remote-requests.json and remote-answers.json) are the frozen level-50 world's, so a client that wrote 50 itself would pass every test that replays them. Each case is
// run again at level 55 and every body that leaves has to say 55 (the answers are not read: what the client sends is the question).

import { describe, expect, it } from "vitest";
import { cases } from "./remote-cases.mjs";
import { driveRemote, readJson } from "./remote-harness.mjs";

const ALL = cases();
const ANSWERS = readJson("fixtures/site/remote-answers.json");

/** A case with its level changed: the request of a scenario, or the bundle of the view an evaluator's call is given. */
const atLevel = (c, level) => (c.call === "runScenario" ? { ...c, request: { ...c.request, level } } : { ...c, args: { ...c.args, bundle: { ...c.args.bundle, level } } });

/**
 * A case driven at a level. The walk of the motes of a kit whose buffs are not given finds them first, and no one answers that question here, so the case would end before it sent its own: such a case is driven
 * from the walk itself, with the buffs the case holds fixed (the ones of its reference), so that every case sends the request it is about.
 */
const driven = (c, level) => {
  const at = atLevel(c, level);
  return c.call === "moteWalkOf" && c.findBuffs ? driveRemote({ ...at, findBuffs: false, args: { ...at.args, chosen: c.reference.browser.buffs } }) : driveRemote(at);
};
/** The four paths of the service, as the transport sends them. */
const PATHS = ["/best-kit", "/upgrade", "/kit/value", "/kit/motes"].sort();

describe("the level of a request", () => {
  it("is the level of the data of the page, in every body that leaves for the best kit, the Upgrade modes and the evaluator's questions: every case sends a body at each level, and each path of the service is sent", async () => {
    let bodies = 0;
    const paths = { 55: new Set(), 60: new Set() };
    for (const c of ALL) {
      for (const level of [55, 60]) {
        const { calls } = await driven(c, level);
        expect(calls.length, `${c.name} sends a body at ${level}`).toBeGreaterThanOrEqual(1);
        if (c.mote) expect(calls.map((call) => call.path), `${c.name} asks for the order of the motes at ${level}`).toContain("/kit/motes"); // (each walk of the motes, not only the one that holds buffs of its own)
        for (const call of calls) {
          expect(JSON.parse(call.body).level, `${c.name} ${call.path} at ${level}`).toBe(level);
          paths[level].add(call.path);
          bodies += 1;
        }
      }
    }
    expect(bodies).toBeGreaterThanOrEqual(2 * ALL.length);
    for (const level of [55, 60]) expect([...paths[level]].sort(), `the paths sent at ${level}`).toEqual(PATHS);
  });

  it("is the level of the data in the body of the buffs the kit has when they are chosen best, which the walks of the motes do not send (they hold the buffs of their case): answered, at each level", async () => {
    const asked = ALL.filter((c) => c.call === "bestBuffsOfKit");
    expect(asked.length, "the cases that ask for the best buffs of a kit").toBeGreaterThanOrEqual(2);
    for (const c of asked) {
      for (const level of [55, 60]) {
        // the answer is the case's own recorded one: the same view, and no level in it (the answers carry the versions, and no level), so it matches the question at any level
        const { result, error, calls } = await driveRemote(atLevel(c, level), { answers: () => ANSWERS.cases[c.name][0] });
        expect(error, `${c.name} at ${level} was answered`).toBeUndefined();
        expect(result.buffs.length, `${c.name} at ${level} has the buffs of the answer`).toBeGreaterThan(0);
        expect(calls.map((call) => call.path), `${c.name} at ${level}`).toEqual(["/kit/value"]);
        const body = JSON.parse(calls[0].body);
        expect([body.want, body.level], `${c.name} at ${level}: the mode and the level of the body`).toEqual(["best_buffs", level]);
      }
    }
  });

  it("is the level of the data in both questions of a walk of the motes that finds the buffs first: the best buffs, and then the order of the motes under them", async () => {
    const finding = ALL.filter((c) => c.call === "moteWalkOf" && c.findBuffs);
    expect(finding.length, "the walks that find the buffs of their kit first").toBeGreaterThanOrEqual(1);
    for (const c of finding) {
      for (const level of [55, 60]) {
        const bestBuffs = ANSWERS.cases[ALL.find((one) => one.call === "bestBuffsOfKit").name][0];
        const { calls } = await driveRemote(atLevel(c, level), { answers: (path, body) => (JSON.parse(body).want === "best_buffs" ? bestBuffs : undefined) });
        const wanted = calls.map((call) => [call.path, JSON.parse(call.body).want ?? null, JSON.parse(call.body).level]);
        expect(wanted[0], `${c.name} at ${level}: the first question is the best buffs`).toEqual(["/kit/value", "best_buffs", level]);
        expect(wanted.length, `${c.name} at ${level}: the walk goes on to ask for the motes`).toBeGreaterThanOrEqual(2);
        expect(wanted[1].slice(0, 1), `${c.name} at ${level}`).toEqual(["/kit/motes"]);
        for (const [, , asked] of wanted) expect(asked).toBe(level);
      }
    }
  });

  it("is not the level of the doubles: the cases are at 50, and a case at 55 sends nothing that says 50", async () => {
    for (const c of ALL) {
      const { calls } = await driven(c, 55);
      expect(calls.length, c.name).toBeGreaterThanOrEqual(1);
      for (const call of calls) expect(call.body, `${c.name} ${call.path}`).not.toMatch(/"level":50/);
    }
  });
});
