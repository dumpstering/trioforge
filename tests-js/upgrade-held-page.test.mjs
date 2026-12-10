// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// An item on the owned list that the held list keeps out of every kit (the service names it in `held` with Equip now): its row says why it counts for nothing, in words that are on the page and are read by a
// screen reader. The list is the visitor's and does not change (the item stays on it, and is still sent), and the note is no part of what the request is made from. Every name is invented.

import { afterEach, describe, expect, it, vi } from "vitest";
import { $, $$ } from "./upgrade-helpers.mjs";
import { addByName, equipStep, kitOf, mountAnswer, pathStep } from "./upgrade-answer-helpers.mjs";

afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

const NOTE = "held until its numbers in the new expansion are known";
const SIGNET = "w80301"; // Tarn Signet
const BRACER = "w80302"; // Quillmark Bracer
const rows = () => $$("#upgrade-owned > li");
const notes = () => rows().map((li) => li.querySelector(".owned-held")?.textContent ?? null);
const sent = (t, count) => vi.waitFor(() => expect(t.engine.runs).toHaveLength(count), { timeout: 5000, interval: 5 });

/** The section with a Tarn Signet owned and its request on the way. */
async function started() {
  const t = mountAnswer({ pauseMs: 0 });
  addByName("tarn signet", "4");
  await sent(t, 1);
  return t;
}

describe("the owned list", () => {
  it("says on the row of a left-out item why it counts for nothing, in the words of the page, and on that row only", async () => {
    const t = await started();
    t.engine.runs[0].onStep({ ...equipStep(), held: [SIGNET] });
    expect(notes()).toEqual([NOTE]);
    const row = rows()[0];
    expect(row.querySelector(".owned-held").closest(".owned-text"), "in the words of the row, next to the name and the tier").not.toBeNull();
    expect(row.textContent).toContain(NOTE);
    for (let node = row.querySelector(".owned-held"); node !== null && node !== document.body; node = node.parentElement) {
      expect(node.hidden).toBe(false);
      expect(node.getAttribute("aria-hidden")).toBeNull();
      expect(node.getAttribute("role")).not.toBe("presentation");
    }
    addByName("quillmark bracer", "0");
    await sent(t, 2);
    expect(notes(), "the row of an item that is not held has no note, and the held row keeps its own (the rows are by name: the bracer first)").toEqual([null, NOTE]);
  });

  it("is the visitor's list still: the item stays on it and is still sent, and the note is not a change of the list", async () => {
    const t = await started();
    const changed = vi.fn();
    t.gear.onChange(changed);
    t.engine.runs[0].onStep({ ...equipStep(), held: [SIGNET] });
    expect(changed).not.toHaveBeenCalled();
    expect(t.gear.owned().map((entry) => `${entry.key}@${entry.tier}`)).toEqual([`${SIGNET}@4`]);
    expect(t.gear.toOwnedPairs()).toEqual([[`${SIGNET}@4`, 1]]);
    await Promise.resolve();
    expect(t.engine.runs, "no new request follows the note").toHaveLength(1);
  });

  it("takes the note off when an answer names nothing (a service with nothing to leave out, or an older one), and puts it back when it names the item again", async () => {
    const t = await started();
    t.engine.runs[0].onStep({ ...equipStep(), held: [SIGNET] });
    expect(notes()).toEqual([NOTE]);
    t.engine.runs[0].onStep({ ...equipStep() });
    expect(notes()).toEqual([null]);
    expect(rows()[0].textContent, "no space is left behind by a note that went").not.toMatch(/ {2}|\s$/);
    t.engine.runs[0].onStep({ ...equipStep(), held: [SIGNET] });
    t.engine.runs[0].onStep({ ...equipStep(), held: [SIGNET] });
    expect(notes(), "the same answer twice is one note").toEqual([NOTE]);
    expect($$(".owned-held")).toHaveLength(1);
  });

  it("keeps the note on a row that is drawn again (an item added, the list read again), and gives it to a row of the same item at another tier", async () => {
    const t = await started();
    t.engine.runs[0].onStep({ ...equipStep(), held: [SIGNET] });
    addByName("tarn signet", "0"); // (the same item at another tier is another row)
    await sent(t, 2);
    expect(rows()).toHaveLength(2);
    expect(notes()).toEqual([NOTE, NOTE]);
  });

  it("says it once to a screen reader when the held items change, and says nothing when they are as they were", async () => {
    const t = await started();
    t.engine.runs[0].onStep({ ...equipStep(), held: [SIGNET] });
    expect(t.said.filter((text) => text.includes(NOTE))).toEqual([`1 item on your list is ${NOTE}.`]);
    t.engine.runs[0].onStep({ ...equipStep(), held: [SIGNET] });
    expect(t.said.filter((text) => text.includes(NOTE))).toHaveLength(1);
    addByName("quillmark bracer", "0");
    await sent(t, 2);
    t.engine.runs[1].onStep({ ...equipStep(), held: [SIGNET, BRACER] });
    expect(t.said.filter((text) => text.includes(NOTE)).at(-1)).toBe(`2 items on your list are ${NOTE}.`);
  });

  it("ignores what is not a list of keys, and a key that is not on the list", async () => {
    const t = await started();
    for (const held of ["w80301", [1], null, { 0: SIGNET }, [BRACER]]) {
      t.engine.runs[0].onStep({ ...equipStep(), held });
      expect(notes(), JSON.stringify(held)).toEqual([null]);
    }
  });

  it("counts for nothing in what Equip now shows: the kit the service gave is drawn as it is, and the held item is in none of its places", async () => {
    const t = await started();
    t.engine.runs[0].onStep({ ...equipStep({ kit: kitOf() }), held: [SIGNET] });
    expect($$("#upgrade-equip tbody tr .owned-name")).toHaveLength(0);
    t.engine.runs[0].onStep(pathStep(1, { ident: `${BRACER}@4`, gain: 10 }));
    expect(notes()).toEqual([NOTE]);
  });
});
