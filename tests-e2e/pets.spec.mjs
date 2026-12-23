// The section Pet gear of the trio page in a real browser: a closed section with a heading and a note in the page, which asks for nothing before it is opened; opened (with a click or the keyboard) it shows what
// every pet of the trio can use and the weapons at the tier the page shows, and the weapons follow the tier switch; the numbers are checked against the file the build wrote, read here the plain way; a new weapon is
// hidden by the spoiler filter in it; a trio with no class that has a pet has no section; it works at a phone's width with no sideways scroll and no layout shift, in light and dark; and with scripts off the page still
// has its heading and says what it needs.
//
// The pages come from the fourth preview (playwright.config.mjs, CATALOG_ORIGIN): the fixture made from a small catalog of its own (pipeline/tests/preview_catalog.py), which holds a second trio, a copy of the
// fixture's named for a trio with a Shadow Knight, and tags some weapons as new. A test without @once runs in the four views of playwright.config.mjs (1280 and 360 px wide, light and dark).

import { CATALOG_ORIGIN } from "../playwright.config.mjs";
import { TRIO, axe, expect, open, openSwitches, test } from "./support.mjs";

test.use({ baseURL: CATALOG_ORIGIN });

const PETS = "/trio/pal-shd-ber/";
const FILE = "/data/pal-shd-ber/pets.json";
const KEY = "trioforge-spoilers";
// the fixture's new weapons (the generator's NEW) that the file of this trio names at +4: the off hand and the easier main hand
const NEW_WEAPONS = [["w80113", "Pellbrook Mallet"], ["w80988", "Ferryman's Pike"]];
const section = (page) => page.locator("#pets");
const summary = (page) => page.locator("#pets > summary");
const body = (page) => page.locator("#pets-body");

/** The file the build wrote, read the plain way. */
async function readFile(request) {
  const response = await request.get(FILE);
  expect(response.ok(), "the file of the trio can be fetched").toBe(true);
  return response.json();
}

/** What the weapons of a tier must say by the file: the label, the name, the ratio and the numbers of each row. */
function expectedRows(file, tier) {
  const labels = { m: "Main hand", o: "Off hand", t: "Two-hander", em: "Easier to get, main hand", eo: "Easier to get, off hand", et: "Easier to get, two-hander" };
  return file.weapons[String(tier)].map(([code, key, damage, delay, ratio]) => ({ label: labels[code], name: file.items[key][0], text: `ratio ${ratio} (damage ${damage}, delay ${delay})` }));
}

/** Open the section the way a visitor does: the summary takes the focus and Enter opens it. */
async function openSection(page) {
  await summary(page).focus();
  await page.keyboard.press("Enter");
  await expect(section(page)).toHaveJSProperty("open", true);
  await expect(page.locator("#pets-body h3").first()).toBeVisible();
}

async function chooseTier(page, tier) {
  await openSwitches(page);
  await page.locator("#sw-tier").selectOption(String(tier));
}

const shownRows = (page) => page.locator("#pets-body ul.plain li[data-item]").evaluateAll((items) => items.map((li) => ({ label: li.querySelector("strong").textContent, name: li.querySelector("a").textContent, text: li.textContent })));

test("has a closed section with a heading and a note, and asks for nothing of it before it is opened @once", async ({ page, watch }) => {
  const asked = [];
  page.on("request", (request) => asked.push(new URL(request.url()).pathname));
  await open(page, PETS);
  await expect(page.getByRole("heading", { name: "Pet gear", level: 2 })).toBeVisible();
  await expect(section(page)).not.toHaveJSProperty("open", true);
  await expect(page.locator("#pets-body")).toBeEmpty();
  await expect(page.locator("#pets-status")).toBeHidden();
  expect(asked.filter((path) => path === FILE || /\/assets\/pets-/.test(path))).toEqual([]);
  await openSection(page); // (a keyboard opens it)
  expect(asked.filter((path) => path === FILE)).toHaveLength(1);
  expect(asked.filter((path) => /\/assets\/pets-[A-Z0-9]+\.js$/.test(path))).toHaveLength(1);
  await expect(page.locator("#pets-status")).toBeHidden();
  expect(await section(page).innerText()).not.toContain("needs scripts"); // (a visitor with scripts is never told that they are needed, before or after the section is opened)
  expect(watch.problems()).toEqual([]);
});

