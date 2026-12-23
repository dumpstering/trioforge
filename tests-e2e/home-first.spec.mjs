// The home page as a first visit, on a 390 px phone (Chromium, touch), served by `wrangler pages dev` with the production headers: the picture at the top does not take a screen, the picker is
// where the thumb is, the third class chosen points at the trio, and the three cards under the picker do what they say. The window is the same in every project (the tests say so themselves), so each runs once.
//
// The tests take the trios from the optimizer's manifest and the classes from the chips, so they run unchanged on the fixture (one trio built) and on real results.

import { builtTrios } from "./trios.mjs";
import { axe, expect, open, test } from "./support.mjs";

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

/** The chips to tap for a trio: its three class codes, as the home page writes them. */
const codesOf = (slug) => slug.split("-").map((code) => code.toUpperCase());

async function tapClasses(page, slug) {
  for (const code of codesOf(slug)) await page.locator(`#class-${code}`).tap();
}

test("the picture at the top is a small one on a phone, and the picker starts on the first screen @once", async ({ page, watch }) => {
  await open(page, "/");
  const shot = await page.locator(".intro .shot:visible").boundingBox(); // (the picture of the home page, or in the weeks the sleigh that takes its place: one figure is shown)
  expect(shot, "the picture is in the page").not.toBeNull();
  const season = await page.evaluate(() => document.documentElement.hasAttribute("data-season"));
  // (in the weeks the sleigh is the whole picture, as wide as the column allows: 338 x 169 px and its frame, 358 x 189, on a 390 px phone; the small picture's cap was 100 px)
  expect(shot.height, "a picture that is not a screen (the first screen is 844 px high)").toBeLessThanOrEqual(season ? 190 : 100);
  const search = await page.locator("#trio-search").boundingBox();
  // (in the weeks the title banner, the row of the festival's buttons and the sleigh's extra height over the small picture's 78 px stand above the picker)
  const festival = season ? 56 + (await page.locator(".yule-banner").evaluate((node) => node.getBoundingClientRect().height)) + (shot.height - 78) : 0;
  expect(search.y + search.height, "the search box of the picker is on the first screen").toBeLessThanOrEqual(844 + festival);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), "no sideways scroll").toBe(0);
  expect(watch.problems()).toEqual([]);
});

test("the third class that is tapped puts a big link to the trio where the thumb is, and following it opens the trio @once", async ({ page, request, watch }) => {
  const [slug] = await builtTrios(request);
  await open(page, "/");
  await tapClasses(page, slug);
  const link = page.locator("#picker-status a");
  await expect(link).toBeVisible();
  await expect(link).toHaveAttribute("href", `/trio/${slug}/`);
  const box = await link.boundingBox();
  expect(box.y, "the link is on the screen, with no scrolling by the visitor").toBeGreaterThanOrEqual(0);
  expect(box.y + box.height).toBeLessThanOrEqual(844);
  expect(box.height, "a target of at least 44 px").toBeGreaterThanOrEqual(44);
  expect(box.width, "and as wide as the picker").toBeGreaterThan(300);
  await link.tap();
  await expect(page).toHaveURL(new RegExp(`/trio/${slug}/$`));
  await expect(page.locator("h1")).toContainText("best gear");
  expect(watch.problems()).toEqual([]);
});

test("the cards: the first takes the visitor to the search box of the picker, the second asks for the Upgrade section of the trio that is picked, and the lookup is offered only where the page has one @once", async ({ page, request, watch }, testInfo) => {
  const [slug] = await builtTrios(request);
  await open(page, "/");
  const cards = page.locator("#entries li");
  await expect(cards).toHaveCount(3);
  await expect(cards.nth(0).locator("a")).toHaveText("Best kit for my trio");
  await expect(cards.nth(1).locator("a")).toHaveText("Upgrade from the gear I own");
  await expect(cards.nth(1).locator("p")).toContainText(/nothing is sent or kept unless you choose/i);
  await expect(cards.nth(1).locator("p")).not.toContainText(/nothing is stored/i);
  // the site has the search box in the header and the page of the items, so the third card is there (a build with neither has no card for it: the test of the build holds that, and the cards' own unit test the script's part)
  await expect(cards.nth(2).locator("a")).toHaveText("Look up an item");
  await expect(page.locator("#entries li:visible")).toHaveCount(3);
  for (const link of await page.locator("#entries li:visible a").all()) expect((await link.boundingBox()).height, "a target of at least 44 px").toBeGreaterThanOrEqual(44);
  await axe(page, testInfo);

  // 1. the picker
  await cards.nth(0).locator("a").tap();
  await expect(page.locator("#trio-search")).toBeFocused();
  // 2. the Upgrade section of the trio that is picked
  await cards.nth(1).locator("a").tap();
  await expect(page.locator("#trio-search")).toBeFocused();
  await expect(page.locator("#picker-goal")).toContainText("Upgrade");
  await expect(page.locator("#trio-search")).toHaveAttribute("aria-describedby", "trio-search-hint picker-goal");
  await tapClasses(page, slug);
  const link = page.locator("#picker-status a");
  await expect(link).toHaveAttribute("href", `/trio/${slug}/#upgrade`);
  await expect(link).toContainText("upgrade");
  await link.tap();
  await expect(page).toHaveURL(new RegExp(`/trio/${slug}/#upgrade$`));
  await expect(page.locator("#upgrade-h")).toBeInViewport();
  expect(watch.problems()).toEqual([]);
});

