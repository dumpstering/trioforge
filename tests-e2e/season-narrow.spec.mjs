// The festival on a narrow window, in the weeks (the clock is inside them: tests-e2e/support.mjs): what a visitor on a phone is shown, as a visitor on a wide window is.
//
//  * the three buttons of the festival ("Festive art", "Movement" for a visitor whose system asks for less motion, "Effects") are in the header, in a row of their own under the menu, each a tap target of 44 px, within the
//    first screen, and add no more than 56 px of height to the header; the page has one copy of each (the footer has none);
//  * the effects draw on a phone when they are chosen (with movement on, for a visitor who asked for less motion), over the whole window;
//  * the home page's picture is the sleigh, whole and in its frame, as wide as the column allows (the plain picture's small box cut it to a corner of it: the intro is taller by the difference), and the plain one is neither shown nor asked for;
//  * the mistletoe is on every page once: hanging from the header on a wide window, and at the foot of the page, centred above the pair of ogres, at its own size, where the header is a bar (a narrow window);
//  * the ogres are the busts in the header and the pair in the footer, as before.

import { covered, expect, GEOMETRY, lookAt, open, PLAIN_LOOK, SEASON_LOOK, test, TRIO } from "./support.mjs";

test.use({ look: SEASON_LOOK, timezoneId: "UTC" });

const PHONES = [
  { width: 360, height: 740 },
  { width: 390, height: 844 },
];

/** A second page of the same visitor, looking at the site on a day outside the weeks (the page of the test has the clock of the weeks). */
async function plainPage(page, viewport) {
  const other = await page.context().newPage();
  await lookAt(other, PLAIN_LOOK);
  await other.setViewportSize(viewport);
  return other;
}

const festiveFiles = (page) => {
  const asked = [];
  page.route(/\/assets\/yule-[a-z0-9-]+-[A-Z0-9]{8}\.png$/, (route) => route.continue()); // (a route turns the cache off: a file is counted when the page asks for it, not when it is kept)
  page.on("request", (request) => {
    const found = /\/assets\/(yule-[a-z0-9-]+?)-[A-Z0-9]{8}\.png$/.exec(new URL(request.url()).pathname);
    if (found) asked.push(found[1]);
  });
  return asked;
};

const rect = (locator) => locator.evaluate((node) => {
  const box = node.getBoundingClientRect();
  return { left: box.left, top: box.top + window.scrollY, right: box.right, bottom: box.bottom + window.scrollY, width: box.width, height: box.height };
});

