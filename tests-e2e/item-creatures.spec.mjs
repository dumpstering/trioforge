// Who drops an item, on the page of an item in a real browser: after the zone of a drop, the creatures that drop it there (every one the catalog names, up to six of a zone), "various" when the catalog says
// that many do and names none, the zone alone when it names none.
//
// The page says it from the catalog the results were made from, and the synthetic fixture is built without one, so these tests are served by the fourth preview (playwright.config.mjs, CATALOG_ORIGIN):
// the fixture made from a small catalog of its own by pipeline/tests/preview_catalog.py (TRIOFORGE_PREVIEW_CATALOG=1 for scripts/preview.mjs), which gives the first items that have a page and
// drop somewhere the creatures of its CREATURES, in the order of the table. That preview is always this generated fixture, whatever TRIOFORGE_RESULTS says, so the expectations below always hold.
// A test without @once runs in the four views of playwright.config.mjs (1280 and 360 px wide, light and dark).

import { CATALOG_ORIGIN } from "../playwright.config.mjs";
import { axe, expect, open, test } from "./support.mjs";

test.use({ baseURL: CATALOG_ORIGIN });

/** What the page of each of the first items that drop somewhere says after its zone, in the order of pipeline/tests/preview_catalog.py CREATURES. */
const EXPECTED = [" (a keeper, the Warden of the Hole)", " (a wraith, a shade, a ghoul)", "", " (various)", " (a seafury cyclops, a corrupted seafury cyclops)", " (Tom 'the' <b>Bold</b> & Jerry)"];
const keyOf = (record) => record.key ?? `w${record.id}`;
const WEARABLE = new Set("HEAD FACE EAR NECK SHOULDERS ARMS BACK WRIST HANDS FINGER CHEST LEGS FEET WAIST RANGE ANY PRIMARY SECONDARY".split(" "));

/** The items that have a page (a strict or wiki wearable) and drop somewhere, in the order of the item table the site publishes. */
async function dropping(request) {
  const manifest = await (await request.get("/engine-manifest.json")).json();
  const table = await (await request.get(manifest.items.path)).json();
  return table.items.filter((record) => ["strict", "wiki"].includes(record.evidence.level) && record.slots.some((slot) => WEARABLE.has(slot)) && record.source?.drops).map((record) => ({ key: keyOf(record), zone: record.source.drops[0] }));
}

/** The line "Drops in" of a page, and by how much the page is wider than the window. */
async function seen(page, key) {
  await open(page, `/item/${key}/`);
  const line = (await page.locator("#sources li", { hasText: "Drops in" }).textContent()) ?? "";
  const reach = await page.evaluate(() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - document.documentElement.clientWidth);
  return { line: line.replace(/\s+/g, " ").trim(), reach };
}

test("the page of an item names the creatures that drop it after the zone by the rule, passes axe and does not reach past the window", async ({ page, request, watch }, testInfo) => {
  const items = await dropping(request);
  expect(items.length, "the fixture has items that drop somewhere").toBeGreaterThanOrEqual(EXPECTED.length);
  for (const [n, suffix] of EXPECTED.entries()) {
    const { key, zone } = items[n];
    const { line, reach } = await seen(page, key);
    expect(line, `${key}`).toBe(`Drops in: ${zone}${suffix}`);
    expect(reach, `${key}: the longer line wraps and the page is not wider than the window`).toBeLessThanOrEqual(0);
    await axe(page, testInfo, { impacts: ["moderate", "serious", "critical"] });
  }
  expect(watch.problems()).toEqual([]);
});

test("a name that has markup in it is shown as the text it is, never as markup @once", async ({ page, request }) => {
  const items = await dropping(request);
  const { key } = items[EXPECTED.length - 1];
  await open(page, `/item/${key}/`);
  await expect(page.locator("#sources li", { hasText: "Drops in" })).toContainText("Tom 'the' <b>Bold</b> & Jerry");
  await expect(page.locator("#sources b")).toHaveCount(0);
});