test("says how many pets, who can use what, the slots as the wiki's figure and what is not settled", async ({ page, watch }) => {
  await open(page, PETS);
  await openSection(page);
  const text = await body(page).innerText();
  expect(text).toContain("This trio can have 1 pet out at once. One set of pet gear is enough.");
  expect(text).toContain("Every pet can use Warrior items and the items of your three classes (Paladin, Shadow Knight and Berserker).");
  expect(text).toContain("Shadow Knight pet: also uses Shadow Knight items, which are already in your set.");
  expect(text).toMatch(/Pet inventory: 4 slots\. This is the wiki's figure/);
  expect(text).toContain('Some weapons and effects are marked "No Pet" in the game');
  expect(text).toContain("It is not settled whether worn haste speeds a pet up while a pet haste spell is on.");
  expect(text.match(/per second/g)).toHaveLength(1); // (the one sentence that says the page makes no claim about it)
  await expect(page.getByRole("link", { name: "the Pet gear rules" })).toHaveAttribute("href", "/rules/#pets-rules");
  expect(watch.problems()).toEqual([]);
});

test("shows the weapons of the tier the page shows, as the file says, and follows the tier switch", async ({ page, request, watch }) => {
  const file = await readFile(request);
  await open(page, PETS);
  await openSection(page);
  await expect(page.locator("#pets-body h3").first()).toHaveText("Weapons every pet can use, at +4");
  const first = expectedRows(file, 4);
  expect(await shownRows(page)).toEqual(first.map((row) => expect.objectContaining({ label: `${row.label}:`, name: row.name })));
  for (const row of first) await expect(page.locator("#pets-body")).toContainText(`${row.label}: ${row.name}`);
  const at4 = await body(page).innerText();
  await chooseTier(page, 10);
  await expect(page.locator("#pets-body h3").first()).toHaveText("Weapons every pet can use, at +10");
  const second = expectedRows(file, 10);
  expect(second.map((row) => row.text)).not.toEqual(first.map((row) => row.text)); // (the damage of a tier is the item's at that tier)
  for (const row of second) await expect(page.locator("#pets-body")).toContainText(`${row.label}: ${row.name}, ${row.text}`);
  expect(await body(page).innerText()).not.toBe(at4);
  await expect(page.locator("#announce")).not.toHaveText(/Pet gear/); // (the page says what the tier made of its view; this section adds nothing to the live region)
  await chooseTier(page, 0);
  await expect(page.locator("#pets-body h3").first()).toHaveText("Weapons every pet can use, at +0");
  for (const row of expectedRows(file, 0)) await expect(page.locator("#pets-body")).toContainText(`${row.label}: ${row.name}, ${row.text}`);
  expect(watch.problems()).toEqual([]);
});

test("links each weapon to the page of its item, which says the same damage and delay at that tier", async ({ page, request, watch }) => {
  const file = await readFile(request);
  await open(page, PETS);
  await openSection(page);
  const [code, key, damage, delay] = file.weapons["4"][0];
  expect(code).toBe("m");
  const link = page.locator(`#pets-body li[data-item="${key}"] a`);
  await expect(link).toHaveAttribute("href", `/item/${key}/`);
  await link.click();
  await expect(page).toHaveURL(new RegExp(`/item/${key}/$`));
  const cells = await page.locator("#weapon-tiers").evaluate((table) => {
    const heads = [...table.querySelectorAll("thead th")].map((th) => th.textContent.trim());
    const row = (label) => [...[...table.querySelectorAll("tbody tr")].find((tr) => tr.querySelector("th").textContent.trim() === label).querySelectorAll("td")].map((td) => td.textContent.trim());
    return { heads, damage: row("Damage"), delay: row("Delay") };
  });
  const column = cells.heads.indexOf("+4") - 1; // (the first head is the row's own)
  expect(column).toBeGreaterThanOrEqual(0);
  expect(Number(cells.damage[column].replace(/,/g, ""))).toBe(damage);
  expect(Number(cells.delay[column].replace(/,/g, ""))).toBe(delay);
  expect(watch.problems()).toEqual([]);
});

test("is not on the page of a trio that has no class with a pet @once", async ({ page, watch }) => {
  const asked = [];
  page.on("request", (request) => asked.push(new URL(request.url()).pathname));
  await open(page, TRIO);
  await expect(page.locator("#pets")).toHaveCount(0);
  await expect(page.locator("#pets-h")).toHaveCount(0);
  await expect(page.getByText("Pet gear")).toHaveCount(0);
  expect(asked.filter((path) => path.includes("pets"))).toEqual([]);
  expect((await page.request.get("/data/pal-mnk-ber/pets.json")).status()).toBe(404);
  expect(watch.problems(["http"])).toEqual([]);
});

test("hides the new weapons with the spoiler filter on, as Wear this does, and shows them when asked", async ({ page, watch }) => {
  await page.addInitScript((key) => window.localStorage.setItem(key, "1"), KEY);
  await open(page, PETS);
  await expect(page.locator("html")).toHaveAttribute("data-spoil-ready", "");
  await openSection(page);
  await expect(page.locator("#pets-body .spoil-hold")).toHaveCount(NEW_WEAPONS.length);
  const text = await body(page).innerText();
  for (const [, name] of NEW_WEAPONS) expect(text).not.toContain(name);
  expect(text).toContain("Tinker's Awl"); // (an old weapon stays)
  const first = page.locator("#pets-body .spoil-hold").first();
  await expect(first.getByRole("button", { name: /^Show the new item in / })).toBeVisible();
  await first.locator("button").click();
  await expect(page.locator("#pets-body .spoil-hold")).toHaveCount(NEW_WEAPONS.length - 1);
  await expect(page.locator("#pets-body").getByRole("link", { name: NEW_WEAPONS[0][1] })).toBeVisible();
  await expect(page.locator("#pets-body").getByRole("link", { name: NEW_WEAPONS[1][1] })).toHaveCount(0); // (still hidden: out of the accessibility tree, so it has no link there)
  expect(watch.problems()).toEqual([]);
});

test("shows the new weapons when the filter is off, and stores nothing of its own", async ({ page, watch }) => {
  await open(page, PETS);
  await openSection(page);
  for (const [, name] of NEW_WEAPONS) await expect(page.locator("#pets-body")).toContainText(name);
  await expect(page.locator("#pets-body .spoil-hold")).toHaveCount(0);
  const stored = await page.evaluate(() => ({ local: Object.keys(window.localStorage), session: Object.keys(window.sessionStorage), cookies: document.cookie }));
  expect(stored.cookies).toBe("");
  expect(stored.local.filter((key) => /pet/i.test(key))).toEqual([]);
  expect(stored.session.filter((key) => /pet/i.test(key))).toEqual([]);
  expect(watch.problems()).toEqual([]);
});

test("opened, has no serious problem for a screen reader or a keyboard, and no sideways scroll", async ({ page, watch }, testInfo) => {
  await open(page, PETS);
  await openSection(page);
  await expect(page.locator("#pets-body")).toContainText("Pet inventory:");
  await chooseTier(page, 10);
  await expect(page.locator("#pets-body h3").first()).toHaveText("Weapons every pet can use, at +10");
  await axe(page, testInfo);
  const widths = await page.evaluate(() => ({ page: document.documentElement.scrollWidth, window: window.innerWidth, body: document.querySelector("#pets-body").scrollWidth, box: document.querySelector("#pets").clientWidth }));
  expect(widths.page).toBeLessThanOrEqual(widths.window);
  expect(widths.body).toBeLessThanOrEqual(widths.box);
  const box = await summary(page).boundingBox();
  expect(box.height).toBeGreaterThanOrEqual(44); // (the summary is the one control of the section that is a target of its own: the links in the text are text)
  expect(watch.problems()).toEqual([]);
});

test("moves nothing on the page that its visitor did not ask to move: opening the section and reading it shifts no layout", async ({ page, watch }) => {
  await page.addInitScript(() => {
    window.__shifts = [];
    window.__since = Infinity;
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        if (entry.startTime >= window.__since && !entry.hadRecentInput) window.__shifts.push({ value: entry.value, nodes: entry.sources.map((source) => (source.node?.id ? `#${source.node.id}` : (source.node?.nodeName ?? "?"))) });
      }
    }).observe({ type: "layout-shift", buffered: true });
  });
  await open(page, PETS);
  await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 1500))); // (let the page settle: what it shifts by itself while it loads is not this section's)
  await page.evaluate(() => (window.__since = performance.now()));
  await openSection(page);
  await expect(page.locator("#pets-body")).toContainText("Pet inventory:");
  await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 1000)));
  expect(await page.evaluate(() => window.__shifts), "layout shifts after the section was opened that no key or click of the visitor made").toEqual([]);
  expect(watch.problems()).toEqual([]);
});

test.describe("with scripts off", () => {
  test.use({ javaScriptEnabled: false });

  test("the section keeps its heading and says what it needs @once", async ({ page }) => {
    await page.goto(PETS);
    await expect(page.getByRole("heading", { name: "Pet gear", level: 2 })).toBeVisible();
    await section(page).locator("summary").click(); // (a details element opens with no script)
    await expect(section(page)).toHaveJSProperty("open", true);
    await expect(section(page).locator("noscript p")).toBeVisible(); // (the text engine of the tool skips a noscript element, so it is found by its place)
    await expect(section(page).locator("noscript p")).toHaveText("Pet gear needs scripts to show.");
    await expect(page.locator("#pets-status")).toBeHidden();
    await expect(page.locator("#pets-body")).toBeEmpty();
  });
});
