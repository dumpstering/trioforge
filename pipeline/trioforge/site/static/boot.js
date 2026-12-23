// Runs in the head, before the page paints, so a remembered theme does not flash the wrong colours first, a visitor who asked not to see the new items does not see them for a moment, and the festive art
// (the weeks of a season, by the visitor's own date) is there from the first frame and moves nothing when the page script starts.
import { applyStoredSeason } from "./season.js";
import { applySpoilFlag, readSpoilFlag } from "./spoil-flag.js";
import { applyStoredTheme, getStorage } from "./theme.js";
import { applyTrioFlag, readTrio } from "./trio-flag.js";

applyStoredTheme(document, getStorage(window));
applySpoilFlag(document, readSpoilFlag(getStorage(window)));
applyTrioFlag(document, readTrio(getStorage(window))); // (a trio the visitor kept: a zone page keeps a line free in each row for the mark of it, so that the mark does not move the page)
applyStoredSeason(document, getStorage(window)); // (in the weeks of a festival, and unless the visitor turned it off: the festive art is drawn from the first frame)

// A trio page keeps room in its choices for the control of the priorities, which the page script draws there. If that script has not drawn it in a few seconds (it failed, or the browser does not run it)
// the room is given up: the stylesheet takes the mark away with the gap. (A script that is only slow draws the control when it comes, in the room the page has.)
setTimeout(() => document.documentElement.setAttribute("data-prio-off", ""), 6000);

// An address with weights in it (`p` or `w`) may be a preset's, whose result the trio page keeps room for from the first paint on (the stylesheet: `data-weights-link`).
if (/[?&][pw]=/.test(location.search)) document.documentElement.setAttribute("data-weights-link", "");
