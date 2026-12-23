// The state of the trio finder and its address: what a query asks for, the query that says a state, and that the two are one thing. A view of the finder is shared by its address.

import { describe, expect, it } from "vitest";
import { addressQuery, isDefault, readQuery, writeQuery } from "../pipeline/trioforge/site/static/ui/finder-state.js";

const known = {
  filters: ["heal-500", "haste-40", "slow-60", "mez", "feign"],
  classes: ["WAR", "CLR", "PAL", "SHD", "SHM", "NEC", "BER"],
  sorts: ["name", "tank-hp", "tank-ac"],
};

describe("readQuery", () => {
  it("is the default state for an address with no query, or one that is not text", () => {
    for (const search of ["", "?", "?utm_source=x", undefined, null, 3]) expect(readQuery(search, known), String(search)).toEqual({ need: [], has: [], sort: "name" });
  });

  it("reads the filters, the classes and the order, each in the order the lists give them", () => {
    expect(readQuery("?need=feign,slow-60,heal-500&has=shm,clr&sort=tank-ac", known)).toEqual({ need: ["heal-500", "slow-60", "feign"], has: ["CLR", "SHM"], sort: "tank-ac" });
  });

  it("keeps each word once and drops the ones nobody knows, in either case for a class", () => {
    expect(readQuery("?need=mez,mez,nothing,,%20feign&has=SHD,shd,xyz,war", known)).toEqual({ need: ["mez", "feign"], has: ["WAR", "SHD"], sort: "name" });
    expect(readQuery("?sort=nothing", known).sort).toBe("name");
    expect(readQuery("?sort=name&sort=tank-hp", known).sort).toBe("name"); // (the first key counts)
  });

  it("does not take a word that cannot be one, or a list that is absurdly long", () => {
    expect(readQuery(`?need=${"mez,".repeat(200)}`, known).need).toEqual([]);
    expect(readQuery("?need=%3Cscript%3E,mez", known).need).toEqual(["mez"]);
  });
});

describe("writeQuery", () => {
  it("is empty for the default state, and writes the keys in the order need, has, sort with the classes in lower case", () => {
    expect(writeQuery({ need: [], has: [], sort: "name" }, known)).toBe("");
    expect(writeQuery({ need: ["slow-60", "heal-500"], has: ["SHM", "CLR"], sort: "tank-hp" }, known)).toBe("?need=heal-500,slow-60&has=clr,shm&sort=tank-hp");
    expect(writeQuery({ need: [], has: [], sort: "tank-ac" }, known)).toBe("?sort=tank-ac");
  });

  it("writes only what is known", () => {
    expect(writeQuery({ need: ["nothing", "mez"], has: ["XYZ"], sort: "nothing" }, known)).toBe("?need=mez");
  });
});

describe("a state and its address", () => {
  const states = [];
  for (const need of [[], ["mez"], ["heal-500", "feign"], known.filters]) {
    for (const has of [[], ["CLR"], ["WAR", "SHD", "BER"]]) {
      for (const sort of known.sorts) states.push({ need, has, sort });
    }
  }

  it("round-trip: what is written is read back as the same state", () => {
    for (const state of states) expect(readQuery(writeQuery(state, known), known), JSON.stringify(state)).toEqual(state);
  });

  it("round-trip the other way: a query that was read is written as one spelling, and that spelling is stable", () => {
    for (const query of ["?has=shm,clr&need=feign,mez", "?sort=tank-hp&need=heal-500", "?need=mez&has=CLR&utm=x", "?need=feign,feign,mez"]) {
      const once = writeQuery(readQuery(query, known), known);
      expect(writeQuery(readQuery(once, known), known), query).toBe(once);
    }
    expect(writeQuery(readQuery("?has=shm,clr&need=feign,mez", known), known)).toBe("?need=mez,feign&has=clr,shm");
  });

  it("knows the state a page opens on", () => {
    expect(isDefault({ need: [], has: [], sort: "name" }, known)).toBe(true);
    expect(isDefault({ need: ["mez"], has: [], sort: "name" }, known)).toBe(false);
    expect(isDefault({ need: [], has: ["CLR"], sort: "name" }, known)).toBe(false);
    expect(isDefault({ need: [], has: [], sort: "tank-hp" }, known)).toBe(false);
  });
});

describe("addressQuery: the finder's keys and the rest of the address", () => {
  const state = { need: ["feign"], has: ["SHM"], sort: "tank-hp" };

  it("writes the three keys first and keeps every other key as it was, in its order and its spelling", () => {
    expect(addressQuery("?utm_source=x&need=mez&k=1&sort=tank-ac&has=clr&q=a%20b", state, known)).toBe("?need=feign&has=shm&sort=tank-hp&utm_source=x&k=1&q=a%20b");
  });

  it("is the finder's query alone when the address has nothing else, and the rest alone when nothing is chosen", () => {
    expect(addressQuery("", state, known)).toBe("?need=feign&has=shm&sort=tank-hp");
    expect(addressQuery("?need=mez&utm_source=x", { need: [], has: [], sort: "name" }, known)).toBe("?utm_source=x");
    expect(addressQuery("?need=mez", { need: [], has: [], sort: "name" }, known)).toBe("");
  });

  it("is stable: what it writes it writes again, and the finder reads the same state back", () => {
    const once = addressQuery("?a=1&need=mez", state, known);
    expect(addressQuery(once, state, known)).toBe(once);
    expect(readQuery(once, known)).toEqual(state);
  });

  it("does not take a key that only starts like one of its own", () => {
    expect(addressQuery("?needle=1&hash=2&sorted=3", { need: [], has: [], sort: "name" }, known)).toBe("?needle=1&hash=2&sorted=3");
  });
});
