// The remote client's own behavior (static/remote/client.js): the question before anything is sent, a full service, a release that changed, a time-out, a refusal, a service that cannot be reached, a farm path that
// is stopped, a request that is taken back or replaced, and a reply that is not what the protocol allows. The results it gives for the service's real answers are held to the browser's in remote-results.test.mjs.

import { afterEach, describe, expect, it, vi } from "vitest";
import { createEngineClient, forgetEngineClient, getEngineClient } from "../pipeline/trioforge/site/static/remote/client.js";
import { NOT_AVAILABLE, PRIVACY, UPDATED_TEXT } from "../pipeline/trioforge/site/static/remote/service.js";
import { cases } from "./remote-cases.mjs";
import { PAGE, readJson, remoteClient, remotePage, serviceFetch } from "./remote-harness.mjs";

afterEach(() => {
  vi.useRealTimers();
});

const ANSWERS = readJson("fixtures/site/remote-answers.json");
const REQUESTS = readJson("fixtures/site/remote-requests.json");
const ALL = cases();
const caseNamed = (start) => ALL.find((c) => c.name.startsWith(start));
const BEST = caseNamed("best-kit/00");
const PATH = caseNamed("farm-path/00");
const answerOf = (c) => ANSWERS.cases[c.name][0];
const bodyOf = (c) => REQUESTS.cases.find((one) => one.name === c.name).sends[0].body;
/** The recorded answers of one case, as the fetch of the tests serves them. */
const answering = (...list) => new Map(list.map((c) => [bodyOf(c), answerOf(c)]));
const refusal = (status, error, headers = {}) => new Response(JSON.stringify({ error }), { status, headers: { "content-type": "application/json", ...headers } });
const request = (c = BEST) => structuredClone(c.request);
/** The same request with a budget of its own, which is how the tests tell them apart (the recorded answer is for the view, and is the same for each). */
const budgeted = (ms) => ({ ...request(), budgetMs: ms });
const budgetOf = (body) => JSON.parse(body).budget_ms;

describe("the question", () => {
  it("is asked once, in the words of a server, and a yes lets the request go: the sentence that nothing leaves the page is not said", async () => {
    const dom = remotePage();
    const served = serviceFetch({ answers: answering(BEST) });
    const client = createEngineClient({ window: dom.window, document: dom.window.document, fetch: served.fetchImpl, storage: null });
    const running = client.runScenario(request());
    await vi.waitFor(() => expect(dom.window.document.querySelector(".engine-consent")).not.toBeNull());
    const panel = dom.window.document.querySelector(".engine-consent");
    expect(panel.querySelector("h3").textContent).toBe("Work this out on the server?");
    expect(panel.textContent).toContain(PRIVACY);
    expect(PRIVACY).toBe("To work this out, the items and counts you enter are sent to TrioForge's server. They are not stored.");
    expect(panel.textContent).not.toMatch(/leaves this page|downloads once|Load the optimizer|MB/);
    expect(panel.textContent).not.toContain("Nothing about your gear");
    expect(served.calls).toEqual([]); // nothing is sent before the answer
    expect(client.consentState()).toBe("unknown");
    panel.querySelector('[data-action="accept"]').click();
    const result = await running;
    expect(result.mode).toBe("best-kit");
    expect(client.consentState()).toBe("granted");
    expect(dom.window.document.querySelector(".engine-consent")).toBeNull();
    expect(served.calls).toHaveLength(1);
  });

  it("is not asked again once it was agreed to, in the session (the flag is the page's, in session storage)", async () => {
    const dom = remotePage();
    const served = serviceFetch({ answers: answering(BEST) });
    const client = createEngineClient({ window: dom.window, document: dom.window.document, fetch: served.fetchImpl });
    dom.window.sessionStorage.setItem("trioforge-service-consent", "1");
    const again = createEngineClient({ window: dom.window, document: dom.window.document, fetch: served.fetchImpl });
    expect(client.consentState()).toBe("unknown"); // (made before the flag was set)
    expect(again.consentState()).toBe("granted");
    await again.runScenario(request());
    expect(dom.window.document.querySelector(".engine-consent")).toBeNull();
  });

  it("keeps the precomputed answers when the visitor says no: the request fails as declined, nothing is sent, and a slider moved again does not ask again", async () => {
    const made = remoteClient({ answers: answering(BEST), consent: { ask: vi.fn(async () => false) } });
    await expect(made.client.runScenario(request())).rejects.toMatchObject({ code: "declined" });
    await expect(made.client.runScenario(request())).rejects.toMatchObject({ code: "declined" });
    expect(made.calls).toEqual([]);
    expect(made.client.consentState()).toBe("declined");
    expect(made.client.stats()).toMatchObject({ solves: 0, spawns: 0 });
  });

  it("is asked on request (askConsent) and a yes with no request waiting sends nothing", async () => {
    const ask = vi.fn(async () => true);
    const made = remoteClient({ answers: answering(BEST), consent: { ask, close() {} } });
    expect(await made.client.askConsent()).toBe(true);
    expect(await made.client.askConsent()).toBe(true);
    expect(ask).toHaveBeenCalledTimes(1);
    expect(made.calls).toEqual([]);
  });

  it("does not load a worker, a solver or a download of any kind: the page's only traffic is the manifest and the service", async () => {
    const dom = remotePage();
    dom.window.Worker = function Worker() {
      throw new Error("no worker may be started");
    };
    const served = serviceFetch({ answers: answering(BEST) });
    const client = createEngineClient({ window: dom.window, document: dom.window.document, fetch: served.fetchImpl, consent: { ask: async () => true } });
    await client.runScenario(request());
    expect(client.stats()).toEqual({ spawns: 0, solves: 1, moduleKept: false, updated: false });
  });
});

