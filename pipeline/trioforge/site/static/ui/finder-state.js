// The state of the trio finder and its address. Pure: no page, no network.
//
// The state is what the visitor chose: `need` (the keys of the filters that are on), `has` (the codes of the classes the trio must contain) and `sort` (the key of the order). It lives in the query of the
// address, so that a view can be shared:
//
//   /trios/?need=slow-60,heal-500&has=SHM&sort=tank-hp
//
// `readQuery` takes a query and the lists of what exists (the keys of the filters, the codes of the classes, the keys of the orders) and keeps only what is known, once each, in the order of those
// lists; `writeQuery` is its inverse, so that a state written and read again is the same state, and a query that was read is written back as one spelling only (the first order is the name and is not
// written). An address with anything else in it is kept as it is, apart from these three keys, which the finder writes first (`addressQuery`).

export const KEYS = Object.freeze({ need: "need", has: "has", sort: "sort" });

const WORD = /^[a-z0-9-]{1,12}$/;
const CODE = /^[A-Za-z]{3}$/;

function listOf(value, accept, order) {
  if (typeof value !== "string" || value.length > 400) return [];
  const asked = new Set();
  for (const part of value.split(",")) {
    const word = accept(part.trim());
    if (word !== null) asked.add(word);
  }
  return order.filter((word) => asked.has(word));
}

/**
 * The state a query asks for. `known` is {filters: [keys], classes: [codes in the order of the classes], sorts: [keys]}; the first sort is the default. A query that is not text, that holds a key
 * twice (the first one counts) or that holds words nobody knows gives the state of what is known and nothing more.
 */
export function readQuery(search, known) {
  const params = new URLSearchParams(typeof search === "string" ? search : "");
  const need = listOf(params.get(KEYS.need), (word) => (WORD.test(word) ? word : null), known.filters);
  const has = listOf(params.get(KEYS.has), (word) => (CODE.test(word) ? word.toUpperCase() : null), known.classes);
  const sort = known.sorts.includes(params.get(KEYS.sort)) ? params.get(KEYS.sort) : known.sorts[0];
  return { need, has, sort };
}

/** The query that says a state ("" when it is the state of a page with nothing chosen): the keys in the order need, has, sort; words joined by commas, classes in lower case; the first sort not written. */
export function writeQuery(state, known) {
  const parts = [];
  const need = known.filters.filter((key) => state.need.includes(key));
  const has = known.classes.filter((code) => state.has.includes(code));
  if (need.length > 0) parts.push(`${KEYS.need}=${need.join(",")}`);
  if (has.length > 0) parts.push(`${KEYS.has}=${has.map((code) => code.toLowerCase()).join(",")}`);
  if (state.sort !== known.sorts[0] && known.sorts.includes(state.sort)) parts.push(`${KEYS.sort}=${state.sort}`);
  return parts.length === 0 ? "" : `?${parts.join("&")}`;
}

/**
 * The query of the address for a state: the finder's three keys (`writeQuery`), then every other part of the query that `search` has, as it was written (a key that only starts like one of ours,
 * `needle` or `sorted`, is another key). "" when there is nothing to write.
 */
export function addressQuery(search, state, known) {
  const mine = writeQuery(state, known).replace(/^\?/, "");
  const rest = String(search ?? "")
    .replace(/^\?/, "")
    .split("&")
    .filter((part) => part !== "" && !/^(?:need|has|sort)(?:=|$)/.test(part));
  const parts = [...(mine === "" ? [] : [mine]), ...rest];
  return parts.length === 0 ? "" : `?${parts.join("&")}`;
}

/** Whether a state is the one a page opens on (nothing chosen, the first order). */
export function isDefault(state, known) {
  return state.need.length === 0 && state.has.length === 0 && state.sort === known.sorts[0];
}
