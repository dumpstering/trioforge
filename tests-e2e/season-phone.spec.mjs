// The look every visitor has from 14 December to 6 January, on a phone and on a wide window: the checks that the other specs make on the plain look (they run on a day outside the weeks: tests-e2e/support.mjs) are made
// again here with the clock inside the weeks, so that the festival cannot push the answer off a phone's first screen, make a page wider than the window, or move what is on the page while its code starts.
//
//  * on a phone (360 x 740) the heading of a trio page and its first row of the kit still end on the first screen, and the festival adds no more height above them than the row of its buttons, 56 px (the string of lights
//    is in the header, behind its words, the mistletoe is at the foot of the page, the border of vines is for a wide window, and the festival's buttons are a row of the header: the page of a build of partial results,
//    which has a banner of its own that a release never has, is given the banner's height more of first screen);
//  * nothing reaches past the window at 360 px on the home, trio, item, about and 404 pages;
//  * the class picker of the home page starts no more than the title banner's own height, the row of buttons (56 px) and the sleigh picture's extra height over the plain picture's small box lower than it does out of the weeks;
//  * no festive piece moves when the page script starts (the mistletoe hangs from the header, whose theme button the script shows: its room is kept), and the page's own layout shifts are no more than out of the weeks.
//
// The same checks can be run on any other spec with TRIOFORGE_LOOK=season in the environment (tests-e2e/support.mjs).

import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, lookAt, open, PLAIN_LOOK, ROOT, SEASON_LOOK, test, TRIO } from "./support.mjs";

test.use({ look: SEASON_LOOK, timezoneId: "UTC" });

/** The natural size of the sleigh picture, read from the header of its file (the art folder holds it under the name the build gives it a hash of). */
const HERO_NATURAL = (() => {
  const png = readFileSync(resolve(ROOT, "pipeline", "trioforge", "site", "static", "art", "yule-hero.png"));
  return { width: png.readUInt32BE(16), height: png.readUInt32BE(20) };
})();

const PHONE = { width: 360, height: 740 };
const DESKTOP = { width: 1280, height: 800 };

/** A second page of the same visitor, looking at the site on a day outside the weeks (the page of the test has the clock of the weeks). */
async function plainPage(page, viewport) {
  const other = await page.context().newPage();
  await lookAt(other, PLAIN_LOOK);
  await other.setViewportSize(viewport);
  return other;
}

/** Open the page of an address the site has no file for (it answers 404): the way open() opens a page, but for its status. */
async function openLost(page, path) {
  await page.goto(path, { waitUntil: "commit" });
  await expect(page.locator("#theme-toggle")).toBeVisible({ timeout: 20_000 });
  await page.waitForLoadState("load");
}

const bottoms = (page) =>
  page.evaluate(() => {
    const bottom = (selector) => {
      const node = document.querySelector(selector);
      return node ? Math.round(node.getBoundingClientRect().bottom + window.scrollY) : null;
    };
    return { header: bottom(".site-header"), heading: bottom("#wear-h"), row: bottom("#kit-body tr") };
  });