describe("a service that does not answer as it should", () => {
  it("is full (503 with retry_after): the request fails as busy, in plain words, with the seconds to wait", async () => {
    const made = remoteClient({ answers: () => refusal(503, { code: "busy", message: "The service is busy: ask again later.", retry_after: 5 }, { "Retry-After": "5" }) });
    const error = await made.client.runScenario(request()).catch((e) => e);
    expect(error).toMatchObject({ code: "busy", retryAfter: 5 });
    expect(error.message).toBe("The server is busy. Try again in 5 seconds.");
    // the client is as it was: the next request goes
    expect((await made.client.runScenario(request()).catch((e) => e)).code).toBe("busy");
    expect(made.calls).toHaveLength(2);
  });

  it("has another release than the page was built for (409): the page's reload offer, with the notice in the page; every request after it fails at once", async () => {
    const dom = remotePage();
    const served = serviceFetch({ answers: () => refusal(409, { code: "release-changed", message: "The service now has another data release than the one expected." }) });
    const reload = vi.fn();
    const client = createEngineClient({ window: dom.window, document: dom.window.document, fetch: served.fetchImpl, storage: null, reload });
    const running = client.runScenario(request());
    await vi.waitFor(() => expect(dom.window.document.querySelector('.engine-consent [data-action="accept"]')).not.toBeNull());
    dom.window.document.querySelector('.engine-consent [data-action="accept"]').click();
    const error = await running.catch((e) => e);
    expect(error).toMatchObject({ code: "engine-load", message: UPDATED_TEXT });
    expect(client.stats().updated).toBe(true);
    const notice = dom.window.document.querySelector(".engine-consent");
    expect(notice.textContent).toContain(UPDATED_TEXT);
    expect(notice.querySelector('[data-action="reload"]')).not.toBeNull();
    notice.querySelector('[data-action="reload"]').click();
    expect(reload).toHaveBeenCalledTimes(1);
    expect(served.calls).toHaveLength(1);
    await expect(client.runScenario(request())).rejects.toMatchObject({ code: "engine-load" });
    expect(served.calls).toHaveLength(1); // (nothing more is asked of the service)
    expect(await client.askConsent()).toBe(false);
  });

  it("takes too long (504 timeout): the request fails as a watchdog, and a request the service never answers is ended by the client past its budget", async () => {
    const made = remoteClient({ answers: () => refusal(504, { code: "timeout", message: "The service did not finish this in time." }) });
    await expect(made.client.runScenario(request())).rejects.toMatchObject({ code: "watchdog" });

    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    const signals = [];
    const hung = remoteClient({
      answers: (_path, _body, init) => {
        signals.push(init.signal);
        return new Promise((_resolve, reject) => init.signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError"))));
      },
    });
    const running = hung.client.runScenario({ ...request(), budgetMs: 2000 });
    const outcome = running.catch((error) => error);
    await vi.advanceTimersByTimeAsync(20_000 + 2000 + 5000 + 5000 - 1000);
    expect(signals[0].aborted).toBe(false); // (the wait for a worker, the budget, the time past it and the way back: 20 + 2 + 5 + 5 seconds, jobLimitMs of service.js; remote-trouble.test.mjs holds the sum)
    await vi.advanceTimersByTimeAsync(1500);
    expect(await outcome).toMatchObject({ code: "watchdog" });
    expect(signals[0].aborted).toBe(true);
  });

  it("refuses a request (a 4xx): the request fails as a bad request in the service's own words (a backstab that no weapon can meet is said in the browser build's words: remote-trouble.test.mjs)", async () => {
    const words = "The weights are not within what the protocol and the rules allow.";
    const made = remoteClient({ answers: () => refusal(400, { code: "bad-weights", message: words }) });
    const error = await made.client.runScenario(request()).catch((e) => e);
    expect(error).toMatchObject({ code: "bad-request", message: words });
    const sloppy = remoteClient({ answers: () => new Response("<html>bad gateway</html>", { status: 400 }) });
    expect(await sloppy.client.runScenario(request()).catch((e) => e)).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE }); // (a status with a page that is not the service's: the calculation is not there; remote-transport.test.mjs holds the rest)
  });

  it("fails for the server itself (a 500 of the service): the request fails as internal, with no word of the server's own, and a bad gateway is the service that is not there", async () => {
    const made = remoteClient({ answers: () => refusal(500, { code: "internal", message: "The service could not answer this request." }) });
    expect(await made.client.runScenario(request()).catch((e) => e)).toMatchObject({ code: "internal", message: "The server could not work this out." });
    const gateway = remoteClient({ answers: () => new Response("<html>bad gateway</html>", { status: 502 }) });
    expect(await gateway.client.runScenario(request()).catch((e) => e)).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE }); // (the page of a bad gateway is not the service's fault but its absence)
  });

  it("cannot be reached: the request fails as unavailable, and the visitor is told in plain words that the calculation is not available now", async () => {
    const made = remoteClient({
      answers: () => {
        throw new TypeError("Failed to fetch");
      },
    });
    const error = await made.client.runScenario(request()).catch((e) => e);
    expect(error).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
    expect(NOT_AVAILABLE).toBe("The calculation is not available now.");
    // a manifest that cannot be read is a service that is not there, and asks again at the next request
    const noManifest = remoteClient({ manifest: { version: 3 } });
    expect(await noManifest.client.runScenario(request()).catch((e) => e)).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
  });

  it("is reached through the site's own worker that cannot reach it (502) or finds it too slow (504): the JSON answer unavailable is a service that is not there, as a connection that fails is", async () => {
    const gone = { code: "unavailable", message: NOT_AVAILABLE };
    for (const status of [502, 504]) {
      const made = remoteClient({ answers: () => refusal(status, gone) });
      expect(await made.client.runScenario(request()).catch((e) => e)).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
      const path = remoteClient({ answers: () => refusal(status, gone) });
      expect(await path.client.runScenario(request(PATH), { onStep() {} }).catch((e) => e)).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
    }
    // what is not that answer is as it was: a gateway page is a fault, a 504 of the service itself a time-out
    const timeout = remoteClient({ answers: () => refusal(504, { code: "timeout", message: "The service did not finish this in time." }) });
    expect(await timeout.client.runScenario(request()).catch((e) => e)).toMatchObject({ code: "watchdog" });
  });

  it("answers with what the protocol does not allow (a value that is not its exact value, a kit that wears an item twice over): the request fails as a protocol fault", async () => {
    const answer = structuredClone(answerOf(BEST));
    answer.value += 1;
    const made = remoteClient({ answers: () => answer });
    expect(await made.client.runScenario(request()).catch((e) => e)).toMatchObject({ code: "protocol" });
    const lines = ANSWERS.cases[PATH.name][0].map((part) => structuredClone(part));
    lines[1].gain = lines[1].gain.replace(/^[-0-9]+/, "1");
    const path = remoteClient({ answers: () => lines });
    expect(await path.client.runScenario(request(PATH), { onStep() {} }).catch((e) => e)).toMatchObject({ code: "protocol" });
  });

  it("answers a stream that breaks off, or a line that is not JSON: the request fails as unavailable, and a step that came before is the page's", async () => {
    const lines = ANSWERS.cases[PATH.name][0];
    const broken = remoteClient({ answers: () => lines.slice(0, 2) });
    const seen = [];
    expect(await broken.client.runScenario(request(PATH), { onStep: (step) => seen.push(step.index) }).catch((e) => e)).toMatchObject({ code: "unavailable" });
    expect(seen).toEqual([0, 1]);
    const garbled = remoteClient({ answers: () => new Response("{not json}\n", { status: 200 }) });
    expect(await garbled.client.runScenario(request(PATH)).catch((e) => e)).toMatchObject({ code: "unavailable" });
    const fault = remoteClient({ answers: () => [...lines.slice(0, 2), { type: "done", stopped: "error", steps: 1, elapsed_ms: 0, error: { code: "internal", message: "x" } }] });
    expect(await fault.client.runScenario(request(PATH), { onStep() {} }).catch((e) => e)).toMatchObject({ code: "internal" });
  });
});

