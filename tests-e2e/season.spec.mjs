// The festive season in a real browser (static/season.js, read by the boot script before the first paint; static/season.json says the weeks; art.css and site.css say what is drawn): the clock is
// pinned for each test (Playwright's own clock and a time zone, so that "the visitor's own date" is a thing the test chooses), and the root element is looked at where the visitor would see it.
//
//  * in the weeks, the root has `data-season` (and `data-season-window`) before the page paints, unless the visitor turned the art off; out of the weeks it has neither, and nothing is stored or asked for;
//  * the button that turns the art off and on is a real button whose words are its state, worked by the keyboard, and the choice is kept (in local storage, as "off") and forgotten when the art is turned on
//    again; it is next to the theme button on a wide window and in the footer on a narrow one (where the header is a bar and a row more in it would push a phone's answer off its first screen), with the same words
//    in both; it is shown only where the site has festive art (art.css shows it) and it moves nothing when its script shows it;
//  * a festive file is fetched only under the attribute: with the art off, or out of the weeks, no request is made for one;
//  * for a visitor whose system asks for less motion nothing moves, in the weeks; one more button ("Movement") lets the festive art move, and is shown to that visitor only; the button of the effects is shown only
//    where an effect can be drawn (the art on, and movement allowed by the system or by that choice).
//
// Tests without @once run in the four views of playwright.config.mjs (a 1280 and a 360 px window, light and dark).

import { expect, open, test } from "./support.mjs";

test.use({ look: null }); // (every test here pins its own clock: the date that the other specs are given is not moved under it)

/** A day inside the weeks of the festival, as the visitor's clock says it. */
const IN_THE_WEEKS = "2026-12-20T10:00:00Z";
/** A day outside them. */
const OUT_OF_THE_WEEKS = "2026-07-01T12:00:00Z";

/** Pin the visitor's clock: `iso` is a moment (UTC), and the time zone of the test says which date that is for the visitor. */
async function pin(page, iso) {
  await page.clock.setFixedTime(new Date(iso));
}

/** The one button of a kind that the visitor sees (the header's on a wide window, the footer's on a narrow one): `kind` is "season-toggle", "effects-toggle" or "motion-toggle". */
const control = (page, kind) => page.locator(`.${kind}:visible`);

/** Open a page that the site answers with a 404 (the page of an address it has no file for) the way open() opens one: and wait for the page script to show the theme button. */
async function openLost(page, path) {
  await page.goto(path, { waitUntil: "commit" });
  await expect(page.locator("#theme-toggle")).toBeVisible({ timeout: 20_000 });
  await page.waitForLoadState("load");
}

/** The festive files a page asks for (the PNGs of the manifest entries that name the season: their names begin with `yule-`), as the file names without their hash, in the order they were asked for. */
function watchFestiveFiles(page) {
  const asked = [];
  // a route (which only lets the request through) turns the browser's cache off for the page: a lazy picture that is in the memory cache from an earlier page is shown at once even where it has no box, and the test would count that
  // as a request, where it is no traffic at all
  page.route(/\/assets\/yule-[a-z0-9-]+-[A-Z0-9]{8}\.png$/, (route) => route.continue());
  page.on("request", (request) => {
    const found = /\/assets\/(yule-[a-z0-9-]+?)-[A-Z0-9]{8}\.png$/.exec(new URL(request.url()).pathname);
    if (found) asked.push(found[1]);
  });
  return asked;
}

const root = (page) => page.evaluate(() => ({ season: document.documentElement.getAttribute("data-season"), window: document.documentElement.getAttribute("data-season-window") }));
const stored = (page) => page.evaluate(() => window.localStorage.getItem("trioforge-season"));
const animations = (page) => page.evaluate(() => document.getAnimations().map((a) => a.animationName));

test.describe("by the clock of a visitor in UTC", () => {
  test.use({ timezoneId: "UTC" });

  test("in the weeks the root has the season before the page paints @once", async ({ page }) => {
    await pin(page, IN_THE_WEEKS);
    await page.addInitScript(() => {
      window.__season = { setAt: null, firstPaint: null };
      new MutationObserver(() => {
        if (window.__season.setAt === null && document.documentElement?.hasAttribute("data-season")) window.__season.setAt = performance.now();
      }).observe(document, { attributes: true, childList: true, subtree: true });
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) if (entry.name === "first-contentful-paint" && window.__season.firstPaint === null) window.__season.firstPaint = entry.startTime; // (the first paint of the browser can be the blank page while the head's script is still being fetched: it is the first paint of anything written that the festive art must be there for)
      }).observe({ type: "paint", buffered: true });
    });
    await open(page, "/");
    const seen = await page.evaluate(() => window.__season);
    expect(seen.setAt, "the attribute was set").not.toBeNull();
    expect(seen.firstPaint, "the page painted").not.toBeNull();
    expect(seen.setAt, "before the first paint").toBeLessThan(seen.firstPaint);
    expect(await root(page)).toEqual({ season: "yule", window: "yule" });
  });

  for (const [what, iso] of [
    ["the day before the first day", "2026-12-13T23:59:00Z"],
    ["the day after the last day", "2027-01-07T00:01:00Z"],
    ["the middle of the year", OUT_OF_THE_WEEKS],
  ]) {
    test(`out of the weeks (${what}) the root has neither mark and nothing is stored @once`, async ({ page }) => {
      await pin(page, iso);
      await open(page, "/");
      expect(await root(page)).toEqual({ season: null, window: null });
      expect(await stored(page)).toBeNull();
      await expect(page.locator(".season-toggle:visible")).toHaveCount(0);
      for (const node of await page.locator(".season-toggle, .effects-toggle, .motion-toggle").all()) {
        expect(await node.evaluate((n) => getComputedStyle(n).display), "no box out of the weeks").toBe("none");
        await expect(node).not.toHaveAttribute("data-live", "");
      }
    });
  }

  for (const [what, iso] of [
    ["the first day", "2026-12-14T00:01:00Z"],
    ["the last day of the year", "2026-12-31T23:59:00Z"],
    ["the first day of the next year", "2027-01-01T00:01:00Z"],
    ["the last day", "2027-01-06T23:59:00Z"],
  ]) {
    test(`in the weeks (${what}) the root has the season @once`, async ({ page }) => {
      await pin(page, iso);
      await open(page, "/");
      expect(await root(page)).toEqual({ season: "yule", window: "yule" });
    });
  }

  test("the 404 page is in the season too, and the button works there @once", async ({ page }) => {
    await pin(page, IN_THE_WEEKS);
    await openLost(page, "/this-address-has-no-page-of-its-own/");
    expect(await root(page)).toEqual({ season: "yule", window: "yule" });
    await page.getByRole("button", { name: "Festive art: on" }).click();
    await expect(page.getByRole("button", { name: "Festive art: off" })).toBeVisible();
    expect(await root(page)).toEqual({ season: null, window: "yule" });
    expect(await stored(page)).toBe("off");
  });
});