test.describe("a phone, in the weeks", () => {
  test.use({ viewport: PHONE });

  test("has the answer of a trio page on its first screen, and the festival adds no more than the row of its buttons above it @once", async ({ page }) => {
    await open(page, TRIO);
    expect(await page.evaluate(() => document.documentElement.getAttribute("data-season")), "the page is in the season").toBe("yule");
    await expect(page.locator("#kit-body tr").first()).toBeVisible();
    const season = await bottoms(page);
    const banner = await page.evaluate(() => Math.round(document.querySelector(".preview-banner")?.getBoundingClientRect().height ?? 0)); // (a preview of partial results has a banner in the header that a release does not have)
    expect(season.heading, `the heading ends at ${season.heading}`).toBeLessThanOrEqual(PHONE.height + banner);
    expect(season.row, `the first row ends at ${season.row}`).toBeLessThanOrEqual(PHONE.height + banner);
    const other = await plainPage(page, PHONE);
    await open(other, TRIO);
    await expect(other.locator("#kit-body tr").first()).toBeVisible();
    const plain = await bottoms(other);
    await other.close();
    test.info().annotations.push({ type: "first screen", description: `in the weeks: header ${season.header}, heading ${season.heading}, first row ${season.row}; out of them: ${plain.header}, ${plain.heading}, ${plain.row}` });
    expect(season.header - plain.header, "the header is taller by the row of buttons and no more than 56 px").toBeLessThanOrEqual(56);
    expect(season.row - plain.row, "the first row ends no more than that lower").toBeLessThanOrEqual(56);
  });

  test("has no page wider than the window, on the home, trio, item, about and 404 pages @once", async ({ page }) => {
    await open(page, TRIO);
    const item = await page.locator('a[href^="/item/"]').first().getAttribute("href");
    expect(item, "the trio page links an item page").toMatch(/^\/item\//);
    for (const path of ["/", TRIO, item, "/about/", "/no-such-address-has-a-page-here/"]) {
      if (path.includes("no-such-address")) await openLost(page, path);
      else await open(page, path);
      await page.waitForLoadState("networkidle");
      const wide = await page.evaluate(() => ({ reach: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth), window: document.documentElement.clientWidth, season: document.documentElement.getAttribute("data-season") }));
      expect(wide.season, `${path} is in the season`).toBe("yule");
      expect(wide.reach, `${path} reaches ${wide.reach} px in a window of ${wide.window}`).toBeLessThanOrEqual(wide.window);
    }
  });

  test("starts the class picker of the home page no more than the title banner's height lower than out of the weeks @once", async ({ page }) => {
    await open(page, "/");
    const pickerTop = (target) => target.evaluate(() => Math.round(document.querySelector("#picker").getBoundingClientRect().top + window.scrollY));
    const season = await pickerTop(page);
    const banner = await page.locator(".yule-banner").evaluate((node) => Math.round(node.getBoundingClientRect().height));
    expect(banner, "the banner is there").toBeGreaterThan(50);
    const sleigh = await page.locator(".shot-yule-hero").evaluate((node) => Math.round(node.getBoundingClientRect().height));
    const other = await plainPage(page, PHONE);
    await open(other, "/");
    const plain = await pickerTop(other);
    const small = await other.locator(".shot-hero-trio").evaluate((node) => Math.round(node.getBoundingClientRect().height));
    await other.close();
    test.info().annotations.push({ type: "picker", description: `starts at ${season} in the weeks and ${plain} out of them; the banner is ${banner} px high, the sleigh ${sleigh} px and the plain picture ${small} px` });
    // (at 360 px: the picker starts 263 px lower in the weeks, where the allowance was the banner and the buttons, 172 px: the sleigh is 174 px high with its frame and the plain picture's box 78)
    expect(season - plain, `the picker is ${season - plain} px lower, the banner ${banner} px high, the row of buttons 56 px at most and the sleigh ${sleigh - small} px taller than the plain picture`).toBeLessThanOrEqual(banner + 56 + (sleigh - small));
  });

  test("has the festival's buttons in a row of the header, in the window, and none in the footer @once", async ({ page }) => {
    await open(page, TRIO);
    const header = page.locator(".site-header");
    await expect(header.getByRole("button", { name: "Festive art: on" })).toBeVisible();
    await expect(header.getByRole("button", { name: "Effects: off" })).toBeVisible();
    expect(await page.locator(".foot-festive").count(), "the footer has no copy").toBe(0);
    for (const name of ["Festive art: on", "Effects: off"]) {
      expect(await header.getByRole("button", { name }).evaluate((node) => node.getBoundingClientRect().right <= document.documentElement.clientWidth), `${name} is in the window`).toBe(true);
    }
  });
});

