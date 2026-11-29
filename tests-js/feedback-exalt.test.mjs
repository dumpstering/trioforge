// @vitest-environment jsdom
// @vitest-environment-options {"url": "https://trioforge.test/trio/pal-mnk-ber/"}
//
// Two refusals of the section Effects to exalt that players asked about, said in plain words (static/ui/exalt.js), run on the page and the files of the fixture of tests-js/exalt.test.mjs
// with two effects added to them:
//
//   * a Resonance (a focus that makes a bard's instrument songs stronger) with no room, "taken": every item that could carry it carries a better effect, and a shield or an off-hand item worn in
//     an Any place could carry the Resonance;
//   * a focus for lasting damage (Burning Affliction) that lost its place to a focus for direct damage (Improved Damage): one damage focus of a type counts, and the direct-damage one scored higher.
//
// What reaches the page of a refusal is the reason code of the entry of the plan that has no room (`noroom`: the effect and a reason) and, for a focus that lost to another of its type, the list
// of the families that lost (`l` of the focus that won). The effects of the file say what each is (`f.kind`, and the limits of the focus in words).

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { initTrio } from "../pipeline/trioforge/site/static/trio.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const CONTRACT = resolve(HERE, "../fixtures/site/contract");
const WITH_EFFECTS = resolve(HERE, "../fixtures/site/contract-exalt");
const read = (path) => JSON.parse(readFileSync(path, "utf8"));
const PAGE_HTML = readFileSync(resolve(WITH_EFFECTS, "trio-main.html"), "utf8");
const ITEMS = read(resolve(HERE, "../fixtures/site/results/items.json"));
const ITEM_PATH = "/assets/engine/data/items-0123456789ABCDEF.json";
const $ = (selector) => document.querySelector(selector);
const flush = async (app) => {
  await app.whenIdle();
  await new Promise((resolve) => setTimeout(resolve, 0));
  await app.whenIdle();
};

const TAKEN = "a better effect of its kind has every item that could carry it";
const SHIELD = "A shield or off-hand item worn in an Any place could carry this one";
const LASTING_LIM = "detrimental, spells lasting at least 24 s, with a hit-point effect, up to spell level 44 (weaker above)";

/** The two files of the fixture with a Resonance and a Burning Affliction added: the Resonance has no room (taken), and Improved Damage III lists Burning Affliction among the families that lost to it. */
function files({ lasting = LASTING_LIM, losers = ["Burning Affliction"], resonance = true } = {}) {
  const effects = read(resolve(WITH_EFFECTS, "data/effects.json"));
  const exalt = read(resolve(WITH_EFFECTS, "data/exalt.json"));
  const focus = effects.effects.find((row) => row.id === "e010");
  effects.effects.push(
    { ...structuredClone(focus), id: "e100", n: "Brass Resonance 15", c: "focus_instrument_mod", m: 150, f: { ...focus.f, fam: "Brass Resonance", tier: null, kind: "instrument_mod", type: "413:12", lo: 150, hi: 150, max: null, pen: 0, lim: "all spells", cov: {} } },
    { ...structuredClone(focus), id: "e101", n: "Burning Affliction II", c: "focus_improved_damage", m: 10.5, f: { ...focus.f, fam: "Burning Affliction", tier: 2, kind: "improved_damage", type: "124", lim: lasting, cov: {} } },
  );
  for (const entry of Object.values(exalt.roles)) {
    if (resonance) entry.noroom.push({ k: "focus", e: "e100", w: "taken" });
    entry.focus.find((row) => row.e === "e008").l = losers;
  }
  return { effects, exalt };
}

function mount(made) {
  document.body.innerHTML = PAGE_HTML;
  window.history.replaceState(null, "", "/trio/pal-mnk-ber/");
  const answer = (body) => ({ ok: true, status: 200, json: async () => structuredClone(body) });
  const fetch = async (url) => {
    if (url === "/data/effects.json") return answer(made.effects);
    if (url === "/data/pal-mnk-ber/exalt.json") return answer(made.exalt);
    if (url === "/engine-manifest.json") return answer({ data_release: made.exalt.release, items: { path: ITEM_PATH } });
    if (url === ITEM_PATH) return answer({ data_release: made.exalt.release, defaults: ITEMS.defaults, items: ITEMS.items });
    if (String(url).startsWith("/data/pal-mnk-ber/")) return answer(read(resolve(CONTRACT, `data/${String(url).replace("/data/pal-mnk-ber/", "")}`)));
    throw new Error(`not asked for: ${url}`);
  };
  return initTrio({ document, window, fetch, loadExalt: () => import("../pipeline/trioforge/site/static/ui/exalt.js") });
}

