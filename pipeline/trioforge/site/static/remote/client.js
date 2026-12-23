// The page's side of the kit service: the same client as engine/client.js, with the same functions, the same events and the same results, answered by the Python service over HTTP instead of
// by the optimizer in a Web Worker. A remote build (site/build.py `--engine remote`) lists this file in the manifest where the optimizer's client would be, and the page loads it the same way.
//
//   const engine = getEngineClient();      // the page's one client (createEngineClient makes another, for tests)
//   const answer = await engine.runScenario({ v: 1, kind: "scenario", mode: "best-kit", ... }, { onStep, onProgress, onSent, signal, replaceWaiting });   // any of the five modes
//   engine.stop();      // end every farm path not finished: after the step in hand (Equip now at the least), each still resolves, "stopped"
//   engine.cancel();    // end every request at once and fail it
//   engine.askConsent() / engine.consentState()
//
// What it takes care of:
//   * the request is checked (protocol.js) before anything else happens, exactly as the optimizer's client checks it, and turned into the body the service reads (service.js);
//   * the question: at the first use in a session the visitor is asked, once, whether the calculation may go to the server: "To work this out, the items and counts you enter are sent to TrioForge's
//     server. They are not stored." Declining keeps the precomputed answers (the request fails with `declined` until the visitor asks again, so a slider moved ten times does not ask ten times). Nothing
//     is downloaded: there is no optimizer to load, so the question has no figure and no loading panel. The yes is the one flag of the session that the evaluator of the page (kitvalue.js) shares
//     (consent.js): a yes given at the consent line of a shared kit, the rates or the motes is a yes here, and the other way round;
//   * requests run one at a time, in the order they were made, as the optimizer's do (the page is built for it: it sends the next when the one before is over); `replaceWaiting` and `signal` do what they do there;
//   * every reply is put through the checks of the worker's replies (protocol.js: validateFromWorker, with the same expectation of what is in flight, a farm path as a whole too), and a reply that is not right
//     fails the request as `protocol`;
//   * the watchdog ends a request the service does not answer by the longest path of a job in the service and 5 seconds more to carry the answer (jobLimitMs of service.js: the wait for a worker, 20 seconds, then
//     `busy`; the budget, at most 60; and the 5 seconds a worker has past it; 20 + 60 + 5 = 85, and with the way back 20 + 60 + 5 + 5 = 90), as `watchdog`: a full pool is read as `busy`, never as a time-out;
//   * a farm path is a stream, and stop() ends it by closing the connection (the service ends the job of a connection that closes): the path resolves `stopped` with the steps that had come, after Equip now at the least.
//
// Errors are EngineError objects with a `code`, the same ones the page knows: bad-request (the service refused the request: its own words), unsupported, unavailable (the service cannot be reached: "The calculation
// is not available now."), declined, cancelled, busy (the service is full: `retryAfter`), watchdog, protocol, engine-load (the release the page was built for is not the service's: the notice that the
// page has to be reloaded, and `stats().updated`), internal.

import {
  BEST_KIT,
  BEST_SETS,
  EQUIP_NOW,
  FARM_PATH,
  PROTOCOL_VERSION,
  ProtocolError,
  createPathWatch,
  validateFromWorker,
  validateRequest,
} from "../engine/protocol.js";
import { TIER_CEILING } from "../engine/plain.js";
import { NOT_AVAILABLE, PATHS, PRIVACY, RUN_LABEL, ServiceError, UPDATED_TEXT, bestKitBody, bestKitMessage, heldOf, jobLimitMs, noPiercerWords, pathResult, setMessage, slotsMessage, stepMessage, totalsOf, upgradeBody } from "./service.js";
import { consentWasGiven, rememberConsent, sessionStorageOf } from "./consent.js";
import { createService, isAbort } from "./transport.js";

/** Requests waiting behind the one that runs (the optimizer's client has the same limit). */
const MAX_WAITING = 64;

export class EngineError extends Error {
  constructor(code, message) {
    super(message);
    this.name = "EngineError";
    this.code = code;
  }
}

/** A message without the fields that belong to the protocol (version, type, id): what is left is for the caller. */
function withoutEnvelope(message) {
  const rest = { ...message };
  delete rest.v;
  delete rest.type;
  delete rest.id;
  return rest;
}