for (const phone of PHONES) {
  test.describe(`a window ${phone.width} px wide`, () => {
    test.use({ viewport: phone });

    test("has the buttons of the festival in a row of the header, one copy of each, tap targets of 44 px on the first screen, and the header is no more than 56 px taller @once", async ({ page }) => {
      await open(page, "/about/");
      expect(await page.locator(".foot-festive").count(), "the footer has no copy of them").toBe(0);
      const kinds = ["season-toggle", "effects-toggle"];
      for (const kind of kinds) await expect(page.locator(`.${kind}:visible`), kind).toHaveCount(1);
      await expect(page.locator(".motion-toggle:visible"), "a visitor whose system does not ask for less motion is not offered movement").toHaveCount(0);
      const row = [];
      for (const kind of kinds) {
        const box = await rect(page.locator(`.${kind}:visible`));
        expect(box.height, `${kind}: a tap target`).toBeGreaterThanOrEqual(44);
        expect(box.width, `${kind}: a tap target`).toBeGreaterThanOrEqual(44);
        expect(box.bottom, `${kind}: on the first screen`).toBeLessThanOrEqual(phone.height);
        expect(await page.locator(`.${kind}:visible`).evaluate((node) => !!node.closest(".site-header")), `${kind}: in the header`).toBe(true);
        row.push(box);
      }
      expect(Math.abs(row[0].top - row[1].top), "one row").toBeLessThanOrEqual(1);
      expect(row[0].right, "side by side, not over each other").toBeLessThanOrEqual(row[1].left);
      const g = await page.evaluate(GEOMETRY);
      for (const box of row) {
        const others = g.controls.filter((c) => !(Math.abs(c.left - box.left) < 1 && Math.abs(c.top - box.top) < 1));
        expect(others.filter((c) => Math.min(c.right, box.right) - Math.max(c.left, box.left) > 1 && Math.min(c.bottom, box.bottom) - Math.max(c.top, box.top) > 1).map((c) => c.what), "over no other control").toEqual([]);
      }
      const season = await rect(page.locator(".site-header"));
      const other = await plainPage(page, phone);
      await open(other, "/about/");
      const plain = await rect(other.locator(".site-header"));
      await other.close();
      test.info().annotations.push({ type: "header", description: `${season.height} px in the weeks, ${plain.height} px out of them` });
      expect(season.height - plain.height, "the header grows by the row of buttons and no more than 56 px").toBeLessThanOrEqual(56);
      expect(g.reach, "no sideways scroll").toBeLessThanOrEqual(0);
    });

    test("offers movement as well, in the same row, to a visitor whose system asks for less motion @once", async ({ page }) => {
      await page.emulateMedia({ reducedMotion: "reduce" });
      await open(page, "/about/");
      const kinds = ["season-toggle", "motion-toggle"];
      const row = [];
      for (const kind of kinds) {
        await expect(page.locator(`.${kind}:visible`), kind).toHaveCount(1);
        const box = await rect(page.locator(`.${kind}:visible`));
        expect([box.height >= 44, box.width >= 44, box.bottom <= phone.height], `${kind}: a tap target on the first screen`).toEqual([true, true, true]);
        row.push(box);
      }
      await expect(page.locator(".effects-toggle:visible"), "the effects keep their room, out of sight, until movement is on").toHaveCount(0);
      expect(Math.abs(row[0].top - row[1].top), "one row").toBeLessThanOrEqual(1);
      await page.locator(".motion-toggle:visible").click();
      const effects = page.locator(".effects-toggle:visible");
      await expect(effects).toHaveCount(1);
      const shown = await rect(effects);
      expect(Math.abs(shown.top - row[0].top), "in the same row, in the room it kept").toBeLessThanOrEqual(1);
      expect(shown.left, "after the others").toBeGreaterThanOrEqual(row[1].right - 1);
      expect(shown.right, "inside the window").toBeLessThanOrEqual(phone.width);
    });

    test("draws snow and then motes over the whole window when they are chosen @once", async ({ page }) => {
      await open(page, "/about/");
      await page.waitForLoadState("networkidle");
      const off = await page.screenshot({ animations: "disabled" });
      const effects = page.locator(".effects-toggle:visible");
      for (const [word, layer] of [["snow", ".yule-snow"], ["(motes|sparks)", ".yule-motes"]]) {
        await effects.click();
        await expect(effects).toHaveText(new RegExp(`^Effects: ${word}$`));
        await expect(page.locator(layer)).toBeVisible();
        const drawn = await page.evaluate((layer) => {
          const host = document.querySelector(layer).getBoundingClientRect();
          return {
            host: [host.left, host.top, host.width, host.height],
            spans: [...document.querySelectorAll(`${layer} > span`)].map((span) => ({ image: getComputedStyle(span).backgroundImage, size: getComputedStyle(span).backgroundSize, moving: span.getAnimations().length })),
          };
        }, layer);
        expect(drawn.host, `${word}: the layer is the window`).toEqual([0, 0, phone.width, phone.height]);
        expect(drawn.spans, `${word}: three layers of tiles`).toHaveLength(3);
        for (const span of drawn.spans) {
          expect(span.image).toMatch(/url\(.*yule-(snow|motes)-\d/);
          expect(span.moving, `${word}: it moves`).toBeGreaterThan(0);
        }
        await page.waitForTimeout(300);
        const on = await page.screenshot({ animations: "disabled" });
        expect(on.equals(off), `${word}: the window looks other than without the effect`).toBe(false);
      }
    });

    test("draws the effects for a visitor whose system asks for less motion once movement is chosen @once", async ({ page }) => {
      await page.emulateMedia({ reducedMotion: "reduce" });
      await open(page, "/about/");
      await page.waitForLoadState("networkidle");
      const off = await page.screenshot({ animations: "disabled" });
      await page.locator(".motion-toggle:visible").click();
      await page.locator(".effects-toggle:visible").click();
      await expect(page.locator(".yule-snow")).toBeVisible();
      await page.waitForTimeout(300);
      expect((await page.screenshot({ animations: "disabled" })).equals(off), "snow is drawn").toBe(false);
      expect(await page.evaluate(() => document.querySelector(".yule-snow > span").getAnimations().length), "and moves").toBeGreaterThan(0);
    });

    test("shows the whole sleigh in its frame, in the place of the plain picture of the home page, which is neither shown nor asked for @once", async ({ page }) => {
      const asked = festiveFiles(page);
      await open(page, "/");
      await page.waitForLoadState("networkidle");
      const sleigh = page.locator(".shot-yule-hero");
      await expect(sleigh).toBeVisible();
      await expect(page.locator(".shot-hero-trio")).toBeHidden();
      expect(asked, "the sleigh is asked for").toContain("yule-hero");
      const other = await plainPage(page, phone);
      const plainAsked = [];
      other.on("request", (request) => {
        if (/\/assets\/hero-trio-/.test(request.url())) plainAsked.push(request.url());
      });
      await open(other, "/");
      await other.waitForLoadState("networkidle");
      const plain = await rect(other.locator(".shot-hero-trio"));
      const plainIntro = await rect(other.locator(".intro"));
      expect(plainAsked.length, "the control: out of the weeks the plain picture is asked for").toBeGreaterThan(0);
      await other.close();
      const season = await rect(sleigh);
      const intro = await rect(page.locator(".intro"));
      // (the sleigh's frame: the column's room, 404 px at the most (the picture's 384 and the rope's 10 px a side), and the picture in its own proportions in it, 2 to 1; the plain picture's box was 110 x 78 px, and the sleigh was cut to it)
      const column = phone.width - 32;
      expect([season.width, season.height], "the frame of the whole picture").toEqual([Math.min(404, column), (Math.min(404, column) - 20) / 2 + 20]);
      expect(season.height - plain.height, `the sleigh's frame is ${season.height} px high, the plain picture's box ${plain.height} px`).toBeGreaterThan(0);
      expect(intro.height - plainIntro.height, "the block of the intro is taller by the sleigh's extra height and no more").toBeLessThanOrEqual(season.height - plain.height);
      // (the words follow the title banner and the sleigh: the sleigh is the first of the block, and the words are under it)
      expect(season.top - intro.top, "the first of the block").toBeLessThanOrEqual(8);
      expect((await rect(page.locator(".lead"))).top, "and the words are under it").toBeGreaterThanOrEqual(season.bottom - 1);
      const size = await page.locator(".art-yule-hero").evaluate((node) => getComputedStyle(node).backgroundSize);
      expect(size, "the whole picture, drawn in its box").toBe("100% 100%");
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth)).toBe(true);
      expect((await page.locator(".shot-hero-trio").evaluate((node) => getComputedStyle(node).display))).toBe("none");
      expect(asked.filter((name) => name === "yule-hero")).toHaveLength(1);
    });

    test("has the mistletoe once on every page, at the foot of the page above the pair of ogres at its own size, over no word and no control @once", async ({ page }) => {
      const asked = festiveFiles(page);
      await open(page, TRIO);
      const item = await page.locator('a[href^="/item/"]').first().getAttribute("href");
      for (const path of ["/", TRIO, item, "/about/"]) {
        await open(page, path);
        await page.locator(".site-footer").scrollIntoViewIfNeeded();
        const g = await page.evaluate(GEOMETRY);
        expect(g.mistletoes.length, `${path}: one mistletoe is shown`).toBe(1);
        const one = g.mistletoes[0];
        expect([one.width, one.height], `${path}: at its own size, whole`).toEqual([75, 82]);
        expect(one.top, `${path}: at the foot of the page`).toBeGreaterThanOrEqual(g.footer.top);
        expect(one.bottom).toBeLessThanOrEqual(g.footer.bottom);
        expect(covered(one, g), `${path}: over no word and no control`).toEqual([]);
        expect(g.pair.length, `${path}: the pair is there`).toBe(1);
        expect(one.bottom, `${path}: above the pair`).toBeLessThanOrEqual(g.pair[0].top + 1);
        expect(Math.abs((one.left + one.right) / 2 - (g.pair[0].left + g.pair[0].right) / 2), `${path}: centred over it`).toBeLessThanOrEqual(2);
        expect(g.reach, `${path}: no sideways scroll`).toBeLessThanOrEqual(0);
        const state = await page.locator(".art-yule-mistletoe:visible").evaluate((node) => ({ x: parseFloat(getComputedStyle(node).backgroundPositionX), size: getComputedStyle(node).backgroundSize, header: !!node.closest(".site-header") }));
        expect(state, `${path}: shut, in the foot`).toEqual({ x: 0, size: "150px 82px", header: false });
      }
      expect(new Set(asked.filter((name) => name.startsWith("yule-mistletoe"))), "the one picture of both mouths").toEqual(new Set(["yule-mistletoe"]));
    });

    test("has the pair in the footer and no busts in the header, whose line of the menu and the theme button is full @once", async ({ page }) => {
      await open(page, "/about/");
      await page.locator(".site-footer").scrollIntoViewIfNeeded();
      await expect(page.locator(".site-header > .art-in-header:visible")).toHaveCount(0);
      await expect(page.locator(".foot-ogres img")).toBeVisible();
    });
  });
}

