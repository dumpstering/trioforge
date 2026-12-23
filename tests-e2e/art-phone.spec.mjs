// What a phone is sent in pictures: the PNG bytes a 390 x 844 window fetches on the home page, a trio page, an item page, the about, sources and changelog pages and the 404 page stay under 120 KB on
// each page, in the light and in the dark theme (the two themes draw different tiles under the content). The art of the whole build may weigh more (215 KB, `art.BUDGET_BYTES`): what is
// held here is the phone's share, because a picture that is not shown on a phone (display: none on the element that carries it) is never fetched, and a scene that is shown is at 1x.
//
// The festive art (the manifest entries that name a season) is a share of its own. Out of the weeks of the season, and in them with the art turned off, a phone is sent none of it and the 120 KB
// above are all it is sent; in the weeks, with the art on, it may be sent at most 80 KB more. The clock is pinned (Playwright's, with the time zone of the test) so that the tests do not depend on the day they run.

import { expect, test } from "@playwright/test";
import { readFileSync } from "node:fs";

/** The most PNG bytes a phone may fetch on any one page. */
const PHONE_BUDGET_BYTES = 120 * 1024;
/** What a phone may be sent beyond that, in the weeks of a season with the festive art on. */
const SEASON_PHONE_EXTRA_BYTES = 80 * 1024;
const OUT_OF_SEASON = "2026-07-01T12:00:00Z";
const IN_SEASON = "2026-12-20T10:00:00Z";
/** The assets of the manifest that name a season: their files are `name-HASH.png` under /assets/. */
const FESTIVE = Object.entries(JSON.parse(readFileSync(new URL("../pipeline/trioforge/site/static/art/manifest.json", import.meta.url), "utf8")).assets)
  .filter(([, entry]) => typeof entry.season === "string")
  .map(([name]) => name);
const isFestive = (pathname) => FESTIVE.some((name) => new RegExp(`/${name}-[A-Z0-9]{8}\\.png$`).test(pathname));
const PHONE = { width: 390, height: 844 };
const PAGES = {
  home: "/",
  trio: "/trio/pal-mnk-ber/",
  item: "the first item the kit of the trio page links to",
  about: "/about/",
  sources: "/sources/",
  changelog: "/changelog/",
  notfound: "/this-address-has-no-page/",
};

/** Open a page and return the PNGs it fetched, each as { path, bytes }, once the network is quiet (a picture is fetched when its element is drawn, so the page is scrolled to its end first). */
async function fetchedPictures(page, path, { when = OUT_OF_SEASON, artOff = false } = {}) {
  await page.clock.setFixedTime(new Date(when));
  if (artOff) await page.addInitScript(() => window.localStorage.setItem("trioforge-season", "off"));
  const pictures = new Map();
  page.on("response", async (response) => {
    const url = new URL(response.url());
    if (!url.pathname.endsWith(".png")) return;
    try {
      pictures.set(url.pathname, (await response.body()).length);
    } catch {
      // (a response that was cancelled with the page has no body to count)
    }
  });
  await page.goto(path, { waitUntil: "load" });
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  await page.waitForLoadState("networkidle");
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForLoadState("networkidle");
  return [...pictures].map(([pathname, bytes]) => ({ path: pathname, bytes }));
}

for (const scheme of ["light", "dark"]) {
  test.describe(`a phone, ${scheme} theme`, () => {
    test.use({ viewport: PHONE, colorScheme: scheme, timezoneId: "UTC" });

    for (const [name, path] of Object.entries(PAGES)) {
      test(`@once the pictures the ${name} page sends a phone are under 120 KB (${scheme})`, async ({ page, request }) => {
        const address = name === "item" ? (await (await request.get(PAGES.trio)).text()).match(/href="(\/item\/[^"]+)"/)?.[1] : path;
        expect(address, `${name}: an address to open`).toBeTruthy();
        const pictures = await fetchedPictures(page, address);
        const total = pictures.reduce((sum, picture) => sum + picture.bytes, 0);
        expect(pictures.length, `${name} fetched no picture at all: the measure would hold for nothing`).toBeGreaterThan(0);
        expect(total, `${name}: ${pictures.map((p) => `${p.path.split("/").pop()} ${p.bytes}`).join(", ")}`).toBeLessThanOrEqual(PHONE_BUDGET_BYTES);
        // no character is fetched on a phone: the race picture of the trio page would push the first kit row below the first screen, and the two of the footer are not shown
        expect(pictures.filter((p) => /\/race-/.test(p.path)), `${name}: a race picture was fetched`).toEqual([]);
        // the scenes that are not shown on a phone are never fetched (the archway of the home page is shown: it is that page's one picture, at its own size under the words)
        expect(pictures.filter((p) => /\/(hyenamen|city-gate|campfire)-/.test(p.path)), `${name}: a hidden scene was fetched`).toEqual([]);
        if (name === "home") expect(pictures.filter((p) => /\/(plains|dragon)-/.test(p.path)), "home: a picture the page no longer has was fetched").toEqual([]);
        expect(pictures.filter((p) => isFestive(p.path)), `${name}: a festive picture was fetched out of the weeks of the season`).toEqual([]);
      });

      test(`@once in the weeks of the season with the art on, the ${name} page sends a phone at most 80 KB more than that (${scheme})`, async ({ page, request }) => {
        const address = name === "item" ? (await (await request.get(PAGES.trio)).text()).match(/href="(\/item\/[^"]+)"/)?.[1] : path;
        expect(address, `${name}: an address to open`).toBeTruthy();
        const pictures = await fetchedPictures(page, address, { when: IN_SEASON });
        const total = pictures.reduce((sum, picture) => sum + picture.bytes, 0);
        const festive = pictures.filter((p) => isFestive(p.path)).reduce((sum, picture) => sum + picture.bytes, 0);
        expect(pictures.length, `${name} fetched no picture at all: the measure would hold for nothing`).toBeGreaterThan(0);
        expect(festive, `${name}: the festive pictures, ${pictures.filter((p) => isFestive(p.path)).map((p) => `${p.path.split("/").pop()} ${p.bytes}`).join(", ")}`).toBeLessThanOrEqual(SEASON_PHONE_EXTRA_BYTES);
        expect(total, `${name}: ${pictures.map((p) => `${p.path.split("/").pop()} ${p.bytes}`).join(", ")}`).toBeLessThanOrEqual(PHONE_BUDGET_BYTES + SEASON_PHONE_EXTRA_BYTES);
        expect(pictures.filter((p) => /\/race-/.test(p.path)), `${name}: a race picture was fetched`).toEqual([]);
      });

      test(`@once in the weeks of the season with the art turned off, the ${name} page sends a phone no festive picture and the 120 KB of any other time (${scheme})`, async ({ page, request }) => {
        const address = name === "item" ? (await (await request.get(PAGES.trio)).text()).match(/href="(\/item\/[^"]+)"/)?.[1] : path;
        expect(address, `${name}: an address to open`).toBeTruthy();
        const pictures = await fetchedPictures(page, address, { when: IN_SEASON, artOff: true });
        const total = pictures.reduce((sum, picture) => sum + picture.bytes, 0);
        expect(pictures.length, `${name} fetched no picture at all: the measure would hold for nothing`).toBeGreaterThan(0);
        expect(pictures.filter((p) => isFestive(p.path)), `${name}: a festive picture was fetched with the art off`).toEqual([]);
        expect(total, `${name}: ${pictures.map((p) => `${p.path.split("/").pop()} ${p.bytes}`).join(", ")}`).toBeLessThanOrEqual(PHONE_BUDGET_BYTES);
      });
    }
  });
}
