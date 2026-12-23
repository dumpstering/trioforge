// The festival at its fullest on a wide window, in the weeks (the clock is inside them: tests-e2e/support.mjs): what the fuller mock-up has and a first live version lacked, and the points of review of the places of the figures.
//
//  * the gift bringer stands beside the opening words of the home page, over nothing and clear of the ogres (a phone and the other pages have none);
//  * a small swag of lights hangs on each section bar, inside it: no height of its own, no word or control under it (a still picture: nothing of it moves);
//  * the picture of the home page has the lit frame with its candles on a wide window and the plain vine frame on a phone, where the candles would be height (on a phone the sleigh is whole, as wide as the column allows: tests-e2e/season-phone.spec.mjs);
//  * the footer has its figures beside the badges and the pair centred under them;
//  * the ogres are at twice their size from 110 rem (whole scales only; on the home page they stay at their own size) and still cover nothing;
//  * the ogres push the first block of a page down by about 40 px at most, in every window from 75 rem to 90 rem and on, and the heading keeps its full width;
//  * the busts of a phone's header clear the links of the menu at 337 to 400 px (a scrollbar takes 15 px of the window);

import { covered, expect, GEOMETRY, open, PLAIN_LOOK, SEASON_LOOK, test, TRIO } from "./support.mjs";

test.use({ look: SEASON_LOOK, timezoneId: "UTC" });

const addresses = async (page) => {
  await open(page, TRIO);
  const item = await page.locator('a[href^="/item/"]').first().getAttribute("href");
  return { home: "/", trio: TRIO, item, about: "/about/" };
};
const box = (page, selector) =>
  page.evaluate((selector) => {
    const node = document.querySelector(selector);
    if (!node) return null;
    const rect = node.getBoundingClientRect();
    return { left: rect.left, top: rect.top + scrollY, right: rect.right, bottom: rect.bottom + scrollY, width: rect.width, height: rect.height };
  }, selector);
const overlaps = (a, b) => a && b && Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;

test.describe("the gift bringer", () => {
  for (const [width, scale] of [[1280, 1], [1440, 1], [1920, 2], [3072, 2]]) {
    test(`stands beside the opening words of the home page at ${width} px, over nothing and clear of the ogres @once`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await open(page, "/");
      await page.waitForLoadState("networkidle");
      const g = await page.evaluate(GEOMETRY);
      expect(g.santa.length, "one gift bringer is shown").toBe(1);
      const santa = g.santa[0];
      expect([santa.width, santa.height], "at his own size, a whole scale").toEqual([73 * scale, 113 * scale]);
      const lead = await box(page, ".lead");
      expect(santa.top, "beside the opening words").toBeLessThan(lead.bottom);
      expect(santa.bottom).toBeGreaterThan(lead.top);
      expect(covered(santa, g), "over no word and no control").toEqual([]);
      for (const other of [...g.ogreA, ...g.ogreB, ...g.pair]) expect(overlaps(santa, other), "clear of the ogres").toBe(false);
      expect(overlaps(santa, await box(page, ".yule-banner")), "clear of the banner").toBe(false);
      expect(overlaps(santa, await box(page, ".shot-yule-hero")), "clear of the picture").toBe(false);
      const main = g.main;
      expect(santa.right, "inside the page's column").toBeLessThanOrEqual(main.right);
      expect(g.reach, "no sideways scroll").toBeLessThanOrEqual(0);
    });
  }

  test("is on the home page only, and a phone has none @once", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await open(page, "/");
    expect((await page.evaluate(GEOMETRY)).santa.length, "a phone").toBe(0);
    await page.setViewportSize({ width: 1440, height: 900 });
    for (const [name, path] of Object.entries(await addresses(page))) {
      await open(page, path);
      expect((await page.evaluate(GEOMETRY)).santa.length, `${name}: ${name === "home" ? "" : "none"}`).toBe(name === "home" ? 1 : 0);
    }
  });
});

