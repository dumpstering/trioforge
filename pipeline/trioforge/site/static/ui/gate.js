// The consent gate of a remote build, as the pages read it before they make a call to the kit service (the value of a shared kit, the rates, the order of motes).
//
// A remote build's evaluator (remote/kitvalue.js) has a `consent`: `granted()` (has the visitor agreed to sending the items and counts to the server), `grant()` (the visitor pressed the button) and the `words` of the
// line and its button. The browser's evaluator has none, and its pages ask nothing. The page never takes a gate it cannot read for a yes: in a remote build (the main element has `data-engine="remote"`) a gate that is
// missing, or is not the shape described above, is no consent, and the page sends nothing and shows the consent line (in its own words, which a test holds equal to the evaluator's, with no button since nothing
// could be granted). A gate that is readable and says no is the line with its button, as it was.

/** The sentences of the consent line for a page that cannot read the gate's own: the words of remote/service.js (`PRIVACY` and `PRIVACY_KIT`), which a test holds equal. */
export const FALLBACK = Object.freeze({
  own: "To work this out, the items and counts you enter are sent to TrioForge's server. They are not stored.",
  kit: "To work this out, the items of this kit are sent to TrioForge's server. They are not stored.",
});

const OPEN = Object.freeze({ go: true, gate: null });
const CLOSED = Object.freeze({ go: false, gate: null });

/** Whether the page is a remote build's: the build marks the main element. */
export const isRemote = (doc) => doc.querySelector('[data-engine="remote"]') !== null;

/**
 * What the page may do before a call: `{go: true}` (the visitor has agreed, or the build is the browser's and has no gate), `{go: false, gate}` (the visitor has not agreed: say the gate's words, with its button), or
 * `{go: false, gate: null}` (the gate cannot be read, or says something that is not a yes or a no: send nothing, say the consent line, offer nothing).
 */
export function readGate(engine, remote) {
  const gate = engine?.consent;
  if (gate === undefined || gate === null) return remote ? CLOSED : OPEN;
  if (typeof gate !== "object" || typeof gate.granted !== "function") return CLOSED;
  let granted;
  try {
    granted = gate.granted();
  } catch {
    return CLOSED;
  }
  if (granted === true) return OPEN;
  const words = gate.words;
  const readable = typeof gate.grant === "function" && words !== null && typeof words === "object" && typeof words.own === "string" && typeof words.kit === "string" && typeof words.button === "string";
  return readable ? { go: false, gate } : CLOSED;
}
