// The evaluator of a kit, answered by the kit service: the same functions as engine/kitvalue.js (the script a remote build lists in the manifest where the optimizer's evaluator would be, and which the
// page loads, checks by its SHA-256 and runs the same way), each returning a promise of the answer the browser's own code gives.
//
//   valueOfKit({bundle, records, race, role, buffs, evidence, deity, places, madeFor, reincarnations, reincarnations_55})    a kit as a shared link carries it: the value with its best buffs, what is left out and why
//   bestBuffsOfKit({bundle, records, race, role, buffs, evidence, deity, weights, setup, places})         the buffs the kit has when they are chosen best
//   ratesOfKit({...same})                                                                                 what one more point of each stat is worth on the kit
//   moteWalkOf({...same, chosen, motes})                                                                  the order in which to spend motes, as a walk: `step()` gives each line, then null
//   loadKitBundle({trio, level})                                                                          nothing to load: the service has the data (what it gives is the trio and the level, which the others read)
//
// Nothing leaves the page before the visitor has agreed: a call made without the yes (consent.js: the one flag of the session that the client's question and the consent line of the page share) is refused as
// `declined` and sends nothing, not even a request for the list of files. The page puts the question where the answer would go (`consent`: `granted()`, `grant()` and the `words` of the line and its button,
// for a shared kit and for the visitor's own gear and settings), and asks again for the answer once the visitor has pressed the button; the browser's evaluator has no `consent`, and its pages ask nothing.
//
// Every call has a time limit (KIT_LIMIT_MS: the longest a kit takes in the service, 5 + 20 + 5 seconds, and five more) and takes a signal in a second argument, `fn(view, { signal })`, with which the page ends a call whose answer it
// no longer wants (a newer request, a view that was left). A call that runs out of time is a ServiceError `watchdog`, which the page says as it says any answer it could not have ("could not be worked
// out", with Try again); one that was ended by its signal is the AbortError of the browser, which the page knows to be its own doing.
//
// The bundle and the records the page gives are not sent anywhere: the service has its own data, and the page sends the trio and the level (the bundle says them) and the items by key and tier. A kit
// with an item the service's catalog does not have is refused (`bad-request`, in the service's words), as the browser's evaluator refuses an item that is not in its table. The searches
// for the best buffs run to the service's limit, which is the browser's (`searchLimit` is not sent: no page gives one).

import { Rational } from "../engine/rational.js";
import { createConsent } from "./consent.js";
import { CONSENT_WORDS, PATHS, ServiceError, kitBody } from "./service.js";
import { createService } from "./transport.js";

/**
 * The longest a call of a kit may take: the longest the service takes for one and 5 seconds more for the way there and back. The service holds a kit job for a worker for at most 5 seconds (KIT_MAX_WAIT_S of
 * service/schema.py, then it answers `busy`), works it for at most 20 (KIT_BUDGET_S of service/app.py) and ends the worker 5 seconds past that (HARD_EXTRA_S of service/pool.py): 5 + 20 + 5 = 30, and 5 more is 35. A page
 * that gave up before the service had answered would read a full pool as a time-out; a test holds this number to the sum.
 */
export const KIT_LIMIT_MS = 35_000;
/** What the visitor is told of a call that ran out of time (the words of the client's own watchdog). */
const TOO_LATE = "The server did not answer in time, and the request was stopped.";
const aborted = () => new DOMException("The call was ended.", "AbortError");
/** What a call is refused with before the visitor has agreed (the page asks first; this is for a page that did not). */
const NOT_AGREED = "Nothing is sent to the server before you agree to it.";

/** The slug of a trio as the service names it ("pal-mnk-ber"), from the bundle the page holds: its class codes, or the slug itself. */
const slugOf = (trio) => (Array.isArray(trio) ? trio.map((code) => String(code).toLowerCase()).join("-") : String(trio));

/**
 * The evaluator over a service (transport.js: createService), made once for the page by default. A refusal of a release that is not the page's carries `dataUpdated: true`, which the
 * page says as it says any other new release. `consent` is the visitor's yes (consent.js: `granted()` and `grant()`); the default is the page's own, in its session storage.
 */
