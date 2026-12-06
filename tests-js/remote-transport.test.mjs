// What the transport (static/remote/transport.js) makes of what comes back: a 429 (a rate limiter in front of the service answers with it, and not in JSON) is the page's "busy, try again" state with the
// `Retry-After` it carries; every other status that is not the service's own JSON (401, 403, 404, 5xx with an HTML body, or a JSON that is not the service's shape) is the "not available now" state, never a parse
// error shown to the visitor; and an answer has a size limit, as the manifest and the data files have: a body past it is refused as a fault, and is not buffered.
//
// The same holds for the evaluator (a kit's value, the best buffs, the rates, the order of motes) and for the client (the best kit and the Upgrade modes), which are held here to the one set of words.

import { afterEach, describe, expect, it, vi } from "vitest";
import { MAX_ANSWER_BYTES, createService } from "../pipeline/trioforge/site/static/remote/transport.js";
import { NOT_AVAILABLE } from "../pipeline/trioforge/site/static/remote/service.js";
import { cases } from "./remote-cases.mjs";
import { PAGE, readJson, remoteClient, remoteKit, remotePage, serviceFetch } from "./remote-harness.mjs";

afterEach(() => {
  vi.useRealTimers();
});

const ANSWERS = readJson("fixtures/site/remote-answers.json");
const ALL = cases();
const caseNamed = (start) => ALL.find((c) => c.name.startsWith(start));
const BEST = caseNamed("best-kit/00");
const PATH = caseNamed("farm-path/00");
const VALUE = caseNamed("kit/value a bow");
const answerOf = (c) => ANSWERS.cases[c.name][0];
const html = (status, headers = {}) => new Response("<html><body>an error page</body></html>", { status, headers: { "content-type": "text/html", ...headers } });
const json = (status, document, headers = {}) => new Response(JSON.stringify(document), { status, headers: { "content-type": "application/json", ...headers } });

/** The three ways the page asks: the evaluator, the client's best kit and the client's stream. Each is given the answer of the service and gives the error the page reads. */
const ASKS = {
  evaluator: async (answer) => (await remoteKit({ answers: () => answer }).kit.valueOfKit(structuredClone(VALUE.args)).catch((error) => error)),
  bestKit: async (answer) => {
    const made = remoteClient({ answers: () => answer });
    try {
      return await made.client.runScenario(structuredClone(BEST.request)).catch((error) => error);
    } finally {
      made.client.dispose();
    }
  },
  stream: async (answer) => {
    const made = remoteClient({ answers: () => answer });
    try {
      return await made.client.runScenario(structuredClone(PATH.request)).catch((error) => error);
    } finally {
      made.client.dispose();
    }
  },
};
const EACH = Object.entries(ASKS);

describe("a 429", () => {
  it("is the page's busy state, with the seconds the Retry-After header carries, for a body that is not the service's JSON", async () => {
    for (const [name, ask] of EACH) {
      const error = await ask(html(429, { "Retry-After": "30" }));
      expect(error, name).toMatchObject({ code: "busy", retryAfter: 30 });
      expect(error.message, name).toBe("The server is busy. Try again in 30 seconds.");
    }
  });

  it("is busy with no number when it carries none, or one that is not a whole number of seconds (a date, a word, zero, a negative)", async () => {
    for (const retry of [undefined, "Wed, 21 Oct 2026 07:28:00 GMT", "soon", "0", "-5", "2.5", ""]) {
      for (const [name, ask] of EACH) {
        const error = await ask(html(429, retry === undefined ? {} : { "Retry-After": retry }));
        expect(error, `${name} ${retry}`).toMatchObject({ code: "busy" });
        expect(error.retryAfter ?? null, `${name} ${retry}`).toBeNull();
        expect(error.message, `${name} ${retry}`).toBe("The server is busy. Try again in a moment.");
      }
    }
  });

  it("is busy for a JSON body of a rate limiter that is not the service's own shape, and for one that says it is busy in the service's own", async () => {
    for (const body of [{ message: "Too many requests" }, { error: "rate limited" }, { error: { message: "no code" } }, { error: { code: "busy", message: "x", retry_after: 9 } }]) {
      const error = await ASKS.evaluator(json(429, body, { "Retry-After": "12" }));
      expect(error, JSON.stringify(body)).toMatchObject({ code: "busy" });
      expect(error.retryAfter).toBe(body.error?.retry_after ?? 12);
    }
  });

  it("is busy for a 503 page too, as a platform at capacity says it (the site's own worker says it in the service's JSON)", async () => {
    for (const [name, ask] of EACH) {
      const error = await ask(html(503, { "Retry-After": "7" }));
      expect(error, name).toMatchObject({ code: "busy", retryAfter: 7 });
    }
  });
});