test.describe("the small swag", () => {
  for (const width of [1280, 1440, 1920]) {
    test(`hangs on each section bar at ${width} px, inside it, over no word and no control, and adds no height @once`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      for (const [name, path] of Object.entries(await addresses(page))) {
        await open(page, path);
        await page.waitForLoadState("networkidle");
        const bars = await page.evaluate(() => {
          const texts = [];
          const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
          for (let node = walker.nextNode(); node; node = walker.nextNode()) {
            const parent = node.parentElement;
            if (!node.nodeValue.trim() || !parent || parent.closest("script, style, [hidden], .sr-only, svg, details:not([open]) > :not(summary)") || getComputedStyle(parent).visibility === "hidden") continue;
            const range = document.createRange();
            range.selectNodeContents(node);
            for (const rect of range.getClientRects()) if (rect.width > 1) texts.push({ left: rect.left, top: rect.top + scrollY, right: rect.right, bottom: rect.bottom + scrollY });
          }
          // (what a closed expander holds is not on the page, whatever box it keeps: a control inside one is no control of it)
          const shut = (n) => !!(n.tagName === "SUMMARY" ? n.parentElement.parentElement : n.parentElement)?.closest("details:not([open])");
          const controls = [...document.querySelectorAll("a, button, summary, input, select")].filter((n) => n.getBoundingClientRect().width > 0 && getComputedStyle(n).visibility !== "hidden" && !shut(n)).map((n) => {
            const r = n.getBoundingClientRect();
            return { left: r.left, top: r.top + scrollY, right: r.right, bottom: r.bottom + scrollY };
          });
          return [...document.querySelectorAll("main h2:not(.sr-only)")].filter((h) => h.getBoundingClientRect().width > 0).map((h) => {
            const css = getComputedStyle(h, "::after");
            const r = h.getBoundingClientRect();
            const left = r.left + parseFloat(css.left);
            const top = r.top + scrollY + parseFloat(css.top) + parseFloat(css.marginTop);
            const swag = { left, top, right: left + parseFloat(css.width), bottom: top + parseFloat(css.height) };
            const under = [...texts, ...controls].filter((o) => Math.min(o.right, swag.right) - Math.max(o.left, swag.left) > 1 && Math.min(o.bottom, swag.bottom) - Math.max(o.top, swag.top) > 1).length;
            return { text: h.textContent.trim().slice(0, 30), content: css.content, position: css.position, size: [parseFloat(css.width), parseFloat(css.height)], swag, bar: { left: r.left, top: r.top + scrollY, right: r.right, bottom: r.bottom + scrollY }, under, animated: h.getAnimations({ subtree: true }).length };
          });
        });
        expect(bars.length, `${name}: the page has section bars`).toBeGreaterThan(0);
        for (const bar of bars) {
          const where = `${name} "${bar.text}"`;
          expect(bar.content, `${where}: has the swag`).toBe('""');
          expect(bar.size, `${where}: at its own size`).toEqual([160, 28]);
          expect(bar.swag.left, where).toBeGreaterThanOrEqual(bar.bar.left);
          expect(bar.swag.right, where).toBeLessThanOrEqual(bar.bar.right);
          expect(bar.swag.top, where).toBeGreaterThanOrEqual(bar.bar.top);
          expect(bar.swag.bottom, `${where}: inside the bar`).toBeLessThanOrEqual(bar.bar.bottom);
          expect(bar.under, `${where}: over no word and no control`).toBe(0);
          expect(bar.animated, `${where}: nothing of it moves`).toBe(0);
        }
        const heights = async () => page.evaluate(() => [document.documentElement.scrollHeight, ...[...document.querySelectorAll("main h2:not(.sr-only)")].map((h) => Math.round(h.getBoundingClientRect().height * 10) / 10)]);
        const withSwag = await heights();
        await page.evaluate(() => document.body.classList.remove("has-yule-swag-small"));
        expect(await heights(), `${name}: the page is as tall without it`).toEqual(withSwag);
      }
    });
  }

  // The swag may show only where it cannot meet the words of a heading, at any width it shows at: it is for a window of 80 rem and more, on the pages whose headings are all short and written by hand (not the Changelog's, which are
  // dated and as long as the release they name, nor the Rules', which are the titles of groups of rules), and a test reads the box of the words of every heading (a range over its text, not the bar) against the swag's.
  test("never meets the words of a heading, on any page, at 900 to 1920 px: it is for 80 rem and more and not on the Changelog and Rules pages @once", async ({ page }) => {
    const pages = { ...(await addresses(page)), changelog: "/changelog/", rules: "/rules/", sources: "/sources/" };
    for (const width of [900, 1024, 1180, 1280, 1440, 1920]) {
      await page.setViewportSize({ width, height: 900 });
      for (const [name, path] of Object.entries(pages)) {
        await open(page, path);
        await page.waitForLoadState("networkidle");
        const bars = await page.evaluate(() =>
          [...document.querySelectorAll("main h2:not(.sr-only)")].filter((h) => h.getBoundingClientRect().width > 0).map((h) => {
            const css = getComputedStyle(h, "::after");
            const r = h.getBoundingClientRect();
            const words = document.createRange();
            words.selectNodeContents(h);
            const lines = [...words.getClientRects()].filter((x) => x.width > 0.5).map((x) => ({ left: x.left, right: x.right, top: x.top, bottom: x.bottom }));
            const shown = css.content === '""';
            const left = r.left + parseFloat(css.left);
            const top = r.top + parseFloat(css.top) + parseFloat(css.marginTop);
            return { text: h.textContent.trim().slice(0, 60), shown, lines, swag: shown ? { left, right: left + parseFloat(css.width), top, bottom: top + parseFloat(css.height) } : null };
          }),
        );
        expect(bars.length, `${name} at ${width}: has section bars`).toBeGreaterThan(0);
        for (const bar of bars) {
          const where = `${name} at ${width} px, "${bar.text}"`;
          if (!bar.shown) continue;
          expect(width, `${where}: the swag is for 80 rem and more`).toBeGreaterThanOrEqual(1280);
          expect(["changelog", "rules"], `${where}: and not on this page`).not.toContain(name);
          for (const line of bar.lines) {
            const meets = Math.min(line.right, bar.swag.right) - Math.max(line.left, bar.swag.left) > 0 && Math.min(line.bottom, bar.swag.bottom) - Math.max(line.top, bar.swag.top) > 0;
            expect(meets, `${where}: the swag meets the words`).toBe(false);
            expect(line.right + 16, `${where}: the words end at least 16 px before the swag`).toBeLessThanOrEqual(bar.swag.left);
          }
        }
        if (width >= 1280 && !["changelog", "rules"].includes(name)) expect(bars.filter((b) => b.shown).length, `${name} at ${width}: its bars have the swag`).toBe(bars.length);
        if (width < 1280 || ["changelog", "rules"].includes(name)) expect(bars.filter((b) => b.shown).length, `${name} at ${width}: none`).toBe(0);
      }
    }
  });

  test("is not on a phone @once", async ({ page }) => {
    await page.setViewportSize({ width: 360, height: 740 });
    await open(page, "/");
    expect(await page.evaluate(() => [...document.querySelectorAll("main h2:not(.sr-only)")].map((h) => getComputedStyle(h, "::after").content))).not.toContain('""');
  });
});

