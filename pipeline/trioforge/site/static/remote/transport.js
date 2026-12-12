// The way to the kit service: the address and the release the build wrote into the manifest, and the two kinds of call (an answer, and a stream of lines).
//
//   const service = createService({ fetch, location });
//   const answer = await service.post("/best-kit", body, { signal });                  // one JSON object
//   await service.stream("/upgrade", body, { signal, onLine: (part) => {...} });       // one JSON object a line, as the service makes them
//   const { release, rules } = await service.context({ signal });                     // the release and the rules version the PAGE was built for, and the address of the service
//
// **The release handshake.** Every request carries the release the page was built for as `expect_release`: the `data-release` of its main element, which a remote build writes, with the rules version it was made
// under (`data-rules-version`, beside `data-engine="remote"`). It is never the release the site's manifest lists when the first request goes out: a tab that was opened before a release and asks after it would then send the
// new release, which the new service accepts, and be answered from data its page was not built for. The builders of a body (service.js) keep the key where they put it, and this transport sets its value, in every request
// that leaves. Every answer says what it was made under (`versions`: the data release and the rules version, in a stream in its first part only), and an answer made under another release or other rules is not shown:
// it is the refusal of a service that has changed (the reload notice of the page). A release name is the catalog's date, so two releases can share it, which is why the rules version is compared as well.
//
// A refusal of the service is a ServiceError (service.js: its code, its words, and for a full service `retryAfter`), and a service that cannot be reached at all (no connection, an answer that is not
// the service's) is a ServiceError `unavailable` in plain words. A call that was ended by its signal ends with the AbortError of the browser, which the caller knows to be its own doing. No call
// carries a cookie, a referrer or a cached copy: what the page sends is for this one answer. Nothing is kept, here or in the browser.
//
// Every call of the service has its signal, the call's own (it carries the call's time limit as well, for the callers abort it when that is over), and so has the call for the list of files that comes first: a call that
// is ended while it waits for the context ends at once, and the request for the list is ended with the last call that waited for it, so that the next call asks again and does not wait for one that is stuck.
//
// What comes back that is not the service's own JSON is told by its status: a 429 (a rate limiter in front of the service) and a 503 are the state "busy, try again" with the `Retry-After` they carry, and any other
// status is the state "not available now", never a parse error. An answer has a size limit (MAX_ANSWER_BYTES, for a body and for a whole stream): a body past it is refused as a fault and is not read further.

import { LIMITS } from "../engine/protocol.js";
import { MANIFEST_PATH, fetchTextWithin, parseManifest } from "../engine/manifest.js";
import { NOT_AVAILABLE, ServiceError, errorOf } from "./service.js";

/** The longest line of a stream that is read (the part of Every slot with 22 places of 10 swaps is some 12 KB). */
const MAX_LINE = 1_000_000;
/** The most an answer may be, in bytes: one JSON answer, or all the lines of a stream (the largest answer of the service is a few kilobytes: this is a limit on a fault, as the manifest and the data files have theirs). */
export const MAX_ANSWER_BYTES = 1_048_576;
/** The most of the body of a refusal that is read to see whether it is the service's own (its refusals are a few hundred bytes). */
const MAX_REFUSAL_BYTES = 65_536;
/** How long the manifest may take to arrive. */
const MANIFEST_MS = 20_000;

const unavailable = (why) => new ServiceError("unavailable", NOT_AVAILABLE, { why });
const ended = () => new DOMException("The call was ended.", "AbortError");
/** The refusal of a service that has changed (a release that went out, or other rules): the reload notice of the page, whatever the service said or did not. */
const changed = () => {
  const { code, message, ...more } = errorOf(409, { code: "release-changed" });
  return new ServiceError(code, message, more);
};

/**
 * The address of the kit service in a manifest: a path of this site (`/v1`) or the origin of another site with an optional path (`https://service.example`, `http://127.0.0.1:8790/v1`), no trailing slash,
 * no query, and no segment of dots only (no way up out of the path). site/build.py (`check_service_address`) writes only these, and a test holds the two to the same addresses.
 */
