// The presets of the trio page in a real browser (Chromium), on a phone: a row of plain choices for what a kit should be good at, a choice that asks the server once for the kit, marks the rows that changed and says
// what the kit gave up and gained, a link that is an ordinary weights link, and a way back to Balanced that asks nothing.
//
// The page is a remote build of the fixture (the kit's answers come from a service), and the service is a stand-in of the test: the routes of /v1/best-kit and /v1/kit/value answer from the service's own recorded
// answers (fixtures/site/remote-answers.json: the answer of the case "an Ogre, tank, own buffs, wiki evidence, dual wield, +4: armor class x2" is the preset's kit), so that the test counts what the page asks and
// holds the page's words to what it was answered. The tests run in order, on one server, and each is @once (it sets the size of a phone itself).

import { readFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { buildRemote, serveRemote } from "../scripts/remote-preview.mjs";
import { ROOT, TRIO, axe, expect, open, openSwitches, pick, readKit, test, unknownToTheTestBrowser } from "./support.mjs";

test.describe.configure({ mode: "serial", timeout: 120_000 });

const PHONE = { width: 360, height: 740 };
const DESKTOP = { width: 1280, height: 900 };
const ACCEPT = '.engine-consent [data-action="accept"]';
const HEADING = "Solved for your settings";
const SURVIVE = "hhnlnlnn"; // the priorities of "Survive hard hits" for a build that weighs every stat (hit points and armor class x2, attack and haste x0.5)
const ANSWERS = JSON.parse(readFileSync(resolve(ROOT, "fixtures/site/remote-answers.json"), "utf8"));
const PRESET_ANSWER = ANSWERS.cases["best-kit/00 an Ogre, tank, own buffs, wiki evidence, dual wield, +4: armor class x2"][0];
const SHARE = 0.96;

let world = null; // {origin, close, dist}

test.beforeAll(async () => {
  const out = join(ROOT, "build", "dist-presets-e2e");
  buildRemote({ root: ROOT, out });
  const server = await serveRemote({ dist: out, service: "http://127.0.0.1:9" }); // (the service is never reached: the routes of the tests answer for it)
  world = { origin: server.origin, close: server.close, dist: out };
});

test.afterAll(async () => {
  await world?.close();
});

/** The page opened on the remote build, on a phone, with the service's two calls answered by the test; `calls` says what the page asked. */
async function start(page, path = TRIO, { delay = 0, size = PHONE } = {}) {
  await page.setViewportSize(size);
  const calls = { bestKit: [], kitValue: [], other: [] };
  const problems = [];
  page.on("console", (message) => {
    if ((message.type() === "error" || message.type() === "warning") && !unknownToTheTestBrowser(message.text())) problems.push(`console: ${message.text()}`);
  });
  page.on("pageerror", (error) => problems.push(`pageerror: ${error.message}`));
  await page.route("**/v1/best-kit", async (route) => {
    calls.bestKit.push(route.request().postDataJSON());
    if (delay > 0) await new Promise((done) => setTimeout(done, delay));
    await route.fulfill({ json: PRESET_ANSWER });
  });
  await page.route("**/v1/kit/value", async (route) => {
    calls.kitValue.push(route.request().postDataJSON());
    const shown = Number(((await page.locator("#kit-value").textContent()) ?? "0").replace(/[^0-9]/g, ""));
    await route.fulfill({ json: { versions: PRESET_ANSWER.versions, want: "value", F: "1/1", value: calls.share ?? shown * SHARE, buffs: [], counted: 0, left: [], setup: "dw", haste_assumed: 0, exact: true, evaluations: 1 } });
  });
  await open(page, `${world.origin}${path}`);
  await openSwitches(page, { assumptions: false, adjust: false }); // (on a phone the switches are folded behind Change, with the row of presets in them)
  await expect(page.locator("#preset-set")).toBeVisible({ timeout: 20_000 });
  return { calls, problems };
}

const names = async (page) => (await readKit(page)).map((row) => row.name);
const labels = (page) => page.locator("#preset-set .seg-item:not([hidden]) label").allInnerTexts();
const accept = async (page) => {
  const yes = page.locator(ACCEPT);
  await expect(yes).toBeVisible({ timeout: 20_000 });
  await yes.click();
};
const solved = (page) => expect(page.locator("#solve h3")).toHaveText(HEADING, { timeout: 30_000 });
const query = (page) => Object.fromEntries(new URL(page.url()).searchParams);

test("the row is there on a phone, in the switches behind Change, with every preset the build is offered, Balanced standing, the priorities under a closed expander, and nothing asked of the server @once", async ({ page }) => {
  const { calls, problems } = await start(page);
  await expect(page.locator("#preset-set legend")).toHaveText("What should this kit be good at?");
  expect(await labels(page)).toEqual(["Balanced", "Survive hard hits", "Hard-instance resists", "Hit harder", "More mana"]); // (the Tank build: no preset the fixture's builds are not offered)
  await expect(page.locator("#preset-balanced")).toBeChecked();
  await expect(page.locator("#preset-says")).toHaveText("The published kit: each build's own weights, with nothing moved.");
  const adjust = page.locator("details#adjust");
  await expect(adjust).toBeVisible();
  expect(await adjust.evaluate((node) => node.open)).toBe(false);
  await expect(adjust.locator("> summary")).toHaveText("Adjust the weights yourself");
  expect(await adjust.locator("#prio").count()).toBe(1);
  // a tap target is at least 44 px, and nothing makes the page scroll sideways
  for (const label of await page.locator("#preset-set label").all()) expect((await label.boundingBox()).height).toBeGreaterThanOrEqual(43.5);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  expect(calls.bestKit).toEqual([]);
  expect(calls.kitValue).toEqual([]);
  expect(problems).toEqual([]);
});

test("the page does not move while the row is drawn: no shift touches the switches, the row or the answer @once", async ({ page }) => {
  // (the banner and the data strip of the header of a preview move on their own when the page starts, on every page: only a shift that has a part of the switches, the row or the answer among what moved is this feature's)
  await page.addInitScript(() => {
    window.__shifts = [];
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        if (entry.hadRecentInput) continue;
        const mine = entry.sources.some((source) => source.node?.closest?.("#switches, #presets, section.answer") ?? false);
        window.__shifts.push({ value: entry.value, mine });
      }
    }).observe({ type: "layout-shift", buffered: true });
  });
  await start(page, TRIO, { size: DESKTOP }); // (a wide window shows the row from the first paint; a phone has it folded away)
  await page.waitForTimeout(1500);
  expect((await page.evaluate(() => window.__shifts)).filter((shift) => shift.mine)).toEqual([]);
});

