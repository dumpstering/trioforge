// The trouble the remote client and the remote evaluator end in, as the visitor reads it: the refusal for want of a piercing weapon (the words are the browser build's), a release that changed
// on the calls of a kit (the page offers the Reload it offers for the rates and the best kit), and the calls that cannot wait for ever (a kit's value, the best buffs, the rates and the order of
// motes have a time limit, and a call whose answer the page no longer wants is ended). The page code that reads these (shared kit, rates, motes) is held in remote-consent.test.mjs and the page tests.

import { afterEach, describe, expect, it, vi } from "vitest";
import { NoPiercerError } from "../pipeline/trioforge/site/static/engine/model.js";
import { createEngineClient } from "../pipeline/trioforge/site/static/remote/client.js";
import { KIT_LIMIT_MS, createKit } from "../pipeline/trioforge/site/static/remote/kitvalue.js";
import { CARRY_MS, HARD_EXTRA_MS, MAX_BUDGET_MS, MAX_WAIT_MS, jobLimitMs } from "../pipeline/trioforge/site/static/remote/service.js";
import { createService } from "../pipeline/trioforge/site/static/remote/transport.js";
import { cases } from "./remote-cases.mjs";
import { PAGE, readJson, remoteClient, remoteKit, remotePage, serviceFetch } from "./remote-harness.mjs";

afterEach(() => {
  vi.useRealTimers();
});

const ANSWERS = readJson("fixtures/site/remote-answers.json");
const ALL = cases();
const caseNamed = (start) => ALL.find((c) => c.name.startsWith(start));
const refusal = (status, error) => new Response(JSON.stringify({ error }), { status, headers: { "content-type": "application/json" } });
const answerOf = (c, at = 0) => ANSWERS.cases[c.name][at];
const VALUE = caseNamed("kit/value a bow");
const RATES = caseNamed("kit/rates");
const BUFFS = caseNamed("kit/best_buffs");
const MOTES = caseNamed("kit/motes the order of motes of a small kit");
const AGAIN = (c) => structuredClone(c.args);
/** The answer of the service after `ms` milliseconds (of the fake clock), as a real fetch gives it: a call that is ended by its signal meanwhile is rejected with the AbortError of the browser. */
const after = (ms, make) => (_path, _body, init) =>
  new Promise((resolve, reject) => {
    const timer = setTimeout(() => resolve(make()), ms);
    init?.signal?.addEventListener("abort", () => {
      clearTimeout(timer);
      reject(new DOMException("aborted", "AbortError"));
    }, { once: true });
  });

// ---- item 6: the words of the refusal for want of a piercing weapon ------------------------------------------------------------------------------------------

describe("the refusal no-piercer", () => {
  const SERVICE_WORDS = "No piercing weapon that a Rogue can use fits where the backstab requirement counts one: pick another build.";

  it("reads to the visitor as the browser build's line does: the main hand for the main-hand requirement, and the two hands and an Any slot for any", async () => {
    const base = caseNamed("best-kit/backstab any").request;
    for (const [mode, where] of [["any", "the main hand, the off hand or an Any slot"], ["main", "the main hand"]]) {
      const made = remoteClient({ answers: () => refusal(422, { code: "no-piercer", message: SERVICE_WORDS }) });
      const request = { ...structuredClone(base), scenario: { ...structuredClone(base.scenario), backstab: mode } };
      const error = await made.client.runScenario(request).catch((e) => e);
      expect(error, mode).toMatchObject({ code: "bad-request" });
      expect(error.message, mode).toBe(`No piercing weapon that a Rogue can use fits ${where} with this race, build and weapon setup.`);
      expect(error.message, mode).toBe(new NoPiercerError(mode).message); // (the browser's own line, made by its model)
      made.client.dispose();
    }
  });

  it("is said so for the page's own check of the words: they begin as the browser's begin, so the page adds the choices that can change it", async () => {
    const made = remoteClient({ answers: () => refusal(422, { code: "no-piercer", message: SERVICE_WORDS }) });
    const error = await made.client.runScenario(structuredClone(caseNamed("best-kit/backstab any").request)).catch((e) => e);
    expect(error.message.startsWith("No piercing weapon that a Rogue can use fits")).toBe(true);
  });

  it("leaves every other refusal in the service's own words", async () => {
    const made = remoteClient({ answers: () => refusal(422, { code: "no-bow", message: "No bow among the owned items can be worn by this race and deity: the bow setup needs one." }) });
    const error = await made.client.runScenario(structuredClone(caseNamed("best-kit/backstab any").request)).catch((e) => e);
    expect(error).toMatchObject({ code: "bad-request", message: "No bow among the owned items can be worn by this race and deity: the bow setup needs one." });
  });
});