test("the lookup card is shown when the header has a search box, and puts the focus in it @once", async ({ page, watch }) => {
  await open(page, "/");
  const card = page.locator("#entries li").nth(2);
  await expect(card).toBeVisible();
  await expect(card.locator("a")).toHaveText("Look up an item");
  expect((await card.locator("a").boundingBox()).height, "a target of at least 44 px").toBeGreaterThanOrEqual(44);
  await card.locator("a").tap();
  await expect(page.locator("#site-q")).toBeFocused();
  await expect(page).toHaveURL(/\/$/);
  expect(watch.problems()).toEqual([]);
});

// Small phones and a larger text size (the browser's own setting is a larger root size: the page is written in rem): the cards do not make the page scroll sideways, the line of words under the chips stays
// in its place and never lies over a chip, and the link that the third class makes is kept at the bottom of the window on a solid ground with room kept above it.
for (const [width, height, size] of [[320, 568, "100%"], [360, 640, "100%"], [360, 640, "150%"], [320, 568, "125%"]]) {
  test(`the picker and the cards on a ${width} px phone at a text size of ${size}: nothing scrolls sideways, the words stay under the chips, and the link keeps a solid ground @once`, async ({ page, request, watch }) => {
    const [slug] = await builtTrios(request);
    await page.setViewportSize({ width, height });
    await open(page, "/");
    await page.evaluate((value) => { document.documentElement.style.fontSize = value; }, size); // (set through the style object: the page's policy allows that, and not a style element)
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth), "no sideways scroll").toBe(0);
    const cards = await page.locator("#entries li:visible").evaluateAll((nodes) => nodes.map((node) => node.getBoundingClientRect().right));
    for (const right of cards) expect(right, "a card ends inside the window").toBeLessThanOrEqual(width);
    // the link that what is typed makes is kept at the bottom of the window, where the search box may stand: the box is not left under it
    await page.locator("#trio-search").fill(slug.split("-").join(" "));
    await expect(page.locator("#picker-status a")).toBeVisible();
    const covered = await page.evaluate(() => {
      const box = document.getElementById("trio-search").getBoundingClientRect();
      const over = document.querySelector("#picker-status a").getBoundingClientRect();
      return box.left < over.right && box.right > over.left && box.top < over.bottom && box.bottom > over.top;
    });
    expect(covered, "the search box is not under the link").toBe(false);
    await page.locator("#trio-search").fill("");
    await expect(page.locator("#picker-status")).toHaveText("");
    const [first] = codesOf(slug);
    await page.locator(`#class-${first}`).tap();
    const status = page.locator("#picker-status");
    await expect(status).toHaveText(/^Pick 2 more classes\.$/);
    expect(await status.evaluate((node) => getComputedStyle(node).position), "words are not kept at the bottom of the window").toBe("static");
    const overlaps = await page.evaluate(() => {
      const words = document.getElementById("picker-status").getBoundingClientRect();
      return [...document.querySelectorAll("#picker .chip")].filter((chip) => {
        const box = chip.getBoundingClientRect();
        return box.left < words.right && box.right > words.left && box.top < words.bottom && box.bottom > words.top;
      }).length;
    });
    expect(overlaps, "the words lie over no chip").toBe(0);
    for (const code of codesOf(slug).slice(1)) await page.locator(`#class-${code}`).tap();
    const link = page.locator("#picker-status a");
    await expect(link).toBeVisible();
    expect(await status.evaluate((node) => getComputedStyle(node).position), "the link is kept at the bottom of the window").toBe("sticky");
    const ground = await link.evaluate((node) => getComputedStyle(node).backgroundColor);
    expect(ground, "a solid ground").toMatch(/^rgb\(/);
    const box = await link.boundingBox();
    expect(box.y + box.height, "the link is inside the window").toBeLessThanOrEqual(height);
    expect(box.width, "and as wide as the picker").toBeGreaterThan(width * 0.7);
    // a chip that takes the focus is not left under the link
    const lowest = await page.evaluate(() => {
      const checked = [...document.querySelectorAll("#picker .chip input:checked")];
      checked.sort((a, b) => b.getBoundingClientRect().top - a.getBoundingClientRect().top);
      return checked[0].id;
    });
    await page.evaluate((id) => document.getElementById(id).focus(), lowest);
    const [chip, over] = await page.evaluate((id) => [document.querySelector(`label[for="${id}"]`).getBoundingClientRect().toJSON(), document.querySelector("#picker-status a").getBoundingClientRect().toJSON()], lowest);
    const across = chip.left < over.right && chip.right > over.left ? Math.min(chip.bottom, over.bottom) - Math.max(chip.top, over.top) : 0;
    const hidden = across > chip.height / 4; // (the ring of the link may touch the edge of a chip that ends where the link begins: a quarter of the chip is the most that is let go)
    expect(hidden, `the chip that has the focus is not under the link (${across} px of ${chip.height})`).toBe(false);
    expect(watch.problems()).toEqual([]);
  });
}

test("the cards and the strip of what is new are there with no script, and the first two lead to the list of the trios @once", async ({ browser, baseURL }) => {
  const context = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 390, height: 844 }, baseURL });
  const page = await context.newPage();
  await page.goto("/");
  await expect(page.locator("#entries li")).toHaveCount(3);
  await expect(page.locator("#entries li:visible")).toHaveCount(3); // (a lookup is a promise: with no script the third card is a plain link to the page of the items, which the site has)
  await expect(page.locator("#entries li").nth(2).locator("a")).toHaveAttribute("href", "/items/");
  await expect(page.locator("#entries li").nth(0).locator("p")).not.toContainText(/above/);
  await expect(page.locator("#news h2")).toHaveText("New this patch");
  await expect(page.locator("#news li")).not.toHaveCount(0);
  await expect(page.locator("#entries li").nth(0).locator("a")).toHaveAttribute("href", "#live-h");
  await context.close();
});
