// The visitor's yes to sending the items and counts they enter to TrioForge's server, which every call of a remote build waits for: the question of the client (client.js: asked once, for the requests of the
// Upgrade section and of the sliders), and the consent line of the value of a shared kit, of the rates and of the order of motes (the page puts the question where the answer would go, and the evaluator,
// kitvalue.js, makes no call before it is answered). The client and the evaluator are two scripts of the page that share no module, so the yes is the one flag in the session's storage that they both read
// and write: asked once, remembered for the session, never kept longer. Nothing but the flag is stored, and nothing is sent by this file.
//
//   const consent = createConsent({ window });     // the page's own storage (a test gives another: `storage`)
//   consent.granted();                              // has the visitor agreed (in this script, or in the other one, earlier in the session)?
//   consent.grant();                                // the visitor agreed: remembered for the session

/** The name of the flag (the About page of a remote build says that it is kept, and tests-js and pipeline/tests hold the storage keys of the page to a table that has it). */
export const CONSENT_KEY = "trioforge-service-consent";

/** The page's session storage, or null where it is blocked (asking for it throws there). */
export function sessionStorageOf(win) {
  try {
    return win.sessionStorage ?? null;
  } catch {
    return null;
  }
}

/** Whether the flag says yes. A storage that cannot be read says no. */
export function consentWasGiven(storage) {
  try {
    return storage ? storage.getItem(CONSENT_KEY) === "1" : false;
  } catch {
    return false;
  }
}

/** Keep the yes for the session. A storage that cannot be written means the question is asked again in the next session (and by the other script now). */
export function rememberConsent(storage) {
  try {
    if (storage) storage.setItem(CONSENT_KEY, "1");
  } catch {
    // blocked storage: the yes holds for this script only
  }
}

/**
 * @param {object} [options]
 *   window     the page's window (default: the global one), whose session storage keeps the yes
 *   storage    a storage in its place (a test gives one), or null for none
 */
export function createConsent(options = {}) {
  const storage = options.storage !== undefined ? options.storage : sessionStorageOf(options.window ?? globalThis);
  let given = false;
  return {
    /** Has the visitor agreed? A yes that the other script gave is found in the storage (and once found it holds, whatever the storage does after). */
    granted() {
      if (!given && consentWasGiven(storage)) given = true;
      return given;
    },
    /** The visitor agreed: it holds from now on, and is remembered for the session. */
    grant() {
      given = true;
      rememberConsent(storage);
    },
  };
}