test.describe("where the header is a wide window's", () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test("the mistletoe hangs from the header and not from the foot, once @once", async ({ page }) => {
    await open(page, "/about/");
    await page.locator(".site-footer").scrollIntoViewIfNeeded();
    const g = await page.evaluate(GEOMETRY);
    expect(g.mistletoes.length).toBe(1);
    expect(await page.locator(".art-yule-mistletoe:visible").evaluate((node) => !!node.closest(".site-header"))).toBe(true);
    expect(await page.locator(".art-in-foot").evaluate((node) => getComputedStyle(node).display)).toBe("none");
  });
});

test.describe("a window of 600 px, where the header is still a bar", () => {
  test.use({ viewport: { width: 600, height: 900 } });

  test("has the row of buttons in the header, one mistletoe at the foot, and the sleigh in its frame @once", async ({ page }) => {
    await open(page, "/");
    await expect(page.locator(".season-toggle:visible")).toHaveCount(1);
    expect(await page.locator(".season-toggle:visible").evaluate((node) => !!node.closest(".site-header"))).toBe(true);
    await page.locator(".site-footer").scrollIntoViewIfNeeded();
    const g = await page.evaluate(GEOMETRY);
    expect(g.mistletoes.length).toBe(1);
    expect(g.footer.top).toBeLessThanOrEqual(g.mistletoes[0].top);
    await expect(page.locator(".shot-yule-hero")).toBeVisible();
    await expect(page.locator(".shot-hero-trio")).toBeHidden();
  });
});

