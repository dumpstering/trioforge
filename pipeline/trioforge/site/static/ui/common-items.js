// The items the best kits of a trio's builds have in common (the section "Shared by the builds" of the trio page). Pure: no page, no network. It reads the shard the page already has.
//
// For the race and tier asked, every role the shard has a kit for at that race and tier is compared, each by its best weapon setup (the page's own pick: `shard.bestSetup`, the
// highest kit value and the earlier setup on a tie). An item is counted once for a role however many places it fills in that role's kit. It is in `every` when all the roles wear it, and in
// `most` when more than half of them do but not all. With fewer than two roles there is nothing to compare, and with two there is no "most".
//
// Each entry: `item` (the shard's own item), `place` (the place of the kit, in the page's order of places, that most of the roles that wear it put it in: the first place a role fills counts, once for
// the role, and the two places of a pair, the Ears, the Wrists, the Fingers and the Any slots, count as one kind: two builds that wear a cord on the wrist, one in each place, and one that wears it on the arms
// make it a wrist item; the kind that most of them use is chosen first, then the place most used in it; the earlier place when two are used as often), `elsewhere` (the other places some of those roles put it in, each as `[place, [roles]]`, in the page's order of places: an item that most builds wear on the
// wrist and one build wears on the arms is a wrist item that one build puts on the arms), `copies` (how many places it fills in each role that wears it, when that is the same for all of them; else 1) and `missing`
// (the roles that do not wear it, in the shard's order of roles). Entries are in order of place, then name.

/** The second place of each pair of places of the kit, and the first of it: the page calls them Ear 1 and Ear 2, Wrist 1 and Wrist 2, Finger 1 and Finger 2, Any slot 1 and Any slot 2 (a test holds this to the kit table). */
export const PAIRED_PLACES = new Map([[3, 2], [9, 8], [12, 11], [19, 18]]);
const kindOf = (place) => PAIRED_PLACES.get(place) ?? place;

export function commonItems(shard, race, tier) {
  const roles = [...shard.roles].filter((role) => shard.has(race, role, tier));
  const wearing = new Map(); // item key -> { item, first, worn: role -> the places it fills in that role's kit }
  for (const role of roles) {
    shard.scenario(race, role, tier, shard.bestSetup(race, role, tier)).kit.forEach((item, place) => {
      if (!item) return;
      const entry = wearing.get(item.key) ?? { item, first: new Map(), worn: new Map() };
      if (!entry.first.has(role)) entry.first.set(role, place);
      entry.worn.set(role, (entry.worn.get(role) ?? 0) + 1);
      wearing.set(item.key, entry);
    });
  }
  const found = { roles, every: [], most: [] };
  if (roles.length < 2) return found;
  for (const { item, first, worn } of wearing.values()) {
    const group = worn.size === roles.length ? found.every : worn.size * 2 > roles.length ? found.most : null;
    if (group === null) continue;
    const used = new Map(); // place -> the roles that put the item there first
    for (const role of roles) {
      if (!first.has(role)) continue;
      const place = first.get(role);
      used.set(place, [...(used.get(place) ?? []), role]);
    }
    const kinds = new Map(); // kind of place -> how many roles put the item there first
    for (const [place, by] of used) kinds.set(kindOf(place), (kinds.get(kindOf(place)) ?? 0) + by.length);
    const kind = [...kinds].sort((a, b) => b[1] - a[1] || a[0] - b[0])[0][0];
    const ranked = [...used].sort((a, b) => Number(kindOf(b[0]) === kind) - Number(kindOf(a[0]) === kind) || b[1].length - a[1].length || a[0] - b[0]);
    const copies = new Set(worn.values());
    group.push({
      item,
      place: ranked[0][0],
      elsewhere: ranked.slice(1).sort((a, b) => a[0] - b[0]),
      copies: copies.size === 1 ? [...copies][0] : 1,
      missing: roles.filter((role) => !worn.has(role)),
    });
  }
  const order = (a, b) => a.place - b.place || (a.item.name < b.item.name ? -1 : a.item.name > b.item.name ? 1 : 0);
  found.every.sort(order);
  found.most.sort(order);
  return found;
}