test.describe("the frame of the home page's picture", () => {
  test("has its candles on a wide window and is the plain vine frame on a phone, round the whole sleigh picture @once", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await open(page, "/");
    expect(await page.locator(".shot-yule-hero").evaluate((node) => getComputedStyle(node).borderImageSource)).toMatch(/yule-hero-border-[A-Z0-9]{8}\.png/);
    await page.setViewportSize({ width: 360, height: 740 });
    await open(page, "/");
    expect(await page.locator(".shot-yule-hero").evaluate((node) => getComputedStyle(node).borderImageSource)).toMatch(/yule-border-[A-Z0-9]{8}\.png/);
    // (the frame of the sleigh on a 360 px phone: the picture 308 x 154 px, which is the column's room less the rope's 10 px a side, and the rope's 20 px: 174 px high; it was the small picture's box, 78 px high, with the picture cut to it)
    expect((await box(page, ".shot-yule-hero")).height, "the box of the whole sleigh picture of a phone, with its frame").toBe(174);
  });
});

test.describe("the footer", () => {
  test("has its figures beside the badges and the pair centred under them at 1440 px, and none of them on a phone @once", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await open(page, "/");
    await page.locator(".site-footer").scrollIntoViewIfNeeded();
    const names = await page.evaluate(() => [...document.querySelectorAll(".art-foot")].filter((n) => n.getBoundingClientRect().width > 0).map((n) => [...n.classList].find((c) => /^art-(race|yule)-/.test(c))).sort());
    expect(names, "the footer's five figures").toEqual(["art-race-dwarf", "art-race-froglok", "art-yule-gift", "art-yule-wolf", "art-yule-wreath"]);
    const g = await page.evaluate(GEOMETRY);
    const badges = await box(page, ".badges");
    for (const figure of g.foot) expect(overlaps(figure, badges), "beside the badges, not over them").toBe(false);
    expect(Math.abs((g.pair[0].left + g.pair[0].right) / 2 - (g.footer.left + g.footer.right) / 2), "the pair is centred").toBeLessThanOrEqual(2);
    await page.setViewportSize({ width: 360, height: 740 });
    await open(page, "/");
    expect((await page.evaluate(GEOMETRY)).foot.length, "a phone").toBe(0);
  });
});