async function open(made) {
  const app = mount(made);
  const section = $("#exalt");
  section.open = true;
  section.dispatchEvent(new Event("toggle"));
  await flush(app);
  return app;
}

beforeEach(() => {
  delete window.IntersectionObserver;
});
afterEach(() => {
  document.body.replaceChildren();
});

/** The reason, in its brackets, that the line of the effects with no room gives for one effect (the line is made of the effect, its meaning in words and the reason, a part for each effect, and the parts are told apart by "; "). */
const noRoomOf = (name) => {
  const line = $("#exalt-noroom").textContent;
  const at = line.indexOf(name);
  expect(at, `${name} is in "${line}"`).toBeGreaterThanOrEqual(0);
  const rest = line.slice(at);
  const part = rest.slice(0, rest.search(/\)(?:; |\.$)/) + 1);
  return part.slice(part.lastIndexOf(" (") + 1);
};

describe("a Resonance with no room because it is taken", () => {
  it("says that a shield or an off-hand item worn in an Any place could carry this one, after the reason every refusal of that kind gives", async () => {
    await open(files());
    const said = noRoomOf("Brass Resonance 15");
    expect(said).toBe(`(${TAKEN}. ${SHIELD})`);
    expect(said).not.toMatch(/[—–;]/); // (a semicolon tells one effect from the next in this line)
  });

  it("says nothing of the kind for another effect that is taken (a click, a proc, a focus that is not a Resonance), whose words are what they were", async () => {
    await open(files());
    for (const name of ["Improved Damage III", "Alacrity", "Flame Shock"]) {
      const said = noRoomOf(name);
      expect(said, name).toBe(`(${TAKEN})`);
    }
  });

  it("does not turn a reason other than taken into advice about a shield (the effect has the word for its own reason)", async () => {
    const made = files();
    for (const entry of Object.values(made.exalt.roles)) entry.noroom.find((row) => row.e === "e100").w = "slot";
    await open(made);
    const said = noRoomOf("Brass Resonance 15");
    expect(said).toBe("(no item in the kit shares a slot with the item it comes from)");
  });
});

describe("a focus for lasting damage that lost to a focus for direct damage", () => {
  const damageRow = () => [...document.querySelectorAll("#exalt-focus tbody tr")].find((tr) => tr.textContent.includes("Improved Damage III"));
  const why = () => damageRow().querySelector("details").textContent;

  it("says plainly that the model lets one damage focus of a type count and that the direct-damage one scored higher for this trio, naming the one that lost", async () => {
    await open(files());
    const said = why();
    expect(said).toContain("Only one focus of a kind applies, so these lost to this one: Burning Affliction.");
    expect(said).toContain("Burning Affliction works on lasting damage and this one works on direct damage.");
    expect(said).toContain("The model lets one damage focus of a type count, and the direct-damage one scored higher for this trio.");
    expect(said).not.toMatch(/[—–]/);
  });

  it("names every family that lost and works on lasting damage, and leaves out one that works on direct damage", async () => {
    const made = files({ losers: ["Burning Affliction", "Minor Improved Damage"] });
    made.effects.effects.push({ ...structuredClone(made.effects.effects.find((row) => row.id === "e008")), id: "e102", n: "Minor Improved Damage I", f: { ...made.effects.effects.find((row) => row.id === "e008").f, fam: "Minor Improved Damage", tier: 1 } });
    await open(made);
    const said = why();
    expect(said).toContain("lost to this one: Burning Affliction, Minor Improved Damage.");
    expect(said).toContain("Burning Affliction works on lasting damage and this one works on direct damage.");
    expect(said).not.toContain("Minor Improved Damage works on lasting");
  });

  it("is not said when the family that lost does not work on lasting damage, or when the file does not say what it does", async () => {
    const direct = files({ lasting: "detrimental and instant spells with a hit-point effect, not area or area around you, up to spell level 44 (weaker above)" });
    await open(direct);
    expect(why()).not.toContain("lasting damage");
    expect(why()).toContain("Only one focus of a kind applies");
    document.body.replaceChildren();
    const unknown = files({ losers: ["Enhancement Haste"] });
    await open(unknown);
    expect(why()).not.toContain("lasting damage");
    expect(why()).toContain("lost to this one: Enhancement Haste.");
  });

  it("is not said when the focus that won is not for direct damage", async () => {
    const made = files();
    made.effects.effects.find((row) => row.id === "e008").f.lim = LASTING_LIM;
    await open(made);
    expect(why()).not.toContain("direct damage");
    expect(why()).toContain("lost to this one: Burning Affliction.");
  });
});