test("a preset asks the server once, says what the kit gave up and gained, marks the rows that changed, and writes the values in the address @once", async ({ page }) => {
  const { calls, problems } = await start(page, TRIO, { delay: 900 });
  const before = await names(page);
  await pick(page, "preset-survive");
  await accept(page);
  await solved(page);
  await expect(page.locator("#preset-survive")).toBeChecked();
  expect(calls.bestKit).toHaveLength(1);
  // the request is the page's own request for these weights: the priorities of the preset as custom weights, the sliders at x1
  expect(calls.bestKit[0].weights.multipliers).toBeUndefined();
  for (const name of ["HP", "AC", "ATK", "HASTE"]) expect(Object.keys(calls.bestKit[0].weights.custom), `the weight of ${name} is set`).toContain(name);
  // the kit is the answer, and the rows that are not what the balanced kit had are marked, with a word
  const after = await names(page);
  const differing = after.flatMap((name, at) => (name === before[at] ? [] : [at]));
  expect(differing.length).toBeGreaterThan(0);
  const marked = await page.locator("#kit-body tr").evaluateAll((rows) => rows.flatMap((row, at) => (row.hasAttribute("data-changed") ? [at] : [])));
  expect(marked).toEqual(differing);
  await expect(page.locator("#kit-body tr[data-changed] .kit-changed").first()).toHaveText("changed");
  expect(await page.locator(".kit-changed").count()).toBe(differing.length);
  // what it gave up and gained, from the totals of the answer and of the balanced kit, in plain words, and the share of the balanced kit's value under the build's own weights
  const result = page.locator("#preset-result");
  await expect(result).toContainText(`${differing.length} slots differ from the balanced kit.`);
  await expect(result).toContainText("It gains");
  await expect(result).toContainText("It gives up");
  await expect(result).toContainText("Under the build's own weights it is worth 96% of the balanced kit.", { timeout: 20_000 });
  expect(calls.kitValue).toHaveLength(1);
  expect(calls.kitValue[0].want).toBe("value");
  expect(calls.kitValue[0].weights).toBeUndefined(); // (the role's own weights: none are sent)
  // the address holds the values and nothing else of the preset
  expect(query(page)).toMatchObject({ role: "tank", p: SURVIVE });
  expect(query(page).w).toBeUndefined();
  expect(Object.keys(query(page)).sort()).toEqual(["buffs", "p", "race", "role", "tier"]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), "the marks and the result do not make the page scroll sideways at 360 px").toBe(true);
  expect(await page.locator("#kit-body tr[data-changed] .kit-changed").first().evaluate((mark) => mark.previousElementSibling?.matches('[data-f="name"]')), "the mark is beside the name of the item").toBe(true);
  // the values the preset set are in the controls under "Adjust the weights yourself"
  await page.locator("details#adjust > summary").click();
  await expect(page.locator("#prio-hp")).toHaveValue("h");
  await expect(page.locator("#prio-ac")).toHaveValue("h");
  await expect(page.locator("#prio-atk")).toHaveValue("l");
  await expect(page.locator("#prio-haste")).toHaveValue("l");
  await expect(page.locator("#prio-mana")).toHaveValue("n");
  expect(problems).toEqual([]);
});

