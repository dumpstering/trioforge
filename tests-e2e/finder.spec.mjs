// The trio finder (/trios/) and the section "What this trio can do" of a trio page in a real browser (Chromium), served by `wrangler pages dev` with the production headers.
//
// They are served by the fifth preview (playwright.config.mjs, TRIOS_ORIGIN): the fixture results with copies of their trio under the addresses of other trios (pipeline/tests/preview_trios.py,
// TRIOFORGE_PREVIEW_TRIOS=1 for scripts/preview.mjs), so that there is something to filter and a swap to follow. The copies hold the fixture's kits; what the finder says of a trio comes from its
// classes and the table of what the classes can do (data/trios.json), which these tests read themselves, the plain way, to hold the page to it.
//
// A test without @once in its title runs in four views: a 1280 px and a 360 px wide window, each with the system in light and in dark mode (see playwright.config.mjs).

import { TRIOS_ORIGIN } from "../playwright.config.mjs";
import { axe, expect, open, pick, test } from "./support.mjs";

test.use({ baseURL: TRIOS_ORIGIN });
test.describe.configure({ timeout: 90_000 }); // (the pages are small, but the machine that runs five previews and the checks of a whole branch is not always quick)

const FINDER = "/trios/";
const NOTHING_YET = "This section needs JavaScript.";

/** The table the page reads, fetched the plain way. */
async function table(request) {
  const reply = await request.get("/data/trios.json");
  expect(reply.ok(), "the table can be fetched").toBe(true);
  return reply.json();
}

/** Open the finder at an address and wait for its table to come: the controls are switched off until it has, and a click on one before that does nothing. */
async function openFinder(page, path = FINDER) {
  await open(page, path);
  await expect(page.locator("#finder-sort")).toBeEnabled();
}

/** The trios the finder lists, as the page shows them: the address part of each link, in the order of the page. */
const listed = (page) => page.$$eval("#finder-list li:not([hidden]) a", (links) => links.map((link) => link.getAttribute("href").split("/")[2]));
const status = (page) => page.locator("#finder-status");

/** What a trio's classes do of a capability, worked out the plain way from the table: a class meets a condition when it has the capability (at least the minimum, not only for itself when others are asked for, and not for animals, undead or summoned creatures only, which is a fourth part of the cell). */
function passes(doc, slug, key) {
  const filter = doc.filters.find((entry) => entry[0] === key);
  const codes = slug.split("-").map((part) => part.toUpperCase());
  return filter[3].every(([capability, minimum, others]) =>
    codes.some((code) => {
      const cell = doc.cells[code][capability];
      return Array.isArray(cell) && cell.length === 3 && (minimum === null || (cell[0] ?? 0) >= minimum) && !(others === 1 && cell[1] === 1);
    }),
  );
}

// ---- the page without a script and with one -------------------------------------------------------------------------------------------------------

test("without a script the finder is the plain list of every trio, with its controls switched off and a line that says they need one @once", async ({ browser, request }) => {
  const doc = await table(request);
  const context = await browser.newContext({ javaScriptEnabled: false, baseURL: TRIOS_ORIGIN });
  const page = await context.newPage();
  await page.goto(FINDER);
  await expect(page.locator("h1")).toHaveText("Find a trio");
  expect(await listed(page)).toEqual(doc.trios.map((row) => row[0]));
  await expect(status(page)).toHaveText(`${doc.trios.length} trios`);
  for (const control of await page.locator("#finder-form input, #finder-form select, #finder-form button").all()) await expect(control).toBeDisabled();
  expect(await page.content(), "the page says the filters need a script").toContain("The filters need JavaScript. The list below has every trio.");
  await context.close();
});

test("with a script the controls come on, nothing is hidden and the address stays clean until something is chosen", async ({ page, request }) => {
  const doc = await table(request);
  await openFinder(page, FINDER);
  await expect(page.locator("#finder-sort")).toBeEnabled();
  await expect(page.locator("#need-slow-60")).toBeEnabled();
  expect(await listed(page)).toEqual(doc.trios.map((row) => row[0]));
  expect(new URL(page.url()).search).toBe("");
  await expect(page.locator(".meta:not([hidden])")).toHaveCount(0);
});

