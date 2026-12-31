// The trio finder (/trios/): the code the page loads when it is opened, and not in the first load.
//
//   initFinder({document, window, fetch}) -> a promise that is settled when the table is in and the page is drawn (it never rejects: a table that cannot be read leaves the page as it was)
//
// The page is made with every trio in its own markup (a list of links, #finder-list), so that it works without a script; the filters, the class chips, the sort and the button are in it too, disabled (in a
// group, not a form: nothing here is submitted anywhere).
// This code fetches the table (data/trios.json: what the classes can do, with the spell or skill behind each, and the gear numbers of the trios), enables the controls, and then only hides the trios that
// do not pass, moves the rest into the order asked for and writes a line under each: which class of the trio does what was asked, or the gear number the order is of. What the visitor chose is kept in the
// query of the address (finder-state.js), so that a view can be shared. Nothing is stored in the browser, and the table is the only request.
//
// Everything is text (textContent, never markup).

import { providers, readTable, trioPasses } from "./capabilities-core.js";
import { addressQuery, readQuery } from "./finder-state.js";

/** The only file the finder fetches: the page names it, and a page that names another is not the finder's. */
const TABLE = /^\/data\/trios\.json$/;
const NOT_CHECKED = " (not yet double-checked)";

const whole = (number) => number.toLocaleString("en-US");

function slugOfLink(item) {
  const link = item.querySelector("a");
  const found = /^\/trio\/([a-z]{3}-[a-z]{3}-[a-z]{3})\/$/.exec(link?.getAttribute("href") ?? "");
  return found === null ? null : found[1];
}

export function initFinder({ document: doc, window: win, fetch: get }) {
  const main = doc.getElementById("main");
  const list = doc.getElementById("finder-list");
  const status = doc.getElementById("finder-status");
  const sort = doc.getElementById("finder-sort");
  const clear = doc.getElementById("finder-clear");
  const form = doc.getElementById("finder-form");
  const file = main?.dataset.file ?? "";
  if (!main || !list || !status || !sort || !clear || !form || !TABLE.test(file)) return Promise.resolve();
  const items = [...list.children].map((item, index) => ({ item, index, slug: slugOfLink(item) }));
  status.textContent = "Loading the filters…"; // (the status line is a polite live region: the table replaces these words, and so does a failure)

  return get(file, { credentials: "same-origin" })
    .then((reply) => {
      if (!reply.ok) throw new Error("the table of the trio finder could not be fetched");
      return reply.json();
    })
    .then((json) => {
      draw(readTable(json));
    })
    .catch(() => {
      status.textContent = "The filters could not be loaded. The list below has every trio.";
    });

  function draw(model) {
    const known = { filters: model.filters.map((flt) => flt.key), classes: model.classes.map((cls) => cls.code), sorts: model.sorts.map((entry) => entry.key) };
    const need = new Map(model.filters.map((flt) => [flt.key, doc.getElementById(`need-${flt.key}`)]));
    const has = new Map(model.classes.map((cls) => [cls.code, doc.getElementById(`has-${cls.code}`)]));
    if ([...need.values(), ...has.values()].some((box) => box === null) || [...sort.options].some((option) => !known.sorts.includes(option.value))) throw new Error("the page and its table do not match");
    const rows = new Map(model.trios.map((row) => [row.slug, row]));
    const unchecked = new Set(model.classes.filter((cls) => !cls.checked).map((cls) => cls.code));
    const nameOf = new Map(model.classes.map((cls) => [cls.code, cls.name]));
    const total = items.length;
    const sortLabels = new Map(model.sorts.map((entry) => [entry.key, entry.label]));

    function state() {
      return {
        need: known.filters.filter((key) => need.get(key).checked),
        has: known.classes.filter((code) => has.get(code).checked),
        sort: sort.value,
      };
    }

    function apply(wanted) {
      for (const [key, box] of need) box.checked = wanted.need.includes(key);
      for (const [code, box] of has) box.checked = wanted.has.includes(code);
      sort.value = wanted.sort;
    }

    /** The line under a trio: the classes that do what the filters ask, then the number the order is of. A trio with nothing to say has no line. */
    function meta(item, row, wanted) {
      let span = item.querySelector(":scope > .meta");
      const column = model.gearKeys.indexOf(wanted.sort);
      if (wanted.need.length === 0 && column < 0) {
        if (span !== null) {
          span.replaceChildren();
          span.hidden = true;
        }
        return;
      }
      if (span === null) {
        span = doc.createElement("span");
        span.className = "meta";
        item.append(span);
      }
      span.hidden = false;
      span.replaceChildren();
      wanted.need.forEach((key, at) => {
        const flt = model.filters.find((entry) => entry.key === key);
        if (at > 0) span.append(" · ");
        span.append(`${flt.short}: `);
        providers(model, flt, row.codes).forEach((code, index) => {
          if (index > 0) span.append(", ");
          span.append(nameOf.get(code));
          if (unchecked.has(code)) {
            const mark = doc.createElement("span");
            mark.className = "mark";
            mark.setAttribute("aria-hidden", "true");
            mark.textContent = "*";
            const spoken = doc.createElement("span");
            spoken.className = "sr-only";
            spoken.textContent = NOT_CHECKED;
            span.append(mark, spoken);
          }
        });
      });
      if (column >= 0) {
        const number = row.gear[column] ?? null; // (a trio that the table has no row for has no number)
        if (wanted.need.length > 0) span.append(" · ");
        span.append(number === null ? `${sortLabels.get(wanted.sort)}: not offered` : `${sortLabels.get(wanted.sort)}: ${whole(number)}`);
      }
    }

    function render() {
      const wanted = state();
      const filters = wanted.need.map((key) => model.filters.find((entry) => entry.key === key));
      const shown = items.filter(({ slug }) => {
        const row = rows.get(slug);
        if (row === undefined) return filters.length === 0 && wanted.has.length === 0;
        return filters.every((flt) => trioPasses(model, flt, row.codes)) && wanted.has.every((code) => row.codes.includes(code));
      });
      const column = model.gearKeys.indexOf(wanted.sort);
      const ordered = [...items];
      if (column >= 0) {
        const value = (entry) => rows.get(entry.slug)?.gear[column] ?? null;
        ordered.sort((a, b) => {
          const x = value(a);
          const y = value(b);
          if (x === null || y === null) return x === y ? a.index - b.index : x === null ? 1 : -1;
          return y - x || a.index - b.index;
        });
      }
      const wasShown = new Set(shown);
      for (const entry of ordered) {
        entry.item.hidden = !wasShown.has(entry);
        list.append(entry.item);
        if (!entry.item.hidden) meta(entry.item, rows.get(entry.slug) ?? { codes: [], gear: [] }, wanted);
      }
      const everything = wanted.need.length === 0 && wanted.has.length === 0;
      status.textContent =
        shown.length === 0
          ? "No trio does all of that. Take one of the filters off."
          : everything
            ? `${total} trio${total === 1 ? "" : "s"}`
            : `${shown.length} of ${total} trio${total === 1 ? "" : "s"}`;
      try {
        win.history.replaceState(win.history.state, "", `${win.location.pathname}${addressQuery(win.location.search, wanted, known)}${win.location.hash}`);
      } catch {
        // an address that cannot be rewritten (a sandboxed frame) is only not shareable
      }
    }

    for (const control of [...need.values(), ...has.values(), sort, clear]) control.disabled = false;
    form.addEventListener("change", render);
    clear.addEventListener("click", () => {
      apply({ need: [], has: [], sort: known.sorts[0] });
      render();
    });
    apply(readQuery(win.location.search, known));
    render();
  }
}