/** The sleigh picture of the home page as the page draws it (run in the page): its box, the image inside the box (the size and the place of the background), every box round it that could cut it, the room the column has for it and what it is drawn with. */
const SLEIGH = () => {
  const art = document.querySelector(".shot-yule-hero .art-yule-hero");
  const frame = document.querySelector(".shot-yule-hero");
  const style = getComputedStyle(art);
  const rect = (r) => ({ left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width, height: r.height });
  const box = rect(art.getBoundingClientRect());
  const length = (text, whole) => (text.endsWith("%") ? (parseFloat(text) / 100) * whole : parseFloat(text));
  const [sw, sh = sw] = style.backgroundSize.split(" ");
  const drawn = { width: length(sw, box.width), height: length(sh, box.height) };
  const [px, py = px] = style.backgroundPosition.split(" ");
  drawn.left = box.left + length(px, box.width - drawn.width);
  drawn.top = box.top + length(py, box.height - drawn.height);
  const cutters = [];
  for (let node = art.parentElement; node && node !== document.documentElement; node = node.parentElement) {
    const s = getComputedStyle(node);
    if (s.overflowX !== "visible" || s.overflowY !== "visible" || s.clipPath !== "none" || /paint|strict|content/.test(s.contain)) cutters.push({ what: `${node.tagName.toLowerCase()}.${node.className}`, ...rect(node.getBoundingClientRect()) });
  }
  const intro = document.querySelector(".intro");
  const is = getComputedStyle(intro);
  const fs = getComputedStyle(frame);
  const around = ["borderLeftWidth", "borderRightWidth", "paddingLeft", "paddingRight"].reduce((sum, key) => sum + parseFloat(fs[key]), 0);
  const main = document.querySelector("main").getBoundingClientRect();
  return {
    box,
    drawn,
    cutters,
    room: intro.clientWidth - parseFloat(is.paddingLeft) - parseFloat(is.paddingRight) - around,
    rendering: style.imageRendering,
    axis: (main.left + main.right) / 2,
    reach: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - document.documentElement.clientWidth,
  };
};

// The sleigh picture of the home page on a phone, in the weeks: the whole picture (never cut), centred, with its frame, at its natural size where the column has the room and otherwise scaled down, keeping its proportions, to the room
// it has (smoothly: a scale that is not a whole one is only for shrinking), with its height reserved before the picture is there. From 37.51 rem the picture is whole at a whole scale (tests-e2e/season-maximum.spec.mjs).
test.describe("the sleigh picture of the home page on a phone, in the weeks", () => {
  for (const width of [360, 390, 430, 600]) {
    test(`is whole, in its own proportions, as wide as the column allows (its natural size at the most) and centred at ${width} px @once`, async ({ page }) => {
      await page.setViewportSize({ width, height: 844 });
      await open(page, "/");
      await page.waitForLoadState("networkidle");
      const c = await page.evaluate(SLEIGH);
      const natural = HERO_NATURAL.width / HERO_NATURAL.height;
      const near = (a, b) => Math.abs(a - b) <= 0.5;
      expect(Math.abs(c.box.width / c.box.height / natural - 1), `the drawn box is ${c.box.width} x ${c.box.height}, the picture's proportions ${HERO_NATURAL.width} x ${HERO_NATURAL.height}`).toBeLessThanOrEqual(0.01);
      expect(Math.abs(c.drawn.width / c.drawn.height / natural - 1), `the picture is drawn ${c.drawn.width} x ${c.drawn.height}`).toBeLessThanOrEqual(0.01);
      expect([c.drawn.left >= c.box.left - 0.5, c.drawn.top >= c.box.top - 0.5, c.drawn.left + c.drawn.width <= c.box.right + 0.5, c.drawn.top + c.drawn.height <= c.box.bottom + 0.5], "the whole picture is in its box: no part of it is cut away").toEqual([true, true, true, true]);
      for (const cutter of c.cutters) {
        expect([c.box.left >= cutter.left - 0.5, c.box.right <= cutter.right + 0.5, c.box.top >= cutter.top - 0.5, c.box.bottom <= cutter.bottom + 0.5], `the box ${cutter.what} (${cutter.width} x ${cutter.height}) cuts a part of it`).toEqual([true, true, true, true]);
      }
      expect(Math.abs(c.box.width - Math.min(HERO_NATURAL.width, c.room)), `as wide as the column allows: ${c.box.width} px, of a room of ${c.room} px and a natural width of ${HERO_NATURAL.width} px`).toBeLessThanOrEqual(1);
      if (width === 360) expect(c.box.width, "a picture that can be seen (the room of a 360 px phone, less its frame)").toBeGreaterThanOrEqual(300);
      expect(Math.abs((c.box.left + c.box.right) / 2 - c.axis), `centred on the page's axis ${c.axis}`).toBeLessThanOrEqual(2);
      // (smooth where it is drawn below its natural size; crisp where it is at it, the only place where its pixels are whole)
      if (near(c.box.width, HERO_NATURAL.width)) expect(c.rendering, "at its natural size: pixels, not smoothed").toMatch(/^(pixelated|crisp-edges)$/);
      else expect(c.rendering, `below its natural size (${c.box.width} px): smoothed`).toBe("auto");
      expect(c.reach, "no sideways scroll").toBeLessThanOrEqual(0);
    });
  }

  test("has its height before the picture is there: the box is the size it has when the picture has come @once", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    // (the file of the picture is refused at first: the box that the page keeps for it is what is measured, and the words are laid out round it)
    const file = /\/assets\/yule-hero-[A-Z0-9]{8}\.png$/;
    await page.route(file, (route) => route.abort());
    await open(page, "/");
    const held = await page.evaluate(SLEIGH);
    const natural = HERO_NATURAL.width / HERO_NATURAL.height;
    expect(held.box.height, "a box with the picture's height").toBeGreaterThan(150);
    expect(Math.abs(held.box.width / held.box.height / natural - 1), "in the picture's proportions").toBeLessThanOrEqual(0.01);
    const top = (target) => target.evaluate(() => Math.round(document.querySelector(".lead").getBoundingClientRect().top + window.scrollY));
    const before = await top(page);
    await page.unroute(file);
    await page.reload({ waitUntil: "load" });
    await page.waitForLoadState("networkidle");
    expect(await top(page), "the words are where they were before the picture came").toBe(before);
  });
});