describe("a status that is not the service's own JSON", () => {
  const STATUSES = [400, 401, 403, 404, 405, 408, 410, 418, 422, 500, 502, 504, 520, 599];

  it("is the page's 'not available now' state: an HTML page, whatever the status, and never a parse error or a word of the page", async () => {
    for (const status of STATUSES) {
      for (const [name, ask] of EACH) {
        const error = await ask(html(status));
        expect(error, `${name} ${status}`).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
        expect(String(error.message), `${name} ${status}`).not.toMatch(/JSON|parse|Unexpected|token|<html/i);
      }
    }
  });

  it("is the same for a body that is not JSON at all, an empty body, and a JSON that has not the service's error shape", async () => {
    const bodies = [new Response("", { status: 403 }), new Response("plain text", { status: 404, headers: { "content-type": "text/plain" } }), json(404, { detail: "Not Found" }), json(403, { message: "Forbidden" }), json(500, ["a list"]), json(401, null), json(502, { error: 5 })];
    for (const body of bodies) {
      const error = await ASKS.evaluator(body.clone());
      expect(error, `${body.status}`).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
    }
  });

  it("leaves the service's own refusals as they were: in its own words, by its own code", async () => {
    const own = await ASKS.evaluator(json(400, { error: { code: "bad-kit", message: "The kit is 22 places." } }));
    expect(own).toMatchObject({ code: "bad-request", message: "The kit is 22 places." });
    const fault = await ASKS.evaluator(json(500, { error: { code: "internal", message: "The service could not answer this request." } }));
    expect(fault).toMatchObject({ code: "internal" });
    const slow = await ASKS.evaluator(json(504, { error: { code: "timeout", message: "The service did not finish this in time." } }));
    expect(slow).toMatchObject({ code: "watchdog" });
    const changed = await ASKS.evaluator(json(409, { error: { code: "release-changed", message: "x" } }));
    expect(changed).toMatchObject({ code: "engine-load" });
    const busy = await ASKS.evaluator(json(503, { error: { code: "busy", message: "x", retry_after: 5 } }));
    expect(busy).toMatchObject({ code: "busy", retryAfter: 5 });
    const unavailable = await ASKS.evaluator(json(502, { error: { code: "unavailable", message: "The calculation is not available now." } }));
    expect(unavailable).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
  });

  it("reads the service's own 403 forbidden (the key between the site's worker and the service is missing or wrong: a fault of the site, not of the visitor's request) as 'not available now', as an HTML 403 is", async () => {
    const own = { error: { code: "forbidden", message: "This call did not come through the site." } };
    for (const [name, ask] of EACH) {
      const error = await ask(json(403, own));
      expect(error, name).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
      expect(error.message, name).not.toMatch(/did not come through/);
    }
  });

  it("reads the body of a refusal with a limit too, and a refusal that is a flood is the same state", async () => {
    const flood = new Response(new ReadableStream({ pull: (controller) => controller.enqueue(new TextEncoder().encode("x".repeat(65_536))) }), { status: 500, headers: { "content-type": "text/html" } });
    const error = await ASKS.evaluator(flood);
    expect(error).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
  });
});

