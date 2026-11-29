// The select "Backstab weapon" of the trio page in a real browser (Chromium), served by `wrangler pages dev` with the production headers: the choice is in the address when it is not "No requirement", the
// optimizer (the real worker on the real solver) works out a kit that holds a piercing weapon in place of the shard's, a word the select has not opens as no requirement, the select has a label and a place in the folded
// switches of a phone, and axe finds nothing serious in either theme.
//
// The site of these tests is built from the fixture results, whose one trio (a Paladin, a Monk and a Berserker) has no Rogue and so no select. The page of a trio with a Rogue differs from it by the select and its hint (and
// a mark on the main element), and the markup of both is the one the template writes (fixtures/site/stab-markup.html, which pipeline/tests/test_site_feedback.py holds to the template's own output): the tests answer the request
// for the page with the page and that markup put in the Weapons assumption, and nothing else changes. The fixture's one piercing weapon (Tinker's Awl, for every class) is the piercer the kits hold.
//
// A test without @once in its title runs in the four views (a 1280 px and a 360 px wide window, in light and in dark).

import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { ROOT, TRIO, axe, expect, open, openAssumptions, openSwitches, queryOf, readKit, test } from "./support.mjs";

test.describe.configure({ timeout: 120_000 });

const MARKUP = readFileSync(resolve(ROOT, "fixtures/site/stab-markup.html"), "utf8");
const HEADING = "Solved for your settings";
const ROGUE = "rog-mnk-ber";
const AWL = "Tinker's Awl";
const answerRows = (page) => readKit(page).then((rows) => rows.map((row) => row.name));

/**
 * Make the site the fixture builds (one trio, with no Rogue) the site of a trio with a Rogue, in the browser and nowhere else: the request for the trio page is answered with the page of a trio with a Rogue (the
 * markup of the select in the Weapons assumption, the mark the page has for the line about the backstab, and the name of the trio that the Upgrade section's requests carry), and the manifests and the bundle the
 * optimizer reads are answered for that trio too (the fixture's own bundle with the trio named, its SHA-256 made again). The requirement is the Rogue's, so the optimizer refuses it for any other trio.
 */
async function asRogue(page) {
  const context = page.context(); // (the optimizer's worker asks for its data as well: a route of the context sees its requests)
  let made = null;
  const bundle = async () => {
    if (made !== null) return made;
    const trio = await (await page.request.get("/engine-trios/pal-mnk-ber.json")).json();
    const entry = trio.bundles["50"];
    const document = await (await page.request.get(entry.path)).json();
    document.trio = ["ROG", "MNK", "BER"];
    document.profile_common.trio = [...document.trio];
    const bytes = Buffer.from(JSON.stringify(document));
    const sha256 = createHash("sha256").update(bytes).digest("hex");
    made = { trio, bytes, entry: { ...entry, bytes: bytes.length, path: `/assets/engine/data/${ROGUE}-l50-${sha256.slice(0, 16).toUpperCase()}.json`, sha256 } };
    return made;
  };
  await context.route((url) => url.pathname === TRIO, async (route) => {
    const response = await route.fetch();
    let html = await response.text();
    html = html.replace(/(<main id="main"[^>]*?)(>)/, "$1 data-piercing$2").replace('data-trio="pal-mnk-ber"', `data-trio="${ROGUE}"`);
    const at = html.indexOf('id="assume-weights"');
    const end = html.lastIndexOf("</fieldset>", at);
    html = html.slice(0, end) + MARKUP + html.slice(end);
    await route.fulfill({ response, body: html });
  });
  await context.route((url) => url.pathname === "/engine-manifest.json", async (route) => {
    const response = await route.fetch();
    const manifest = await response.json();
    manifest.trios[ROGUE] = manifest.trios["pal-mnk-ber"];
    await route.fulfill({ response, json: manifest });
  });
  await context.route((url) => url.pathname === `/engine-trios/${ROGUE}.json`, async (route) => {
    const { trio, entry } = await bundle();
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ...trio, trio: ROGUE, bundles: { 50: entry } }) });
  });
  await context.route((url) => url.pathname.startsWith(`/assets/engine/data/${ROGUE}-l50-`), async (route) => {
    const { bytes } = await bundle();
    await route.fulfill({ status: 200, contentType: "application/json", body: bytes });
  });
}

/** The Weapons assumption open, the way a visitor does it (on a phone the switches are behind the Change button). */
async function openWeapons(page) {
  await openSwitches(page);
  await openAssumptions(page);
  const details = page.locator("#assume-weapons");
  if ((await details.getAttribute("open")) === null) await details.locator("summary").click();
  await expect(page.locator("#sw-stab")).toBeVisible();
}

/** The first answer of the optimizer asks the visitor before anything is downloaded. */
async function allow(page) {
  const accept = page.locator('.engine-consent [data-action="accept"]');
  await expect(accept).toBeVisible({ timeout: 20_000 });
  await accept.click();
}

test("the select is labelled, holds three choices, and sits in the Weapons assumption after the setups", async ({ page, watch }) => {
  await asRogue(page);
  await open(page, TRIO);
  await openWeapons(page);
  const select = page.getByLabel("Backstab weapon");
  await expect(select).toBeEnabled();
  await expect(select).toHaveValue("");
  expect(await select.locator("option").evaluateAll((options) => options.map((option) => [option.value, option.textContent]))).toEqual([
    ["", "No requirement"],
    ["any", "A piercer in a hand or an Any slot"],
    ["main", "A piercer in the main hand"],
  ]);
  await expect(page.locator("#stab-note")).toHaveText("Backstab needs a piercing weapon that a Rogue can use, in the main hand, the off hand or an Any slot. Choosing one works the kit out in your browser.");
  await expect(select).toHaveAttribute("aria-describedby", "stab-note");
  const order = await page.locator("#assume-weapons fieldset").evaluate((fieldset) => [...fieldset.querySelectorAll('input[name="setup"], #sw-stab, #stab-note')].map((node) => node.id || node.name));
  expect(order.slice(-2)).toEqual(["sw-stab", "stab-note"]);
  // on a phone the select is inside the width of the window (the page does not scroll sideways)
  const box = await select.boundingBox();
  const width = await page.evaluate(() => document.documentElement.clientWidth);
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(width);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
  expect(queryOf(page)).not.toHaveProperty("stab");
  expect(watch.problems()).toEqual([]);
  expect(watch.violations()).toEqual([]);
});

