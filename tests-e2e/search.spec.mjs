// The search of the whole site in a real browser (Chromium), served with the production headers: the box in the header of every page, the list of answers that opens under it as the visitor types (items, trios, zones and
// creatures), the keyboard, a phone, the spoiler filter, the page of the search and the A to Z list of the items, and what a visitor with no script gets.
//
// The pages come from the fourth preview (playwright.config.mjs, CATALOG_ORIGIN): the fixture made from a small catalog of its own (pipeline/tests/preview_catalog.py), which names zones and creatures for six of its items
// and tags some as new. It has two trios built (Paladin / Monk / Berserker, and a copy of it for Paladin / Shadow Knight / Berserker). A test without @once runs in the four views of playwright.config.mjs (1280 and 360 px wide, light and dark).

import { CATALOG_ORIGIN } from "../playwright.config.mjs";
import { axe, expect, open, tabTo, test } from "./support.mjs";

test.use({ baseURL: CATALOG_ORIGIN });

const KEY = "trioforge-spoilers";
const BOX = { name: "Search the site" };
const INDEX = /\/data\/search\.json$/;
const CHUNK = /\/assets\/search-[A-Z0-9]+\.js$/;
/** What the fixture has: an item with a page, one that is new, a creature and a zone from the small catalog. */
const CROWN = { name: "Crown of the Vanguard", href: "/item/w90003/" };
const NEW_CROWN = { name: "Crown of the Tribunal", href: "/item/w90004/" };

const box = (page) => page.getByRole("combobox", BOX);
const plainBox = (page) => page.getByRole("searchbox", BOX);
const options = (page) => page.getByRole("listbox", { name: "Search results" }).getByRole("option");

/** Open a page, wait for the search to have started on it (the box is a combobox once the code and the index are in), and put the cursor in the box. */
async function start(page, path = "/") {
  await open(page, path);
  await plainBox(page).focus();
  await expect(box(page)).toBeVisible();
  await expect(box(page)).toHaveAttribute("aria-expanded", "false");
  return box(page);
}

test("the box of the header is a form that goes to the page of the search, on every page @once", async ({ page, request }) => {
  for (const path of ["/", "/trio/pal-mnk-ber/", "/item/w90003/", "/about/", "/rules/", "/sources/", "/changelog/", "/search/", "/items/", "/items/c/"]) {
    const response = await request.get(path);
    expect(response.status(), path).toBe(200);
    const html = await response.text();
    expect(html.match(/<form\b/g), path).toHaveLength(1);
    expect(html, path).toContain('<form id="site-search" class="site-search" role="search" action="/search/" method="get">');
  }
  const missing = await request.get("/no/such/page/");
  expect(missing.status()).toBe(404);
  expect(await missing.text(), "the 404 page offers the box too").toContain('<input id="site-q" name="q" type="search"');
  await open(page, "/about/");
  await expect(page.getByRole("search")).toHaveCount(1);
  await expect(plainBox(page)).toBeVisible();
});

test("nothing of the search is asked for until the box is used, and then once: its code and its index, from this site and nobody else", async ({ page, watch }) => {
  const asked = [];
  page.on("request", (request) => asked.push(request.url()));
  await open(page, "/");
  await page.waitForLoadState("networkidle");
  expect(asked.filter((url) => INDEX.test(url) || CHUNK.test(url))).toEqual([]);
  await plainBox(page).focus();
  await expect(box(page)).toBeVisible();
  await page.waitForLoadState("networkidle");
  await box(page).blur();
  await box(page).focus();
  expect(asked.filter((url) => INDEX.test(url))).toHaveLength(1);
  expect(asked.filter((url) => CHUNK.test(url))).toHaveLength(1);
  expect(await page.context().cookies()).toEqual([]);
  expect(watch.problems()).toEqual([]);
});