// The opening paragraph of the home page in the weeks is as tall as its words, at every width: the head is a column from 37.51 rem, in which the paragraph's basis (20 rem) was a height and left a blank under it.
test.describe("the opening paragraph of the home page, in the weeks", () => {
  for (const width of [390, 768, 1280, 1440, 1920]) {
    test(`is only as tall as its words, with the picker no more than about 3 rem under its last line, at ${width} px @once`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await open(page, "/");
      await page.waitForLoadState("networkidle");
      const c = await page.evaluate(() => {
        const lead = document.querySelector("main .intro .lead");
        const rects = [];
        const walker = document.createTreeWalker(lead, NodeFilter.SHOW_TEXT);
        for (let node = walker.nextNode(); node; node = walker.nextNode()) {
          if (!node.nodeValue.trim()) continue;
          const range = document.createRange();
          range.selectNodeContents(node);
          rects.push(...[...range.getClientRects()].filter((r) => r.width > 0.5));
        }
        const box = lead.getBoundingClientRect();
        return { box: box.height, words: Math.max(...rects.map((r) => r.bottom)) - Math.min(...rects.map((r) => r.top)), lastLine: Math.max(...rects.map((r) => r.bottom)), picker: document.querySelector("section#picker").getBoundingClientRect().top, rem: parseFloat(getComputedStyle(document.documentElement).fontSize) };
      });
      expect(Math.abs(c.box - c.words), `the paragraph's box is ${c.box} px high, its words ${c.words} px`).toBeLessThanOrEqual(8);
      expect(c.picker - c.lastLine, `the picker starts ${c.picker - c.lastLine} px under the last line of the words`).toBeLessThanOrEqual(3 * c.rem);
    });
  }
});

/** The layout shifts of a page while it starts: their sum, and the names of the festive boxes among what moved. */
async function shifts(target, path, viewport) {
  await target.setViewportSize(viewport);
  await target.addInitScript(() => {
    window.__shifts = { total: 0, festive: [] };
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        if (entry.hadRecentInput) continue;
        window.__shifts.total += entry.value;
        for (const source of entry.sources ?? []) if (String(source.node?.className ?? "").includes("art-yule") || String(source.node?.className ?? "").includes("yule-")) window.__shifts.festive.push(String(source.node.className));
      }
    }).observe({ type: "layout-shift", buffered: true });
  });
  await open(target, path);
  await target.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  return target.evaluate(() => window.__shifts);
}

for (const [label, viewport] of [["a phone", PHONE], ["a wide window", DESKTOP]]) {
  for (const [name, path] of [["home", "/"], ["trio", TRIO], ["about", "/about/"]]) {
    test(`moves no festive piece and shifts the ${name} page no more than out of the weeks when its code starts, on ${label} @once`, async ({ page }) => {
      const season = await shifts(page, path, viewport);
      const other = await plainPage(page, viewport);
      const plain = await shifts(other, path, viewport);
      await other.close();
      test.info().annotations.push({ type: "layout shift", description: `in the weeks ${season.total.toFixed(4)}, out of them ${plain.total.toFixed(4)}` });
      expect(season.festive, "no festive box moved").toEqual([]);
      expect(season.total, `the sum of the layout shifts: ${season.total} in the weeks, ${plain.total} out of them`).toBeLessThanOrEqual(plain.total + 0.001);
    });
  }
}