// ---- item 5: a release that changed, on the calls of a kit ----------------------------------------------------------------------------------------------------

describe("a release that changed (409) on the calls of a kit", () => {
  const changed = () => refusal(409, { code: "release-changed", message: "The service now has another data release than the one expected." });

  it("marks every call of the evaluator, so that the page offers its Reload: the value, the best buffs, the rates and the order of motes", async () => {
    for (const [call, c] of [["valueOfKit", VALUE], ["bestBuffsOfKit", BUFFS], ["ratesOfKit", RATES], ["moteWalkOf", MOTES]]) {
      const made = remoteKit({ answers: changed });
      const error = await made.kit[call](AGAIN(c)).catch((e) => e);
      expect(error, call).toMatchObject({ code: "engine-load", dataUpdated: true });
      expect(made.calls.map((one) => one.path), call).toEqual([c === MOTES ? "/kit/motes" : "/kit/value"]);
    }
  });
});

// ---- item 4: calls that can wait for ever -----------------------------------------------------------------------------------------------------------------------

describe("the calls of the evaluator have a time limit and can be ended", () => {
  /** A service that never answers: the call stays open until its signal ends it (as a fetch does). */
  function silent() {
    const seen = [];
    const fetchImpl = (url, init = {}) => {
      const address = new URL(String(url), PAGE);
      if (address.pathname === "/engine-manifest.json") return Promise.resolve(serviceFetch().fetchImpl(url, init));
      return new Promise((_resolve, reject) => {
        seen.push({ path: address.pathname.slice(3), signal: init.signal });
        init.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")), { once: true });
      });
    };
    return { seen, kit: createKit(createService({ fetch: fetchImpl, window: remotePage().window, location: PAGE }), { consent: { granted: () => true, grant() {} } }) };
  }

  it("ends a call that is not answered in 35 seconds (the service's 5 for a worker, 20 for the kit and 5 past it, and five more for the way back), as the page's 'could not be worked out'", async () => {
    vi.useFakeTimers();
    for (const [call, c] of [["valueOfKit", VALUE], ["bestBuffsOfKit", BUFFS], ["ratesOfKit", RATES], ["moteWalkOf", MOTES]]) {
      const { kit, seen } = silent();
      const asked = kit[call](AGAIN(c)).catch((e) => e);
      await vi.advanceTimersByTimeAsync(34_000);
      expect(seen, call).toHaveLength(1);
      expect(seen[0].signal.aborted, `${call} is still wanted at 34 seconds`).toBe(false);
      await vi.advanceTimersByTimeAsync(1_500);
      const error = await asked;
      expect(error, call).toMatchObject({ code: "watchdog" });
      expect(seen[0].signal.aborted, call).toBe(true);
      expect(error.message, call).toBe("The server did not answer in time, and the request was stopped.");
    }
  });

  it("waits for the whole of the longest path of a kit in the service (5 s for a worker, 20 of budget, 5 past it) and 5 s more to carry the answer: the limit is that sum, written as it is", () => {
    const waitForWorker = 5;
    const budget = 20;
    const pastIt = 5;
    const wayBack = 5;
    expect(KIT_LIMIT_MS).toBeGreaterThanOrEqual((waitForWorker + budget + pastIt + wayBack) * 1000);
    expect(KIT_LIMIT_MS).toBe(35_000);
  });

  it("is told by the service itself that a kit that held a worker to the end of its time (504, at 30 seconds) did not finish, in the service's words and not in the page's: the page has not given up before", async () => {
    vi.useFakeTimers();
    for (const [call, c] of [["valueOfKit", VALUE], ["bestBuffsOfKit", BUFFS], ["ratesOfKit", RATES], ["moteWalkOf", MOTES]]) {
      const made = remoteKit({ answers: after(30_000, () => refusal(504, { code: "timeout", message: "The service did not finish this in time." })) });
      const asked = made.kit[call](AGAIN(c)).catch((e) => e);
      await vi.advanceTimersByTimeAsync(30_100);
      const error = await asked;
      expect(error, call).toMatchObject({ code: "watchdog", message: "The server did not finish in time, and the request was stopped." });
    }
  });

  it("takes the answer of a kit that comes after the longest the service takes, 4 seconds later (the way back is slow), as the answer it is", async () => {
    vi.useFakeTimers();
    const made = remoteKit({ answers: after(34_000, () => answerOf(VALUE)) });
    const asked = made.kit.valueOfKit(AGAIN(VALUE)).catch((e) => e);
    await vi.advanceTimersByTimeAsync(34_100);
    expect(await asked).toMatchObject({ value: answerOf(VALUE).value });
  });

  it("reads a full pool as busy, try again, never as a time-out: the service says it when its 5 seconds for a worker are over, and the page is still there to hear it", async () => {
    vi.useFakeTimers();
    for (const [call, c] of [["valueOfKit", VALUE], ["bestBuffsOfKit", BUFFS], ["ratesOfKit", RATES], ["moteWalkOf", MOTES]]) {
      const made = remoteKit({ answers: after(5_000, () => refusal(503, { code: "busy", message: "The service is busy.", retry_after: 5 })) });
      const asked = made.kit[call](AGAIN(c)).catch((e) => e);
      await vi.advanceTimersByTimeAsync(5_100);
      const error = await asked;
      expect(error, call).toMatchObject({ code: "busy", retryAfter: 5, message: "The server is busy. Try again in 5 seconds." });
    }
  });

  it("ends a call whose answer the page no longer wants (its signal), at once, and says nothing of it as a fault the page would show", async () => {
    for (const [call, c] of [["valueOfKit", VALUE], ["bestBuffsOfKit", BUFFS], ["ratesOfKit", RATES], ["moteWalkOf", MOTES]]) {
      const { kit, seen } = silent();
      const controller = new AbortController();
      const asked = kit[call](AGAIN(c), { signal: controller.signal }).catch((e) => e);
      await vi.waitFor(() => expect(seen).toHaveLength(1));
      controller.abort();
      const error = await asked;
      expect(error.name, call).toBe("AbortError");
      expect(seen[0].signal.aborted, call).toBe(true);
    }
  });

  it("does not send a call whose signal has ended already", async () => {
    const made = remoteKit({ answers: () => answerOf(VALUE) });
    const controller = new AbortController();
    controller.abort();
    const error = await made.kit.valueOfKit(AGAIN(VALUE), { signal: controller.signal }).catch((e) => e);
    expect(error.name).toBe("AbortError");
    expect(made.calls).toEqual([]);
  });

  it("answers as before when the call comes in time, and leaves no timer behind", async () => {
    vi.useFakeTimers();
    const made = remoteKit({ answers: () => answerOf(VALUE) });
    const value = await made.kit.valueOfKit(AGAIN(VALUE), { signal: new AbortController().signal });
    expect(value.value).toBe(answerOf(VALUE).value);
    expect(vi.getTimerCount()).toBe(0);
  });
});