function toEngineError(error) {
  if (error instanceof EngineError) return error;
  if (error instanceof ProtocolError) return new EngineError(error.code, error.detail);
  if (error instanceof ServiceError) {
    const made = new EngineError(error.code, error.message);
    if (error.retryAfter !== undefined) made.retryAfter = error.retryAfter;
    return made;
  }
  return new EngineError("internal", "Something went wrong in the calculation.");
}

/** The words of the question as the page says them in its lines (a decline, the question that waits): about sending to a server, and nothing is loaded. */
const WORDS = Object.freeze({
  waiting: "The server is waiting for your answer to the question below.",
  notRun: "The calculation was not started",
  run: RUN_LABEL,
});

// (the session's memory of a yes is consent.js: the evaluator of the page, a script of its own, reads and writes the same flag)

// ---- the question on the page --------------------------------------------------------------------------------------------------------------

/**
 * The question as the page shows it: the panel of the optimizer's question (the same classes, so the same look), with the words of a server, and the notice that the page has to be reloaded after a
 * release. Keyboard focus goes to the question itself and never to a button, so that a key pressed for something else cannot say yes to it. Escape says no.
 */
function createPanel({ document: doc, mount, onReload }) {
  let panel = null;
  let kind = null;
  let previousFocus = null;

  const element = (tag, className, text) => {
    const node = doc.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const open = () => {
    panel = element("div", "engine-consent");
    panel.setAttribute("role", "group");
    panel.setAttribute("tabindex", "-1");
    (mount ?? doc.getElementById("main") ?? doc.body).append(panel);
  };

  function close(final = false) {
    if (panel === null) return;
    if (kind === "updated" && final !== true) return;
    const active = doc.activeElement;
    const focusWasHere = !active || active === doc.body || panel.contains(active);
    panel.remove();
    panel = kind = null;
    if (focusWasHere && previousFocus && previousFocus !== doc.body && doc.contains(previousFocus) && typeof previousFocus.focus === "function") previousFocus.focus();
    previousFocus = null;
  }

  function ask() {
    return new Promise((resolve) => {
      close(true);
      previousFocus = doc.activeElement;
      open();
      kind = "question";
      panel.setAttribute("aria-labelledby", "engine-consent-title");
      panel.setAttribute("aria-describedby", "engine-consent-text");
      const title = element("h3", "", "Work this out on the server?");
      title.id = "engine-consent-title";
      const text = element("p", "", `Working out an answer for your own gear needs TrioForge's server. ${PRIVACY}`);
      text.id = "engine-consent-text";
      const accept = element("button", "", "Work it out on the server");
      const decline = element("button", "", "Not now");
      for (const button of [accept, decline]) button.setAttribute("type", "button");
      accept.setAttribute("data-action", "accept");
      decline.setAttribute("data-action", "decline");
      const actions = element("div", "engine-consent-actions");
      actions.append(accept, decline);
      panel.append(title, text, actions);
      let answered = false;
      const onKey = (event) => {
        if (event.key === "Escape") answer(false);
      };
      const answer = (yes) => {
        if (answered) return;
        answered = true;
        panel.removeEventListener("keydown", onKey);
        close();
        resolve(yes);
      };
      accept.addEventListener("click", () => answer(true));
      decline.addEventListener("click", () => answer(false));
      panel.addEventListener("keydown", onKey);
      panel.focus();
    });
  }

  /** The notice that a release came and the page has to be reloaded, with a button that reloads it. */
  function updated() {
    if (kind === "updated") return;
    close(true);
    previousFocus = null;
    open();
    kind = "updated";
    panel.setAttribute("aria-label", "Data update");
    const status = element("p", "", UPDATED_TEXT);
    status.setAttribute("role", "status");
    const reload = element("button", "", "Reload");
    reload.setAttribute("type", "button");
    reload.setAttribute("data-action", "reload");
    reload.addEventListener("click", () => onReload?.());
    const actions = element("div", "engine-consent-actions");
    actions.append(reload);
    panel.append(status, actions);
  }

  return { ask, updated, close };
}

// ---- the client ----------------------------------------------------------------------------------------------------------------------------

/**
 * @param {object} [options] all optional; the page's own objects are the defaults.
 *   window, document, fetch        the page's (they can be replaced in tests)
 *   service                        the way to the service (transport.js: createService); the default asks `fetch`
 *   storage                        where a yes is remembered for the session; the default is sessionStorage
 *   consent                        {ask(info) -> Promise<boolean>, updated?(), close?(final)}; the default is the panel above
 *   mount                          the element the default panel goes in
 *   reload                         what the Reload button of the notice does; the default reloads the page
 */
export function createEngineClient(options = {}) {
  const win = options.window ?? globalThis;
  const doc = options.document ?? win.document;
  const storage = options.storage !== undefined ? options.storage : sessionStorageOf(win);
  const reloadPage = options.reload ?? (() => win.location.reload());
  const service = options.service ?? createService({ window: win, fetch: options.fetch });
  const ui = options.consent ?? createPanel({ document: doc, mount: options.mount, onReload: () => reloadPage() });
  // looked up when used, so that a test's fake timers apply
  const setTimer = (fn, ms) => globalThis.setTimeout(fn, ms);
  const clearTimer = (id) => globalThis.clearTimeout(id);
  const now = () => globalThis.performance?.now?.() ?? Date.now();

  let consent = consentWasGiven(storage) ? "granted" : "unknown";
  let consentPending = null;
  let queue = [];
  let current = null;
  let pumping = false;
  let nextId = 1;
  let updated = false; // did a release come? Then nothing is asked of the service until the page is reloaded.
  let worldTop = null; // the highest tier of the world of the page's release, which the list of files says (the manifest's `top_tier`, 10 when it says none): known from the first call that read it
  const stats = { solves: 0 };

  const closeUi = (final = false) => {
    try {
      ui.close?.(final);
    } catch {
      // a question that cannot be closed is not a reason to stop
    }
  };
  const showUpdated = () => {
    try {
      ui.updated?.();
    } catch {
      // the notice is not part of the protocol
    }
  };

  /** A release came: every request fails at once from now on, and the notice shows. */
  function markUpdated() {
    updated = true;
    showUpdated();
  }

  // ---- consent ----

  function askOnce() {
    consentPending ??= (async () => {
      let answer = false;
      try {
        answer = (await ui.ask({})) === true;
      } catch {
        answer = false;
      }
      consent = answer ? "granted" : "declined";
      if (answer) rememberConsent(storage);
      return answer;
    })().finally(() => {
      consentPending = null;
    });
    return consentPending;
  }

  /** Has the visitor agreed, here or in the other script of the page (the consent line of a shared kit, the rates, the motes: kitvalue.js)? A yes in the session's storage is a yes whatever this client was told before. */
  function agreed() {
    if (consent === "granted") return true;
    if (!consentWasGiven(storage)) return false;
    consent = "granted";
    return true;
  }

  async function requireConsent() {
    if (agreed()) return;
    if (consent === "declined" || !(await askOnce())) throw new EngineError("declined", "The calculation was not started: the visitor chose to keep the precomputed answers.");
  }

  // ---- one request ----

  /**
   * The request is held to the highest tier of the world of the page's release, which the list of files gives (`service.context`) and a request that was made before it was read could not be held to: it was
   * held to the ceiling, the highest tier of any world (tiers.js TIER_CEILING), and is held to the world's own top now, before anything is sent. The replies are held to it as well (`expectationOf`).
   */
  function holdToTop(job, top) {
    worldTop = top;
    job.top = top;
    if (top < TIER_CEILING) validateRequest(job.request, undefined, top);
  }

  /** What the replies of this request are held to (protocol.js: validateFromWorker). */
  const expectationOf = (job) => ({
    id: job.id,
    kind: job.request.kind,
    mode: job.request.mode,
    owned: job.request.owned,
    steps: job.request.steps,
    k: job.request.k,
    limit: job.request.limit,
    tierMode: job.request.tierMode,
    fixed: job.fixed,
    kit: job.request.kit,
    tier: job.request.tier,
    path: job.pathWatch,
    top: job.top,
  });

  const checked = (job, message) => validateFromWorker(message, expectationOf(job));

  /** A report of progress as the page reads it: the stage the request is at (and the step of a farm path). */
  function progress(job, stage, step) {
    if (job.onProgress === undefined) return;
    try {
      job.onProgress(withoutEnvelope(checked(job, { v: PROTOCOL_VERSION, type: "progress", id: job.id, phase: "solving", stage, ...(step === undefined ? {} : { step }) })));
    } catch (error) {
      if (error instanceof ProtocolError) throw error;
      // a bug in the page's callback must not break the request
    }
  }

  async function bestKit(job) {
    const { release, top } = await service.context({ signal: job.controller.signal }); // (the request's own signal, which the watchdog and a cancel end: the wait for the list of files ends with them)
    stillWanted(job); // (a request that was cancelled or replaced while it waited has no events)
    holdToTop(job, top);
    job.watch(); // (the longest path is counted from here, where the request goes out: the list of files had its own limit)
    job.sent();
    progress(job, BEST_KIT);
    const answer = await service.post(PATHS.bestKit, bestKitBody(job.request, release), { signal: job.controller.signal });
    const result = withoutEnvelope(checked(job, bestKitMessage(answer, job.id)));
    const totals = job.onTotals === undefined ? null : totalsOf(answer);
    if (totals !== null) {
      try {
        job.onTotals(totals); // (the totals of the kit, for the page that asked for them: no part of the result, which has the fields of the optimizer's and none more)
      } catch {
        // a bug in the page's callback must not break the request
      }
    }
    return result;
  }

  /** An upgrade request: the stream of the service, its parts checked and handed over as they come, and the result of the mode at the end. */
  async function upgrade(job) {
    const { request } = job;
    const { release, top } = await service.context({ signal: job.controller.signal });
    stillWanted(job);
    holdToTop(job, top);
    job.watch(); // (as in bestKit: from the moment the request goes out)
    const began = now();
    const state = { haste: 0, steps: 0, part: null, done: null, equip: null, held: {} };
    let stoppedByClient = false;
    const finishEarly = () => {
      stoppedByClient = true;
      job.controller.abort();
    };
    job.endPath = () => {
      if (request.mode === FARM_PATH && state.equip !== null) finishEarly(); // (Equip now has come: the path ends here)
    };
    job.sent();
    progress(job, request.mode === FARM_PATH || request.mode === EQUIP_NOW ? "equip-now" : request.mode);
    try {
      await service.stream(PATHS.upgrade, upgradeBody(request, release), {
        signal: job.controller.signal,
        onLine: (part) => {
          if (stoppedByClient) return;
          if (part.type === "step") {
            if (request.mode === EQUIP_NOW) {
              if (part.index !== 0) return;
              // Equip now is the first part of every stream: it is the answer, and the path after it is not wanted
              const { type: _type, index: _index, ...equip } = stepMessage(part, job.id);
              state.part = checked(job, { ...equip, type: "result", kind: "scenario", mode: EQUIP_NOW, elapsedMs: Math.round(now() - began) });
              state.held = heldOf(part); // (the owned items the service left out: no part of the checked message, the page says it beside the result)
              finishEarly();
              return;
            }
            if (request.mode !== FARM_PATH) {
              if (part.index === 0) state.held = heldOf(part); // (the step 0 of another mode: its own part comes after it, and the owned items that the service left out are named on the first part of every stream)
              return;
            }
            const message = checked(job, stepMessage(part, job.id));
            if (part.index === 0) {
              state.haste = message.hasteAssumed;
              state.equip = message;
            } else {
              state.steps = part.index;
            }
            try {
              job.onStep?.(part.index === 0 ? { ...withoutEnvelope(message), ...heldOf(part) } : withoutEnvelope(message)); // (Equip now carries the owned items the service left out, when it left some)
            } catch {
              // a bug in the page's callback must not break the request
            }
            if (job.stopRequested) finishEarly();
            else if (part.index < request.steps) progress(job, "step", part.index + 1);
          } else if (part.type === "set" || part.type === "slots") {
            state.part = part;
          } else if (part.type === "done") {
            state.done = part;
          }
        },
      });
    } catch (error) {
      if (!(stoppedByClient && isAbort(error))) throw error;
    }
    return resultOf(job, state, stoppedByClient, now() - began);
  }

  /** What the stream came to, as the result of the mode. */
  function resultOf(job, state, stoppedByClient, took) {
    const { request } = job;
    if (request.mode === EQUIP_NOW) {
      if (state.part === null) throw new EngineError("internal", "The server could not work this out.");
      return { ...withoutEnvelope(state.part), ...state.held };
    }
    if (request.mode === FARM_PATH) {
      if (stoppedByClient) return { kind: "scenario", mode: FARM_PATH, stopped: "stopped", steps: state.steps, hasteAssumed: state.haste, elapsedMs: Math.round(took) };
      if (state.done === null) throw new ServiceError("unavailable", NOT_AVAILABLE);
      if (state.done.stopped === "error") throw new EngineError("internal", "The server could not work this out.");
      return withoutEnvelope(checked(job, pathResult(state.done, state.haste, job.id)));
    }
    if (state.done !== null && state.done.stopped === "error") throw new EngineError("internal", "The server could not work this out.");
    if (state.part === null) throw new EngineError("solver", "The calculation ran out of time before it found an answer.");
    const elapsed = state.done === null ? Math.round(took) : state.done.elapsed_ms;
    return { ...withoutEnvelope(checked(job, request.mode === BEST_SETS ? setMessage(state.part, job.id, elapsed) : slotsMessage(state.part, job.id, elapsed))), ...state.held }; // (the owned items that the service left out come with the result, as they do with Equip now)
  }

  async function dispatch(job) {
    job.controller = new AbortController();
    job.watch = () => {
      clearTimer(job.timer);
      job.timer = setTimer(() => {
        job.timedOut = true;
        job.controller.abort();
      }, jobLimitMs(job.request.budgetMs));
    };
    job.watch();
    stats.solves += 1;
    try {
      return job.request.mode === BEST_KIT ? await bestKit(job) : await upgrade(job);
    } catch (error) {
      if (job.timedOut) throw new EngineError("watchdog", "The server did not answer in time, and the request was stopped.");
      if (job.settled) throw new EngineError("cancelled", "The request was cancelled."); // (the caller has been told already)
      if (isAbort(error)) throw new EngineError("cancelled", "The request was cancelled.");
      if (error instanceof ServiceError && error.updated === true) {
        markUpdated();
        throw new EngineError("engine-load", UPDATED_TEXT);
      }
      // a requirement for a piercing weapon that none can meet: the browser build's words for the same case, which the page knows and adds to
      if (error instanceof ServiceError && error.serviceCode === "no-piercer") throw new EngineError("bad-request", noPiercerWords(job.request.scenario?.backstab));
      throw toEngineError(error);
    } finally {
      clearTimer(job.timer);
    }
  }

  // ---- requests, one at a time ----

  function makeJob(request, { onProgress, onStep, onSent, onTotals, fixed }, resolve, reject) {
    const job = {
      id: nextId,
      request,
      fixed, // (the keys of the items that cannot be upgraded, which the replies are held to: protocol.js `tierFits`)
      onProgress,
      onStep,
      onSent,
      onTotals,
      release() {}, // (replaced when a signal is listened to: it stops listening when the request is over)
      pathWatch: request.mode === FARM_PATH ? createPathWatch(request) : undefined,
      stopRequested: false,
      endPath: null,
      settled: false,
      sentOnce: false,
      controller: null,
      timer: null,
      timedOut: false,
      watch() {},
      sent() {
        if (job.sentOnce) return;
        job.sentOnce = true;
        try {
          job.onSent?.();
        } catch {
          // a bug in the page's callback must not break the request
        }
      },
      succeed(value) {
        if (job.settled) return;
        job.settled = true;
        clearTimer(job.timer);
        job.release();
        resolve(value);
      },
      fail(error) {
        if (job.settled) return;
        job.settled = true;
        clearTimer(job.timer);
        job.release();
        reject(error);
        job.controller?.abort(); // (a request that is given up is not waited for: the connection closes and the service frees its place)
      },
    };
    nextId += 1;
    return job;
  }

  const stillWanted = (job) => {
    if (job.settled) throw new EngineError("cancelled", "The request was cancelled.");
  };

  async function run(job) {
    if (updated) {
      showUpdated();
      throw new EngineError("engine-load", UPDATED_TEXT);
    }
    await requireConsent();
    stillWanted(job);
    return dispatch(job);
  }

  async function pump() {
    if (pumping) return;
    pumping = true;
    try {
      while (queue.length > 0) {
        const job = queue.shift();
        if (job.settled) continue;
        current = job;
        try {
          job.succeed(await run(job));
        } catch (error) {
          job.fail(toEngineError(error));
        } finally {
          clearTimer(job.timer);
          current = null;
        }
        if (consentPending === null) closeUi();
      }
    } finally {
      pumping = false;
    }
  }

  // ---- the interface ----

  const isBestKit = (request) => request.kind === "scenario" && request.mode === BEST_KIT;

  function submit(request, callbacks, { scenario, replaceWaiting = false }) {
    return new Promise((resolve, reject) => {
      let clean;
      try {
        clean = validateRequest(request, undefined, worldTop ?? TIER_CEILING); // (the ceiling until the list of files has said the world's top)
        if (clean.kind !== "scenario") throw new EngineError(scenario ? "bad-request" : "unsupported", scenario ? "runScenario takes a scenario request." : "The server answers scenario requests only.");
        if (clean.mode === BEST_KIT && clean.options !== undefined) throw new EngineError("unsupported", "The server does not take a weapon tier rate.");
      } catch (error) {
        reject(toEngineError(error));
        return;
      }
      const { signal } = callbacks;
      if (signal?.aborted) {
        reject(new EngineError("cancelled", "The request was withdrawn."));
        return;
      }
      const replacing = replaceWaiting && isBestKit(clean);
      const kept = replacing ? queue.filter((job) => !isBestKit(job.request)) : queue;
      if (kept.length >= MAX_WAITING) {
        reject(new EngineError("busy", "Too many requests are waiting."));
        return;
      }
      if (replacing) {
        const replaced = queue.filter((job) => isBestKit(job.request));
        if (current !== null && !current.settled && isBestKit(current.request) && !current.sentOnce) replaced.push(current);
        queue = kept;
        for (const job of replaced) job.fail(new EngineError("cancelled", "The request was replaced by a newer one."));
      }
      const job = makeJob(clean, callbacks, resolve, reject);
      if (signal) {
        const onAbort = () => withdraw(job);
        signal.addEventListener("abort", onAbort, { once: true });
        job.release = () => signal.removeEventListener("abort", onAbort);
      }
      queue.push(job);
      pump().catch(() => {});
    });
  }

  /** Run a request and resolve to its result. */
  function solve(request, { onProgress } = {}) {
    return submit(request, { onProgress }, { scenario: false });
  }

  /**
   * Run a scenario request of any mode and resolve to its final result; `onStep` gets the message of each step of a farm path as it comes (index 0 is Equip now, then 1 to 8), `onProgress` the stage the
   * request is at. With `replaceWaiting` a best-kit request takes the place of the best-kit requests that have not been sent, and with `signal` a request can be taken back, alone; `onSent` says when
   * the request was sent. `onTotals` (this client's own: the optimizer's has none) is given the totals of a best kit as the service says them, just before the result is resolved.
   */
  function runScenario(request, { onStep, onProgress, onSent, onTotals, signal, replaceWaiting, fixed } = {}) {
    return submit(request, { onProgress, onStep, onSent, onTotals, signal, fixed }, { scenario: true, replaceWaiting: replaceWaiting === true });
  }

  /**
   * Ask every farm path that is not finished to end: the one in flight ends when the step in hand has come (Equip now at the least), and each one that waits its turn ends after its Equip now. The
   * request then resolves with `stopped: "stopped"`. It does nothing when there is no farm path to stop, and it is not a way to end any other request: that is cancel().
   */
  function stop() {
    for (const job of current === null ? queue : [current, ...queue]) {
      if (job.settled || job.request.mode !== FARM_PATH) continue;
      job.stopRequested = true;
      job.endPath?.();
    }
  }

  /** Take one request back (its signal fired): a request that waits leaves the queue, the one that runs is rejected and its connection closed. No other request is touched. */
  function withdraw(job) {
    if (job.settled) return;
    queue = queue.filter((other) => other !== job);
    job.fail(new EngineError("cancelled", "The request was withdrawn."));
  }

  /** Every request that is not over is cancelled. */
  function cancel() {
    const jobs = current === null ? queue : [current, ...queue];
    queue = [];
    for (const job of jobs) job.fail(new EngineError("cancelled", "The request was cancelled."));
  }

  async function askConsent() {
    if (updated) {
      showUpdated();
      return false;
    }
    if (agreed()) return true;
    const answer = await askOnce();
    if (current === null && queue.length === 0) closeUi();
    return answer;
  }

  return {
    /** What the page says where the optimizer's client has words of its own for its question (the page's are for the optimizer: ui/weights.js, ui/upgrade-answer.js). */
    words: WORDS,
    solve,
    runScenario,
    stop,
    cancel,
    askConsent,
    consentState: () => consent,
    stats: () => ({ spawns: 0, solves: stats.solves, moduleKept: false, updated }),
    dispose() {
      cancel();
      closeUi(true);
    },
  };
}

let shared = null;

/** The page's one client. `options` count only for the call that makes it. */
export function getEngineClient(options) {
  shared ??= createEngineClient(options);
  return shared;
}

/** Stop the shared client so that the next call of getEngineClient makes a new one. For tests. */
export function forgetEngineClient() {
  shared?.dispose();
  shared = null;
}