test("picking a piercer in the main hand puts the word in the address and works out a kit that holds one there; going back returns the shard's kit @once", async ({ page, watch }) => {
  await asRogue(page);
  await open(page, TRIO);
  const shard = await answerRows(page);
  expect(shard[20]).not.toBe(AWL);
  await openWeapons(page);
  await page.getByLabel("Backstab weapon").selectOption("main");
  await allow(page);
  await expect(page.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
  expect(queryOf(page)).toMatchObject({ stab: "main" });
  const rows = await answerRows(page);
  expect(rows[20]).toBe(AWL); // (the main hand)
  await expect(page.locator("#backstab")).toContainText("Tinker's Awl (main hand)"); // (the line says what the kit shown holds: the piercer may stand in an Any place too)
  await expect(page.locator('[data-f="s-assumes"]').first()).toContainText("backstab: a piercer in the main hand");
  await expect(page.locator("#announce")).toContainText("Backstab weapon a piercer in the main hand.");
  await expect(page.locator("#solve")).toContainText("Back to the precomputed answer");
  // a piercer in a hand or an Any slot is another answer, from the same worker, and costs no more than the main hand does
  await page.getByLabel("Backstab weapon").selectOption("any");
  await expect(page.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
  expect(queryOf(page)).toMatchObject({ stab: "any" });
  expect(await answerRows(page)).toContain(AWL);
  // and back to none: the shard's kit, nothing in the address, no new request
  await page.getByLabel("Backstab weapon").selectOption("");
  await expect(page.locator("#solve")).toBeHidden();
  expect(await answerRows(page)).toEqual(shard);
  expect(queryOf(page)).not.toHaveProperty("stab");
  expect(watch.problems()).toEqual([]);
  expect(watch.violations()).toEqual([]);
});

test("the address opens the word it names, the other switches stay with it, and a word the select has not opens as no requirement @once", async ({ page, watch }) => {
  await asRogue(page);
  await open(page, `${TRIO}?buffs=group&haste=1&stab=any`);
  await expect(page.getByLabel("Backstab weapon")).toHaveValue("any");
  await expect(page.locator("#buffs-haste")).toBeChecked();
  expect(queryOf(page)).toMatchObject({ buffs: "group", haste: "1", stab: "any" });
  await allow(page);
  await expect(page.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
  expect(queryOf(page)).toMatchObject({ buffs: "group", haste: "1", stab: "any" });
  for (const bad of ["ANY", "x", "", "any&stab=main", "main%20"]) {
    await open(page, `${TRIO}?stab=${bad}`);
    await expect(page.getByLabel("Backstab weapon")).toHaveValue("");
    expect(queryOf(page), bad).not.toHaveProperty("stab");
    await expect(page.locator("#solve")).toBeHidden();
  }
  expect(watch.problems()).toEqual([]);
});

test("a piercer in the main hand under the two-hander setup is said at once, with nothing asked and nothing downloaded @once", async ({ page, watch }) => {
  await asRogue(page);
  const downloads = [];
  page.on("request", (request) => {
    if (/\/assets\/engine\/|\/engine-/.test(request.url())) downloads.push(request.url());
  });
  await open(page, `${TRIO}?setup=2h&stab=main`);
  await expect(page.getByLabel("Backstab weapon")).toHaveValue("main");
  await expect(page.locator("#status")).toContainText("A two-hander fills the main hand, and no piercing weapon is one. Choose another weapon setup, or a piercer in a hand or an Any slot. The table shows the kit with no requirement.");
  await expect(page.locator("#status button")).toHaveCount(0); // (not a failure: no Try again)
  await expect(page.locator(".engine-consent")).toHaveCount(0);
  await expect(page.locator("#solve")).toHaveCount(0);
  await page.waitForTimeout(1500); // (longer than the pause before a request would have gone out)
  expect(downloads, "no download of the optimizer, its data or its manifests").toEqual([]);
  expect(queryOf(page)).toMatchObject({ setup: "2h", stab: "main" });
  expect(watch.problems()).toEqual([]);
});

test("a page of a trio with no Rogue has no select, and a stab in its address is no choice there @once", async ({ page, watch }) => {
  await open(page, `${TRIO}?stab=main`);
  await expect(page.locator("#sw-stab")).toHaveCount(0);
  await expect(page.locator("#stab-note")).toHaveCount(0);
  await expect(page.locator("#backstab")).toHaveCount(0);
  expect(queryOf(page)).not.toHaveProperty("stab");
  await expect(page.locator("#solve")).toBeHidden();
  expect(watch.problems()).toEqual([]);
});

test("axe finds nothing serious on the page with the Weapons open, and in the answer for a requirement", async ({ page }, testInfo) => {
  await asRogue(page);
  await open(page, TRIO);
  await openWeapons(page);
  await axe(page, testInfo);
  await page.getByLabel("Backstab weapon").selectOption("any");
  await allow(page);
  await expect(page.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
  await expect(page.getByLabel("Backstab weapon")).toHaveValue("any");
  await axe(page, testInfo);
});
