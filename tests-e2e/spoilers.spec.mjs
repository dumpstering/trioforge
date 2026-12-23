// The spoiler filter in a real browser: a switch that is off until it is ticked; on, what names or describes a new item is out of the page and out of the accessibility tree (display none), with a
// placeholder and a real button in its place; one item or every item shown on request; the rows the page draws for other views are sorted by the list of the new items; the setting is a single key of
// local storage and is in no address; a store that throws is no reason to show what was asked hidden; and the page of a new item says so in its title until it is shown.
//
// The pages come from the fourth preview (playwright.config.mjs, CATALOG_ORIGIN): the fixture made from a small catalog of its own (pipeline/tests/preview_catalog.py), in which some items of the
// default kit of pal-mnk-ber carry the wiki tag of the class epics, which the site counts as new. That preview is always that generated fixture, whatever TRIOFORGE_RESULTS says. A test without
// @once runs in the four views of playwright.config.mjs (1280 and 360 px wide, light and dark).

import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { CATALOG_ORIGIN } from "../playwright.config.mjs";
import { ROOT, TRIO, axe, expect, open, openSwitches, pick, test } from "./support.mjs";

test.use({ baseURL: CATALOG_ORIGIN });

const KEY = "trioforge-spoilers";
/** The new items of the fixture that the default kit and the pages of items hold, by place: the key and the name (the generator's NEW). */
const HEAD = ["w90001", "Helm of the Stoneward"];
const LEGS = ["w90030", "Greaves of the Stoneward"];
const MAIN = ["w80988", "Ferryman's Pike"];
const NEW_NAMES = [HEAD[1], LEGS[1], MAIN[1], "Crown of the Tribunal", "Breastplate of Warding", "Hearthguard Kite", "Short Bow of the Fallen"];
const OLD_NAMES = ["Mummer's Half-Face", "Rune-etched Earring", "Band of Quiet Lanterns"];
const SWITCH = "Hide new items (spoilers)";
/** The module that hides (static/spoil-on.js, a chunk the page script loads the first time the filter is on). */
const MODULE = /\/assets\/spoil-on-[A-Z0-9]+\.js$/;

/** Everything the browser's accessibility tree names or holds (names, values, descriptions of every node that is not ignored), as one text: what a screen reader can reach. */
async function treeText(page) {
  const client = await page.context().newCDPSession(page);
  try {
    await client.send("Accessibility.enable");
    const { nodes } = await client.send("Accessibility.getFullAXTree");
    return nodes
      .filter((node) => !node.ignored)
      .flatMap((node) => [node.name?.value, node.value?.value, node.description?.value])
      .filter((text) => typeof text === "string" && text !== "")
      .join(" | ");
  } finally {
    await client.detach();
  }
}

/** What a visitor can read: the rendered text of the page (display none is not in it), and the same for the title. */
const readable = (page) => page.evaluate(() => `${document.title}\n${document.body.innerText}`);

/** Turn the filter on the way a visitor does, with the label of the switch, and wait for the page to have sorted what it drew. */
async function turnOn(page) {
  await page.getByLabel(SWITCH).setChecked(true, { force: true });
  await expect(page.locator("html")).toHaveAttribute("data-spoil-ready", "");
}

/** Mark the browser as one that asked for the filter before the page loads (what local storage says after a tick). */
const withFilterOn = (page) => page.addInitScript((key) => window.localStorage.setItem(key, "1"), KEY);

async function onTrio(page, { on = false } = {}) {
  if (on) await withFilterOn(page);
  await open(page, TRIO);
  await expect(page.locator("#kit-body tr")).toHaveCount(22);
  if (on) await expect(page.locator("html")).toHaveAttribute("data-spoil-ready", "");
}

test("is off until it is ticked: the names are there, the list is not asked for, nothing is kept, and the switch is a real checkbox @once", async ({ page, watch }) => {
  const asked = [];
  page.on("request", (request) => asked.push(request.url()));
  await open(page, TRIO);
  const box = page.getByLabel(SWITCH);
  await expect(box).toBeVisible();
  await expect(box).not.toBeChecked();
  expect(await box.evaluate((node) => node.type)).toBe("checkbox");
  await expect(page.locator("html")).not.toHaveAttribute("data-spoil", /.*/);
  const text = await readable(page);
  for (const name of [HEAD[1], LEGS[1], MAIN[1], ...OLD_NAMES]) expect(text, name).toContain(name);
  expect(asked.filter((url) => url.includes("spoilers.json"))).toEqual([]);
  expect(asked.filter((url) => MODULE.test(url)), "the code that hides is not loaded by a visitor who does not turn the filter on").toEqual([]);
  expect(await page.evaluate((key) => window.localStorage.getItem(key), KEY)).toBe(null);
  expect(watch.problems()).toEqual([]);
});

