// The pages of the zones and the detail of the kits on the page of an item, in a real browser (Chromium), served by `wrangler pages dev` with the production headers.
//
// A zone page lists what comes from the zone, the items that published best kits wear first; the control For my trio marks, for the trio the visitor chooses, the items that its best kits wear or have as a runner-up, with the
// build and the tier; the page of an item says in one sentence whether kits wear it, and a detail, opened on request, lists the trios. A test without @once in its title runs in four views: a 1280 px and a 360 px wide window, each
// with the system in light and in dark mode. The tests take every zone and item from the pages, so they run unchanged on the synthetic fixture and on real results.

import { CATALOG_ORIGIN } from "../playwright.config.mjs";
import { axe, expect, open, test } from "./support.mjs";

const TRIO_KEY = "trioforge-trio";
const SPOIL_KEY = "trioforge-spoilers";

/** The zones the index links: their names and addresses, in the order of the page (where the best kits come from first). */
async function listedZones(page) {
  await open(page, "/zones/");
  return page.$$eval('main a[href^="/zone/"]', (links) => links.map((link) => ({ name: link.textContent, href: link.getAttribute("href") })));
}

/** The first zone of the index (where the best kits come from most), whose page has rows that some kit names, so that a trio has something to be marked on; the control is on once its code has come. */
async function zoneWithMarks(page) {
  const zones = await listedZones(page);
  expect(zones.length, "the site has zone pages").toBeGreaterThan(0);
  await open(page, zones[0].href);
  await expect(page.locator("#mine-c1")).toBeEnabled();
  return zones[0];
}

const reachOf = (page) => page.evaluate(() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - document.documentElement.clientWidth);

async function choose(page, ...codes) {
  for (const [at, code] of codes.entries()) await page.locator(`#mine-c${at + 1}`).selectOption(code);
}

// ---- the index and the pages of the zones ------------------------------------------------------------------------------------------------------------

test("the index of the zones links every zone, and a link opens the page of that zone, which passes axe and does not reach past the window", async ({ page, watch }, testInfo) => {
  const zones = await listedZones(page);
  const grouped = await page.$$eval('#raid-zones a[href^="/zone/"], #other-zones a[href^="/zone/"]', (links) => links.map((link) => link.getAttribute("href")));
  expect(new Set(grouped).size, "each zone is linked once in the raid zones or in the others").toBe(grouped.length);
  expect(new Set(grouped), "and the ones that lead the index are among them").toEqual(new Set(zones.map((zone) => zone.href)));
  await expect(page.locator("nav a", { hasText: "Zones" })).toHaveAttribute("aria-current", "page");
  expect(await reachOf(page), "the index is not wider than the window").toBeLessThanOrEqual(0);
  await axe(page, testInfo, { impacts: ["moderate", "serious", "critical"] });
  const [first] = zones;
  await page.locator(`main a[href="${first.href}"]`).first().click();
  await expect(page).toHaveURL(new RegExp(`${first.href}$`));
  await expect(page.locator("h1")).toHaveText(first.name);
  await expect(page.locator("#theme-toggle")).toBeVisible();
  await expect(page.locator("#zone-count")).toContainText("items here");
  expect(await reachOf(page), "a zone page is not wider than the window").toBeLessThanOrEqual(0);
  await axe(page, testInfo, { impacts: ["moderate", "serious", "critical"] });
  expect(watch.problems()).toEqual([]);
});

test("an item on a zone page is a link to its page with its places and classes, and the tap target is as high as a finger", async ({ page }) => {
  await zoneWithMarks(page);
  const link = page.locator(".zone-items li a").first();
  await expect(link).toBeVisible();
  expect((await link.boundingBox()).height, "a link of an item is at least 44 px high").toBeGreaterThanOrEqual(43.5);
  await expect(page.locator(".zone-items li .meta").first()).toContainText("·");
  await link.click();
  await expect(page.locator("main")).toHaveAttribute("data-page", "item");
});

