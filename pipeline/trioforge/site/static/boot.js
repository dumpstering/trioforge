// Runs in the head, before the page paints, so a remembered theme does not flash the wrong colours first, and a visitor who asked not to see the new items does not see them for a moment.
import { applySpoilFlag, readSpoilFlag } from "./spoil-flag.js";
import { applyStoredTheme, getStorage } from "./theme.js";

applyStoredTheme(document, getStorage(window));
applySpoilFlag(document, readSpoilFlag(getStorage(window)));

// A trio page keeps room in its choices for the control of the priorities, which the page script draws there. If that script has not drawn it in a few seconds (it failed, or the browser does not run it)
// the room is given up: the stylesheet takes the mark away with the gap. (A script that is only slow draws the control when it comes, in the room the page has.)
setTimeout(() => document.documentElement.setAttribute("data-prio-off", ""), 6000);
