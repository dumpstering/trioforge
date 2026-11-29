// The words of the trio page that answer what players asked, in a real browser (Chromium), served by `wrangler pages dev` with the production headers: the line under the kit that points to the
// Upgrade section (it links to the heading of the section), the note under Your priorities that armor class also counts the evasion that agility gives (it shows while armor class is High or Top, and
// describes the select), and the lines that the fixture trio has none of (it has no Rogue, and no build that scores no weapon damage, so the page has no line about the backstab and none that points to
// Melee damage; the jsdom tests of tests-js/feedback-page.test.mjs and the generator's tests of pipeline/tests/test_site_feedback.py hold those on pages that have them).
//
// A test without @once in its title runs in the four views (a 1280 px and a 360 px wide window, in light and in dark).

import { TRIO, axe, expect, open, openSwitches, pick, test } from "./support.mjs";

const POINTER = "Not there yet? Upgrade, below, works out your next pieces from what you own.";
const AGILITY = "Armor class also counts the evasion that agility gives, so an item with negative agility can lose here even at Top.";

test("a line under the kit points to the Upgrade section, and its link goes to the heading of the section", async ({ page, watch }) => {
  await open(page, TRIO);
  const line = page.locator("#upgrade-pointer");
  await expect(line).toBeVisible();
  await expect(line).toHaveText(POINTER);
  // it is the line right under the kit, before the rules of the tiers
  expect(await line.evaluate((node) => node.previousElementSibling?.id)).toBe("kit");
  await line.getByRole("link", { name: "Upgrade" }).click();
  await expect(page).toHaveURL(/#upgrade-h$/);
  await expect(page.locator("#upgrade-h")).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  expect(watch.problems()).toEqual([]);
  expect(watch.violations()).toEqual([]);
});

test("the note about armor class and agility shows while armor class is High or Top, describes the select, and goes when it is lowered", async ({ page, watch }) => {
  await open(page, TRIO);
  await openSwitches(page);
  const select = page.locator("#prio-ac");
  const note = page.locator("#prio-ac-agility");
  await expect(select).toBeEnabled();
  await expect(note).toBeHidden();
  await select.selectOption("h");
  await expect(note).toBeVisible();
  await expect(note).toHaveText(AGILITY);
  await expect(select).toHaveAccessibleDescription(AGILITY);
  await select.selectOption("t");
  await expect(note).toBeVisible();
  await select.selectOption("n");
  await expect(note).toBeHidden();
  await expect(select).not.toHaveAttribute("aria-describedby", /./);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  expect(watch.violations()).toEqual([]);
});

test("the note about armor class and agility is not shown for the Melee damage build of a trio with a Berserker (the stance in which agility counts for nothing), and is shown again for the Tank build", async ({ page }) => {
  await open(page, TRIO);
  await openSwitches(page);
  // the fixture trio has a Berserker: the radio of its Melee damage build is marked, and the Tank's is not
  await expect(page.locator("#role-melee")).toHaveAttribute("data-noagi", "");
  await expect(page.locator("#role-tank")).not.toHaveAttribute("data-noagi", /.*/);
  const select = page.locator("#prio-ac");
  const note = page.locator("#prio-ac-agility");
  await select.selectOption("h");
  await expect(note).toBeVisible();
  await pick(page, "role-melee");
  await expect(note).toBeHidden();
  await expect(select).not.toHaveAccessibleDescription(AGILITY);
  await select.selectOption("t");
  await expect(note).toBeHidden();
  await pick(page, "role-tank");
  await expect(note).toBeVisible();
  await expect(select).toHaveAccessibleDescription(AGILITY);
});

test("a trio with no Rogue and no build that scores no weapon has neither the line about the backstab nor the one that points to Melee damage @once", async ({ page }) => {
  await open(page, TRIO);
  await expect(page.locator("#backstab")).toHaveCount(0);
  await expect(page.locator("#role-note")).toHaveCount(0);
  await expect(page.locator("main")).not.toHaveAttribute("data-piercing", /.*/);
});

test("axe finds nothing serious in the page with its new lines", async ({ page }, testInfo) => {
  await open(page, TRIO);
  await axe(page, testInfo);
});
