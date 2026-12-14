// The one script every page loads (as a module, after the page has been read).
// (first.js comes first: it takes a shared kit out of the address before the modules below are evaluated)
import { kit, loadedAddress } from "./first.js";
import { addCounter } from "./counter.js";
import { initPicker } from "./picker.js";
import { bindThemeToggle, getStorage } from "./theme.js";
import { initSpoil } from "./spoil.js";
import { initTrio } from "./trio.js";

/**
 * The skip link is an in-page anchor, and following one makes a history entry with no state: a reload of that entry would have lost a shared kit, which `history.state` keeps for
 * one entry only. So the page moves to the content itself and moves the focus there, and the address does not change. A click that opens the link somewhere else is left alone.
 */
function keepHistory(doc) {
  const link = doc.querySelector(".skip-link");
  const main = doc.getElementById("main");
  if (!link || !main) return;
  link.addEventListener("click", (event) => {
    if (event.defaultPrevented || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (typeof main.scrollIntoView === "function") main.scrollIntoView();
    main.focus();
  });
}

function start() {
  bindThemeToggle(document, getStorage(window));
  keepHistory(document);
  const spoil = initSpoil({ document, window }); // (the switch of the spoiler filter, and what it hides on this page: first, so that the rows the page draws are sorted as they come)
  const page = document.getElementById("main")?.dataset.page;
  if (page === "trio") initTrio({ document, window, fetch: window.fetch.bind(window), kit, exaltAhead: true, spoil });
  if (page === "home") initPicker(document);
  // last: a page whose script failed before this is not counted, and a page that was opened from a kit link never is (counter.js has the rules)
  addCounter({ document, window, kit, loaded: loadedAddress, trustedTypes: window.trustedTypes });
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
else start();
