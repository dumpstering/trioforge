// What the browser tests of the shipped mode at level 55 share (tests-e2e/remote55.spec.mjs and tests-e2e/remote55-haste.spec.mjs): the world they run in, and the few helpers they use.
//
// A world is made from the live files of the checkout, by the test, for each run: the real precompute on the invented catalog (or on its variant, which has one invented earring more: pipeline/tests/level55_fixture.py),
// a remote build of the site from those results, the real kit service over that catalog and the live rules, and the small server that serves the build and passes /v1/ on to the service. Nothing is committed, and nothing is
// shared between two specs: each makes the world it needs, in a folder of its own under build/, on ports that are free when it starts.

import { readFileSync, rmSync } from "node:fs";
import { join, resolve } from "node:path";
import { buildRemote, frozenRoot, level55Made, makeLevel55, serveRemote, startService } from "../scripts/remote-preview.mjs";
import { ROOT, expect, openSwitches, unknownToTheTestBrowser } from "./support.mjs";

export const LEVEL = 55;
export const HEADING = "Solved for your settings";
export const ACCEPT = '.engine-consent [data-action="accept"]';
export const FIXTURE = !process.env.TRIOFORGE_RESULTS;
export const readJson = (path) => JSON.parse(readFileSync(path, "utf8"));
/** The rules document of a root and what it says of the level and of its own version. */
export const rulesOf = (root) => {
  const document = readJson(join(root, "rules", "rules.json"));
  return { version: document.version, level: document.rules.find((rule) => rule.id === "level.current").value };
};
/** A number as the page writes a value or a gain: rounded half up, thousands separated. */
export const fmt = (number) => Math.round(number).toLocaleString("en-US");

/**
 * Make the world and start it: `{origin, service, close, dist, folder, expect, items, results, catalog, tablesRoot}` (`tablesRoot` is what the service reads its rules and client tables from: empty is the checkout's). `tag` names its folder under build/. `frozenBuild` builds the page from the committed level-50 results with the frozen
 * rules instead, and `frozenService` starts the service on the frozen tables (to show that the tests fail when the world is not level 55); what is expected is the live world's whatever they say. `keep` takes the results made
 * by an earlier start of the same tag, when there are any (a world of which every test is a run of its own).
 */
export async function startWorld({ tag, variant = false, frozenBuild = false, frozenService = false, keep = false }) {
  const folder = join(ROOT, "build", tag);
  const kept = keep && level55Made(folder, { root: ROOT, variant }); // (a folder that was not made whole, or whose mark says it is not this level, variant, rules and release, is made again, never reused)
  if (!kept) rmSync(folder, { recursive: true, force: true });
  const out = join(folder, "dist");
  rmSync(out, { recursive: true, force: true });
  const made = kept ? { results: join(folder, "results"), catalog: join(folder, "catalog.json"), expect: join(folder, "expect.json"), sources: join(folder, "sources-manifest.json") } : makeLevel55({ root: ROOT, folder, variant });
  const results = frozenBuild ? resolve(ROOT, "fixtures", "site", "results") : made.results;
  if (frozenBuild) buildRemote({ root: ROOT, results, out });
  else buildRemote({ root: ROOT, results, out, noItemCatalog: true, sourcesManifest: made.sources });
  const tablesRoot = frozenService ? frozenRoot(ROOT) : ""; // (the root of the rules and the client tables the service reads: none is the checkout's)
  const service = await startService({ root: ROOT, catalog: made.catalog, workers: 1, queue: 4, tablesRoot });
  let server = null;
  try {
    server = await serveRemote({ dist: out, service: service.origin });
    return { expect: readJson(made.expect), origin: server.origin, service, close: server.close, dist: out, folder, results, catalog: made.catalog, tablesRoot, items: readJson(join(results, "items.json")) };
  } catch (error) {
    // (what failed may be the start of the server or what is read after it started: the server that did start is closed, and the service is stopped whatever happens to the closing)
    try {
      await server?.close?.();
    } finally {
      service.stop();
    }
    throw error;
  }
}

/** End what `startWorld` started (the server and the service, by their ids): the service is stopped even when the server cannot be closed. */
export async function stopWorld(world) {
  try {
    await world?.close?.();
  } finally {
    world?.service?.stop();
  }
}

/**
 * End a second server and service that a test started over a folder of its own, and remove the folder: the service is stopped and the folder is removed whatever closing the server does (when it fails, the failure is
 * raised once the service is stopped and the folder gone). `server` is `{close}`, `service` is `{stop}`.
 */
export async function endElsewhere({ server, service, folder }) {
  try {
    await server.close();
  } finally {
    try {
      service.stop();
    } finally {
      rmSync(folder, { recursive: true, force: true });
    }
  }
}

