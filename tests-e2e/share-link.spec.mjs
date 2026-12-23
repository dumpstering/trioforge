// A shared kit keeps the view it was shared from, in a real browser (Chromium), served by `wrangler pages dev` with the production headers.
//
// A link that held the kit and nothing of the page's view opened on the page's default race, build and tier, whatever the sharer was looking at. The Share button now writes the switches of the
// view the page shows in front of #k=; a page opened from the link shows the same race, the same build and the same tier, and the same kit, place by place. Nothing else of the page's
// address goes into the link: not a part of the query that is somebody else's, not the fragment. The test goes round once through the Share button of the panel of a shared kit (which makes its link
// from the kit it decoded, as the one of Equip now does from the kit it shows), with no optimizer.

import { encodeKit } from "../pipeline/trioforge/site/static/input/kitcode.js";
import { TRIO, expect, open, readControls, test } from "./support.mjs";

const FIXTURE = !process.env.TRIOFORGE_RESULTS;
/** A kit of the site fixture's invented items; real results do not know them, and show a placeholder in each place (the page's own words), which is as good for what is held here: the same places in the same order. */
const SLOTS = FIXTURE ? [[0, 90001, 4], [1, 90006, 4], [2, 90007, 4], [4, 90011, 4], [6, 90016, 4], [10, 90023, 4], [13, 90029, 10], [14, 90030, 4], [20, 80923, 4], [21, 80113, 0]] : [[0, 2000000001, 4], [5, 2000000002, 0]];
const PAYLOAD = encodeKit({ v: 1, trio: "pal-mnk-ber", race: "OGR", level: 50, slots: SLOTS });
/** The view of the sharer: not the page's default (the Ogre, the Tank and the tier the page opens on), in a form every build of the trio has. */
const VIEW = { race: "TRL", role: "melee", tier: "0" };

/** Record what is copied to the clipboard (the real call is made too). */
function recordClipboard(page) {
  return page.addInitScript(() => {
    window.__tfCopied = [];
    const clipboard = navigator.clipboard;
    if (!clipboard || typeof clipboard.writeText !== "function") return;
    const write = clipboard.writeText.bind(clipboard);
    clipboard.writeText = (text) => {
      window.__tfCopied.push(text);
      return write(text);
    };
  });
}
const copied = (page) => page.evaluate(() => window.__tfCopied);
/** The shared kit as a visitor reads it: for each place, its label and what the kit wears there. */
const sharedRows = (page) =>
  page.$$eval("#shared-kit-table tbody tr", (rows) => rows.map((row) => [row.querySelector("th").textContent, row.querySelector(".owned-name")?.textContent ?? row.querySelector(".muted").textContent]));

async function shareFrom(page, address) {
  await open(page, address);
  await expect(page.locator("#shared-kit-table tbody tr")).toHaveCount(22, { timeout: 30_000 });
  await page.locator("#shared-kit-share-button").click();
  await expect(page.locator("#shared-kit-share-result")).toHaveText(/^Link copied/);
  const links = await copied(page);
  expect(links, "one copy, on the click").toHaveLength(1);
  return links[0];
}

test("a kit shared from a view is opened on that view: the race, the build and the tier come with the link, and the same kit @once", async ({ page, watch }) => {
  test.setTimeout(120_000);
  await page.context().grantPermissions(["clipboard-write"]);
  await recordClipboard(page);
  const query = new URLSearchParams({ ...VIEW, utm_source: "somewhere" });
  const link = await shareFrom(page, `${TRIO}?${query}#k=${PAYLOAD}`);
  const shared = new URL(link, page.url());
  expect(shared.origin).toBe(new URL(page.url()).origin);
  expect(shared.pathname).toBe(TRIO);
  expect(Object.fromEntries(shared.searchParams), "the switches of the view (the buffs too, which the page writes with them), and not the campaign tag that was in the address").toEqual({ ...VIEW, buffs: "own" });
  expect(shared.hash).toBe(`#k=${PAYLOAD}`);
  expect(await readControls(page)).toMatchObject({ race: VIEW.race, role: VIEW.role, tier: Number(VIEW.tier) });
  const sharer = await sharedRows(page);
  expect(watch.problems()).toEqual([]);

  // the link, opened in a page of its own
  const other = await page.context().newPage();
  const trouble = [];
  other.on("pageerror", (error) => trouble.push(error.message));
  other.on("console", (message) => ["error", "warning"].includes(message.type()) && !/Permissions-Policy/.test(message.text()) && trouble.push(message.text()));
  await other.goto(link);
  await expect(other.locator("#shared-kit-table tbody tr")).toHaveCount(22, { timeout: 30_000 });
  expect(await other.evaluate(() => ({ race: document.querySelector("#sw-race").value, role: document.querySelector('input[name="role"]:checked')?.value, tier: document.querySelector("#sw-tier").value }))).toEqual(VIEW);
  expect(await sharedRows(other), "the same kit, place by place").toEqual(sharer);
  const after = new URL(other.url());
  expect(Object.fromEntries(after.searchParams), "the view stays in the address").toMatchObject(VIEW);
  expect(after.hash, "the kit does not").toBe("");
  expect(await other.evaluate(() => history.state)).toEqual({ k: PAYLOAD });
  expect(trouble).toEqual([]);
  await other.close();
});

test("a kit shared from the view the page was made with has no query: the link is the page's address and the kit @once", async ({ page, watch }) => {
  test.setTimeout(120_000);
  await page.context().grantPermissions(["clipboard-write"]);
  await recordClipboard(page);
  const link = await shareFrom(page, `${TRIO}#k=${PAYLOAD}`);
  const shared = new URL(link, page.url());
  expect(shared.search).toBe("");
  expect(shared.pathname + shared.hash).toBe(`${TRIO}#k=${PAYLOAD}`);
  expect(watch.problems()).toEqual([]);
});