// ---- the way a visitor uses it -------------------------------------------------------------------------------------------------------------------

test("filter to slow, heals and feigns death, open a trio, open its section and follow a swap to another trio", async ({ page, request, watch }) => {
  const doc = await table(request);
  await openFinder(page, FINDER);
  await pick(page, "need-slow-60");
  await pick(page, "need-heal-500");
  await pick(page, "need-feign");
  const wanted = doc.trios.map((row) => row[0]).filter((slug) => ["slow-60", "heal-500", "feign"].every((key) => passes(doc, slug, key)));
  expect(wanted.length, "the made-up trios include some that do all three").toBeGreaterThan(1);
  expect(wanted.length).toBeLessThan(doc.trios.length);
  expect(await listed(page)).toEqual(wanted);
  await expect(status(page)).toHaveText(`${wanted.length} of ${doc.trios.length} trios`);
  expect(new URL(page.url()).search).toBe("?need=heal-500,slow-60,feign");
  // each trio says which of its classes does what was asked
  for (const line of await page.locator("#finder-list li:not([hidden]) .meta").allTextContents()) {
    expect(line).toContain("heals: ");
    expect(line).toContain("slow: ");
    expect(line).toContain("feign death: ");
  }
  // the address is the view: the page opened at it shows the same trios
  const address = page.url();
  await openFinder(page, address.replace(TRIOS_ORIGIN, ""));
  expect(await listed(page)).toEqual(wanted);
  await expect(page.locator("#need-slow-60")).toBeChecked();
  await expect(page.locator("#need-feign")).toBeChecked();
  await expect(page.locator("#need-mez")).not.toBeChecked();

  // open the trio that has a swap to another trio of the page
  const slug = "pal-shd-shm";
  expect(wanted).toContain(slug);
  await page.locator(`#finder-list a[href="/trio/${slug}/"]`).click();
  await expect(page).toHaveURL(new RegExp(`/trio/${slug}/$`));
  const section = page.locator("#can");
  await expect(section).not.toHaveJSProperty("open", true);
  await expect(page.locator("#can-body")).toContainText(NOTHING_YET);
  await section.locator("> summary").click();
  await expect(page.locator("#can-body .can")).toBeVisible();
  await expect(page.locator("#can-body h3")).toHaveText(["Covers", "Lacks", "Swap one class"]);
  await expect(page.locator("#can-body")).toContainText("Slows an enemy's attacks");
  await expect(page.locator("#can-body")).toContainText("Feigns death to drop out of a fight");
  const swap = page.locator('#can-body a[href="/trio/pal-shd-nec/"]');
  await expect(swap).toHaveText("Paladin / Shadow Knight / Necromancer");
  await swap.click();
  await expect(page).toHaveURL(/\/trio\/pal-shd-nec\/$/);
  await expect(page.locator("h1")).toContainText("Paladin / Shadow Knight / Necromancer");
  expect(watch.problems()).toEqual([]);
  expect(watch.violations()).toEqual([]);
});

test("a trio that has the page of every swap offers up to three for each class, and the lines are the table's own", async ({ page, request }) => {
  const doc = await table(request);
  await open(page, "/trio/pal-shd-shm/");
  await page.locator("#can > summary").click();
  await expect(page.locator("#can-body .can")).toBeVisible();
  const covers = await page.locator("#can-body .can > ul > li").evaluateAll((items) => items.map((item) => item.firstChild.textContent));
  const classes = ["PAL", "SHD", "SHM"];
  // a line for a capability names the best class of the three: the Shaman's slow of 75 and not the sum of anything
  const slow = doc.cells.SHM.slow[0];
  expect(covers).toContain(`Slows an enemy's attacks, by ${slow} percent (Shaman)`);
  for (const code of classes) expect(doc.cells[code]).toBeDefined();
  const swaps = await page.locator("#can-body h4").allTextContents();
  expect(swaps.length).toBeGreaterThan(0);
  expect(swaps.every((text) => /^Instead of the /.test(text))).toBe(true);
  for (const list of await page.locator("#can-body h4 + ul").all()) expect(await list.locator("li").count()).toBeLessThanOrEqual(3);
});

