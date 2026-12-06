// The site's own door to the kit service (pipeline/trioforge/site/worker/proxy.js, which a build with --service-origin makes `_worker.js`): what it passes on and what it refuses, with a fake `fetch` and no network.
//
// The routes and the limits are held to the service's own source (pipeline/trioforge/service/app.py and schema.py), so that the worker cannot drift from what it stands in front of. Every request that is not one of the
// five routes is refused before the service is asked; nothing of a request but its body and its type goes to the service; the answer comes back untouched and in pieces, with three headers; and a service that is not there, is
// too slow or answers what is not its own is the JSON answer `unavailable`.

import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { ROUTES, WORDS, checkConfig, createProxy, createWorker, isProxyPath } from "../pipeline/trioforge/site/worker/proxy.js";

const ORIGIN = "https://service.example";
const CONFIG = { origin: ORIGIN, bodyBytes: 16 * 1024, upgradeBodyBytes: 128 * 1024, readMs: 300, answerMs: 400 };
const SITE = "https://trioforge.example";
const text = (path) => readFileSync(new URL(`../${path}`, import.meta.url), "utf8");
const enc = new TextEncoder();
const dec = new TextDecoder();

/** A fake fetch that records what it is asked and answers with `answer(url, init)` (a Response, or a promise of one, or a throw). */
function fake(answer = () => json({ ok: true })) {
  const calls = [];
  const fetchFn = async (url, init) => {
    calls.push({ url, init });
    return answer(url, init);
  };
  return { calls, fetchFn };
}
const json = (document, status = 200, headers = {}) => new Response(JSON.stringify(document), { status, headers: { "Content-Type": "application/json", ...headers } });
const proxyOf = (fetcher, config = CONFIG) => createProxy(config, fetcher.fetchFn);
const call = (proxy, path, init = {}) => proxy(new Request(SITE + path, init));
const post = (proxy, path, body = "{}", headers = {}) => call(proxy, path, { method: "POST", body, headers });
const errorOf = async (response) => (await response.json()).error;

describe("the routes", () => {
  it("are the five routes of the service, with their methods, as its source has them", () => {
    const app = text("pipeline/trioforge/service/app.py");
    const served = [...app.matchAll(/@app\.(get|post)\("(\/v1\/[a-z/-]+)"\)/g)].map((found) => `${found[1].toUpperCase()} ${found[2]}`).sort();
    expect(served).toHaveLength(5);
    expect(ROUTES.map((route) => `${route.method} ${route.path}`).sort()).toEqual(served);
    expect(Object.isFrozen(ROUTES) && ROUTES.every((route) => Object.isFrozen(route))).toBe(true);
  });

  it("have the limits of the service: 16 KiB for a request, 128 KiB for the Upgrade", () => {
    const schema = text("pipeline/trioforge/service/schema.py");
    const read = (name) => {
      const found = schema.match(new RegExp(`^${name} = (\\d+) \\* 1024$`, "m"));
      expect(found, name).not.toBeNull();
      return Number(found[1]) * 1024;
    };
    expect({ bodyBytes: read("MAX_BODY_BYTES"), upgradeBodyBytes: read("MAX_UPGRADE_BODY_BYTES") }).toEqual({ bodyBytes: CONFIG.bodyBytes, upgradeBodyBytes: CONFIG.upgradeBodyBytes });
    expect(ROUTES.map((route) => route.limit)).toEqual([null, "bodyBytes", "upgradeBodyBytes", "bodyBytes", "bodyBytes"]);
  });

  it("are asked at the origin and at the path of the table, with the body as it came and the one header of a body", async () => {
    for (const route of ROUTES) {
      const service = fake();
      const body = route.method === "POST" ? JSON.stringify({ trio: "pal-mnk-ber", pad: "é".repeat(50) }) : undefined;
      const response = await call(proxyOf(service), route.path, { method: route.method, body, headers: { "Content-Type": "text/plain" } });
      expect(response.status).toBe(200);
      expect(service.calls).toHaveLength(1);
      const { url, init } = service.calls[0];
      expect(url).toBe(ORIGIN + route.path);
      expect(init.method).toBe(route.method);
      expect(init.redirect).toBe("manual");
      expect(init.headers).toEqual(route.method === "POST" ? { "Content-Type": "application/json" } : {});
      if (route.method === "POST") expect(dec.decode(init.body)).toBe(body);
      else expect(init.body).toBeUndefined();
    }
  });
});