test("going back to Balanced asks the server for nothing and takes the marks away, and a preset that was worked out is drawn again with no second call @once", async ({ page }) => {
  const { calls } = await start(page, TRIO);
  const balanced = await names(page);
  await pick(page, "preset-survive");
  await accept(page);
  await solved(page);
  const preset = await names(page);
  expect(preset).not.toEqual(balanced);
  await pick(page, "preset-balanced");
  await expect(page.locator("#preset-balanced")).toBeChecked();
  await expect.poll(() => names(page)).toEqual(balanced);
  await expect(page.locator("#preset-result")).toHaveText("");
  expect(await page.locator("tr[data-changed]").count()).toBe(0);
  expect(await page.locator(".kit-changed").count()).toBe(0);
  expect(query(page).p).toBeUndefined();
  expect(calls.bestKit, "no second call to go back").toHaveLength(1);
  await pick(page, "preset-survive");
  await expect.poll(() => names(page)).toEqual(preset);
  await expect(page.locator("#preset-result")).toContainText("slots differ from the balanced kit.");
  expect(calls.bestKit, "the answer was kept in the page").toHaveLength(1);
  expect(await page.locator("tr[data-changed]").count()).toBeGreaterThan(0);
});

test("a link to a preset is an ordinary weights link: opened fresh, the preset stands, its values are in the controls, and the kit is asked for once @once", async ({ page }) => {
  const { calls } = await start(page, `${TRIO}?race=OGR&role=tank&tier=4&buffs=own&p=${SURVIVE}`);
  await expect(page.locator("#preset-survive")).toBeChecked();
  await accept(page);
  await solved(page);
  expect(calls.bestKit).toHaveLength(1);
  await expect(page.locator("#preset-result")).toContainText("slots differ from the balanced kit.");
  await page.locator("details#adjust > summary").click();
  await expect(page.locator("#prio-hp")).toHaveValue("h");
  // the same page, opened again from its own address, is the same view
  const address = page.url();
  await page.goto(address);
  await expect(page.locator("#preset-survive")).toBeChecked({ timeout: 20_000 });
  await solved(page);
  // (the answer may be drawn before the row is: the row says its result all the same, whichever comes first)
  await expect(page.locator("#preset-result")).toContainText("slots differ from the balanced kit.", { timeout: 20_000 });
  await expect.poll(() => page.locator("tr[data-changed]").count()).toBeGreaterThan(0);
  expect(await page.locator(".kit-changed").count()).toBe(await page.locator("tr[data-changed]").count());
  expect(query(page)).toMatchObject({ role: "tank", p: SURVIVE });
  // an old link with sliders and no preset keeps working, and stands at none of the presets
  await page.goto(`${TRIO}?race=OGR&role=tank&tier=4&buffs=own&w=1h111`.replace(/^/, world.origin));
  await expect(page.locator("#preset-says")).toHaveText("Your own slider positions, set under Assumptions, Weights.", { timeout: 20_000 });
  expect(await page.locator("#preset-set input:checked").count()).toBe(0);
  expect(await page.locator("details#adjust").evaluate((node) => node.open), "an address with weights that no preset has shows the state it sets").toBe(true);
});