test.describe("the date is the visitor's own", () => {
  // 20:00 UTC on the last day of the weeks is the next morning in Auckland and the afternoon of the same day in Los Angeles
  test.describe("in Auckland", () => {
    test.use({ timezoneId: "Pacific/Auckland" });
    test("is the day after the last, so no season @once", async ({ page }) => {
      await pin(page, "2027-01-06T20:00:00Z");
      await open(page, "/");
      expect(await root(page)).toEqual({ season: null, window: null });
    });
  });
  test.describe("in Los Angeles", () => {
    test.use({ timezoneId: "America/Los_Angeles" });
    test("is the last day, so the season @once", async ({ page }) => {
      await pin(page, "2027-01-06T20:00:00Z");
      await open(page, "/");
      expect(await root(page)).toEqual({ season: "yule", window: "yule" });
    });
  });
});

test.describe("the button that turns the festive art off and on", () => {
  test.use({ timezoneId: "UTC" });

  test.beforeEach(async ({ page }) => {
    await pin(page, IN_THE_WEEKS);
  });

  test("is a button beside the theme's on a wide window, says the state in its words, and turns the art off and on @once", async ({ page }) => {
    await open(page, "/");
    const button = page.locator("#season-toggle");
    await expect(button).toBeVisible();
    await expect(button).toHaveText("Festive art: on");
    expect(await button.evaluate((node) => node.tagName + node.getAttribute("type"))).toBe("BUTTONbutton");
    expect(await button.evaluate((node) => node.previousElementSibling?.id), "it follows the theme button").toBe("theme-toggle");
    await button.click();
    await expect(button).toHaveText("Festive art: off");
    expect(await root(page)).toEqual({ season: null, window: "yule" });
    expect(await stored(page)).toBe("off");
    await button.click();
    await expect(button).toHaveText("Festive art: on");
    expect(await root(page)).toEqual({ season: "yule", window: "yule" });
    expect(await stored(page), "turned on again, nothing is kept").toBeNull();
  });

  test("turns the art off and on in every view, and says the state in its words", async ({ page }) => {
    await open(page, "/");
    const button = control(page, "season-toggle");
    await expect(button).toHaveText("Festive art: on");
    await button.click();
    await expect(button).toHaveText("Festive art: off");
    expect(await root(page)).toEqual({ season: null, window: "yule" });
    expect(await stored(page)).toBe("off");
    await button.click();
    await expect(button).toHaveText("Festive art: on");
    expect(await root(page)).toEqual({ season: "yule", window: "yule" });
  });

  test("keeps the choice for the next page and the next visit, and the choice is shown", async ({ page }) => {
    await open(page, "/");
    await control(page, "season-toggle").click();
    await expect(control(page, "season-toggle")).toHaveText("Festive art: off");
    await open(page, "/about/");
    expect(await root(page), "off on the next page, from the first frame").toEqual({ season: null, window: "yule" });
    await expect(control(page, "season-toggle")).toHaveText("Festive art: off");
    await page.reload();
    await expect(control(page, "season-toggle")).toHaveText("Festive art: off");
    expect(await root(page)).toEqual({ season: null, window: "yule" });
    await control(page, "season-toggle").click();
    await open(page, "/changelog/");
    expect(await root(page)).toEqual({ season: "yule", window: "yule" });
  });

  test("is reached by the keyboard after the theme button and worked with Enter and with Space on a wide window @once", async ({ page }) => {
    await open(page, "/");
    await page.locator("#theme-toggle").focus();
    await page.keyboard.press("Tab");
    await expect(page.locator("#season-toggle")).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.locator("#season-toggle")).toHaveText("Festive art: off");
    await expect(page.locator("#season-toggle")).toBeFocused();
    await page.keyboard.press("Space");
    await expect(page.locator("#season-toggle")).toHaveText("Festive art: on");
    expect(await root(page)).toEqual({ season: "yule", window: "yule" });
  });

  test("has its name in the accessibility tree, the same as its words, once: the other place's button is not there", async ({ page }) => {
    await open(page, "/");
    await expect(page.getByRole("button", { name: "Festive art: on" })).toHaveCount(1);
    await page.getByRole("button", { name: "Festive art: on" }).click();
    await expect(page.getByRole("button", { name: "Festive art: off" })).toHaveCount(1);
    await expect(page.getByRole("button", { name: "Festive art: on" })).toHaveCount(0);
  });

  test("is in the header on a narrow window too, in a row under the menu, with the same words, and the footer has none @once", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await open(page, "/");
    const button = page.locator("#season-toggle");
    await expect(button).toBeVisible();
    await expect(page.locator(".season-toggle:visible")).toHaveCount(1);
    expect(await page.locator(".foot-festive").count(), "the footer has no copy").toBe(0);
    await expect(button).toHaveText("Festive art: on");
    await button.click();
    await expect(button).toHaveText("Festive art: off");
    expect(await root(page)).toEqual({ season: null, window: "yule" });
    await page.setViewportSize({ width: 1280, height: 800 });
    await expect(page.locator("#season-toggle")).toHaveText("Festive art: off");
    await expect(page.locator(".season-toggle:visible")).toHaveCount(1);
  });

  test("is shown with nothing moving that did not move without it (its room, and the theme button's, are there from the first frame)", async ({ page }) => {
    /** What moves in the header, the column and the footer while a page of the site starts, by the clock `iso` (what the festive art's own boxes do is not counted: they move with the header, which is the theme button's doing). */
    const moved = async (target, iso) => {
      await target.clock.setFixedTime(new Date(iso));
      // the page script is answered late, in both looks, so that the page is painted before it runs and every shift that it makes is seen (a fast answer would let it run before the first paint in one look and not in the other)
      await target.route(/\/assets\/app-[A-Z0-9]{8}\.js$/, async (route) => {
        await new Promise((resolve) => setTimeout(resolve, 400));
        await route.continue();
      });
      await target.addInitScript(() => {
        window.__moved = [];
        new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) {
            for (const source of entry.sources ?? []) {
              const node = source.node;
              if (node && node.closest?.(".site-header, main, .site-footer") && !String(node.className).includes("art-yule")) window.__moved.push(`${node.nodeName}#${node.id}.${node.className}`);
            }
          }
        }).observe({ type: "layout-shift", buffered: true });
      });
      await open(target, "/about/"); // (a page whose own code moves nothing but the buttons of the header: the home page's picker and the trio page's rows are drawn by script, as they always were)
      await target.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
      return new Set(await target.evaluate(() => window.__moved));
    };
    const inSeason = await moved(page, IN_THE_WEEKS);
    await expect(control(page, "season-toggle")).toBeVisible();
    const other = await page.context().newPage(); // (the same page out of the weeks, in a page of its own: the first one has its own routes and scripts)
    const outOfSeason = await moved(other, OUT_OF_THE_WEEKS);
    await other.close();
    expect([...inSeason].filter((node) => !outOfSeason.has(node)), "what moves in the weeks and did not move out of them").toEqual([]);
  });

  test("is not shown out of the weeks, where the page has the button and no room for it @once", async ({ page }) => {
    await pin(page, OUT_OF_THE_WEEKS);
    await open(page, "/");
    await expect(page.locator("#season-toggle")).toBeHidden();
    expect(await page.locator("#season-toggle").evaluate((node) => getComputedStyle(node).display)).toBe("none");
  });
});