// The string of lights in the header of a bar (a window narrower than 56 rem) hangs behind the header's words: from the window where the menu stands on the first line, beside the name of the site (584 px), its hanging
// candles must not lie on a word of the menu or on the search box, whatever the picture does (the flames step through eight frames, and a visitor who asked for no motion has the one still picture): what is painted inside
// the box of each word and inside the search box is the same with the string and without it, in both. From 56 rem the string is the wide window's, above the header's column, and clear of all of them. It is still drawn.
test.describe("the string of lights over the header of a window between a phone and the wide layout", () => {
  for (const width of [600, 700, 768, 900, 1000]) {
    test(`lies on no word of the menu and on no part of the search box, in either kind of motion, at ${width} px @once`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await open(page, "/");
      await page.waitForLoadState("networkidle");
      const boxes = await page.evaluate(() => {
        const found = [];
        const words = (root, what) => {
          const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
          for (let node = walker.nextNode(); node; node = walker.nextNode()) {
            if (!node.nodeValue.trim()) continue;
            const range = document.createRange();
            range.selectNodeContents(node);
            for (const r of range.getClientRects()) if (r.width > 1 && r.height > 1) found.push({ what: `${what} "${node.nodeValue.trim()}"`, left: r.left, top: r.top, right: r.right, bottom: r.bottom });
          }
        };
        words(document.querySelector(".site-header nav"), "the menu word");
        const search = document.querySelector("#site-q").getBoundingClientRect();
        found.push({ what: "the search box", left: search.left, top: search.top, right: search.right, bottom: search.bottom });
        return found;
      });
      expect(boxes.length, "the menu's words and the search box are on the page").toBeGreaterThanOrEqual(5);
      // (the whole pixels inside the box: a pixel that the box covers in part is not counted)
      const clip = (b) => ({ x: Math.ceil(b.left), y: Math.ceil(b.top), width: Math.floor(b.right) - Math.ceil(b.left), height: Math.floor(b.bottom) - Math.ceil(b.top) });
      const lights = (on) => page.evaluate((on) => {
        // (a constructable sheet: the page's content security policy has no say over it)
        const sheet = (window.__noLights ??= new CSSStyleSheet());
        sheet.replaceSync(".site-header::before, .yule-lights { display: none !important; }");
        document.adoptedStyleSheets = on ? [] : [sheet];
      }, on);
      for (const motion of ["no-preference", "reduce"]) {
        await page.emulateMedia({ reducedMotion: motion });
        // (the still picture is fetched when the page first asks for it: it is in the page's memory before anything is compared)
        await page.evaluate(async () => {
          const style = getComputedStyle(document.querySelector(".site-header"), "::before");
          for (const found of style.backgroundImage.matchAll(/url\("?([^")]+)"?\)/g)) {
            const image = new Image();
            image.src = found[1];
            await image.decode();
          }
        });
        await page.waitForLoadState("networkidle");
        await lights(true);
        const band = { x: 0, y: 0, width, height: 70 };
        const drawn = await page.screenshot({ clip: band, animations: "disabled", caret: "hide" });
        const withLights = [];
        for (const b of boxes) withLights.push(await page.screenshot({ clip: clip(b), animations: "disabled", caret: "hide" }));
        await lights(false);
        const bare = await page.screenshot({ clip: band, animations: "disabled", caret: "hide" });
        const without = [];
        for (const b of boxes) without.push(await page.screenshot({ clip: clip(b), animations: "disabled", caret: "hide" }));
        const marked = boxes.filter((b, n) => !withLights[n].equals(without[n])).map((b) => `${b.what} (${Math.round(b.left)}, ${Math.round(b.top)}, ${Math.round(b.right)}, ${Math.round(b.bottom)})`);
        expect(marked, `${motion === "reduce" ? "still picture" : "moving flames"}: what the string paints inside these boxes at ${width} px`).toEqual([]);
        if (width < 896) expect(drawn.equals(bare), `${motion}: the string is still drawn along the top of the header`).toBe(false);
      }
    });
  }
});
