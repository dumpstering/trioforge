// Where an item comes from, in the words of the page's Source column, for the rows the browser makes (the optimizer's answers and the steps of the Upgrade section): where it drops, the quest, the vendor,
// a recipe, foraging. A drop is its zones (the item table keeps three), each followed by what the item table says of who drops it there. This module has no rule of its own: the rule (Python's
// `precompute.shards.zone_mobs`, which the Source column of a kit and the page of an item use as well) is decided when the table is made and carried in `source.mobs`, one entry for each zone of
// `source.drops`: the list of the one or two creature names, 1 for "various", 0 for the zone alone. A test runs this module over the whole catalog and holds it to the text of the Source column and of the page
// of an item for every zone.

/** What follows a zone, as the table says it: the names in brackets, "(various)" for 1, nothing for 0 (a table with no `mobs`, as the release of 2026-11-24 has, says the zones alone). */
const mobWords = (entry) => (Array.isArray(entry) ? ` (${entry.join(", ")})` : entry === 1 ? " (various)" : "");

/** What the item table says of where an item comes from, in the order and the words of the page's Source column; "" when it says nothing (or the record is not there). */
export function sourceText(record) {
  const source = record === undefined || record === null ? undefined : record.source;
  if (source === undefined || source === null || typeof source !== "object") return "";
  const more = source.more ?? {};
  const mobs = Array.isArray(source.mobs) ? source.mobs : [];
  const list = (kind, lead, said = (place) => place) =>
    Array.isArray(source[kind]) ? lead + source[kind].map(said).join(", ") + (more[kind] ? ` and ${more[kind]} more` : "") : "";
  return (
    list("drops", "", (zone, n) => zone + mobWords(mobs[n])) || list("quests", "quest: ") || list("sold", "vendor: ") || (source.crafted ? "crafted" : "") || list("forage", "Foraged in ")
  );
}