test("the spell or skill behind each line is shown on a button and hidden on the same button", async ({ page, request }) => {
  const [spellName, spellLevel] = (await table(request)).cells.SHM.heal_single[2][0]; // (the best heal of the trio is the Shaman's)
  await open(page, "/trio/pal-shd-shm/");
  await page.locator("#can > summary").click();
  const button = page.locator("#can-evidence");
  await expect(button).toHaveAttribute("aria-expanded", "false");
  await expect(page.locator("#can-body .can-ev").first()).toBeHidden();
  await button.click();
  await expect(button).toHaveAttribute("aria-expanded", "true");
  await expect(page.locator("#can-body .can-ev").first()).toBeVisible();
  await expect(page.locator("#can-body")).toContainText(`${spellName}, learned at level ${spellLevel}`);
  await button.click();
  await expect(page.locator("#can-body .can-ev").first()).toBeHidden();
});

test("the gear sort puts the trios in the order of the numbers of the table, and names what each number is of", async ({ page, request }) => {
  const doc = await table(request);
  await openFinder(page, FINDER);
  await page.locator("#finder-sort").selectOption("tank-hp");
  const column = doc.sorts.findIndex((entry) => entry[0] === "tank-hp"); // (the row of a trio is [slug, ...the four gear numbers]: the column is this one)
  const wanted = doc.trios
    .map((row, index) => ({ slug: row[0], number: row[column], index }))
    .sort((a, b) => (b.number ?? -1) - (a.number ?? -1) || a.index - b.index)
    .map((row) => row.slug);
  expect(await listed(page)).toEqual(wanted);
  const label = doc.sorts[column][1];
  await expect(page.locator("#finder-list li:not([hidden]) .meta").first()).toContainText(`${label}: `);
  expect(new URL(page.url()).search).toBe("?sort=tank-hp");
  await expect(page.locator("#finder-sort-note")).toContainText("not a ranking");
});

test("a class that is not yet double-checked is marked, and the mark is explained on the page", async ({ page }) => {
  await openFinder(page, FINDER);
  await expect(page.locator("#finder-mark")).toContainText("not yet double-checked");
  await expect(page.locator('label[for="has-PAL"]')).toContainText("not yet double-checked");
  await expect(page.locator('label[for="has-CLR"]')).not.toContainText("not yet double-checked");
  await page.locator("#finder-clear").click();
  await pick(page, "need-heal-500");
  await expect(page.locator("#finder-list li:not([hidden]) .meta .mark").first()).toHaveAttribute("aria-hidden", "true");
});

test("clearing the filters brings back every trio and an address with no query", async ({ page, request }) => {
  const doc = await table(request);
  await openFinder(page, `${FINDER}?need=slow-60&has=shm&sort=tank-ac`);
  expect(await listed(page)).toEqual(["pal-shd-shm"]);
  await page.locator("#finder-clear").click();
  expect(await listed(page)).toEqual(doc.trios.map((row) => row[0]));
  expect(new URL(page.url()).search).toBe("");
  await expect(status(page)).toHaveText(`${doc.trios.length} trios`);
});

test("when no trio does all of it the page says so and offers the way back", async ({ page }) => {
  await openFinder(page, FINDER);
  await pick(page, "need-rez-90");
  await expect(status(page)).toHaveText("No trio does all of that. Take one of the filters off.");
  expect(await listed(page)).toEqual([]);
  await pick(page, "need-rez-90", false);
  await expect(status(page)).not.toHaveText(/No trio/);
});