test("the row works with the keyboard and a screen reader: the buttons are radios in a group with a label, the arrow keys choose, and the change is said @once", async ({ page }, testInfo) => {
  await start(page);
  await page.locator("#preset-balanced").focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.locator("#preset-survive")).toBeChecked();
  await accept(page);
  await solved(page);
  await expect(page.locator("#announce")).toContainText("Preset Survive hard hits", { timeout: 20_000 });
  await axe(page, testInfo);
});

test("a page whose script does not run keeps no row and no gap @once", async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false, viewport: PHONE });
  try {
    const page = await context.newPage();
    await page.goto(`${world.origin}${TRIO}`);
    await expect(page.locator("#presets")).toBeHidden();
    expect(await page.locator("#kit-body tr").count()).toBe(22);
  } finally {
    await context.close();
  }
});

// ---- the row waits for its chunk; the controls and the room do not --------------------------------------------------------------------------------------

/** What the layout does while the page loads: the shifts that touch the switches or the container of the presets (and the page below them, the assumptions), and the box of the container. */
const watchShifts = (page) =>
  page.addInitScript(() => {
    window.__shifts = [];
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) {
        if (entry.hadRecentInput) continue;
        window.__shifts.push({ value: entry.value, mine: entry.sources.some((source) => source.node?.closest?.("#switches, #presets") ?? false) });
      }
    }).observe({ type: "layout-shift", buffered: true });
  });
const box = (page) => page.evaluate(() => ({ height: document.querySelector("#presets").getBoundingClientRect().height, below: document.querySelector("#assumes").getBoundingClientRect().top + window.scrollY }));

test("a row that comes more than six seconds late leaves the priorities usable from the first moment, keeps its room the whole time and moves nothing when it comes @once", async ({ page }) => {
  await watchShifts(page);
  await page.setViewportSize(DESKTOP); // (a wide window shows the switches from the first paint)
  await page.route(/\/assets\/presets-[^/]+\.js$/, async (route) => {
    await new Promise((done) => setTimeout(done, 7500)); // (longer than the six seconds after which the boot script gives up the room of a page whose script never ran)
    await route.continue();
  });
  await open(page, `${world.origin}${TRIO}`);
  await expect(page.locator("#presets")).toHaveAttribute("data-on", "");
  await expect(page.locator("#preset-set")).toHaveCount(0);
  const early = await box(page);
  expect(early.height, "the room of the row is kept while it is on its way").toBeGreaterThan(150);
  // the expander is the page's own control, usable at once: it opens, and the selects in it are live
  await page.locator("details#adjust > summary").click();
  await expect(page.locator("#prio-hp")).toBeEnabled();
  await expect(page.locator("#prio-hp")).toBeVisible();
  await page.locator("details#adjust > summary").click(); // (closed again: the room is measured for the closed expander)
  // after six seconds the boot script has marked the page, and the container, whose script ran, is still there with the same room
  await expect(page.locator("html")).toHaveAttribute("data-prio-off", "", { timeout: 15_000 });
  await expect(page.locator("#presets")).toBeVisible();
  expect(await box(page), "nothing moved when the boot script's time was up").toEqual(early);
  // the row comes: the room it takes is the room that was kept
  await expect(page.locator("#preset-set")).toBeVisible({ timeout: 30_000 });
  expect(await box(page), "the row came into the room that was kept: the container and what is below it did not move").toEqual(early);
  expect((await page.evaluate(() => window.__shifts)).filter((shift) => shift.mine)).toEqual([]);
});

test("a preset link keeps the room of its result from the first paint, so that nothing shifts when the result is said @once", async ({ page }) => {
  await watchShifts(page);
  const { calls } = await start(page, `${TRIO}?race=OGR&role=tank&tier=4&buffs=own&p=${SURVIVE}`, { size: DESKTOP });
  await expect(page.locator("html")).toHaveAttribute("data-weights-link", "");
  await expect(page.locator("#preset-survive")).toBeChecked();
  await accept(page);
  await solved(page);
  await expect(page.locator("#preset-result")).toContainText("slots differ from the balanced kit.");
  await page.waitForTimeout(1000);
  expect(calls.bestKit).toHaveLength(1);
  expect((await page.evaluate(() => window.__shifts)).filter((shift) => shift.mine)).toEqual([]);
});
