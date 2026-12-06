// The site's own door to the kit service: the Cloudflare Pages worker (`_worker.js`) that passes the five routes of /v1 on to the service, so that the page and the service are one origin and the page
// needs no CORS and no other origin in its content security policy.
//
// The site build (`--engine remote --service-origin https://...`) copies this file to `_worker.js` with the one line at its end replaced by the origin and the limits of the site it builds, and writes a
// `_routes.json` that sends only `/v1/*` here: every other path is a static file, served as it is today with the headers of the site's `_headers` (which apply to static files only: the headers of an answer of
// this worker are the ones it sets below). A request for anything else that does reach it (a `_routes.json` that is not read) is given to the static files, never to the service.
//
// What it does, for each request under /v1:
//   * the path and the method are looked up in the table of the five routes, exactly (no case, no trailing slash, no encoded form, and the query is ignored): another path is 404, another method on a route 405;
//   * the address that is asked is made of the configured origin and the path of the route in the table, and of nothing in the request, so that nothing but that origin can be reached, whatever the request says;
//   * the body of a POST is read up to the limit of its route (the service's own: 16 KiB, 128 KiB for the Upgrade) and in at most `readMs`, and goes on as it was read; a body that is longer is 413 and one that is slow 408,
//     and neither is sent to the service;
//   * only `Content-Type: application/json` goes to the service, and the key between the proxy and the service when the worker has one (`env.SERVICE_KEY`, in `X-TrioForge-Proxy`: the service refuses every call
//     without it, so that its public address is no way round this worker and its limits; a header of that name from a visitor is never passed on). Not a cookie, not an authorization, not an address of the
//     visitor, nothing else;
//   * the answer is passed on as a stream, untouched (a stream of lines comes line by line, and a visitor who goes away cancels the answer, which closes the connection to the service and ends its job). Only its
//     status, its type, its `Cache-Control` (`no-store` when it has none) and its `Retry-After` come out. Never a cookie. The type is the canonical one the worker has checked (`application/json` or
//     `application/x-ndjson`), never the header as it came; and every answer of this worker has `X-Content-Type-Options: nosniff` and a policy that allows nothing (`_headers` applies to static files only);
//   * the whole of an answer, the beginning and the body, has `answerMs`: past it the answer ends where it is, and a body that cannot be read to its end (the service went away, the visitor did) ends it quietly;
//   * a service that cannot be reached, that has not begun its answer in `answerMs`, or that answers what is not its own (a redirect, a page that is not JSON) is the JSON answer
//     `{"error": {"code": "unavailable", "message": "The calculation is not available now."}}` (502, and 504 for the one that is too slow), which the page reads as a calculation that is not there. A platform
//     that says it is at capacity (429 or 503, and not in the service's JSON) is the service's own `busy` answer: 503 with `Retry-After`.

/** The five routes of the service: the method, the path, and what a body may be (the limit is a key of the configuration, `null` for no body). */
export const ROUTES = Object.freeze([
  Object.freeze({ method: "GET", path: "/v1/meta", limit: null }),
  Object.freeze({ method: "POST", path: "/v1/best-kit", limit: "bodyBytes" }),
  Object.freeze({ method: "POST", path: "/v1/upgrade", limit: "upgradeBodyBytes" }),
  Object.freeze({ method: "POST", path: "/v1/kit/value", limit: "bodyBytes" }),
  Object.freeze({ method: "POST", path: "/v1/kit/motes", limit: "bodyBytes" }),
]);

export const WORDS = Object.freeze({
  "not-found": "There is nothing at this address.",
  "method-not-allowed": "This address does not take this method.",
  "too-large": "The body is too large.",
  "slow-body": "The body did not arrive in time.",
  unavailable: "The calculation is not available now.",
  busy: "The service is busy: ask again later.",
});
const STATUS = Object.freeze({ "not-found": 404, "method-not-allowed": 405, "too-large": 413, "slow-body": 408 });
const ORIGIN = /^https?:\/\/[A-Za-z0-9.-]{1,100}(?::[0-9]{1,5})?$/;
/** The types of the service's answers, as the header may say them: the type, and at most a charset of UTF-8. Whatever else the header has, it is not the service's answer. */
const ANSWER_TYPE = /^(application\/json|application\/x-ndjson)(?:[ ]?;[ ]?charset=utf-8)?$/;
const RETRY_AFTER = /^[0-9]{1,6}$/;
/** The seconds a visitor is told to wait when the platform said it was at capacity and did not say how long (or said what is no time). */
const BUSY_RETRY_S = 5;
const MOST_RETRY_S = 3600;
/** The two headers of every answer of this worker: a page that was never meant to be one (`default-src 'none'`), and not to be sniffed into one. */
const SAFE_HEADERS = Object.freeze({ "X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'" });
/** The header that carries the key between the proxy and the service, and what a key may be (visible ASCII, no space, up to 200 characters: a header value that cannot be mistaken for two). */
const KEY_HEADER = "X-TrioForge-Proxy";
const KEY_SHAPE = /^[\x21-\x7e]{1,200}$/;
const CACHE_CONTROL = /^[A-Za-z0-9=, -]{1,100}$/;
const FAILED = Symbol("failed");