// ---- the keyboard, the screen and the shape ------------------------------------------------------------------------------------------------------

test("the filters and the section can be used with the keyboard alone, each with a focus ring", async ({ page }) => {
  await openFinder(page, FINDER);
  await page.locator("#need-heal-500").focus();
  await page.keyboard.press("Tab"); // (the keyboard is how the focus got to the chip, which is what the ring is for)
  expect(await page.evaluate(() => document.activeElement?.id)).toBe("need-haste-40");
  const ring = await page.locator("#need-haste-40").evaluate((box) => {
    const style = getComputedStyle(box.nextElementSibling);
    return style.outlineStyle === "none" ? 0 : Number.parseFloat(style.outlineWidth);
  });
  expect(ring, "the chip shows a focus ring").toBeGreaterThanOrEqual(2);
  await page.locator("#need-slow-60").focus();
  await page.keyboard.press("Space");
  await expect(page.locator("#need-slow-60")).toBeChecked();
  await expect(status(page)).toContainText("of");
  await page.locator("#finder-sort").focus();
  await page.keyboard.press("ArrowDown");
  await expect(page.locator("#finder-sort")).not.toHaveValue("name");
  await open(page, "/trio/pal-shd-shm/");
  await page.locator("#can > summary").focus();
  await page.keyboard.press("Enter");
  await expect(page.locator("#can-body .can")).toBeVisible();
});

test("every filter and class chip, every sort and every trio link is at least 44 px tall", async ({ page }) => {
  await openFinder(page, FINDER);
  const small = await page.evaluate(() => {
    const found = [];
    // (the words above a control, such as "Sort by", are not a target: the select under them is)
    for (const node of document.querySelectorAll("#finder-form .chip label, #finder-form select, #finder-form button, #finder-list a")) {
      const box = node.getBoundingClientRect();
      if (box.width > 0 && box.height < 44) found.push(`${node.tagName.toLowerCase()} ${node.textContent.trim().slice(0, 30)} (${Math.round(box.height)} px)`);
    }
    return found;
  });
  expect(small).toEqual([]);
});

test("every link and button in the opened section of a trio page is at least 44 px tall", async ({ page }) => {
  await open(page, "/trio/pal-shd-shm/");
  await page.locator("#can > summary").click();
  await expect(page.locator("#can-body .can")).toBeVisible();
  const small = await page.evaluate(() => {
    const found = [];
    for (const node of document.querySelectorAll("#can > summary, #can-body a, #can-body button")) {
      const box = node.getBoundingClientRect();
      if (box.width > 0 && box.height < 44) found.push(`${node.tagName.toLowerCase()} ${node.textContent.trim().slice(0, 30)} (${Math.round(box.height)} px)`);
    }
    return found;
  });
  expect(small).toEqual([]);
});

test("a slow that works on undead only is said so in its line and does not count as a lack", async ({ page }) => {
  await open(page, "/trio/pal-shd-nec/");
  await page.locator("#can > summary").click();
  await expect(page.locator("#can-body .can")).toBeVisible();
  const covers = await page.locator("#can-body .can > ul > li").evaluateAll((items) => items.map((item) => item.firstChild.textContent));
  expect(covers.some((line) => /^Slows an enemy's attacks, by \d+ percent \(Necromancer, undead only\)$/.test(line))).toBe(true);
  const lacks = await page.locator("#can-body .can-lacks li").allTextContents();
  expect(lacks).not.toContain("a slow");
});

test("nothing on the finder reaches past the window, with every filter on and the longest lines", async ({ page }) => {
  await openFinder(page, `${FINDER}?need=heal-500,haste-40,slow-60,mez,rez-90,port-evac,feign,pet,taunt,dw-da,tracking,snare,cures,backstab,mana-others&sort=melee-atk`);
  await pick(page, "has-WAR");
  const reach = await page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    const widest = Math.max(document.documentElement.scrollWidth, document.body.scrollWidth);
    const sticking = [...document.body.querySelectorAll("*")]
      .filter((el) => !el.closest(".sr-only, .sprite, .skip-link") && el.getClientRects().length > 0 && el.getBoundingClientRect().right > width + 1)
      .map((el) => `${el.tagName.toLowerCase()}${el.id ? `#${el.id}` : ""}`);
    return { page: Math.max(0, widest - width), sticking: sticking.slice(0, 5) };
  });
  expect(reach).toEqual({ page: 0, sticking: [] });
});

test("nothing on a trio page reaches past the window with its section open", async ({ page }) => {
  await open(page, "/trio/pal-shd-shm/");
  await page.locator("#can > summary").click();
  await page.locator("#can-evidence").click();
  const reach = await page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    return Math.max(0, Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - width);
  });
  expect(reach).toBe(0);
});