describe("a farm path", () => {
  /** A service that sends the parts of the recorded stream one at a time, when the test lets it. */
  function gated() {
    const lines = ANSWERS.cases[PATH.name][0];
    let release = null;
    let controller = null;
    let signal = null;
    const encoder = new TextEncoder();
    const answers = (_path, _body, init) => {
      signal = init.signal;
      return new Response(
        new ReadableStream({
          start(c) {
            controller = c;
            init.signal.addEventListener("abort", () => c.error(new DOMException("aborted", "AbortError")));
          },
        }),
        { status: 200, headers: { "content-type": "application/x-ndjson" } },
      );
    };
    return {
      answers,
      send(count) {
        for (const part of lines.slice(release ?? 0, count)) controller.enqueue(encoder.encode(`${JSON.stringify(part)}\n`));
        release = count;
      },
      finish: () => controller.close(),
      aborted: () => signal?.aborted === true,
    };
  }

  it("is stopped by stop(): after the step in hand the connection is closed, and the request resolves 'stopped' with the steps that came", async () => {
    const gate = gated();
    const made = remoteClient({ answers: gate.answers });
    const steps = [];
    const running = made.client.runScenario(request(PATH), { onStep: (step) => steps.push(step.index) });
    await vi.waitFor(() => expect(made.calls).toHaveLength(1));
    gate.send(2); // Equip now and the first step
    await vi.waitFor(() => expect(steps).toEqual([0, 1]));
    made.client.stop();
    const result = await running;
    expect(result).toMatchObject({ kind: "scenario", mode: "farm-path", stopped: "stopped", steps: 1, hasteAssumed: ANSWERS.cases[PATH.name][0][0].haste_assumed });
    expect(gate.aborted()).toBe(true); // (the service ends the job of a connection that closes)
    expect(steps).toEqual([0, 1]);
  });

  it("is stopped before Equip now has come: it ends after Equip now, with the step 0 and no other", async () => {
    const gate = gated();
    const made = remoteClient({ answers: gate.answers });
    const steps = [];
    const running = made.client.runScenario(request(PATH), { onStep: (step) => steps.push(step.index) });
    await vi.waitFor(() => expect(made.calls).toHaveLength(1));
    made.client.stop();
    expect(gate.aborted()).toBe(false); // (the step in hand is waited for)
    gate.send(1);
    const result = await running;
    expect(steps).toEqual([0]);
    expect(result).toMatchObject({ stopped: "stopped", steps: 0 });
    expect(gate.aborted()).toBe(true);
  });

  it("is stopped while it waits its turn: it ends after its Equip now, and a request that is not a path is not touched", async () => {
    const hold = [];
    const made = remoteClient({
      answers: (path, body) => (path === "/best-kit" ? new Promise((resolve) => hold.push(() => resolve(answerOf(BEST)))) : ANSWERS.cases[PATH.name][0]),
    });
    const kit = made.client.runScenario(request());
    const steps = [];
    const path = made.client.runScenario(request(PATH), { onStep: (step) => steps.push(step.index) });
    await vi.waitFor(() => expect(hold).toHaveLength(1));
    made.client.stop();
    hold[0]();
    expect((await kit).mode).toBe("best-kit");
    expect(await path).toMatchObject({ stopped: "stopped", steps: 0 });
    expect(steps).toEqual([0]);
  });

  it("does nothing when there is no path to stop", async () => {
    const made = remoteClient({ answers: answering(BEST) });
    made.client.stop();
    expect((await made.client.runScenario(request())).mode).toBe("best-kit");
  });

  it("reports its stage as the browser's client does: Equip now, then each step before it is worked out", async () => {
    const made = remoteClient({ answers: answering(PATH) });
    const stages = [];
    await made.client.runScenario(request(PATH), { onStep() {}, onProgress: (report) => stages.push([report.stage, report.step]) });
    expect(stages).toEqual([["equip-now", undefined], ["step", 1], ["step", 2], ["step", 3]].slice(0, stages.length));
    expect(stages.slice(0, 2)).toEqual([["equip-now", undefined], ["step", 1]]);
  });
});