test("typing an item name opens the list, and the item's page is reached from it (on a phone, by a tap)", async ({ page, watch }) => {
  const field = await start(page, "/");
  await field.fill("crown vanguard");
  await expect(options(page)).toHaveCount(1);
  await expect(options(page).first()).toHaveText(`${CROWN.name} Head`);
  await expect(field).toHaveAttribute("aria-expanded", "true");
  await expect(page.getByRole("listbox", { name: "Search results" }).getByRole("group", { name: "Items" })).toBeVisible();
  const reach = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(reach, "no horizontal scroll with the list open").toBeLessThanOrEqual(0);
  await options(page).first().click();
  await expect(page).toHaveURL(new RegExp(`${CROWN.href}$`));
  await expect(page.locator("h1")).toContainText(CROWN.name);
  expect(watch.problems()).toEqual([]);
});

test("the words go in any order, are the start of a word, and ignore the case and the apostrophes", async ({ page }) => {
  const field = await start(page, "/");
  for (const typed of ["VANGUARD crown", "cro vang", "the crown vanguard", "ferrymans pike", "FERRYMAN'S"]) {
    await field.fill(typed);
    await expect(options(page).first(), typed).toBeVisible();
    await expect(options(page).first(), typed).toContainText(typed.toLowerCase().includes("ferry") ? "Ferryman's Pike" : CROWN.name);
  }
  await field.fill("zzzzz");
  await expect(options(page)).toHaveCount(0);
  await expect(field).toHaveAttribute("aria-expanded", "false");
});

test("three classes by their nicknames reach the page of the trio, with the keyboard @once", async ({ page }) => {
  const field = await start(page, "/");
  await field.fill("pally monk zerk");
  await expect(options(page)).toHaveCount(1);
  await expect(options(page).first()).toHaveText("Paladin / Monk / Berserker");
  await expect(page.getByRole("listbox", { name: "Search results" }).getByRole("group", { name: "Trios" })).toBeVisible();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/trio\/pal-mnk-ber\/$/);
  await open(page, "/about/");
  const again = await start(page, "/about/");
  await again.fill("zerker mnk pal");
  await again.press("Enter"); // (no answer chosen: the one clear answer, which is the trio)
  await expect(page).toHaveURL(/\/trio\/pal-mnk-ber\/$/);
});

test("sk pally zerk reaches the trio of the Shadow Knight, the Paladin and the Berserker, when it is built @once", async ({ page }) => {
  // the results of this fixture hold two trios: the fixture's, and a copy of it named for a trio that has a class with a pet, which is the trio of the Shadow Knight, the Paladin and the Berserker
  const field = await start(page, "/");
  await field.fill("sk pally zerk");
  await expect(options(page)).toHaveCount(1);
  await expect(options(page).first()).toHaveText("Paladin / Shadow Knight / Berserker");
  await expect(options(page).first()).toHaveAttribute("href", "/trio/pal-shd-ber/");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/trio\/pal-shd-ber\/$/);
});

test("the keyboard alone does it all: tab to the box, type, choose with the arrows, Enter, and Escape closes @once", async ({ page, watch }) => {
  await open(page, "/about/");
  await tabTo(page, "#site-q", 10);
  const field = box(page);
  await expect(field).toBeFocused();
  await page.keyboard.type("the");
  await expect(field).toHaveAttribute("aria-expanded", "true");
  const count = await options(page).count();
  expect(count).toBeGreaterThan(8); // (the best eight of the items, and the line that goes to all of them)
  await page.keyboard.press("ArrowDown");
  const first = options(page).first();
  await expect(first).toHaveAttribute("aria-selected", "true");
  await expect(field).toHaveAttribute("aria-activedescendant", (await first.getAttribute("id")) ?? "");
  await expect(field).toBeFocused();
  await page.keyboard.press("ArrowUp"); // (wraps to the last answer)
  await expect(options(page).last()).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("ArrowDown");
  await expect(first).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("Escape");
  await expect(field).toHaveAttribute("aria-expanded", "false");
  await expect(field).toHaveValue("the");
  await page.keyboard.press("Escape");
  await expect(field).toHaveValue("");
  await page.keyboard.type("crown van");
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(new RegExp(`${CROWN.href}$`));
  expect(watch.problems()).toEqual([]);
});

