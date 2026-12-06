// The part of Every slot of the service's stream, turned into the message the optimizer's worker would have sent (remote/service.js: slotsMessage), and the mark a swap can carry in it: the service says
// `below_haste: true` on a swap whose kit counts less worn haste than the best haste the visitor owns (a swap that takes off the haste item, for a build that the rule `haste.wear_best` holds), and the page's protocol
// reads it as `belowHaste: true`. An answer that has no mark (every level-50 answer, every build the rule does not hold) is the message it was. A mark of any other value is given on as it is, so that the protocol's
// check of the reply refuses it as a bad reply: the whole path, the message and then the check the client puts every reply through, is what these cases hold.

import { describe, expect, it } from "vitest";
import { KIT_PLACE_NAMES, validateFromWorker } from "../pipeline/trioforge/site/static/engine/protocol.js";
import { slotsMessage } from "../pipeline/trioforge/site/static/remote/service.js";

const swap = (ident, delta, delta_value, more = {}) => ({ ident, delta, delta_value, ...more });
/** The part of the stream of type slots: 22 rows, with the swaps given for the places named. */
const part = (swaps = {}) => ({
  type: "slots",
  limit: 3,
  rows: KIT_PLACE_NAMES.map((place, index) => ({ place, index, current: index === 2 ? "w90008@4" : null, swaps: swaps[index] ?? [] })),
});
const expectation = { id: 4, kind: "scenario", mode: "every-slot", owned: [["w90008@4", 1], ["w90007@4", 2]], tierMode: { mode: "ready4" }, limit: 3 };

describe("slotsMessage", () => {
  it("gives belowHaste: true on a swap whose part says below_haste: true, and no field at all on a swap whose part has no such key", () => {
    const message = slotsMessage(part({ 2: [swap("w90007@4", "125/3", 125 / 3, { below_haste: true }), swap("w90009@4", "10/1", 10), swap("w90004@4", "-3/1", -3)] }), 4, 12);
    expect(message.rows[2].swaps).toEqual([
      { ident: "w90007@4", delta: "125/3", deltaValue: 125 / 3, belowHaste: true },
      { ident: "w90009@4", delta: "10/1", deltaValue: 10 },
      { ident: "w90004@4", delta: "-3/1", deltaValue: -3 },
    ]);
    expect(Object.keys(message.rows[2].swaps[1])).toEqual(["ident", "delta", "deltaValue"]);
    expect(Object.keys(message.rows[2].swaps[2])).toEqual(["ident", "delta", "deltaValue"]);
  });

  it("gives on whatever below_haste a swap has, as it is: the check of the protocol is the one that refuses a value that is not true", () => {
    for (const value of [false, "true", "yes", 1, null, 0, {}]) {
      const message = slotsMessage(part({ 2: [swap("w90007@4", "5/1", 5, { below_haste: value })] }), 4, 12);
      expect(message.rows[2].swaps[0], JSON.stringify(value)).toEqual({ ident: "w90007@4", delta: "5/1", deltaValue: 5, belowHaste: value });
      expect(Object.keys(message.rows[2].swaps[0]), JSON.stringify(value)).toEqual(["ident", "delta", "deltaValue", "belowHaste"]);
    }
  });

  it("is refused as a bad reply, by the check that the client puts every reply through, for every value of below_haste but true; true is accepted", () => {
    for (const value of [false, "true", "yes", 1, null, 0, {}]) {
      const message = slotsMessage(part({ 2: [swap("w90007@4", "5/1", 5, { below_haste: value })] }), 4, 12);
      expect(() => validateFromWorker(message, expectation), JSON.stringify(value)).toThrow(/a swap that says it is below the best haste says it with true/);
    }
    const accepted = validateFromWorker(slotsMessage(part({ 2: [swap("w90007@4", "5/1", 5, { below_haste: true })] }), 4, 12), expectation);
    expect(accepted.rows[2].swaps).toEqual([{ ident: "w90007@4", delta: "5/1", deltaValue: 5, belowHaste: true }]);
  });

  it("refuses a part whose second swap has a mark that is not true, though the first swap's mark is", () => {
    const message = slotsMessage(part({ 2: [swap("w90007@4", "125/3", 125 / 3, { below_haste: true }), swap("w90009@4", "10/1", 10, { below_haste: "true" })] }), 4, 12);
    expect(() => validateFromWorker(message, expectation)).toThrow(/a swap that says it is below the best haste says it with true/);
  });

  it("is a message that has what it had for a part with no mark: the same fields in the same order, the rows as they were", () => {
    const plain = part({ 2: [swap("w90007@4", "5/1", 5)], 11: [swap("w90009@4", "-1/2", -0.5)] });
    const message = slotsMessage(plain, 4, 12);
    expect(Object.keys(message)).toEqual(["v", "type", "id", "kind", "mode", "rows", "elapsedMs"]);
    expect(message.rows.map((row) => Object.keys(row))).toEqual(plain.rows.map(() => ["place", "index", "current", "swaps"]));
    expect(message.rows[11].swaps).toEqual([{ ident: "w90009@4", delta: "-1/2", deltaValue: -0.5 }]);
    expect(message.elapsedMs).toBe(12);
  });

  it("makes a message that the protocol takes, mark and all, held to the request it answers", () => {
    const message = slotsMessage(part({ 2: [swap("w90007@4", "125/3", 125 / 3, { below_haste: true })] }), 4, 12);
    const clean = validateFromWorker(message, expectation);
    expect(clean.rows[2].swaps).toEqual([{ ident: "w90007@4", delta: "125/3", deltaValue: 125 / 3, belowHaste: true }]);
  });
});
