// The weapons verdict, the caps strip and "Compare the setups" in the answer of the trio page, in a real browser. The page is baked with the block for the view it opens on (above the kit table on a wide window, under it
// on a phone, whose first screen the answer keeps) and no script of the block loads as it starts; the verdict is said again for every view; a button for each other setup chooses it through the page's own setup control;
// the strip is the totals table in a line and a few chips, a regeneration told from the gear alone and the armour class from the softcap and the shield's; the comparison is a view of the same shard with a row for each setup.
//
// A test without @once runs in the four views of playwright.config.mjs (1280 and 360 px wide, light and dark). What the page must say is worked out here from the data file it is made from (support.mjs reads it the
// plain way), never from the page's own code, so the tests run unchanged on the fixture build and on real results.

import { TRIO, axe, expect, fmtInt, fmtSigned, loadShard, open, openAssumptions, openSwitches, readControls, test } from "./support.mjs";

const PHONE = { width: 360, height: 740 };
const AHEAD = { "1h-shield": "a one-hander and shield", "2h": "a two-hander", dw: "dual wield", stick: "a stat stick", ranged: "a bow" };
const LABEL = { "1h-shield": "1H + shield", "2h": "Two-hander", dw: "Dual wield", stick: "Stat stick", ranged: "Bow" };
const PHRASE = { "1h-shield": "1H + shield", "2h": "two-hander", dw: "dual wield", stick: "stat stick", ranged: "bow" };
const roundHalfUp = (value) => Math.floor(value + 0.5);
/** The tenths of a percent by which `best` is ahead of `other`, as the page rounds it. */
const tenths = (best, other) => Math.floor((best / other - 1) * 1000 + 0.5);

const overflow = (page) => page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);

/** The shard the page is made from and the view it shows. */
async function shown(page, request) {
  const evidence = (await page.locator("#main").getAttribute("data-ev")) ?? "wiki";
  const buffs = (await page.locator('input[name="buffs"]:checked').inputValue()) === "own" ? "own" : "group";
  const shard = await loadShard(request, evidence, buffs);
  const controls = await readControls(page);
  return { shard, ...controls };
}

/** What the sentence of the verdict must say of a view, from the shard: the best setup and, for each other, how far it is behind (a gap of less than half a percent, as it shows, is none). */
function expectedVerdict(shard, race, role, tier) {
  const options = shard.setupsFor(role).map((setup) => ({ setup, value: shard.scenario(race, role, tier, setup).value }));
  let best = options[0];
  for (const option of options) if (option.value > best.value) best = option;
  const others = options.filter((option) => option !== best).map((option) => ({ ...option, tenths: tenths(best.value, option.value) }));
  return { best: best.setup, others, tied: others.filter((option) => option.tenths < 5).map((option) => option.setup), count: options.length };
}

/** The words of a setup the line of the weapons says: the items of the hands, as the data names them. */
function handsOf(shard, race, role, tier, setup) {
  const kit = shard.scenario(race, role, tier, setup).kit;
  return [kit[20], kit[21]].filter(Boolean).map((item) => item[1]);
}

const verdictText = (page) => page.locator('#verdict [data-f="verdict"]').textContent();
const weaponsText = (page) => page.locator('#verdict [data-f="verdict-weapons"]').textContent();