test("a long list shows the best eight of a group and a line that goes to the page with all of them", async ({ page }) => {
  const field = await start(page, "/");
  await field.fill("the");
  const links = options(page);
  expect(await links.count()).toBeGreaterThan(8);
  const more = links.filter({ hasText: /^See all \d+ items$/ });
  await expect(more).toHaveCount(1);
  await expect(more).toHaveAttribute("href", "/search/?q=the");
  await more.click();
  await expect(page).toHaveURL(/\/search\/\?q=the$/);
  await expect(page.locator("#search-results h2").first()).toHaveText(/^Items \(\d+\)$/);
  const shown = await page.locator("#search-results li").count();
  expect(shown).toBeGreaterThan(8);
  await expect(box(page)).toHaveValue("the");
});

test("zones and creatures are found, in groups after the items, and go to the pages the zones have", async ({ page }) => {
  const field = await start(page, "/");
  await field.fill("hole");
  const groups = page.getByRole("listbox", { name: "Search results" }).getByRole("group");
  await expect(groups.first()).toBeVisible();
  const hrefs = await options(page).evaluateAll((nodes) => nodes.map((node) => node.getAttribute("href")));
  expect(hrefs).toContain("/zone/the-hole/");
  expect(hrefs).toContain("/zone/plane-of-fear/#c-the-warden-of-the-hole"); // (the creature has "Hole" in its name and is in another zone: it goes to that zone's page)
  await field.fill("keeper");
  await expect(options(page)).toHaveCount(1);
  await expect(options(page).first()).toHaveText("a keeper Plane of Fear");
  await expect(options(page).first()).toHaveAttribute("href", "/zone/plane-of-fear/#c-a-keeper");
  await field.fill("tom bold");
  await expect(options(page).first()).toContainText("Tom 'the' <b>Bold</b> & Jerry");
  await expect(page.locator("#site-results b")).toHaveCount(0); // (a name with markup is text)
});

test("the page of the search shows every answer to the words in its address, in groups, and works without the box being touched", async ({ page, watch }, testInfo) => {
  await open(page, "/search/?q=crown");
  await expect(page.locator("#search-results h2")).toHaveText(["Items (2)"]);
  await expect(page.locator("#search-results a")).toHaveText([/Crown of the Tribunal/, /Crown of the Vanguard/]);
  await expect(box(page)).toHaveValue("crown");
  await expect(page.locator("#search-results .lead")).toHaveText('2 results for "crown".');
  await axe(page, testInfo, { impacts: ["moderate", "serious", "critical"] });
  await open(page, "/search/?q=zzzzz");
  await expect(page.locator("#search-results")).toHaveText('Nothing matches "zzzzz".');
  await open(page, "/search/");
  await expect(page.locator("#search-results")).toHaveText("");
  expect(watch.problems()).toEqual([]);
});

test("a new item is not offered while the spoiler switch is on, nor is a zone or a creature only new items have, and it is again when the switch is off", async ({ page }) => {
  await page.addInitScript((key) => window.localStorage.setItem(key, "1"), KEY);
  const field = await start(page, "/");
  await field.fill("tribunal");
  await expect(options(page)).toHaveCount(0);
  await expect(field).toHaveAttribute("aria-expanded", "false");
  expect(await page.evaluate(() => document.getElementById("site-results").textContent)).not.toContain("Tribunal");
  await field.fill("crown");
  await expect(options(page)).toHaveCount(1);
  await expect(options(page).first()).toContainText(CROWN.name);
  await page.getByLabel("Hide new items (spoilers)").setChecked(false, { force: true });
  await field.focus();
  await field.fill("tribunal");
  await expect(options(page).first()).toContainText(NEW_CROWN.name);
  await page.getByLabel("Hide new items (spoilers)").setChecked(true, { force: true });
  await field.focus();
  await field.fill("tribuna");
  await expect(options(page)).toHaveCount(0);
});

