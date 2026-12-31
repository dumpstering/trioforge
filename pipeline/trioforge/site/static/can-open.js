// The section "What this trio can do" of a trio page is a details element the page is made with (closed). Its code (ui/can.js, and the sums it shares with the trio finder) is a chunk of its own that is
// loaded the first time the section is opened, and its table (data/trios.json) is fetched by that code: a visitor who never opens the section is sent neither.

/**
 * Start the section's code the first time it is opened. A chunk that cannot be loaded (the network went), or a table that cannot be had, is tried again the next time the section is opened; a section that was
 * drawn is not asked for again.
 */
export function wireCan(doc, win, load = () => import("./ui/can.js")) {
  const section = doc.getElementById("can");
  if (!section) return;
  let started = false;
  const start = () => {
    if (started || !section.open) return;
    started = true;
    load()
      .then((module) => module.initCan({ document: doc, window: win, fetch: win.fetch.bind(win), section }))
      .then((drawn) => {
        if (drawn === false) started = false; // (the table could not be had: the section says so, and asks again the next time it is opened)
      })
      .catch(() => {
        started = false;
      });
  };
  section.addEventListener("toggle", start);
  start();
}
