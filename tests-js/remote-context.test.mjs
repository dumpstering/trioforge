// The call for the address of the service and the release of the page (the list of files, which the transport reads once) is part of every call that the client and the evaluator make, so it has the signal
// and the time limit of the call it serves: a call that is taken back, replaced or timed out while it waits for the context ends then, whatever the context is doing, and a second try reads the list again
// (a context that stalls is not waited for by the next call). And a job that was cancelled while it waited for the context sends no event: not that it was sent, not a stage of its progress, and nothing to the service.

import { afterEach, describe, expect, it, vi } from "vitest";
import { createEngineClient } from "../pipeline/trioforge/site/static/remote/client.js";
import { createKit } from "../pipeline/trioforge/site/static/remote/kitvalue.js";
import { createService } from "../pipeline/trioforge/site/static/remote/transport.js";
import { cases } from "./remote-cases.mjs";
import { PAGE, readJson, remotePage, serviceFetch } from "./remote-harness.mjs";

afterEach(() => {
  vi.useRealTimers();
});

const ANSWERS = readJson("fixtures/site/remote-answers.json");
const ALL = cases();
const caseNamed = (start) => ALL.find((c) => c.name.startsWith(start));
const BEST = caseNamed("best-kit/00");
const PATH = caseNamed("farm-path/00");
const VALUE = caseNamed("kit/value a bow");
const RATES = caseNamed("kit/rates");
const BUFFS = caseNamed("kit/best_buffs");
const MOTES = caseNamed("kit/motes the order of motes of a small kit");
const answerOf = (c, at = 0) => ANSWERS.cases[c.name][at];
const MANIFEST = "/engine-manifest.json";

/**
 * The service as the tests have it, with a list of files that can be made to stall: while `state.stalled` the request for it is not answered, and takes no notice of its signal (a fetch that is stuck, whatever the
 * page does about it). `state.manifests` counts the requests for the list, `state.held` has the ones that are waiting.
 */
function stalling(answers) {
  const served = serviceFetch({ answers });
  const state = { stalled: true, manifests: 0, signals: [] };
  const fetchImpl = (url, init = {}) => {
    if (new URL(String(url), PAGE).pathname === MANIFEST) {
      state.manifests += 1;
      state.signals.push(init.signal);
      if (state.stalled) return new Promise(() => {});
    }
    return served.fetchImpl(url, init);
  };
  return { ...served, state, fetchImpl };
}

function clientOver(made, options = {}) {
  const dom = remotePage();
  return createEngineClient({ window: dom.window, document: dom.window.document, fetch: made.fetchImpl, consent: { ask: async () => true, updated() {}, close() {} }, storage: null, ...options });
}

const kitOver = (made) => createKit(createService({ fetch: made.fetchImpl, window: remotePage().window, location: PAGE }), { consent: { granted: () => true, grant() {} } });
const CALLS = [["valueOfKit", VALUE], ["bestBuffsOfKit", BUFFS], ["ratesOfKit", RATES], ["moteWalkOf", MOTES]];

