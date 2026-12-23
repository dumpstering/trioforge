// The search of the whole site, in the page: the list of answers under the box in the header of every page, and the page of the search (/search/), which shows every answer to the words in its address. The code is a chunk of its
// own, loaded by static/searchbox.js the first time the box is used (or when the page is the page of the search), together with the index file (data/search.json); nothing of it is in the first load.
//
// The box is the combobox of the ARIA authoring practices with a list that pops up: the input has the role of a combobox and says whether the list is open (`aria-expanded`) and which answer is chosen
// (`aria-activedescendant`); the list is a listbox of the groups Trios, Items, Zones and Creatures, each a group of options that are links; the focus never leaves the input. Arrow down and up choose an answer (and wrap), Enter
// goes to the chosen one (and, with none chosen, to the one clear answer there is, or else to the page of the search with every answer), Escape closes the list and, when it is closed, clears the box, Tab leaves it. A line that
// nobody sees (a live region: `role="status"`) says how many answers there are, a moment after the last key, so that a screen reader says it once. With no script, or while the index is on its way, the box is the form it is
// in the markup, which goes to the page of the search.
//
// The words that are typed are put into the page as text and into an address through encodeURIComponent, nothing else; the index is data, and what is in it goes into the page as text and into an address only after the
// matcher (ui/searchcore.js) has checked it. This module imports nothing but the matcher, which is its own: the page script and a module that is loaded on first use may not share one. Written for ES2021 and Safari 15.

import { MAX_QUERY, MIN_LENGTH, MOST_ON_THE_PAGE, MOST_UNDER_THE_BOX, fold, prepare, search } from "./searchcore.js";

/** The page of the search, and what makes the address of the page that shows every answer to a text. */
export const SEARCH_PAGE = "/search/";
export const searchAddress = (text) => SEARCH_PAGE + "?q=" + encodeURIComponent(text);
/** What is said when the index could not be had (the box stays the form it is). */
export const FAILED = "Search could not load its list of names. Press Enter to search on the search page.";
/** The same on the page of the search itself, where Enter would lead to the same place (the box in searchbox.js says it as well, when the code itself does not come: the two are one text). */
export const FAILED_HERE = "Search could not load its list of names. Reload the page to try again, or read one of the lists above.";
/** What is said to a query that is too short to have been run. */
const TOO_SHORT = "Type at least 2 letters of a name.";
/** How long after the last key the number of answers is said. */
export const SAY_AFTER_MS = 400;
const LISTBOX_ID = "site-results";
const STATUS_ID = "site-search-status";
const SHORT = 60;

/** An address of the site that this page may go to: a path, never an address of another site (`//host`) or a scheme. */
const isOwn = (href) => typeof href === "string" && href.startsWith("/") && !href.startsWith("//") && !href.includes("\\");

/** The text a query is quoted as in a sentence: cut short. */
const quoted = (text) => '"' + (text.length > SHORT ? text.slice(0, SHORT) + "..." : text) + '"';

/** What is said of an answer: "3 results: 1 trio, 2 items." or "No results." */
export function countText(result) {
  if (result.total === 0) return result.soon !== "" ? result.soon + ": coming soon. There is no page for this trio yet." : "No results.";
  const parts = result.groups.map((group) => group.total + " " + (group.total === 1 ? group.one : group.label.toLowerCase()));
  return result.total + (result.total === 1 ? " result: " : " results: ") + parts.join(", ") + ".";
}

