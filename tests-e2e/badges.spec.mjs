// The badges of the footer are plates drawn in art pixels (88 x 31 at twice their size, and doubled again on a very wide window), and their labels are text: a browser whose text is larger than the site assumes (a larger
// default size) must not push a label out of its plate. A label stays inside the box that its plate's frame leaves (inside the border, which is the picture), at 100 %, 125 % and 150 % of the browser's text size, in both colour
// themes and both window widths (the four views of playwright.config.mjs), and at both sizes of the art; it is wrapped only at the spaces between its words, never inside a word (a word that does not fit would be a defect to
// find, not a thing to cut), and it is centred. It is tested in the festive weeks too: the footer has the animals beside the badges there, which take room from the plates.

import { expect, open, PLAIN_LOOK, SEASON_LOOK, test } from "./support.mjs";

/** What each badge says, as the browser lays it out: the box of all its text, the box inside its frame, whether a word of it was broken over two lines, and whether anything runs past the plate. */
function labelsAndPlates() {
  return [...document.querySelectorAll(".site-footer .badges .badge")].map((badge) => {
    // (the boxes of the words themselves: the range over a node has the space that ends a line in its box, which hangs and is no text, and the range over an element's contents has the element's own box among its rectangles)
    const rects = [];
    const broken = [];
    const walker = document.createTreeWalker(badge, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      for (const word of node.nodeValue.matchAll(/\S+/g)) {
        const range = document.createRange();
        range.setStart(node, word.index);
        range.setEnd(node, word.index + word[0].length);
        const boxes = [...range.getClientRects()];
        rects.push(...boxes);
        if (new Set(boxes.map((rect) => Math.round(rect.top))).size > 1) broken.push(word[0]);
      }
    }
    const label = { left: Math.min(...rects.map((r) => r.left)), right: Math.max(...rects.map((r) => r.right)), top: Math.min(...rects.map((r) => r.top)), bottom: Math.max(...rects.map((r) => r.bottom)) };
    const lines = new Set(rects.map((rect) => Math.round(rect.top))).size;
    const box = badge.getBoundingClientRect();
    const css = getComputedStyle(badge);
    const inner = {
      left: box.left + parseFloat(css.borderLeftWidth),
      right: box.right - parseFloat(css.borderRightWidth),
      top: box.top + parseFloat(css.borderTopWidth),
      bottom: box.bottom - parseFloat(css.borderBottomWidth),
    };
    return {
      text: badge.textContent.trim(),
      lines,
      broken,
      label,
      inner,
      centred: Math.abs((label.left + label.right) / 2 - (inner.left + inner.right) / 2),
      align: css.textAlign,
      cut: { x: badge.scrollWidth - badge.clientWidth, y: badge.scrollHeight - badge.clientHeight },
      plate: { width: box.width, height: box.height },
    };
  });
}

for (const [look, day] of [["out of the weeks", PLAIN_LOOK], ["in the weeks", SEASON_LOOK]]) {
  test.describe(look, () => {
    test.use({ look: day, timezoneId: "UTC" });

    test("every badge's label stays inside its plate, wrapped only at spaces and centred, at 100 %, 125 % and 150 % of the browser's text and either size of the art", async ({ page }) => {
      await open(page, "/");
      const wide = page.viewportSize().width >= 1000;
      for (const art of wide ? [1, 2] : [1]) {
        // (the art is doubled again only on a window of 150 rem and more, 3600 px at the default size of text, which no phone is: the test looks at it on a window as wide as the owner's, 3072 px)
        if (art === 2) await page.setViewportSize({ width: 3072, height: 1728 });
        for (const percent of [100, 125, 150]) {
          await page.evaluate(([percent, art]) => {
            document.documentElement.style.setProperty("font-size", `${(16 * percent) / 100}px`);
            document.documentElement.style.setProperty("--art-m", String(art));
          }, [percent, art]);
          const badges = await page.evaluate(labelsAndPlates);
          expect(badges, `four badges (text ${percent} %, art ${art}x)`).toHaveLength(4);
          for (const one of badges) {
            const where = `"${one.text}" with the browser's text at ${percent} % and the art at ${art}x`;
            expect(one.label.left, `${where}: not out of the plate at the left`).toBeGreaterThanOrEqual(one.inner.left - 0.5);
            expect(one.label.right, `${where}: not out of the plate at the right`).toBeLessThanOrEqual(one.inner.right + 0.5);
            expect(one.label.top, `${where}: not out of it above`).toBeGreaterThanOrEqual(one.inner.top - 0.5);
            expect(one.label.bottom, `${where}: not out of it below`).toBeLessThanOrEqual(one.inner.bottom + 0.5);
            expect(one.broken, `${where}: no word is broken over two lines`).toEqual([]);
            expect(one.centred, `${where}: centred`).toBeLessThanOrEqual(2);
            expect(one.align).toBe("center");
            expect(one.lines, `${where}: one line or two`).toBeLessThanOrEqual(2);
            expect(one.cut.x, `${where}: nothing runs on past the plate sideways`).toBeLessThanOrEqual(1);
            expect(one.cut.y, `${where}: nor below it`).toBeLessThanOrEqual(1);
          }
        }
      }
    });

    test("at the default size the labels are as they were (the words at 9.6 px, one line where there is room), and the plates keep their size at larger text", async ({ page }) => {
      await open(page, "/");
      const sizes = [];
      for (const percent of [100, 125, 150]) {
        await page.evaluate((percent) => document.documentElement.style.setProperty("font-size", `${(16 * percent) / 100}px`), percent);
        sizes.push(await page.evaluate(() => [...document.querySelectorAll(".site-footer .badges .badge")].map((badge) => Math.round(badge.getBoundingClientRect().height))));
      }
      expect(sizes[1], "no plate grows taller for a text 25 % larger").toEqual(sizes[0]);
      expect(sizes[2], "nor for one 50 % larger").toEqual(sizes[0]);
      await page.evaluate(() => document.documentElement.style.removeProperty("font-size"));
      const badges = await page.evaluate(labelsAndPlates);
      const wide = page.viewportSize().width >= 1000;
      for (const one of badges) {
        // (out of the weeks the plates are as wide as their picture and every label is one line; in the weeks the animals of the footer take room from the plates, down to 60 art pixels, and a long label breaks at a space)
        if (wide && day === PLAIN_LOOK) expect(one.lines, `"${one.text}": on one line on a window with the room`).toBe(1);
        const fontSize = await page.locator(".site-footer .badge").first().evaluate((node) => getComputedStyle(node).fontSize);
        expect(fontSize, "the size of the words at the default text size").toBe("9.6px");
      }
    });
  });
}
