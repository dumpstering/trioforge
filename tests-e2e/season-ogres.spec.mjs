// The festival's third look in a real browser, in the weeks (the clock is inside them: tests-e2e/support.mjs): the two ogres at the top corners of the first block (the figures from 75 rem, their busts below that, a phone's in the
// header), the pair of them in the footer, the vines down both sides of a wide window, the lit border of the page and the slim vine round the inner boxes.
//
//  * each picture is where the brief put it and is not over a word or a control (the boxes of the pictures are compared with the lines of text and the controls of the page, not with the boxes that hold them);
//  * the first block is not pushed down by more than about 40 px by the ogres, the feet of the two figures are on one line, and a phone's header is as tall as out of the weeks;
//  * a picture of the festival is drawn only in the weeks with the art on, and the pair in the footer, which an img loads late, is never asked for otherwise;
//  * the vines are for a window of 90 rem and more (1440 px): below it, at 360 px, at 900 and at 1200 and 1280, there is no box for them and no file of theirs is asked for;
//  * no more things move than the limit of the page allows, with the movement the visitor chose too; both themes pass the contrast check.

import AxeBuilder from "@axe-core/playwright";
import { covered, expect, GEOMETRY, lookAt, open, PLAIN_LOOK, SEASON_LOOK, test, TRIO } from "./support.mjs";

test.use({ look: SEASON_LOOK, timezoneId: "UTC" });

const WIDE = { width: 1440, height: 900 };
const MIDDLE = { width: 900, height: 1000 };
const PHONE = { width: 360, height: 740 };

