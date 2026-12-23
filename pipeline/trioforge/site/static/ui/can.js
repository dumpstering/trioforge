// The section "What this trio can do" of a trio page: the code the page loads the first time the section is opened, and not in the first load.
//
//   initCan({document, window, fetch, section}) -> a promise of whether the section is drawn (it never rejects: a table that cannot be had or read leaves a line that says so and the promise says false, so that the
//   page asks again the next time the section is opened). What it does is said to a screen reader through the page's own #announce, as the other sections do.
//
// `section` is the details element #can the page is made with (a summary, and #can-body with one line that says the section needs scripts). The table is the one the trio finder reads (data/trios.json: what
// the sixteen classes can do, with the spell or skill behind each). From it this code draws, for the three classes of the page's trio:
//
//   Covers   what the trio can do, a line for each capability: the best of its three classes with the class named (never a sum across classes), grouped, and the spell or skill behind each line when asked;
//            a spell that works on animals, undead or summoned creatures only is said so in its line, and never takes the line of one that works on every creature
//   Lacks    what none of its classes has, as plain words (a capability that a class only gets at levels 51 to 55 is neither here nor there: the table has no cell for it)
//   Swap     for each class, up to three trios that keep the other two classes and gain what this trio lacks, with the page of each, what it gains, what it gives up and what it may give up (only trios
//            that have a page)
//
// Everything is text (textContent, never markup). The styles are a constructed stylesheet made here: the section adds nothing to the stylesheet every page loads.

import { coverLine, combine, evidenceText, inOrder, namesOf, readTable, slugCodes, swaps, trioName } from "./capabilities-core.js";

/** The only file the section fetches: the page names it, and a page that names another is not this section's. */
const TABLE = /^\/data\/trios\.json$/;
const MOST_EVIDENCE = 3;
const NOT_CHECKED_NOTE = "Not yet double-checked against the wiki: ";

const STYLE = `
.can h3{margin:1.2rem 0 .4rem}
.can h4{margin:.9rem 0 .2rem;font-size:1rem}
.can-group{margin:.5rem 0 .2rem;font-weight:600}
.can ul{margin:.1rem 0 .6rem;padding-inline-start:1.2rem}
.can li{margin:.25rem 0}
.can-ev{display:block;font-size:.85rem;color:var(--muted)}
.can-ev[hidden]{display:none}
.can-lacks{display:flex;flex-wrap:wrap;gap:.2rem .35rem;list-style:none;padding:0}
.can-lacks li{margin:0}
.can-lacks li:not(:last-child)::after{content:","}
.can-swap-gain,.can-swap-loss{color:var(--muted)}
.can-swap a{display:inline-flex;align-items:center;min-height:2.75rem;max-width:100%}
`;

function cssSheet(win) {
  try {
    const sheet = new win.CSSStyleSheet();
    sheet.replaceSync(STYLE);
    return sheet;
  } catch {
    return null;
  }
}

