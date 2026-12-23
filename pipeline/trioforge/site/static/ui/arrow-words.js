// What the Upgrade section and the list of motes say of the assumed arrow of a bow's shot, where the arrow has the tier of the bow (the rule `archery.arrow` says `bow`; view.py ARROW_UPGRADE_NOTE,
// ARROW_FRAGMENT_NOTE and ARROW_MOTE_NOTE, which a test holds these words to). The page gives the arrow as data of its weapons section: `data-arrow` is "name|damage damage ..." (the damage at +0, +1 and so on up to
// the top tier of the world); an arrow that is counted at +0 at every tier is one number, and has none of these words.

const UPGRADE_NOTE = "The shot counts a {name} at the tier of your bow. If your arrow is lower, the shot is weaker than shown (at +{top}: {high} damage against {low} for an arrow at +0).";
const FRAGMENT_NOTE = "The arrow needs its own Void Fragment for the last tier; at +{below} it has {before} damage and not {after}.";
const MOTE_NOTE = "A step on the bow counts the arrow at the bow's new tier. The arrow is an item of its own: bring it up with the bow. Its motes are not in this list.";

/** The arrow of the page, `{name, table}` (the damage at each tier, from +0), or null where the page names none or counts it at +0 at every tier. */
export function arrowOf(doc) {
  const [name, damages] = (doc.getElementById("weapons")?.dataset.arrow ?? "").split("|");
  const table = (damages ?? "").split(" ").map(Number);
  return table.length > 1 && table.every(Number.isInteger) ? { name, table } : null;
}

/** The sentences of the Upgrade section about the arrow (the second only where the last tier is a step of its own, past the motes, and the arrow gains from it), each after a space; "" for no arrow. `moteTop` is the highest tier a mote reaches. */
export function upgradeArrowWords(arrow, moteTop) {
  if (arrow === null) return "";
  const { name, table } = arrow;
  const top = table.length - 1;
  const lead = UPGRADE_NOTE.replace("{name}", () => name).replace("{top}", () => String(top)).replace("{high}", () => String(table[top])).replace("{low}", () => String(table[0]));
  if (top <= moteTop || table[top] === table[moteTop]) return lead;
  return `${lead} ${FRAGMENT_NOTE.replace("{below}", () => String(moteTop)).replace("{before}", () => String(table[moteTop])).replace("{after}", () => String(table[top]))}`;
}

/** The line of the list of motes about the arrow, for a kit that shoots a bow: "" for no arrow. */
export function moteArrowWords(arrow) {
  return arrow === null ? "" : MOTE_NOTE;
}
