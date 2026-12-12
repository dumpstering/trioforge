// The shipped mode at level 55: a page built from level-55 results talks to a real kit service on the live rules.
//
// Every other browser test, and every page double, is at level 50 (the frozen world of the committed fixtures). The test starts what it needs, by itself, from the live files of the checkout:
//
//   the results      the real precompute on the invented catalog of the site fixture with the live `rules/` and `derived/client/` (pipeline/tests/level55_fixture.py: one narrow run, about 25 seconds, made into
//                    build/remote55-e2e for each run, so they cannot be stale), and what Python's own engine answers for the same questions (`expect.json`)
//   the page         a remote build of the site from those results (a path of the site's own, /v1, which the small server passes on)
//   the service      the real kit service over that catalog and the live rules, on a free port of its own, and the server that serves the build and passes /v1/ on to it
//
// The net must not pass on the wrong world, so the first test asserts the level and the release on both sides (what the page says its kits are for, and what the service says it has), and that the kit of the default
// view that the service answers is worth exactly what the results the page was built from say it is worth; the kit itself is compared place by place only on the views where the results (the tie stage) and the
// plain solve of Python agree on it (`expect.compared[].agree`: chosen as fixtures/site/best-kit.json is, by the generator, from Python alone and not from the service). The other tests are what a visitor does that
// carries meaning at this level: a best kit under changed weights, the value of a kit link, Upgrade with a short gear list, a page of the other level, a refusal.
//
// `TRIOFORGE_REMOTE55_WORLD` points the world at the frozen level-50 root, to show that these tests fail there: `frozen-build` builds the page from the committed level-50 results with the frozen rules, `frozen-service`
// starts the service on the frozen tables, `frozen-both` does both (and the second services of the release and rules tests follow the service). What the tests expect is the live world's in every case; the default (none)
// is the live world. Every test that talks to a service asserts that service's own level (`GET /v1/meta`: levels [55]), so each fails on a service of level 50 whatever its request is; the one that passes in a world of
// a level-50 build is the test that builds a level-50 page of its own on purpose (a page of level 50 against the service of level 55).
//
// Every test is @once (it does not depend on the view); they run in order, on one server and one service.

import { cpSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { encodeKit } from "../pipeline/trioforge/site/static/input/kitcode.js";
import { buildRemote, frozenRoot, serveRemote, startService } from "../scripts/remote-preview.mjs";
import { ACCEPT, FIXTURE, HEADING, LEVEL, endElsewhere, expectPageLevel, expectServiceLevel, fmt, giveGear, helpers, openWeights, readJson, rulesOf, startWorld, stopWorld } from "./remote55-support.mjs";
import { ROOT, TRIO, expect, open, pick, readKit, test } from "./support.mjs";

const WORLD = process.env.TRIOFORGE_REMOTE55_WORLD ?? "";
// (in a world pointed at the frozen root the tests are independent of one another, so that each says how it fails: a failure then restarts the worker, and the results made for the run are kept for it)
test.describe.configure({ mode: WORLD === "" ? "serial" : "default", timeout: 240_000 });

let world = null; // {origin, service, close, dist, folder, expect, items, results, catalog}
let it = null; // the helpers that need the world

test.beforeAll(async () => {
  test.setTimeout(300_000); // (the precompute of the results is about 25 seconds, the build and the start of the service a few more)
  test.skip(!FIXTURE, "the gear and the kits are those of the synthetic fixture");
  // what is expected is always the live world's (Python's answers for level 55); what is built and served is the live world unless the test is told to point it at the frozen level-50 root
  world = await startWorld({ tag: WORLD === "" ? "remote55-e2e" : `remote55-e2e-${WORLD}`, frozenBuild: WORLD === "frozen-build" || WORLD === "frozen-both", frozenService: WORLD === "frozen-service" || WORLD === "frozen-both", keep: WORLD !== "" });
  it = helpers(world);
});

test.afterAll(async () => {
  await stopWorld(world);
});

// ---- the two sides say level 55 ----------------------------------------------------------------------------------------------------------------------

test("the page and the service say level 55, the same release and the same rules, and the service's kit of the default view is worth what the results say @once", async ({ page }) => {
  const live = rulesOf(ROOT);
  const old = rulesOf(frozenRoot(ROOT));
  expect([live.level, old.level], "the live rules are for level 55 and the frozen ones for level 50").toEqual([LEVEL, 50]);
  const { expect: want } = world;
  expect(want.level).toBe(LEVEL);
  // the page: what it says its kits are for, and the release and the rules it was built for
  const main = await open(page, `${world.origin}${TRIO}`).then(() => page.locator("#main"));
  expect(await page.title()).toContain(`level ${LEVEL}`);
  await expect(page.locator(".data-strip")).toContainText(`Level ${LEVEL}`);
  expect(await main.getAttribute("data-release")).toBe(want.data_release);
  expect(await main.getAttribute("data-rules-version")).toBe(live.version);
  // the service: the level, the release and the rules it describes itself with
  const meta = await (await fetch(`${world.service.origin}/v1/meta`)).json();
  expect(meta.levels).toEqual([LEVEL]);
  expect(meta.versions.data_release).toBe(want.data_release);
  expect(meta.versions.rules_version).toBe(live.version);
  expect(meta.versions.rules_version).not.toBe(old.version);
  // the best kit of the default view: its value is exactly the value of the results (the shard row, to the two decimals it keeps), and the kit is compared place by place where the tie stage and the plain solve agree
  const { default: view } = want;
  const asked = want.compared[0];
  expect(asked.view).toEqual(view.view);
  const defaults = readJson(join(world.results, "pal-mnk-ber", "defaults.json"));
  expect(defaults.level).toBe(LEVEL);
  expect(defaults.F).toBe(view.F);
  const answer = await it.ask("/v1/best-kit", asked.request);
  expect(answer.status).toBe(200);
  expect(Math.round(answer.document.value * 100) / 100).toBe(defaults.F);
  expect(Math.round(answer.document.value * 100) / 100).toBe(asked.results.value);
  const agreeing = want.compared.filter((one) => one.agree);
  expect(agreeing.length, "views whose kit the tie stage and the plain solve agree on").toBeGreaterThanOrEqual(3);
  expect(agreeing).toContain(asked);
  for (const one of agreeing) {
    const got = await it.ask("/v1/best-kit", one.request);
    expect(got.status, JSON.stringify(one.view)).toBe(200);
    expect(got.document.kit.map(it.keyOf), JSON.stringify(one.view)).toEqual(one.results.kit);
    expect(Math.round(got.document.value * 100) / 100, JSON.stringify(one.view)).toBe(one.results.value);
    expect(got.document.versions.data_release).toBe(want.data_release);
    expect(got.document.versions.rules_version).toBe(live.version);
  }
  // and the page's published kit of that view is the results' kit
  const published = await readKit(page);
  expect(published.map((row) => row.name)).toEqual(it.namesOf(asked.results.kit));
});

// ---- a slider -----------------------------------------------------------------------------------------------------------------------------------------

test("a slider at x2 gives the best kit that Python's engine gives for those weights, and the page asks the service the question that Python was asked @once", async ({ page }) => {
  await expectServiceLevel(world.service.origin);
  const watched = it.watching(page);
  await open(page, `${world.origin}${TRIO}`);
  await expectPageLevel(page);
  await openWeights(page);
  await pick(page, "w-0-2");
  await expect(page.locator(".engine-consent")).toBeVisible({ timeout: 30_000 });
  await page.locator(ACCEPT).click();
  await expect(page.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
  const { ac2 } = world.expect;
  expect(watched.sent.map((one) => one.path)).toEqual(["/v1/best-kit"]);
  expect(watched.sent[0].body).toEqual(ac2.request);
  const shown = (await readKit(page)).map((row) => row.name);
  expect(shown).toEqual(it.namesOf(ac2.answer.kit));
  const text = (await page.locator("#solve").innerText()).replace(/\s+/g, " ");
  expect(text).toContain(`Kit value ${Math.round(ac2.answer.value).toLocaleString("en-US")}`);
  expect(watched.problems).toEqual([]);
});


// ---- the value of a kit link -------------------------------------------------------------------------------------------------------------------------

const PRIVACY_KIT = "To work this out, the items of this kit are sent to TrioForge's server. They are not stored.";
/** The link of a kit of idents (`w90001@4`, null for an empty place): the payload after `#k=`. */
const linkOf = (kit, level = LEVEL) =>
  encodeKit({ v: 1, trio: "pal-mnk-ber", race: "OGR", level, slots: kit.flatMap((ident, slotIndex) => (ident === null ? [] : [[slotIndex, Number(ident.split("@")[0].slice(1)), Number(ident.split("@")[1])]])) });

/** The list stays empty for `ms`: it is looked at every 250 ms, so a send at any time of the window fails the test when it comes, and once more at the end. */
async function staysEmpty(list, ms, message) {
  const until = Date.now() + ms;
  while (Date.now() < until) {
    expect(list, message).toEqual([]);
    await new Promise((done) => setTimeout(done, 250));
  }
  expect(list, message).toEqual([]);
}

test("a kit link made for level 55 shows the value that Python's engine gives for it, asked of the service after the visitor agrees; a link made for level 50 is not valued here @once", async ({ page }) => {
  await expectServiceLevel(world.service.origin);
  const { kit_value: want } = world.expect;
  // a link made for level 50 (the page's own kit code takes it): the items are listed place by place, the value is not worked out here, and nothing is sent. Its page is opened FIRST and stays open through the whole of the
  // level-55 flow below, and what it has sent is looked at at the true end of the test, so a send at any time of the test (a late one included) is a send
  const old = await page.context().newPage();
  const oldWatch = it.watching(old);
  await open(old, `${world.origin}${TRIO}#k=${linkOf(want.request.kit, 50)}`);
  await expectPageLevel(old);
  await expect(old.locator("#shared-kit-state")).toContainText(`This kit is for level 50, and this page is for level ${LEVEL}, so its value is not worked out here.`, { timeout: 60_000 });
  await expect(old.locator("#shared-kit-table tbody tr")).toHaveCount(22);
  expect(oldWatch.sent, "nothing is sent for the link of level 50 once it is shown").toEqual([]);
  // a link made for level 55
  const watched = it.watching(page);
  await open(page, `${world.origin}${TRIO}#k=${linkOf(want.request.kit)}`);
  await expectPageLevel(page);
  await expect(page.locator("#shared-kit-state")).toContainText(PRIVACY_KIT, { timeout: 60_000 });
  await expect(page.locator("#shared-kit-table tbody tr")).toHaveCount(22);
  await page.waitForTimeout(1000);
  expect(watched.sent, "a kit link sends nothing before the button").toEqual([]);
  await page.locator("#shared-kit-state button").click();
  await expect(page.locator("#shared-kit-value")).toHaveText(/Kit value/, { timeout: 60_000 });
  const shown = (await page.locator("#shared-kit-value").innerText()).replace(/\s+/g, " ");
  expect(shown).toContain(`Kit value ${fmt(want.answer.value)} for`);
  expect(shown).toContain(`at ${want.answer.haste_assumed}% haste`);
  expect(watched.sent.map((one) => one.path)).toEqual(["/v1/kit/value"]);
  expect(watched.sent[0].body).toEqual(want.request);
  expect(watched.problems).toEqual([]);
  // the true end of the test: the link of level 50 has had the whole of the flow above to send something, and has still sent nothing, over one more window as well
  await staysEmpty(oldWatch.sent, 2000, "nothing was sent for the link of level 50, at any time of the test");
  expect(oldWatch.problems).toEqual([]);
});

// ---- Upgrade with a short gear list ------------------------------------------------------------------------------------------------------------------

test("Upgrade with a short gear list streams Equip now and the step that Python's engine gives, from the request Python was asked, and ends where it ends @once", async ({ page }) => {
  await expectServiceLevel(world.service.origin);
  const watched = it.watching(page);
  const { short } = world.expect.upgrade;
  const [equip, step, done] = short.parts;
  expect([equip.type, equip.index, step.type, step.index, done.type, done.stopped]).toEqual(["step", 0, "step", 1, "done", "no-gain"]);
  await open(page, `${world.origin}${TRIO}`);
  await expectPageLevel(page);
  await giveGear(page, short.dump);
  await expect(page.locator(".engine-consent")).toBeVisible({ timeout: 30_000 });
  await page.locator(ACCEPT).click();
  await expect(page.locator("#upgrade-equip")).toBeVisible({ timeout: 90_000 });
  await expect(page.locator("#upgrade-end")).toHaveText(/\S/, { timeout: 150_000 });
  expect(watched.sent.map((one) => one.path)).toEqual(["/v1/upgrade"]);
  const sent = watched.sent[0].body;
  expect({ ...sent, owned: [...sent.owned].sort() }).toEqual({ ...short.request, owned: [...short.request.owned].sort() });
  // Equip now: its value and its items, as Python's engine gives them
  await expect(page.locator("#upgrade-equip-label")).toContainText(`kit value ${fmt(equip.value)}`);
  const worn = await page.locator("#upgrade-equip .owned-name").allInnerTexts();
  expect(worn).toEqual(equip.kit.filter((ident) => ident !== null).map(it.shownName));
  // the step: the item and its gain, and the end of the path
  const results = (await page.locator("#upgrade-results").innerText()).replace(/\s+/g, " ");
  expect(results).toContain(`Get ${it.shownName(step.ident)}`);
  expect(results).toContain(`Gain +${fmt(step.gain_value)} kit value`);
  expect(results).toContain("Nothing more you can add gains anything.");
  // the steps the page shows are the steps of the stream: the one that Python found, as the next step, and none under Then
  expect(await page.locator("#upgrade-next .step").count(), "the steps of the answer: one next step").toBe(1);
  expect(await page.locator("#upgrade-then-list .step").count(), "and no step after it").toBe(0);
  expect(watched.problems).toEqual([]);
});

// ---- a page and a service that are not of one release, one level and one set of rules ---------------------------------------------------------------------

const UPDATED_SOLVE = "Data updated, reload the page to see this answer.";

/** What a page of `origin` does when the visitor moves a slider to x2 and says yes: the bodies it sent to /v1/best-kit, the answers (status, error code, release and rules said), the page, and the kit it showed before. */
async function askedOf(page, origin) {
  const other = await page.context().newPage();
  const watched = it.watching(other);
  const answers = [];
  other.on("response", async (response) => {
    if (new URL(response.url()).pathname !== "/v1/best-kit") return;
    const document = await response.json().catch(() => null);
    answers.push({ status: response.status(), code: document?.error?.code ?? null, release: document?.versions?.data_release ?? null, rules: document?.versions?.rules_version ?? null });
  });
  await open(other, `${origin}${TRIO}`);
  const published = await readKit(other);
  await openWeights(other);
  await pick(other, "w-0-2");
  await other.locator(ACCEPT).click({ timeout: 30_000 });
  await expect(other.locator("#solve")).toContainText(UPDATED_SOLVE, { timeout: 30_000 });
  await expect(other.locator("#solve").getByRole("button", { name: "Reload" })).toBeVisible();
  await expect.poll(() => answers.length, { message: "the response of the best kit was read" }).toBeGreaterThanOrEqual(1); // (read by a handler that waits for the body: it may come after the words on the page)
  return { other, answers, bodies: watched.sent.map((one) => one.body), published };
}

/**
 * A second service over the tables of the world (the live ones, or the frozen level-50 ones when the world is pointed at them: `world.tablesRoot`), and a server that serves the build of the world and passes /v1/ on to it: one
 * with another data release (the date of its catalog: `release` is the date), or the same release under other rules (`rules` is the version: a copy of the `rules/` and `derived/client/` of those tables with another version in
 * its rules file). It follows the world, so that a world that is not level 55 is not the one these tests pass in.
 */
async function elsewhere({ release, rules }) {
  const folder = join(world.folder, `elsewhere-${release ?? "same"}-${rules ?? "same"}`);
  rmSync(folder, { recursive: true, force: true });
  mkdirSync(folder, { recursive: true });
  const catalog = readJson(world.catalog);
  if (release !== undefined) catalog.version = release;
  const catalogPath = join(folder, "catalog.json");
  writeFileSync(catalogPath, JSON.stringify(catalog));
  let tablesRoot = world.tablesRoot; // (empty is the checkout's)
  if (rules !== undefined) {
    const from = world.tablesRoot === "" ? ROOT : world.tablesRoot;
    tablesRoot = join(folder, "root");
    for (const part of [["rules"], ["derived", "client"]]) cpSync(join(from, ...part), join(tablesRoot, ...part), { recursive: true });
    const rulesPath = join(tablesRoot, "rules", "rules.json");
    const document = readJson(rulesPath);
    document.version = rules;
    writeFileSync(rulesPath, JSON.stringify(document));
  }
  // (a copy of the checkout's rules over the invented catalog is the checkout's own rules over it, which the held list does not name: it holds nothing, as the world's service does; a copy of the frozen root keeps its own list)
  const service = await startService({ root: ROOT, catalog: catalogPath, workers: 1, queue: 4, tablesRoot, held: world.tablesRoot === "" ? "none" : "list" });
  try {
    const server = await serveRemote({ dist: world.dist, service: service.origin });
    return { origin: server.origin, service, close: () => endElsewhere({ server, service, folder }) }; // (the service is stopped and the folder removed whatever closing the server does)
  } catch (error) {
    service.stop();
    rmSync(folder, { recursive: true, force: true });
    throw error;
  }
}

test("a page built for level 50 against the service of level 55 is the reload offer: the real service has no data for its level (404), and the kit on the page stays @once", async ({ page }) => {
  await expectServiceLevel(world.service.origin); // (the service is the one of level 55: the page of level 50 is what is not)
  // the page of the level-50 fixture (built with the frozen rules, as remote.spec.mjs builds it) and the service of level 55: the two share the release name (the catalog's date), and not the level or the rules
  const out = join(world.folder, "dist-level-50");
  buildRemote({ root: ROOT, out });
  const server = await serveRemote({ dist: out, service: world.service.origin });
  try {
    const { other, answers, bodies, published } = await askedOf(page, server.origin);
    expect(await other.evaluate(() => document.getElementById("main").dataset.release)).toBe(world.expect.data_release);
    expect(await other.evaluate(() => document.getElementById("main").dataset.rulesVersion)).toBe(rulesOf(frozenRoot(ROOT)).version);
    expect(bodies).toHaveLength(1);
    expect(bodies[0].level).toBe(50);
    expect(bodies[0].expect_release).toBe(world.expect.data_release);
    expect(answers).toEqual([{ status: 404, code: "unknown-level", release: null, rules: null }]);
    expect(await readKit(other)).toEqual(published);
    await expect(other.locator("#status")).toContainText("Data updated, reload the page to see the new data.");
  } finally {
    await server.close();
  }
});

test("a page built for one release, answered by a service of another, is the reload offer: the real service refuses the release (409) and the kit on the page stays @once", async ({ page }) => {
  const newer = await elsewhere({ release: "2031-05-17" });
  try {
    await expectServiceLevel(newer.service.origin);
    const { other, answers, bodies, published } = await askedOf(page, newer.origin);
    expect(answers).toEqual([{ status: 409, code: "release-changed", release: null, rules: null }]);
    expect(bodies).toHaveLength(1);
    expect(bodies[0].level).toBe(LEVEL);
    expect(bodies[0].expect_release, "the request carries the release the page was built for, not the release of the service").toBe(world.expect.data_release);
    expect(await readKit(other)).toEqual(published);
  } finally {
    await newer.close();
  }
});

test("a page and a service that share the name of a release and not the rules: the service answers, and the page does not show the kit, it offers the reload @once", async ({ page }) => {
  const changed = await elsewhere({ rules: "2031-05-18" });
  try {
    await expectServiceLevel(changed.service.origin);
    const { other, answers, bodies, published } = await askedOf(page, changed.origin);
    expect(answers).toEqual([{ status: 200, code: null, release: world.expect.data_release, rules: "2031-05-18" }]);
    expect(bodies[0].expect_release).toBe(world.expect.data_release);
    expect(await other.evaluate(() => document.getElementById("main").dataset.rulesVersion)).toBe(rulesOf(ROOT).version);
    expect(await readKit(other)).toEqual(published);
    await expect(other.locator("#solve h3")).not.toHaveText(HEADING);
  } finally {
    await changed.close();
  }
});

// ---- a refusal ---------------------------------------------------------------------------------------------------------------------------------------

test("a refusal of the real service (a 400) is said in the service's own words, and the published kit stays @once", async ({ page }) => {
  await expectServiceLevel(world.service.origin);
  const other = await page.context().newPage();
  const watched = it.watching(other, { refused: [{ path: "/v1/best-kit", status: 400 }] });
  const refusals = [];
  // the question is made one that the service does not take: weights that are not within what the rules allow
  await other.route("**/v1/best-kit", (route) => route.continue({ postData: JSON.stringify({ ...JSON.parse(route.request().postData() ?? "{}"), weights: { multipliers: { AC: 1e9 } } }) }));
  other.on("response", async (response) => {
    if (new URL(response.url()).pathname === "/v1/best-kit") refusals.push({ status: response.status(), error: (await response.json().catch(() => null))?.error ?? null });
  });
  await open(other, `${world.origin}${TRIO}`);
  const published = await readKit(other);
  await openWeights(other);
  await pick(other, "w-0-2");
  await other.locator(ACCEPT).click({ timeout: 30_000 });
  await expect(other.locator("#solve")).toContainText("The calculation would not take them", { timeout: 30_000 });
  expect(watched.sent[0].body.level, "the page asked for the level it was built for").toBe(LEVEL);
  await expect.poll(() => refusals.length, { message: "the response of the refusal was read" }).toBe(1); // (read by a handler that waits for the body: it may come after the words on the page)
  expect(refusals[0].status).toBe(400);
  expect(refusals[0].error.code).toMatch(/^bad-/);
  await expect(other.locator("#solve")).toContainText(refusals[0].error.message.replace(/\.$/, ""));
  expect(await readKit(other)).toEqual(published);
  expect(watched.sent).toHaveLength(1);
  // (the 400 is a failed response in the browser's own log: that one line, of that request and that status, is not a problem, and nothing else is)
  expect(watched.problems).toEqual([]);
  expect(watched.excused.length, "the one refused request is the only one excused").toBeLessThanOrEqual(1);
});

// ---- a step that costs nothing: the haste rule where the item with the best haste adds no value -----------------------------------------------------------

const HASTE_WORDS = "this build wears the best haste it can";
const RULE = "/rules/#haste.wear_best";

test("a step and the sets that change nothing are said so: with armor class, attack, haste and endurance Off the hoop is worth nothing, and its step reads No change in kit value @once", async ({ page }) => {
  await expectServiceLevel(world.service.origin);
  const watched = it.watching(page);
  const { zero } = world.expect;
  const { upgrade } = zero;
  const [, step] = upgrade.parts;
  expect([step.ident, step.gain, step.gain_value]).toEqual(["w90008@4", "0/1", 0]);
  await open(page, `${world.origin}${TRIO}?p=${zero.priorities}`);
  await expectPageLevel(page);
  await giveGear(page, upgrade.dump);
  await expect(page.locator(".engine-consent")).toBeVisible({ timeout: 30_000 });
  await page.locator(ACCEPT).click();
  await expect(page.locator("#upgrade-equip")).toBeVisible({ timeout: 90_000 });
  await expect(page.locator("#upgrade-end")).toHaveText(/\S/, { timeout: 150_000 });
  // the page asks for the gear under the weights of the priorities in the address, and the request is the one that Python was asked
  const sent = watched.sent.find((one) => one.body.mode === "farm-path").body; // (the priorities of the address make the page ask the best kit for those weights too, which is the first thing it sends)
  expect({ ...sent, owned: [...sent.owned].sort() }).toEqual({ ...upgrade.request, owned: [...upgrade.request.owned].sort() });
  const next = page.locator("#upgrade-next .step");
  await expect(next).toContainText(`Get ${it.shownName(step.ident)}`);
  await expect(next.locator(".step-gain")).toHaveText(`No change in kit value: ${HASTE_WORDS}`);
  await expect(next.locator(".step-gain a")).toHaveAttribute("href", RULE);
  await expect(page.locator("#upgrade-fault")).toBeHidden();
  // the sets that acquire the hoop: a gain of exactly 0 over Equip now
  await page.locator("#upgrade-sets > summary").click();
  await expect(page.locator("#upgrade-sets .set")).toHaveCount(2, { timeout: 150_000 });
  for (const k of ["2", "3"]) {
    const asked = upgrade.sets[k];
    const body = watched.sent.find((one) => one.body.mode === "best-sets" && one.body.k === Number(k)).body;
    expect({ ...body, owned: [...body.owned].sort() }, `the request of the set of ${k}`).toEqual({ ...asked.request, owned: [...asked.request.owned].sort() });
    const shown = asked.parts.find((part) => part.type === "set");
    expect([shown.acquired.map((one) => one.ident), shown.gain]).toEqual([["w90008@4"], "0/1"]);
    const block = page.locator(`#upgrade-sets .set[data-k="${k}"]`);
    await expect(block.locator(".set-gain")).toHaveText(`No change in kit value against Equip now: ${HASTE_WORDS}`);
    await expect(block.locator(".set-gain a")).toHaveAttribute("href", RULE);
    await expect(block.locator("ul.steps > li .step-what"), `the items the set of ${k} acquires, as the page names them`).toHaveText(shown.acquired.map((one) => `Get ${it.shownName(one.ident)}`));
  }
  expect(watched.problems).toEqual([]);
});

// ---- +11: a kit link with an item at +11 ----------------------------------------------------------------------------------------------------------------

/** The highest tier of an item in the world that was built: the `top_tier` of its engine manifest (none is 10). */
const worldTop = () => readJson(join(world.dist, "engine-manifest.json")).top_tier ?? 10;

test("a kit link with an item at +11 opens and is valued by the service, in a world whose top is 11 @once", async ({ page }) => {
  // the live rules say the top is 11 (the Kunark release): the build writes `top_tier` into the engine manifest and the service takes tier 11. A world of 10 (the frozen worlds this spec is pointed at) fails here, as it fails the rest
  expect(worldTop(), "the engine manifest of the built world says the top tier of the live rules").toBe(11);
  await expectServiceLevel(world.service.origin);
  const { kit_value: want } = world.expect;
  const first = want.request.kit.findIndex((ident) => ident !== null);
  const kit = want.request.kit.map((ident, place) => (place === first ? `${ident.split("@")[0]}@11` : ident));
  const itemName = it.nameOf(kit[first].split("@")[0]);
  // the service's own answer for the kit (a world of 11 takes the tier), which the page is to show
  const asked = await it.ask("/v1/kit/value", { ...want.request, kit });
  expect(asked.status, `the service of a world of 11 values a kit with an item at +11: ${JSON.stringify(asked.document).slice(0, 200)}`).toBe(200);
  const watched = it.watching(page);
  await open(page, `${world.origin}${TRIO}#k=${linkOf(kit)}`);
  await expectPageLevel(page);
  // the link opens: the 22 places, the item at +11 among them, and the page does not say it cannot read it
  await expect(page.locator("#shared-kit-table tbody tr")).toHaveCount(22, { timeout: 60_000 });
  await expect(page.locator("#shared-kit-table tbody tr", { hasText: `${itemName} +11` })).toHaveCount(1);
  await expect(page.locator("#shared-kit-state")).toContainText(PRIVACY_KIT, { timeout: 60_000 });
  expect(watched.sent, "a kit link sends nothing before the button").toEqual([]);
  await page.locator("#shared-kit-state button").click();
  await expect(page.locator("#shared-kit-value")).toHaveText(/Kit value/, { timeout: 60_000 });
  expect((await page.locator("#shared-kit-value").innerText()).replace(/\s+/g, " ")).toContain(`Kit value ${fmt(asked.document.value)} for`);
  expect(watched.sent.map((one) => one.path)).toEqual(["/v1/kit/value"]);
  expect(watched.sent[0].body.kit).toEqual(kit);
  expect(watched.problems).toEqual([]);
});

test("the page's top tier is the service's: the engine manifest and GET /v1/meta say 11, the Tier picker of Upgrade offers +0 to +11 @once", async ({ page }) => {
  await expectServiceLevel(world.service.origin);
  expect(worldTop(), "the page's top, from the engine manifest").toBe(11);
  const meta = await (await fetch(`${world.service.origin}/v1/meta`)).json();
  expect(meta.limits.tier, "the service's top, from its limits").toBe(worldTop());
  await open(page, `${world.origin}${TRIO}`);
  await expect(page.locator("#upgrade-tier option")).toHaveText(Array.from({ length: 12 }, (_, tier) => `+${tier}`));
});

test("Upgrade worked out at Fixed +11 says the step into +11 in the words of the rows of a page, with its Void Fragment, from the cost that the service gives @once", async ({ page }) => {
  await expectServiceLevel(world.service.origin);
  expect(worldTop()).toBe(11);
  const { short } = world.expect.upgrade;
  const watched = it.watching(page);
  await open(page, `${world.origin}${TRIO}`);
  await expectPageLevel(page);
  await giveGear(page, short.dump);
  await expect(page.locator(".engine-consent")).toBeVisible({ timeout: 30_000 });
  await page.locator(ACCEPT).click();
  await expect(page.locator("#upgrade-end")).toHaveText(/\S/, { timeout: 150_000 });
  // the tier the additions are worked out at: Fixed at +11 (the choice of the tier chooses the mode)
  await page.locator("#upgrade-mode > summary").click();
  await expect(page.locator("#upgrade-mode-n option")).toHaveText(Array.from({ length: 12 }, (_, n) => `+${n}`)); // (the Tier mode offers every tier to the top of the world)
  await page.selectOption("#upgrade-mode-n", "11");
  await expect(page.locator("#upgrade-mode > summary")).toHaveText("Tier mode: Fixed +11", { timeout: 30_000 });
  await expect(page.locator("#upgrade-next .step-cost")).toContainText("to reach +11", { timeout: 150_000 });
  // the question the page asked for Fixed +11, asked of the service directly: the stream is what the page drew
  const asked = watched.sent.filter((one) => one.path === "/v1/upgrade").map((one) => one.body).find((body) => body.tier_mode?.mode === "fixed" && body.tier_mode?.N === 11);
  expect(asked, "the page asked for Fixed +11").toBeTruthy();
  const answer = await fetch(`${world.service.origin}/v1/upgrade`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(asked) });
  expect(answer.status).toBe(200);
  const text = await answer.text();
  const parts = text.split(/\r?\n/).filter((line) => line.trim() !== "").map((line) => JSON.parse(line));
  const step = parts.find((part) => part.type === "step" && part.index === 1 && part.found !== false);
  expect(step, "the service found a step at Fixed +11").toBeTruthy();
  const tier = Number(step.ident.split("@")[1]);
  expect(tier).toBe(11);
  // what the service counted: the one Void Fragment of the step into +11 (and in no other), and the copies the rest of the experience takes
  expect(step.cost.fragments, JSON.stringify(step.cost)).toBe(1);
  const copies = step.kind === "upgrade" ? step.cost.copies_at_arrival : step.cost.copies_at_arrival + 1; // (an upgrade is the merging alone; another copy is the copy itself and its merging: what the service counts, not the page's own formula)
  const fragment = "Void Fragment"; // (the item of that step: its full name is the name of an item of the catalog, which no file of the fixture may hold, so the page's words are joined here)
  const place = "of the Beyond";
  const words = `${fmt(copies)} ${copies === 1 ? "copy" : "copies"} and one ${fragment} ${place} to reach +11`;
  expect((await page.locator("#upgrade-next .step-cost").innerText()).replace(/\s+/g, " ").trim()).toBe(words);
  expect(words).not.toMatch(/week|raid/);
  expect(watched.problems).toEqual([]);
});