test.describe("the ogres", () => {
  for (const [width, scale] of [[1700, 1], [1760, 2], [1920, 2], [3072, 2]]) {
    test(`are ${scale === 1 ? "at their own size" : "at twice their size"} at ${width} px and cover nothing @once`, async ({ page }) => {
      await page.setViewportSize({ width, height: 1000 });
      for (const [name, path] of Object.entries(await addresses(page))) {
        await open(page, path);
        const g = await page.evaluate(GEOMETRY);
        const [a, b] = [g.ogreA[0], g.ogreB[0]];
        // (on the home page they stay at their own size: they give way to the whole sleigh picture and to the title banner)
        const own = name === "home" ? 1 : scale;
        expect([a.width, a.height, b.width, b.height], `${name}: a whole scale`).toEqual([128 * own, 128 * own, 160 * own, 160 * own]);
        expect(Math.abs(a.bottom - b.bottom), `${name}: feet on one line`).toBeLessThanOrEqual(1);
        expect(covered(a, g), `${name}: words or controls under the first`).toEqual([]);
        expect(covered(b, g), `${name}: words or controls under the second`).toEqual([]);
        expect(g.reach, `${name}: no sideways scroll`).toBeLessThanOrEqual(0);
      }
    });
  }
});

test.describe("the first block of a page", () => {
  for (const width of [1200, 1280, 1440, 1920]) {
    test(`is pushed down by the ogres by ${width >= 1760 ? "170" : "40"} px at most at ${width} px (40 px below 110 rem, 170 px from it), and the heading keeps its width @once`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      const anchors = { home: "#picker", trio: ".controls", item: "main > section", about: "main > h2" };
      for (const [name, path] of Object.entries(await addresses(page))) {
        await open(page, path);
        const top = () => page.evaluate((selector) => Math.round(document.querySelector(selector).getBoundingClientRect().top + window.scrollY), anchors[name]);
        const heading = await box(page, "main h1");
        const lines = await page.evaluate(() => {
          const range = document.createRange();
          range.selectNodeContents(document.querySelector("main h1"));
          return new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size;
        });
        const withOgres = await top();
        await page.evaluate(() => document.querySelectorAll("main .art-yule-ogre-a, main .art-yule-ogre-b, main .art-yule-ogre-a-bust, main .art-yule-ogre-b-bust").forEach((node) => node.style.setProperty("display", "none", "important")));
        const without = await top();
        const linesWithout = await page.evaluate(() => {
          const range = document.createRange();
          range.selectNodeContents(document.querySelector("main h1"));
          return new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size;
        });
        test.info().annotations.push({ type: "pushed down", description: `${name}: ${withOgres - without} px` });
        expect(withOgres - without, `${name} is ${withOgres - without} px lower with the ogres`).toBeLessThanOrEqual(width >= 1760 ? 170 : 40);
        expect(lines, `${name}: the heading has as many lines as without the ogres`).toBe(linesWithout);
        expect(heading.width, `${name}: the heading's box is the column's`).toBeGreaterThan(700);
      }
    });
  }
});

test.describe("the busts of a phone's header", () => {
  for (const width of [352, 360, 375, 390, 400]) {
    for (const bar of [0, 15]) {
      test(`are not drawn, and so cover no link of the menu, at ${width} px${bar ? ", with a scrollbar of 15 px" : ""} @once`, async ({ page }) => {
        await page.setViewportSize({ width, height: 740 });
        for (const path of ["/about/", TRIO]) {
          await open(page, path);
          // (a scrollbar takes its room from the page and not from the window the stylesheet's queries see: the page is made as narrow by a margin of the root)
          if (bar) await page.evaluate((bar) => document.documentElement.style.setProperty("margin-right", `${bar}px`), bar);
          const g = await page.evaluate(GEOMETRY);
          // (the menu of four links and the theme button, at the right end of the line, fill the second line of a phone's header: no place of it is free, so the header draws no bust, and none can lie over a link or the button)
          expect(g.headerBusts, `${path}: no bust in the header of a phone`).toEqual([]);
          for (const bust of g.headerBusts) expect(covered(bust, g), `${path}: words or controls under a bust`).toEqual([]);
        }
      });
    }
  }
});