/**
 * The service at `origin` says it answers for level 55 and for no other (`GET /v1/meta`, `levels`). What the page says of its own level is not enough: a service of another level answers some requests (the ones it refuses
 * for their own sake, a release it does not have) before it looks at the level, so a test that talks to a service asserts the level of that service itself.
 */
export async function expectServiceLevel(origin) {
  const answer = await fetch(`${origin}/v1/meta`);
  expect(answer.status, `GET ${origin}/v1/meta`).toBe(200);
  expect((await answer.json()).levels, `the service at ${origin} answers for level ${LEVEL}`).toEqual([LEVEL]);
}

/**
 * The page in front of the test says it is for level 55 (its title and the data strip, as the first test asserts them), before anything is done on it. A page of another level fails here, in a few seconds, with the
 * words of its own level, and not when a wait of a minute runs out on something it never shows.
 */
export async function expectPageLevel(page) {
  expect(await page.title(), "what the page's title says its level is").toContain(`level ${LEVEL}`);
  await expect(page.locator(".data-strip"), "what the page's data strip says its level is").toContainText(`Level ${LEVEL}`);
}

/** The helpers that need the world: the name of an item by its key, the answer of the service asked directly, a watch on a page, and an item of an answer as the page writes it in Upgrade. */
export function helpers(world) {
  const nameOf = (key) => world.items.items.find((record) => (record.key ?? `w${record.id}`) === key)?.name ?? null;
  return {
    nameOf,
    /** The names of the places of a kit of keys (or idents), which is what the table of the page shows. */
    namesOf: (kit) => kit.map((ident) => (ident === null ? null : nameOf(ident.split("@")[0]))),
    keyOf: (ident) => (ident === null ? null : ident.split("@")[0]),
    /** The name of an item of an answer as the page writes it in Upgrade: the name, and `+tier` when the tier is not 0. */
    shownName: (ident) => `${nameOf(ident.split("@")[0])}${Number(ident.split("@")[1]) > 0 ? ` +${ident.split("@")[1]}` : ""}`,
    /** The answer of the service to a request, asked directly (no page). */
    ask: async (path, body) => {
      const answer = await fetch(`${world.service.origin}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
      return { status: answer.status, document: await answer.json() };
    },
    /**
     * What a page of the build says and sends: the problems (a console error, a failed or refused request, a request to another origin), and the bodies that left for the service, with their path. `refused` lists the
     * requests that the test makes the service refuse (`{path, status}`): the browser logs a failed response as a console error, and only a line about such a request, by its path and its status, is not a problem; it is
     * kept in `excused` so that a test can say how many there were.
     */
    watching: (page, { refused = [] } = {}) => {
      const problems = [];
      const excused = [];
      const sent = [];
      page.on("console", (message) => {
        if (!((message.type() === "error" || message.type() === "warning") && !unknownToTheTestBrowser(message.text()))) return;
        const where = message.location()?.url ? new URL(message.location().url).pathname : null;
        if (refused.some((one) => one.path === where && message.text().includes(`status of ${one.status}`))) excused.push(`console: ${message.text()}`);
        else problems.push(`console: ${message.text()}`);
      });
      page.on("pageerror", (error) => problems.push(`pageerror: ${error.message}`));
      page.on("requestfailed", (request) => {
        const how = request.failure()?.errorText ?? "";
        if (!(new URL(request.url()).pathname === "/v1/upgrade" && how === "net::ERR_ABORTED")) problems.push(`requestfailed: ${request.method()} ${request.url()} ${how}`.trim());
      });
      page.on("request", (request) => {
        const path = new URL(request.url()).pathname;
        if (path.startsWith("/v1/") && request.method() === "POST") sent.push({ path, body: JSON.parse(request.postData() ?? "{}") });
        if (new URL(request.url()).origin !== world.origin && !request.url().startsWith("data:")) problems.push(`foreign: ${request.url()}`);
      });
      return { problems, excused, sent };
    },
  };
}

/** Drop a gear file (its text) on the Upgrade section of a page. */
export async function giveGear(page, text) {
  const transfer = await page.evaluateHandle(
    ([content, fileName]) => {
      const data = new DataTransfer();
      data.items.add(new File([content], fileName, { type: "text/plain" }));
      return data;
    },
    [text, "gear-inventory.txt"],
  );
  for (const type of ["dragenter", "dragover", "drop"]) await page.dispatchEvent("#upgrade-drop", type, { dataTransfer: transfer });
}

/** The weights assumption open, the way a visitor does it. */
export async function openWeights(page) {
  await openSwitches(page);
  await page.locator("#assume-weights > summary").click();
  await expect(page.locator("#assume-weights input[type=radio]")).toHaveCount(15);
}