/** The JSON answer of a refusal or a fault of this worker (the shape of the service's own: `{error: {code, message}}`). */
function refusal(code, status = STATUS[code], more = {}, extra = {}) {
  return new Response(JSON.stringify({ error: { code, message: WORDS[code], ...extra } }), { status, headers: { "Content-Type": "application/json", "Cache-Control": "no-store", ...SAFE_HEADERS, ...more } });
}

/** The service's own busy answer (503, with the seconds to wait in the header and in the body), for a platform that says it is at capacity in words that are not the service's. */
function busy(upstreamRetry) {
  const seconds = typeof upstreamRetry === "string" && RETRY_AFTER.test(upstreamRetry) && Number(upstreamRetry) >= 1 && Number(upstreamRetry) <= MOST_RETRY_S ? Number(upstreamRetry) : BUSY_RETRY_S;
  return refusal("busy", 503, { "Retry-After": String(seconds) }, { retry_after: seconds });
}

/** The longest a timer waits: one given 2**31 ms or more fires at once. */
const MOST_TIMER_MS = 2 ** 31 - 1;

/** Whether a configuration is the one a site is built with: the origin of the service, two limits of bytes and two times. */
export function checkConfig(config) {
  const whole = (value, most) => Number.isInteger(value) && value > 0 && value <= most;
  if (config === null || typeof config !== "object") throw new TypeError("the proxy has no configuration");
  if (typeof config.origin !== "string" || !ORIGIN.test(config.origin)) throw new TypeError("the origin of the service is a scheme, a host and perhaps a port, such as https://service.example");
  for (const name of ["bodyBytes", "upgradeBodyBytes"]) if (!whole(config[name], 2 ** 31)) throw new TypeError(`${name} is a whole number above 0`);
  for (const name of ["readMs", "answerMs"]) if (!whole(config[name], MOST_TIMER_MS)) throw new TypeError(`${name} is a whole number of milliseconds, at most ${MOST_TIMER_MS}`);
  return Object.freeze({ ...config });
}

/**
 * Read a body up to `limit` bytes in at most `ms` milliseconds: `{bytes}`, or `{refused: "too-large" | "slow-body"}` (the rest of the body is then not read).
 * @param {ReadableStream<Uint8Array> | null} stream
 */
async function readLimited(stream, limit, ms) {
  if (stream === null) return { bytes: new Uint8Array(0) };
  const reader = stream.getReader();
  const chunks = [];
  let size = 0;
  let timer;
  const slow = new Promise((resolve) => {
    timer = setTimeout(() => resolve(FAILED), ms);
  });
  try {
    for (;;) {
      const next = await Promise.race([reader.read(), slow]);
      if (next === FAILED) {
        reader.cancel().catch(() => {});
        return { refused: "slow-body" };
      }
      if (next.done) break;
      size += next.value.byteLength;
      if (size > limit) {
        reader.cancel().catch(() => {});
        return { refused: "too-large" };
      }
      chunks.push(next.value);
    }
  } finally {
    clearTimeout(timer);
  }
  const bytes = new Uint8Array(size);
  let at = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, at);
    at += chunk.byteLength;
  }
  return { bytes };
}

/** The canonical type of an answer that is the service's (`application/json` or `application/x-ndjson`), or null for any other header, whatever else it says. */
function typeOf(answer) {
  const found = ANSWER_TYPE.exec((answer.headers.get("content-type") ?? "").trim().toLowerCase());
  return found === null ? null : found[1];
}

/** Whether what came back is the service's: a final status that is not a redirect, and a JSON or a stream of JSON lines. */
function isTheServices(answer) {
  if (!((answer.status >= 200 && answer.status < 300 && answer.status !== 204 && answer.status !== 205) || (answer.status >= 400 && answer.status < 600))) return false;
  return typeOf(answer) !== null;
}

const EXPIRED = Symbol("expired");

/**
 * The answer of the service as the page gets it: its body as it comes, and of its headers only the canonical type, the cache rule and the time to wait (and the two of every answer of this worker). The body
 * has the deadline of the whole answer (`control` is aborted by its timer, which this lets go of when the body ends): past it the body ends where it is. A body that cannot be read to its end (the service went
 * away, or the visitor) ends it too, quietly: nothing is thrown, so no exception is left for the runtime to report. A visitor who goes away cancels the body, which ends the request to the service.
 */
