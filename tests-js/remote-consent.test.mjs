// The one consent a remote build waits for before anything leaves the page: every call of the remote evaluator (the value of a shared kit, the best buffs, the rates, the order of motes) and every request of the
// remote client wait for the same yes, asked once and remembered for the session (the flag in session storage, which the client and the evaluator share although they are two scripts of the page). No call
// is made without it. What the page does with the answer (the consent line and its button) is held in remote-pages.test.mjs and remote-motes.test.mjs.

import { afterEach, describe, expect, it, vi } from "vitest";
import { createEngineClient } from "../pipeline/trioforge/site/static/remote/client.js";
import { createConsent } from "../pipeline/trioforge/site/static/remote/consent.js";
import * as evaluator from "../pipeline/trioforge/site/static/remote/kitvalue.js";
import { CONSENT_WORDS, PRIVACY, PRIVACY_KIT } from "../pipeline/trioforge/site/static/remote/service.js";
import { createKit } from "../pipeline/trioforge/site/static/remote/kitvalue.js";
import { createService } from "../pipeline/trioforge/site/static/remote/transport.js";
import { cases } from "./remote-cases.mjs";
import { PAGE, readJson, remotePage, serviceFetch } from "./remote-harness.mjs";

afterEach(() => {
  vi.useRealTimers();
});

const ANSWERS = readJson("fixtures/site/remote-answers.json");
const REQUESTS = readJson("fixtures/site/remote-requests.json");
const ALL = cases();
const caseNamed = (start) => ALL.find((c) => c.name.startsWith(start));
const VALUE = caseNamed("kit/value a bow");
const RATES = caseNamed("kit/rates");
const BUFFS = caseNamed("kit/best_buffs");
const MOTES = caseNamed("kit/motes the order of motes of a small kit");
const BEST = caseNamed("best-kit/00");
const answerOf = (c, at = 0) => ANSWERS.cases[c.name][at];
const bodyOf = (c) => REQUESTS.cases.find((one) => one.name === c.name).sends[0].body;
const KEY = "trioforge-service-consent";
const CALLS = [["valueOfKit", VALUE], ["bestBuffsOfKit", BUFFS], ["ratesOfKit", RATES], ["moteWalkOf", MOTES]];

/** A page (a window with a session storage) and the evaluator and the client of a remote build over one fetch that stands for the service, as the page has them: two scripts, one session. */
function page({ yes = true, stored = false } = {}) {
  const dom = remotePage();
  if (stored) dom.window.sessionStorage.setItem(KEY, "1");
  const served = serviceFetch({ answers: (path, body) => (path === "/best-kit" ? answerOf(BEST) : path === "/kit/motes" ? answerOf(MOTES) : answerOf(path === "/kit/value" && JSON.parse(body).want === "rates" ? RATES : VALUE)) });
  const consent = createConsent({ window: dom.window });
  const kit = createKit(createService({ fetch: served.fetchImpl, window: dom.window, location: PAGE }), { consent });
  const ask = vi.fn(async () => yes);
  const client = () => createEngineClient({ window: dom.window, document: dom.window.document, fetch: served.fetchImpl, consent: { ask, close() {}, updated() {} } });
  return { dom, served, kit, consent, ask, client, stored: () => dom.window.sessionStorage.getItem(KEY) };
}