describe("the evaluator, with a list of files that does not come", () => {
  it("ends a call whose signal ends while the list is awaited, at once, as the page's own doing (an AbortError), and the list is not asked for again by a call that follows it", async () => {
    vi.useFakeTimers();
    for (const [call, c] of CALLS) {
      const made = stalling(() => answerOf(c));
      const kit = kitOver(made);
      const controller = new AbortController();
      const asked = kit[call](structuredClone(c.args), { signal: controller.signal }).catch((e) => e);
      await vi.advanceTimersByTimeAsync(1_000);
      controller.abort();
      const error = await Promise.race([asked, vi.advanceTimersByTimeAsync(50).then(() => "still waiting")]);
      expect(error, `${call} was left waiting for the list of files`).not.toBe("still waiting");
      expect(error.name, call).toBe("AbortError");
      // a second try, with the list there now, works at once: it does not wait for the list that was stuck
      made.state.stalled = false;
      const done = await kit[call](structuredClone(c.args));
      expect(done, call).toBeDefined();
      expect(made.state.manifests, call).toBe(2);
      expect(made.state.signals[0].aborted, `${call}: the request for the list of the first call was ended with it`).toBe(true);
    }
  });

  it("ends a call that is not answered within its limit as the page's 'could not be worked out' state, and the next one works", async () => {
    vi.useFakeTimers();
    for (const [call, c] of CALLS) {
      const made = stalling(() => answerOf(c));
      const kit = kitOver(made);
      const asked = kit[call](structuredClone(c.args)).catch((e) => e);
      await vi.advanceTimersByTimeAsync(25_500);
      const error = await Promise.race([asked, vi.advanceTimersByTimeAsync(50).then(() => "still waiting")]);
      expect(error, `${call} was left waiting for the list of files for ever`).not.toBe("still waiting");
      expect(["watchdog", "unavailable"], call).toContain(error.code);
      expect(error.message.length, call).toBeGreaterThan(10);
      made.state.stalled = false;
      expect(await kit[call](structuredClone(c.args)), call).toBeDefined();
    }
  });

  it("does not leave a call waiting for the list when the list comes after the call was ended: nothing is sent for it", async () => {
    for (const [call, c] of CALLS.slice(0, 2)) {
      let release = null;
      const served = serviceFetch({ answers: () => answerOf(c) });
      const fetchImpl = (url, init = {}) =>
        new URL(String(url), PAGE).pathname === MANIFEST ? new Promise((resolve) => (release = () => resolve(served.fetchImpl(url, init)))) : served.fetchImpl(url, init);
      const kit = createKit(createService({ fetch: fetchImpl, window: remotePage().window, location: PAGE }), { consent: { granted: () => true, grant() {} } });
      const controller = new AbortController();
      const asked = kit[call](structuredClone(c.args), { signal: controller.signal }).catch((e) => e);
      await vi.waitFor(() => expect(release).not.toBeNull());
      controller.abort();
      expect((await asked).name, call).toBe("AbortError");
      release();
      await new Promise((done) => setTimeout(done, 20));
      expect(served.calls, `${call}: a call that was ended sent its request all the same`).toEqual([]);
    }
  });
});

describe("the client, with a list of files that does not come", () => {
  it("ends a request that is taken back while the list is awaited, and a second request does not wait for the list that was stuck", async () => {
    vi.useFakeTimers();
    for (const c of [BEST, PATH]) {
      const made = stalling(() => answerOf(c));
      const client = clientOver(made);
      const controller = new AbortController();
      const first = client.runScenario(structuredClone(c.request), { signal: controller.signal }).catch((e) => e);
      await vi.advanceTimersByTimeAsync(1_000);
      controller.abort();
      expect((await first).code, c.name).toBe("cancelled");
      expect(made.state.signals[0].aborted, `${c.name}: the request for the list was ended with the request`).toBe(true);
      made.state.stalled = false;
      const second = await client.runScenario(structuredClone(c.request));
      expect(second.mode, c.name).toBe(c.request.mode);
      expect(made.state.manifests, c.name).toBe(2);
      client.dispose();
    }
  });

  it("ends a request whose list does not come by its limit, as the page's 'could not be worked out' state (the watchdog, or the service that is not there), and a second try works", async () => {
    vi.useFakeTimers();
    const made = stalling(() => answerOf(BEST));
    const client = clientOver(made);
    const request = { ...structuredClone(BEST.request), budgetMs: 5_000 };
    const first = client.runScenario(request).catch((e) => e);
    await vi.advanceTimersByTimeAsync(25_500); // (the list has its own limit, 20 seconds, which ends the wait before the request's: it is not sent)
    const error = await Promise.race([first, vi.advanceTimersByTimeAsync(50).then(() => "still waiting")]);
    expect(error, "the request was left waiting for the list of files for ever").not.toBe("still waiting");
    expect(["watchdog", "unavailable"]).toContain(error.code);
    made.state.stalled = false;
    expect((await client.runScenario(structuredClone(BEST.request))).mode).toBe("best-kit");
    client.dispose();
  });
});