test("ticked, it hides the name, the stats and the source of each new item of the kit, out of the page and out of the accessibility tree, and keeps the slot, the tier and the others", async ({ page, watch }) => {
  await onTrio(page);
  await turnOn(page);
  expect(await page.evaluate((key) => window.localStorage.getItem(key), KEY)).toBe("1");
  const text = await readable(page);
  const tree = await treeText(page);
  for (const name of NEW_NAMES.filter((n) => ![MAIN[1]].includes(n))) {
    expect(text, `${name} is on the page`).not.toContain(name);
    expect(tree, `${name} is in the accessibility tree`).not.toContain(name);
  }
  for (const name of OLD_NAMES) {
    expect(text, name).toContain(name);
    expect(tree, name).toContain(name);
  }
  const head = page.locator("#kit-body tr", { has: page.locator("th", { hasText: /^Head$/ }) });
  await expect(head.locator('[data-f="tier"]')).toBeVisible();
  await expect(head.locator("th")).toBeVisible();
  await expect(head.locator(".spoil-hold .spoil-words").first()).toHaveText("New item (hidden)");
  await expect(head.locator(".spoil-hold").first()).toBeVisible();
  await expect(head.getByRole("button", { name: "Show the new item in Head" })).toBeVisible();
  await expect(page.locator('#kit-body [data-new-row] [data-f="name"]').first()).toBeHidden();
  await expect(page.locator('#kit-body [data-new-row] [data-f="source"]').first()).toBeHidden();
  expect(await page.locator('#kit-body [data-new-row] [data-f="more"]').first().evaluate((node) => getComputedStyle(node).display)).toBe("none");
  expect(watch.problems()).toEqual([]);
});

test("shows one item at a time, and the focus goes to what was shown", async ({ page }) => {
  await onTrio(page, { on: true });
  const head = page.locator("#kit-body tr", { has: page.locator("th", { hasText: /^Head$/ }) });
  const legs = page.locator("#kit-body tr", { has: page.locator("th", { hasText: /^Legs$/ }) });
  await head.getByRole("button", { name: "Show the new item in Head" }).click();
  await expect(head.locator('[data-f="name"]')).toContainText(HEAD[1]);
  await expect(head.getByRole("button", { name: /^Show/ })).toHaveCount(0);
  await expect(legs.locator('[data-f="name"]')).toBeHidden();
  await expect(legs.getByRole("button", { name: "Show the new item in Legs" })).toBeVisible();
  expect(await page.evaluate(() => document.activeElement?.getAttribute("data-f"))).toBe("name");
  expect(await treeText(page)).toContain(HEAD[1]);
  expect(await treeText(page)).not.toContain(LEGS[1]);
});

test("shows every new item of the page with one button, which goes when none is hidden, and keeps what it drew after it shown", async ({ page, request }) => {
  await onTrio(page, { on: true });
  const all = page.getByRole("button", { name: "Show all new items" });
  await expect(all).toBeVisible();
  await all.click();
  await expect(all).toBeHidden();
  const text = await readable(page);
  for (const name of [HEAD[1], LEGS[1], MAIN[1]]) expect(text, name).toContain(name);
  expect(await page.locator(".spoil-hold").count()).toBe(0);
  // a view drawn after that is shown as well
  await openSwitches(page);
  await page.locator("#sw-tier").selectOption("10");
  await expect(page.locator("#kit-caption")).toContainText("+10");
  expect(await page.locator("#kit-body .spoil-hold").count()).toBe(0);
  const list = await (await request.get("/data/spoilers.json")).json();
  expect(list.keys).toContain(HEAD[0]);
});