describe("requests, one at a time", () => {
  /** A service whose best-kit answers are let go one at a time. */
  function held() {
    const waiting = [];
    const answers = (_path, body, init) =>
      new Promise((resolve, reject) => {
        waiting.push({ body, release: () => resolve(answerOf(BEST)) });
        init.signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
      });
    return { answers, waiting };
  }

  it("runs them in the order they were made, one at a time", async () => {
    const gate = held();
    const made = remoteClient({ answers: gate.answers });
    const first = made.client.runScenario(budgeted(1000));
    const second = made.client.runScenario(budgeted(4000));
    await vi.waitFor(() => expect(gate.waiting).toHaveLength(1));
    expect(budgetOf(gate.waiting[0].body)).toBe(1000);
    gate.waiting[0].release();
    await first;
    await vi.waitFor(() => expect(gate.waiting).toHaveLength(2));
    expect(budgetOf(gate.waiting[1].body)).toBe(4000);
    gate.waiting[1].release();
    await second;
  });

  it("replaceWaiting: a newer best kit takes the place of those that have not been sent (they are cancelled), and the one in flight finishes", async () => {
    const gate = held();
    const made = remoteClient({ answers: gate.answers });
    const sent = [];
    const running = made.client.runScenario(budgeted(1000), { replaceWaiting: true, onSent: () => sent.push(0) });
    await vi.waitFor(() => expect(gate.waiting).toHaveLength(1));
    const second = made.client.runScenario(budgeted(2000), { replaceWaiting: true });
    const third = made.client.runScenario(budgeted(3000), { replaceWaiting: true });
    await expect(second).rejects.toMatchObject({ code: "cancelled" });
    gate.waiting[0].release();
    expect((await running).mode).toBe("best-kit");
    await vi.waitFor(() => expect(gate.waiting).toHaveLength(2));
    expect(budgetOf(gate.waiting[1].body)).toBe(3000);
    gate.waiting[1].release();
    expect((await third).mode).toBe("best-kit");
    expect(sent).toEqual([0]);
  });

  it("a request of another mode is not replaced, and does not replace", async () => {
    const gate = held();
    const made = remoteClient({ answers: (path, body, init) => (path === "/best-kit" ? gate.answers(path, body, init) : ANSWERS.cases[PATH.name][0]) });
    const first = made.client.runScenario(budgeted(1000), { replaceWaiting: true });
    await vi.waitFor(() => expect(gate.waiting).toHaveLength(1));
    const second = made.client.runScenario(budgeted(2000), { replaceWaiting: true });
    const path = made.client.runScenario(request(PATH), { replaceWaiting: true, onStep() {} });
    const third = made.client.runScenario(budgeted(3000), { replaceWaiting: true });
    await expect(second).rejects.toMatchObject({ code: "cancelled" });
    gate.waiting[0].release();
    await first;
    expect((await path).mode).toBe("farm-path");
    await vi.waitFor(() => expect(gate.waiting).toHaveLength(2));
    gate.waiting[1].release();
    await third;
  });

  it("a request taken back by its signal is cancelled alone: the one that waits leaves the queue, the one in flight closes its connection, and the others go on", async () => {
    const gate = held();
    const made = remoteClient({ answers: gate.answers });
    const aborts = [new AbortController(), new AbortController()];
    const first = made.client.runScenario(budgeted(1000), { signal: aborts[0].signal });
    const second = made.client.runScenario(budgeted(2000), { signal: aborts[1].signal });
    const third = made.client.runScenario(budgeted(3000));
    await vi.waitFor(() => expect(gate.waiting).toHaveLength(1));
    aborts[1].abort();
    await expect(second).rejects.toMatchObject({ code: "cancelled" });
    aborts[0].abort();
    await expect(first).rejects.toMatchObject({ code: "cancelled" });
    await vi.waitFor(() => expect(gate.waiting).toHaveLength(2));
    expect(budgetOf(gate.waiting[1].body)).toBe(3000);
    gate.waiting[1].release();
    expect((await third).mode).toBe("best-kit");
    const late = new AbortController();
    late.abort();
    await expect(made.client.runScenario(request(), { signal: late.signal })).rejects.toMatchObject({ code: "cancelled" });
  });

  it("cancel() ends every request at once", async () => {
    const gate = held();
    const made = remoteClient({ answers: gate.answers });
    const first = made.client.runScenario(budgeted(1000));
    const second = made.client.runScenario(budgeted(2000));
    await vi.waitFor(() => expect(gate.waiting).toHaveLength(1));
    made.client.cancel();
    await expect(first).rejects.toMatchObject({ code: "cancelled" });
    await expect(second).rejects.toMatchObject({ code: "cancelled" });
    const next = made.client.runScenario(budgeted(5000));
    await vi.waitFor(() => expect(gate.waiting).toHaveLength(2)); // (the client is as it was: the next request goes)
    gate.waiting[1].release();
    expect((await next).mode).toBe("best-kit");
  });

  it("is the page's one client: getEngineClient makes it once, and forgetEngineClient makes room for another", () => {
    const dom = remotePage();
    const served = serviceFetch();
    const one = getEngineClient({ window: dom.window, document: dom.window.document, fetch: served.fetchImpl });
    expect(getEngineClient()).toBe(one);
    forgetEngineClient();
    expect(getEngineClient({ window: dom.window, document: dom.window.document, fetch: served.fetchImpl })).not.toBe(one);
    forgetEngineClient();
  });
});

describe("the words of the question", () => {
  it("are the client's own, for the lines the page says about the question (a decline, a question that waits): about a server, and nothing is loaded", () => {
    const made = remoteClient();
    expect(made.client.words).toEqual({ waiting: "The server is waiting for your answer to the question below.", notRun: "The calculation was not started", run: "Work it out on the server" });
    expect(Object.isFrozen(made.client.words)).toBe(true);
    for (const text of Object.values(made.client.words)) expect(text).not.toMatch(/optimizer|load/i);
  });
});
