// The one setting of "my trio": the trio a visitor said is theirs, on a page of a zone or of an item. It is kept in this browser's local storage and nowhere else, as the theme and the spoiler setting are, and read the same way:
// every access guarded, and a browser that refuses storage has no trio until the visitor picks one (it then lasts until the page is closed). It is in no kit link and in no page address; a zone page does ask this site for the
// file of the trio (`/data/<trio>/marks.json`, which names it), and the About page says so.
// The boot script reads it in the head, before the page paints, and marks the page (`data-trio` on the root element): the stylesheet keeps a line free in each row of a zone page that a mark can come to, so that the
// mark does not move the page when it comes, and the code that draws the marks (ui/zone.js, ui/item-use.js) does the rest.
//
// What is kept is the code of the trio, as the address of its page says it ("pal-mnk-ber": three class codes in the order of the site's classes), and nothing else.

export const TRIO_KEY = "trioforge-trio";

/** The code of a trio: three class codes of three small letters each, with a hyphen between. (Which codes are classes is for the page that asks, which has the list.) */
export const TRIO_CODE = /^[a-z]{3}-[a-z]{3}-[a-z]{3}$/;

/** The trio the storage holds, or null: nothing stored, a value that is not a code of a trio, or a store that throws. */
export function readTrio(storage) {
  try {
    const value = storage ? storage.getItem(TRIO_KEY) : null;
    return typeof value === "string" && TRIO_CODE.test(value) ? value : null;
  } catch {
    return null;
  }
}

/** Keep the trio (its code), or forget it for null. A store that refuses is left alone. */
export function writeTrio(storage, code) {
  try {
    if (!storage) return;
    if (code === null) storage.removeItem(TRIO_KEY);
    else if (TRIO_CODE.test(code)) storage.setItem(TRIO_KEY, code);
  } catch {
    // blocked storage: the choice lasts until the page is closed
  }
}

/** Mark the page (or take the mark off): the stylesheet keeps the room of the marks of a trio while `data-trio` is on the root element. */
export function applyTrioFlag(doc, code) {
  const root = doc.documentElement;
  if (code) root.setAttribute("data-trio", "");
  else root.removeAttribute("data-trio");
}

/** The local storage of a window, or null when the browser refuses it. */
export function storageOf(win) {
  try {
    return win.localStorage ?? null;
  } catch {
    return null;
  }
}
