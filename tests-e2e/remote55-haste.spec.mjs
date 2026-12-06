// The haste rule at level 55 in a real browser: a page built from level-55 results talks to the real kit service, and Upgrade shows a step, and a set, that cost kit value.
//
// The rule `haste.wear_best` says that the kit of a build that swings a weapon wears the highest worn haste it can use, even when another kit would score higher. So a player who owns four earrings that are each worth
// more than the one item with haste, and no item with haste, loses value by getting it: its step has a negative gain, and so has the set that brings it. This needs an item of the invented catalog that the catalog has
// not got (one earring more: the VARIANT of pipeline/tests/level55_fixture.py, made into a folder of its own for this spec, never part of the catalog of the level-50 fixtures), so this spec makes its own world, as
// remote55.spec.mjs makes its own; both are made from the live files for each run, and nothing is committed.
//
// Every slot values each swap as it is, and Equip now is held to the rule, so the same player who owns the best kit and four of the earrings has an earring that scores higher than Equip now in the place of the hoop: the
// service marks that swap (it takes the haste off) and the page says so with a link to the rule, on that swap and on no other.
//
// What the page says is held to what Python's own engine answers for the question the page asks (`expect.json` of the world: the request, which the page's body must equal, and the parts of the stream).

import { encodeKit } from "../pipeline/trioforge/site/static/input/kitcode.js";
import { ACCEPT, FIXTURE, LEVEL, expectServiceLevel, fmt, giveGear, helpers, startWorld, stopWorld } from "./remote55-support.mjs";
import { TRIO, expect, open, test } from "./support.mjs";

test.describe.configure({ mode: "serial", timeout: 240_000 });

let world = null;
let it = null; // the helpers that need the world

test.beforeAll(async () => {
  test.setTimeout(300_000);
  test.skip(!FIXTURE, "the gear and the kits are those of the synthetic fixture");
  world = await startWorld({ tag: "remote55-haste-e2e", variant: true });
  it = helpers(world);
});

test.afterAll(async () => {
  await stopWorld(world);
});

/** Give the page the gear of a case and wait for its path to end: the gear file, the question, and the end of the stream. */
async function runPath(page, gear) {
  await giveGear(page, gear.dump);
  await expect(page.locator(".engine-consent")).toBeVisible({ timeout: 30_000 });
  await page.locator(ACCEPT).click();
  await expect(page.locator("#upgrade-equip")).toBeVisible({ timeout: 90_000 });
  await expect(page.locator("#upgrade-end")).toHaveText(/\S/, { timeout: 150_000 });
}

const HASTE_WORDS = "this build wears the best haste it can";
const BELOW_HASTE_WORDS = "does not wear the best haste you own";
const RULE = "/rules/#haste.wear_best";
const PRIVACY_KIT = "To work this out, the items of this kit are sent to TrioForge's server. They are not stored.";

test("a step that costs value is said so, with the rule that makes it: Costs N kit value, this build wears the best haste it can, and the request is the one that Python was asked @once", async ({ page }) => {
  await expectServiceLevel(world.service.origin);
  const watched = it.watching(page);
  const { upgrade } = world.expect.loss;
  const [equip, step, done] = upgrade.parts;
  expect([equip.type, step.type, step.index, step.ident, done.stopped]).toEqual(["step", "step", 1, "w90008@4", "no-gain"]);
  expect(step.gain_value, "the step brings the item with the best haste, and costs value").toBeLessThan(0);
  await open(page, `${world.origin}${TRIO}`);
  await runPath(page, upgrade);
  expect(watched.sent.map((one) => one.path)).toEqual(["/v1/upgrade"]);
  const sent = watched.sent[0].body;
  expect({ ...sent, owned: [...sent.owned].sort() }).toEqual({ ...upgrade.request, owned: [...upgrade.request.owned].sort() });
  // Equip now is worth more than the best kit of the view, and the page says so as it says any value
  await expect(page.locator("#upgrade-equip-label")).toContainText(`kit value ${fmt(equip.value)}`);
  expect(equip.value).toBeGreaterThan(world.expect.loss.best.value);
  // the step: the item, and what it costs, with the words of the rule as a link to it
  const next = page.locator("#upgrade-next .step");
  await expect(next).toContainText(`Get ${it.shownName(step.ident)}`);
  await expect(next.locator(".step-gain")).toHaveText(`Costs ${fmt(-step.gain_value)} kit value: ${HASTE_WORDS}`);
  await expect(next.locator(".step-gain a")).toHaveAttribute("href", RULE);
  await expect(next.locator(".step-gain a")).toHaveText(HASTE_WORDS);
  await expect(page.locator("#upgrade-fault")).toBeHidden();
  expect((await page.locator("#upgrade-results").innerText()).replace(/\s+/g, " ")).toContain("Nothing more you can add gains anything.");
  // the link goes to the rule on the rules page, which says it
  const rules = await page.context().request.get(`${world.origin}${RULE.split("#")[0]}`);
  expect(await rules.text()).toContain('id="haste.wear_best"');
  expect(watched.problems).toEqual([]);
});