test("the verdict is in the answer, above its table on a wide window and under it on a phone, says what the shard says, and passes axe without scrolling the page sideways", async ({ page, request, watch }, testInfo) => {
  await open(page, TRIO);
  const glance = page.locator("#glance");
  await expect(glance).toBeVisible();
  await expect(page.locator("#glance-actions, #caps").first()).toBeAttached();
  const { shard, race, role, tier, setup } = await shown(page, request);
  const want = expectedVerdict(shard, race, role, tier);
  const text = await verdictText(page);
  if (want.count === 1) expect(text).toMatch(/^This build (has one weapon setup: |plays one weapon setup, )/);
  else if (want.tied.length === 0) {
    expect(text.startsWith(`${AHEAD[want.best][0].toUpperCase()}${AHEAD[want.best].slice(1)} is best here`), text).toBe(true);
    for (const other of want.others) expect(text, `${other.setup} is ${other.tenths / 10}% behind`).toContain(`${Math.floor(other.tenths / 10)}.${other.tenths % 10}% ahead of ${AHEAD[other.setup]}`);
    expect(text).toContain("in kit value");
  } else expect(text).toContain("as good as each other here: within half a percent in kit value");
  // the line about the weapons names what the table shows: the items of the hands of the setup shown
  for (const name of handsOf(shard, race, role, tier, setup)) expect(await weaponsText(page), name).toContain(name);
  // in the answer, after its heading, and on the side of the table the screen has room for: above it on a wide window, under it on a phone (whose first screen is the heading and the first row)
  const order = await page.evaluate(() => {
    const box = (selector) => {
      const b = document.querySelector(selector).getBoundingClientRect();
      return { top: b.top + window.scrollY, bottom: b.bottom + window.scrollY };
    };
    return { heading: box("#wear-h"), glance: box("#glance"), kit: box("#kit"), inAnswer: document.querySelector("#glance").parentElement.classList.contains("answer") };
  });
  expect(order.inAnswer).toBe(true);
  expect(order.heading.bottom).toBeLessThanOrEqual(order.glance.top + 1);
  if (page.viewportSize().width <= 600) expect(order.glance.top, "under the table").toBeGreaterThanOrEqual(order.kit.bottom - 1);
  else expect(order.glance.bottom, "above the table").toBeLessThanOrEqual(order.kit.top + 1);
  expect(await overflow(page), "no sideways scroll").toBeLessThanOrEqual(0);
  const box = await glance.boundingBox();
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width, "the block is inside the window").toBeLessThanOrEqual(page.viewportSize().width);
  await axe(page, testInfo);
  expect(watch.problems()).toEqual([]);
});