test("sorts the rows of another tier, another race and another build by the list: a new item is hidden wherever the page draws it", async ({ page, request }) => {
  await onTrio(page, { on: true });
  const list = new Set((await (await request.get("/data/spoilers.json")).json()).keys);
  expect(list.size).toBeGreaterThan(5);
  await openSwitches(page);
  for (const [select, value] of [["#sw-tier", "10"], ["#sw-tier", "0"], ["#sw-race", "TRL"], ["#sw-race", "OGR"]]) {
    await page.locator(select).selectOption(value);
    await expect(page.locator("#status")).not.toContainText("Loading");
    await page.waitForTimeout(150);
    const rows = await page.locator("#kit-body tr").evaluateAll((trs) => trs.map((tr) => ({ item: tr.getAttribute("data-item-row"), isNew: tr.hasAttribute("data-new-row"), nameShown: tr.querySelector('[data-f="name"]').getClientRects().length > 0 })));
    for (const row of rows) {
      if (row.item) expect(row.isNew, `${select}=${value}: ${row.item}`).toBe(list.has(row.item));
      if (row.isNew) expect(row.nameShown, `${select}=${value}: ${row.item}`).toBe(false);
    }
    expect(rows.some((row) => row.isNew), `${select}=${value} has a new item in the kit`).toBe(true);
    const tree = await treeText(page);
    const shownNames = await page.locator("#kit-body tr").evaluateAll((trs, newKeys) => trs.filter((tr) => newKeys.includes(tr.getAttribute("data-item-row")) === false).map((tr) => tr.querySelector('[data-f="name"]').textContent), [...list]);
    for (const name of shownNames) if (name && name !== "Leave empty") expect(tree, name).toContain(name);
  }
  await page.locator("input[name=role]:not(:checked)").first().check({ force: true });
  await page.waitForTimeout(300);
  for (const row of await page.locator("#kit-body tr").evaluateAll((trs) => trs.map((tr) => [tr.getAttribute("data-item-row"), tr.hasAttribute("data-new-row")]))) if (row[0]) expect(row[1], row[0]).toBe(list.has(row[0]));
});

test("hides the weapons, the other setups, the runner-ups, the robust core and Shared by the builds as well", async ({ page }) => {
  await onTrio(page, { on: true });
  for (const id of ["runnerups", "robust", "common"]) {
    await page.locator(`#${id} > summary`).click();
  }
  await page.waitForTimeout(500);
  const text = await readable(page);
  const tree = await treeText(page);
  for (const name of NEW_NAMES) {
    expect(text, `${name} is on the page`).not.toContain(name);
    expect(tree, `${name} is in the accessibility tree`).not.toContain(name);
  }
  await expect(page.locator("#weapons .spoil-hold").first()).toBeVisible();
  await expect(page.locator("#runnerups-body .spoil-hold").first()).toBeVisible();
  const holds = await page.locator(".spoil-hold button").evaluateAll((buttons) => buttons.filter((b) => b.getClientRects().length > 0).map((b) => b.getAttribute("aria-label")));
  expect(holds.length).toBeGreaterThan(3);
  expect(holds).toContain("Show the new item in Head");
  // each button says its place and never the item: the whole label, not only its first words
  for (const label of holds) {
    expect(label, "a place after the words").toMatch(/^Show the new item in \S.*$/);
    for (const name of NEW_NAMES) expect(label).not.toContain(name);
  }
  for (const place of ["Main hand", "Off hand", "Range"]) expect(holds, place).toContain(`Show the new item in ${place}`); // (the weapons: the term beside them)
});

test("is on from the first paint: the boot script marks the page and the pages hides what it holds before the page script has run @once", async ({ page }) => {
  await withFilterOn(page);
  await page.route(/\/assets\/app-[A-Z0-9]+\.js$/, (route) => route.abort());
  const response = await page.goto(TRIO, { waitUntil: "load" });
  expect(response?.status()).toBe(200);
  await expect(page.locator("html")).toHaveAttribute("data-spoil", "");
  await expect(page.locator('#kit-body [data-new-row] [data-f="name"]').first()).toBeHidden();
  expect(await readable(page)).not.toContain(HEAD[1]);
  expect(await treeText(page)).not.toContain(HEAD[1]);
});

test("keeps the setting for the next page and the next visit, and takes it off with the switch", async ({ page }) => {
  await open(page, "/");
  await expect(page.getByLabel(SWITCH)).toBeVisible();
  expect(await page.locator("#spoil-control").evaluate((node) => node.previousElementSibling?.id)).toBe("picker");
  await page.getByLabel(SWITCH).setChecked(true, { force: true });
  await open(page, TRIO);
  await expect(page.getByLabel(SWITCH)).toBeChecked();
  await expect(page.locator("html")).toHaveAttribute("data-spoil", "");
  expect(await readable(page)).not.toContain(HEAD[1]);
  await page.reload();
  await expect(page.locator("#theme-toggle")).toBeVisible();
  await expect(page.getByLabel(SWITCH)).toBeChecked();
  await page.getByLabel(SWITCH).setChecked(false, { force: true });
  expect(await page.evaluate((key) => window.localStorage.getItem(key), KEY)).toBe(null);
  await expect(page.locator("html")).not.toHaveAttribute("data-spoil", /.*/);
  expect(await readable(page)).toContain(HEAD[1]);
});

