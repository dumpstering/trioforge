// The select "Reincarnations" of the trio page in a real browser (Chromium), served by `wrangler pages dev` with the production headers: the choice is in the address when it is not 0,
// the optimizer (the real worker on the real solver) works the kit out for the raised stat cap in place of the shard's, a value the select does not have opens as 0, the select has a label
// and a place in the folded switches of a phone, and axe finds nothing serious in either theme.
//
// A test without @once in its title runs in the four views (a 1280 px and a 360 px wide window, in light and in dark).

import { TRIO, axe, expect, open, openSwitches, queryOf, readKit, test } from "./support.mjs";

test.describe.configure({ timeout: 120_000 });

const HEADING = "Solved for your settings";
const answerRows = (page) => readKit(page).then((rows) => rows.map((row) => row.name));

/** The Buffs assumption open, the way a visitor does it (on a phone the switches are behind the Change button). */
async function openBuffs(page) {
  await openSwitches(page);
  const details = page.locator("#assume-buffs");
  if ((await details.getAttribute("open")) === null) await details.locator("summary").click();
  await expect(page.locator("#sw-reinc")).toBeVisible();
}

test("the select is labelled, holds 0 to 49, and sits under the Buffs beside the haste box", async ({ page, watch }) => {
  await open(page, TRIO);
  await openBuffs(page);
  const select = page.getByLabel("Reincarnations");
  await expect(select).toBeEnabled();
  await expect(select).toHaveValue("0");
  await expect(select.locator("option")).toHaveCount(50);
  expect(await select.locator("option").evaluateAll((options) => options.map((option) => option.value))).toEqual(Array.from({ length: 50 }, (_, n) => String(n)));
  const order = await page.locator("#assume-buffs fieldset").evaluate((fieldset) => [...fieldset.querySelectorAll("#buffs-haste, #sw-reinc, #reinc-note")].map((node) => node.id));
  expect(order).toEqual(["buffs-haste", "sw-reinc", "reinc-note"]);
  await expect(page.locator("#reinc-note")).toContainText("raises the cap of every attribute (STR, STA, AGI, DEX, WIS, INT, CHA) by ten at level fifty and by eleven at level fifty-five, as a developer has stated; past the cap an attribute counts for a fifth.");
  await expect(select).toHaveAttribute("aria-describedby", "reinc-note");
  // on a phone the select is inside the width of the window (the page does not scroll sideways)
  const box = await select.boundingBox();
  const width = await page.evaluate(() => document.documentElement.clientWidth);
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(width);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  expect(queryOf(page)).not.toHaveProperty("reinc");
  expect(watch.problems()).toEqual([]);
  expect(watch.violations()).toEqual([]);
});

test("picking a count puts it in the address and works the kit out again for the raised cap; going back to 0 returns the shard's kit @once", async ({ page, watch }) => {
  await open(page, TRIO);
  const shard = await answerRows(page);
  await openBuffs(page);
  await page.getByLabel("Reincarnations").selectOption("3");
  // the first answer of the optimizer asks the visitor before anything is downloaded
  const accept = page.locator('.engine-consent [data-action="accept"]');
  await expect(accept).toBeVisible({ timeout: 20_000 });
  await accept.click();
  await expect(page.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
  expect(queryOf(page)).toMatchObject({ reinc: "3" });
  await expect(page.locator('[data-f="reinc-cap"]')).toHaveText("Attribute cap 540.");
  await expect(page.locator('[data-f="s-assumes"]').first()).toContainText("3 reincarnations");
  await expect(page.locator("#announce")).toContainText("Reincarnations 3, attribute cap 540.");
  await expect(page.locator("#reinc-stats")).toContainText("Attribute cap 540.");
  await expect(page.locator("#solve")).toContainText("Back to the precomputed answer");
  // another count is another answer, from the same worker
  await page.getByLabel("Reincarnations").selectOption("16");
  await expect(page.locator('[data-f="reinc-cap"]')).toHaveText("Attribute cap 670.");
  await expect(page.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
  expect(queryOf(page)).toMatchObject({ reinc: "16" });
  // and back to none: the shard's kit, nothing in the address, no new request
  await page.getByLabel("Reincarnations").selectOption("0");
  await expect(page.locator("#solve")).toBeHidden();
  expect(await answerRows(page)).toEqual(shard);
  expect(queryOf(page)).not.toHaveProperty("reinc");
  await expect(page.locator('[data-f="reinc-cap"]')).toBeHidden();
  expect(watch.problems()).toEqual([]);
  expect(watch.violations()).toEqual([]);
});

test("the address opens the count it names, the other switches stay with it, and a value the select has not opens as 0 @once", async ({ page, watch }) => {
  await open(page, `${TRIO}?buffs=group&haste=1&reinc=2`);
  await expect(page.getByLabel("Reincarnations")).toHaveValue("2");
  await expect(page.locator("#buffs-haste")).toBeChecked();
  expect(queryOf(page)).toMatchObject({ buffs: "group", haste: "1", reinc: "2" });
  const accept = page.locator('.engine-consent [data-action="accept"]');
  await expect(accept).toBeVisible({ timeout: 20_000 });
  await accept.click();
  await expect(page.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
  expect(queryOf(page)).toMatchObject({ buffs: "group", haste: "1", reinc: "2" });
  for (const bad of ["-1", "x", "03", "2&reinc=3"]) {
    await open(page, `${TRIO}?reinc=${bad}`);
    await expect(page.getByLabel("Reincarnations")).toHaveValue("0");
    expect(queryOf(page), bad).not.toHaveProperty("reinc");
    await expect(page.locator("#solve")).toBeHidden();
  }
  // a whole number above the most the select has opens as the most
  await open(page, `${TRIO}?reinc=500`);
  await expect(page.getByLabel("Reincarnations")).toHaveValue("49");
  expect(queryOf(page)).toMatchObject({ reinc: "49" });
  expect(watch.problems()).toEqual([]);
});

test("axe finds nothing serious on the page with the Buffs open, and in the answer for a count above 0", async ({ page }, testInfo) => {
  await open(page, TRIO);
  await openBuffs(page);
  await axe(page, testInfo);
  await page.getByLabel("Reincarnations").selectOption("5");
  const accept = page.locator('.engine-consent [data-action="accept"]');
  await expect(accept).toBeVisible({ timeout: 20_000 });
  await accept.click();
  await expect(page.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
  await expect(page.locator("#reinc-stats")).toContainText("Attribute cap 560.");
  await expect(page.getByLabel("Reincarnations")).toHaveValue("5");
  await axe(page, testInfo);
});