describe("the evaluator before the visitor has agreed", () => {
  it("makes no call at all (not even for the list of files): each of its four functions is refused as declined, in plain words", async () => {
    for (const [call, c] of CALLS) {
      const p = page();
      const error = await p.kit[call](structuredClone(c.args)).catch((e) => e);
      expect(error, call).toMatchObject({ code: "declined" });
      expect(error.message, call).toBe("Nothing is sent to the server before you agree to it.");
      expect(p.served.calls, call).toEqual([]);
    }
  });

  it("says in its words what each consent line says: for a visitor's own gear and settings, and for the kit of a link; and the button", () => {
    expect(PRIVACY).toBe("To work this out, the items and counts you enter are sent to TrioForge's server. They are not stored.");
    expect(PRIVACY_KIT).toBe("To work this out, the items of this kit are sent to TrioForge's server. They are not stored.");
    expect(CONSENT_WORDS).toEqual({ own: PRIVACY, kit: PRIVACY_KIT, button: "Work it out on the server" });
    // the module the page loads says them, and says whether the visitor has agreed
    expect(evaluator.consent.words).toEqual(CONSENT_WORDS);
    expect(typeof evaluator.consent.granted).toBe("function");
    expect(typeof evaluator.consent.grant).toBe("function");
  });

  it("makes its calls once the visitor has agreed, and the yes is remembered for the session in the page's session storage", async () => {
    const p = page();
    expect(p.consent.granted()).toBe(false);
    p.consent.grant();
    expect(p.consent.granted()).toBe(true);
    expect(p.stored()).toBe("1");
    for (const [call, c] of CALLS) await p.kit[call](structuredClone(c.args));
    expect(p.served.calls.map((one) => one.path)).toEqual(["/kit/value", "/kit/value", "/kit/value", "/kit/motes"]);
  });

  it("finds a yes that was given before (the next visit in the session): no question, and the call goes", async () => {
    const p = page({ stored: true });
    expect(p.consent.granted()).toBe(true);
    await p.kit.valueOfKit(structuredClone(VALUE.args));
    expect(p.served.calls).toHaveLength(1);
  });

  it("works with a storage that is blocked: the yes holds for the evaluator that was given it, and nothing is remembered", async () => {
    const consent = createConsent({ storage: { getItem: () => { throw new DOMException("blocked", "SecurityError"); }, setItem: () => { throw new DOMException("blocked", "SecurityError"); } } });
    expect(consent.granted()).toBe(false);
    consent.grant();
    expect(consent.granted()).toBe(true);
  });
});

describe("the one consent of the client and the evaluator", () => {
  it("is the client's yes too: a visitor who agreed in the question of the client is not asked by the evaluator, and the other way round", async () => {
    // the client's question, answered yes, is what the evaluator finds
    const a = page();
    const first = a.client();
    expect(await first.askConsent()).toBe(true);
    expect(a.ask).toHaveBeenCalledTimes(1);
    expect(a.consent.granted()).toBe(true);
    await a.kit.valueOfKit(structuredClone(VALUE.args));
    // the evaluator's yes (the consent line of a shared kit) is what a client made later finds: no question
    const b = page();
    b.consent.grant();
    const later = b.client();
    expect(later.consentState()).toBe("granted");
    await later.runScenario(structuredClone(BEST.request));
    expect(b.ask).not.toHaveBeenCalled();
  });

  it("is found by a client that was made before the evaluator's yes, when it is asked for something: no question is put to a visitor who agreed", async () => {
    const p = page();
    const early = p.client();
    expect(early.consentState()).toBe("unknown");
    p.consent.grant();
    const result = await early.runScenario(structuredClone(BEST.request));
    expect(result.mode).toBe("best-kit");
    expect(p.ask).not.toHaveBeenCalled();
    expect(early.consentState()).toBe("granted");
  });

  it("is found by a client that was told no, when the visitor says yes to the evaluator and asks the client again: the question is not put twice", async () => {
    const p = page({ yes: false });
    const client = p.client();
    await expect(client.runScenario(structuredClone(BEST.request))).rejects.toMatchObject({ code: "declined" });
    expect(client.consentState()).toBe("declined");
    p.consent.grant();
    expect(await client.askConsent()).toBe(true);
    expect(p.ask).toHaveBeenCalledTimes(1); // (the first question only)
    expect(client.consentState()).toBe("granted");
    expect(p.served.calls).toEqual([]);
  });

  it("remembers the client's yes in the same key as it did", async () => {
    const p = page();
    const client = p.client();
    await client.askConsent();
    expect(p.stored()).toBe("1");
    void bodyOf;
  });
});