export function createKit(service, { consent = createConsent() } = {}) {
  async function ask(path, want, view, { signal } = {}) {
    const { bundle } = view;
    if (bundle === null || typeof bundle !== "object") throw new ServiceError("bad-request", "The kit has no trio to be valued for.");
    if (!consent.granted()) throw new ServiceError("declined", NOT_AGREED); // (nothing is sent before the visitor has agreed)
    if (signal?.aborted) throw aborted(); // (the page does not want the answer: nothing is sent)
    const controller = new AbortController();
    let late = false;
    const timer = globalThis.setTimeout(() => {
      late = true;
      controller.abort();
    }, KIT_LIMIT_MS);
    const end = () => controller.abort();
    signal?.addEventListener("abort", end, { once: true });
    try {
      const { release } = await service.context({ signal: controller.signal }); // (the call's own signal, which its time limit and the page end: the wait for the list of files ends with them)
      if (controller.signal.aborted) throw aborted();
      const body = kitBody(want, view, { trio: slugOf(bundle.trio), level: bundle.level, release });
      return await service.post(path, body, { signal: controller.signal });
    } catch (error) {
      if (late) throw new ServiceError("watchdog", TOO_LATE);
      if (error instanceof ServiceError && error.updated === true) error.dataUpdated = true;
      throw error;
    } finally {
      globalThis.clearTimeout(timer);
      signal?.removeEventListener("abort", end);
    }
  }

  return {
    consent,
    async loadKitBundle({ trio, level }) {
      return { remote: true, trio, level };
    },

    async valueOfKit(view, options) {
      const answer = await ask(PATHS.kitValue, "value", view, options);
      return {
        value: answer.value,
        F: answer.F,
        buffs: answer.buffs,
        counted: answer.counted,
        left: answer.left.map(({ index, reason }) => ({ slotIndex: index, reason })),
        setup: answer.setup,
        hasteAssumed: answer.haste_assumed,
        exact: answer.exact,
        evaluations: answer.evaluations,
        ...(answer.named === true ? { named: true } : {}),
      };
    },

    async bestBuffsOfKit(view, options) {
      const answer = await ask(PATHS.kitValue, "best_buffs", view, options);
      return { buffs: answer.buffs, exact: answer.exact, F: answer.F };
    },

    async ratesOfKit(view, options) {
      const answer = await ask(PATHS.kitValue, "rates", view, options);
      return { F: answer.F, exact: answer.exact, rates: answer.rates };
    },

    async moteWalkOf(view, options) {
      const answer = await ask(PATHS.kitMotes, "motes", view, options);
      const steps = answer.steps.map((step) => ({
        index: step.line,
        place: step.index,
        key: step.key,
        from: step.from,
        to: step.to,
        motes: step.motes,
        spent: step.spent,
        gain: Rational.parseLong(step.gain),
        F: Rational.parseLong(step.F),
        moved: step.moved.map(([name, change]) => [name, Rational.parseLong(change)]),
      }));
      let given = 0;
      let spent = 0;
      let ended = null;
      return {
        start: Rational.parseLong(answer.start),
        left: () => answer.left + (answer.spent - spent),
        spent: () => spent,
        ending: () => ended,
        nextRun: () => (ended === null ? null : answer.next_run),
        step() {
          if (given >= steps.length) {
            ended = answer.ending;
            return null;
          }
          const step = steps[given];
          given += 1;
          spent = step.spent;
          return step;
        },
      };
    },
  };
}

let shared = null;
const kit = () => (shared ??= createKit(createService()));

/**
 * What the page needs to ask the visitor before a call, in the words the page puts beside the button: `granted()` (has the visitor agreed?), `grant()` (the visitor pressed the button), and `words`
 * (`own` for the visitor's own gear and settings, `kit` for the kit of a link, and the label of the `button`). The browser's evaluator has none of it, and the page asks nothing.
 */
export const consent = Object.freeze({ granted: () => kit().consent.granted(), grant: () => kit().consent.grant(), words: CONSENT_WORDS });

export const loadKitBundle = (view) => kit().loadKitBundle(view);
export const valueOfKit = (view, options) => kit().valueOfKit(view, options);
export const bestBuffsOfKit = (view, options) => kit().bestBuffsOfKit(view, options);
export const ratesOfKit = (view, options) => kit().ratesOfKit(view, options);
export const moteWalkOf = (view, options) => kit().moteWalkOf(view, options);
