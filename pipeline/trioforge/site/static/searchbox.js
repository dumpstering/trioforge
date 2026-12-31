// The trigger of the search of the whole site: all of it that is in the first load of a page. The box in the header is a form in the markup (it goes to /search/, so it works with no script); the first time the box gets the focus (and at
// once on the page of the search itself) this asks for the code that makes it a combobox (ui/search.js, a chunk of its own) and for the index it searches (data/search.json), both at the same time, and hands them what they need of the
// page: the spoiler filter (static/spoil.js) and the reader of the classes a query names (picker.js, with the nicknames of classwords.js). Nothing is asked for before the box is used. Written for ES2021 and Safari 15.

import { ALIASES } from "./classwords.js";
import { readQuery } from "./picker.js";

/** Where the index is, at a fixed address like the list of the new items. */
export const INDEX_PATH = "/data/search.json";
/** How long the page waits for the index: a request that hangs is an index that cannot be had (the box stays the plain form, and the page of the search says so). */
export const INDEX_WAIT_MS = 8000;
/** What the page of the search says when the code itself does not come (ui/search.js has the same words for the index: a test holds the two equal). */
const NOT_LOADED = "Search could not load its list of names. Reload the page to try again, or read one of the lists above.";

/**
 * Wire the box of the header. `env.document`, `env.window` and `env.spoil` (what `initSpoil` returns) are the page's; `env.fetch`, `env.load` (what loads the code: a dynamic import by default) and `env.navigate` are for tests. Returns
 * null on a page with no box, else `{ start }`, which loads the search (once, and again after a failure) and gives the promise of what it started.
 */
export function initSearchBox(env) {
  const doc = env.document;
  const win = env.window;
  const input = doc.getElementById("site-q");
  const form = doc.getElementById("site-search");
  if (!input || !form) return null;
  const fetcher = env.fetch ?? ((address, options) => win.fetch(address, options));
  const load = env.load ?? (() => import("./ui/search.js"));
  const onPage = doc.getElementById("main")?.dataset.page === "search";
  let started = null;
  const start = () => {
    if (started !== null) return started;
    const loading = onPage ? doc.getElementById("search-loading") : null;
    if (loading) loading.hidden = false;
    started = (async () => {
      let timer;
      const asked = fetcher(INDEX_PATH, { credentials: "same-origin" }).then((response) => {
        if (!response.ok) throw new Error("no index");
        return response.json();
      });
      const index = Promise.race([asked, new Promise((_, reject) => (timer = win.setTimeout(() => reject(new Error("no index in time")), INDEX_WAIT_MS)))]);
      index.then(
        () => win.clearTimeout(timer),
        () => win.clearTimeout(timer), // (the search says it when it reads the index: an answer that fails while the code is still on its way is not an unhandled one)
      );
      asked.catch(() => {});
      const module = await load();
      return module.startSearch({
        document: doc,
        window: win,
        input,
        form,
        index,
        spoil: env.spoil,
        navigate: env.navigate,
        readClasses: (query, classes) => readQuery(query, classes, ALIASES, { prefixes: true, final: true }),
      });
    })().catch(() => {
      if (loading) loading.hidden = true;
      const target = onPage ? doc.getElementById("search-results") : null;
      if (target) target.textContent = NOT_LOADED; // (the code did not come: the page of the search says so, where the answers would be)
      return null;
    }).then((result) => {
      if (result === null) started = null; // (a failure is tried again the next time the box has the focus)
      return result;
    });
    return started;
  };
  input.addEventListener("focus", start);
  // a box that has the focus before this script has run (a slow phone: the visitor taps and types) is started at once
  if (onPage || doc.activeElement === input) start();
  return { start };
}