/** The pages of the checks: the home page, a trio page and an item page (its address is the first item that the trio page links to), where the ogres have their places. */
async function addresses(page) {
  await open(page, TRIO);
  const item = await page.locator('a[href^="/item/"]').first().getAttribute("href");
  expect(item, "the trio page links an item page").toMatch(/^\/item\//);
  return { home: "/", trio: TRIO, item, about: "/about/" };
}

test.describe("at 1440 px", () => {
  test.use({ viewport: WIDE });

  test("the two ogres stand at the top left and the top right of the first block, with their feet on one line, over no word and no control and clear of the string of lights @once", async ({ page }) => {
    const places = await addresses(page);
    for (const [name, path] of Object.entries(places)) {
      await open(page, path);
      const g = await page.evaluate(GEOMETRY);
      expect([g.ogreA.length, g.ogreB.length, g.bustA.length, g.bustB.length], `${name}: the two figures, and no bust`).toEqual([1, 1, 0, 0]);
      const [a, b] = [g.ogreA[0], g.ogreB[0]];
      expect(a && b, `${name}: both ogres are shown`).toBeTruthy();
      expect([a.width, a.height, b.width, b.height], `${name}: at their own size`).toEqual([128, 128, 160, 160]);
      expect(a.left, `${name}: the first at the left`).toBeLessThan(b.left);
      expect(a.left, `${name}: inside the block`).toBeGreaterThanOrEqual(g.main.left);
      expect(b.right, `${name}: inside the block`).toBeLessThanOrEqual(g.main.right);
      expect(Math.abs(a.bottom - b.bottom), `${name}: feet on one line`).toBeLessThanOrEqual(1);
      expect(covered(a, g), `${name}: words or controls under the first ogre`).toEqual([]);
      expect(covered(b, g), `${name}: words or controls under the second ogre`).toEqual([]);
      if (g.band) expect(Math.min(a.top, b.top), `${name}: not on the string of lights`).toBeGreaterThanOrEqual(g.band.bottom);
      expect([g.bustA.length, g.bustB.length, g.headerBusts.length], `${name}: no bust where the figures are`).toEqual([0, 0, 0]);
      expect(g.reach, `${name}: no sideways scroll`).toBeLessThanOrEqual(0);
    }
  });

  test("the 404 page has the busts in the places of the figures (its scenes stand beside floats for their whole height) @once", async ({ page }) => {
    await page.goto("/no-such-address-has-a-page-here/", { waitUntil: "commit" });
    await expect(page.locator("#theme-toggle")).toBeVisible({ timeout: 20_000 });
    const g = await page.evaluate(GEOMETRY);
    expect([g.ogreA.length, g.ogreB.length, g.bustA.length, g.bustB.length]).toEqual([0, 0, 1, 1]);
    expect(covered(g.bustA[0], g)).toEqual([]);
    expect(covered(g.bustB[0], g)).toEqual([]);
  });

  test("the ogres push the first block down by about 40 px at most @once", async ({ page }) => {
    const places = await addresses(page);
    const anchors = { home: "#picker", trio: "#wear-h", item: "main > section", about: "main > h2" };
    for (const [name, path] of Object.entries(places)) {
      await open(page, path);
      const top = () => page.evaluate((selector) => Math.round(document.querySelector(selector).getBoundingClientRect().top + window.scrollY), anchors[name]);
      const with_ = await top();
      await page.evaluate(() => document.querySelectorAll("main > .art-yule-ogre-a, main > .art-yule-ogre-b, main > .art-yule-ogre-a-bust, main > .art-yule-ogre-b-bust").forEach((node) => node.style.setProperty("display", "none", "important"))); // (not a style sheet: the policy has none inline)
      const without = await top();
      test.info().annotations.push({ type: "pushed down", description: `${name}: ${with_ - without} px` });
      expect(with_ - without, `${name} is ${with_ - without} px lower with the ogres`).toBeLessThanOrEqual(44);
    }
  });

  test("the pair stands in the footer, centred above its words, at its own size, and loads late @once", async ({ page }) => {
    const asked = [];
    page.on("request", (request) => {
      if (/yule-ogres-pair/.test(request.url())) asked.push(request.url());
    });
    await open(page, TRIO);
    await page.waitForLoadState("networkidle");
    expect(asked, "below the first screen: not asked for yet").toEqual([]);
    const picture = page.locator(".foot-ogres img");
    expect(await picture.evaluate((node) => [node.getAttribute("alt"), node.getAttribute("loading"), node.width, node.height, node.complete])).toEqual(["", "lazy", 224, 144, false]);
    await picture.scrollIntoViewIfNeeded();
    await expect.poll(() => asked.length).toBe(1);
    await expect.poll(() => picture.evaluate((node) => node.complete && node.naturalWidth)).toBe(224);
    const g = await page.evaluate(GEOMETRY);
    const [pair] = g.pair;
    expect([pair.width, pair.height]).toEqual([224, 144]);
    expect(Math.abs((pair.left + pair.right) / 2 - (g.footer.left + g.footer.right) / 2), "centred").toBeLessThanOrEqual(2);
    const firstWords = g.texts.filter((text) => text.top >= g.footer.top && text.what.startsWith("TrioForge is a fan project"))[0];
    expect(pair.bottom, "above the footer's words").toBeLessThanOrEqual(firstWords.top);
    expect(covered(pair, g)).toEqual([]);
  });

  test("the vines are down both sides, at the page's edges, clear of every word and control, and the page is as wide as the window @once", async ({ page }) => {
    const asked = [];
    page.on("request", (request) => {
      const found = /\/assets\/(yule-side-[a-z]+)-[A-Z0-9]{8}\.png/.exec(request.url());
      if (found) asked.push(found[1]);
    });
    await open(page, "/about/");
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await page.waitForLoadState("networkidle");
    const vines = await page.evaluate(() =>
      ["::before", "::after"].map((which) => {
        const css = getComputedStyle(document.documentElement, which);
        return { content: css.content, width: parseFloat(css.width), height: parseFloat(css.height), position: css.position, pointerEvents: css.pointerEvents };
      }),
    );
    for (const vine of vines) expect([vine.content, vine.width, vine.position, vine.pointerEvents]).toEqual(['""', 80, "absolute", "none"]);
    expect(vines[0].height, "for the whole height of the page, from the corner knots").toBeGreaterThan(1500);
    expect([...new Set(asked)].sort(), "the page of a wide window asks for the vine, its flames and the knot").toEqual(["yule-side-base", "yule-side-flames", "yule-side-knot"]);
    const g = await page.evaluate(GEOMETRY);
    for (const other of [...g.texts, ...g.controls]) {
      expect(other.left, `${other.what}: clear of the left vine`).toBeGreaterThanOrEqual(80);
      expect(other.right, `${other.what}: clear of the right vine`).toBeLessThanOrEqual(WIDE.width - 80);
    }
    expect(g.reach).toBeLessThanOrEqual(0);
  });

  test("the vine, its knot and the leaves in the corners are drawn at the string's scale, one art pixel for one, in every wide window @once", async ({ page }) => {
    for (const width of [1200, 1280, 1430]) {
      // (a vine at the string's scale is 80 px a side: a window under 90 rem could not give it without squeezing the column of the page, so it has none, and neither has it the knots)
      await page.setViewportSize({ width, height: 900 });
      await open(page, "/about/");
      expect(await page.evaluate(() => [getComputedStyle(document.documentElement, "::before").content, getComputedStyle(document.documentElement, "::after").content, getComputedStyle(document.body, "::before").content]), `${width}: no vine and no knot`).toEqual(["none", "none", "none"]);
      expect(await page.evaluate(() => getComputedStyle(document.querySelector(".art-yule-corner:not(.art-mirror)")).display), `${width}: the leaves of the corner are there`).toBe("block");
    }
    for (const width of [1440, 1920, 3072]) {
      await page.setViewportSize({ width, height: 900 });
      await open(page, "/about/");
      const drawn = await page.evaluate(() => {
        const root = getComputedStyle(document.documentElement);
        const number = (name) => parseFloat(root.getPropertyValue(name));
        const knot = getComputedStyle(document.body, "::before");
        const vine = getComputedStyle(document.documentElement, "::before");
        const corner = document.querySelector(".art-yule-corner:not(.art-mirror)");
        const string = getComputedStyle(document.querySelector(".yule-lights > .art-yule-lights-base"));
        return {
          string: parseFloat(string.backgroundSize) / number("--art-yule-lights-base-w"),
          vine: parseFloat(vine.width) / number("--art-yule-side-base-w"),
          vineTile: parseFloat(vine.backgroundSize.split(",")[1].trim().split(" ")[1]) / number("--art-yule-side-base-h"),
          knot: [parseFloat(knot.width) / number("--art-yule-side-knot-w"), parseFloat(knot.height) / number("--art-yule-side-knot-h")],
          corner: corner.getBoundingClientRect().width / number("--art-yule-corner-w"),
          cornerShown: getComputedStyle(corner).display,
          vineTop: parseFloat(vine.top),
          knotHeight: parseFloat(knot.height),
          zOrder: [getComputedStyle(corner).zIndex, knot.zIndex],
        };
      });
      const expected = width >= 2400 ? 4 : 2;
      expect(drawn.string, `${width}: the string`).toBe(expected);
      expect(drawn.vine, `${width}: the vine`).toBe(expected);
      expect(drawn.vineTile, `${width}: its tile`).toBe(expected);
      expect(drawn.knot, `${width}: the knot`).toEqual([expected, expected]);
      expect(drawn.corner, `${width}: the leaves of the corner`).toBe(expected);
      expect(drawn.cornerShown).toBe("block");
      expect(drawn.vineTop, `${width}: the vine begins where the knot ends`).toBe(drawn.knotHeight);
      expect(Number(drawn.zOrder[0]), `${width}: the leaves are over the knot`).toBeGreaterThan(Number(drawn.zOrder[1]));
    }
  });

  test("the vines of the home and the trio pages are the still picture (the limit of moving things leaves them no room), and so are they for a visitor who asked for no motion @once", async ({ page }) => {
    const asked = [];
    page.on("request", (request) => {
      const found = /\/assets\/(yule-side-[a-z]+)-[A-Z0-9]{8}\.png/.exec(request.url());
      if (found) asked.push(found[1]);
    });
    await open(page, "/");
    await page.waitForLoadState("networkidle");
    expect([...new Set(asked)].sort(), "home").toEqual(["yule-side-knot", "yule-side-still"]);
    asked.length = 0;
    await open(page, TRIO);
    await page.waitForLoadState("networkidle");
    expect([...new Set(asked)].sort(), "trio").toEqual(["yule-side-knot", "yule-side-still"]);
    asked.length = 0;
    await page.emulateMedia({ reducedMotion: "reduce" });
    await open(page, "/about/");
    await page.waitForLoadState("networkidle");
    expect([...new Set(asked)].sort(), "no motion").toEqual(["yule-side-knot", "yule-side-still"]);
  });

  test("the page has the lit border, and the home page's picture the plain one, and the inner boxes the slim vine without a change of any size @once", async ({ page }) => {
    await open(page, TRIO);
    const border = await page.evaluate(() => {
      const css = getComputedStyle(document.querySelector("main"));
      return { source: css.borderImageSource, width: css.borderTopWidth, outset: css.borderImageOutset };
    });
    expect(border.source).toMatch(/yule-border-lit-top-[A-Z0-9]{8}\.png/);
    expect(border.width).toBe("20px");
    const boxes = () =>
      page.evaluate(() =>
        [...document.querySelectorAll("#picker, .race-cards > li, details.expander, section.upgrade, .site-header")].map((node) => {
          const rect = node.getBoundingClientRect();
          return [node.id || node.className, Math.round(rect.width * 10) / 10, Math.round(rect.height * 10) / 10, getComputedStyle(node).borderImageSource.includes("yule-panel-border")];
        }),
      );
    const withVine = await boxes();
    expect(withVine.filter((box) => box[3]).length, "the boxes have the vine").toBeGreaterThan(3);
    await page.evaluate(() => document.body.classList.remove("has-yule-panel-border"));
    const without = await boxes();
    expect(without.filter((box) => box[3])).toEqual([]);
    expect(withVine.map((box) => box.slice(0, 3)), "no box is another size with the vine").toEqual(without.map((box) => box.slice(0, 3)));
  });
});

test.describe("at 900 px", () => {
  test.use({ viewport: MIDDLE });

  test("the busts stand at the top corners of the first block, beside the heading, over no word and no control @once", async ({ page }) => {
    const places = await addresses(page);
    for (const [name, path] of Object.entries(places)) {
      await open(page, path);
      const g = await page.evaluate(GEOMETRY);
      const [a, b] = [g.bustA[0], g.bustB[0]];
      expect(a && b, `${name}: both busts are shown`).toBeTruthy();
      expect([a.width, a.height, b.width, b.height], `${name}: at their own size`).toEqual([64, 64, 64, 64]);
      expect(a.left, `${name}: the first at the left`).toBeLessThan(b.left);
      expect(covered(a, g), `${name}: words or controls under the first bust`).toEqual([]);
      expect(covered(b, g), `${name}: words or controls under the second bust`).toEqual([]);
      expect([g.ogreA.length, g.ogreB.length, g.headerBusts.length], `${name}: nothing else of them`).toEqual([0, 0, 0]);
      expect(g.reach, `${name}: no sideways scroll`).toBeLessThanOrEqual(0);
    }
  });

  test("no vine, no knot and no file of theirs, and the page is as wide as the window @once", async ({ page }) => {
    const asked = [];
    page.on("request", (request) => {
      if (/yule-side-/.test(request.url())) asked.push(request.url());
    });
    await open(page, "/about/");
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await page.waitForLoadState("networkidle");
    expect(await page.evaluate(() => [getComputedStyle(document.documentElement, "::before").content, getComputedStyle(document.documentElement, "::after").content])).toEqual(["none", "none"]);
    expect(asked).toEqual([]);
  });

  test("the About page has the two busts to the left of the paragraph that says who makes the site @once", async ({ page }) => {
    await open(page, "/about/");
    const g = await page.evaluate(() => {
      const box = (node) => {
        const rect = node.getBoundingClientRect();
        return { left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom, width: rect.width, height: rect.height };
      };
      const busts = [...document.querySelectorAll(".who > .art-in-about")].map(box);
      const words = document.createRange();
      words.selectNodeContents(document.querySelector(".who > p"));
      return { busts, words: [...words.getClientRects()].map((rect) => ({ left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom })) };
    });
    expect(g.busts.map((bust) => [bust.width, bust.height])).toEqual([[64, 64], [64, 64]]);
    expect(g.busts[0].right, "side by side").toBeLessThanOrEqual(g.busts[1].left + 1);
    expect(g.words[0].left, "the words are to the right of them").toBeGreaterThanOrEqual(g.busts[1].right - 1);
  });
});

test.describe("at 360 px, a phone", () => {
  test.use({ viewport: PHONE });

  test("the header has no bust, for the menu of four links and the theme button fill its line, and the busts take no height @once", async ({ page }) => {
    await open(page, TRIO);
    const g = await page.evaluate(GEOMETRY);
    expect(g.headerBusts, "no bust in the header of a phone: no place of it is free of words and controls").toEqual([]);
    expect([g.ogreA.length, g.ogreB.length, g.bustA.length, g.bustB.length], "none in the page").toEqual([0, 0, 0, 0]);
    expect(g.reach).toBeLessThanOrEqual(0);
    const other = await page.context().newPage();
    await lookAt(other, PLAIN_LOOK);
    await other.setViewportSize(PHONE);
    await open(other, TRIO);
    const plain = await other.evaluate(GEOMETRY);
    await other.close();
    expect(g.header.height - plain.header.height, "the header is taller by the row of the festival's buttons and no more (the busts take no height)").toBeLessThanOrEqual(56);
  });

  test("the pair stands in the footer and fits the window, and the vines and their knots have no box and no file @once", async ({ page }) => {
    const asked = [];
    page.on("request", (request) => {
      if (/yule-side-/.test(request.url())) asked.push(request.url());
    });
    await open(page, TRIO);
    await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
    await page.waitForLoadState("networkidle");
    const g = await page.evaluate(GEOMETRY);
    expect([g.pair[0].width, g.pair[0].height]).toEqual([224, 144]);
    expect(g.pair[0].right).toBeLessThanOrEqual(PHONE.width);
    expect(Math.abs((g.pair[0].left + g.pair[0].right) / 2 - PHONE.width / 2)).toBeLessThanOrEqual(2);
    expect(await page.evaluate(() => [getComputedStyle(document.documentElement, "::before").content, getComputedStyle(document.body, "::before").content])).toEqual(["none", "none"]);
    expect(asked).toEqual([]);
  });

  test("the About page has the two busts above the paragraph that says who makes the site @once", async ({ page }) => {
    await open(page, "/about/");
    const g = await page.evaluate(() => ({
      busts: [...document.querySelectorAll(".who > .art-in-about")].map((node) => node.getBoundingClientRect().bottom),
      words: document.querySelector(".who > p").getBoundingClientRect().top,
      reach: document.documentElement.scrollWidth - document.documentElement.clientWidth,
    }));
    expect(g.busts.length).toBe(2);
    expect(g.words, "the words are under the busts").toBeGreaterThanOrEqual(Math.max(...g.busts) - 1);
    expect(g.reach).toBeLessThanOrEqual(0);
  });
});

test.describe("out of the weeks, and with the art off", () => {
  test.use({ viewport: WIDE });

  for (const [what, setup] of [
    ["out of the weeks", { look: PLAIN_LOOK }],
    ["with the art off", { off: true }],
  ]) {
    test(`no ogre, no bust, no pair and no vine is drawn, and no file of theirs is asked for, ${what} @once`, async ({ page }) => {
      if (setup.look) await lookAt(page, setup.look);
      if (setup.off) await page.addInitScript(() => window.localStorage.setItem("trioforge-season", "off"));
      const asked = [];
      page.on("request", (request) => {
        if (/\/assets\/yule-/.test(request.url())) asked.push(request.url());
      });
      for (const size of [WIDE, MIDDLE, PHONE]) {
        await page.setViewportSize(size);
        await open(page, TRIO);
        await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
        await page.waitForLoadState("networkidle");
        const g = await page.evaluate(GEOMETRY);
        expect([g.ogreA, g.ogreB, g.bustA, g.bustB, g.headerBusts, g.pair].map((list) => list.length), `${size.width}: nothing of the ogres`).toEqual([0, 0, 0, 0, 0, 0]);
        expect(await page.evaluate(() => [getComputedStyle(document.documentElement, "::before").content, getComputedStyle(document.body, "::before").content])).toEqual(["none", "none"]);
      }
      expect(asked, "no festive file").toEqual([]);
    });
  }

  test("the pictures are decoration: nothing of them can be focused, none is a link, and the img has an empty alt @once", async ({ page }) => {
    await open(page, TRIO);
    const found = await page.evaluate(() => {
      const nodes = [...document.querySelectorAll(".art-yule-ogre-a, .art-yule-ogre-b, .art-yule-ogre-a-bust, .art-yule-ogre-b-bust, .foot-ogres, .foot-ogres img, .who")];
      return {
        count: nodes.length,
        focusable: nodes.filter((node) => node.tabIndex >= 0 || node.closest("a, button")).map((node) => node.className || node.tagName),
        read: nodes.filter((node) => node.matches('[class*="art-yule-"]') && !node.closest('[aria-hidden="true"]') && node.getAttribute("role") !== "img" && node.getAttribute("aria-hidden") !== "true").map((node) => node.className),
        alt: [...document.querySelectorAll(".foot-ogres img")].map((node) => node.getAttribute("alt")),
      };
    });
    expect(found.count).toBeGreaterThanOrEqual(8);
    expect(found.focusable).toEqual([]);
    expect(found.read, "hidden from the accessibility tree").toEqual([]);
    expect(found.alt).toEqual([""]);
  });
});

test.describe("the things that move", () => {
  test.use({ viewport: WIDE });

  const LIMIT = { home: 5, trio: 4, item: 4, about: 4 };
  const names = (page) => page.evaluate(() => [...new Set(document.getAnimations().filter((a) => a.playState === "running" && !/^yule-(snow|motes)/.test(a.animationName)).map((a) => a.animationName))].sort());

  test("no page has more of them than its limit, as any visitor has the page and as one who asked for less motion and chose movement has it @once", async ({ page }) => {
    const places = await addresses(page);
    for (const [name, path] of Object.entries(places)) {
      await open(page, path);
      await page.waitForLoadState("networkidle");
      const moving = await names(page);
      expect(moving.length, `${name}: ${moving.join(", ")}`).toBeLessThanOrEqual(LIMIT[name]);
      expect(moving, `${name}: the festival's own are there`).toEqual(expect.arrayContaining(["art-yule-candle-gold", "art-yule-candle-teal", "art-yule-lights-flames"]));
    }
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.addInitScript(() => window.localStorage.setItem("trioforge-motion", "on"));
    for (const [name, path] of Object.entries(places)) {
      await open(page, path);
      await page.waitForLoadState("networkidle");
      const moving = await names(page);
      expect(moving.length, `${name} with movement: ${moving.join(", ")}`).toBeLessThanOrEqual(LIMIT[name]);
      expect(moving, `${name}: the plain art stays still with the movement of the festival`).not.toEqual(expect.arrayContaining(["art-coin"]));
      expect(moving.filter((animation) => /^art-(torch|coin|mail|dwarf)$/.test(animation)), `${name}: the plain art's animations`).toEqual([]);
    }
  });

  test("the vines twinkle on the pages that have room, as one thing: the two sides are one @once", async ({ page }) => {
    await open(page, "/about/");
    await page.waitForLoadState("networkidle");
    expect((await names(page)).filter((animation) => animation === "yule-side-twinkle")).toEqual(["yule-side-twinkle"]);
    expect(await page.evaluate(() => document.getAnimations().filter((a) => a.animationName === "yule-side-twinkle").length), "both sides").toBe(2);
  });
});

test.describe("both colour themes", () => {
  test.use({ viewport: WIDE });

  for (const scheme of ["light", "dark"]) {
    test(`axe finds no contrast problem on the home, trio and About pages in the weeks, ${scheme} theme @once`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: scheme });
      for (const path of ["/", TRIO, "/about/"]) {
        await open(page, path);
        const result = await new AxeBuilder({ page }).withRules(["color-contrast"]).analyze();
        expect(result.violations.map((violation) => `${violation.id}: ${violation.nodes.map((node) => node.target.join(" ")).join("; ")}`), path).toEqual([]);
      }
    });
  }
});