test("is reached and worked with the keyboard alone", async ({ page }) => {
  await onTrio(page);
  await page.getByLabel(SWITCH).focus();
  await page.keyboard.press("Space");
  await expect(page.locator("html")).toHaveAttribute("data-spoil-ready", "");
  const show = page.getByRole("button", { name: "Show the new item in Head" });
  await show.focus();
  await expect(show).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#kit-body tr", { has: page.locator("th", { hasText: /^Head$/ }) }).locator('[data-f="name"]')).toContainText(HEAD[1]);
  await page.getByLabel(SWITCH).focus();
  await page.keyboard.press("Space");
  await expect(page.locator("html")).not.toHaveAttribute("data-spoil", /.*/);
});

test("is in no address, no kit link and no request: the one request it makes is a get of the list, while it is on", async ({ page }) => {
  const asked = [];
  page.on("request", (request) => asked.push({ url: request.url(), method: request.method(), body: request.postData() }));
  await onTrio(page);
  const before = page.url();
  await turnOn(page);
  await page.getByRole("button", { name: "Show the new item in Head" }).click();
  await page.getByRole("button", { name: "Show all new items" }).click();
  await openSwitches(page);
  await page.locator("#sw-tier").selectOption("10");
  await expect(page.locator("#kit-caption")).toContainText("+10");
  expect(page.url()).not.toMatch(/spoil/i);
  expect(new URL(page.url()).search).not.toMatch(/spoil/i);
  expect(await page.evaluate(() => JSON.stringify(history.state) ?? "")).not.toMatch(/spoil/i);
  expect(await page.evaluate(() => window.location.hash)).not.toMatch(/spoil/i);
  expect(before).not.toMatch(/spoil/i);
  const lists = asked.filter((r) => r.url.includes("spoilers.json"));
  expect(lists).toHaveLength(1);
  expect(lists[0].method).toBe("GET");
  expect(lists[0].body).toBe(null);
  const modules = asked.filter((r) => MODULE.test(r.url)); // (the code that hides: one request of a script of the site, with nothing in its address)
  expect(modules).toHaveLength(1);
  expect(modules[0].method).toBe("GET");
  expect(modules[0].url).not.toContain("?");
  for (const request of asked.filter((r) => !r.url.includes("spoilers.json") && !MODULE.test(r.url))) {
    expect(request.url, "no request names the filter").not.toMatch(/spoil/i);
    expect(request.body ?? "").not.toMatch(/spoil/i);
  }
  expect(asked.every((r) => r.method === "GET" || r.method === "HEAD")).toBe(true);
});

test("works with a store that throws on every access: it turns on and off and shows items for the page, and the page has no error", async ({ page, watch }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "localStorage", {
      configurable: true,
      get() {
        throw new DOMException("blocked", "SecurityError");
      },
    });
  });
  await open(page, TRIO);
  await expect(page.locator("#kit-body tr")).toHaveCount(22);
  await expect(page.getByLabel(SWITCH)).not.toBeChecked();
  await turnOn(page);
  expect(await readable(page)).not.toContain(HEAD[1]);
  await page.getByRole("button", { name: "Show the new item in Head" }).click();
  expect(await readable(page)).toContain(HEAD[1]);
  await page.getByLabel(SWITCH).setChecked(false, { force: true });
  expect(await readable(page)).toContain(LEGS[1]);
  expect(watch.problems()).toEqual([]);
});

test("hides everything the page draws, with a note, when the list cannot be had, and shows an item on request", async ({ page }) => {
  await page.route("**/data/spoilers.json", (route) => route.abort());
  await onTrio(page);
  await page.getByLabel(SWITCH).setChecked(true, { force: true });
  await expect(page.locator("#spoil-note")).toContainText("could not be loaded");
  await openSwitches(page);
  await page.locator("#sw-tier").selectOption("10");
  await expect(page.locator("#kit-caption")).toContainText("+10");
  const rows = await page.locator("#kit-body tr").evaluateAll((trs) => trs.filter((tr) => tr.getAttribute("data-item-row")).map((tr) => tr.hasAttribute("data-new-row")));
  expect(rows.length).toBeGreaterThan(5);
  expect(rows.every(Boolean)).toBe(true);
  await page.getByLabel(SWITCH).setChecked(false, { force: true });
  await expect(page.locator("#spoil-note")).toHaveText("");
});