describe("what is not one of the five routes", () => {
  const HOSTILE_PATHS = [
    "/v1", "/v1/", "/v1/meta/", "/v1//meta", "/V1/meta", "/v1/META", "/v1/Meta", "/v1/me%74a", "/v1/meta%2F", "/v1/meta%00", "/v1/meta;x", "/v1/meta.json", "/v1/best-kit/", "/v1/best-kit/extra",
    "/v1/kit", "/v1/kit/", "/v1/kit/value/", "/v1/kit/other", "/v1/jobs/1", "/v1/upgrade/stream", "/v1/%2e%2e/meta", "/v1/%252e%252e/meta", "/v1/meta@evil.example", "/v1/@evil.example/meta",
    "/v1/.evil.example", "/v1/\\evil.example", "/v1/best_kit", "/v1/openapi.json", "/v1/docs",
  ];

  it("is a JSON 404 that the service never sees, whatever the method", async () => {
    for (const path of HOSTILE_PATHS) {
      for (const method of ["GET", "POST"]) {
        const service = fake();
        const response = await call(proxyOf(service), path, { method, body: method === "POST" ? "{}" : undefined });
        expect(response.status, `${method} ${path}`).toBe(404);
        expect(response.headers.get("content-type")).toBe("application/json");
        expect(response.headers.get("cache-control")).toBe("no-store");
        expect(await errorOf(response)).toEqual({ code: "not-found", message: WORDS["not-found"] });
        expect(service.calls, `${method} ${path}`).toEqual([]);
      }
    }
  });

  it("is a JSON 405 that says which method the route has, for every other method, and the service never sees it", async () => {
    for (const route of ROUTES) {
      for (const method of ["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"].filter((one) => one !== route.method)) {
        const service = fake();
        const response = await call(proxyOf(service), route.path, { method, body: ["GET", "HEAD"].includes(method) ? undefined : "{}" });
        expect(response.status, `${method} ${route.path}`).toBe(405);
        expect(response.headers.get("allow")).toBe(route.method);
        if (method !== "HEAD") expect(await errorOf(response)).toEqual({ code: "method-not-allowed", message: WORDS["method-not-allowed"] });
        expect(service.calls).toEqual([]);
      }
    }
  });

  it("cannot be made to reach another host: the address asked is the origin and the path of the table, whatever the request says", async () => {
    const hostile = [
      { path: "/v1/meta?url=https://evil.example/&host=evil.example", init: { headers: { Host: "evil.example", "X-Forwarded-Host": "evil.example", "X-Original-URL": "https://evil.example/", Forwarded: "host=evil.example" } } },
      { path: "/v1/meta#@evil.example", init: {} },
      { path: "/v1/meta", init: { headers: { "X-Forwarded-For": "6.6.6.6", Origin: "https://evil.example", Referer: "https://evil.example/", "X-HTTP-Method-Override": "DELETE", "Content-Location": "https://evil.example/" } } },
      { path: "/v1/best-kit?next=//evil.example", init: { method: "POST", body: "{}", headers: { Location: "https://evil.example", "Content-Type": "application/json; boundary=https://evil.example" } } },
    ];
    for (const { path, init } of hostile) {
      const service = fake();
      await call(proxyOf(service), path, init);
      expect(service.calls).toHaveLength(1);
      expect(service.calls[0].url).toBe(ORIGIN + path.split(/[?#]/)[0]);
    }
    // absolute addresses and other hosts in the request's own URL change nothing either
    for (const url of ["https://evil.example/v1/meta", "http://127.0.0.1:1/v1/meta", "https://evil.example:8443/v1/meta"]) {
      const service = fake();
      await proxyOf(service)(new Request(url));
      expect(service.calls.map((one) => one.url)).toEqual([`${ORIGIN}/v1/meta`]);
    }
  });

  it("is asked for no address, in any of a thousand odd paths, that is not the origin and a path of the table", async () => {
    const allowed = new Set(ROUTES.map((route) => ORIGIN + route.path));
    const service = fake();
    const proxy = proxyOf(service);
    const pieces = ["", "v1", "meta", "best-kit", "upgrade", "kit", "value", "motes", "..", ".", "%2e", "%2f", "%5c", "@", ":", "?", "#", "\\", "//", "evil.example", "%00", " ", "‮", "é"];
    let seed = 7;
    const next = () => (seed = (seed * 48271) % 2147483647);
    for (let at = 0; at < 1000; at += 1) {
      const path = "/" + Array.from({ length: 1 + (next() % 5) }, () => pieces[next() % pieces.length]).join("/");
      let url;
      try {
        url = new URL(SITE + path);
      } catch {
        continue;
      }
      const response = await proxy(new Request(url, { method: next() % 2 ? "POST" : "GET", body: undefined }));
      expect(response.status).toBeGreaterThanOrEqual(200);
    }
    for (const { url } of service.calls) expect(allowed.has(url), url).toBe(true);
  });
});

describe("what goes to the service", () => {
  it("is the body and the type of a body, and nothing else: no cookie, no authorization, no address of the visitor, no header at all", async () => {
    const service = fake();
    await post(proxyOf(service), "/v1/best-kit", "{}", {
      Cookie: "session=secret", Authorization: "Bearer secret", "X-Forwarded-For": "6.6.6.6", "CF-Connecting-IP": "6.6.6.6", "User-Agent": "visitor", Origin: SITE, Referer: SITE + "/trio/x/",
      "Accept-Language": "de", "Content-Type": "application/json; charset=utf-8", "X-Anything": "1", Cookie2: "x",
    });
    expect(Object.keys(service.calls[0].init.headers)).toEqual(["Content-Type"]);
    expect(service.calls[0].init.headers["Content-Type"]).toBe("application/json");
    expect(service.calls[0].init.credentials).toBeUndefined();
    const get = fake();
    await call(proxyOf(get), "/v1/meta", { headers: { Cookie: "session=secret", Authorization: "Bearer secret" } });
    expect(get.calls[0].init.headers).toEqual({});
  });
});

describe("the body of a request", () => {
  const ofSize = (size) => enc.encode(`{"pad":"${"x".repeat(size - 10)}"}`);

  it("goes on up to the limit of its route, to the byte, and is a 413 over it that the service never sees", async () => {
    for (const [route, limit] of [["/v1/best-kit", 16 * 1024], ["/v1/kit/value", 16 * 1024], ["/v1/kit/motes", 16 * 1024], ["/v1/upgrade", 128 * 1024]]) {
      const within = fake();
      expect((await post(proxyOf(within), route, ofSize(limit))).status, route).toBe(200);
      expect(within.calls[0].init.body.byteLength).toBe(limit);
      const over = fake();
      const response = await post(proxyOf(over), route, ofSize(limit + 1));
      expect(response.status, route).toBe(413);
      expect(await errorOf(response)).toEqual({ code: "too-large", message: WORDS["too-large"] });
      expect(response.headers.get("content-type")).toBe("application/json");
      expect(over.calls, route).toEqual([]);
    }
  });

  it("is refused from its declared length alone, before any of it is read", async () => {
    const service = fake();
    let pulled = 0;
    const body = new ReadableStream({
      pull(controller) {
        pulled += 1;
        controller.enqueue(enc.encode("x".repeat(1000)));
      },
    });
    const declared = new Request(SITE + "/v1/best-kit", { method: "POST", body, duplex: "half", headers: { "Content-Length": String(16 * 1024 + 1) } });
    const answer = await proxyOf(service)(declared);
    expect(answer.status).toBe(413);
    expect(await errorOf(answer)).toEqual({ code: "too-large", message: WORDS["too-large"] });
    expect(service.calls).toEqual([]);
    expect(pulled).toBeLessThanOrEqual(1); // (the stream may have been asked once to fill its buffer: none of it was read by the proxy)
    // a length that is within the limit is no reason to take it on trust: what arrives is counted
    const liar = new Request(SITE + "/v1/best-kit", { method: "POST", body: new Uint8Array(20 * 1024), headers: { "Content-Length": "10" } });
    expect((await proxyOf(fake())(liar)).status).toBe(413);
  });

  it("is refused as it grows past the limit when it does not say its length, and what is left of it is not read", async () => {
    const service = fake();
    let cancelled = false;
    let sent = 0;
    const body = new ReadableStream({
      pull(controller) {
        sent += 4096;
        controller.enqueue(new Uint8Array(4096));
      },
      cancel() {
        cancelled = true;
      },
    });
    const response = await proxyOf(service)(new Request(SITE + "/v1/best-kit", { method: "POST", body, duplex: "half" }));
    expect(response.status).toBe(413);
    expect(cancelled).toBe(true);
    expect(sent).toBeLessThan(16 * 1024 + 4 * 4096);
    expect(service.calls).toEqual([]);
  });

  it("is a 408 that the service never sees when it does not arrive in time, and the rest of it is not waited for", async () => {
    const service = fake();
    let cancelled = false;
    const body = new ReadableStream({
      start(controller) {
        controller.enqueue(enc.encode('{"a":'));
      },
      cancel() {
        cancelled = true;
      },
    });
    const began = Date.now();
    const response = await proxyOf(service)(new Request(SITE + "/v1/best-kit", { method: "POST", body, duplex: "half" }));
    expect(response.status).toBe(408);
    expect(await errorOf(response)).toEqual({ code: "slow-body", message: WORDS["slow-body"] });
    expect(Date.now() - began).toBeLessThan(CONFIG.readMs + 1500);
    expect(cancelled).toBe(true);
    expect(service.calls).toEqual([]);
  });

  it("is empty for a POST with no body, which the service refuses in its own words", async () => {
    const service = fake(() => json({ error: { code: "bad-json", message: "The body is not one JSON object." } }, 400));
    const response = await call(proxyOf(service), "/v1/best-kit", { method: "POST" });
    expect(response.status).toBe(400);
    expect(service.calls[0].init.body.byteLength).toBe(0);
  });
});

describe("the answer", () => {
  it("has the status and the body of the service's, untouched, and of its headers only the content type, the cache rule and the time to wait, with the two that every answer of the worker has", async () => {
    const answer = '{"versions":{"data_release":"data-2026-11-24"},"value":20196.63}';
    const service = fake(
      () =>
        new Response(answer, {
          status: 200,
          headers: {
            "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store", "Retry-After": "5", "Set-Cookie": "a=b; Path=/", Server: "uvicorn", "X-Powered-By": "python", "Access-Control-Allow-Origin": "*",
            Vary: "Origin", ETag: '"x"', "Content-Language": "en", Link: "<https://evil.example>; rel=preload", "Strict-Transport-Security": "max-age=1", "Content-Security-Policy": "default-src *", Date: "Tue, 01 Dec 2026 00:00:00 GMT",
          },
        }),
    );
    const response = await call(proxyOf(service), "/v1/meta");
    expect(response.status).toBe(200);
    expect(await response.text()).toBe(answer);
    expect([...response.headers.keys()].sort()).toEqual(["cache-control", "content-security-policy", "content-type", "retry-after", "x-content-type-options"]);
    expect(response.headers.get("content-type")).toBe("application/json"); // (the canonical type the worker has checked, not the header as it came)
    expect(response.headers.get("cache-control")).toBe("no-store");
    expect(response.headers.get("retry-after")).toBe("5");
    expect(response.headers.has("set-cookie")).toBe(false);
  });

  it("is never cacheable unless the service said how, in plain words, and a time to wait is whole seconds", async () => {
    const without = await call(proxyOf(fake(() => json({}))), "/v1/meta");
    expect(without.headers.get("cache-control")).toBe("no-store");
    expect(without.headers.has("retry-after")).toBe(false);
    for (const odd of ["public; x=<y>", "max-age=1\u0000", "a".repeat(101), "public, max-age=31536000, immutable, " + "b".repeat(90)]) {
      const response = await call(proxyOf(fake(() => json({}, 200, { "Cache-Control": odd }))), "/v1/meta");
      expect(response.headers.get("cache-control"), odd).toBe("no-store");
    }
    for (const odd of ["soon", "-1", "5.5", "Wed, 21 Oct 2026 07:28:00 GMT", "", "9999999"]) {
      const response = await call(proxyOf(fake(() => json({}, 503, { "Retry-After": odd }))), "/v1/meta");
      expect(response.headers.has("retry-after"), odd).toBe(false);
    }
  });

  it("passes the refusals and the faults of the service as they are, whatever the status", async () => {
    for (const [status, error] of [
      [400, { code: "bad-json", message: "The body is not one JSON object." }],
      [404, { code: "unknown-trio", message: "x" }],
      [409, { code: "release-changed", message: "y" }],
      [413, { code: "too-large", message: "z" }],
      [422, { code: "no-piercer", message: "w" }],
      [500, { code: "internal", message: "v" }],
      [503, { code: "busy", message: "u", retry_after: 5 }],
      [504, { code: "timeout", message: "t" }],
    ]) {
      const service = fake(() => json({ error }, status, status === 503 ? { "Retry-After": "5" } : {}));
      const response = await post(proxyOf(service), "/v1/best-kit");
      expect(response.status).toBe(status);
      expect(await response.json()).toEqual({ error });
      expect(response.headers.get("retry-after")).toBe(status === 503 ? "5" : null);
    }
  });

  it("comes in pieces, as the service makes them: a line is read before the next is made, and the bytes are the service's own", async () => {
    let control;
    const upstream = new ReadableStream({
      start(controller) {
        control = controller;
      },
    });
    const service = fake(() => new Response(upstream, { status: 200, headers: { "Content-Type": "application/x-ndjson", "Cache-Control": "no-store" } }));
    const response = await post(proxyOf(service), "/v1/upgrade", '{"mode":"farm-path"}');
    expect(response.status).toBe(200);
    expect(response.headers.get("content-type")).toBe("application/x-ndjson");
    const reader = response.body.getReader();
    const lines = ['{"type":"step","index":0}\n', '{"type":"step","index":1,"ident":"w1@4"}\n', '{"type":"done","stopped":"limit","steps":1}\n'];
    const got = [];
    for (const line of lines) {
      control.enqueue(enc.encode(line));
      const piece = await reader.read(); // (nothing after this line has been made yet: a proxy that held the stream back until it ended would wait here for ever)
      got.push(dec.decode(piece.value));
      expect(piece.done).toBe(false);
    }
    control.close();
    expect((await reader.read()).done).toBe(true);
    expect(got.join("")).toBe(lines.join(""));
  });

  it("is dropped with the visitor: a page that goes away cancels the stream to the service, which ends its job", async () => {
    let cancelled = null;
    const upstream = new ReadableStream({
      start(controller) {
        controller.enqueue(enc.encode('{"type":"step","index":0}\n'));
      },
      cancel(reason) {
        cancelled = reason ?? "cancelled";
      },
    });
    const service = fake(() => new Response(upstream, { status: 200, headers: { "Content-Type": "application/x-ndjson" } }));
    const response = await post(proxyOf(service), "/v1/upgrade");
    const reader = response.body.getReader();
    expect((await reader.read()).done).toBe(false);
    await reader.cancel("the page was closed");
    expect(cancelled).toBe("the page was closed");
  });
});

describe("a service that is not there", () => {
  const UNAVAILABLE = { code: "unavailable", message: "The calculation is not available now." };
  const body = async (response) => ({ status: response.status, type: response.headers.get("content-type"), cache: response.headers.get("cache-control"), error: await errorOf(response), keys: [...response.headers.keys()].sort() });

  it("that cannot be reached is the JSON answer unavailable, 502, and the words are the page's", async () => {
    expect(WORDS.unavailable).toBe(UNAVAILABLE.message);
    for (const failure of [new TypeError("fetch failed"), new Error("connection refused"), "a string"]) {
      const service = fake(() => {
        throw failure;
      });
      expect(await body(await post(proxyOf(service), "/v1/best-kit"))).toEqual({ status: 502, type: "application/json", cache: "no-store", error: UNAVAILABLE, keys: ["cache-control", "content-security-policy", "content-type", "x-content-type-options"] });
      const rejecting = fake(() => Promise.reject(failure));
      expect((await call(proxyOf(rejecting), "/v1/meta")).status).toBe(502);
    }
  });

  it("that has not begun to answer in time is the same answer, 504, and the request to it is ended", async () => {
    let signal = null;
    const service = fake(
      (url, init) =>
        new Promise((resolve, reject) => {
          signal = init.signal;
          init.signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
        }),
    );
    const began = Date.now();
    const result = await body(await post(proxyOf(service), "/v1/best-kit"));
    expect(result).toEqual({ status: 504, type: "application/json", cache: "no-store", error: UNAVAILABLE, keys: ["cache-control", "content-security-policy", "content-type", "x-content-type-options"] });
    expect(signal.aborted).toBe(true);
    expect(Date.now() - began).toBeGreaterThanOrEqual(CONFIG.answerMs - 20);
    expect(Date.now() - began).toBeLessThan(CONFIG.answerMs + 1500);
  });

  it("is timed for the whole of its answer, not only for the beginning of it: a stream that has begun and goes on past the limit is ended there, quietly", async () => {
    let control;
    let cancelled = false;
    const upstream = new ReadableStream({
      start(controller) {
        control = controller;
        controller.enqueue(enc.encode('{"type":"step","index":0}\n'));
      },
      cancel() {
        cancelled = true;
      },
    });
    const service = fake(() => new Response(upstream, { status: 200, headers: { "Content-Type": "application/x-ndjson" } }));
    const response = await post(proxyOf(service), "/v1/upgrade");
    const reader = response.body.getReader();
    expect(dec.decode((await reader.read()).value)).toContain('"step"');
    const began = Date.now();
    const ended = await reader.read(); // (nothing more comes: the answer ends at its deadline, as a stream that ended, with nothing thrown)
    expect(ended.done).toBe(true);
    expect(Date.now() - began).toBeLessThan(CONFIG.answerMs + 1500);
    expect(cancelled).toBe(true);
    expect(service.calls[0].init.signal.aborted).toBe(true);
    void control;
  });

  it("is not timed before its deadline: a stream that takes a while to make its lines goes on until it ends", async () => {
    let control;
    const upstream = new ReadableStream({
      start(controller) {
        control = controller;
        controller.enqueue(enc.encode('{"type":"step","index":0}\n'));
      },
    });
    const service = fake(() => new Response(upstream, { status: 200, headers: { "Content-Type": "application/x-ndjson" } }));
    const response = await post(proxyOf(service), "/v1/upgrade");
    const reader = response.body.getReader();
    await reader.read();
    await new Promise((done) => setTimeout(done, CONFIG.answerMs / 2));
    control.enqueue(enc.encode('{"type":"done","stopped":"limit","steps":0}\n'));
    control.close();
    expect(dec.decode((await reader.read()).value)).toContain('"done"');
    expect((await reader.read()).done).toBe(true);
  });

  it("that answers what is not its own is the same answer, 502, and what it sent is not passed on or read", async () => {
    const strange = [
      new Response("<html>Bad gateway</html>", { status: 502, headers: { "Content-Type": "text/html" } }),
      new Response("ok", { status: 200, headers: { "Content-Type": "text/html" } }),
      new Response("{}", { status: 200 }),
      new Response("{}", { status: 200, headers: { "Content-Type": "application/jsonp" } }),
      new Response("{}", { status: 200, headers: { "Content-Type": "text/json" } }),
      new Response(null, { status: 204, headers: { "Content-Type": "application/json" } }),
      new Response("{}", { status: 301, headers: { "Content-Type": "application/json", Location: "https://evil.example/" } }),
      new Response("{}", { status: 307, headers: { "Content-Type": "application/json", Location: "https://evil.example/" } }),
      new Response("{}", { status: 100 === 100 ? 200 : 100, headers: { "Content-Type": "application/xml" } }),
    ];
    for (const answer of strange) {
      const service = fake(() => answer);
      const response = await post(proxyOf(service), "/v1/best-kit");
      expect({ status: response.status, error: await errorOf(response), headers: [...response.headers.keys()].sort() }).toEqual({ status: 502, error: UNAVAILABLE, headers: ["cache-control", "content-security-policy", "content-type", "x-content-type-options"] });
    }
  });

  it("does not follow a redirect: the service is asked with `redirect: manual`, so another host is never asked for it", async () => {
    const service = fake(() => new Response(null, { status: 302, headers: { Location: "https://evil.example/v1/meta" } }));
    const response = await call(proxyOf(service), "/v1/meta");
    expect(response.status).toBe(502);
    expect(service.calls).toHaveLength(1);
    expect(service.calls[0].init.redirect).toBe("manual");
  });
});

describe("the type the browser is told", () => {
  const SECURITY = { "x-content-type-options": "nosniff", "content-security-policy": "default-src 'none'; frame-ancestors 'none'" };

  it("is the canonical one the worker has checked, never the header as it came", async () => {
    for (const [sent, canonical] of [
      ["application/json", "application/json"],
      ["APPLICATION/JSON", "application/json"],
      ["application/json; charset=utf-8", "application/json"],
      ["application/json;charset=UTF-8", "application/json"],
      ["application/x-ndjson", "application/x-ndjson"],
      ["application/x-ndjson; charset=utf-8", "application/x-ndjson"],
    ]) {
      const response = await post(proxyOf(fake(() => new Response("{}", { status: 200, headers: { "Content-Type": sent } }))), "/v1/best-kit");
      expect(response.status, sent).toBe(200);
      expect(response.headers.get("content-type"), sent).toBe(canonical);
    }
  });

  it("is not passed on for a header that says more than one thing or a parameter that is not a charset: that is not the service's answer", async () => {
    for (const sent of ["application/json;a=b, text/html", "application/json, text/html", "application/json; boundary=x", "application/json; charset=utf-7", "application/json;charset=utf-8;x=y", "text/html, application/json", "application/json\t;a=b, text/html"]) {
      const service = fake(() => new Response("<html>a page</html>", { status: 200, headers: { "Content-Type": sent } }));
      const response = await post(proxyOf(service), "/v1/best-kit");
      expect(response.status, sent).toBe(502);
      expect(response.headers.get("content-type"), sent).toBe("application/json");
      expect(await errorOf(response)).toEqual({ code: "unavailable", message: WORDS.unavailable });
    }
  });

  it("has nosniff and a policy that allows nothing, on every answer of the worker: its own refusals and the service's answers, whatever the status", async () => {
    const answers = [];
    for (const [method, path, init] of [
      ["GET", "/v1/nothing", {}], ["POST", "/v1/meta", { body: "{}" }], ["POST", "/v1/best-kit", { body: "x".repeat(17 * 1024) }], ["GET", "/v1/meta", {}], ["POST", "/v1/best-kit", { body: "{}" }], ["POST", "/v1/upgrade", { body: "{}" }],
    ]) {
      for (const upstream of [() => json({ ok: true }), () => json({ error: { code: "busy" } }, 503, { "Retry-After": "5" }), () => json({ error: { code: "internal" } }, 500), () => new Response("<html></html>", { status: 502, headers: { "Content-Type": "text/html" } }), () => new Response("{}", { status: 200, headers: { "Content-Type": "application/x-ndjson" } }), () => {
        throw new TypeError("fetch failed");
      }]) {
        answers.push([`${method} ${path}`, await call(proxyOf(fake(upstream)), path, { method, ...init })]);
      }
    }
    for (const [name, response] of answers) for (const [header, value] of Object.entries(SECURITY)) expect(response.headers.get(header), `${name} ${header}`).toBe(value);
    expect(new Set(answers.map(([, response]) => response.status)).size).toBeGreaterThan(5);
  });

  it("has them on the answer of a worker that has no configuration, and of a path with no static files to give", async () => {
    const bare = createWorker(null, fake().fetchFn);
    const response = await bare.fetch(new Request(SITE + "/v1/meta"), {});
    for (const [header, value] of Object.entries(SECURITY)) expect(response.headers.get(header)).toBe(value);
    const none = await createWorker(CONFIG, fake().fetchFn).fetch(new Request(SITE + "/"), {});
    for (const [header, value] of Object.entries(SECURITY)) expect(none.headers.get(header)).toBe(value);
  });
});

describe("a body that cannot be read to its end", () => {
  const stalled = (error) =>
    new ReadableStream({
      start(controller) {
        controller.enqueue(enc.encode('{"type":"step","index":0}\n'));
      },
      pull() {
        throw error;
      },
    });

  it("ends the answer quietly when the reading fails: what came is passed, nothing is thrown, and the timer of the answer is let go of", async () => {
    const service = fake(() => new Response(stalled(new TypeError("terminated")), { status: 200, headers: { "Content-Type": "application/x-ndjson" } }));
    const response = await post(proxyOf(service), "/v1/upgrade");
    expect(response.status).toBe(200);
    const reader = response.body.getReader();
    const first = await reader.read();
    expect(dec.decode(first.value)).toContain('"step"');
    expect((await reader.read()).done).toBe(true);
  });

  it("is no uncaught exception or rejection of the runtime, whatever the reading fails with", async () => {
    const seen = [];
    const on = (error) => seen.push(error);
    process.on("unhandledRejection", on);
    process.on("uncaughtException", on);
    try {
      for (const failure of [new TypeError("terminated"), new DOMException("aborted", "AbortError"), "a string", null]) {
        const service = fake(() => new Response(stalled(failure), { status: 200, headers: { "Content-Type": "application/x-ndjson" } }));
        const response = await post(proxyOf(service), "/v1/upgrade");
        const text = await response.text();
        expect(text).toContain('"step"');
      }
      await new Promise((done) => setTimeout(done, 50));
    } finally {
      process.off("unhandledRejection", on);
      process.off("uncaughtException", on);
    }
    expect(seen).toEqual([]);
  });

  it("is ended at the deadline of the whole answer for a JSON answer too, which a service that stalls with the body half sent cannot hold open", async () => {
    let cancelled = false;
    const half = new ReadableStream({
      start(controller) {
        controller.enqueue(enc.encode('{"versions":'));
      },
      cancel() {
        cancelled = true;
      },
    });
    const service = fake(() => new Response(half, { status: 200, headers: { "Content-Type": "application/json" } }));
    const response = await call(proxyOf(service), "/v1/meta");
    const began = Date.now();
    expect(await response.text()).toBe('{"versions":');
    expect(Date.now() - began).toBeLessThan(CONFIG.answerMs + 1500);
    expect(cancelled).toBe(true);
  });

  it("lets go of the timer when the answer is read to its end, so that nothing is left to fire later", async () => {
    const service = fake(() => json({ ok: true }));
    const response = await call(proxyOf(service), "/v1/meta");
    await response.text();
    await new Promise((done) => setTimeout(done, CONFIG.answerMs + 100));
    expect(service.calls[0].init.signal.aborted).toBe(false);
  });
});

describe("a platform that is at capacity", () => {
  const BUSY_WORDS = "The service is busy: ask again later.";
  const busy = async (response) => ({ status: response.status, retryAfter: response.headers.get("retry-after"), type: response.headers.get("content-type"), error: await errorOf(response) });

  it("has the words of the service's own busy answer", () => {
    expect(text("pipeline/trioforge/service/schema.py")).toContain(`"busy": "${BUSY_WORDS}"`);
    expect(WORDS.busy).toBe(BUSY_WORDS);
  });

  it("is the service's busy answer when it answers 429 or 503 with what is not the service's own JSON: 503, with the time to wait", async () => {
    for (const [status, type, retry, seconds] of [[429, "text/html", "30", 30], [503, "text/html", "7", 7], [503, "text/plain", null, 5], [429, "application/json, text/html", "12", 12], [503, null, "soon", 5], [429, "text/html", "0", 5], [503, "text/html", "99999", 5], [429, "text/html", "-3", 5], [429, "text/html", "2.5", 5]]) {
      const headers = { ...(type === null ? {} : { "Content-Type": type }), ...(retry === null ? {} : { "Retry-After": retry }) };
      const service = fake(() => new Response("<html>capacity</html>", { status, headers }));
      const answer = await busy(await post(proxyOf(service), "/v1/best-kit"));
      expect(answer, `${status} ${type} ${retry}`).toEqual({ status: 503, retryAfter: String(seconds), type: "application/json", error: { code: "busy", message: BUSY_WORDS, retry_after: seconds } });
    }
  });

  it("leaves the service's own 429 and 503 as they are: its JSON passes on, and any other status that is not its own is still unavailable", async () => {
    const own = fake(() => json({ error: { code: "busy", message: BUSY_WORDS, retry_after: 5 } }, 503, { "Retry-After": "5" }));
    expect(await busy(await post(proxyOf(own), "/v1/best-kit"))).toEqual({ status: 503, retryAfter: "5", type: "application/json", error: { code: "busy", message: BUSY_WORDS, retry_after: 5 } });
    for (const status of [401, 403, 404, 500, 502, 504]) {
      const html = fake(() => new Response("<html></html>", { status, headers: { "Content-Type": "text/html" } }));
      const response = await post(proxyOf(html), "/v1/best-kit");
      expect(response.status, String(status)).toBe(502);
      expect((await errorOf(response)).code).toBe("unavailable");
    }
  });
});

describe("the key between the proxy and the service", () => {
  const KEY = "k3y-Of-the-Proxy_0123456789.abc";
  const headersOf = (service) => service.calls[0].init.headers;

  it("is sent in X-TrioForge-Proxy on every route when the worker has one, and is the only header besides the content type", async () => {
    for (const route of ROUTES) {
      const service = fake();
      const worker = createWorker(CONFIG, service.fetchFn);
      await worker.fetch(new Request(SITE + route.path, { method: route.method, body: route.method === "POST" ? "{}" : undefined }), { SERVICE_KEY: KEY });
      expect(headersOf(service), route.path).toEqual(route.method === "POST" ? { "Content-Type": "application/json", "X-TrioForge-Proxy": KEY } : { "X-TrioForge-Proxy": KEY });
    }
  });

  it("is sent with nothing else of the visitor's, and a header of that name from the visitor is never passed on, whether the worker has a key or not", async () => {
    for (const env of [{}, { SERVICE_KEY: KEY }, { SERVICE_KEY: "" }, { SERVICE_KEY: undefined }, { SERVICE_KEY: null }]) {
      const service = fake();
      const worker = createWorker(CONFIG, service.fetchFn);
      await worker.fetch(new Request(SITE + "/v1/best-kit", { method: "POST", body: "{}", headers: { "X-TrioForge-Proxy": "the-visitors-guess", "x-triOforge-proxy": "another", Cookie: "a=b" } }), env);
      const headers = headersOf(service);
      const keyed = typeof env.SERVICE_KEY === "string" && env.SERVICE_KEY !== "";
      expect(Object.keys(headers).sort(), JSON.stringify(env)).toEqual(keyed ? ["Content-Type", "X-TrioForge-Proxy"] : ["Content-Type"]);
      expect(Object.values(headers).join(" ")).not.toContain("the-visitors-guess");
      if (keyed) expect(headers["X-TrioForge-Proxy"]).toBe(KEY);
    }
  });

  it("is unset on both sides as before: no header at all", async () => {
    const service = fake();
    await createWorker(CONFIG, service.fetchFn).fetch(new Request(SITE + "/v1/meta"), { ASSETS: { fetch: async () => new Response("") } });
    expect(headersOf(service)).toEqual({});
    const direct = fake();
    await call(proxyOf(direct), "/v1/meta");
    expect(headersOf(direct)).toEqual({});
  });

  it("is never in an answer: not in a header, not in the body, whatever the service answers, and not in what the worker logs", async () => {
    const logged = [];
    const originals = ["log", "info", "warn", "error", "debug"].map((name) => [name, console[name]]);
    for (const [name] of originals) console[name] = (...args) => logged.push(args.map(String).join(" "));
    try {
      for (const upstream of [() => json({ ok: true }), () => json({ error: { code: "forbidden" } }, 403), () => new Response("<html></html>", { status: 503, headers: { "Content-Type": "text/html" } }), () => {
        throw new TypeError("fetch failed");
      }]) {
        const service = fake(upstream);
        const response = await createWorker(CONFIG, service.fetchFn).fetch(new Request(SITE + "/v1/best-kit", { method: "POST", body: "{}" }), { SERVICE_KEY: KEY });
        const everything = [...response.headers.entries()].flat().join(" ") + (await response.text());
        expect(everything).not.toContain(KEY);
      }
    } finally {
      for (const [name, original] of originals) console[name] = original;
    }
    expect(logged.join(" ")).not.toContain(KEY);
    expect(text("pipeline/trioforge/site/worker/proxy.js")).not.toMatch(/console\./);
  });

  it("that cannot be sent as a header is not sent: the answer is unavailable and the service is not asked", async () => {
    for (const bad of ["has space", "new\nline", "tab\there", "ünï", "x".repeat(201)]) {
      const service = fake();
      const response = await createWorker(CONFIG, service.fetchFn).fetch(new Request(SITE + "/v1/meta"), { SERVICE_KEY: bad });
      expect(response.status, JSON.stringify(bad)).toBe(502);
      expect((await errorOf(response)).code).toBe("unavailable");
      expect(service.calls).toEqual([]);
    }
    for (const bad of [5, {}, ["a"], true]) {
      const service = fake();
      expect((await createWorker(CONFIG, service.fetchFn).fetch(new Request(SITE + "/v1/meta"), { SERVICE_KEY: bad })).status).toBe(502);
      expect(service.calls).toEqual([]);
    }
  });
});

describe("the worker of a built site", () => {
  const environment = () => {
    const seen = [];
    return { seen, env: { ASSETS: { fetch: async (request) => (seen.push(request), new Response("a static file", { status: 200, headers: { "X-From": "assets" } })) } } };
  };

  it("gives every path that is not /v1 to the static files, untouched, and /v1 to the proxy", async () => {
    const service = fake();
    const worker = createWorker(CONFIG, service.fetchFn);
    const { seen, env } = environment();
    for (const path of ["/", "/trio/pal-mnk-ber/", "/assets/app-ABC.js", "/data/pal-mnk-ber/wiki-own.json", "/v10/meta", "/v1x", "/api/v1/meta", "/robots.txt", "/_worker.js", "/_routes.json"]) {
      const request = new Request(SITE + path);
      const response = await worker.fetch(request, env);
      expect(await response.text(), path).toBe("a static file");
      expect(response.headers.get("x-from")).toBe("assets");
      expect(seen.at(-1)).toBe(request);
    }
    expect(service.calls).toEqual([]);
    const meta = await worker.fetch(new Request(SITE + "/v1/meta"), env);
    expect(meta.status).toBe(200);
    expect(service.calls.map((one) => one.url)).toEqual([`${ORIGIN}/v1/meta`]);
    expect(seen).toHaveLength(10);
    expect(["/v1", "/v1/", "/v1/x", "/v1/meta"].every(isProxyPath) && !["/", "/v10", "/v1x", "/a/v1/"].some(isProxyPath)).toBe(true);
  });

  it("knows no static files when it is given none, and is no proxy without a configuration (the file as it is in the repository)", async () => {
    const service = fake();
    const worker = createWorker(CONFIG, service.fetchFn);
    expect((await worker.fetch(new Request(SITE + "/"), {})).status).toBe(404);
    const bare = createWorker(null, service.fetchFn);
    const { env } = environment();
    expect((await bare.fetch(new Request(SITE + "/v1/meta"), env)).status).toBe(502);
    expect(await (await bare.fetch(new Request(SITE + "/"), env)).text()).toBe("a static file");
    expect(service.calls).toEqual([]);
  });
});

describe("the configuration", () => {
  it("is an origin and four whole numbers, and nothing else is taken", () => {
    expect(checkConfig(CONFIG)).toEqual(CONFIG);
    expect(checkConfig({ ...CONFIG, origin: "http://127.0.0.1:8790" }).origin).toBe("http://127.0.0.1:8790");
    for (const origin of ["", "service.example", "https://", "https://service.example/", "https://service.example/v1", "https://service.example?x=1", "https://user:pass@service.example", "ftp://service.example", "https://service.example:99999999", "https://[::1]:8080", "https://sérvice.example", "https://service.example#x", null, 5]) {
      expect(() => checkConfig({ ...CONFIG, origin }), String(origin)).toThrow(TypeError);
    }
    for (const name of ["bodyBytes", "upgradeBodyBytes", "readMs", "answerMs"]) {
      for (const bad of [0, -1, 1.5, "10", null, undefined, Infinity, 2 ** 40]) expect(() => checkConfig({ ...CONFIG, [name]: bad }), `${name} ${bad}`).toThrow(TypeError);
    }
    expect(() => checkConfig(null)).toThrow(TypeError);
    expect(() => createProxy({ ...CONFIG, origin: "https://service.example/v1" })).toThrow(TypeError);
  });

  it("refuses a time of 2**31 milliseconds or more, which a timer takes for a time that is already over (it fires at once), and takes the longest a timer can wait", () => {
    const longest = 2 ** 31 - 1;
    for (const name of ["readMs", "answerMs"]) {
      expect(checkConfig({ ...CONFIG, [name]: longest })[name], name).toBe(longest);
      for (const bad of [2 ** 31, 2 ** 31 + 1, 2 ** 32, 2 ** 40]) expect(() => checkConfig({ ...CONFIG, [name]: bad }), `${name} ${bad}`).toThrow(/at most|milliseconds|timer/);
    }
    for (const name of ["bodyBytes", "upgradeBodyBytes"]) expect(checkConfig({ ...CONFIG, [name]: 2 ** 31 })[name], `${name} is a number of bytes, not a time`).toBe(2 ** 31);
  });
});

describe("the release handshake", () => {
  const body = '{"trio":"pal-mnk-ber","level":55,"expect_release":"data-2026-12-08","budget_ms":60000}';

  it("passes the field expect_release to the service in the body as it came, on every route that has a body", async () => {
    for (const route of ROUTES.filter((found) => found.method === "POST")) {
      const service = fake();
      await post(proxyOf(service), route.path, body);
      expect(dec.decode(service.calls[0].init.body), route.path).toBe(body);
    }
  });

  it("passes the two refusals of a release that does not fit, release-changed (409) and unknown-level (404), with their status, their body and no change of either", async () => {
    for (const [status, error] of [
      [409, { code: "release-changed", message: "The service now has another data release than the one expected." }],
      [404, { code: "unknown-level", message: "The service has no data for this level." }],
    ]) {
      for (const route of ROUTES.filter((found) => found.method === "POST")) {
        const service = fake(() => json({ error }, status, { "Cache-Control": "no-store", Vary: "Origin", "Set-Cookie": "a=b" }));
        const response = await post(proxyOf(service), route.path, body);
        expect(response.status, `${route.path} ${status}`).toBe(status);
        expect(await response.json(), `${route.path} ${status}`).toEqual({ error });
        expect(response.headers.get("cache-control")).toBe("no-store");
        expect(response.headers.has("set-cookie")).toBe(false);
        expect(service.calls, `${route.path} ${status}: asked once, no retry`).toHaveLength(1);
      }
    }
  });

  it("passes an answer that names what it was made under as it is, the stream's first line included, whatever the release: the request's own, and another one that the worker does not look at", async () => {
    // the request asks for data-2026-12-08; an answer made under that release, and one made under another release and other rules (the page is the one that looks at what an answer was made under)
    for (const [release, rules] of [["data-2026-12-08", "2026-12-08"], ["data-2031-05-17", "2031-05-18"], ["data-2026-12-08", "2031-05-18"]]) {
      const versions = `{"data_release":"${release}","rules_version":"${rules}"}`;
      const answer = `{"versions":${versions},"value":1}`;
      const response = await post(proxyOf(fake(() => json(JSON.parse(answer)))), "/v1/best-kit", body);
      expect(response.status, release).toBe(200);
      expect(await response.text(), release).toBe(answer);
      const lines = `{"type":"step","index":0,"versions":${versions}}\n{"type":"done","stopped":"limit","steps":0,"elapsed_ms":1}\n`;
      const service = fake(() => new Response(lines, { status: 200, headers: { "Content-Type": "application/x-ndjson", "Cache-Control": "no-store" } }));
      const streamed = await post(proxyOf(service), "/v1/upgrade", body);
      expect(streamed.status, release).toBe(200);
      expect(await streamed.text(), release).toBe(lines);
    }
  });
});