test("the page of the search follows the spoiler switch, and keeps a new item out of the accessibility tree while it is on", async ({ page }) => {
  await page.addInitScript((key) => window.localStorage.setItem(key, "1"), KEY);
  await open(page, "/search/?q=tribunal");
  await expect(page.locator("#search-results")).toHaveText('Nothing matches "tribunal".');
  await page.getByLabel("Hide new items (spoilers)").setChecked(false, { force: true });
  await expect(page.locator("#search-results a").first()).toContainText(NEW_CROWN.name);
  await page.getByLabel("Hide new items (spoilers)").setChecked(true, { force: true });
  await expect(page.locator("#search-results")).toHaveText('Nothing matches "tribunal".');
});

test("what a screen reader is told: the box is a combobox with a popup, and the number of answers is said once the typing stops", async ({ page }) => {
  const field = await start(page, "/");
  await expect(field).toHaveAttribute("aria-autocomplete", "list");
  await expect(field).toHaveAttribute("aria-controls", "site-results");
  await field.fill("crown");
  await expect(page.locator("#site-search-status")).toHaveText("2 results: 2 items.");
  await expect(page.locator("#site-search-status")).toHaveAttribute("role", "status");
  await field.fill("zzzzz");
  await expect(page.locator("#site-search-status")).toHaveText("No results.");
});

test("the list passes axe, is as wide as the window at most, and its answers are targets of 44 pixels", async ({ page }, testInfo) => {
  const field = await start(page, "/trio/pal-mnk-ber/");
  await field.fill("the");
  await expect(options(page).first()).toBeVisible();
  await axe(page, testInfo, { impacts: ["moderate", "serious", "critical"] });
  const boxes = await options(page).evaluateAll((nodes) => nodes.map((node) => node.getBoundingClientRect()).map((r) => ({ left: r.left, right: r.right, height: r.height })));
  const width = await page.evaluate(() => document.documentElement.clientWidth);
  for (const one of boxes) {
    expect(one.left).toBeGreaterThanOrEqual(0);
    expect(one.right).toBeLessThanOrEqual(width);
    expect(one.height).toBeGreaterThanOrEqual(43.5);
  }
});

test("every link of the pages of the lists is a target of 44 pixels: the items of a letter, the letters, and the answers of the page of the search", async ({ page }) => {
  for (const path of ["/items/s/", "/items/", "/search/?q=the"]) {
    await open(page, path);
    await page.locator("main .item-list a, main .letters a").first().waitFor(); // (the answers of the page of the search are drawn by the code that comes after the page)
    const heights = await page.evaluate(() => [...document.querySelectorAll("main .item-list a, main .letters a")].map((a) => ({ text: a.textContent.trim().slice(0, 30), height: a.getBoundingClientRect().height })));
    expect(heights.length, path).toBeGreaterThan(5);
    for (const one of heights) expect(one.height, `${path}: ${one.text}`).toBeGreaterThanOrEqual(43.5);
  }
});

test("the page of the search follows the filter when it is turned on or off in another tab", async ({ page, context }) => {
  await open(page, "/search/?q=tribunal");
  await expect(page.locator("#search-results a").first()).toContainText(NEW_CROWN.name);
  const other = await context.newPage();
  await other.goto("/about/");
  await other.evaluate((key) => window.localStorage.setItem(key, "1"), KEY);
  await expect(page.locator("#search-results")).toHaveText('Nothing matches "tribunal".');
  await expect(page.getByLabel("Hide new items (spoilers)")).toBeChecked();
  await expect(page.locator("#search-results")).not.toContainText("Tribunal");
  await other.evaluate((key) => window.localStorage.removeItem(key), KEY);
  await expect(page.locator("#search-results a").first()).toContainText(NEW_CROWN.name);
  await other.close();
});

test("opening the box moves nothing: the header has the same height before and after, and the page does not shift", async ({ page }) => {
  await page.addInitScript(() => {
    window.__shifts = [];
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) window.__shifts.push(entry.value);
    }).observe({ type: "layout-shift", buffered: true });
  });
  await open(page, "/trio/pal-mnk-ber/");
  const header = () => page.evaluate(() => document.querySelector(".site-header").getBoundingClientRect().height);
  const before = await header();
  const field = await start(page, "/trio/pal-mnk-ber/");
  await field.fill("the");
  await expect(options(page).first()).toBeVisible();
  expect(await header()).toBe(before);
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  const shifts = await page.evaluate(() => window.__shifts);
  expect(shifts.reduce((total, value) => total + value, 0), `layout shifts: ${JSON.stringify(shifts)}`).toBeLessThan(0.001);
});

