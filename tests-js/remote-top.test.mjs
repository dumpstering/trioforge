// The remote client in a world whose top is +11: the list of files says it (`top_tier`, absent is 10), the client holds its requests and the replies it reads to it, and nothing about a world that says
// nothing moves (remote-requests.test.mjs and remote-client.test.mjs hold that: a request at +11 is refused there, and nothing is sent). The requests of a world of 11 are the same documents, with a tier
// of 11 where the page asks for one; the service (pipeline/trioforge/service/) refuses above the world's top as well, so the client's check is a first one, made before anything is sent.

import { describe, expect, it } from "vitest";
import { cases } from "./remote-cases.mjs";
import { readJson, remoteClient, remoteManifest } from "./remote-harness.mjs";

const ANSWERS = readJson("fixtures/site/remote-answers.json");
const ALL = cases();
const caseNamed = (start) => ALL.find((c) => c.name.startsWith(start));
const BEST = caseNamed("best-kit/00");
const EQUIP = caseNamed("equip-now/00");
const request = (c = BEST) => structuredClone(c.request);

const manifestOf = (top) => ({ ...remoteManifest(), ...(top === undefined ? {} : { top_tier: top }) });
/** The recorded answer to a best kit, with every item of its kit at `tier`: what a service of a world of 11 says to a request for a pool at +11. */
const answerAt = (tier) => {
  const answer = structuredClone(ANSWERS.cases[BEST.name][0]);
  answer.kit = answer.kit.map((ident) => (ident === null ? null : ident.replace(/@\d+$/, `@${tier}`)));
  return answer;
};
const serving = (tier) => (path, body) => (path === "/best-kit" && JSON.parse(body).tier === tier ? answerAt(tier) : undefined);

describe("a best kit at +11", () => {
  it("goes to the service and comes back as the kit it says, when the list of files says the world's top is 11", async () => {
    const made = remoteClient({ manifest: manifestOf(11), answers: serving(11) });
    const result = await made.client.runScenario({ ...request(), tier: 11 });
    expect(made.calls).toHaveLength(1);
    expect(JSON.parse(made.calls[0].body)).toMatchObject({ tier: 11, trio: "pal-mnk-ber" });
    expect(result.kit.filter((ident) => ident !== null).every((ident) => ident.endsWith("@11"))).toBe(true);
    expect(result.kit.some((ident) => ident !== null)).toBe(true);
  });

  it("is refused when the list says nothing about the top, or says 10: a bad request, in the protocol's words, and nothing is sent", async () => {
    for (const top of [undefined, 10]) {
      const made = remoteClient({ manifest: manifestOf(top), answers: serving(11) });
      await expect(made.client.runScenario({ ...request(), tier: 11 }), String(top)).rejects.toMatchObject({ code: "bad-request", message: expect.stringContaining("from 0 to 10") });
      expect(made.calls, String(top)).toEqual([]);
    }
  });

  it("is refused above the ceiling in a world of 11, with nothing sent", async () => {
    const made = remoteClient({ manifest: manifestOf(11), answers: serving(12) });
    await expect(made.client.runScenario({ ...request(), tier: 12 })).rejects.toMatchObject({ code: "bad-request" });
    expect(made.calls).toEqual([]);
  });

  it("is refused before it is even queued once an earlier request has told the client the world's top (a first request is refused when the list is read, which is after it was queued)", async () => {
    const made = remoteClient({ manifest: manifestOf(10), answers: serving(4) });
    await expect(made.client.runScenario({ ...request(), tier: 11 })).rejects.toMatchObject({ code: "bad-request" });
    expect(made.client.stats().solves).toBe(1); // (it reached the dispatch, where the list of files is read and the top is known)
    await expect(made.client.runScenario({ ...request(), tier: 11 })).rejects.toMatchObject({ code: "bad-request", message: expect.stringContaining("from 0 to 10") });
    expect(made.client.stats().solves).toBe(1); // (the second never got there)
    expect(made.calls).toEqual([]);
  });
});

describe("a reply of a world of 11", () => {
  it("is held to the tier of the request as before: a pool at +4 answered with items at +11 is refused even in a world of 11", async () => {
    const made = remoteClient({ manifest: manifestOf(11), answers: (path, body) => (path === "/best-kit" ? answerAt(11) : undefined) });
    await expect(made.client.runScenario({ ...request(), tier: 4 })).rejects.toMatchObject({ code: "protocol" }); // (a pool at +4 answered with items at +11)
  });

  it("is refused in a world of 10 when it names an item at +11, whatever the request was", async () => {
    const made = remoteClient({ manifest: manifestOf(10), answers: (path, body) => (path === "/best-kit" ? answerAt(11) : undefined) });
    await expect(made.client.runScenario({ ...request() })).rejects.toMatchObject({ code: "protocol" });
  });
});

describe("the gear that the visitor owns, at +11", () => {
  const owning = (ident) => ({ ...request(EQUIP), owned: [[ident, 1], ...request(EQUIP).owned.filter(([other]) => other !== ident)] });

  it("is sent to the service in a world of 11 (the owned set of an Upgrade request names the item at its tier)", async () => {
    const made = remoteClient({ manifest: manifestOf(11) });
    await made.client.runScenario(owning("w90003@11")).catch(() => {});
    expect(made.calls).toHaveLength(1);
    expect(JSON.parse(made.calls[0].body).owned).toContainEqual(["w90003@11", 1]);
    expect(made.calls[0].path).toBe("/upgrade");
  });

  it("is refused in a world of 10, with nothing sent", async () => {
    const made = remoteClient({ manifest: manifestOf(10) });
    await expect(made.client.runScenario(owning("w90003@11"))).rejects.toMatchObject({ code: "bad-request" });
    expect(made.calls).toEqual([]);
  });
});
