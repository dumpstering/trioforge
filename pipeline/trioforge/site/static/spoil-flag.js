// The one setting of the spoiler filter: whether it is on. It is kept in this browser's local storage and nowhere else (it is never sent, and it is in no address and no kit link), as the theme is,
// and read the same way: every access guarded, and a browser that refuses storage has the filter off until the visitor turns it on (it then lasts until the page is closed).
// The boot script reads it in the head, before the page paints, and marks the page (`data-spoil` on the root element): the stylesheet hides what the build marked as naming or describing a new item
// from that moment, and static/spoil.js, the page script's part, does the rest (the placeholders, the buttons that show an item, the list of the new items that the rows drawn by script need).

export const SPOIL_KEY = "trioforge-spoilers";

/** Is the filter on? Only the stored text "1" says so; a missing value, another value or a store that throws is off. */
export function readSpoilFlag(storage) {
  try {
    return storage ? storage.getItem(SPOIL_KEY) === "1" : false;
  } catch {
    return false;
  }
}

/** What the storage says now, for a page that follows the setting of another tab: on or off, or null when it cannot be read (the page then leaves the filter as it is). */
export function hearSpoilFlag(storage) {
  try {
    return storage ? storage.getItem(SPOIL_KEY) === "1" : null;
  } catch {
    return null;
  }
}

/** Keep the setting: "1" for on, nothing for off. A store that refuses is left alone. */
export function writeSpoilFlag(storage, on) {
  try {
    if (!storage) return;
    if (on) storage.setItem(SPOIL_KEY, "1");
    else storage.removeItem(SPOIL_KEY);
  } catch {
    // blocked storage: the choice lasts until the page is closed
  }
}

/** Mark the page (or take the mark off): the stylesheet hides what is marked as a new item while `data-spoil` is on the root element. */
export function applySpoilFlag(doc, on) {
  const root = doc.documentElement;
  if (on) root.setAttribute("data-spoil", "");
  else {
    root.removeAttribute("data-spoil");
    root.removeAttribute("data-spoil-ready");
  }
}