function element(doc, tag, className, text) {
  const node = doc.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/** The link of an answer: its name, and after it what the index says of it (the slot of an item, the zone of a creature). */
function answerLink(doc, entry, role) {
  const link = element(doc, "a");
  link.setAttribute("href", entry.href);
  if (role) {
    link.setAttribute("role", role);
    link.setAttribute("tabindex", "-1");
  }
  link.append(element(doc, "span", "so-name", entry.label));
  if (entry.meta !== "") link.append(" ", element(doc, "span", "li-meta", entry.meta));
  return link;
}

/**
 * Start the search of a page. `env`: `document` and `window`; `input` and `form` (the box and the form of the header); `index`, the document of the index or the promise of it; `spoil`, the filter of the page script
 * (`active()` says whether it is on); `readClasses(query, classes)`, the reader of the classes a query names (picker.js: `readQuery`, with the nicknames); `navigate(address)`, what opens an address. Returns null
 * when the index cannot be had or is not one this page reads (the box then stays the plain form, and the page says so), else `{ update, close, listbox, status, result }`.
 */
export async function startSearch(env) {
  const { document: doc, window: win, input, form } = env;
  const onPage = doc.getElementById("main")?.dataset.page === "search";
  const navigate = env.navigate ?? ((address) => win.location.assign(address));
  const hideNew = () => env.spoil?.active?.() === true;
  let status = doc.getElementById(STATUS_ID);
  if (status === null) {
    status = element(doc, "p", "sr-only");
    status.id = STATUS_ID;
    form.append(status);
  }
  status.setAttribute("role", "status");
  status.setAttribute("aria-live", "polite");
  let prepared;
  try {
    prepared = prepare(await env.index);
  } catch {
    status.textContent = onPage ? FAILED_HERE : FAILED;
    showFailure(doc);
    return null;
  }
  const ask = (text, limit) => search(prepared, text, { limit, hideNew: hideNew(), readClasses: env.readClasses });

  const listbox = element(doc, "div", "site-results listbox");
  listbox.id = LISTBOX_ID;
  listbox.setAttribute("role", "listbox");
  listbox.setAttribute("aria-label", "Search results");
  listbox.hidden = true;
  form.append(listbox);
  input.setAttribute("role", "combobox");
  input.setAttribute("aria-autocomplete", "list");
  input.setAttribute("aria-controls", LISTBOX_ID);
  input.setAttribute("aria-expanded", "false");

  const state = { result: null, options: [], active: -1, open: false, said: "", timer: 0, leaving: false };

  const setActive = (at) => {
    state.active = at;
    state.options.forEach((link, index) => {
      if (index === at) link.setAttribute("aria-selected", "true");
      else link.removeAttribute("aria-selected");
    });
    if (at >= 0) {
      input.setAttribute("aria-activedescendant", state.options[at].id);
      if (typeof state.options[at].scrollIntoView === "function") state.options[at].scrollIntoView({ block: "nearest" });
    } else input.removeAttribute("aria-activedescendant");
  };

  const close = () => {
    state.open = false;
    listbox.hidden = true;
    input.setAttribute("aria-expanded", "false");
    setActive(-1);
  };

  /** Say how many answers there are, once the visitor has stopped typing; a text that was just said is not said again. */
  const say = (text) => {
    win.clearTimeout(state.timer);
    state.timer = win.setTimeout(() => {
      if (text !== state.said) status.textContent = text;
      state.said = text;
    }, SAY_AFTER_MS);
  };

  const draw = (result) => {
    listbox.replaceChildren();
    state.options = [];
    let number = 0;
    for (const group of result.groups) {
      const holder = element(doc, "div", "so-group");
      holder.setAttribute("role", "group");
      holder.setAttribute("aria-label", group.label);
      const heading = element(doc, "div", "so-heading", group.label);
      heading.setAttribute("aria-hidden", "true"); // (the group is named by its label: the words are for the eye)
      holder.append(heading);
      for (const entry of group.entries) {
        const link = answerLink(doc, entry, "option");
        link.id = "site-opt-" + number++;
        holder.append(link);
        state.options.push(link);
      }
      if (group.more > 0) {
        const more = element(doc, "a", "so-more", "See all " + group.total + " " + group.label.toLowerCase());
        more.setAttribute("href", searchAddress(result.query));
        more.setAttribute("role", "option");
        more.setAttribute("tabindex", "-1");
        more.id = "site-opt-" + number++;
        holder.append(more);
        state.options.push(more);
      }
      listbox.append(holder);
    }
  };

  const update = () => {
    const text = input.value.slice(0, MAX_QUERY);
    const result = ask(text, MOST_UNDER_THE_BOX);
    state.result = result;
    if (text.trim() === "" || result.total === 0) {
      listbox.replaceChildren();
      state.options = [];
      close();
      say(text.trim().length >= MIN_LENGTH || result.soon !== "" ? countText(result) : "");
      return result;
    }
    draw(result);
    setActive(-1);
    state.open = true;
    listbox.hidden = false;
    input.setAttribute("aria-expanded", "true");
    say(countText(result));
    return result;
  };

  const move = (step) => {
    if (!state.open) {
      if (input.value.trim() === "") return;
      update();
      if (!state.open) return;
      if (step === 0) return;
    }
    if (state.options.length === 0 || step === 0) return;
    const next = state.active < 0 ? (step > 0 ? 0 : state.options.length - 1) : (state.active + step + state.options.length) % state.options.length;
    setActive(next);
  };

  input.addEventListener("input", update);
  input.addEventListener("focus", () => {
    if (state.leaving) state.leaving = false; // (the focus comes back from the list that Escape has just closed: the list stays closed)
    else if (input.value.trim() !== "") update();
  });
  // (the list closes when the focus leaves the box for anything that is not the list: a screen reader on a phone moves it onto an answer, and the list must stay under it)
  input.addEventListener("blur", (event) => {
    if (!listbox.contains(event.relatedTarget)) close();
  });
  listbox.addEventListener("focusout", (event) => {
    if (event.relatedTarget !== input && !listbox.contains(event.relatedTarget)) close();
  });
  listbox.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    close();
    state.leaving = true;
    input.focus();
    state.leaving = false;
  });
  input.addEventListener("keydown", (event) => {
    if (event.isComposing) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      move(event.altKey ? 0 : event.key === "ArrowDown" ? 1 : -1);
    } else if (event.key === "Enter" && state.open && state.active >= 0) {
      event.preventDefault();
      const href = state.options[state.active].getAttribute("href");
      if (isOwn(href)) navigate(href);
    } else if (event.key === "Escape") {
      if (state.open) {
        event.preventDefault();
        close();
      } else if (input.value !== "") {
        event.preventDefault();
        input.value = "";
        update();
      }
    }
  });
  // (a page that is shown again from the cache of the browser, by the Back button, is shown as it was left: the list is closed)
  win.addEventListener("pageshow", (event) => {
    if (event.persisted) close();
  });
  // (a press on the list must not take the focus from the box, or the list would close before the press became a click)
  listbox.addEventListener("mousedown", (event) => event.preventDefault());
  // Enter with no answer chosen, and the button: the one clear answer, when there is one; else the form goes to the page of the search, which shows every answer
  form.addEventListener("submit", (event) => {
    const text = input.value.slice(0, MAX_QUERY);
    if (text.trim() === "") return;
    const clear = ask(text, MOST_UNDER_THE_BOX).clear;
    if (clear !== null && isOwn(clear.href)) {
      event.preventDefault();
      navigate(clear.href);
    }
  });

  // (a list that is open when the filter turns on or off, in another tab or by a page that comes back from the cache, is made again: it must not keep a name the filter hides)
  env.spoil?.onChange?.(() => {
    if (state.open) update();
  });
  if (onPage) showPage(env, prepared, ask, status);
  if (input.value.trim() !== "" && doc.activeElement === input) update();
  return { update, close, listbox, status, get result() { return state.result; } };
}