test("the sets that cost value are said so as well: Costs N kit value against Equip now, this build wears the best haste it can @once", async ({ page }) => {
  await expectServiceLevel(world.service.origin);
  const watched = it.watching(page);
  const { upgrade } = world.expect.loss;
  await open(page, `${world.origin}${TRIO}`);
  await runPath(page, upgrade);
  await page.locator("#upgrade-sets > summary").click();
  await expect(page.locator("#upgrade-sets .set")).toHaveCount(2, { timeout: 150_000 });
  expect(watched.sent.map((one) => one.body.mode)).toEqual(["farm-path", "best-sets", "best-sets"]);
  for (const k of ["2", "3"]) {
    const asked = upgrade.sets[k];
    const sent = watched.sent.find((one) => one.body.mode === "best-sets" && one.body.k === Number(k)).body;
    expect({ ...sent, owned: [...sent.owned].sort() }, `the request of the set of ${k}`).toEqual({ ...asked.request, owned: [...asked.request.owned].sort() });
    const shown = asked.parts.find((part) => part.type === "set");
    expect(shown.gain_value).toBeLessThan(0);
    const block = page.locator(`#upgrade-sets .set[data-k="${k}"]`);
    await expect(block.locator(".set-gain")).toHaveText(`Costs ${fmt(-shown.gain_value)} kit value against Equip now: ${HASTE_WORDS}`);
    await expect(block.locator(".set-gain a")).toHaveAttribute("href", RULE);
    await expect(block.locator("ul.steps > li .step-what")).toHaveText(shown.acquired.map((one) => `Get ${it.shownName(one.ident)}`));
  }
  expect(watched.problems).toEqual([]);
});

test("Every slot says why an earring that the player has scores higher than Equip now: it does not wear the best haste they own, as a link to the rule, and only where the service says so @once", async ({ page }) => {
  await expectServiceLevel(world.service.origin);
  const watched = it.watching(page);
  const { slots } = world.expect.loss;
  const part = slots.parts.find((one) => one.type === "slots");
  const hoopPlace = part.rows.find((row) => row.current === "w90008@4");
  const earring = hoopPlace.swaps.find((swap) => swap.ident === "w90201@4");
  expect([earring.below_haste, earring.delta_value > 0], "an owned item that gains and takes the haste off: the case").toEqual([true, true]);
  expect(Object.fromEntries(slots.request.owned)["w90201@4"], "four copies of it are owned").toBe(4);
  await open(page, `${world.origin}${TRIO}`);
  await runPath(page, slots);
  await page.locator("#upgrade-slots > summary").click();
  await expect(page.locator("#upgrade-slots-table tbody tr")).toHaveCount(22, { timeout: 150_000 });
  // the page asked for Every slot with the kit of Equip now it holds, and the request is the one that Python was asked
  const sent = watched.sent.find((one) => one.body.mode === "every-slot").body;
  expect({ ...sent, owned: [...sent.owned].sort() }).toEqual({ ...slots.request, owned: [...slots.request.owned].sort() });
  // the earring in the place of the hoop: the change, what is said of the copies, and the words that link to the rule
  const line = page.locator("#upgrade-slots-table tbody tr").nth(hoopPlace.index).locator("ol.swaps > li").first();
  await expect(line.locator(".swap-what")).toHaveText(it.shownName(earring.ident));
  await expect(line.locator(".delta")).toHaveText(`+${fmt(earring.delta_value)}`);
  await expect(line.locator(".swap-have")).toContainText("you have it");
  await expect(line.locator(".swap-haste a")).toHaveText(BELOW_HASTE_WORDS);
  await expect(line.locator(".swap-haste a")).toHaveAttribute("href", RULE);
  // every swap of every place: the words are there when the service marked the swap and it gains, and nowhere else (a swap that is marked and loses reads as it did)
  const rows = page.locator("#upgrade-slots-table tbody tr");
  for (const row of part.rows) {
    const items = rows.nth(row.index).locator("ol.swaps > li");
    expect(await items.count(), row.place).toBe(row.swaps.length);
    for (const [at, swap] of row.swaps.entries()) {
      const words = await items.nth(at).locator(".swap-haste").count();
      expect(words, `${row.place} ${swap.ident}`).toBe(swap.below_haste === true && swap.delta_value > 0 ? 1 : 0);
    }
  }
  expect(await page.locator("#upgrade-slots-table .swap-haste").count(), "one in all: the earring").toBe(1);
  await expect(page.locator("#upgrade-fault")).toBeHidden();
  expect(watched.problems).toEqual([]);
});

const linkOf = (kit) =>
  encodeKit({ v: 1, trio: "pal-mnk-ber", race: "OGR", level: LEVEL, slots: kit.flatMap((ident, slotIndex) => (ident === null ? [] : [[slotIndex, Number(ident.split("@")[0].slice(1)), Number(ident.split("@")[1])]])) });

test("a kit link that is worth more than the best kit of the view is valued as it is: nothing hides it, clamps it or calls it an error, and the page compares it with nothing @once", async ({ page }) => {
  await expectServiceLevel(world.service.origin);
  const watched = it.watching(page);
  const { link, best } = world.expect.loss;
  expect(link.answer.value, "the kit of the link does not wear the hoop, and is worth more than the best kit").toBeGreaterThan(best.value);
  await open(page, `${world.origin}${TRIO}#k=${linkOf(link.request.kit)}`);
  await expect(page.locator("#shared-kit-state")).toContainText(PRIVACY_KIT, { timeout: 60_000 });
  await page.locator("#shared-kit-state button").click();
  await expect(page.locator("#shared-kit-value")).toHaveText(/Kit value/, { timeout: 60_000 });
  const shown = (await page.locator("#shared-kit-value").innerText()).replace(/\s+/g, " ");
  expect(shown).toContain(`Kit value ${fmt(link.answer.value)} for`);
  expect(link.answer.value).toBeGreaterThan(best.value + 400); // (what the page shows is worth more than the published kit shows: 20,569 against 20,069)
  expect(shown).not.toMatch(/higher|lower|more than|less than|best haste|error/i);
  await expect(page.locator("#shared-kit-table tbody tr")).toHaveCount(22);
  await expect(page.locator("#shared-kit-state")).toHaveText("");
  expect(watched.sent.map((one) => one.path)).toEqual(["/v1/kit/value"]);
  expect(watched.sent[0].body).toEqual(link.request);
  expect(watched.problems).toEqual([]);
});
