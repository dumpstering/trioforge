// The one script every page loads (as a module, after the page has been read).
// (first.js comes first: it takes a shared kit out of the address before the modules below are evaluated)
import { kit, loadedAddress } from "./first.js";
import { wireCan } from "./can-open.js";
import { addCounter } from "./counter.js";
import { initPicker } from "./picker.js";
import { initSearchBox } from "./searchbox.js";
import { bindSeasonToggle } from "./season.js";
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

/**
 * The page of an item has the kits that wear it in a file that is fetched when the visitor opens the detail (`#use-more`): the code that draws it is a module of its own, loaded then, and never by a visitor who
 * does not open it. The page of a zone loads its module (the control For my trio) as soon as it has started: it is not in the first load, and the page is whole without it.
 */
function watchUse(doc, win) {
  const more = doc.getElementById("use-more");
  if (!more) return;
  const open = () =>
    import("./ui/item-use.js")
      .then((use) => use.initUse({ document: doc, window: win, fetch: win.fetch.bind(win) }))
      .catch(() => {
        const status = doc.getElementById("use-status");
        if (status) status.textContent = "The list could not be loaded. Reload the page to try again.";
      });
  if (more.open) open();
  else more.addEventListener("toggle", () => more.open && open(), { once: true });
}

function start() {
  bindThemeToggle(document, getStorage(window));
  bindSeasonToggle(document, getStorage(window)); // (the button that turns the festive art off, shown only in the weeks of a season)
  keepHistory(document);
  const spoil = initSpoil({ document, window }); // (the switch of the spoiler filter, and what it hides on this page: first, so that the rows the page draws are sorted as they come)
  initSearchBox({ document, window, spoil }); // (the box of the header: nothing but its trigger is loaded here; the search itself and its index come the first time the box is used)
  const page = document.getElementById("main")?.dataset.page;
  if (page === "trio") {
    initTrio({ document, window, fetch: window.fetch.bind(window), kit, exaltAhead: true, presetsAhead: true, spoil });
    wireCan(document, window); // (the section "What this trio can do": its code comes when it is opened)
  }
  if (page === "home") initPicker(document);
  if (page === "item") watchUse(document, window);
  if (page === "zone") import("./ui/zone.js").then((zone) => zone.initZone({ document, window, fetch: window.fetch.bind(window) })).catch(() => {});
  if (page === "trios") import("./ui/finder.js").then((module) => module.initFinder({ document, window, fetch: window.fetch.bind(window) })); // (the trio finder: its code is a chunk of its own)
  // last: a page whose script failed before this is not counted, and a page that was opened from a kit link never is (counter.js has the rules)
  addCounter({ document, window, kit, loaded: loadedAddress, trustedTypes: window.trustedTypes });
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
else start();