// ---- a best kit and an Upgrade: the page waits for the whole of the longest path of a job in the service --------------------------------------------------------------

describe("a best kit and an Upgrade wait for the whole of the longest path of a job in the service", () => {
  // the service: a job waits for a worker for at most 20 seconds (then `busy`), works for its budget, at most 60, and its worker has 5 seconds past that: 20 + 60 + 5 = 85; the page gives it 5 more to carry the answer: 90
  const MODES = [
    ["best-kit", caseNamed("best-kit/00")],
    ["equip-now", caseNamed("equip-now/00")],
    ["farm-path", caseNamed("farm-path/00")],
    ["best-sets", caseNamed("best-sets 2/00")],
    ["every-slot", caseNamed("every-slot/00")],
  ];
  const ASKED = (c, budgetMs = 60_000) => ({ ...structuredClone(c.request), budgetMs });
  const busy = () => refusal(503, { code: "busy", message: "The service is busy: ask again later.", retry_after: 5 });
  const clock = () => vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });

  /** A service that holds every request to the end: the signal of each is kept, and ends it as a fetch's does. */
  function silentService() {
    const signals = [];
    const answers = (_path, _body, init) => {
      signals.push(init.signal);
      return new Promise((_resolve, reject) => init.signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")), { once: true }));
    };
    return { signals, answers };
  }

  it("has the numbers of the service and the sum of them: 20, 60 and 5 seconds, and 5 more to carry the answer", () => {
    expect([MAX_WAIT_MS, MAX_BUDGET_MS, HARD_EXTRA_MS, CARRY_MS]).toEqual([20_000, 60_000, 5_000, 5_000]);
    expect(jobLimitMs(60_000)).toBe(90_000);
    expect(jobLimitMs(60_000)).toBeGreaterThanOrEqual(MAX_WAIT_MS + 60_000 + HARD_EXTRA_MS + CARRY_MS);
    expect(jobLimitMs(2_000)).toBe(32_000); // (a request for less is held to less)
    expect(jobLimitMs(300_000)).toBe(90_000); // (a request for more is sent with 60 seconds, and the service answers by 85)
  });

  it.each(MODES)("reads a full pool as busy, try again, for %s: the service says it when its 20 seconds for a worker are over, and the page is still there to hear it", async (_mode, c) => {
    clock();
    const made = remoteClient({ answers: after(20_000, busy) });
    const outcome = made.client.runScenario(ASKED(c)).catch((error) => error);
    await vi.advanceTimersByTimeAsync(20_100);
    const error = await outcome;
    expect(error).toMatchObject({ code: "busy", retryAfter: 5, message: "The server is busy. Try again in 5 seconds." });
    made.client.dispose();
  });

  it.each(MODES)("takes the answer of %s that comes just inside the longest path of the service (84.9 seconds: 20 for a worker, 60 of budget, 4.9 of the 5 past it)", async (mode, c) => {
    clock();
    const made = remoteClient({ answers: after(84_900, () => answerOf(c)) });
    const outcome = made.client.runScenario(ASKED(c)).catch((error) => error);
    await vi.advanceTimersByTimeAsync(85_000);
    const result = await outcome;
    expect(result, mode).not.toBeInstanceOf(Error);
    expect(result.mode, mode).toBe(mode);
    made.client.dispose();
  });

  it("takes the answer of the service's own end of a job, its 504 at 85 seconds, in the service's words and not as the page's own time-out", async () => {
    clock();
    const made = remoteClient({ answers: after(85_000, () => refusal(504, { code: "timeout", message: "The service did not finish this in time." })) });
    const outcome = made.client.runScenario(ASKED(MODES[0][1])).catch((error) => error);
    await vi.advanceTimersByTimeAsync(85_100);
    expect(await outcome).toMatchObject({ code: "watchdog", message: "The server did not finish in time, and the request was stopped." });
    made.client.dispose();
  });

  it.each(MODES)("gives up on %s only past the longest path and the 5 seconds to carry the answer: not at 89.9 seconds, at 90", async (_mode, c) => {
    clock();
    const service = silentService();
    const made = remoteClient({ answers: service.answers });
    const outcome = made.client.runScenario(ASKED(c)).catch((error) => error);
    await vi.advanceTimersByTimeAsync(89_900);
    expect(service.signals).toHaveLength(1);
    expect(service.signals[0].aborted).toBe(false);
    await vi.advanceTimersByTimeAsync(200);
    expect(service.signals[0].aborted).toBe(true);
    expect(await outcome).toMatchObject({ code: "watchdog", message: "The server did not answer in time, and the request was stopped." });
    made.client.dispose();
  });

  it("holds a request of a smaller budget to the same sum with its own budget in it: 2 seconds, and 30 more", async () => {
    clock();
    const service = silentService();
    const made = remoteClient({ answers: service.answers });
    const outcome = made.client.runScenario(ASKED(MODES[0][1], 2_000)).catch((error) => error);
    await vi.advanceTimersByTimeAsync(31_900);
    expect(service.signals[0].aborted).toBe(false);
    await vi.advanceTimersByTimeAsync(200);
    expect(service.signals[0].aborted).toBe(true);
    expect(await outcome).toMatchObject({ code: "watchdog" });
    made.client.dispose();
  });

  it("counts the longest path from the moment the request goes out, not from the moment the list of files was asked for (it may take 20 seconds itself)", async () => {
    clock();
    const served = serviceFetch({ answers: after(84_900, () => answerOf(MODES[0][1])) });
    const slowList = (url, init) => (String(url).endsWith("/engine-manifest.json") ? new Promise((resolve) => setTimeout(resolve, 15_000)).then(() => served.fetchImpl(url, init)) : served.fetchImpl(url, init));
    const dom = remotePage();
    const client = createEngineClient({ window: dom.window, document: dom.window.document, fetch: slowList, consent: { ask: async () => true, updated() {}, close() {} }, storage: null });
    const outcome = client.runScenario(ASKED(MODES[0][1])).catch((error) => error);
    await vi.advanceTimersByTimeAsync(15_000 + 85_000);
    const result = await outcome;
    expect(result).not.toBeInstanceOf(Error);
    expect(result.mode).toBe("best-kit");
    client.dispose();
  });
});