test.describe("the effects", () => {
  test.use({ timezoneId: "UTC" });

  test.beforeEach(async ({ page }) => {
    await pin(page, IN_THE_WEEKS);
  });

  const effects = (page) => page.evaluate(() => document.documentElement.getAttribute("data-effects"));
  const kept = (page) => page.evaluate(() => window.localStorage.getItem("trioforge-effects"));

  test("is one button beside the festive art's, off until it is pressed, going round off, snow, motes @once", async ({ page }) => {
    await open(page, "/");
    const button = page.locator("#effects-toggle");
    await expect(button).toBeVisible();
    await expect(button).toHaveText("Effects: off");
    expect(await button.evaluate((node) => node.previousElementSibling?.id), "it follows the movement button, which follows the festive art's (the button that appears must not take the place of the one pressed)").toBe("motion-toggle");
    expect(await effects(page)).toBeNull();
    expect(await kept(page)).toBeNull();
    await button.click();
    await expect(button).toHaveText("Effects: snow");
    expect([await effects(page), await kept(page)]).toEqual(["snow", "snow"]);
    await button.click();
    await expect(button).toHaveText("Effects: sparks");
    expect([await effects(page), await kept(page)]).toEqual(["motes", "motes"]);
    await button.click();
    await expect(button).toHaveText("Effects: off");
    expect([await effects(page), await kept(page)], "off, nothing is kept").toEqual([null, null]);
  });

  test("is remembered, is set from the first frame on the next page, and is worked with the keyboard @once", async ({ page }) => {
    await open(page, "/");
    await page.locator("#season-toggle").focus();
    await page.keyboard.press("Tab");
    await expect(page.locator("#effects-toggle")).toBeFocused();
    await page.keyboard.press("Enter");
    await page.keyboard.press("Space");
    await expect(page.locator("#effects-toggle")).toHaveText("Effects: sparks");
    await open(page, "/about/");
    expect(await effects(page), "set before the page script has run").toBe("motes");
    await expect(page.locator("#effects-toggle")).toHaveText("Effects: sparks");
  });

  test("shows the layer of the chosen effect only, and asks for the tiles of that effect only @once", async ({ page }) => {
    const asked = watchFestiveFiles(page);
    await open(page, "/");
    await page.waitForLoadState("networkidle");
    await expect(page.locator(".yule-snow")).toBeHidden();
    await expect(page.locator(".yule-motes")).toBeHidden();
    expect(asked.filter((name) => /^yule-(snow|motes)-/.test(name)), "no effect: no tile is asked for").toEqual([]);
    await page.locator("#effects-toggle").click(); // snow
    await expect(page.locator(".yule-snow")).toBeVisible();
    await expect(page.locator(".yule-motes")).toBeHidden();
    await expect.poll(() => asked.filter((name) => /^yule-snow-/.test(name)).sort()).toEqual(["yule-snow-1", "yule-snow-2", "yule-snow-3"]);
    expect(asked.filter((name) => /^yule-motes-/.test(name))).toEqual([]);
    await page.locator("#effects-toggle").click(); // motes
    await expect(page.locator(".yule-motes")).toBeVisible();
    await expect(page.locator(".yule-snow")).toBeHidden();
    await expect.poll(() => asked.filter((name) => /^yule-motes-[123](-light)?$/.test(name)).length).toBe(3);
    // the festive art off: no effect whatever is chosen, and no tile
    asked.length = 0;
    await page.locator("#season-toggle").click();
    await page.reload();
    await page.waitForLoadState("networkidle");
    expect(await effects(page), "the choice is still motes").toBe("motes");
    await expect(page.locator(".yule-motes")).toBeHidden();
    await expect(page.locator(".effects-toggle:visible"), "and the button of the effects is not offered: it could draw nothing").toHaveCount(0);
    expect(asked, "with the festive art off: no festive file is asked for").toEqual([]);
    // out of the weeks, whatever is kept
    await pin(page, OUT_OF_THE_WEEKS);
    await page.reload();
    await page.waitForLoadState("networkidle");
    expect(await effects(page)).toBeNull();
    await expect(page.locator(".yule-motes")).toBeHidden();
    expect(asked, "out of the weeks: no festive file is asked for").toEqual([]);
  });

  test("covers the window, takes no pointer, and moves by a transform alone @once", async ({ page }) => {
    await page.addInitScript(() => window.localStorage.setItem("trioforge-effects", "snow"));
    await open(page, "/");
    const layer = page.locator(".yule-snow");
    await expect(layer).toBeVisible();
    expect(await layer.evaluate((node) => {
      const css = getComputedStyle(node);
      return { position: css.position, pointerEvents: css.pointerEvents, width: node.getBoundingClientRect().width, height: node.getBoundingClientRect().height, window: [innerWidth, innerHeight] };
    })).toEqual({ position: "fixed", pointerEvents: "none", width: page.viewportSize().width, height: page.viewportSize().height, window: [page.viewportSize().width, page.viewportSize().height] });
    const properties = await page.evaluate(() => document.getAnimations().filter((a) => a.animationName === "yule-snow-fall").flatMap((a) => a.effect.getKeyframes().flatMap((k) => Object.keys(k))));
    expect([...new Set(properties.filter((name) => !["offset", "computedOffset", "easing", "composite"].includes(name)))], "only the transform moves").toEqual(["transform"]);
    await page.locator("#theme-toggle").click(); // (a click goes through it to what is under it)
    await expect(page.locator("#theme-toggle")).toHaveText(/Theme: (light|dark)/);
  });
});