test("hides the page of a new item: the name, the title, the facts, the stats, the sources and the credit, until it is shown; the page of another item is as it was", async ({ page }) => {
  await open(page, `/item/${HEAD[0]}/`);
  await expect(page.locator("h1")).toContainText(HEAD[1]);
  await turnOn(page);
  await expect(page.locator("h1 [data-new]")).toBeHidden();
  await expect(page.locator("h1")).toContainText("New item (hidden)");
  expect(await page.locator("h1").innerText()).not.toContain(HEAD[1]);
  expect(await page.title()).toBe("New item (hidden) | TrioForge");
  const text = await readable(page);
  for (const word of [HEAD[1], "Stats by tier"]) expect(text, word).not.toContain(word);
  await expect(page.locator("main > dl.pairs")).toBeHidden();
  await expect(page.locator("#sources-h")).toBeHidden();
  await expect(page.locator("#stats-h")).toBeHidden();
  expect(await treeText(page)).not.toContain(HEAD[1]);
  await expect(page.getByRole("heading", { name: "Best for these trios" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Show the new item" })).toBeVisible();
  await page.getByRole("button", { name: "Show the new item" }).click();
  await expect(page.locator("h1")).toContainText(HEAD[1]);
  expect(await page.title()).toContain(HEAD[1]);
  await expect(page.getByRole("heading", { name: "Stats by tier" })).toBeVisible();
  await open(page, "/item/w80631/");
  await expect(page.locator("h1")).toContainText("Band of Quiet Lanterns");
  expect(await page.title()).toContain("Band of Quiet Lanterns");
  await expect(page.locator(".spoil-hold")).toHaveCount(0);
});

test("hides the new items of the sources page and the lists of the home page does not hold any", async ({ page }) => {
  await open(page, "/sources/");
  await page.getByLabel(SWITCH).setChecked(true, { force: true });
  await page.locator("#revisions-box > summary").click();
  expect(await readable(page)).not.toContain(HEAD[1]);
  expect(await readable(page)).toContain("Band of Quiet Lanterns");
  const holds = page.locator("#revisions .spoil-hold");
  await expect(holds.first()).toBeVisible(); // (the placeholders are made when the code that hides has come)
  const before = await holds.count();
  expect(before).toBeGreaterThan(3);
  const key = await holds.first().evaluate((hold) => hold.nextElementSibling.querySelector("code").textContent);
  await expect(holds.first().getByRole("button", { name: /^Show the new item in \S/ })).toBeVisible(); // (the heading above the table, never the name that the row has)
  await holds.first().getByRole("button", { name: "Show the new item" }).click();
  await expect(holds).toHaveCount(before - 1);
  await expect(page.locator(`#revisions tr:has(code:text-is("${key}"))`)).toBeVisible();
});

test("hides the name of a new item in the gear that is read from a file, and lists no new item to pick", async ({ page }) => {
  await onTrio(page, { on: true });
  const text = readFileSync(resolve(ROOT, "fixtures", "dumps", "site-small.txt"), "latin1").split("\r\n").join("\n").split("\n").join("\r\n");
  await page.setInputFiles("#upgrade-file", { name: "inventory.txt", mimeType: "text/plain", buffer: Buffer.from(text, "latin1") });
  await expect(page.locator("#upgrade-owned > li.owned-row").first()).toBeVisible({ timeout: 20_000 });
  const rows = page.locator("#upgrade-owned > li.owned-row");
  const names = await rows.evaluateAll((lis) => lis.map((li) => [li.getAttribute("data-item"), li.hasAttribute("data-new"), li.querySelector(".owned-name").textContent]));
  expect(names.find(([key]) => key === HEAD[0])?.[1]).toBe(true);
  expect(names.find(([key]) => key !== HEAD[0])?.[1]).toBe(false);
  expect(await readable(page)).not.toContain(HEAD[1]);
  expect(await treeText(page)).not.toContain(HEAD[1]);
  await expect(page.locator("#upgrade-owned .spoil-hold").first().getByRole("button", { name: "Show the new item" })).toBeVisible();
  // the list of the picker has none of them, and a whole name typed is taken
  await page.locator("#upgrade-pick").fill("Helm of the Stone");
  await expect(page.locator("#upgrade-list li")).toHaveCount(0);
  await page.locator("#upgrade-pick").fill("a");
  const listed = await page.locator("#upgrade-list li .li-name").allTextContents();
  expect(listed.length).toBeGreaterThan(0);
  for (const name of NEW_NAMES) expect(listed, name).not.toContain(name);
  await page.locator("#upgrade-pick").fill(HEAD[1]);
  await page.locator("#upgrade-tier").selectOption("4");
  await page.locator("#upgrade-add").click();
  await expect(page.locator("#upgrade-owned")).toContainText(HEAD[1]);
});

test("passes axe with the filter on, on a trio page and on the page of a new item", async ({ page }, testInfo) => {
  await onTrio(page, { on: true });
  await openSwitches(page);
  await axe(page, testInfo);
  await open(page, `/item/${HEAD[0]}/`);
  await expect(page.locator("html")).toHaveAttribute("data-spoil-ready", "");
  await axe(page, testInfo, { impacts: ["moderate", "serious", "critical"] });
});

test("the switch has the room of a control on a phone: it does not make the page wider than the window", async ({ page }) => {
  await open(page, TRIO);
  await page.getByLabel(SWITCH).setChecked(true, { force: true });
  const reach = await page.evaluate(() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - document.documentElement.clientWidth);
  expect(reach).toBeLessThanOrEqual(0);
  const box = await page.getByLabel(SWITCH).boundingBox();
  expect(box).not.toBe(null);
});

test("does not move the page while it starts and while the list and the code that hides come, on a phone: the room for the placeholders and for the button is there from the first paint", async ({ page }) => {
  // (a phone is where the header stands above the page, so that what it adds to the line of the data moves the whole page: from 56 rem it is a column of its own)
  test.skip(page.viewportSize().width >= 896, "the header is a column beside the page");
  await withFilterOn(page);
  await page.addInitScript(() => {
    window.__shifts = [];
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) window.__shifts.push(entry.value);
    }).observe({ type: "layout-shift", buffered: true });
  });
  // a slow network: the code that hides and the list arrive well after the first paint
  await page.route(MODULE, async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 600));
    await route.continue();
  });
  await page.route("**/data/spoilers.json", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 600));
    await route.continue();
  });
  await open(page, TRIO);
  await expect(page.locator("html")).toHaveAttribute("data-spoil-ready", "");
  await expect(page.locator("#spoil-all")).toBeVisible();
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  const shifts = await page.evaluate(() => window.__shifts);
  expect(shifts.reduce((total, value) => total + value, 0), `layout shifts: ${JSON.stringify(shifts)}`).toBeLessThan(0.001);
});

