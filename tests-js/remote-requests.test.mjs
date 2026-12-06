// What the remote client sends: for every kind of request (the best kit with weights, reincarnations, the backstab choice and the buff set; Equip now; the farm path; the best sets; Every slot; the value of a
// shared kit; the best buffs; the exchange rates; the order of motes) the exact JSON that goes to the service, held to the golden file fixtures/site/remote-requests.json (`node tests-js/remote-requests.mjs`
// writes it, and the pytest test_remote_requests.py holds every body in it to the service's own readers). The text of the body is compared, so the order of the fields and the way a number is written are part of the golden.

import { describe, expect, it } from "vitest";
import { cases } from "./remote-cases.mjs";
import { readJson, remoteClient } from "./remote-harness.mjs";
import { sentFor } from "./remote-requests.mjs";

const GOLDEN = readJson("fixtures/site/remote-requests.json");

describe("the golden", () => {
  it("is what the client sends for every case, call by call, as the text that goes on the wire", async () => {
    const sent = await sentFor();
    expect(sent.map((c) => c.name)).toEqual(GOLDEN.cases.map((c) => c.name));
    for (const [at, c] of sent.entries()) expect(c, c.name).toEqual(GOLDEN.cases[at]);
  });

  it("has every kind of request the page makes", () => {
    const paths = new Set(GOLDEN.cases.flatMap((c) => c.sends.map((send) => send.path)));
    expect([...paths].sort()).toEqual(["/best-kit", "/kit/motes", "/kit/value", "/upgrade"]);
    const bodies = GOLDEN.cases.flatMap((c) => c.sends.map((send) => JSON.parse(send.body)));
    const wants = new Set(bodies.filter((body) => body.want !== undefined).map((body) => body.want));
    expect([...wants].sort()).toEqual(["best_buffs", "rates", "value"]);
    const modes = new Set(bodies.filter((body) => body.mode !== undefined).map((body) => body.mode));
    expect([...modes].sort()).toEqual(["best-sets", "every-slot", "farm-path"]);
    // the choices of a best kit that no shard answers
    const kits = bodies.filter((body) => body.tier !== undefined);
    for (const field of ["weights", "reincarnations", "backstab", "deity"]) expect(kits.some((body) => body[field] !== undefined), field).toBe(true);
    expect(new Set(kits.map((body) => body.buffs))).toEqual(new Set(["own", "group", "raid", "group+enchanter", "own+haste", "group+enchanter+haste", "raid+haste"]));
    expect(bodies.some((body) => body.made_for === "ranged")).toBe(true);
    expect(bodies.some((body) => body.chosen !== undefined && body.motes !== undefined)).toBe(true);
  });

  it("carries the release the page was built for in every request, and the budget the service allows at the most", () => {
    for (const c of GOLDEN.cases) {
      for (const send of c.sends) {
        const body = JSON.parse(send.body);
        expect(body.expect_release, c.name).toBe(GOLDEN.release);
        if (body.budget_ms !== undefined) expect(body.budget_ms).toBeLessThanOrEqual(60_000);
      }
    }
  });
});

describe("the body of a request", () => {
  const first = cases().find((c) => c.name.startsWith("best-kit/00"));
  const bodyOf = async (request, options) => {
    const made = remoteClient(options);
    await made.client.runScenario(structuredClone(request)).catch(() => {});
    return JSON.parse(made.calls[0].body);
  };

  it("leaves out what the page did not ask for, and writes what it did", async () => {
    const plain = structuredClone(first.request);
    delete plain.weights;
    expect(await bodyOf(plain)).toEqual({ trio: "pal-mnk-ber", level: 50, race: "OGR", role: "tank", setup: "dw", tier: 4, evidence: "wiki", buffs: "own", budget_ms: 60_000, expect_release: "data-2026-10-14" });
    const asked = structuredClone(first.request);
    Object.assign(asked.scenario, { reincarnations: 7, backstab: "any", deity: "Tribunal" });
    asked.weights = { multipliers: { AC: 2 }, custom: { HP: 3 }, regenT: 10 };
    expect(await bodyOf({ ...asked, trio: "war-mnk-rog" })).toMatchObject({ reincarnations: 7, backstab: "any", deity: "Tribunal", weights: { multipliers: { AC: 2 }, custom: { HP: 3 }, regenT: 10 } });
  });

  it("gives the service no more time than it allows, whatever the request's budget", async () => {
    expect((await bodyOf({ ...first.request, budgetMs: 300_000 })).budget_ms).toBe(60_000);
    expect((await bodyOf({ ...first.request, budgetMs: 1500 })).budget_ms).toBe(1500);
  });

  it("is made again for each call: nothing of an earlier request is kept in the client", async () => {
    const made = remoteClient();
    await made.client.runScenario(structuredClone(first.request)).catch(() => {});
    await made.client.runScenario(structuredClone({ ...first.request, tier: 0 })).catch(() => {});
    expect(made.calls.map((call) => JSON.parse(call.body).tier)).toEqual([4, 0]);
  });

  it("goes with no cookie, no referrer and no cached copy", async () => {
    const made = remoteClient();
    await made.client.runScenario(structuredClone(first.request)).catch(() => {});
    const { init } = made.calls[0];
    expect(init).toMatchObject({ method: "POST", credentials: "omit", cache: "no-store", referrerPolicy: "no-referrer", headers: { "Content-Type": "application/json" } });
  });

  it("sends Equip now as a farm path of one step, and asks for nothing the browser's client would refuse", async () => {
    const equip = cases().find((c) => c.name.startsWith("equip-now/00"));
    expect(await bodyOf(equip.request)).toMatchObject({ mode: "farm-path", steps: 1, tier_mode: { mode: "ready4" } });
    // the protocol's own refusals come before anything is sent
    const made = remoteClient();
    await expect(made.client.runScenario({ ...first.request, tier: 11 })).rejects.toMatchObject({ code: "bad-request" });
    await expect(made.client.runScenario({ ...first.request, options: { weaponTierRate: 5 } })).rejects.toMatchObject({ code: "unsupported" });
    expect(made.calls).toEqual([]);
  });
});
