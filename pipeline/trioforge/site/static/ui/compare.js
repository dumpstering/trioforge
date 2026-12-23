// "Compare the setups" of the trio page: one row for each weapon setup of the build shown, from the rows the shard publishes. It is code that is loaded when the view is first opened (trio.js asks for it by a
// dynamic import), so the first load of a trio page does not carry it. This file imports nothing: the page script and a chunk loaded on first use may not share a module (the build refuses a bundle that does),
// so the page hands over what it knows (the words of its numbers, the labels of the places and what a press of Show does).
//
//   initCompare(panel, env) -> { draw(view), fail(message) }
//   env   { doc, words: { fmtInt, displayInt, fmtSigned, aheadTenths, tenthsText }, slotLabel(index), onShow(setup), reload() }
//   view  { caption, shown, best, scenarios: [{ setup, label, phrase, value, haste, kit }] }   `best` is the setup the page opens on for the view (the page's own: the first row, and what the others are compared with); `kit` is the 22 places, each an item ({ key, name }) or null
//
// A row has the setup, the weapons it puts in the hands (and the bow in the range), its kit value, how far behind the best it is, the haste its kit counts and the places where its kit holds another item than the
// best setup's kit. The rows are the page's own setup first and then by value (the page's order of setups on a tie). Text goes in with textContent only; an element that names items says their keys (`data-item`) for the
// spoiler filter. The panel is the page's own element: it is emptied and drawn again for every view.

/** The most places a row lists as differing from the best setup's kit; the rest are counted. */
export const MOST_PLACES = 6;
export const BEST_WORDS = "—";
export const SAME_WORDS = "None: this is the best kit";
export const SHOWN_WORDS = "Shown now";
export const NOT_LOADED = "Couldn't load the comparison. Reload the page to try again.";
const HANDS = [20, 21];
const RANGE = 17;

const nameOf = (item) => (item ? item.name : "empty");

/** The tenths of a percent by which `value` is short of `best` (both above zero): `1 - value / best`, half up. */
export function shortTenths(value, best) {
  return Math.floor((1 - value / best) * 1000 + 0.5);
}

/** The rows of a view, the page's own setup first and then by value: for each setup its figures and the places that differ from the first row's kit (`[place index, name, key]`, the names of the kit of the row). */
export function compareRows(view, words, slotLabel) {
  const listed = view.scenarios.map((scenario, at) => ({ scenario, at })).filter(({ scenario }) => Number.isFinite(scenario.value));
  const byValue = [...listed].sort((a, b) => b.scenario.value - a.scenario.value || a.at - b.at);
  const first = listed.find(({ scenario }) => scenario.setup === view.best) ?? byValue[0] ?? null;
  const order = first === null ? [] : [first, ...byValue.filter((one) => one !== first)];
  const best = first?.scenario ?? null;
  return order.map(({ scenario }, position) => {
    const differs = [];
    if (position > 0 && best !== null) {
      scenario.kit.forEach((item, index) => {
        if ((item?.key ?? null) !== (best.kit[index]?.key ?? null)) differs.push({ place: slotLabel(index), name: nameOf(item), key: item?.key ?? null, index });
      });
    }
    let gap = "";
    if (position > 0 && best !== null && best.value > 0 && scenario.value > 0 && scenario.value !== best.value) {
      gap = scenario.value < best.value ? ` (${words.tenthsText(shortTenths(scenario.value, best.value))}% behind)` : ` (${words.tenthsText(words.aheadTenths(scenario.value, best.value))}% ahead)`; // (a row's own shortfall is its value against the best's, not the best's lead over it)
    }
    const weaponNames = [HANDS.map((index) => scenario.kit[index]), scenario.setup === "ranged" ? [scenario.kit[RANGE]] : []]
      .flat()
      .filter(Boolean);
    return {
      setup: scenario.setup,
      label: scenario.label,
      phrase: scenario.phrase,
      value: words.fmtInt(words.displayInt(scenario.value)),
      against: position === 0 ? BEST_WORDS : `${words.fmtSigned(words.displayInt(scenario.value - best.value))}${gap}`,
      haste: `${scenario.haste}%`,
      weapons: scenario.setup === "ranged" ? bowWords(scenario) : handsWords(scenario),
      weaponKeys: weaponNames.map((item) => item.key),
      differs,
      shown: scenario.setup === view.shown,
      best: position === 0,
    };
  });
}