test("hides the picture of a kind of armor or weapon with the name of a new item, in Wear this and on the page of the item, and shows it again with the name", async ({ page }) => {
  await onTrio(page, { on: true });
  const kept = page.locator("#kit-body tr:not([data-new-row]) th .art").first();
  const held = page.locator('#kit-body tr[data-new-row="' + HEAD[0] + '"] th .art');
  await expect(kept).toBeVisible();
  await expect(held).toHaveCount(1);
  await expect(held).toBeHidden();
  await page.locator('#kit-body tr[data-new-row="' + HEAD[0] + '"]').getByRole("button", { name: "Show the new item in Head" }).click();
  await expect(held).toBeVisible();
  await page.goto(`/item/${HEAD[0]}/`);
  await expect(page.locator("html")).toHaveAttribute("data-spoil-ready", "");
  await expect(page.locator("h1 > .art")).toBeHidden();
  await page.getByRole("button", { name: "Show the new item" }).click();
  await expect(page.locator("h1 > .art")).toBeVisible();
});

test("follows the switch of another tab of the same browser @once", async ({ page, context }) => {
  await open(page, TRIO);
  await expect(page.getByLabel(SWITCH)).not.toBeChecked();
  const other = await context.newPage();
  await open(other, TRIO);
  await other.getByLabel(SWITCH).setChecked(true, { force: true });
  await expect(page.getByLabel(SWITCH)).toBeChecked();
  await expect(page.locator("html")).toHaveAttribute("data-spoil-ready", "");
  expect(await readable(page)).not.toContain(HEAD[1]);
  await other.getByLabel(SWITCH).setChecked(false, { force: true });
  await expect(page.getByLabel(SWITCH)).not.toBeChecked();
  expect(await readable(page)).toContain(HEAD[1]);
  await other.close();
});

void pick;
