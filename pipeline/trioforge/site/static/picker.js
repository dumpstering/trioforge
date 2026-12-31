// The trio picker on the home page: choose three classes, with the chips or by typing them in the search box, and be taken to the page for that trio, or told that it is coming soon.
//
// The chips and the box say one thing in two ways. What is typed is read for the classes it names (`readQuery`) and the chips show them; a chip that is chosen is written into the box.
// The page of the trio is offered when the build made it (the list is `data-live` on the picker, the same list as the links under it), and a trio that is not built is said to be coming
// soon, in words, with no link. A link to a page of the site pasted into the box is not read for classes: if it is the page of a trio of the build (in any order of the classes) the link
// offered is that page with the query and the fragment of the pasted one, so that a shared kit is not lost, and any other address is told to be opened in the address bar. The status line
// is a live region, so it is replaced only when what it says changes; it says nothing while no class is chosen and nothing is amiss (the heading of the picker says to pick three, and the
// stylesheet gives an empty line no room, but leaves it in the page for a screen reader). The picker is hidden in the page until this script runs: a visitor without it has the list of links.
//
// The three cards under the picker (`#entries`, each link marked `data-go`) are the doors of the page. "Best kit for my trio" takes the visitor to the search box; "Upgrade from the gear I own" does the same and
// makes the trio that is picked open at its Upgrade section (`#upgrade`) instead of at its top, and says so under the box; "Look up an item" promises a lookup only where the page has one: it puts the focus in the
// search box of the header when the page has one (another part of the site adds it: it is looked for when the script starts, and nothing here depends on it, and the card, which the build hides when it has no page of the
// items, is shown then), and is otherwise the plain link the build wrote, to the page of the items when the build has it; a build with neither has the card hidden, with the script and without. Without the script the first two
// cards are links to the list of the trios. On a phone the link that the third class makes is a big button kept at the bottom of the window (the stylesheet), and the window is moved to it when the third chip is chosen,
// so that the visitor is pointed at the trio.
// Written for ES2021 and Safari 15.

import { isSafeTarget, trioAddress } from "./canonical.js";
import { ALIASES } from "./classwords.js";

const WANTED = 3;
/** Where the search box of the header is, when the page has one (the header's own, not the box of the picker). */
const HEADER_SEARCH = '.site-header [role="search"] input, .site-header input[type="search"]';
/** The fragment of the trio page that the card "Upgrade from the gear I own" asks for: the id of the Upgrade section. */
const UPGRADE_HASH = "#upgrade";
const UPGRADE_HINT = "Pick three classes: the page of the trio opens at its Upgrade section.";
/** The id of the line under the search box that says what to type (the box is described by it, and by the hint of the card of the Upgrade section when that was used). */
const SEARCH_HINT_ID = "trio-search-hint";
/** The most words that are named as no class in the status, and the most letters of one of them (what is typed is never echoed whole). */
const MOST_UNKNOWN = 3;
const LONGEST_WORD = 12;
/** The fragment of the address that asks for the cursor to be put in the search box (the 404 page links to it). */
const SEARCH_HASH = "#search";
/**
 * The most characters of what is typed that are read, and the `maxlength` of the box (home.html.j2; a test holds the two equal). A link to a shared kit has up to 2,048 characters of kit
 * (input/kitlocation.js) and about 150 of address, so it fits; a paste of megabytes is cut, and costs no more than the limit does.
 */
export const MAX_QUERY_LENGTH = 2500;

/** Words that only join the classes in what a visitor types ("paladin and monk") or lie in an address that was pasted ("/trio/pal-mnk-ber/"): they are passed over, and are no mistake. */
const CONNECTORS = ["and", "or", "plus", "the", "trio"];
/** What is typed that is an address and not classes: it has a scheme and two slashes, or two slashes, or it is a path in the folder of the trios. */
const ADDRESS = /^(?:[a-z][a-z0-9+.-]*:\/\/|\/\/|\/trio\/)/i;
const ADDRESS_TEXT = "This is an address, not classes. Open it in the address bar of your browser.";
const TOO_MANY_TEXT = "A trio has three classes: the first three are used.";
/** The link to the search of the site that is offered for words that are no class, the page it goes to (the form of the header goes there too) and the longest text of the search box (the header's `maxlength`). */
const SEARCH_TEXT = "Search the site instead";
const SEARCH_PATH = "/search/?q=";
const SEARCH_MAX = 200;