function handsWords(scenario) {
  const names = HANDS.map((index) => scenario.kit[index]).filter(Boolean).map((item) => item.name);
  return names.length === 0 ? "nothing in the hands" : names.join(" and ");
}

function bowWords(scenario) {
  const bow = scenario.kit[RANGE];
  const hands = HANDS.map((index) => scenario.kit[index]).filter(Boolean).map((item) => item.name);
  return `${bow ? bow.name : "no bow"}${hands.length === 0 ? "" : `, with ${hands.join(" and ")} in the hands`}`;
}

export function initCompare(panel, env) {
  const doc = env.doc;
  const make = (tag, text, className) => {
    const node = doc.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  /** Say which items an element names (`data-item`, for the spoiler filter) and, for the name of the button that shows one, where they are (`data-where`). */
  const keys = (node, list, where) => {
    if (list.length > 0) {
      node.setAttribute("data-item", list.join(" "));
      node.setAttribute("data-where", where);
    }
    return node;
  };

  /** An element with the role the kit table's own have (the page makes the table cards on a phone, which drops the table for a reader that is not told). */
  const role = (node, name) => {
    node.setAttribute("role", name);
    return node;
  };

  function draw(view) {
    const rows = compareRows(view, env.words, env.slotLabel);
    const held = panel.contains(doc.activeElement) && doc.activeElement !== panel; // (a press of Show draws the table again: the focus must not fall to the page with the button it was on)
    const table = role(make("table", undefined, "compare-table"), "table");
    table.setAttribute("tabindex", "-1"); // (the table can take the focus, from code only: a press of Show draws it again)
    table.append(make("caption", view.caption));
    const head = role(doc.createElement("thead"), "rowgroup");
    const headRow = role(doc.createElement("tr"), "row");
    for (const title of ["Setup", "Weapons", "Kit value", "Against the best", "Haste counted", "Places that differ from the best kit", ""]) {
      const th = role(make("th", title === "" ? "Show" : title), "columnheader");
      th.setAttribute("scope", "col");
      if (title === "") th.className = "sr-only";
      headRow.append(th);
    }
    head.append(headRow);
    const body = role(doc.createElement("tbody"), "rowgroup");
    const cell = (text) => role(make("td", text), "cell");
    for (const row of rows) {
      const tr = role(doc.createElement("tr"), "row");
      if (row.shown) tr.setAttribute("aria-current", "true");
      const th = role(make("th", row.label), "rowheader");
      th.setAttribute("scope", "row");
      const places = cell();
      if (row.best) places.textContent = SAME_WORDS;
      else if (row.differs.length === 0) places.textContent = "None: the same items";
      else {
        const list = make("ul", undefined, "plain");
        for (const place of row.differs.slice(0, MOST_PLACES)) list.append(keys(make("li", `${place.place}: ${place.name}`), place.key === null ? [] : [place.key], place.place));
        if (row.differs.length > MOST_PLACES) list.append(make("li", `and ${row.differs.length - MOST_PLACES} more`));
        places.append(list);
      }
      const action = cell();
      if (row.shown) action.textContent = SHOWN_WORDS;
      else {
        const button = make("button", "Show", "btn-quiet");
        button.setAttribute("type", "button");
        button.setAttribute("aria-label", `Show ${row.phrase}`);
        button.addEventListener("click", () => env.onShow(row.setup));
        action.append(button);
      }
      const weapons = cell();
      weapons.append(keys(make("span", row.weapons), row.weaponKeys, row.label)); // (the names are in a span of their own: the spoiler filter puts a placeholder before an element it hides, and a cell of a row is no place for one)
      tr.append(th, weapons, cell(row.value), cell(row.against), cell(row.haste), places, action);
      body.append(tr);
    }
    table.append(head, body);
    panel.replaceChildren(table);
    if (held) table.focus({ preventScroll: true }); // (a reader hears the caption of the table: which view it is for)
  }

  function fail(message = NOT_LOADED) {
    const line = make("p", message, "note");
    const button = make("button", "Reload", "btn");
    button.setAttribute("type", "button");
    button.addEventListener("click", () => env.reload());
    panel.replaceChildren(line, button);
  }

  return { draw, fail };
}