// The home page's head: the heading, the title banner, the sleigh picture and the opening paragraph are on one axis, the middle of the page's column, and the lines of the heading and of the paragraph are centred on it (the paragraph at about the
// picture's width, not wider; the gift bringer stands at the right of the paragraph, out of the flow, so that he does not push it off the axis). Out of the weeks the page is as it was.
const CENTRES = () => {
  const mid = (r) => (r.left + r.right) / 2;
  const lines = (selector) => {
    // (the boxes of the text itself, line by line: not of an element in it, such as the gift bringer's span)
    const found = [];
    const walker = document.createTreeWalker(document.querySelector(selector), NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if (!node.nodeValue.trim()) continue;
      const range = document.createRange();
      range.selectNodeContents(node);
      found.push(...[...range.getClientRects()].filter((r) => r.width > 0.5).map(mid));
    }
    return found;
  };
  const box = (selector) => {
    const node = document.querySelector(selector);
    if (!node || getComputedStyle(node).display === "none") return null;
    const r = node.getBoundingClientRect();
    return { centre: mid(r), width: r.width };
  };
  return { axis: mid(document.querySelector("main").getBoundingClientRect()), h1: lines("main h1"), banner: box(".yule-banner"), hero: box(".shot-yule-hero"), lead: box(".lead"), leadLines: lines(".lead"), reach: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - document.documentElement.clientWidth };
};

test.describe("the head of the home page, in the weeks", () => {
  for (const width of [360, 390, 500, 700, 1200, 1280, 1440, 1920, 3072]) {
    test(`has its heading, banner, picture and paragraph on one axis at ${width} px @once`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await open(page, "/");
      await page.waitForLoadState("networkidle");
      const c = await page.evaluate(CENTRES);
      const near = (value, what) => expect(Math.abs(value - c.axis), `${what}: ${value} against the axis ${c.axis}`).toBeLessThanOrEqual(2);
      c.h1.forEach((value, n) => near(value, `line ${n + 1} of the heading`));
      near(c.banner.centre, "the banner");
      near(c.hero.centre, "the picture");
      near(c.lead.centre, "the paragraph's block");
      c.leadLines.forEach((value, n) => near(value, `line ${n + 1} of the paragraph`));
      if (width > 600) expect(c.lead.width, "the paragraph is not wider than the picture").toBeLessThanOrEqual(c.hero.width + 2);
      expect(c.reach, "no sideways scroll").toBeLessThanOrEqual(0);
    });
  }

  test("keeps the paragraph on the axis with the gift bringer beside it, out of the flow, over nothing @once", async ({ page }) => {
    for (const width of [1200, 1280, 1440, 1600, 1760, 1920, 3072]) {
      await page.setViewportSize({ width, height: 900 });
      await open(page, "/");
      const g = await page.evaluate(GEOMETRY);
      const lead = await box(page, ".lead");
      expect(await page.locator(".art-yule-santa").evaluate((node) => getComputedStyle(node).position), `${width}: not a float that the lines go round`).toBe("absolute");
      expect(g.santa[0].left, `${width}: at the right of the paragraph's block`).toBeGreaterThanOrEqual(lead.right);
      expect(covered(g.santa[0], g), `${width}: over no word and no control`).toEqual([]);
      // (he hangs from the paragraph's top; from 110 rem he is twice his size and taller than its three lines, and stands on its last line, at the right of the picture, so that the class picker under it is clear of him)
      if (width < 1760) expect(g.santa[0].top, `${width}: beside the paragraph's block`).toBeGreaterThanOrEqual(lead.top - 1);
      else expect([g.santa[0].bottom <= lead.bottom + 1, g.santa[0].bottom > lead.top], `${width}: on the paragraph's last line, beside it`).toEqual([true, true]);
    }
  });
});