const SEGMENT = String.raw`(?!\.+(?:/|$))[A-Za-z0-9._~-]+`;
const ADDRESS = new RegExp("^(?:(?:/" + SEGMENT + ")+|https?://[A-Za-z0-9.-]{1,100}(?::[0-9]{1,5})?(?:/" + SEGMENT + ")*)$");

/** The address of the service of a manifest (`{address}` and nothing else), or null for a manifest with none or one that a page may not ask. */
export function serviceAddress(service) {
  if (service === null || typeof service !== "object" || Array.isArray(service) || Object.keys(service).join() !== "address") return null;
  const { address } = service;
  return typeof address === "string" && address.length <= 100 && ADDRESS.test(address) ? address : null;
}

/** Whether an error is the abort of a signal (the caller's own doing) and not a failure of the connection. */
export const isAbort = (error) => error?.name === "AbortError" || error?.code === 20;

/** Whether a document is the service's own refusal, `{error: {code: "...", ...}}`: anything else that comes with a status is a proxy's, a platform's or a rate limiter's. */
const isOwn = (error) => error !== null && typeof error === "object" && !Array.isArray(error) && typeof error.code === "string";

/**
 * The text of the body of a response, read as far as `limit` bytes and no further (the rest of the body is cancelled, not buffered), refused as a fault when it is longer or says it is. A read that is cut by
 * the caller's own abort is that abort.
 */
async function readBody(response, limit) {
  const declared = Number(response.headers?.get?.("content-length"));
  if (Number.isFinite(declared) && declared > limit) {
    response.body?.cancel?.().catch(() => {});
    throw unavailable("the answer is too long");
  }
  const reader = response.body?.getReader?.();
  if (reader === undefined) {
    const text = await response.text();
    if (new TextEncoder().encode(text).length > limit) throw unavailable("the answer is too long");
    return text;
  }
  const pieces = [];
  let size = 0;
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > limit) {
        reader.cancel().catch(() => {});
        throw unavailable("the answer is too long");
      }
      pieces.push(value);
    }
  } catch (error) {
    if (error instanceof ServiceError || isAbort(error)) throw error;
    throw unavailable("the connection was lost");
  }
  const bytes = new Uint8Array(size);
  let at = 0;
  for (const piece of pieces) {
    bytes.set(piece, at);
    at += piece.byteLength;
  }
  return new TextDecoder().decode(bytes);
}

/**
 * @param {object} [options]
 *   fetch        the page's fetch (default: the window's)
 *   location     the page's location, which a service address that is a path is made absolute against
 */