describe("the size of an answer", () => {
  /** A body of the service's kind (`{"pad": "xxx…"}`) of at least `bytes` bytes, made as the transport reads it: in pieces, and never all at once. `read` counts what was asked of it. */
  function pieces(bytes, { size = 65_536, type = "application/json", status = 200, head = '{"pad":"', declare = false } = {}) {
    const state = { sent: 0, cancelled: false };
    const chunk = new TextEncoder().encode("x".repeat(size));
    const body = new ReadableStream({
      pull(controller) {
        if (state.sent === 0) {
          state.sent += head.length;
          controller.enqueue(new TextEncoder().encode(head));
          return;
        }
        if (state.sent >= bytes) {
          controller.enqueue(new TextEncoder().encode('"}'));
          controller.close();
          return;
        }
        state.sent += chunk.byteLength;
        controller.enqueue(chunk);
      },
      cancel() {
        state.cancelled = true;
      },
    });
    const headers = { "content-type": type, ...(declare ? { "content-length": String(bytes + head.length + 2) } : {}) };
    return { state, response: new Response(body, { status, headers }) };
  }

  it("is a megabyte at the most for one JSON answer (and the service's own answers are a few kilobytes)", () => {
    expect(MAX_ANSWER_BYTES).toBe(1_048_576);
    const biggest = Math.max(...Object.values(ANSWERS.cases).flat().map((answer) => JSON.stringify(answer).length));
    expect(biggest * 20).toBeLessThan(MAX_ANSWER_BYTES);
  });

  it("is read as far as the limit and no further: a body past it is refused as a fault, the rest of it is not read, and the page says the calculation is not available", async () => {
    for (const [name, ask] of EACH.slice(0, 2)) {
      const { state, response } = pieces(50 * MAX_ANSWER_BYTES);
      const error = await ask(response);
      expect(error, name).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
      expect(state.cancelled, name).toBe(true);
      expect(state.sent, `${name}: the body was read in full`).toBeLessThan(MAX_ANSWER_BYTES + 4 * 65_536);
    }
  });

  it("is refused from its declared length alone, before any of the body is read", async () => {
    const { state, response } = pieces(5 * MAX_ANSWER_BYTES, { declare: true });
    const error = await ASKS.evaluator(response);
    expect(error).toMatchObject({ code: "unavailable" });
    expect(state.cancelled).toBe(true);
    expect(state.sent).toBeLessThanOrEqual(8);
  });

  it("is no reason to refuse an answer that is just within the limit", async () => {
    const service = serviceFetch({
      answers: () => {
        const text = JSON.stringify({ ...answerOf(VALUE), pad: "" });
        return new Response(JSON.stringify({ ...JSON.parse(text), pad: "y".repeat(MAX_ANSWER_BYTES - text.length - 12) }), { status: 200, headers: { "content-type": "application/json" } });
      },
    });
    const transport = createService({ fetch: service.fetchImpl, window: remotePage().window, location: PAGE });
    const done = await transport.post("/kit/value", { want: "value" });
    expect(Object.keys(done)).toContain("pad");
  });

  it("holds for the whole of a stream, which is as long as it likes line by line and may not be more than the limit in all", async () => {
    const line = `${JSON.stringify({ type: "step", index: 0, pad: "z".repeat(60_000) })}\n`;
    const first = `${JSON.stringify({ type: "step", index: 0, versions: answerOf(BEST).versions, pad: "z".repeat(60_000) })}\n`; // (the first part says what it was made under, and no other does)
    let sent = 0;
    let cancelled = false;
    let pulled = 0;
    const endless = new Response(
      new ReadableStream({
        pull(controller) {
          const text = pulled === 0 ? first : line;
          pulled += 1;
          sent += text.length;
          controller.enqueue(new TextEncoder().encode(text));
        },
        cancel() {
          cancelled = true;
        },
      }),
      { status: 200, headers: { "content-type": "application/x-ndjson" } },
    );
    const service = serviceFetch({ answers: () => endless });
    const transport = createService({ fetch: service.fetchImpl, window: remotePage().window, location: PAGE });
    const seen = [];
    const error = await transport.stream("/upgrade", { mode: "farm-path" }, { onLine: (part) => seen.push(part) }).catch((e) => e);
    expect(error).toMatchObject({ code: "unavailable" });
    expect(cancelled).toBe(true);
    expect(sent).toBeLessThan(MAX_ANSWER_BYTES + 3 * line.length);
    expect(seen.length).toBeGreaterThan(5);
  });
});