/** The words of a query: runs of the letters a to z, in lower case, of the first characters of it that are read. Anything else (spaces, commas, slashes, hyphens, digits, marks, letters of other alphabets) separates words. */
function wordsOf(query) {
  return typeof query === "string" ? query.slice(0, MAX_QUERY_LENGTH).split(/[^A-Za-z]+/).filter(Boolean).map((word) => word.toLowerCase()) : [];
}

/**
 * The classes a query names. `classes` are the classes of the site, `{code, name}` each ("PAL", "Paladin"; "SHD", "Shadow Knight"). A class is named by its code or by its name, in any
 * case, in any order, with anything between the words; a name of two words may be written as two, or as one. Returns the codes in the order they were named, each once (`codes`), the
 * words that name no class (`unknown`) and the unfinished end of the query (`partial`, "" if there is none): the last word when it begins a name or a joining word, or the last two words
 * when the first is the first word of a name of two words and the second begins its second ("shadow k"). `partialClass` says whether that end begins a class (and not a joining word).
 *
 * `aliases` (classwords.js: a word and the code of the class it names, in lower case) adds the short names and nicknames to the words that name a class; of a code that is not among `classes` it reads none. `options.prefixes`
 * lets a word that is the start of the name (or code, or nickname) of one class and of no other, with at least three letters, name that class ("necr", "pala"); it does not apply to the word still being typed, which stays
 * a start. `options.final` is for a reader that has the whole query and not one being typed (the search of the site): the last word is read as any other, so a start that names one class names it, and no word is left "unfinished":
 * what names no class is unknown. With no aliases and no options the reading is the one every test of the picker was written for.
 */
export function readQuery(query, classes, aliases = null, options = {}) {
  const prefixes = options.prefixes === true;
  const final = options.final === true;
  const byWord = new Map(); // a code, a name of one word, or a name of two words written as one: "pal", "paladin", "shadowknight"; and a nickname
  const byPair = new Map(); // a name of two words: "shadow knight"
  const secondOf = new Map(); // the first word of a name of two words, and its second: "shadow", "knight"
  const firstOf = new Map(); // the first word of a name of two words, and the code of the class: "shadow", "SHD"
  const begins = []; // what a word being typed may be the start of, besides a joining word
  const known = new Set();
  for (const { code, name } of Array.isArray(classes) ? classes : []) {
    known.add(code);
    byWord.set(code.toLowerCase(), code);
    begins.push(code.toLowerCase());
    const parts = wordsOf(name);
    if (parts.length === 1) {
      byWord.set(parts[0], code);
    } else if (parts.length === 2) {
      byPair.set(parts.join(" "), code);
      byWord.set(parts.join(""), code);
      secondOf.set(parts[0], parts[1]);
      firstOf.set(parts[0], code);
    }
    if (parts.length > 0) begins.push(parts[0], parts.join(""));
  }
  if (aliases !== null && typeof aliases === "object") {
    for (const [word, code] of Object.entries(aliases)) {
      if (!known.has(code)) continue;
      byWord.set(word, code);
      begins.push(word);
    }
  }
  /** The one class that a word of at least three letters is the start of, among every word that names a class, or undefined when it is the start of none or of two. */
  const startOf = (word) => {
    if (!prefixes || word.length < 3) return undefined;
    let found;
    for (const [key, code] of byWord) {
      if (!key.startsWith(word)) continue;
      if (found !== undefined && found !== code) return undefined;
      found = code;
    }
    return found;
  };
  const words = wordsOf(query);
  const codes = [];
  const unknown = [];
  let partial = "";
  let partialClass = false;
  const add = (code) => {
    if (!codes.includes(code)) codes.push(code);
  };
  for (let at = 0; at < words.length; at += 1) {
    const word = words[at];
    const pair = at + 1 < words.length ? byPair.get(word + " " + words[at + 1]) : undefined;
    const code = pair !== undefined ? pair : byWord.get(word);
    const last = at === words.length - 1;
    if (code !== undefined) {
      if (pair !== undefined) at += 1;
      add(code);
    } else if (CONNECTORS.includes(word)) {
      continue;
    } else if (final && at === words.length - 2 && secondOf.has(word) && secondOf.get(word).startsWith(words[at + 1])) {
      add(firstOf.get(word)); // ("shadow knig": the name of two words, with the start of its second)
      at += 1;
    } else if (final && firstOf.has(word)) {
      add(firstOf.get(word)); // ("shadow": the first word of the name of a class that has two, when no second word of it follows)
    } else if ((!last || final) && !firstOf.has(word) && startOf(word) !== undefined) {
      add(startOf(word));
    } else if (last && !final && begins.some((key) => key.startsWith(word))) {
      partial = word;
      partialClass = true;
    } else if (last && CONNECTORS.some((joiner) => joiner.startsWith(word))) {
      partial = word;
    } else if (!final && at === words.length - 2 && secondOf.has(word) && secondOf.get(word).startsWith(words[at + 1])) {
      partial = word + " " + words[at + 1];
      partialClass = true;
      at += 1;
    } else {
      unknown.push(word);
    }
  }
  return { codes, unknown, partial, partialClass };
}