export function createService(options = {}) {
  const win = options.window ?? globalThis;
  const fetchFn = options.fetch ?? ((...args) => win.fetch(...args));
  const base = () => options.location ?? win.location.href;
  let loading = null; // the read of the list of files that is under way or done: {promise, controller, waiters, done}

  /**
   * The release and the rules version the page was built for (`data-release` and `data-rules-version` of its main element), or null for a page that does not say which release it was built for: it asks nothing of the
   * service. A page of a remote build from before the rules version was stamped says its release and no rules version (`rules` is null): it asks nothing either, and is told to reload, which brings a page that has both.
   */
  function pageOf() {
    const dataset = win.document?.getElementById?.("main")?.dataset;
    const release = dataset?.release;
    const rules = dataset?.rulesVersion;
    if (typeof release !== "string" || release === "") return null;
    return Object.freeze({ release, rules: typeof rules === "string" && rules !== "" ? rules : null });
  }

  /** The read of the list of files, which `waiters` calls wait for. Its own controller ends it when the last of them has gone. */
  function load() {
    const controller = new AbortController();
    const entry = { controller, waiters: 0, done: false, promise: null };
    entry.promise = (async () => {
      const answer = await fetchTextWithin(fetchFn, new URL(MANIFEST_PATH, base()).href, { credentials: "same-origin", cache: "no-cache", signal: controller.signal }, MANIFEST_MS, LIMITS.maxManifestBytes);
      if (answer.state !== "ok" || typeof answer.text !== "string") throw unavailable(`the list of files answered ${answer.state}`);
      let listed;
      try {
        listed = parseManifest(JSON.parse(answer.text));
      } catch {
        throw unavailable("the list of files is not what was expected");
      }
      const address = serviceAddress(listed.service);
      if (address === null) throw unavailable("this site was not built to ask a server");
      return Object.freeze({ address, top: listed.topTier }); // (the highest tier of an item in this release's world: the manifest's `top_tier`, 10 when it says none)
    })();
    entry.promise.then(
      () => {
        entry.done = true;
      },
      () => {
        entry.done = true;
        if (loading === entry) loading = null; // (the next call reads it again)
      },
    );
    return entry;
  }

  /**
   * The address of the service and the top tier of the world (`top`, a whole number from 10 to 11), from the manifest of the site (read once; a manifest that cannot be read is a service that is not there, and is read again by the next call), and the release and the rules version of the
   * page (`pageOf`: the page's own, never the manifest's). A page that does not say which release it was built for asks nothing and is told that the calculation is not available; a page that says its release and no rules
   * version (one made before the version was stamped) asks nothing either and is told to reload, which brings a page that has both. `signal` is the signal of the call that asks (which carries its time
   * limit): when it ends while the list is awaited, the call ends with an AbortError at once, and the read of the list is ended with the last call that waited for it.
   */
  function context({ signal } = {}) {
    if (signal?.aborted) return Promise.reject(ended());
    const page = pageOf();
    if (page === null) return Promise.reject(unavailable("this page does not say which release it was built for"));
    if (page.rules === null) return Promise.reject(changed()); // (a page that was made before the rules version was stamped: only a reload can bring one that can ask)
    loading ??= load();
    const entry = loading;
    entry.waiters += 1;
    return new Promise((resolve, reject) => {
      let over = false;
      const leave = () => {
        if (over) return false;
        over = true;
        signal?.removeEventListener("abort", onAbort);
        entry.waiters -= 1;
        return true;
      };
      const onAbort = () => {
        if (!leave()) return;
        if (entry.waiters === 0 && !entry.done) {
          entry.controller.abort(); // (nobody waits for the list any more: it is not waited for by the next call either)
          if (loading === entry) loading = null;
        }
        reject(ended());
      };
      signal?.addEventListener("abort", onAbort, { once: true });
      entry.promise.then(
        (value) => leave() && resolve(Object.freeze({ ...value, ...page })),
        (error) => leave() && reject(error),
      );
    });
  }

  /** The address of a call: the service's address and the path of the call, a path made absolute against the page. */
  const addressOf = (address, path) => new URL(`${address}${path}`, base()).href;

  /**
   * The response of a call, or the refusal it is. A refusal that is the service's own JSON is told by its code and in its own words. What is not (the body of a proxy, a platform or a rate limiter, or none) is told
   * by its status: a 429 or a 503 is "busy, try again" with the seconds `Retry-After` carries, and any other is "not available now", never a parse error and never a word of what the other end sent.
   */
  async function respond(response) {
    if (response.ok) return response;
    let error = null;
    try {
      error = JSON.parse(await readBody(response, MAX_REFUSAL_BYTES))?.error ?? null;
    } catch (failure) {
      if (isAbort(failure)) throw failure;
      error = null; // (the answer of a proxy that is not the service's: the status says what it is)
    }
    const retry = Number(response.headers?.get?.("retry-after"));
    const seconds = Number.isInteger(retry) && retry > 0 ? retry : undefined;
    const own = isOwn(error);
    if (!own && response.status !== 429 && response.status !== 503) throw new ServiceError("unavailable", NOT_AVAILABLE, { status: response.status });
    const told = own ? (error.retry_after === undefined && seconds !== undefined ? { ...error, retry_after: seconds } : error) : seconds === undefined ? null : { retry_after: seconds };
    const { code, message, ...more } = errorOf(response.status, told);
    throw new ServiceError(code, message, { ...more, status: response.status });
  }

  /** An answer that says what it was made under, and is made under the page's release and rules; the refusal of a service that has changed when it is not, and of a document that is not the service's when it says nothing (an empty text says nothing). */
  function checkMade(versions, page) {
    const made = versions !== null && typeof versions === "object" && !Array.isArray(versions) ? versions : {};
    const says = (text) => typeof text === "string" && text !== "";
    if (!says(made.data_release) || !says(made.rules_version)) throw unavailable("the answer does not say what it was made under");
    if (made.data_release !== page.release || made.rules_version !== page.rules) throw changed();
  }

  async function send(path, body, signal) {
    const page = await context({ signal });
    let response;
    try {
      response = await fetchFn(addressOf(page.address, path), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...body, expect_release: page.release }), // (the key stays where the builder put it; a body that has none gets it last)
        credentials: "omit",
        cache: "no-store",
        referrerPolicy: "no-referrer",
        signal,
      });
    } catch (error) {
      if (isAbort(error)) throw error;
      throw unavailable("no connection");
    }
    return { response: await respond(response), page };
  }

  /** One JSON object, made under the release and the rules of the page. */
  async function post(path, body, { signal } = {}) {
    const { response, page } = await send(path, body, signal);
    const text = await readBody(response, MAX_ANSWER_BYTES);
    let document;
    try {
      document = JSON.parse(text);
      if (document === null || typeof document !== "object" || Array.isArray(document)) throw new Error("not an object");
    } catch {
      throw unavailable("the answer is not what the service says");
    }
    checkMade(document.versions, page);
    return document;
  }

  /**
   * A stream of lines, each a JSON object: `onLine` is called with each as it comes. Resolves when the stream ends. The service says what a stream was made under in its first part, and the page does not rely on
   * which part that is: until a part has passed the check, every part that is not the end (`done`) must say what it was made under and is looked at before it is given on (a step, a set, a slots, a part of a type the
   * page does not know: all the same, and a missing `versions` is "not available"), and after that a part that carries `versions` is looked at as well. An answer made under another release or other rules ends the
   * stream there. A `done` that comes before any checked part (a worker that died before it made anything has no answer to say anything of) is given on when the stream ends, if nothing came after it; a part that
   * comes after a `done` is not the service's and is refused.
   */
  async function stream(path, body, { signal, onLine } = {}) {
    const { response, page } = await send(path, body, signal);
    const reader = response.body?.getReader?.();
    if (reader === undefined) throw unavailable("the answer cannot be read in pieces");
    const decoder = new TextDecoder();
    let pending = "";
    let size = 0;
    let checked = false; // (a part has passed the check)
    let ended = false; // (a `done` has come)
    let held = null; // (a `done` that came before any checked part: it is given on when the stream ends)
    const line = (text) => {
      if (text.trim() === "") return;
      let part;
      try {
        part = JSON.parse(text);
      } catch {
        throw unavailable("a line of the answer is not what the service says");
      }
      if (part === null || typeof part !== "object" || Array.isArray(part)) throw unavailable("a line of the answer is not what the service says");
      if (ended) throw unavailable("a part of the answer came after its end");
      const says = Object.hasOwn(part, "versions");
      if (part.type === "done") {
        ended = true;
        if (says) checkMade(part.versions, page);
        if (checked) onLine?.(part);
        else held = part;
        return;
      }
      if (!checked || says) checkMade(part.versions, page);
      checked = true;
      onLine?.(part);
    };
    const next = async () => {
      try {
        return await reader.read();
      } catch (error) {
        if (isAbort(error)) throw error;
        throw unavailable("the connection was lost");
      }
    };
    try {
      for (;;) {
        const { done, value } = await next();
        if (done) break;
        size += value.byteLength;
        if (size > MAX_ANSWER_BYTES) throw unavailable("the answer is too long");
        pending += decoder.decode(value, { stream: true });
        for (let at = pending.indexOf("\n"); at >= 0; at = pending.indexOf("\n")) {
          line(pending.slice(0, at));
          pending = pending.slice(at + 1);
        }
        if (pending.length > MAX_LINE) throw unavailable("a line of the answer is too long");
      }
      pending += decoder.decode();
      line(pending);
      if (held !== null) onLine?.(held);
    } catch (error) {
      reader.cancel().catch(() => {}); // (whatever ended it, the rest of the stream is not wanted: the service ends the job of a response that is cancelled)
      throw error;
    }
  }

  return { context, post, stream };
}