test.describe("what the festive pictures weigh a window", () => {
  /** The festive PNGs a window fetches on a page, by name, before it scrolls and after it has scrolled to the end. */
  async function weigh(page, path) {
    const files = new Map();
    page.on("response", async (response) => {
      const url = new URL(response.url());
      const found = /\/assets\/(yule-[a-z0-9-]+)-[A-Z0-9]{8}\.png$/.exec(url.pathname);
      if (!found) return;
      try {
        files.set(found[1], (await response.body()).length);
      } catch {
        // (a response cancelled with the page has no body to count)
      }
    });
    await open(page, path);
    await page.waitForLoadState("networkidle");
    const before = new Map(files);
    await page.locator(".foot-ogres img").scrollIntoViewIfNeeded();
    await expect.poll(() => page.locator(".foot-ogres img").evaluate((node) => node.complete && node.naturalWidth)).toBe(224);
    await page.waitForLoadState("networkidle");
    await expect.poll(() => files.has("yule-ogres-pair")).toBe(true);
    return { before, after: new Map(files) };
  }
  const total = (files) => [...files.values()].reduce((sum, bytes) => sum + bytes, 0);

  for (const [label, size, most] of [
    ["a phone", PHONE, 80 * 1024],
    ["a 1440 px window", WIDE, 280 * 1024],
  ]) {
    for (const [name, path] of [["home", "/"], ["trio", TRIO]]) {
      test(`${label}: the ${name} page is sent the festive pictures it is sent, and no more than the limit, before and after the scroll @once`, async ({ page }) => {
        await page.setViewportSize(size);
        const { before, after } = await weigh(page, path);
        test.info().annotations.push({ type: "festive bytes", description: `${label}, ${name}: ${total(before)} before scrolling, ${total(after)} after (${[...after].map(([file, bytes]) => `${file} ${bytes}`).join(", ")})` });
        expect(total(before)).toBeGreaterThan(0);
        if (name === "trio") expect(before.has("yule-ogres-pair"), "the pair in the footer of a long page is not asked for before the scroll").toBe(false);
        expect(total(after)).toBeLessThanOrEqual(most);
      });
    }
  }
});