export function initCan({ document: doc, window: win, fetch: get, section }) {
  const body = section?.querySelector("#can-body");
  const file = section?.dataset.file ?? "";
  const codes = slugCodes(section?.dataset.slug ?? "");
  if (!body || !TABLE.test(file) || codes === null) return Promise.resolve(true); // (nothing to ask for, so nothing to ask for again)
  if (!doc.adoptedStyleSheets?.some?.((sheet) => sheet.__can === true)) {
    const sheet = Array.isArray(doc.adoptedStyleSheets) ? cssSheet(win) : null;
    if (sheet) {
      sheet.__can = true;
      doc.adoptedStyleSheets = [...doc.adoptedStyleSheets, sheet];
    }
  }
  /** Say something to a visitor who cannot see the page: the page's own live region, which is always there, empty (an old message is replaced). */
  const announce = (text) => {
    const live = doc.getElementById("announce");
    if (live) live.textContent = text;
  };
  const say = (text) => {
    const line = doc.createElement("p");
    line.className = "note";
    line.textContent = text;
    body.replaceChildren(line);
  };
  say("Loading what this trio can do…");
  announce("Loading what this trio can do.");
  body.setAttribute("aria-busy", "true");

  return get(file, { credentials: "same-origin" })
    .then((reply) => {
      if (!reply.ok) throw new Error("the table could not be fetched");
      return reply.json();
    })
    .then((json) => {
      const model = readTable(json);
      if (!codes.every((code) => model.order.has(code))) throw new Error("the trio is not in the table");
      draw(model);
      return true;
    })
    .catch(() => {
      const line = element("p", "note");
      const finder = element("a", "", "trio finder");
      finder.href = "/trios/";
      line.append("What this trio can do could not be loaded. Close the section and open it again to try once more, or use the ", finder, ".");
      body.replaceChildren(line);
      announce("What this trio can do could not be loaded.");
      return false;
    })
    .finally(() => body.removeAttribute("aria-busy"));

  function element(tag, className, text) {
    const node = doc.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function draw(model) {
    const ordered = inOrder(model, codes);
    const rows = combine(model, ordered);
    const unchecked = ordered.filter((code) => !model.classes[model.order.get(code)].checked);
    const root = element("div", "can");
    root.append(element("p", "note", "Spells learned at levels 51 to 55 are not counted, and a trio cannot use everything at once: this lists what its three classes have, not how well they play together."));
    announce(`What this trio can do is shown: it covers ${rows.filter((row) => row.state === "covers").length} things and lacks ${rows.filter((row) => row.state === "lacks").length}.`);

    // covers
    root.append(element("h3", "", "Covers"));
    const covered = rows.filter((row) => row.state === "covers");
    const evidence = [];
    if (covered.length === 0) root.append(element("p", "", "None of what the table lists."));
    else {
      const toggle = element("button", "btn-quiet", "Show the spell or skill behind each line");
      toggle.type = "button";
      toggle.setAttribute("aria-expanded", "false");
      toggle.id = "can-evidence";
      root.append(toggle);
      let group = null;
      let list = null;
      for (const row of covered) {
        if (row.cap.group !== group) {
          group = row.cap.group;
          root.append(element("p", "can-group", group));
          list = element("ul");
          root.append(list);
        }
        // (a row that only spells for some creatures make says which creatures, for each class: the line is as true as the table is)
        const who = row.limited ? row.classes.map((code, index) => `${namesOf(model, [code])}, ${row.cells[index].only} only`).join("; ") : namesOf(model, row.classes);
        const item = element("li", "", `${coverLine(row.cap, row.cells[0])} (${who})`);
        const proof = element("span", "can-ev");
        proof.hidden = true;
        const lines = row.classes.map((code, index) => {
          const cell = row.cells[index];
          const shown = cell.evidence.slice(0, MOST_EVIDENCE).map((one) => evidenceText(one));
          const more = cell.evidence.length - shown.length;
          return `${row.classes.length > 1 ? `${model.classes[model.order.get(code)].name}: ` : ""}${shown.join("; ")}${more > 0 ? ` and ${more} more` : ""}`;
        });
        proof.textContent = lines.join(" / ");
        item.append(proof);
        evidence.push(proof);
        list.append(item);
      }
      toggle.addEventListener("click", () => {
        const open = toggle.getAttribute("aria-expanded") !== "true";
        toggle.setAttribute("aria-expanded", String(open));
        toggle.textContent = open ? "Hide the spell or skill behind each line" : "Show the spell or skill behind each line";
        for (const proof of evidence) proof.hidden = !open;
      });
    }

    // lacks
    root.append(element("h3", "", "Lacks"));
    const lacking = rows.filter((row) => row.state === "lacks");
    if (lacking.length === 0) root.append(element("p", "", "Nothing that the table lists."));
    else {
      const list = element("ul", "can-lacks");
      for (const row of lacking) list.append(element("li", "", row.cap.lacks));
      root.append(list);
    }
    if (unchecked.length > 0) {
      root.append(element("p", "note", `${NOT_CHECKED_NOTE}${namesOf(model, unchecked)}.`));
    }

    // swaps
    root.append(element("h3", "", "Swap one class"));
    const live = new Set(model.trios.map((row) => row.slug));
    const options = swaps(model, ordered, live);
    const words = new Map(model.caps.map((cap) => [cap.key, cap.lacks]));
    const said = (keys) => {
      const list = keys.map((key) => words.get(key));
      return list.length < 2 ? list.join("") : `${list.slice(0, -1).join(", ")} and ${list.at(-1)}`;
    };
    let any = false;
    for (const out of ordered) {
      const found = options[out];
      if (found.length === 0) continue;
      any = true;
      root.append(element("h4", "", `Instead of the ${model.classes[model.order.get(out)].name}`));
      const list = element("ul");
      for (const swap of found) {
        const item = element("li", "can-swap");
        const link = element("a", "", trioName(model, swap.codes));
        link.href = `/trio/${swap.slug}/`;
        item.append(link, element("span", "can-swap-gain", ` gains ${said(swap.gains)}`));
        if (swap.losses.length > 0) item.append(element("span", "can-swap-loss", `, gives up ${said(swap.losses)}`));
        if (swap.maybe.length > 0) item.append(element("span", "can-swap-loss", `, and may give up ${said(swap.maybe)} (nothing is known of the ${model.classes[model.order.get(swap.into)].name} for it)`));
        item.append(".");
        list.append(item);
      }
      root.append(list);
    }
    if (!any) root.append(element("p", "", "No other trio with a page here keeps two of these classes and gains something this one lacks."));
    body.replaceChildren(root);
  }
}