test("the header holds on a phone as it did: the first row of the kit is on the first screen, and no page is wider than the window @once", async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await open(page, "/trio/pal-mnk-ber/");
  const first = await page.locator("#kit-body tr").first().boundingBox();
  const festival = (await page.evaluate(() => document.documentElement.hasAttribute("data-season"))) ? 56 : 0; // (in the weeks the header has a row of the festival's buttons more, 56 px at most)
  expect(first.y + first.height).toBeLessThanOrEqual(740 + festival);
  for (const width of [320, 360, 390]) {
    await page.setViewportSize({ width, height: 740 });
    for (const path of ["/", "/search/?q=the", "/items/s/"]) {
      await open(page, path);
      const reach = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      expect(reach, `${path} at ${width}`).toBeLessThanOrEqual(0);
    }
  }
});

test("the list of the items, A to Z: the letters, a page for each, every item linked, and the new ones out of it while the switch is on", async ({ page }, testInfo) => {
  await open(page, "/items/");
  const letters = await page.locator('nav[aria-label="Items by letter"] a').allTextContents();
  expect(letters.length).toBeGreaterThan(5);
  await axe(page, testInfo, { impacts: ["moderate", "serious", "critical"] });
  await page.getByRole("link", { name: "C", exact: true }).click();
  await expect(page).toHaveURL(/\/items\/c\/$/);
  await expect(page.locator("h1")).toHaveText("Items beginning with C");
  await expect(page.getByRole("link", { name: "C", exact: true })).toHaveAttribute("aria-current", "page");
  await expect(page.locator(".item-list a", { hasText: NEW_CROWN.name })).toBeVisible();
  await expect(page.locator(".spoil-only")).toBeHidden();
  await page.getByLabel("Hide new items (spoilers)").setChecked(true, { force: true });
  await expect(page.locator(".item-list a", { hasText: NEW_CROWN.name })).toHaveCount(1);
  await expect(page.locator(".item-list a", { hasText: NEW_CROWN.name })).toBeHidden();
  await expect(page.locator(".item-list a", { hasText: CROWN.name })).toBeVisible();
  await expect(page.locator(".spoil-only")).toBeVisible();
  await page.locator(".item-list a", { hasText: CROWN.name }).click();
  await expect(page).toHaveURL(new RegExp(`${CROWN.href}$`));
});

test.describe("with no script", () => {
  test.use({ javaScriptEnabled: false });

  test("the box is a plain form: it goes to the page of the search, which says search needs scripts and offers the two lists @once", async ({ page }) => {
    await page.goto("/about/");
    await plainBox(page).fill("crown vanguard");
    await plainBox(page).press("Enter");
    await expect(page).toHaveURL(/\/search\/\?q=crown\+vanguard$/);
    await expect(page.locator("#search-scripts")).toContainText("Search needs scripts");
    await expect(page.getByRole("link", { name: "every trio" })).toHaveAttribute("href", "/#live-h");
    await page.getByRole("link", { name: "every item that has a page, A to Z" }).click();
    await expect(page).toHaveURL(/\/items\/$/);
    await page.getByRole("link", { name: "C", exact: true }).click();
    await page.getByRole("link", { name: CROWN.name }).click();
    await expect(page).toHaveURL(new RegExp(`${CROWN.href}$`));
  });

  test("the 404 page has the box, as a form that goes to the page of the search @once", async ({ page }) => {
    const response = await page.goto("/no/such/page/");
    expect(response?.status()).toBe(404);
    await plainBox(page).fill("pike");
    await page.getByRole("button", { name: "Search" }).click();
    await expect(page).toHaveURL(/\/search\/\?q=pike$/);
  });
});