test("the control For my trio is off without the script and on with it, and a choice of three classes marks the items that the best kits of the trio wear, and the page remembers the trio @once", async ({ page, watch }) => {
  const asked = [];
  page.on("request", (request) => asked.push(new URL(request.url()).pathname));
  await zoneWithMarks(page);
  await expect(page.locator("#mine-c1")).toBeEnabled();
  expect(asked.some((path) => path.endsWith("/marks.json")), "nothing is asked of the site before a trio is chosen").toBe(false);
  await choose(page, "PAL", "MNK", "BER");
  await expect(page.locator("#mine-status")).toContainText("For Paladin / Monk / Berserker:");
  expect(asked.filter((path) => path.endsWith("/marks.json"))).toEqual(["/data/pal-mnk-ber/marks.json"]);
  const marks = await page.locator(".zone-items .mine.on").allTextContents();
  expect(marks.length, "rows that a kit names get a mark").toBeGreaterThan(0);
  expect(marks.some((text) => /^(?:Best kit: |Runner-up: )/.test(text)), "a mark says best kit or runner-up").toBe(true);
  expect(marks.join(" ")).toMatch(/(?:Tank|Melee damage|Shield caster|Archer|Caster tank|Caster)(?:, all tiers| \+\d+)/);
  expect(await page.evaluate((key) => window.localStorage.getItem(key), TRIO_KEY)).toBe("pal-mnk-ber");
  await page.reload();
  await expect(page.locator("#mine-c1")).toHaveValue("PAL");
  await expect(page.locator("#mine-c3")).toHaveValue("BER");
  await expect(page.locator("#mine-status")).toContainText("For Paladin / Monk / Berserker:");
  await page.getByRole("button", { name: "Clear" }).click();
  await expect(page.locator("#mine-status")).toHaveText("");
  await expect(page.locator(".zone-items .mine.on")).toHaveCount(0);
  expect(await page.evaluate((key) => window.localStorage.getItem(key), TRIO_KEY)).toBe(null);
  expect(watch.problems()).toEqual([]);
});

test("a mark of the trio wraps and is never cut: all of its words are in its row, at every width", async ({ page }) => {
  await zoneWithMarks(page);
  await choose(page, "PAL", "MNK", "BER");
  const marks = page.locator(".zone-items .mine.on:not(:empty)");
  await expect(marks.first()).toBeVisible();
  const cut = await marks.evaluateAll((nodes) => nodes.filter((node) => node.scrollWidth > node.clientWidth + 1 || node.scrollHeight > node.clientHeight + 1).map((node) => node.textContent));
  expect(cut, "no mark has a part that is out of its box").toEqual([]);
  const titled = await marks.evaluateAll((nodes) => nodes.filter((node) => node.hasAttribute("title")).length);
  expect(titled, "nothing of a mark is only in a title, which a phone cannot show").toBe(0);
});

test("a choice of the same class twice is said in words and marks nothing", async ({ page }) => {
  await zoneWithMarks(page);
  await choose(page, "PAL", "PAL", "MNK");
  await expect(page.locator("#mine-status")).toHaveText("Choose three different classes.");
  await expect(page.locator(".zone-items .mine.on")).toHaveCount(0);
});

test("the control is reached and used with the keyboard", async ({ page }) => {
  await zoneWithMarks(page);
  await page.locator("#mine-c1").focus();
  await page.keyboard.press("Tab");
  await expect(page.locator("#mine-c2")).toBeFocused();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(page.getByRole("button", { name: "Clear" })).toBeFocused();
  for (const select of ["#mine-c1", "#mine-c2", "#mine-c3"]) expect((await page.locator(select).boundingBox()).height, `${select} is as high as a finger`).toBeGreaterThanOrEqual(43.5);
});

test("a trio kept in the browser does not move the page when its marks come, on a phone", async ({ page }) => {
  test.skip(page.viewportSize().width > 600, "a phone is where the rows are narrow and the marks could make them taller");
  await page.addInitScript((key) => window.localStorage.setItem(key, "pal-mnk-ber"), TRIO_KEY);
  await page.addInitScript(() => {
    window.__shifts = [];
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) window.__shifts.push(entry.value);
    }).observe({ type: "layout-shift", buffered: true });
  });
  // a slow network: the file of the trio comes well after the first paint
  await page.route("**/marks.json", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 700));
    await route.continue();
  });
  await listedZones(page).then(async (zones) => open(page, zones[0].href));
  await expect(page.locator(".zone-items .mine.on").first()).toBeVisible();
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  const shifts = await page.evaluate(() => window.__shifts);
  expect(shifts.reduce((total, value) => total + value, 0), `layout shifts: ${JSON.stringify(shifts)}`).toBeLessThan(0.001);
});