test.describe("a visitor whose system asks for less motion", () => {
  test.use({ timezoneId: "UTC", reducedMotion: "reduce" });

  test.beforeEach(async ({ page }) => {
    await pin(page, IN_THE_WEEKS);
  });

  const motion = (page) => page.evaluate(() => ({ attribute: document.documentElement.getAttribute("data-motion"), kept: window.localStorage.getItem("trioforge-motion") }));

  test("has nothing that moves on any page in the weeks, still lights and a still banner, and is offered the button for movement and not the effects @once", async ({ page }) => {
    const asked = watchFestiveFiles(page);
    for (const path of ["/", "/about/", "/trio/pal-mnk-ber/", "/this-address-has-no-page-of-its-own/"]) {
      if (path.includes("no-page")) await openLost(page, path);
      else await open(page, path);
      await page.waitForLoadState("networkidle");
      expect(await animations(page), path).toEqual([]);
      await expect(control(page, "motion-toggle"), path).toHaveText("Movement: off");
      await expect(control(page, "effects-toggle"), `${path}: an effect could not be drawn, so its button is not offered`).toHaveCount(0);
      await expect(control(page, "season-toggle"), path).toHaveText("Festive art: on");
    }
    expect(asked, "the still lights come, and the pictures that only move do not").toContain("yule-lights-still");
    expect(asked.filter((name) => ["yule-lights-flames", "yule-lights-base", "yule-banner-lights", "yule-banner-base"].includes(name)), "no frame of the flames or of the lights of the lettering is asked for").toEqual([]);
  });

  test("is shown the lights as one still picture and the candles at rest @once", async ({ page }) => {
    await open(page, "/");
    expect(await page.locator(".yule-lights > .art-yule-lights-still").evaluate((node) => getComputedStyle(node).display)).toBe("block");
    expect(await page.locator(".yule-lights > .art-yule-lights-flames").evaluate((node) => getComputedStyle(node).display)).toBe("none");
    expect(await page.locator(".art-yule-candle-teal").evaluate((node) => getComputedStyle(node).animationName)).toBe("none");
    expect(await page.locator(".art-yule-candle-teal").evaluate((node) => parseFloat(getComputedStyle(node).backgroundPositionX)), "on its second frame").toBeLessThan(0);
    expect((await motion(page)).attribute).toBeNull();
  });

  test("moves as any visitor's page does after the choice: the lights, the candles, the banner, and the effects the button then offers @once", async ({ page }) => {
    const asked = watchFestiveFiles(page);
    await open(page, "/");
    await page.waitForLoadState("networkidle");
    const button = control(page, "motion-toggle");
    await button.click();
    await expect(button).toHaveText("Movement: on");
    expect(await motion(page)).toEqual({ attribute: "on", kept: "on" });
    await expect.poll(() => animations(page).then((names) => [...new Set(names)].sort())).toEqual(expect.arrayContaining(["art-yule-candle-gold", "art-yule-candle-teal", "art-yule-lights-flames", "yule-banner-lights"]));
    await expect.poll(() => asked).toEqual(expect.arrayContaining(["yule-lights-flames", "yule-lights-base", "yule-banner-lights", "yule-banner-base"]));
    expect(await page.locator(".yule-lights > .art-yule-lights-still").evaluate((node) => getComputedStyle(node).display)).toBe("none");
    // the effects are offered now, and draw
    const effects = control(page, "effects-toggle");
    await expect(effects).toHaveText("Effects: off");
    await effects.click();
    await expect(page.locator(".yule-snow")).toBeVisible();
    await expect.poll(() => animations(page)).toContain("yule-snow-fall");
    // and the choice is taken back: nothing moves, and the effects are not offered
    await button.click();
    await expect(button).toHaveText("Movement: off");
    expect(await motion(page)).toEqual({ attribute: null, kept: null });
    await expect(page.locator(".yule-snow")).toBeHidden();
    await expect(control(page, "effects-toggle")).toHaveCount(0);
    await expect.poll(() => animations(page)).toEqual([]);
  });

  // The owner's window: 3072 x 1728 CSS pixels, so the art is doubled again (--art-m is 2). The snow and the motes come with the choice of movement, and cover the whole window at that size.
  test("is offered snow and motes by the choice of movement on a window 3072 px wide, and both cover the whole window with the art doubled @once", async ({ page }) => {
    await page.setViewportSize({ width: 3072, height: 1728 });
    await open(page, "/");
    await page.waitForLoadState("networkidle");
    expect(await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--art-m").trim())).toBe("2");
    await expect(control(page, "effects-toggle"), "an effect could not be drawn yet, so it is not offered").toHaveCount(0);
    await control(page, "motion-toggle").click();
    const effects = control(page, "effects-toggle");
    await expect(effects).toHaveText("Effects: off");
    for (const [word, layer, tile] of [["snow", ".yule-snow", "snow"], ["motes", ".yule-motes", "motes"]]) {
      await effects.click();
      await expect(effects).toHaveText(new RegExp(`^Effects: ${word === "snow" ? "snow" : "(motes|sparks)"}$`));
      await expect(page.locator(layer)).toBeVisible();
      const drawn = await page.evaluate(({ layer, tile }) => {
        const root = getComputedStyle(document.documentElement);
        const host = document.querySelector(layer).getBoundingClientRect();
        return {
          window: [innerWidth, innerHeight],
          host: [host.left, host.top, host.width, host.height],
          layers: [...document.querySelectorAll(`${layer} > span`)].map((span) => {
            const css = getComputedStyle(span);
            const box = span.getBoundingClientRect();
            const n = span.className.match(/-(\d)$/)[1];
            return { box: [box.left, box.top, box.right, box.bottom], image: css.backgroundImage, size: css.backgroundSize, wide: parseFloat(root.getPropertyValue(`--art-yule-${tile}-${n}-w`)), animated: span.getAnimations().length };
          }),
        };
      }, { layer, tile });
      expect(drawn.host, `${word}: the layer is the window`).toEqual([0, 0, 3072, 1728]);
      expect(drawn.layers).toHaveLength(3);
      for (const one of drawn.layers) {
        expect(one.box[0], `${word}: from the left edge`).toBeLessThanOrEqual(0);
        expect(one.box[1], `${word}: from the top edge`).toBeLessThanOrEqual(0);
        expect(one.box[2], `${word}: to the right edge`).toBeGreaterThanOrEqual(3072);
        expect(one.box[3], `${word}: to the bottom edge`).toBeGreaterThanOrEqual(1728);
        expect(one.image, `${word}: the tile is there`).toMatch(/url\(.*yule-(snow|motes)-\d/);
        expect(parseFloat(one.size) % (one.wide * 2), `${word}: the tile is drawn at a whole multiple of its size, doubled by the art's own doubling`).toBe(0);
        expect(one.animated, `${word}: it moves, since the choice of movement was made`).toBeGreaterThan(0);
      }
    }
    await effects.click();
    await expect(effects).toHaveText("Effects: off");
  });

  test("keeps the choice for the next page and the next visit, and has it from the first frame @once", async ({ page }) => {
    await open(page, "/");
    await control(page, "motion-toggle").click();
    expect(await motion(page)).toEqual({ attribute: "on", kept: "on" });
    await open(page, "/about/");
    expect(await motion(page), "set before the page script has run").toEqual({ attribute: "on", kept: "on" });
    await expect(control(page, "motion-toggle")).toHaveText("Movement: on");
    await page.reload();
    await expect(control(page, "motion-toggle")).toHaveText("Movement: on");
    await expect.poll(() => animations(page).then((names) => names.length)).toBeGreaterThan(0);
  });

  test("has the choice taken off the page while the festive art is off, and the system's request holds for the whole site @once", async ({ page }) => {
    await page.addInitScript(() => window.localStorage.setItem("trioforge-motion", "on"));
    await open(page, "/");
    await expect.poll(() => animations(page).then((names) => names.length)).toBeGreaterThan(0);
    await control(page, "season-toggle").click(); // the art off
    expect(await motion(page)).toEqual({ attribute: null, kept: "on" });
    await expect(page.locator(".motion-toggle:visible"), "no button is left that could take the choice back").toHaveCount(0);
    await expect.poll(() => animations(page)).toEqual([]);
    await control(page, "season-toggle").click(); // the art on again: the choice is still there
    expect((await motion(page)).attribute).toBe("on");
  });

  test("is not shown the button for movement out of the weeks, whatever is kept @once", async ({ page }) => {
    await pin(page, OUT_OF_THE_WEEKS);
    await page.addInitScript(() => window.localStorage.setItem("trioforge-motion", "on"));
    await open(page, "/");
    expect(await motion(page)).toEqual({ attribute: null, kept: "on" });
    await expect(page.locator(".motion-toggle:visible")).toHaveCount(0);
    expect(await animations(page)).toEqual([]);
  });

  test("finds the button in the header on a narrow window too, with the same words @once", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await open(page, "/");
    const header = page.locator(".site-header .motion-toggle:visible");
    await expect(header).toHaveCount(1);
    await expect(header).toHaveText("Movement: off");
    await header.click();
    await expect(header).toHaveText("Movement: on");
    expect((await motion(page)).attribute).toBe("on");
    await expect(page.locator(".site-header .effects-toggle:visible")).toBeVisible();
    expect(await page.locator(".foot-festive").count(), "the footer has no copy").toBe(0);
  });

  for (const [what, viewport] of [
    ["a wide window", { width: 1440, height: 900 }],
    ["a phone", { width: 360, height: 740 }],
  ]) {
    test(`puts nothing else under the pointer when Movement is pressed: the effects button was there out of sight, and shows in its own room, on ${what} @once`, async ({ page }) => {
      await page.setViewportSize(viewport);
      await open(page, "/");
      await page.waitForLoadState("networkidle");
      const movement = control(page, "motion-toggle");
      await movement.scrollIntoViewIfNeeded();
      await expect(movement).toHaveText("Movement: off");
      /** The effects button that has a box (the header's on a wide window, the footer's on a narrow one): whether it can be seen, and where it is. */
      const room = () =>
        page.evaluate(() =>
          [...document.querySelectorAll(".effects-toggle")]
            .filter((node) => node.getClientRects().length > 0)
            .map((node) => {
              const box = node.getBoundingClientRect();
              return { visibility: getComputedStyle(node).visibility, top: box.top, height: box.height, width: box.width, left: box.left };
            }),
        );
      await expect(control(page, "effects-toggle"), "not offered before the choice").toHaveCount(0);
      const before = await room();
      expect(before.length, "but it keeps its room").toBe(1);
      expect(before[0].visibility, "out of sight (so it cannot be focused, pressed or read)").toBe("hidden");
      expect(before[0].width * before[0].height, "in a box of its own size").toBeGreaterThan(0);
      const box = await movement.boundingBox();
      const point = { x: box.x + box.width / 2, y: box.y + box.height / 2 };
      const pressed = await movement.elementHandle();
      await movement.click();
      await expect(movement).toHaveText("Movement: on");
      expect(await page.evaluate(([{ x, y }, node]) => document.elementFromPoint(x, y)?.closest("button") === node, [point, pressed]), "the button that is under the pointer after the press is the one that was pressed").toBe(true);
      const after = await movement.boundingBox();
      test.info().annotations.push({ type: "movement button", description: `before ${JSON.stringify(box)}, after ${JSON.stringify(after)}` });
      expect(after.y, "it did not move down or up").toBeCloseTo(box.y, 0);
      expect(after.height, "and is as high").toBeCloseTo(box.height, 0);
      expect(after.x + after.width / 2, "and its middle did not move sideways").toBeCloseTo(box.x + box.width / 2, 0);
      const shown = await room();
      expect(shown.length).toBe(1);
      expect(shown[0].visibility, "the effects button is shown now").toBe("visible");
      expect([shown[0].top, shown[0].height], "in the room it kept").toEqual([before[0].top, before[0].height]);
      await expect(control(page, "effects-toggle")).toHaveText("Effects: off");
    });
  }
});

test.describe("a visitor whose system asks for less motion, at the width of a phone (360 px)", () => {
  test.use({ timezoneId: "UTC", reducedMotion: "reduce", viewport: { width: 360, height: 740 } });

  test.beforeEach(async ({ page }) => {
    await pin(page, IN_THE_WEEKS);
  });

  const motion = (page) => page.evaluate(() => ({ attribute: document.documentElement.getAttribute("data-motion"), kept: window.localStorage.getItem("trioforge-motion") }));
  /** The picture that the header's band of lights is made of, as the stylesheet draws it (the band is a pseudo-element of the header on a window where the header is a bar). */
  const band = (page) => page.evaluate(() => getComputedStyle(document.querySelector(".site-header"), "::before").backgroundImage);

  test("has nothing that moves, the lights of the header as one still picture, the button for movement in the header and no button for the effects @once", async ({ page }) => {
    const asked = watchFestiveFiles(page);
    for (const path of ["/", "/about/", "/trio/pal-mnk-ber/", "/this-address-has-no-page-of-its-own/"]) {
      if (path.includes("no-page")) await openLost(page, path);
      else await open(page, path);
      await page.waitForLoadState("networkidle");
      expect(await animations(page), path).toEqual([]);
      await expect(control(page, "motion-toggle"), path).toHaveText("Movement: off");
      await expect(page.locator(".effects-toggle:visible"), `${path}: no button for the effects`).toHaveCount(0);
      expect(await band(page), path).toMatch(/yule-lights-still-[A-Z0-9]{8}\.png/);
    }
    expect(asked.filter((name) => ["yule-lights-flames", "yule-lights-base", "yule-banner-lights", "yule-banner-base"].includes(name)), "no frame of the flames or of the banner's lights is asked for").toEqual([]);
  });

  test("moves after the choice (the lights of the header), offers the effects, keeps the choice, and gives it up with the art @once", async ({ page }) => {
    const asked = watchFestiveFiles(page);
    await open(page, "/about/");
    const foot = control(page, "motion-toggle");
    await foot.click();
    await expect(foot).toHaveText("Movement: on");
    expect(await motion(page)).toEqual({ attribute: "on", kept: "on" });
    await expect.poll(() => animations(page)).toContain("yule-header-lights");
    await expect.poll(() => asked).toEqual(expect.arrayContaining(["yule-lights-flames", "yule-lights-base"]));
    expect(await band(page)).toMatch(/yule-lights-flames-[A-Z0-9]{8}\.png.*yule-lights-base-[A-Z0-9]{8}\.png/);
    await expect(control(page, "effects-toggle")).toHaveText("Effects: off");
    await open(page, "/");
    expect(await motion(page), "from the first frame of the next page").toEqual({ attribute: "on", kept: "on" });
    await control(page, "season-toggle").click();
    expect(await motion(page), "with the art off the system's request holds").toEqual({ attribute: null, kept: "on" });
    await expect.poll(() => animations(page)).toEqual([]);
    await expect(page.locator(".motion-toggle:visible")).toHaveCount(0);
  });
});

test.describe("a visitor who chose movement for the festive art", () => {
  test.use({ timezoneId: "UTC", reducedMotion: "reduce" });

  test("has the plain art still: the coin, the dwarf and the mail do not move with the festive art, and no transition is given back @once", async ({ page }) => {
    await pin(page, IN_THE_WEEKS);
    await page.addInitScript(() => window.localStorage.setItem("trioforge-motion", "on"));
    for (const path of ["/", "/trio/pal-mnk-ber/"]) {
      await open(page, path);
      await page.waitForLoadState("networkidle");
      const names = await animations(page);
      expect(names, `${path}: the festive art moves`).toEqual(expect.arrayContaining(["art-yule-candle-teal", "art-yule-lights-flames"]));
      expect(names.filter((name) => /^art-(torch|coin|mail|dwarf)$/.test(name)), `${path}: the plain art does not`).toEqual([]);
    }
    expect(await page.evaluate(() => getComputedStyle(document.querySelector(".theme-toggle")).transitionDuration), "no transition").toMatch(/^0s(, 0s)*$/);
  });
});

test.describe("a visitor whose system does not ask for less motion", () => {
  test.use({ timezoneId: "UTC", reducedMotion: "no-preference" });

  test("is offered no button for movement, in any view, and the festive art moves", async ({ page }) => {
    await pin(page, IN_THE_WEEKS);
    await open(page, "/");
    await expect(page.locator(".motion-toggle:visible")).toHaveCount(0);
    for (const node of await page.locator(".motion-toggle").all()) expect(await node.evaluate((n) => getComputedStyle(n).display), "no box at all").toBe("none");
    await expect(control(page, "effects-toggle")).toHaveText("Effects: off");
    await expect.poll(() => animations(page).then((names) => names.length)).toBeGreaterThan(0);
  });
});

test.describe("a site that has no festive art", () => {
  test.use({ timezoneId: "UTC" });

  test("shows no button in the weeks, though the root has the season (the stylesheet draws nothing under it) @once", async ({ page }) => {
    // the stylesheet is answered as a site's would be that has no festive art: art.css has the rules that show the buttons only when some entry of its manifest names a season, and the picture rules under the season's attribute
    await page.route(/\/assets\/site-[A-Z0-9]{8}\.css$/, async (route) => {
      const response = await route.fetch();
      const css = await response.text();
      const shows = css.match(/:root\[data-season(?:-window)?\][^{}]*\.(?:season|effects|motion)-toggle[^{}]*\{display:inline-block\}/g) ?? [];
      expect(shows.length, "the stylesheet has the rules that show the buttons").toBeGreaterThanOrEqual(3);
      await route.fulfill({ response, body: shows.reduce((text, rule) => text.replace(rule, ""), css).replace(/@media \(prefers-reduced-motion:reduce\)\{[^{}]*\{display:inline-block\}\}/g, "") });
    });
    await pin(page, IN_THE_WEEKS);
    await open(page, "/");
    expect(await root(page)).toEqual({ season: "yule", window: "yule" });
    await expect(page.locator(".season-toggle:visible, .effects-toggle:visible, .motion-toggle:visible")).toHaveCount(0);
  });
});

test.describe("a festive file", () => {
  test.use({ timezoneId: "UTC" });

  test("is asked for in the weeks while the art is on, and never with the art off or out of the weeks @once", async ({ page }) => {
    const asked = watchFestiveFiles(page);
    await pin(page, IN_THE_WEEKS);
    await open(page, "/");
    await page.waitForLoadState("networkidle");
    expect(asked, "the art is on: its files come").toEqual(expect.arrayContaining(["yule-candle-teal", "yule-candle-gold", "yule-lights-base", "yule-lights-flames"]));

    await control(page, "season-toggle").click(); // off
    asked.length = 0;
    await page.reload();
    await expect(control(page, "season-toggle")).toHaveText("Festive art: off");
    await page.waitForLoadState("networkidle");
    await expect(page.locator(".art-yule-candle-teal")).toBeHidden();
    expect(asked, "the art is off: no file is asked for").toEqual([]);

    await pin(page, OUT_OF_THE_WEEKS);
    await page.reload();
    await page.waitForLoadState("networkidle");
    expect(await root(page)).toEqual({ season: null, window: null });
    expect(asked, "out of the weeks, with the choice still stored: no file is asked for").toEqual([]);

    await page.evaluate(() => window.localStorage.clear());
    await page.reload();
    await page.waitForLoadState("networkidle");
    await expect(page.locator(".art-yule-candle-teal")).toBeHidden();
    expect(asked, "out of the weeks, with nothing stored: no file is asked for").toEqual([]);
  });

  test("is drawn at once from the first frame, in a box of its own size, so the page does not move @once", async ({ page }) => {
    await pin(page, IN_THE_WEEKS);
    await open(page, "/");
    const box = await page.locator(".art-yule-candle-teal").boundingBox();
    expect(box, "it has a box").not.toBeNull();
    expect([box.width, box.height]).toEqual([14, 44]);
  });

  test("moves in the weeks and stands still for a visitor who asked for no motion @once", async ({ page }) => {
    await pin(page, IN_THE_WEEKS);
    await open(page, "/");
    await expect(page.locator(".art-yule-candle-teal")).toBeVisible();
    expect(await page.evaluate(() => document.getAnimations().length), "the strip steps through its frames: the control of the test").toBeGreaterThan(0);
    await page.emulateMedia({ reducedMotion: "reduce" });
    await expect.poll(() => page.evaluate(() => document.getAnimations().length)).toBe(0);
    expect(await page.locator(".art-yule-candle-teal").evaluate((node) => getComputedStyle(node).animationName)).toBe("none");
  });

  test("is not drawn at all out of the weeks: the span has no box @once", async ({ page }) => {
    await pin(page, OUT_OF_THE_WEEKS);
    await open(page, "/");
    expect(await page.locator(".art-yule-candle-teal").evaluate((node) => getComputedStyle(node).display)).toBe("none");
    expect(await page.locator(".art-yule-candle-teal").boundingBox()).toBeNull();
  });
});

test.describe("the mistletoe", () => {
  test.use({ timezoneId: "UTC" });

  // The mouth is one picture with both mouths, slid by its position: a picture that a hover puts in the place of another file is decoded when it is first shown, and a display with HDR has been seen to draw it
  // several times too bright until the pointer left.
  for (const doubled of [1, 2]) {
    test(`opens its mouth by sliding one picture, never by showing another file, with the art at ${doubled}x @once`, async ({ page }) => {
      await pin(page, IN_THE_WEEKS);
      await open(page, "/");
      await page.waitForLoadState("networkidle");
      await page.evaluate((m) => document.documentElement.style.setProperty("--art-m", String(m)), doubled);
      const mistletoe = page.locator(".site-header .art-yule-mistletoe");
      const state = () =>
        mistletoe.evaluate((node) => {
          const css = getComputedStyle(node);
          const box = node.getBoundingClientRect();
          return { image: css.backgroundImage, size: css.backgroundSize.split(" ").map(parseFloat), x: parseFloat(css.backgroundPositionX), y: parseFloat(css.backgroundPositionY), width: box.width, height: box.height };
        });
      const closed = await state();
      expect(closed.image).toMatch(/yule-mistletoe-[A-Z0-9]{8}\.png/);
      expect([closed.width, closed.height], "one frame is the element").toEqual([75 * 2 * doubled, 82 * 2 * doubled]);
      expect(closed.size, "the whole strip is behind it, both mouths").toEqual([150 * 2 * doubled, 82 * 2 * doubled]);
      expect([closed.x, closed.y]).toEqual([0, 0]);
      const asked = watchFestiveFiles(page);
      asked.length = 0;
      await page.locator(".site-header .brand-row").hover();
      await expect.poll(async () => (await state()).x, "the pointer is over the header").toBe(-closed.width);
      let opened = await state();
      expect(opened.image, "the same file").toBe(closed.image);
      expect(opened.size).toEqual(closed.size);
      await page.mouse.move(page.viewportSize().width - 5, page.viewportSize().height - 5);
      await expect.poll(async () => (await state()).x, "and the pointer is gone").toBe(0);
      await page.locator("#theme-toggle").focus();
      await expect.poll(async () => (await state()).x, "the keyboard's focus is in the header").toBe(-closed.width);
      opened = await state();
      expect(opened.image).toBe(closed.image);
      await page.locator("#theme-toggle").blur();
      await expect.poll(async () => (await state()).x).toBe(0);
      expect(asked, "no file is asked for while the mouth opens and shuts").toEqual([]);
    });
  }

  test("is the one picture of the mouth: no other file of it is part of the page's art @once", async ({ page }) => {
    await pin(page, IN_THE_WEEKS);
    const asked = watchFestiveFiles(page);
    await open(page, "/");
    await page.waitForLoadState("networkidle");
    await page.locator(".site-header .brand-row").hover();
    await page.waitForTimeout(300);
    expect(asked.filter((name) => name.startsWith("yule-mistletoe"))).toEqual(["yule-mistletoe"]);
  });
});

test.describe("the string of lights and the corners", () => {
  test.use({ timezoneId: "UTC" });

  // One art pixel of the corner is one art pixel of the string, at every width, also where the art is doubled again (a window of 150 rem and more): the owner saw two scales and two greens.
  for (const width of [900, 1280, 1920, 3072]) {
    test(`are drawn at one scale in a window ${width} px wide, and the string is one tile repeated from the left edge @once`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await pin(page, IN_THE_WEEKS);
      await open(page, "/");
      await page.waitForLoadState("networkidle");
      const measured = await page.evaluate(() => {
        const root = getComputedStyle(document.documentElement);
        const number = (name) => parseFloat(root.getPropertyValue(name));
        const base = document.querySelector(".yule-lights > .art-yule-lights-base");
        const baseCss = getComputedStyle(base);
        const band = document.querySelector(".yule-lights").getBoundingClientRect();
        const corner = document.querySelector(".art-yule-corner:not(.art-mirror)");
        const cornerBox = corner.getBoundingClientRect();
        const mirrored = document.querySelector(".art-yule-corner.art-mirror").getBoundingClientRect();
        return {
          m: number("--art-m") || 1,
          string: { scale: parseFloat(baseCss.backgroundSize) / number("--art-yule-lights-base-w"), repeat: baseCss.backgroundRepeat, position: baseCss.backgroundPositionX, transform: baseCss.transform, left: band.left, right: band.right, top: band.top },
          corner: { scale: cornerBox.width / number("--art-yule-corner-w"), scaleY: cornerBox.height / number("--art-yule-corner-h"), left: cornerBox.left, top: cornerBox.top, display: getComputedStyle(corner).display },
          mirrored: { scale: mirrored.width / number("--art-yule-corner-w"), right: mirrored.right, transform: getComputedStyle(document.querySelector(".art-yule-corner.art-mirror")).transform },
        };
      });
      const expected = (width >= 2400 ? 2 : 1) * 2; // (twice the art's own size from 56 rem, doubled again from 150 rem)
      expect(measured.m).toBe(width >= 2400 ? 2 : 1);
      expect(measured.string.scale, "the string").toBe(expected);
      expect(measured.corner.scale, "the corner, at the string's scale").toBe(expected);
      expect(measured.corner.scaleY, "(and the same in height)").toBe(expected);
      expect(measured.mirrored.scale, "the right corner, mirrored").toBe(expected);
      expect(measured.corner.left, "the corner starts where the string does").toBe(measured.string.left);
      expect(measured.mirrored.right, "and the right one ends where it ends").toBe(measured.string.right);
      expect(measured.corner.top).toBe(measured.string.top);
      expect(measured.string.repeat).toBe("repeat-x");
      expect(measured.string.position, "from the left edge, not centred").toBe("0px");
      expect(measured.string.transform, "nothing of the string is mirrored").toBe("none");
    });
  }
});