/** What is said of the words of the query that name no class: at most three, each cut short. */
function unknownText(words) {
  const shown = words.slice(0, MOST_UNKNOWN).map((word) => word.slice(0, LONGEST_WORD));
  return (shown.length === 1 ? "Not a class: " : "Not classes: ") + shown.join(", ") + ".";
}

/**
 * What is typed as an address, or null when it is not one. `{same: true, pathname, search, hash}` for an address of this site (the pieces as the address parser gives them: the query and
 * the fragment are not looked at), `{same: false}` for any other (another site, a scheme that is not a web page's, or an address that cannot be read).
 */
function addressOf(text, win) {
  const typed = text.trim();
  if (!ADDRESS.test(typed)) return null;
  try {
    const url = new URL(typed, win.location.href);
    return url.origin === win.location.origin ? { same: true, pathname: url.pathname, search: url.search, hash: url.hash } : { same: false };
  } catch {
    return { same: false };
  }
}

/**
 * Start the picker of the home page. `options.navigate` is what opens an address (the window's `location.assign` by default) and `options.trioAddress` what makes the address of the
 * page of a trio from a pasted link (canonical.js by default); tests give others, and what the second gives is checked again before it is offered. A page with no picker is left alone, and
 * so is the picker of a page with no search box (the chips alone are the picker then).
 */