test("a zone page with no trio chosen does not shift when its script starts, on a phone", async ({ page }) => {
  test.skip(page.viewportSize().width > 600, "a phone is where a late control would push the list");
  await page.addInitScript(() => {
    window.__shifts = [];
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) window.__shifts.push(entry.value);
    }).observe({ type: "layout-shift", buffered: true });
  });
  await listedZones(page).then(async (zones) => open(page, zones[0].href));
  await expect(page.locator("#mine-c1")).toBeEnabled();
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  const shifts = await page.evaluate(() => window.__shifts);
  expect(shifts.reduce((total, value) => total + value, 0), `layout shifts: ${JSON.stringify(shifts)}`).toBeLessThan(0.001);
});

test("a trio that has no file is said in words, and the page keeps working @once", async ({ page }) => {
  await page.route("**/marks.json", (route) => route.fulfill({ status: 404, body: "" }));
  await zoneWithMarks(page);
  await choose(page, "PAL", "MNK", "BER");
  await expect(page.locator("#mine-status")).toHaveText("No kits are published for this trio.");
  await expect(page.locator(".zone-items .mine.on")).toHaveCount(0);
});

// ---- the page of an item ------------------------------------------------------------------------------------------------------------------------------

/** The first item of the first zone that some kit wears: the address of its page. */
async function wornItem(page) {
  await zoneWithMarks(page);
  const row = page.locator(".zone-items li", { has: page.locator(".worn") }).first();
  await expect(row, "the first zone has an item that kits wear").toBeVisible();
  return row.locator("a").first().getAttribute("href");
}

test("the page of an item opens with the sentence, and the detail of the trios is asked for only when it is opened", async ({ page, watch }, testInfo) => {
  const address = await wornItem(page);
  const asked = [];
  page.on("request", (request) => asked.push(new URL(request.url()).pathname));
  await open(page, address);
  const verdict = page.locator("#verdict");
  await expect(verdict).toContainText("Best in slot");
  const heading = await page.locator("main > h1").boundingBox();
  const sentence = await verdict.boundingBox();
  const facts = await page.locator("main > dl").first().boundingBox();
  expect(sentence.y, "the sentence comes right after the name").toBeGreaterThanOrEqual(heading.y + heading.height - 1);
  expect(sentence.y + sentence.height, "and before the facts").toBeLessThanOrEqual(facts.y + 1);
  await expect(page.locator("#use-worn")).toBeVisible();
  expect(asked.some((path) => path.startsWith("/data/item/")), "the file of the item is not asked for before the detail is opened").toBe(false);
  await page.locator("#use-more > summary").click();
  await expect(page.locator("#use-body h3").first()).toBeVisible();
  await expect(page.locator("#use-status")).toContainText("Listed below");
  expect(await page.locator("#use-body").evaluate((body) => body.closest("[aria-live], [role=status]") === null && body.querySelector("[aria-live]") === null), "the list is in no live region").toBe(true);
  expect(asked.filter((path) => path.startsWith("/data/item/")).length).toBe(1);
  await expect(page.locator('#use-body a[href^="/trio/"]').first()).toBeVisible();
  expect(await reachOf(page), "the detail is not wider than the window").toBeLessThanOrEqual(0);
  await axe(page, testInfo, { impacts: ["moderate", "serious", "critical"] });
  expect(watch.problems()).toEqual([]);
});

test("the detail names the visitor's own trio first when the browser has kept one", async ({ page }) => {
  const address = await wornItem(page);
  await page.addInitScript((key) => window.localStorage.setItem(key, "pal-mnk-ber"), TRIO_KEY);
  await open(page, address);
  await page.locator("#use-more > summary").click();
  await expect(page.locator(".mine-line")).toContainText("Your trio, Paladin / Monk / Berserker:");
});