/** The page of the search was opened with no index to read: say so, where the answers would be. */
function showFailure(doc) {
  const loading = doc.getElementById("search-loading");
  if (loading) loading.hidden = true;
  const target = doc.getElementById("search-results");
  if (!target) return;
  target.replaceChildren(element(doc, "p", "note", FAILED_HERE));
}

/** The page of the search: every answer to the words in the address (`?q=`), in the groups of the list under the box, as lists of links. It follows the switch of the spoiler filter, and puts the words back in the box. */
function showPage(env, prepared, ask, status) {
  const { document: doc, window: win, input } = env;
  const target = doc.getElementById("search-results");
  if (!target) return;
  const asked = new URLSearchParams(win.location.search).get("q") ?? "";
  const text = asked.slice(0, MAX_QUERY);
  if (input.value === "") input.value = text;
  const loading = doc.getElementById("search-loading");
  if (loading) loading.hidden = true;
  const draw = () => {
    target.replaceChildren();
    if (text.trim() === "") {
      status.textContent = "";
      return;
    }
    const result = ask(text, MOST_ON_THE_PAGE);
    if (result.total === 0 && result.soon === "" && fold(text).length < MIN_LENGTH) {
      // (a query that is too short is not looked for: it is not said to match nothing, and a letter is offered its list)
      target.append(element(doc, "p", "lead", TOO_SHORT));
      const letter = fold(text);
      if (/^[a-z]$/.test(letter)) {
        const offer = element(doc, "p", "note");
        const link = element(doc, "a", undefined, "Items beginning with " + letter.toUpperCase());
        link.setAttribute("href", "/items/" + letter + "/");
        offer.append(link);
        target.append(offer);
      }
      status.textContent = TOO_SHORT;
      return;
    }
    const said = result.total === 0 ? (result.soon !== "" ? countText(result) : "Nothing matches " + quoted(text) + ".") : result.total + (result.total === 1 ? " result for " : " results for ") + quoted(text) + ".";
    target.append(element(doc, "p", "lead", said));
    for (const group of result.groups) {
      const section = element(doc, "section");
      const heading = element(doc, "h2", undefined, group.label + " (" + group.total + ")");
      heading.id = "sr-" + group.kind;
      section.setAttribute("aria-labelledby", heading.id);
      const list = element(doc, "ul", "plain item-list");
      for (const entry of group.entries) {
        const item = element(doc, "li");
        item.append(answerLink(doc, entry, null));
        list.append(item);
      }
      section.append(heading, list);
      if (group.more > 0) section.append(element(doc, "p", "note", "Showing the best " + group.entries.length + " of " + group.total + ". Add a word to narrow it."));
      target.append(section);
    }
    status.textContent = countText(result);
  };
  draw();
  // the page follows the state of the filter, however it changes (the switch, the storage event of another tab, a page that comes back from the cache: none of the last two makes an event of the checkbox); a filter
  // that cannot say when it changes is followed by its checkbox
  if (typeof env.spoil?.onChange === "function") env.spoil.onChange(draw);
  else doc.getElementById("spoil-toggle")?.addEventListener("change", draw);
}