export function initPicker(doc, options = {}) {
  const picker = doc.getElementById("picker");
  const status = doc.getElementById("picker-status");
  if (!picker || !status) return;
  const search = doc.getElementById("trio-search");
  const win = doc.defaultView;
  const navigate = options.navigate ?? ((href) => win.location.assign(href));
  const locate = options.trioAddress ?? trioAddress;
  const boxes = [...picker.querySelectorAll('input[type="checkbox"]')];
  const aliases = options.aliases === undefined ? ALIASES : options.aliases;
  const live = new Set((picker.dataset.live ?? "").split(" ").filter(Boolean));
  const built = [...live];
  const nameOf = (box) => doc.querySelector('label[for="' + box.id + '"]').textContent.trim();
  const classes = boxes.map((box) => ({ code: box.value, name: nameOf(box) }));
  let goal = "best"; // what the visitor wants of the trio: "best" (its page) or "upgrade" (its page at the Upgrade section)

  // What the status line says now, as a key: the status is a live region, which a screen reader says again whenever it is replaced, so it is replaced only when this changes.
  const keyOf = (href, text, note, more) => JSON.stringify([href, text, note, more]);
  let shown = keyOf(null, status.textContent, "", null); // (the words the page was written with)
  /** `more` is the address of the search of the site, offered after the words when what was typed names no class at all (the link comes last, and Enter follows the first link there is). */
  const say = (text, href, note, more = null) => {
    const key = keyOf(href, text, note, more);
    if (key === shown) return;
    shown = key;
    status.replaceChildren();
    status.classList.toggle("has-link", href !== null); // (only the link is kept at the bottom of a phone's window: the stylesheet)
    if (href === null) {
      const words = (text + note).trim();
      if (words !== "") status.append(doc.createTextNode(words));
    } else {
      const link = doc.createElement("a");
      link.setAttribute("href", href);
      link.textContent = text;
      status.append(link);
      if (note !== "") status.append(doc.createTextNode(note));
    }
    if (more !== null) {
      const search = doc.createElement("a");
      search.setAttribute("href", more);
      search.textContent = SEARCH_TEXT;
      status.append(doc.createTextNode(" "), search);
    }
  };

  /** Show the state of the chips in the status line. `extra.read` is what the box said, when it is what changed, `extra.target` the address that a pasted link gave, and `extra.address` that the box holds an address that is not the page of a trio. */
  const update = (extra = {}) => {
    const chosen = boxes.filter((box) => box.checked);
    for (const box of boxes) box.disabled = !box.checked && chosen.length >= WANTED;
    if (extra.address === true) {
      say(ADDRESS_TEXT, null, "");
      return;
    }
    const read = extra.read;
    const notes = [];
    if (read !== undefined && (read.codes.length > WANTED || (read.codes.length >= WANTED && read.partialClass))) notes.push(TOO_MANY_TEXT);
    if (read !== undefined && read.unknown.length > 0) notes.push(unknownText(read.unknown));
    const note = notes.length > 0 ? " " + notes.join(" ") : "";
    if (chosen.length < WANTED) {
      const more = WANTED - chosen.length;
      // what names no class at all may be an item, a zone or a creature: the search of the site is offered (with what was typed, when it is as short as the box of the search takes)
      const typed = search ? search.value.trim() : "";
      const offer = read !== undefined && read.codes.length === 0 && read.unknown.length > 0 && typed.length <= SEARCH_MAX ? SEARCH_PATH + encodeURIComponent(typed) : null;
      say(more === WANTED ? "" : "Pick " + more + " more class" + (more === 1 ? "." : "es."), null, note, offer);
      return;
    }
    // the boxes are in class-id order, which is the order of a trio's address and name
    const slug = chosen.map((box) => box.value.toLowerCase()).join("-");
    const name = chosen.map(nameOf).join(" / ");
    if (live.has(slug)) {
      const upgrade = goal === "upgrade" && extra.target === undefined;
      const had = status.querySelector("a") !== null;
      say("Open " + name + (upgrade ? ": upgrade from your gear" : ": best gear"), extra.target ?? "/trio/" + slug + "/" + (upgrade ? UPGRADE_HASH : ""), note);
      if (extra.fromChip === true && typeof status.scrollIntoView === "function") status.scrollIntoView({ block: "nearest" }); // (the link the third class made is in the window)
      // the link of what is typed is kept at the bottom of a phone's window, where the search box may stand: the box is moved up out from under it, once, as far as the room that the window keeps (the stylesheet)
      else if (!had && extra.read !== undefined && search && typeof search.scrollIntoView === "function") search.scrollIntoView({ block: "nearest" });
    }
    else say(name + ": coming soon. There is no page for this trio yet.", null, note);
  };

  /** The page of the trio that what is typed names when its last word is finished as it begins ("mnk ber pala"), or null when it names no three classes or no page that is built. */
  const finishedAddress = (typed) => {
    const read = readQuery(typed.slice(0, MAX_QUERY_LENGTH), classes, aliases, { prefixes: true, final: true });
    if (read.unknown.length > 0 || read.codes.length < WANTED) return null;
    const slug = classes.map((one) => one.code).filter((code) => read.codes.slice(0, WANTED).includes(code)).map((code) => code.toLowerCase()).join("-");
    return live.has(slug) ? "/trio/" + slug + "/" : null;
  };

  /** Choose the chips of these codes and no others. */
  const choose = (codes) => {
    for (const box of boxes) box.checked = codes.includes(box.value);
  };

  /** Write what the chips say into the box, in the codes it reads. */
  const writeBox = () => {
    if (search) search.value = boxes.filter((box) => box.checked).map((box) => box.value.toLowerCase()).join(" ");
  };

  for (const box of boxes) {
    box.addEventListener("change", () => {
      update({ fromChip: true });
      writeBox();
    });
  }
  if (search) {
    search.addEventListener("input", () => {
      const typed = search.value.slice(0, MAX_QUERY_LENGTH);
      const address = addressOf(typed, win);
      if (address !== null) {
        // a link: the page of a trio of the build is offered with the query and the fragment it came with (a shared kit is in them), and nothing else is read for classes
        const target = address.same ? locate(address, built) : null;
        if (target !== null && isSafeTarget(target, built)) {
          choose(target.slice("/trio/".length, "/trio/".length + 11).split("-").map((code) => code.toUpperCase()));
          update({ target });
        } else {
          choose([]);
          update({ address: true });
        }
        return;
      }
      const read = readQuery(typed, classes, aliases, { prefixes: true });
      choose(read.codes.slice(0, WANTED));
      update({ read });
    });
    search.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" || event.isComposing) return;
      const link = status.querySelector("a");
      // the word still being typed is finished by Enter: "mnk ber pala" is the three classes it starts to name, when one page is built for them
      const finished = link === null ? finishedAddress(search.value) : null;
      if (link === null && finished === null) return;
      event.preventDefault();
      navigate(link === null ? finished : link.getAttribute("href"));
    });
  }
  // the cards under the picker
  const hint = doc.createElement("p");
  hint.id = "picker-goal";
  hint.className = "note picker-goal";
  hint.hidden = true;
  if (search) search.closest(".control")?.after(hint);
  const wish = (next) => {
    goal = next;
    hint.textContent = next === "upgrade" ? UPGRADE_HINT : "";
    hint.hidden = next !== "upgrade";
    if (search) search.setAttribute("aria-describedby", next === "upgrade" ? SEARCH_HINT_ID + " " + hint.id : SEARCH_HINT_ID); // (the box has the focus: a screen reader says what the card asked for with it)
    update();
  };
  for (const link of doc.querySelectorAll("#entries a[data-go]")) {
    const go = link.getAttribute("data-go");
    if (go === "search") {
      const item = link.closest("li");
      if (item !== null && doc.querySelector(HEADER_SEARCH) !== null) item.hidden = false; // (a search box is a lookup: the card that points at it is shown, whatever the build has of a page of items)
      link.addEventListener("click", (event) => {
        const box = doc.querySelector(HEADER_SEARCH);
        if (box === null || typeof box.focus !== "function") return; // (no search in the header: the link the build wrote is followed, or the card is hidden)
        event.preventDefault();
        box.focus();
        if (typeof box.scrollIntoView === "function") box.scrollIntoView({ block: "center" });
      });
      continue;
    }
    link.setAttribute("href", "#picker");
    link.addEventListener("click", (event) => {
      event.preventDefault();
      wish(go === "upgrade" ? "upgrade" : "best");
      if (typeof picker.scrollIntoView === "function") picker.scrollIntoView({ block: "start" });
      (search ?? picker.querySelector("input"))?.focus();
    });
  }
  picker.hidden = false;
  update();
  writeBox(); // (a browser may have put the chips back as they were before the visitor went away and came back)
  if (search && win && win.location.hash === SEARCH_HASH) search.focus();
}