test("the page of an item has its sources linked to the zones, and the link to find an upgrade from it", async ({ page }) => {
  const address = await wornItem(page);
  await open(page, address);
  const zones = page.locator('#sources a[href^="/zone/"]');
  expect(await zones.count(), "a zone of the sources is a link").toBeGreaterThan(0);
  await expect(page.locator("#upgrade a")).toHaveAttribute("href", "/#picker");
  await expect(page.locator("#upgrade a")).toHaveText("Find an upgrade from this");
  const [href] = await zones.evaluateAll((links) => links.map((link) => link.getAttribute("href")));
  await zones.first().click();
  await expect(page).toHaveURL(new RegExp(href.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
  await expect(page.locator("main")).toHaveAttribute("data-page", "zone");
});

// ---- the spoiler filter ----------------------------------------------------------------------------------------------------------------------------------

test.describe("with the filter on, in the fixture that has new items", () => {
  test.use({ baseURL: CATALOG_ORIGIN });

  test("a new item on a zone page is hidden behind a placeholder with a Show button, and the button shows its name", async ({ page, request }) => {
    await page.addInitScript((key) => window.localStorage.setItem(key, "1"), SPOIL_KEY);
    const index = await (await request.get("/zones/")).text();
    const links = [...index.matchAll(/href="(\/zone\/[^"]+\/)"/g)].map((found) => found[1]);
    let address = null;
    for (const href of [...new Set(links)]) {
      if ((await (await request.get(href)).text()).includes(' data-new="')) {
        address = href;
        break;
      }
    }
    expect(address, "a zone of the fixture has a new item").not.toBe(null);
    await open(page, address);
    await expect(page.locator("html")).toHaveAttribute("data-spoil-ready", "");
    const hidden = page.locator(".zone-items li[data-new]");
    const count = await hidden.count();
    expect(count).toBeGreaterThan(0);
    for (let n = 0; n < count; n += 1) await expect(hidden.nth(n)).toBeHidden();
    await expect(page.locator(".spoil-hold")).toHaveCount(count);
    const name = await hidden.first().evaluate((li) => li.querySelector("a").textContent);
    expect(await page.evaluate(() => document.body.innerText)).not.toContain(name);
    await page.locator(".spoil-hold .spoil-show").first().click();
    await expect(page.locator(".zone-items li[data-new][data-shown]").first()).toBeVisible();
    await expect(page.locator(".zone-items li[data-shown] a").first()).toHaveText(name);
  });

  test("a zone that only new items come from is out of the index and out of its own page, name and tab title with it, until it is shown", async ({ page }) => {
    await page.addInitScript((key) => window.localStorage.setItem(key, "1"), SPOIL_KEY);
    await open(page, "/zones/");
    await expect(page.locator("html")).toHaveAttribute("data-spoil-ready", "");
    const rows = page.locator(".zone-list li[data-new^='z-']");
    const count = await rows.count();
    expect(count, "the fixture has a zone that only new items come from").toBeGreaterThan(0);
    const [name, href] = await rows.first().evaluate((li) => [li.querySelector("a").textContent, li.querySelector("a").getAttribute("href")]);
    for (let n = 0; n < count; n += 1) await expect(rows.nth(n)).toBeHidden();
    expect(await page.evaluate(() => document.querySelector("main").innerText), "the index names no such zone").not.toContain(name);
    await open(page, href);
    await expect(page.locator("html")).toHaveAttribute("data-spoil-ready", "");
    await expect(page.locator("main")).toHaveAttribute("data-new-page", /^z-/);
    expect(await page.title(), "the tab does not name the zone").toBe("New item (hidden) | TrioForge");
    expect(await page.evaluate(() => document.querySelector("main").innerText), "the page names no such zone and lists nothing").not.toContain(name);
    for (const section of await page.locator("main > section").all()) await expect(section).toBeHidden();
    await page.locator("h1 .spoil-show").click();
    await expect(page.locator("h1")).toHaveText(name);
    expect(await page.title()).toContain(name);
    await expect(page.locator("main > section#mine")).toBeVisible();
  });

  test("the button of a new item in a block whose heading is hidden is not named after that heading", async ({ page, request }) => {
    await page.addInitScript((key) => window.localStorage.setItem(key, "1"), SPOIL_KEY);
    const index = await (await request.get("/zones/")).text();
    const links = [...new Set([...index.matchAll(/href="(\/zone\/[^"]+\/)"/g)].map((found) => found[1]))];
    let address = null;
    for (const href of links) {
      if (/<h3 id="[^"]+" data-new-also=/.test(await (await request.get(href)).text())) {
        address = href;
        break;
      }
    }
    expect(address, "a zone of the fixture has a creature that only new items have").not.toBe(null);
    await open(page, address);
    await expect(page.locator("html")).toHaveAttribute("data-spoil-ready", "");
    const headings = page.locator("h3[data-new-also]");
    const names = await headings.evaluateAll((nodes) => nodes.map((node) => node.textContent));
    for (let n = 0; n < names.length; n += 1) await expect(headings.nth(n)).toBeHidden();
    const labels = await page.locator(".spoil-hold .spoil-show").evaluateAll((buttons) => buttons.map((button) => button.getAttribute("aria-label")));
    expect(labels.length).toBeGreaterThan(0);
    for (const label of labels) for (const name of names) expect(label).not.toContain(name);
  });
});