function passOn(answer, control, timer) {
  const headers = new Headers(SAFE_HEADERS);
  headers.set("Content-Type", typeOf(answer));
  const cache = answer.headers.get("cache-control");
  headers.set("Cache-Control", cache !== null && CACHE_CONTROL.test(cache) ? cache : "no-store");
  const retry = answer.headers.get("retry-after");
  if (retry !== null && RETRY_AFTER.test(retry)) headers.set("Retry-After", retry);
  if (answer.body === null) {
    clearTimeout(timer);
    return new Response(null, { status: answer.status, headers });
  }
  const reader = answer.body.getReader();
  const expired = new Promise((resolve) => control.signal.addEventListener("abort", () => resolve(EXPIRED), { once: true }));
  let over = false;
  const end = (controller) => {
    if (over) return;
    over = true;
    clearTimeout(timer);
    try {
      controller.close();
    } catch {
      // the visitor has gone: there is nobody to tell
    }
  };
  const body = new ReadableStream({
    async pull(controller) {
      try {
        const next = await Promise.race([reader.read(), expired]);
        if (next === EXPIRED) {
          reader.cancel().catch(() => {});
          end(controller);
        } else if (next.done) end(controller);
        else controller.enqueue(next.value);
      } catch {
        end(controller); // (the reading failed: what came has been passed, and the rest is not)
      }
    },
    cancel(reason) {
      over = true;
      clearTimeout(timer);
      reader.cancel(reason).catch(() => {});
      control.abort();
    },
  });
  return new Response(body, { status: answer.status, headers });
}

/**
 * The proxy: `createProxy(config, fetchFn)` is a function from a Request to a Response (a promise of one). `config` is {origin, bodyBytes, upgradeBodyBytes, readMs, answerMs}; `fetchFn` is `fetch` (a fake one in
 * the tests). It never throws, and it asks `fetchFn` for nothing but the origin of the configuration.
 */
export function createProxy(config, fetchFn = globalThis.fetch) {
  const { origin, readMs, answerMs, ...limits } = checkConfig(config);
  const table = new Map(ROUTES.map((route) => [route.path, route]));

  /** `key` is the key between the proxy and the service (`env.SERVICE_KEY` of the worker): none when it is absent or empty. */
  return async function proxy(request, key = undefined) {
    const path = new URL(request.url).pathname;
    const route = table.get(path);
    if (route === undefined) return refusal("not-found");
    if (request.method !== route.method) return refusal("method-not-allowed", undefined, { Allow: route.method });
    const keyed = key !== undefined && key !== null && key !== "";
    if (keyed && (typeof key !== "string" || !KEY_SHAPE.test(key))) return refusal("unavailable", 502); // (a key that cannot be sent as it is is not sent, and nothing is asked of the service)
    let body;
    if (route.limit !== null) {
      const limit = limits[route.limit];
      const declared = request.headers.get("content-length");
      if (declared !== null && /^[0-9]+$/.test(declared) && Number(declared) > limit) {
        request.body?.cancel().catch(() => {});
        return refusal("too-large");
      }
      const read = await readLimited(request.body, limit, readMs);
      if (read.refused !== undefined) return refusal(read.refused);
      body = read.bytes;
    }
    const control = new AbortController();
    const timer = setTimeout(() => control.abort(), answerMs); // (the deadline of the whole answer: passOn lets go of it when the body has ended)
    let answer;
    try {
      // (the address is the origin and the path of the route in the table: nothing of the request's own address is in it, and the headers are made here: none of the visitor's)
      answer = await fetchFn(origin + route.path, {
        method: route.method,
        headers: { ...(route.method === "POST" ? { "Content-Type": "application/json" } : {}), ...(keyed ? { [KEY_HEADER]: key } : {}) },
        body,
        redirect: "manual",
        signal: control.signal,
      });
    } catch {
      clearTimeout(timer);
      return refusal("unavailable", control.signal.aborted ? 504 : 502);
    }
    if (!isTheServices(answer)) {
      clearTimeout(timer);
      answer.body?.cancel().catch(() => {});
      return answer.status === 429 || answer.status === 503 ? busy(answer.headers.get("retry-after")) : refusal("unavailable", 502);
    }
    return passOn(answer, control, timer);
  };
}

/** Whether a path is one of the proxy's: `/v1` and everything under it. */
export const isProxyPath = (path) => path === "/v1" || path.startsWith("/v1/");

/**
 * The worker of a built site (`_worker.js`): the proxy for /v1, and the static files of the site for any other path that reaches it. Made with the configuration of the build; with none (this file as it is in the
 * repository) every request under /v1 is the answer of a calculation that is not there.
 */
export function createWorker(config, fetchFn = globalThis.fetch) {
  const proxy = config === null ? null : createProxy(config, fetchFn);
  return {
    async fetch(request, env) {
      const path = new URL(request.url).pathname;
      if (!isProxyPath(path)) return env?.ASSETS ? env.ASSETS.fetch(request) : refusal("not-found");
      return proxy === null ? refusal("unavailable", 502) : proxy(request, env?.SERVICE_KEY);
    },
  };
}

// The build replaces the next line with `const CONFIG = {...};` (the origin of the service and the limits). Do not edit it.
const CONFIG = null; // @@PROXY_CONFIG@@

export default createWorker(CONFIG);