test("nothing in the page of the finder moves when its code starts and its table comes", async ({ page }) => {
  // (the theme button of the menu is hidden until the page code runs and moves what stands beside it, as it does on every page: what is held here is the page itself, the main part)
  await page.addInitScript(() => {
    window.__moved = [];
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        if (entry.hadRecentInput) continue;
        for (const source of entry.sources ?? []) {
          const node = source.node;
          if (node && node.closest?.("main")) window.__moved.push(`${node.nodeName}#${node.id}.${node.className} (${entry.value.toFixed(4)})`);
        }
      }
    }).observe({ type: "layout-shift", buffered: true });
  });
  await openFinder(page, FINDER);
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  expect(await page.evaluate(() => window.__moved), "what moved").toEqual([]);
});

test("the finder asks for nothing but its own files and stores nothing @once", async ({ page, watch }) => {
  await openFinder(page, FINDER);
  await pick(page, "need-heal-500");
  await page.locator("#finder-sort").selectOption("tank-ac");
  expect(watch.problems()).toEqual([]);
  expect(watch.violations()).toEqual([]);
  expect(await page.evaluate(() => ({ local: Object.keys(localStorage), session: Object.keys(sessionStorage), cookie: document.cookie }))).toEqual({ local: [], session: [], cookie: "" });
});

test("the section is not fetched until it is opened, and its table is fetched once @once", async ({ page }) => {
  const asked = [];
  page.on("request", (request) => {
    if (request.url().endsWith("/data/trios.json")) asked.push(request.url());
  });
  await open(page, "/trio/pal-shd-shm/");
  await page.waitForTimeout(500);
  expect(asked, "nothing is fetched by a visitor who does not open the section").toEqual([]);
  await page.locator("#can > summary").click();
  await expect(page.locator("#can-body .can")).toBeVisible();
  await page.locator("#can > summary").click();
  await page.locator("#can > summary").click();
  expect(asked).toHaveLength(1);
});

// ---- accessibility -----------------------------------------------------------------------------------------------------------------------------

test("axe: the finder with nothing chosen, with filters chosen and with nothing found has no serious or critical violations", async ({ page }, testInfo) => {
  test.setTimeout(180_000); // (three runs of axe on a shared machine)
  await openFinder(page, FINDER);
  await axe(page, testInfo);
  await pick(page, "need-slow-60");
  await pick(page, "has-SHM");
  await page.locator("#finder-sort").selectOption("tank-hp");
  await expect(status(page)).toContainText("of");
  await axe(page, testInfo);
  await pick(page, "need-rez-90");
  await expect(status(page)).toContainText("No trio");
  await axe(page, testInfo);
});

test("axe: a trio page with its section open, with the evidence shown, has no serious or critical violations", async ({ page }, testInfo) => {
  test.setTimeout(180_000);
  await open(page, "/trio/pal-shd-shm/");
  await axe(page, testInfo);
  await page.locator("#can > summary").click();
  await expect(page.locator("#can-body .can")).toBeVisible();
  await page.locator("#can-evidence").click();
  await axe(page, testInfo);
});