// The sleigh picture is whole at every width from 75 rem up (never cut, at a whole scale of its natural 384 x 192), and the title banner is no smaller than it was before the head was centred (the widths of the stylesheet of the
// live site on 2026-12-15: they are the floor); the ogres of the home page give way to them (they stand at their own size, and not at twice it, where the room between them is not there for a picture and a banner of this size);
// and the order of the head is the same at every width: the heading, the banner, the sleigh picture, the words.
test.describe("the sleigh picture and the title banner of the home page, in the weeks", () => {
  for (const width of [1200, 1280, 1440, 1600, 1760, 1920, 2400, 2560, 3072]) {
    test(`shows the whole sleigh picture, at a whole scale, at ${width} px @once`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await open(page, "/");
      await page.waitForLoadState("networkidle");
      const c = await page.evaluate(() => {
        const art = document.querySelector(".shot-yule-hero .art-yule-hero");
        const frame = document.querySelector(".shot-yule-hero");
        const [w, h] = getComputedStyle(art).backgroundSize.split(" ").map(parseFloat);
        const a = art.getBoundingClientRect();
        const f = frame.getBoundingClientRect();
        const fs = getComputedStyle(frame);
        const inner = { left: f.left + parseFloat(fs.borderLeftWidth) + parseFloat(fs.paddingLeft), right: f.right - parseFloat(fs.borderRightWidth) - parseFloat(fs.paddingRight) };
        const hidden = [];
        for (let node = art; node && node !== document.documentElement; node = node.parentElement) {
          const style = getComputedStyle(node);
          if (node !== art && (style.overflowX !== "visible" || style.overflowY !== "visible")) hidden.push(node.tagName + "." + node.className);
        }
        return { natural: [w, h], box: [a.width, a.height], inside: [a.left >= inner.left - 0.5, a.right <= inner.right + 0.5], clip: [art.scrollWidth - art.clientWidth, art.scrollHeight - art.clientHeight], hidden };
      });
      expect(c.natural[0] / 384, "a whole scale of the 384 px picture").toBeGreaterThanOrEqual(1);
      expect(Number.isInteger(Math.round(c.natural[0] / 384 * 1000) / 1000), "whole").toBe(true);
      expect(Math.abs(c.box[0] - c.natural[0]), `drawn at its natural width ${c.natural[0]} (${c.box[0]})`).toBeLessThanOrEqual(0.5);
      expect(Math.abs(c.box[1] - c.natural[1]), `and at its natural height ${c.natural[1]} (${c.box[1]})`).toBeLessThanOrEqual(0.5);
      expect(c.inside, "inside the frame's own room, on both sides").toEqual([true, true]);
      expect(c.clip.map((n) => Math.max(0, n)), "nothing of it is hidden by its own overflow").toEqual([0, 0]);
      expect(c.hidden, "and no box round it hides a part of it").toEqual([]);
    });
  }

  for (const [width, live] of [[1280, 360], [1440, 592], [1920, 685.7], [3072, 720]]) {
    test(`has a title banner no smaller than the live one (${live} px) at ${width} px @once`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await open(page, "/");
      await page.waitForLoadState("networkidle");
      expect((await box(page, ".yule-banner")).width, `the banner at ${width} px`).toBeGreaterThanOrEqual(live - 0.1);
    });
  }

  for (const width of [360, 390, 500, 700, 1280, 1920]) {
    test(`has the heading, the banner, the sleigh picture and the words in that order at ${width} px, with the picker lower on a phone by the sleigh's height only @once`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await open(page, "/");
      await page.waitForLoadState("networkidle");
      const [banner, hero, lead] = [await box(page, ".yule-banner"), await box(page, ".shot-yule-hero"), await box(page, ".lead")];
      const heading = await page.evaluate(() => { const r = document.createRange(); r.selectNodeContents(document.querySelector("main h1")); return Math.max(...[...r.getClientRects()].map((x) => x.bottom)); });
      expect(banner.top, "the banner is under the heading").toBeGreaterThanOrEqual(heading - 1);
      expect(hero.top, "the sleigh picture is under the banner").toBeGreaterThanOrEqual(banner.bottom - 1);
      expect(lead.top, "the words are under the sleigh picture").toBeGreaterThanOrEqual(hero.bottom - 1);
      // (the picker's start on a 390 px phone: 743.5 px with the small picture, which was held to 818; 854.5 px with the whole sleigh picture, which is 111 px taller (189 px with its frame, against 78))
      if (width === 390) expect((await box(page, "#picker")).top, `the picker starts where it did, lower by the sleigh's extra height over the small picture's 78 px (${hero.height - 78} px)`).toBeLessThanOrEqual(818 + (hero.height - 78));
    });
  }
});

test.describe("the head of the home page, out of the weeks", () => {
  test.use({ look: PLAIN_LOOK });

  test("is as it was: left-aligned, the picture beside the words, no gift bringer @once", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await open(page, "/");
    expect(await page.evaluate(() => [getComputedStyle(document.querySelector("main h1")).textAlign, getComputedStyle(document.querySelector(".lead")).textAlign, !!document.querySelector(".yule-banner") && getComputedStyle(document.querySelector(".yule-banner")).display])).toEqual(["start", "start", "none"]);
    const lead = await box(page, ".lead");
    const picture = await box(page, ".shot-hero-trio");
    expect(picture.left, "the plain picture is beside the words, on their right").toBeGreaterThanOrEqual(lead.right - 1);
  });
});