describe("a job that was cancelled while it waited for the context", () => {
  /** A list of files that comes when the test says so, and the service behind it. */
  function late(answers) {
    const served = serviceFetch({ answers });
    const held = [];
    const fetchImpl = (url, init = {}) => (new URL(String(url), PAGE).pathname === MANIFEST ? new Promise((resolve) => held.push(() => resolve(served.fetchImpl(url, init)))) : served.fetchImpl(url, init));
    return { ...served, fetchImpl, held, open: () => held.splice(0).forEach((release) => release()) };
  }

  it("is told nothing and sends nothing when a newer request replaces it: not that it was sent, not a stage of progress, no request to the service", async () => {
    const made = late((path, body) => answerOf(BEST));
    const client = clientOver(made);
    const first = { onSent: vi.fn(), onProgress: vi.fn() };
    const second = { onSent: vi.fn(), onProgress: vi.fn() };
    const one = client.runScenario(structuredClone(BEST.request), { ...first, replaceWaiting: true }).catch((e) => e);
    await vi.waitFor(() => expect(made.held.length).toBeGreaterThan(0));
    const two = client.runScenario({ ...structuredClone(BEST.request), budgetMs: 59_000 }, { ...second, replaceWaiting: true }).catch((e) => e);
    expect((await one).code).toBe("cancelled");
    await vi.waitFor(() => expect(made.held.length).toBe(2)); // (the list is asked for again: the replaced request's wait for it was ended with it)
    made.open();
    const result = await two;
    expect(result.mode).toBe("best-kit");
    expect(first.onSent, "the replaced request was told it was sent").not.toHaveBeenCalled();
    expect(first.onProgress, "the replaced request was told of its progress").not.toHaveBeenCalled();
    expect(made.calls.map((one) => JSON.parse(one.body).budget_ms)).toEqual([59_000]);
    expect(second.onSent).toHaveBeenCalledTimes(1);
    client.dispose();
  });

  it("is told nothing and sends nothing when it is taken back (its signal), and when every request is cancelled", async () => {
    for (const how of ["signal", "cancel"]) {
      const made = late(() => answerOf(PATH));
      const client = clientOver(made);
      const events = { onSent: vi.fn(), onProgress: vi.fn(), onStep: vi.fn() };
      const controller = new AbortController();
      const asked = client.runScenario(structuredClone(PATH.request), { ...events, signal: controller.signal }).catch((e) => e);
      await vi.waitFor(() => expect(made.held.length).toBeGreaterThan(0));
      if (how === "signal") controller.abort();
      else client.cancel();
      expect((await asked).code, how).toBe("cancelled");
      made.open();
      await new Promise((done) => setTimeout(done, 30));
      expect(events.onSent, how).not.toHaveBeenCalled();
      expect(events.onProgress, how).not.toHaveBeenCalled();
      expect(events.onStep, how).not.toHaveBeenCalled();
      expect(made.calls, how).toEqual([]);
      client.dispose();
    }
  });

  it("is told what it ought to when it is not cancelled: sent once, then its progress, then its answer", async () => {
    const made = late(() => answerOf(BEST));
    const client = clientOver(made);
    const events = { onSent: vi.fn(), onProgress: vi.fn() };
    const asked = client.runScenario(structuredClone(BEST.request), events);
    await vi.waitFor(() => expect(made.held.length).toBeGreaterThan(0));
    expect(events.onSent).not.toHaveBeenCalled();
    made.open();
    expect((await asked).mode).toBe("best-kit");
    expect(events.onSent).toHaveBeenCalledTimes(1);
    expect(events.onProgress).toHaveBeenCalled();
    client.dispose();
  });
});