test("a page that is opened and read loads no script of the block, and the first change of the view loads it once", async ({ page, request, watch }) => {
  const chunks = [];
  page.on("request", (made) => {
    if (/\/assets\/(glance|compare)-[A-Z0-9]+\.js$/.test(made.url())) chunks.push(made.url().replace(/^.*\/assets\//, "").replace(/-[A-Z0-9]+\.js$/, ""));
  });
  await open(page, TRIO);
  await page.waitForTimeout(1_500);
  expect(chunks, "nothing of the block is requested by a page that is opened").toEqual([]);
  const { shard, race, role, tier } = await shown(page, request);
  const roles = shard.roles.filter((one) => one !== role);
  test.skip(roles.length === 0, "the data has one build");
  await openSwitches(page);
  await page.locator(`#role-${roles[0]}`).setChecked(true, { force: true });
  await expect(page.locator('[data-f="v-role"]')).toHaveText(await page.locator(`#role-${roles[0]}`).getAttribute("data-label"));
  await expect.poll(() => chunks.length).toBe(1);
  expect(chunks).toEqual(["glance"]);
  const want = expectedVerdict(shard, race, roles[0], tier);
  if (want.count > 1 && want.tied.length === 0) await expect(page.locator('#verdict [data-f="verdict"]')).toContainText(`${AHEAD[want.best][0].toUpperCase()}${AHEAD[want.best].slice(1)} is best here`);
  expect(watch.problems()).toEqual([]);
});

test("a button for each other setup switches the weapons through the page's own control, and the verdict follows", async ({ page, request, watch }) => {
  await open(page, TRIO);
  const { shard, race, role, tier, setup } = await shown(page, request);
  // the other setups in the order of the page's own control (the radios of the Weapons assumption), the one shown left out
  const offered = await page.locator('input[name="setup"]').evaluateAll((radios) => radios.filter((radio) => !radio.hidden && !radio.disabled).map((radio) => radio.value));
  const others = offered.filter((one) => one !== setup);
  test.skip(others.length === 0, "the default build has one setup");
  expect(offered.slice().sort()).toEqual(shard.setupsFor(role).slice().sort());
  const buttons = page.locator("#glance-actions .setup-switch");
  await expect(buttons).toHaveCount(others.length);
  expect(await buttons.evaluateAll((nodes) => nodes.map((node) => node.getAttribute("data-setup")))).toEqual(others);
  expect(await buttons.allTextContents()).toEqual(others.map((one) => `Show ${PHRASE[one]}`));
  const target = others[0];
  await buttons.first().click();
  await expect(page.locator(`#setup-${target}`)).toBeChecked({ timeout: 10_000 });
  await expect(page.locator('[data-f="v-setup"]')).toHaveText(LABEL[target]);
  expect(new URL(page.url()).searchParams.get("setup")).toBe(target === expectedVerdict(shard, race, role, tier).best ? null : target);
  // the weapons line says what the shard holds for the setup now shown, and the button that was pressed names the setup that was left
  for (const name of handsOf(shard, race, role, tier, target)) await expect(page.locator('#verdict [data-f="verdict-weapons"]')).toContainText(name);
  await expect(page.locator('[data-f="w-setup"]')).toHaveText(LABEL[target]);
  await expect(buttons.first()).toHaveAttribute("data-setup", offered.filter((one) => one !== target)[0]); // (the others again, in the page's order: the shown one is left out)
  await expect(buttons.first()).toBeFocused();
  // and back: the button that names the setup we left
  await page.locator(`#glance-actions .setup-switch[data-setup="${setup}"]`).click();
  await expect(page.locator(`#setup-${setup}`)).toBeChecked();
  await expect(page.locator('[data-f="v-setup"]')).toHaveText(LABEL[setup]);
  expect(watch.problems()).toEqual([]);
});

test("the verdict says its words again for another tier and another build, from the shard", async ({ page, request, watch }) => {
  await open(page, TRIO);
  const { shard, race, role, tier } = await shown(page, request);
  await openSwitches(page);
  const tiers = [...shard.tiers].filter((one) => one !== tier && shard.scenario(race, role, one, shard.setupsFor(role)[0]) !== null);
  test.skip(tiers.length === 0, "the data has one tier");
  await page.locator("#sw-tier").selectOption(String(tiers[0]));
  await expect(page.locator('[data-f="v-tier"]')).toHaveText(`+${tiers[0]}`);
  const want = expectedVerdict(shard, race, role, tiers[0]);
  if (want.count > 1 && want.tied.length === 0) {
    await expect(page.locator('#verdict [data-f="verdict"]')).toContainText(`${AHEAD[want.best][0].toUpperCase()}${AHEAD[want.best].slice(1)} is best here: `);
    for (const other of want.others) await expect(page.locator('#verdict [data-f="verdict"]')).toContainText(`${Math.floor(other.tenths / 10)}.${other.tenths % 10}% ahead of ${AHEAD[other.setup]}`);
  }
  const roles = shard.roles.filter((one) => one !== role);
  if (roles.length > 0) {
    await page.locator(`#role-${roles[0]}`).setChecked(true, { force: true });
    await expect(page.locator('[data-f="v-role"]')).toHaveText(await page.locator(`#role-${roles[0]}`).getAttribute("data-label"));
    const next = expectedVerdict(shard, race, roles[0], tiers[0]);
    const text = await verdictText(page);
    if (next.count === 1) expect(text).toMatch(/^This build (has one weapon setup: |plays one weapon setup, )/);
    else if (next.tied.length > 0) expect(text).toContain("as good as each other");
    else expect(text).toContain(`is best here: `);
  }
  expect(watch.problems()).toEqual([]);
});

// ---- the strip ----------------------------------------------------------------------------------------------------------------------

/** What the totals table says: for each field its figure, its cap's first figure and its rule's address. */
async function readTable(page) {
  return page.evaluate(() => {
    const out = {};
    for (const cell of document.querySelectorAll('#totals [data-f^="t-"]')) {
      const row = cell.closest("tr");
      const tds = row.querySelectorAll("td");
      out[cell.getAttribute("data-f").slice(2)] = {
        value: cell.textContent.trim(),
        cap: (/^\s*(\d[\d,]*%?)/.exec(tds[1].textContent) ?? [])[1] ?? null,
        href: tds[2].querySelector('a[href^="/rules/#"]')?.getAttribute("href") ?? null,
      };
    }
    return out;
  });
}
const num = (text) => Number(text.replace(/[,%]/g, "").replace("−", "-"));
const stateOf = (value, cap) => (value < cap ? "under" : value === cap ? "at" : "over");

/** The armour class and the regenerations of an item's stats, as the data file says them for a tier: the stats are one text for each tier of the file (`stat_tiers`). */
function statsOf(shard, item, tier) {
  const text = item[7]?.[shard.doc.stat_tiers.indexOf(tier)] ?? "";
  const amount = (name) => {
    const found = new RegExp(`(?:^|, )${name} ([+−-]\\d+)(?=,|$)`).exec(text);
    return found === null ? 0 : Number(found[1].replace("+", "").replace("−", "-"));
  };
  return { ac: amount("AC"), hpreg: amount("HP regen"), manareg: amount("Mana regen"), endreg: amount("End regen") };
}

/** What the strip must say of the view from the data alone: the gear's regenerations and the armour class's cap (the softcap, and a shield's armour class where the setup says one is worn). */
function expectedCaps(shard, race, role, tier, setup, softcap) {
  const kit = shard.scenario(race, role, tier, setup).kit;
  const gear = { hpreg: 0, manareg: 0, endreg: 0 };
  for (const item of kit) {
    if (!item) continue;
    const stats = statsOf(shard, item, tier);
    for (const name of Object.keys(gear)) gear[name] += stats[name];
  }
  const off = kit[21] ? statsOf(shard, kit[21], tier).ac : 0;
  const cap = setup === "1h-shield" ? softcap + off : setup === "dw" || setup === "2h" ? softcap : null;
  return { gear, off, cap, softcap };
}

const CHIP_IDS = { Haste: "haste", "Armour class": "ac", Resists: "resist", "HP regen": "hpreg", "Mana regen": "manareg", "Endurance regen": "endreg" };

/** The chips of the strip as a reader sees them: the name, the figure, the state (the class of the item) and the words of the state, the link to the table and the link to the rule. */
const readChips = (page) =>
  page.locator("#caps .caps-list > li").evaluateAll((nodes) =>
    nodes.map((node) => ({
      name: node.querySelector("a > span:first-child > strong").textContent,
      figure: node.querySelector("a > span:first-child > span").textContent,
      state: node.className,
      words: node.querySelector("a > span:last-child > strong").textContent,
      main: node.querySelector("a:first-child").getAttribute("href"),
      rule: node.querySelector("a + a")?.getAttribute("href") ?? null,
      open: node.querySelector(".open-test")?.textContent ?? null,
    })),
  );

test("the strip says the figures and caps of the totals table, the gear's regeneration against its cap and the armour class against the softcap and the shield's, and links the table and the rule of each", async ({ page, request, watch }, testInfo) => {
  await open(page, TRIO);
  const narrow = page.viewportSize().width <= 600;
  if (narrow) {
    await expect(page.locator("#caps-toggle")).toBeVisible();
    await expect(page.locator("#caps .caps-list")).toBeHidden();
    await page.locator("#caps-toggle").click();
    await expect(page.locator("#caps-toggle")).toHaveAttribute("aria-expanded", "true");
  } else {
    await expect(page.locator("#caps-toggle")).toBeHidden();
  }
  await expect(page.locator("#caps .caps-list")).toBeVisible();
  const t = await readTable(page);
  const { shard, race, role, tier, setup } = await shown(page, request);
  const mine = expectedCaps(shard, race, role, tier, setup, num(t.ac.cap));
  const read = await readChips(page);
  expect(read.map((one) => one.name)).toEqual(Object.keys(CHIP_IDS));
  const by = Object.fromEntries(read.map((one) => [CHIP_IDS[one.name], one]));
  const wordsFor = (state, kind) => `${state === "under" ? "Under" : state === "at" ? "At" : "Over"} the ${kind}`;
  expect(by.haste.figure).toBe(`${t.haste.value} of ${t.haste.cap}`);
  expect(by.haste.state).toBe(stateOf(num(t.haste.value), num(t.haste.cap)));
  expect(by.haste.words).toBe(wordsFor(by.haste.state, "cap"));
  // the armour class: held to the softcap and a shield's own armour class where the setup says a shield is worn; where it may be, the chip tells what it can and no more
  if (mine.cap !== null) {
    expect(by.ac.figure).toBe(`${t.ac.value} of ${fmtInt(mine.cap)}`);
    expect(by.ac.state).toBe(stateOf(num(t.ac.value), mine.cap));
    expect(by.ac.words).toBe(wordsFor(by.ac.state, "softcap"));
  } else if (by.ac.state !== "plain") expect(by.ac.state).toBe(num(t.ac.value) < mine.softcap ? "under" : "over");
  // the regenerations: the gear alone against the cap (a buff adds on top of the cap, and is no part of the state)
  for (const id of ["hpreg", "manareg", "endreg"]) {
    expect(by[id].figure, id).toBe(`gear ${fmtInt(mine.gear[id])} of ${t[id].cap}`);
    expect(by[id].state, id).toBe(stateOf(mine.gear[id], num(t[id].cap)));
    expect(by[id].words, id).toBe(wordsFor(by[id].state, "cap"));
  }
  for (const id of ["haste", "ac", "hpreg", "manareg", "endreg"]) {
    expect(by[id].main, id).toBe("#totals");
    expect(by[id].rule, id).toBe(t[id].href);
  }
  const resists = ["mr", "fr", "cr", "dr", "pr"].map((field) => num(t[field].value));
  expect(by.resist.figure).toBe(`${fmtInt(Math.min(...resists))} to ${fmtInt(Math.max(...resists))} of ${t.mr.cap}`);
  expect(by.resist.state).toBe(stateOf(Math.min(...resists), num(t.mr.cap)));
  // the folded line says the state of each group
  const line = await page.locator("#caps-toggle").textContent();
  expect(line).toContain(`haste ${by.haste.state}`);
  if (by.ac.state !== "plain") expect(line).toContain(`AC ${by.ac.state}`);
  expect(line).toContain(`resists ${by.resist.state}`);
  // the link to the table goes to the table, and a cap that is an open test says so
  await page.locator("#caps .caps-list > li a").first().click();
  await expect(page.locator("#totals")).toBeInViewport();
  expect(new URL(page.url()).hash).toBe("#totals");
  if (await page.locator("#totals .open-test").count()) expect(by.hpreg.open ?? by.manareg.open ?? by.endreg.open).toMatch(/^open test /);
  expect(await overflow(page)).toBeLessThanOrEqual(0);
  await axe(page, testInfo);
  expect(watch.problems()).toEqual([]);
});

test("the strip follows the table when the view changes, and says what the gear and the shield make of the new view", async ({ page, request, watch }) => {
  await open(page, TRIO);
  const { shard, race, role, tier } = await shown(page, request);
  const tiers = [...shard.tiers].filter((one) => one !== tier && shard.scenario(race, role, one, shard.setupsFor(role)[0]) !== null);
  test.skip(tiers.length === 0, "the data has one tier");
  await openSwitches(page);
  await page.locator("#sw-tier").selectOption(String(tiers[0]));
  await expect(page.locator('[data-f="v-tier"]')).toHaveText(`+${tiers[0]}`);
  await expect(page.locator("#glance")).not.toHaveAttribute("data-stale", ""); // (the code of the block comes with the first change of the view, and says the strip again for it)
  const t = await readTable(page);
  const chips = Object.fromEntries((await readChips(page)).map((one) => [CHIP_IDS[one.name], one]));
  expect(chips.haste.figure).toBe(`${t.haste.value} of ${t.haste.cap}`);
  const setup = await page.locator('input[name="setup"]:checked').inputValue();
  const mine = expectedCaps(shard, race, role, tiers[0], setup, num(t.ac.cap));
  if (mine.cap !== null) expect(chips.ac.figure).toBe(`${t.ac.value} of ${fmtInt(mine.cap)}`);
  for (const id of ["hpreg", "manareg", "endreg"]) expect(chips[id].figure, id).toBe(`gear ${fmtInt(mine.gear[id])} of ${t[id].cap}`);
  expect(watch.problems()).toEqual([]);
});

// ---- compare the setups --------------------------------------------------------------------------------------------------------------

test("Compare the setups asks for its code and the shard only when it is opened, draws a row for each setup of the build, and switches to one from its row", async ({ page, request, watch }, testInfo) => {
  const chunks = [];
  page.on("request", (made) => {
    if (/\/assets\/(compare|glance)-[A-Z0-9]+\.js$/.test(made.url())) chunks.push(made.url().replace(/^.*\/assets\//, "").replace(/-[A-Z0-9]+\.js$/, ""));
  });
  await open(page, TRIO);
  await page.waitForTimeout(1_200);
  expect(chunks, "the code of the block and of the comparison is not loaded before it is asked for").toEqual([]);
  const { shard, race, role, tier, setup } = await shown(page, request);
  const setups = shard.setupsFor(role);
  test.skip(setups.length < 2, "the default build has one setup");
  const toggle = page.locator("#compare-toggle");
  await expect(toggle).toHaveAccessibleName("Compare the setups");
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await expect(page.locator("#compare")).toBeHidden();
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-expanded", "true");
  const rows = page.locator("#compare tbody tr");
  await expect(rows).toHaveCount(setups.length);
  expect(chunks.sort()).toEqual(["compare", "glance"]);
  // one row for each setup, the page's own first and then by value, with the kit value and the gap to the first as the shard has them
  const values = setups.map((one) => ({ setup: one, value: shard.scenario(race, role, tier, one).value }));
  const first = values.find((one) => one.setup === shard.best(race, role, tier));
  const order = [first, ...[...values].sort((a, b) => b.value - a.value || setups.indexOf(a.setup) - setups.indexOf(b.setup)).filter((one) => one !== first)];
  expect(await rows.evaluateAll((nodes) => nodes.map((node) => node.querySelector("th").textContent))).toEqual(order.map((one) => LABEL[one.setup]));
  for (const [at, one] of order.entries()) {
    const cells = await rows.nth(at).locator("td").allTextContents();
    expect(cells[1], `${one.setup} kit value`).toBe(fmtInt(roundHalfUp(one.value)));
    const behind = Math.floor((1 - one.value / order[0].value) * 1000 + 0.5);
    expect(cells[2], `${one.setup} against the first`).toBe(at === 0 ? "—" : `${fmtSigned(roundHalfUp(one.value - order[0].value))} (${Math.floor(behind / 10)}.${behind % 10}% behind)`);
    expect(cells[3], `${one.setup} haste`).toBe(`${shard.scenario(race, role, tier, one.setup).totals[4]}%`);
  }
  await expect(page.locator("#compare caption")).toContainText(`best first`);
  expect(await overflow(page), "no sideways scroll with the comparison open").toBeLessThanOrEqual(0);
  const box = await page.locator("#compare").boundingBox();
  expect(box.x + box.width).toBeLessThanOrEqual(page.viewportSize().width);
  await axe(page, testInfo);
  // Show chooses another setup through the page's control, and the focus stays in the comparison
  const other = order.find((one) => one.setup !== setup);
  const row = page.locator("#compare tbody tr", { has: page.locator(`th:text-is("${LABEL[other.setup]}")`) });
  await row.getByRole("button", { name: `Show ${PHRASE[other.setup]}` }).click();
  await expect(page.locator(`#setup-${other.setup}`)).toBeChecked();
  await expect(page.locator('[data-f="v-setup"]')).toHaveText(LABEL[other.setup]);
  await expect(page.locator("#compare tbody tr[aria-current='true'] th")).toHaveText(LABEL[other.setup]);
  await expect(page.locator("#compare table"), "the focus does not fall to the page").toBeFocused();
  // closing it hides it, and opening it again asks for nothing more
  await toggle.click();
  await expect(page.locator("#compare")).toBeHidden();
  await toggle.click();
  expect(chunks.sort()).toEqual(["compare", "glance"]);
  expect(watch.problems()).toEqual([]);
});

// ---- a phone ---------------------------------------------------------------------------------------------------------------------------

test.describe("a phone", () => {
  test.use({ viewport: PHONE });

  test("the block is under the kit table, a few lines tall, and nothing is wider than the screen @once", async ({ page, watch }) => {
    await open(page, TRIO);
    const boxes = await page.evaluate(() => {
      const at = (selector) => {
        const node = document.querySelector(selector);
        if (!node || node.hidden) return null;
        const b = node.getBoundingClientRect();
        return { top: b.top + window.scrollY, bottom: b.bottom + window.scrollY, left: b.left, right: b.right, height: b.height };
      };
      return { verdict: at("#verdict"), actions: at("#glance-actions"), glance: at("#glance"), kit: at("#kit"), heading: at("#wear-h"), firstRow: at("#kit-body tr") };
    });
    const festival = (await page.evaluate(() => document.documentElement.hasAttribute("data-season"))) ? 56 : 0; // (in the weeks the header has a row of the festival's buttons more, 56 px at most)
    expect(boxes.firstRow.bottom, "the first row of the answer is still on the first screen").toBeLessThanOrEqual(PHONE.height + festival);
    expect(boxes.glance.top, "the block is directly under the table").toBeGreaterThanOrEqual(boxes.kit.bottom - 1);
    expect(boxes.glance.top - boxes.kit.bottom, "and close to it").toBeLessThanOrEqual(60);
    expect(boxes.glance.height, `the block is ${boxes.glance.height} px tall: the verdict, its buttons and the line of the caps`).toBeLessThanOrEqual(320);
    expect(boxes.glance.right, "inside the screen").toBeLessThanOrEqual(PHONE.width);
    expect(await overflow(page)).toBeLessThanOrEqual(0);
    await page.setViewportSize({ width: 320, height: PHONE.height });
    expect(await overflow(page), "and at 320 px").toBeLessThanOrEqual(0);
    expect(watch.problems()).toEqual([]);
  });

  test("every control of the block is a target of at least 44 px, and the chips are as well when they are open @once", async ({ page }) => {
    await open(page, TRIO);
    await page.locator("#caps-toggle").click();
    await page.locator("#compare-toggle").click().catch(() => {}); // (a page whose default build has one setup has none)
    const small = await page.evaluate(() => {
      const found = [];
      for (const node of document.querySelectorAll("#glance button, #glance .caps-list a")) {
        if (node.closest("[hidden]")) continue;
        const b = node.getBoundingClientRect();
        if (b.width === 0 || b.height === 0) continue;
        if (b.height < 43.5 || b.width < 43.5) found.push(`${node.tagName}.${node.className} ${Math.round(b.width)}x${Math.round(b.height)}`);
      }
      return found;
    });
    expect(small).toEqual([]);
  });

  test("what a phone shows first is the heading of the answer and its first row; the verdict, the caps and the comparison are under the table @once", async ({ page }, testInfo) => {
    await open(page, TRIO);
    const where = await page.evaluate(() => {
      const top = (selector) => Math.round(document.querySelector(selector).getBoundingClientRect().top + window.scrollY);
      const bottom = (selector) => Math.round(document.querySelector(selector).getBoundingClientRect().bottom + window.scrollY);
      return { glance: top("#glance"), heading: top("#wear-h"), firstRow: bottom("#kit-body tr"), kit: bottom("#kit") };
    });
    testInfo.annotations.push({ type: "first-screen", description: `Wear this at ${where.heading}, first row ends at ${where.firstRow}, the table ends at ${where.kit}, the block at ${where.glance}` });
    const festival = (await page.evaluate(() => document.documentElement.hasAttribute("data-season"))) ? 56 : 0; // (in the weeks the header has a row of the festival's buttons more, 56 px at most)
    expect(where.firstRow).toBeLessThanOrEqual(PHONE.height + festival);
    expect(where.glance, "the block is below the first screen").toBeGreaterThan(PHONE.height);
  });
});

// ---- nothing moves when the page opens, and a page with no script is whole ------------------------------------------------------------------

for (const [name, viewport] of [["a phone", PHONE], ["a tablet", { width: 768, height: 1024 }], ["a wide window", { width: 1280, height: 900 }]]) {
  test(`the page does not jump as it opens, on ${name} @once`, async ({ page }) => {
    await page.setViewportSize(viewport);
    await page.addInitScript(() => {
      window.__shifts = [];
      new PerformanceObserver((list) => {
        for (const entry of list.getEntries()) {
          window.__shifts.push({
            value: entry.value,
            nodes: (entry.sources ?? []).map((source) => `${source.node?.nodeName}#${source.node?.id ?? ""}.${source.node?.className ?? ""} in ${source.node?.closest?.("[id]")?.id ?? ""}: ${(source.node?.textContent ?? "").slice(0, 30)}`),
          });
        }
      }).observe({ type: "layout-shift", buffered: true });
    });
    await open(page, TRIO);
    await expect(page.locator("#caps .caps-list > li").first()).toBeAttached(); // (the strip is the page's own: nothing is drawn into it)
    await page.waitForTimeout(800);
    await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    const shifts = await page.evaluate(() => window.__shifts);
    // no layout shift at all, on a phone, a tablet and a wide window alike: the block is the page's own markup, and no script draws into it as the page opens. (What the head of the page does on a wide window by
    // itself, the note of a preview build and the strip with the date of the data, is not the block's and is not counted here: layout.spec.mjs says the same of the parts of the page that it holds.)
    const mine = shifts.filter((one) => !one.nodes.every((node) => /preview-banner|data-strip/.test(node)));
    expect(mine.reduce((total, one) => total + one.value, 0), `layout shifts: ${JSON.stringify(shifts)}`).toBeLessThan(0.001);
    if (viewport.width <= 600) expect(shifts.reduce((total, one) => total + one.value, 0), "and a phone moves nothing at all").toBeLessThan(0.001);
  });
}

test("a page that runs no script still has the verdict and the strip, and none of the buttons that need script @once", async ({ browser, baseURL }) => {
  const context = await browser.newContext({ javaScriptEnabled: false, viewport: { width: 1280, height: 900 }, baseURL });
  const page = await context.newPage();
  await page.goto(TRIO);
  await expect(page.locator("#verdict")).toBeVisible();
  expect((await verdictText(page)).length).toBeGreaterThan(30);
  expect(await weaponsText(page)).toMatch(/^(Showing|The bow is)/);
  await expect(page.locator("#caps .caps-list")).toBeVisible();
  await expect(page.locator("#caps-toggle")).toBeHidden();
  await expect(page.locator("#glance-actions")).toBeHidden();
  await expect(page.locator("#compare")).toBeHidden();
  expect(await overflow(page)).toBeLessThanOrEqual(0);
  // a phone without script keeps its first screen for the answer, as the page always did, with the block under the table
  await page.setViewportSize(PHONE);
  await expect(page.locator("#glance")).toBeVisible();
  await expect(page.locator("#caps .caps-list")).toBeVisible();
  const first = await page.locator("#kit-body tr").first().boundingBox();
  expect(first.y + first.height, "the first row is on the first screen").toBeLessThanOrEqual(PHONE.height);
  await context.close();
});

// ---- the keyboard -----------------------------------------------------------------------------------------------------------------------

test("every control of the block is reached with the keyboard and works with it", async ({ page, request, watch }) => {
  await open(page, TRIO);
  const { shard, role, setup } = await shown(page, request);
  const others = shard.setupsFor(role).filter((one) => one !== setup);
  test.skip(others.length === 0, "the default build has one setup");
  await openSwitches(page);
  await openAssumptions(page);
  const first = page.locator("#glance-actions .setup-switch").first();
  await first.focus();
  await page.keyboard.press("Enter");
  await expect(page.locator(`#setup-${others[0]}`)).toBeChecked();
  await expect(first).toBeFocused();
  // the comparison opens with Enter and its Show button with Space; the strip's line opens too (it is shown on a phone only)
  const toggle = page.locator("#compare-toggle");
  await toggle.focus();
  await page.keyboard.press("Enter");
  await expect(toggle).toHaveAttribute("aria-expanded", "true");
  await expect(page.locator("#compare tbody tr")).toHaveCount(shard.setupsFor(role).length);
  const show = page.locator("#compare tbody tr button").first();
  await show.focus();
  await page.keyboard.press("Space");
  await expect(page.locator("#compare tbody tr[aria-current='true']")).toHaveCount(1);
  await expect(page.locator("#compare table")).toBeFocused();
  if (await page.locator("#caps-toggle").isVisible()) {
    await page.locator("#caps-toggle").focus();
    await page.keyboard.press("Enter");
    await expect(page.locator("#caps-toggle")).toHaveAttribute("aria-expanded", "true");
  }
  expect(watch.problems()).toEqual([]);
});

// ---- the sentence of the verdict where the weapons are chosen ------------------------------------------------------------------------------

/** The Weapons choice, open: the Change panel, the Assumptions in it and the Weapons assumption (a phone has them folded). */
async function openWeaponsChoice(page) {
  await openSwitches(page);
  await openAssumptions(page);
  const weapons = page.locator("details#assume-weapons");
  if (!(await weapons.evaluate((node) => node.open))) await weapons.locator("> summary").click();
  await expect(weapons).toHaveJSProperty("open", true);
}

test("on a phone the sentence of the verdict is in the Change panel, under the name of the Weapons choice, in the block's own words, and follows the view @once", async ({ page, request, watch }) => {
  await page.setViewportSize(PHONE);
  await open(page, TRIO);
  const mirror = page.locator("#assume-weapons .verdict-mirror");
  // closed, the panel has no height on the first screen (tests-e2e/trio.spec.mjs holds the heading and the first row to it)
  await expect(mirror).toBeHidden();
  await openWeaponsChoice(page);
  await expect(mirror).toBeVisible();
  expect(await mirror.evaluate((node) => node.previousElementSibling?.tagName)).toBe("LEGEND");
  await expect(mirror).toHaveText(await verdictText(page)); // (the default view)
  expect((await mirror.textContent()).length).toBeGreaterThan(30);
  // a chosen setup, and another build: the words are the block's, in the same breath
  const { shard, role, setup } = await shown(page, request);
  const others = shard.setupsFor(role).filter((one) => one !== setup);
  if (others.length > 0) {
    await page.locator(`#setup-${others[0]}`).setChecked(true, { force: true });
    await expect(page.locator('[data-f="v-setup"]')).toHaveText(LABEL[others[0]]);
    await expect.poll(async () => (await mirror.textContent()) === (await verdictText(page))).toBe(true);
  }
  const roles = shard.roles.filter((one) => one !== role);
  if (roles.length > 0) {
    const before = await verdictText(page);
    await page.locator(`#role-${roles[0]}`).setChecked(true, { force: true });
    await expect(page.locator('[data-f="v-role"]')).toHaveText(await page.locator(`#role-${roles[0]}`).getAttribute("data-label"));
    await expect.poll(async () => (await mirror.textContent()) === (await verdictText(page)) && (await verdictText(page)) !== before).toBe(true);
  }
  expect(await overflow(page)).toBeLessThanOrEqual(0);
  expect(watch.problems()).toEqual([]);
});

test("on a wide window the sentence is in the block alone: the one in the Change panel is not shown @once", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page, TRIO);
  await expect(page.locator("#verdict")).toBeVisible();
  const mirror = page.locator("#assume-weapons .verdict-mirror");
  await expect(mirror).toHaveCSS("display", "none");
  await openAssumptions(page);
  const weapons = page.locator("details#assume-weapons");
  if (!(await weapons.evaluate((node) => node.open))) await weapons.locator("> summary").click();
  await expect(weapons).toHaveJSProperty("open", true);
  await expect(mirror).toBeHidden(); // (open, and still not shown: the words are in the block above the table)
});
