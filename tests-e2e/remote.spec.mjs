// A remote build of the fixture site in a real browser (Chromium), against the real kit service: the page asks the Python service for what the optimizer in the browser answers in the default build, and
// the text the visitor reads is compared with the default build's on the same steps.
//
// The test starts what it needs, by itself: the site built with `--engine remote` (into build/dist-remote-e2e), the kit service on a free port over the invented catalog of the fixture (the catalog its
// pages were made from), and a server that serves the build and passes /v1/ on to the service (scripts/remote-preview.mjs), on a free port too. The default build is the one the browser tests serve at
// the base address. No preview of the other tests is touched, and the processes that are started are ended by their ids.
//
// What differs in the text a visitor reads is named, in one list (LEGIT): the question before the first answer for the visitor's own gear and the lines of the About page, the lines that say where the work
// is done, and the mark the build writes on a trio page. Everything else is compared word for word.
//
// Every test is @once (it does not depend on the view; the ones that are about the phone set the size of the window themselves); they run in order, on one server and one service.

import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join, resolve } from "node:path";
import { encodeKit } from "../pipeline/trioforge/site/static/input/kitcode.js";
import { buildRemote, frozenRoot, serveRemote, startService, writeFixtureCatalog } from "../scripts/remote-preview.mjs";
import { ROOT, TRIO, expect, open, openSwitches, pick, queryOf, readKit, test, unknownToTheTestBrowser } from "./support.mjs";

test.describe.configure({ mode: "serial", timeout: 240_000 });

const REAL_RESULTS = "the gear and the kits are those of the synthetic fixture";
const FIXTURE = !process.env.TRIOFORGE_RESULTS;
const PRIVACY = "To work this out, the items and counts you enter are sent to TrioForge's server. They are not stored.";
const PRIVACY_KIT = "To work this out, the items of this kit are sent to TrioForge's server. They are not stored.";
/** The words that differ on purpose between the two builds, as the page says them. */
const WORDING = {
  default: { title: "Load the optimizer?", text: "Working out an answer for your own gear needs the optimizer. It downloads once and runs on this device. Nothing about your gear leaves this page." },
  remote: { title: "Work this out on the server?", text: `Working out an answer for your own gear needs TrioForge's server. ${PRIVACY}` },
};
/**
 * The sentences a visitor reads that differ between the two builds on purpose, [the default build's, a remote build's]: the one list of every line that is not the same. A remote build says that the
 * work is done on the server where the default build says that it is done in the browser, and what is sent. Text of a remote build is put back into the default build's words with this list before it is compared.
 */
const LEGIT = [
  ["this page works out its value.", "TrioForge's server works out its value."], // the lead of the panel of a shared kit
  ["Your file is read in this browser and is never uploaded.", "Your file is read in this browser and is never uploaded; only the items and counts are sent, when you ask for an answer."], // the lead of the Upgrade section
  ["Nothing is sent.", "They are sent only when you ask for an answer."], // the Remember box
  ["re-solved in your browser", "re-solved on TrioForge's server"], // the note under a choice of priorities
  ["Choosing one works the kit out in your browser.", "Choosing one works the kit out on TrioForge's server."], // the line under the select of the backstab weapon
  ["The optimizer would not take", "The calculation would not take"], // the faults of a request that was refused, and of a reply that was not what was expected
  ["After you agree to load the optimizer", "After you agree to send your items and counts to the server"], // the About page: the flag of the question
  ["None of it is sent anywhere by the site, except the request for the file of your trio that is said above.", "It is sent only when you ask for a calculation: the items and counts then go to TrioForge's server and are not stored there."], // the About page: what is sent
  ["TrioForge has no analytics. It sets no cookies, loads nothing from other sites and sends no information about you anywhere.", `TrioForge has no analytics. It sets no cookies and loads nothing from other sites. An answer for your own gear or your own settings is worked out on TrioForge's server, not in your browser, and the page asks before the first one. ${PRIVACY}`], // the About page: privacy
];
/** A remote build's text, put back into the default build's words where the two differ on purpose (LEGIT). */
const alike = (text) => LEGIT.reduce((said, [theirs, ours]) => said.split(ours).join(theirs), text);
const ACCEPT = '.engine-consent [data-action="accept"]';
const HEADING = "Solved for your settings";
const SHARED_SLOTS = [[0, 90001, 4], [1, 90006, 4], [2, 90007, 4], [4, 90011, 4], [6, 90016, 4], [10, 90023, 4], [13, 90029, 10], [14, 90030, 4], [20, 80923, 4], [21, 80113, 0]];
const sharedPayload = () => encodeKit({ v: 1, trio: "pal-mnk-ber", race: "OGR", level: 50, slots: SHARED_SLOTS });
const dump = (name) => readFileSync(resolve(ROOT, "fixtures", "dumps", `${name}.txt`), "latin1").split("\r\n").join("\n").split("\n").join("\r\n");
const PHONE = { width: 360, height: 740 };
const DESKTOP = { width: 1280, height: 900 };

let remote = null; // {origin, service, close, dist, catalog, release, rules}
const traffic = { remote: [], default: [] };
/**
 * Every body that a page of the remote build sent to the service in these tests, with the path, and how many copies of the list of files of another release its client was served (`served()`): the traffic that the
 * last test holds to the release the pages were built for.
 */
const leaving = [];

test.beforeAll(async ({ browser }) => {
  test.skip(!FIXTURE, REAL_RESULTS);
  const out = join(ROOT, "build", "dist-remote-e2e");
  const catalog = writeFixtureCatalog({ root: ROOT, folder: join(ROOT, "build", "remote-e2e") });
  buildRemote({ root: ROOT, out });
  const service = await startService({ root: ROOT, catalog, workers: 1, queue: 4, tablesRoot: frozenRoot(ROOT) });
  try {
    const server = await serveRemote({ dist: out, service: service.origin });
    const page = readFileSync(join(out, "trio", "pal-mnk-ber", "index.html"), "utf8");
    const stamp = (name) => new RegExp(`<main[^>]* data-${name}="([^"]+)"`).exec(page)?.[1] ?? null;
    remote = { origin: server.origin, service, close: server.close, dist: out, catalog, release: stamp("release"), rules: stamp("rules-version") };
  } catch (error) {
    service.stop();
    throw error;
  }
  void browser;
});

test.afterAll(async () => {
  await remote?.close();
  remote?.service.stop();
});

/** The release the list of the site's files names when the remote client asks for it: nobody's in these tests (not the page's, not the release of any service started here). */
const NEXT_RELEASE = "data-2099-01-01";
/** The code of the remote client and of the remote evaluator, as a remote build names the files (each holds its own copy of the transport, which reads the list for the address of the service). */
const CLIENT_CODE = /\/assets\/engine\/(?:client|kitvalue)-[A-Z0-9]+\.js/;

/**
 * When the code of the remote client (or of the remote evaluator) reads the list of the site's files (/engine-manifest.json) for the address of the service, the list names ANOTHER release than the page's own: a copy of
 * the list with only the release changed, the address of the service kept. It stands for a release that went out after the page found the code by the list (the page's own readers of the list read it for that, and refuse
 * a list of another release with the reload notice, so they are served the list as it is) and before the first call of the service. A client that sent the release of the list, and not the one its page was built for, would
 * send NEXT_RELEASE, and every test that looks at what a page sent, or at what it was answered, sees it. The read is told from the page's own by the code that made it (the script files of the call stack, which a
 * header carries to the route: a request has no other mark of who made it). It returns `served()`, the number of copies that were served to the client of this page: a test that depends on the copy asserts that it
 * was served at least once, because a read of the client that is not told from the page's own (a change of the names of its files, of the way it is bundled, or of the moment it asks) is served the list as it is, and
 * every test that looks at what the client sent then passes without the fault it is there to catch.
 */
async function newerListWhenTheClientReadsIt(page) {
  await page.addInitScript((source) => {
    const native = window.fetch;
    window.fetch = function (input, init) {
      if (new URL(typeof input === "string" ? input : (input.url ?? String(input)), location.href).pathname === "/engine-manifest.json" && new RegExp(source).test(new Error().stack ?? "")) {
        const headers = new Headers(init?.headers);
        headers.set("x-tf-asked-by-the-client", "1");
        init = { ...init, headers };
      }
      return native.call(this, input, init);
    };
  }, CLIENT_CODE.source);
  let served = 0;
  await page.route("**/engine-manifest.json", async (route) => {
    if (route.request().headers()["x-tf-asked-by-the-client"] !== "1") return route.continue();
    const response = await route.fetch();
    const copy = { ...(await response.json()), data_release: NEXT_RELEASE };
    served += 1; // (counted before the copy is handed to the client, so that a body the client sends once it has the copy is never counted ahead of it)
    await route.fulfill({ response, json: copy });
  });
  return () => served;
}

/**
 * Watch a page of the remote origin: what went wrong (a console error, a refused policy, a failed or refused request, a request to another origin), and what it asked for (`asked`: the paths of the
 * calls to the service, and `upgrades` the bodies of those of the Upgrade stream). A stream of the Upgrade that ends as aborted is no fault only when its last line (`done`) was read or the visitor pressed Stop
 * (an init script keeps the state of each stream in the page); any other stream that ends so is a problem. `expectNone()` waits for those checks.
 */
async function watchRemote(page) {
  await page.addInitScript(() => {
    window.__tfStreams = [];
    const native = window.fetch.bind(window);
    window.fetch = async (input, init) => {
      const response = await native(input, init);
      if (!String(input).includes("/v1/upgrade") || !response.body) return response;
      const record = { done: false, stopped: false };
      window.__tfStreams.push(record);
      const copy = response.clone(); // (a second reader of the same stream: it looks for the last line, and the page's own is not touched)
      (async () => {
        try {
          const reader = copy.body.getReader();
          const decoder = new TextDecoder();
          let tail = "";
          for (;;) {
            const { done, value } = await reader.read();
            if (done) break;
            tail = (tail + decoder.decode(value, { stream: true })).slice(-300);
            if (/"type"\s*:\s*"done"/.test(tail)) record.done = true;
          }
        } catch {
          // (the stream was closed: what was read is what there is)
        }
      })();
      return response;
    };
    // Stop ends the streams that are open: the connection is closed on purpose
    document.addEventListener(
      "click",
      (event) => {
        if (event.target instanceof Element && event.target.closest("#upgrade-stop")) for (const record of window.__tfStreams) if (!record.done) record.stopped = true;
      },
      true,
    );
  });
  const served = await newerListWhenTheClientReadsIt(page);
  const problems = [];
  const checks = [];
  const order = new Map();
  const asked = [];
  const upgrades = [];
  page.on("console", (message) => {
    if ((message.type() === "error" || message.type() === "warning") && !unknownToTheTestBrowser(message.text())) problems.push(`console: ${message.text()}`);
  });
  page.on("pageerror", (error) => problems.push(`pageerror: ${error.message}`));
  page.on("requestfailed", (request) => {
    const how = request.failure()?.errorText ?? "";
    if (new URL(request.url()).pathname === "/v1/upgrade" && how === "net::ERR_ABORTED") {
      // Chromium reports the stream of an Upgrade (one JSON object a line) as aborted when it ends, and a path that is stopped closes its connection on purpose: neither is a fault. Any other stream that ends
      // so (one whose last line was not read and that Stop did not close) is.
      const index = order.get(request);
      checks.push(
        page
          .evaluate((at) => window.__tfStreams?.[at] ?? null, index)
          .then((record) => (record !== null && (record.done || record.stopped) ? null : `a stream of the Upgrade ended as aborted before its last line was read and with no Stop: ${request.url()}`))
          .catch(() => `the state of a stream of the Upgrade that ended as aborted could not be read: ${request.url()}`),
      );
      return;
    }
    problems.push(`requestfailed: ${request.method()} ${request.url()} ${how}`.trim());
  });
  page.on("response", (response) => {
    if (response.status() >= 400) problems.push(`http: ${response.status()} ${response.url()}`);
  });
  page.on("request", (request) => {
    const path = new URL(request.url()).pathname;
    traffic.remote.push(path);
    if (path.startsWith("/v1/")) asked.push(path);
    if (path.startsWith("/v1/") && request.method() === "POST") leaving.push({ path, body: request.postData() ?? "", served, servedThen: served() }); // (how many copies of the list had been served to the client when this body left)
    if (path === "/v1/upgrade") {
      order.set(request, upgrades.length);
      upgrades.push(JSON.parse(request.postData() ?? "{}"));
    }
    if (new URL(request.url()).origin !== remote.origin) problems.push(`foreign: ${request.url()}`);
  });
  return {
    problems,
    asked,
    upgrades,
    expectNone: async () => {
      for (const check of checks.splice(0)) {
        const found = await check;
        if (found !== null) problems.push(found);
      }
      expect(problems).toEqual([]);
    },
  };
}

/** A page of the default build (the base address), and one of the remote build, opened on the same path. */
async function both(page, path = TRIO) {
  page.on("request", (request) => traffic.default.push(new URL(request.url()).pathname));
  const other = await page.context().newPage();
  const watching = await watchRemote(other);
  await open(page, path);
  await open(other, `${remote.origin}${path}`);
  return { page, other, watching };
}

const readText = (page, selector) => page.locator(selector).innerText();
/** The words of a part of the page, as a visitor reads them (the whitespace the layout makes is not words). */
const wordsOf = async (page, selector) => (await readText(page, selector)).replace(/\s+/g, " ").trim();
/** The words of a part of a remote page, put back into the default build's where the two differ on purpose, and the default build's words of the same part. */
const sameWords = async (other, page, selector) => expect(alike(await wordsOf(other, selector))).toBe(await wordsOf(page, selector));

async function giveGear(page, name = "site-small") {
  const transfer = await page.evaluateHandle(
    ([content, fileName]) => {
      const data = new DataTransfer();
      data.items.add(new File([content], fileName, { type: "text/plain" }));
      return data;
    },
    [dump(name), "gear-inventory.txt"],
  );
  for (const type of ["dragenter", "dragover", "drop"]) await page.dispatchEvent("#upgrade-drop", type, { dataTransfer: transfer });
}

/**
 * Hold back the lines of the Upgrade stream after the first `window.__tfStallAfter` of them (`window.__tfDelay` ms before each of the rest reaches the page, however the connection cut the stream into
 * pieces), so that a test can look at a path that is still running; the service is not touched.
 */
function slowUpgrade(page) {
  return page.addInitScript(() => {
    const native = window.fetch.bind(window);
    window.__tfDelay = 0;
    window.__tfStallAfter = Infinity;
    let delivered = 0;
    window.fetch = async (input, init) => {
      const response = await native(input, init);
      if (!String(input).includes("/v1/upgrade") || !response.body) return response;
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      const encoder = new TextEncoder();
      const lines = [];
      let pending = "";
      const slowed = new ReadableStream({
        start(controller) {
          // (the response is made here, so the signal of the call does not reach it: the connection is closed as the browser closes it, and the reader of the page is told)
          init?.signal?.addEventListener(
            "abort",
            () => {
              reader.cancel().catch(() => {});
              try {
                controller.error(new DOMException("The call was ended.", "AbortError"));
              } catch {
                // (the stream is over already)
              }
            },
            { once: true },
          );
        },
        async pull(controller) {
          while (lines.length === 0) {
            const { done, value } = await reader.read();
            if (done) {
              if (pending !== "") lines.push(pending);
              pending = "";
              if (lines.length === 0) {
                controller.close();
                return;
              }
              break;
            }
            pending += decoder.decode(value, { stream: true });
            const parts = pending.split("\n");
            pending = parts.pop();
            lines.push(...parts);
          }
          if (delivered >= window.__tfStallAfter) await new Promise((resolveWait) => setTimeout(resolveWait, window.__tfDelay));
          delivered += 1;
          controller.enqueue(encoder.encode(`${lines.shift()}\n`));
        },
        cancel: (reason) => reader.cancel(reason),
      });
      return new Response(slowed, { status: response.status, headers: response.headers });
    };
  });
}

async function openWeights(page) {
  await openSwitches(page);
  await page.locator("#assume-weights > summary").click();
  await expect(page.locator("#assume-weights input[type=radio]")).toHaveCount(15);
}

/** The Buffs assumption open, the way a visitor does it (on a phone the switches are behind the Change button). */
async function openBuffs(page) {
  await openSwitches(page);
  const details = page.locator("#assume-buffs");
  if ((await details.getAttribute("open")) === null) await details.locator("summary").click();
  await expect(page.locator("#sw-reinc")).toBeVisible();
}

/** Answer the question of a page with a yes, once it is up. */
async function accept(page) {
  await expect(page.locator(".engine-consent")).toBeVisible({ timeout: 30_000 });
  await page.locator(ACCEPT).click();
}

// ---- what is built -----------------------------------------------------------------------------------------------------------------------------

/** The lines of a page as the server sends it, with the names of the files of the build (they carry a hash that the two builds do not share) put aside, and the quotes of the text as they are said. */
const linesOf = (html) => html.replace(/-[A-Z0-9]{8}\./g, "-X.").replaceAll("&#39;", "'").split("\n");
/** The lines of a remote page that are not the default build's, as [the default's, the remote's]. The two pages have the same number of lines. */
function differences(theirs, mine) {
  const a = linesOf(theirs);
  const b = linesOf(mine);
  expect(b.length, "the two pages have as many lines").toBe(a.length);
  return a.flatMap((line, at) => (line === b[at] ? [] : [[line, b[at]]]));
}

test("the build names the service and lists no worker and no WebAssembly; every page of the two builds is the same text, but for the lines that differ on purpose @once", async ({ page, request }) => {
  const manifest = await (await request.get("/engine-manifest.json")).json();
  const asked = await page.context().request.get(`${remote.origin}/engine-manifest.json`);
  const made = await asked.json();
  expect(Object.keys(made).sort()).toEqual(["client", "data_release", "items", "kitvalue", "rules_version", "service", "trios", "version"]);
  expect(made.service).toEqual({ address: "/v1" });
  expect(manifest.service).toBeUndefined();
  expect(manifest.worker).toBeDefined();
  expect(made.data_release).toBe(manifest.data_release);
  // the policy of a remote build loads no WebAssembly, and the default build's does
  const policy = async (origin) => (await page.context().request.get(`${origin}${TRIO}`)).headers()["content-security-policy"];
  expect(await policy(remote.origin)).not.toContain("wasm-unsafe-eval");
  expect(await policy(remote.origin)).toContain("script-src 'self';");
  expect((await request.get(TRIO)).headers()["content-security-policy"]).toContain("script-src 'self' 'wasm-unsafe-eval';");
  // each page, as the server sends it, is the same text in both: the lines that differ are the ones named here
  const trio = await Promise.all([request.get(TRIO), page.context().request.get(`${remote.origin}${TRIO}`)]).then(([theirs, mine]) => Promise.all([theirs.text(), mine.text()]));
  // a trio page differs in two lines: the mark on the main element, and the lead of the Upgrade section, which says what is sent
  const [markOnMain, upgradeLead, ...more] = differences(...trio);
  expect(more, "a trio page differs in no other line").toEqual([]);
  expect(markOnMain[0].includes('<main id="main"') && markOnMain[0].endsWith(">")).toBe(true); // (the festive strip of lights, in the weeks, is on the line before the element, with no line break between them)
  expect(markOnMain[1]).toBe(`${markOnMain[0].slice(0, -1)} data-engine="remote" data-rules-version="${remote.rules}">`); // (the mark of the build, and the rules version the page was built under, beside it)
  expect(markOnMain[0]).toContain(`data-release="${remote.release}"`);
  expect(upgradeLead[0]).toContain('<p class="note">Your file is read in this browser and is never uploaded.</p>');
  expect(upgradeLead[1]).toBe(upgradeLead[0].replace("is never uploaded.</p>", "is never uploaded; only the items and counts are sent, when you ask for an answer.</p>"));
  for (const path of ["/", "/rules/", "/sources/", "/changelog/", "/404.html"]) {
    const [theirs, mine] = await Promise.all([request.get(path), page.context().request.get(`${remote.origin}${path}`)]);
    if (theirs.status() !== 200) {
      expect(mine.status(), `${path} is as it is in the default build`).toBe(theirs.status());
      continue;
    }
    expect(differences(await theirs.text(), await mine.text()), `${path} is the same text`).toEqual([]);
  }
  // the About page differs in the two paragraphs that say where the work is done and what is kept (the privacy paragraph, and the paragraph of what the site keeps in the browser)
  const about = await Promise.all([request.get("/about/"), page.context().request.get(`${remote.origin}/about/`)]).then(([theirs, mine]) => Promise.all([theirs.text(), mine.text()]));
  const lines = differences(...about);
  expect(lines).toHaveLength(2);
  expect(alike(lines[0][1])).toBe(lines[0][0]);
  expect(alike(lines[1][1])).toBe(lines[1][0]);
  expect(lines[0][1]).toContain(PRIVACY);
});

// ---- a slider ------------------------------------------------------------------------------------------------------------------------------------

test("a slider at x2 gives the same kit and value as in the default build, after the question in the words of a server; no worker and no solver are loaded @once", async ({ page, watch }) => {
  const { other, watching } = await both(page);
  for (const side of [page, other]) {
    await openWeights(side);
    await pick(side, "w-0-2");
  }
  // the question: the words differ on purpose, and nothing else of it
  for (const [side, words] of [[page, WORDING.default], [other, WORDING.remote]]) {
    await expect(side.locator(".engine-consent")).toBeVisible({ timeout: 30_000 });
    expect(await side.locator(".engine-consent h3").innerText()).toBe(words.title);
    expect(await side.locator(".engine-consent p").first().innerText()).toBe(words.text);
    await side.locator(ACCEPT).click();
  }
  await expect(other.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
  await expect(page.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
  expect(await readKit(other)).toEqual(await readKit(page));
  expect(await wordsOf(other, "#solve")).toBe(await wordsOf(page, "#solve")); // "Kit value N. Exact value (F): p/q."
  await sameWords(other, page, "#main");
  // what the page asked for: the service, and no optimizer
  expect(traffic.remote.filter((path) => path.startsWith("/v1/"))).toContain("/v1/best-kit");
  expect(traffic.remote.filter((path) => path.endsWith(".wasm") || path.includes("/assets/engine/worker-") || path.includes("highs-"))).toEqual([]);
  expect(traffic.default.filter((path) => path.endsWith(".wasm")).length, "the default build downloads the solver").toBeGreaterThan(0);
  expect(await other.evaluate(() => performance.getEntriesByType("resource").map((entry) => new URL(entry.name).pathname).filter((path) => path.endsWith(".wasm")))).toEqual([]);
  await watching.expectNone();
  expect(watch.problems()).toEqual([]);
});

// ---- the Upgrade section -----------------------------------------------------------------------------------------------------------------------------

test("Upgrade with a small owned list streams Equip now and the steps, and ends as the default build's path does, in the same words @once", async ({ page, watch }) => {
  const { other, watching } = await both(page);
  for (const side of [page, other]) {
    await giveGear(side);
    await expect(side.locator(".engine-consent")).toBeVisible({ timeout: 30_000 });
    await side.locator(ACCEPT).click();
  }
  for (const side of [other, page]) {
    await expect(side.locator("#upgrade-equip")).toBeVisible({ timeout: 90_000 });
    await expect(side.locator("#upgrade-end")).toHaveText(/\S/, { timeout: 150_000 });
    await expect(side.locator("#upgrade-stop")).toHaveCount(0);
  }
  await sameWords(other, page, "#upgrade-results");
  expect(await other.locator("#upgrade-then-list > li").count()).toBeGreaterThan(0);
  expect(await other.locator("#upgrade-then-list > li").count()).toBe(await page.locator("#upgrade-then-list > li").count());
  expect(traffic.remote).toContain("/v1/upgrade");
  await watching.expectNone();
  expect(watch.problems()).toEqual([]);
});

test("Stop ends the path as the default build's does: Equip now alone stays, no step comes after it, the words are the default build's, and the service is free for the next request @once", async ({ page }) => {
  const other = await page.context().newPage();
  const watching = await watchRemote(other);
  await slowUpgrade(other);
  await open(other, `${remote.origin}${TRIO}`);
  await other.evaluate(() => {
    window.__tfStallAfter = 1; // (Equip now, the first line, comes at once; the next is a minute away, so the path is Equip now alone)
    window.__tfDelay = 60_000;
  });
  await giveGear(other);
  await other.locator(ACCEPT).click({ timeout: 30_000 });
  await expect(other.locator("#upgrade-stop")).toBeVisible({ timeout: 60_000 });
  await expect(other.locator("#upgrade-equip")).toBeVisible({ timeout: 60_000 });
  await other.waitForTimeout(500);
  await other.locator("#upgrade-stop").click();
  await expect(other.locator("#upgrade-stop")).toHaveCount(0, { timeout: 30_000 });
  const steps = () => other.locator("#upgrade-then-list > li").count();
  expect(await steps(), "Equip now alone: no step came").toBe(0);
  await other.evaluate(() => (window.__tfDelay = 0));
  await other.waitForTimeout(3000);
  expect(await steps(), "no step comes after Stop").toBe(0);
  await expect(other.locator("#upgrade-fault"), "Stop is no fault").toBeHidden();
  // the default build, stopped after Equip now, says the same: Equip now and the line that ends the path (the default build's path may have made a step the stream's did not, which is the worker's timing)
  await page.addInitScript(() => {
    // (the worker is fast: Stop is pressed the moment Equip now is drawn, as a visitor who watches for it does)
    new MutationObserver(() => {
      const equip = document.querySelector("#upgrade-equip");
      const stop = document.querySelector("#upgrade-stop");
      if (equip && !equip.hidden && stop && !window.__tfPressed) {
        window.__tfPressed = true;
        stop.click();
      }
    }).observe(document, { subtree: true, childList: true, attributes: true });
  });
  await open(page, TRIO);
  await giveGear(page);
  await accept(page);
  await expect(page.locator("#upgrade-equip")).toBeVisible({ timeout: 60_000 });
  await expect(page.locator("#upgrade-stop")).toHaveCount(0, { timeout: 60_000 });
  await expect(page.locator("#upgrade-fault")).toBeHidden();
  expect(alike(await wordsOf(other, "#upgrade-equip"))).toBe(await wordsOf(page, "#upgrade-equip"));
  expect(await wordsOf(other, "#upgrade-end")).toBe(await wordsOf(page, "#upgrade-end"));
  const stepsOf = (side) => side.locator("#upgrade-then-list > li").allTextContents();
  const theirs = await stepsOf(page);
  const mine = await stepsOf(other);
  expect(mine.slice(0, theirs.length), "the steps that are in both are the same words").toEqual(theirs.slice(0, mine.length));
  // the service ended the job of the connection that was closed: a request now is answered at once (the pool has one worker)
  const answer = await other.context().request.post(`${remote.origin}/v1/kit/value`, {
    data: { want: "value", trio: "pal-mnk-ber", level: 50, race: "OGR", role: "tank", buffs: "own", evidence: "wiki", kit: [...new Array(22).fill(null)] },
  });
  expect(answer.status()).toBe(200);
  await watching.expectNone();
});

test("the watcher ignores a stream that ended as aborted only when its last line was read or Stop closed it: a path that the page ends in another way is a problem @once", async ({ page }) => {
  const other = await page.context().newPage();
  const watching = await watchRemote(other);
  await slowUpgrade(other);
  await open(other, `${remote.origin}${TRIO}`);
  await other.evaluate(() => {
    window.__tfStallAfter = 1;
    window.__tfDelay = 60_000;
  });
  await giveGear(other);
  await other.locator(ACCEPT).click({ timeout: 30_000 });
  await expect(other.locator("#upgrade-equip")).toBeVisible({ timeout: 60_000 });
  await other.locator("#upgrade-clear").click(); // (the gear is cleared with the stream open, and no Stop: the page closes the connection, and nobody read the last line)
  await other.waitForTimeout(1000); // (the browser tells that the request was ended a moment after)
  await expect(watching.expectNone()).rejects.toThrow(/stream of the Upgrade/);
});

test("best sets and Every slot are worked out by the service, in the default build's words: the same sets, the same swaps @once", async ({ page, watch }) => {
  const { other, watching } = await both(page);
  for (const side of [page, other]) {
    await giveGear(side);
    await accept(side);
  }
  for (const side of [other, page]) await expect(side.locator("#upgrade-end")).toHaveText(/\S/, { timeout: 150_000 });
  for (const side of [page, other]) {
    await side.locator("#upgrade-sets > summary").click();
    await expect(side.locator("#upgrade-sets .set")).toHaveCount(2, { timeout: 90_000 });
    await side.locator("#upgrade-slots > summary").click();
    await expect(side.locator("#upgrade-slots-table tbody tr")).toHaveCount(22, { timeout: 90_000 });
  }
  await sameWords(other, page, "#upgrade-sets");
  await sameWords(other, page, "#upgrade-slots");
  expect(watching.upgrades.map((body) => body.mode)).toEqual(["farm-path", "best-sets", "best-sets", "every-slot"]);
  expect(watching.upgrades.filter((body) => body.mode === "best-sets").map((body) => body.k)).toEqual([2, 3]);
  expect(watching.upgrades.at(-1).kit).toHaveLength(22);
  await watching.expectNone();
  expect(watch.problems()).toEqual([]);
});

// ---- the held list ---------------------------------------------------------------------------------------------------------------------------------

const HELD_NOTE = "held until its numbers in the new expansion are known";
const HELD_HELM = "Relic Helm of the Elders"; // (the one hidden item of the invented catalog: a helm that no kit may hold, which is what the release check holds every held item of the real catalog to)

/**
 * A second service over the fixture whose held list names `key`, and a server that serves the same pages and passes /v1/ on to it. The service reads the held list of its tables root when it starts, and
 * refuses to start when it cannot: the root is a copy of the frozen root (which holds nothing) with a list of its own, under build/.
 */
async function withHeldList(key) {
  const folder = join(ROOT, "build", "remote-e2e", `held-${key}`);
  rmSync(folder, { recursive: true, force: true });
  mkdirSync(folder, { recursive: true });
  const tablesRoot = join(folder, "root");
  cpSync(frozenRoot(ROOT), tablesRoot, { recursive: true });
  const entry = { key, name: "Held", note: "kept out by its key", seal: "model", source: [{ kind: "public-text", ref: "a note of the developers" }], date: "2026-12-04" };
  writeFileSync(join(tablesRoot, "rules", "held.json"), JSON.stringify({ version: "2026-12-04", zones: [], eras: [], items: [entry] }));
  const service = await startService({ root: ROOT, catalog: remote.catalog, workers: 1, queue: 4, tablesRoot });
  try {
    const server = await serveRemote({ dist: remote.dist, service: service.origin });
    return { origin: server.origin, close: async () => (await server.close(), service.stop(), rmSync(folder, { recursive: true, force: true })) };
  } catch (error) {
    service.stop();
    throw error;
  }
}

test("an owned item that the held list keeps out is left out by the service, and the owned list says why on its row, where a screen reader reads it @once", async ({ page }) => {
  const held = await withHeldList("w90041");
  const control = await page.context().newPage(); // (the pages of a remote build are not the test page's origin: both are pages of their own)
  const other = await page.context().newPage();
  try {
    // the same gear and the same helm on a service that holds nothing (it wears the helm) and on one that holds it
    await open(control, `${remote.origin}${TRIO}`);
    await open(other, `${held.origin}${TRIO}`);
    for (const side of [control, other]) {
      await giveGear(side);
      await accept(side);
    }
    for (const side of [control, other]) await expect(side.locator("#upgrade-end")).toHaveText(/\S/, { timeout: 150_000 });
    const without = await wordsOf(other, "#upgrade-equip");
    expect(without).not.toContain(HELD_HELM);
    for (const side of [control, other]) {
      await side.locator("#upgrade-pick").focus();
      await side.keyboard.type(HELD_HELM.toLowerCase());
      await side.keyboard.press("ArrowDown");
      await side.keyboard.press("Enter");
      await side.selectOption("#upgrade-tier", "4");
      await side.locator("#upgrade-add").click();
    }
    // a service that holds nothing: the helm is worn, and no row says anything of the list
    await expect(control.locator("#upgrade-equip")).toContainText(HELD_HELM, { timeout: 150_000 });
    await expect(control.locator(".owned-held")).toHaveCount(0);
    // a service that holds it: the row says why, in the page, and Equip now is what it was without the helm
    const row = other.locator("#upgrade-owned > li", { hasText: HELD_HELM });
    await expect(row.locator(".owned-held")).toHaveText(HELD_NOTE, { timeout: 150_000 });
    await expect(row.locator(".owned-held")).toBeVisible();
    await expect(other.locator(".owned-held"), "no other row says it").toHaveCount(1);
    expect(await row.ariaSnapshot(), "a screen reader reads it with the row").toContain(HELD_NOTE);
    await expect(other.locator("#upgrade-end")).toHaveText(/\S/, { timeout: 150_000 });
    expect(await wordsOf(other, "#upgrade-equip")).toBe(without);
    expect(await wordsOf(other, "#upgrade-equip")).not.toContain(HELD_HELM);
    expect(await wordsOf(other, "#upgrade-results")).not.toContain(HELD_HELM);
  } finally {
    await control.close();
    await other.close();
    await held.close();
  }
});

test("a shared kit link that holds an item of the held list is valued without it, and its row says why, where a service that holds nothing counts it @once", async ({ page }) => {
  const held = await withHeldList("w90041");
  const rest = SHARED_SLOTS.filter(([index]) => index !== 0);
  const linkOf = (slots) => `${TRIO}#k=${encodeKit({ v: 1, trio: "pal-mnk-ber", race: "OGR", level: 50, slots })}`;
  const sides = [];
  const worked = async (origin, slots) => {
    const side = await page.context().newPage(); // (the pages of a remote build are not the test page's origin: each is a page of its own)
    sides.push(side);
    const watched = { asked: [], faults: [] }; // (the page of a service of its own is another origin than the one watchRemote holds a page to)
    side.on("request", (request) => new URL(request.url()).pathname.startsWith("/v1/") && watched.asked.push(new URL(request.url()).pathname));
    side.on("pageerror", (error) => watched.faults.push(error.message));
    await open(side, `${origin}${linkOf(slots)}`);
    await expect(side.locator("#shared-kit-table tbody tr")).toHaveCount(22);
    await side.locator("#shared-kit-state button").click();
    await expect(side.locator("#shared-kit-value")).toHaveText(/Kit value/, { timeout: 60_000 });
    return { side, watched, value: await side.locator("#shared-kit-value").innerText() };
  };
  try {
    const kept = await worked(held.origin, [[0, 90041, 4], ...rest]); // (the hidden helm in the head place, on a service whose list holds it)
    const plain = await worked(held.origin, rest); // (the same kit without it)
    const counted = await worked(remote.origin, [[0, 90041, 4], ...rest]); // (the same kit with it, on a service that holds nothing: the helm is worn)
    const row = kept.side.locator("#shared-kit-table tbody tr").nth(0);
    await expect(row).toContainText(HELD_HELM);
    await expect(row.locator(".owned-meta")).toHaveText(`Not counted: ${HELD_NOTE}`);
    await expect(row.locator(".owned-meta")).toBeVisible();
    expect(await row.ariaSnapshot(), "a screen reader reads it with the row").toContain(HELD_NOTE);
    await expect(kept.side.locator("#shared-kit-table .owned-meta"), "no other row says it").toHaveCount(1);
    expect(kept.value).toContain(` 1 item is held until its numbers in the new expansion are known and is not counted.`);
    expect(kept.value).not.toContain("cannot be worn");
    const number = (text) => /^Kit value ([\d,]+|at least [\d,]+) /.exec(text)?.[1];
    expect(number(kept.value), "the value is that of the kit without the item").toBe(number(plain.value));
    expect(kept.value.replace(" 1 item is held until its numbers in the new expansion are known and is not counted.", "")).toBe(plain.value);
    // (the control shows that the test can tell: a service that holds nothing counts the helm, and its row says nothing of the list)
    expect(number(counted.value)).not.toBe(number(plain.value));
    await expect(counted.side.locator("#shared-kit-table .owned-meta")).toHaveCount(0);
    for (const one of [kept, plain, counted]) {
      expect(one.watched.asked).toEqual(["/v1/kit/value"]);
      expect(one.watched.faults).toEqual([]);
    }
  } finally {
    for (const side of sides) await side.close();
    await held.close();
  }
});

// ---- a shared kit and the consent every call waits for ------------------------------------------------------------------------------------------------------------

test("a shared kit link shows its items, asks before it sends them, and then shows its value as the default build does, with the kit worked out by the service @once", async ({ page, watch }) => {
  const path = `${TRIO}#k=${sharedPayload()}`;
  const { other, watching } = await both(page, path);
  await expect(page.locator("#shared-kit-value")).toHaveText(/Kit value/, { timeout: 60_000 });
  // the page of the remote build shows the items and, where the value goes, the sentence and its button; nothing has gone to the service
  await expect(other.locator("#shared-kit-table tbody tr")).toHaveCount(22);
  await expect(other.locator("#shared-kit-state")).toContainText(PRIVACY_KIT, { timeout: 60_000 });
  await expect(other.locator("#shared-kit-state button")).toHaveText("Work it out on the server");
  expect(watching.asked, "nothing is sent before the button is pressed").toEqual([]);
  await other.locator("#shared-kit-state button").click();
  await expect(other.locator("#shared-kit-value")).toHaveText(/Kit value/, { timeout: 60_000 });
  await sameWords(other, page, "#shared-kit");
  expect(watching.asked).toEqual(["/v1/kit/value"]);
  await watching.expectNone();
  expect(watch.problems()).toEqual([]);
});

/** The calls to the service that a page has made, from what it was asked for. */
const sentTo = (watching) => watching.asked.filter((path) => path.startsWith("/v1/"));

for (const [name, size] of [["a desktop window", DESKTOP], ["a phone", PHONE]]) {
  test(`nothing leaves the page before the visitor has agreed, in ${name}: a kit link, the rates and the motes panel each ask on the page, once, and what was agreed is not asked again in the session @once`, async ({ page }) => {
    // (1) a kit link: the items, the sentence and the button, no call; the button; the value; the next visit in the session asks nothing
    const kit = await page.context().newPage();
    await kit.setViewportSize(size);
    const kitWatch = await watchRemote(kit);
    await open(kit, `${remote.origin}${TRIO}#k=${sharedPayload()}`);
    await expect(kit.locator("#shared-kit-state")).toContainText(PRIVACY_KIT, { timeout: 60_000 });
    await expect(kit.locator("#shared-kit-table tbody tr")).toHaveCount(22);
    await kit.waitForTimeout(1500);
    expect(sentTo(kitWatch), "a kit link sends nothing before the button").toEqual([]);
    await kit.locator("#shared-kit-state button").click();
    await expect(kit.locator("#shared-kit-value")).toHaveText(/Kit value/, { timeout: 60_000 });
    expect(sentTo(kitWatch)).toEqual(["/v1/kit/value"]);
    // the next visit in the same tab (a reload shows the kit again from the entry of the history): the value comes, and nothing is asked
    const before = sentTo(kitWatch).length;
    await kit.reload();
    await expect(kit.locator("#shared-kit-value")).toHaveText(/Kit value/, { timeout: 60_000 });
    await expect(kit.locator("#shared-kit-state button")).toHaveCount(0);
    expect(await kit.locator("#shared-kit-state").innerText()).toBe("");
    expect(sentTo(kitWatch).length, "the value is asked for again, and the visitor is not asked").toBeGreaterThan(before);
    await kitWatch.expectNone();

    // (2) a fresh trio page asks nothing; the rates ask on the page, and send nothing until the button is pressed
    const fresh = await page.context().newPage();
    await fresh.setViewportSize(size);
    const freshWatch = await watchRemote(fresh);
    await open(fresh, `${remote.origin}${TRIO}`);
    await fresh.waitForTimeout(1500);
    expect(sentTo(freshWatch), "a fresh trio page sends nothing").toEqual([]);
    await openWeights(fresh);
    await fresh.locator("#prio-rates-show").click();
    await expect(fresh.locator("#prio-rates-text")).toContainText(PRIVACY, { timeout: 30_000 });
    await expect(fresh.locator("#prio-rates-text button")).toHaveText("Work it out on the server");
    await fresh.waitForTimeout(1000);
    expect(sentTo(freshWatch), "the rates send nothing before the button").toEqual([]);
    await fresh.locator("#prio-rates-text button").click();
    await expect(fresh.locator("#prio-rates-text")).toContainText("A point more on this kit is worth about", { timeout: 60_000 });
    expect(sentTo(freshWatch)).toEqual(["/v1/kit/value"]);
    // what was agreed holds for the rest of the session: the question of the sliders is not put either (the visitor agreed to the server's calls, and the Upgrade section's and the sliders' wait for the same yes)
    await pick(fresh, "w-0-2");
    await expect(fresh.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
    await expect(fresh.locator(".engine-consent")).toHaveCount(0);
    await freshWatch.expectNone();

    // (3) a fresh page, the motes panel on the best kit of the page: the line and its button, no call, then the order
    const motes = await page.context().newPage();
    await motes.setViewportSize(size);
    const motesWatch = await watchRemote(motes);
    await open(motes, `${remote.origin}${TRIO}`);
    await motes.locator("#upgrade-pick").focus(); // (the Upgrade section's code is loaded on a first use)
    await expect(motes.locator("#upgrade-motes-open")).toBeEnabled({ timeout: 30_000 });
    await motes.locator('label[for="upgrade-motes-open"]').click();
    await expect(motes.locator("#upgrade-motes-state")).toContainText(PRIVACY, { timeout: 60_000 });
    await expect(motes.locator("#upgrade-motes-state button")).toHaveText("Work it out on the server");
    await motes.waitForTimeout(1000);
    expect(sentTo(motesWatch), "the motes panel sends nothing before the button").toEqual([]);
    await motes.locator("#upgrade-motes-state button").click();
    await expect(motes.locator("#upgrade-motes-end")).not.toHaveText("", { timeout: 90_000 });
    expect(sentTo(motesWatch).every((path) => path.startsWith("/v1/kit/"))).toBe(true);
    expect(sentTo(motesWatch).length).toBeGreaterThan(0);
    await motesWatch.expectNone();
  });
}

// ---- the motes and the exchange rates ------------------------------------------------------------------------------------------------------------------

test("the order of motes and the exchange rates show, in the same words as in the default build @once", async ({ page, watch }) => {
  const { other, watching } = await both(page);
  for (const side of [page, other]) {
    await giveGear(side);
    await expect(side.locator(".engine-consent")).toBeVisible({ timeout: 30_000 });
    await side.locator(ACCEPT).click();
    await expect(side.locator("#upgrade-end")).toHaveText(/\S/, { timeout: 150_000 });
    await side.locator('label[for="upgrade-motes-open"]').click();
    await expect(side.locator("#upgrade-motes-end")).not.toHaveText("", { timeout: 90_000 });
  }
  await sameWords(other, page, "#upgrade-motes");
  expect(await other.locator("#upgrade-motes-list > li").count()).toBeGreaterThan(0);
  expect(traffic.remote).toContain("/v1/kit/motes");
  for (const side of [page, other]) {
    await openWeights(side);
    await side.locator("#prio-rates-show").click();
    await expect(side.locator("#prio-rates-text")).toContainText("A point more on this kit is worth about", { timeout: 90_000 }); // (not the line that says it is working it out)
  }
  await sameWords(other, page, "#prio-rates-text");
  await watching.expectNone();
  expect(watch.problems()).toEqual([]);
});

// ---- reincarnations and the buff sets ---------------------------------------------------------------------------------------------------------------------------

/** The two pages after the same steps: the question answered, the answers drawn, and the kit and the words the same. */
async function sameAnswer(page, other, { cap = false } = {}) {
  for (const side of [page, other]) {
    await accept(side);
    await expect(side.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
  }
  expect(await readKit(other)).toEqual(await readKit(page));
  expect(await wordsOf(other, "#solve")).toBe(await wordsOf(page, "#solve"));
  if (cap) expect(await wordsOf(other, '[data-f="reinc-cap"]')).toBe(await wordsOf(page, '[data-f="reinc-cap"]'));
  expect(await queryOf(other)).toEqual(await queryOf(page));
}

test("reincarnations give the default build's kit, value and words, for each count asked for @once", async ({ page, watch }) => {
  const { other, watching } = await both(page);
  for (const side of [page, other]) await openBuffs(side);
  for (const count of ["3", "16"]) {
    for (const side of [page, other]) await side.getByLabel("Reincarnations").selectOption(count);
    if (count === "3") await sameAnswer(page, other, { cap: true });
    else {
      for (const side of [page, other]) await expect(side.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
      expect(await readKit(other)).toEqual(await readKit(page));
      expect(await wordsOf(other, "#solve")).toBe(await wordsOf(page, "#solve"));
    }
    expect(await wordsOf(other, '[data-f="reinc-cap"]')).toBe(await wordsOf(page, '[data-f="reinc-cap"]'));
    expect(await other.locator("#reinc-stats").innerText()).toBe(await page.locator("#reinc-stats").innerText());
  }
  expect(traffic.remote.filter((path) => path === "/v1/best-kit").length).toBeGreaterThanOrEqual(2);
  await watching.expectNone();
  expect(watch.problems()).toEqual([]);
});

/** Each of the eight buff sets of the page: the three the shards have and the full raid, the group with an Enchanter, and each with the haste of a spell. */
const BUFF_SETS = [
  { name: "own", pick: ["buffs-own"] },
  { name: "group", pick: ["buffs-group"] },
  { name: "raid", pick: ["buffs-raid"] },
  { name: "group with an Enchanter", pick: ["buffs-group", "buffs-ench"] },
  { name: "own with haste", pick: ["buffs-own", "buffs-haste"] },
  { name: "group with haste", pick: ["buffs-group", "buffs-haste"] },
  { name: "raid with haste", pick: ["buffs-raid", "buffs-haste"] },
  { name: "group with an Enchanter and haste", pick: ["buffs-group", "buffs-ench", "buffs-haste"] },
];

test("each buff set gives the default build's kit and words: the three of the shards, the raid and the Enchanter's group, and each with haste @once", async ({ page, watch }) => {
  test.setTimeout(480_000);
  for (const set of BUFF_SETS) {
    const { other, watching } = await both(page);
    await page.evaluate(() => window.sessionStorage.clear()); // (the default build's page is the same tab each time: what it agreed to before is forgotten, as the new page of the remote build has none)
    for (const side of [page, other]) {
      await openBuffs(side);
      for (const id of set.pick) await pick(side, id);
    }
    const shard = set.name === "own" || set.name === "group";
    if (shard) {
      // a set the shards answer needs no calculation: the same kit, with no question and no call to the service
      for (const side of [page, other]) await side.waitForTimeout(500);
      expect(await readKit(other), set.name).toEqual(await readKit(page));
      expect(watching.asked, set.name).toEqual([]);
      await expect(other.locator(".engine-consent")).toHaveCount(0);
    } else {
      await sameAnswer(page, other);
      expect(watching.asked, set.name).toContain("/v1/best-kit");
    }
    await watching.expectNone();
    await other.close();
  }
  expect(watch.problems()).toEqual([]);
});

// ---- the pages of the two builds say where the work is done ---------------------------------------------------------------------------------------------------

test("the About page says what is sent to the server in a remote build, and is the default build's page in every other word @once", async ({ page }) => {
  const mine = await page.context().newPage();
  await page.goto("/about/");
  await mine.goto(`${remote.origin}/about/`);
  const remoteText = await wordsOf(mine, "main");
  const defaultText = await wordsOf(page, "main");
  expect(remoteText).toContain(PRIVACY);
  expect(defaultText).not.toContain(PRIVACY);
  expect(defaultText).toContain("sends no information about you anywhere");
  expect(remoteText).not.toContain("sends no information about you anywhere");
  expect(remoteText).not.toContain("None of it is sent anywhere by the site");
  expect(remoteText).toContain("It is sent only when you ask for a calculation: the items and counts then go to TrioForge's server and are not stored there.");
  // with the lines of the list put back into the default build's words the page is the default build's
  expect(alike(remoteText)).toBe(defaultText);
});

// ---- trouble --------------------------------------------------------------------------------------------------------------------------------------------------

/** A page of the remote build with a slider moved to x2 and the question answered, whose calls to `path` are answered by `answer` (a Playwright route handler). */
async function troubled(page, answer, path = "**/v1/best-kit") {
  const other = await page.context().newPage();
  await other.route(path, answer);
  await open(other, `${remote.origin}${TRIO}`);
  const published = await readKit(other);
  await openWeights(other);
  await pick(other, "w-0-2");
  await other.locator(ACCEPT).click({ timeout: 30_000 });
  return { other, published };
}

test("a full service (503 with retry_after) leaves the published kit on the page and says so, with Try again @once", async ({ page }) => {
  const { other, published } = await troubled(page, (route) => route.fulfill({ status: 503, contentType: "application/json", headers: { "Retry-After": "5" }, body: JSON.stringify({ error: { code: "busy", message: "The service is busy: ask again later.", retry_after: 5 } }) }));
  await expect(other.locator("#solve")).toContainText("The server is busy. Try again in 5 seconds.", { timeout: 30_000 });
  await expect(other.locator("#solve").getByRole("button", { name: "Try again" })).toBeVisible();
  expect(await readKit(other)).toEqual(published);
});

test("a release that changed (409) is the page's reload offer @once", async ({ page }) => {
  const { other } = await troubled(page, (route) => route.fulfill({ status: 409, contentType: "application/json", body: JSON.stringify({ error: { code: "release-changed", message: "The service now has another data release than the one expected." } }) }));
  await expect(other.locator("#solve")).toContainText("Data updated, reload the page to see this answer.", { timeout: 30_000 });
  await expect(other.locator("#solve").getByRole("button", { name: "Reload" })).toBeVisible();
});

test("a release that changed (409) on a shared kit and on the order of motes is the page's reload offer there too @once", async ({ page }) => {
  const kit = await page.context().newPage();
  await kit.route("**/v1/kit/value", (route) => route.fulfill({ status: 409, contentType: "application/json", body: JSON.stringify({ error: { code: "release-changed", message: "The service now has another data release than the one expected." } }) }));
  await open(kit, `${remote.origin}${TRIO}#k=${sharedPayload()}`);
  await expect(kit.locator("#shared-kit-state")).toContainText(PRIVACY_KIT, { timeout: 60_000 });
  await kit.locator("#shared-kit-state button").click(); // (the visitor agrees: the service answers that the release has changed)
  await expect(kit.locator("#shared-kit-state")).toContainText("Data updated, reload the page to see this kit.", { timeout: 30_000 });
  await expect(kit.locator("#shared-kit-state").getByRole("button", { name: "Reload" })).toBeVisible();
  await expect(kit.locator("#status")).toContainText("Data updated, reload the page to see the new data.");
  const motes = await page.context().newPage();
  await motes.route("**/v1/kit/**", (route) => route.fulfill({ status: 409, contentType: "application/json", body: JSON.stringify({ error: { code: "release-changed", message: "The service now has another data release than the one expected." } }) }));
  await open(motes, `${remote.origin}${TRIO}`);
  await motes.locator("#upgrade-pick").focus();
  await expect(motes.locator("#upgrade-motes-open")).toBeEnabled({ timeout: 30_000 });
  await motes.locator('label[for="upgrade-motes-open"]').click();
  await expect(motes.locator("#upgrade-motes-state")).toContainText(PRIVACY, { timeout: 60_000 });
  await motes.locator("#upgrade-motes-state button").click();
  await expect(motes.locator("#upgrade-motes-state")).toContainText("Data updated, reload the page to see this order.", { timeout: 30_000 });
  await expect(motes.locator("#upgrade-motes-state").getByRole("button", { name: "Reload" })).toBeVisible();
});

test("a refusal (a 400) and a time-out (a 504) are said in plain words, and the published kit stays @once", async ({ page }) => {
  const refused = await troubled(page, (route) => route.fulfill({ status: 400, contentType: "application/json", body: JSON.stringify({ error: { code: "bad-weights", message: "The weights are not within what the protocol and the rules allow." } }) }));
  await expect(refused.other.locator("#solve")).toContainText("The weights are not within what the protocol and the rules allow", { timeout: 30_000 });
  expect(await readKit(refused.other)).toEqual(refused.published);
  const late = await troubled(page, (route) => route.fulfill({ status: 504, contentType: "application/json", body: JSON.stringify({ error: { code: "timeout", message: "The service did not finish this in time." } }) }));
  await expect(late.other.locator("#solve")).toContainText("The server did not finish in time", { timeout: 30_000 });
  expect(await readKit(late.other)).toEqual(late.published);
});

test("a no to the question keeps the precomputed answers, in the words of a server: nothing is said of loading, and the button asks again @once", async ({ page }) => {
  const other = await page.context().newPage();
  const watching = await watchRemote(other);
  let sent = 0;
  await other.route("**/v1/**", (route) => {
    sent += 1;
    return route.continue();
  });
  await open(other, `${remote.origin}${TRIO}`);
  const published = await readKit(other);
  await openWeights(other);
  await pick(other, "w-0-2");
  await other.locator('.engine-consent [data-action="decline"]').click({ timeout: 30_000 });
  await expect(other.locator("#solve")).toContainText("The calculation was not started, so the table shows the precomputed answer", { timeout: 30_000 });
  await expect(other.locator("#solve")).not.toContainText("optimizer");
  await expect(other.locator("#solve").getByRole("button", { name: "Work it out on the server" })).toBeVisible();
  expect(await readKit(other)).toEqual(published);
  expect(sent, "nothing was sent to the service for a no").toBe(0);
  await other.locator("#solve").getByRole("button", { name: "Work it out on the server" }).click();
  await expect(other.locator(".engine-consent h3")).toHaveText(WORDING.remote.title);
  await other.locator(ACCEPT).click();
  await expect(other.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
  await watching.expectNone();
});

test("a service that cannot be reached leaves the published kit on the page and tells the visitor that the calculation is not available now @once", async ({ page }) => {
  const { other, published } = await troubled(page, (route) => route.abort("connectionrefused"));
  await expect(other.locator("#solve")).toContainText("The calculation is not available now.", { timeout: 30_000 });
  await expect(other.locator("#solve").getByRole("button", { name: "Try again" })).toBeVisible();
  expect(await readKit(other)).toEqual(published);
  // and the service comes back: Try again works
  await other.unroute("**/v1/best-kit");
  await other.locator("#solve").getByRole("button", { name: "Try again" }).click();
  await expect(other.locator("#solve h3")).toHaveText(HEADING, { timeout: 90_000 });
});

// ---- a service of another release, or of other rules -----------------------------------------------------------------------------------------------------

/**
 * A second service over the fixture, and a server that serves the same pages and passes /v1/ on to it: one that has another data release (the date of its catalog; `release` is the date) or the same release under
 * other rules (`rules` is the version: a copy of the frozen root, with another version in its rules file, under build/). The pages are the remote build's, built for the release and the rules of the first.
 */
async function elsewhere({ release, rules }) {
  const folder = join(ROOT, "build", "remote-e2e", `elsewhere-${release ?? "same"}-${rules ?? "same"}`);
  rmSync(folder, { recursive: true, force: true });
  mkdirSync(folder, { recursive: true });
  const catalog = JSON.parse(readFileSync(remote.catalog, "utf8"));
  if (release !== undefined) catalog.version = release;
  const catalogPath = join(folder, "catalog.json");
  writeFileSync(catalogPath, JSON.stringify(catalog));
  let tablesRoot = frozenRoot(ROOT);
  if (rules !== undefined) {
    tablesRoot = join(folder, "root");
    cpSync(frozenRoot(ROOT), tablesRoot, { recursive: true });
    const rulesPath = join(tablesRoot, "rules", "rules.json");
    const document = JSON.parse(readFileSync(rulesPath, "utf8"));
    document.version = rules;
    writeFileSync(rulesPath, JSON.stringify(document));
  }
  const service = await startService({ root: ROOT, catalog: catalogPath, workers: 1, queue: 4, tablesRoot });
  try {
    const server = await serveRemote({ dist: remote.dist, service: service.origin });
    return { origin: server.origin, service, close: async () => (await server.close(), service.stop(), rmSync(folder, { recursive: true, force: true })) };
  } catch (error) {
    service.stop();
    throw error;
  }
}

/** What the real service answers a page that moves a slider to x2 and says yes to the question: the answers to the best kit of the page (`status`, and the service's error code or the rules version it says), the bodies it sent, and the page. */
async function askedOf(page, origin) {
  const other = await page.context().newPage();
  const served = await newerListWhenTheClientReadsIt(other);
  const answers = [];
  const bodies = [];
  const servedWhenSent = []; // (how many copies of the list had been served to the client when each body left: the first body is the one that must come after the copy)
  other.on("request", (request) => {
    if (new URL(request.url()).pathname === "/v1/best-kit") {
      bodies.push(JSON.parse(request.postData() ?? "{}"));
      servedWhenSent.push(served());
    }
  });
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
  await expect(other.locator("#solve")).toContainText("Data updated, reload the page to see this answer.", { timeout: 30_000 });
  await expect(other.locator("#solve").getByRole("button", { name: "Reload" })).toBeVisible();
  return { other, answers, bodies, published, served, servedWhenSent };
}

test("a page built for one release, answered by a service of another, is the reload offer: the real service refuses the release (409) and the kit on the page stays @once", async ({ page }) => {
  const newer = await elsewhere({ release: "2031-05-17" }); // (a release made from another catalog date: the name is another)
  try {
    const { other, answers, bodies, published, served, servedWhenSent } = await askedOf(page, newer.origin);
    expect(servedWhenSent[0], "the list of another release had been served to the client before the first body of the page left").toBeGreaterThanOrEqual(1);
    expect(served(), "the client's read of the list of files was served the list of another release").toBeGreaterThanOrEqual(1);
    expect(answers).toEqual([{ status: 409, code: "release-changed", release: null, rules: null }]);
    expect(bodies, "the request carried the release the page was built for, not the release of the service").toHaveLength(1);
    expect(bodies[0].expect_release).toBe(remote.release);
    expect(await other.evaluate(() => document.getElementById("main").dataset.release)).toBe(remote.release);
    expect(await readKit(other)).toEqual(published);
    await expect(other.locator("#status")).toContainText("Data updated, reload the page to see the new data.");
  } finally {
    await newer.close();
  }
});

test("a page and a service that share the name of a release and not the rules: the service answers, and the page does not show the kit, it offers the reload @once", async ({ page }) => {
  const changed = await elsewhere({ rules: "2031-05-18" }); // (the same catalog date and another rules version: a release that changes the rules only has the name of the one before)
  try {
    const { other, answers, bodies, published, served, servedWhenSent } = await askedOf(page, changed.origin);
    expect(servedWhenSent[0], "the list of another release had been served to the client before the first body of the page left").toBeGreaterThanOrEqual(1);
    expect(served(), "the client's read of the list of files was served the list of another release").toBeGreaterThanOrEqual(1);
    expect(answers).toEqual([{ status: 200, code: null, release: remote.release, rules: "2031-05-18" }]); // (the service accepted the request and answered: the page is the one that looks at what the answer was made under)
    expect(bodies[0].expect_release).toBe(remote.release);
    expect(await other.evaluate(() => document.getElementById("main").dataset.rulesVersion)).toBe(remote.rules);
    expect(remote.rules).not.toBe("2031-05-18");
    expect(await readKit(other)).toEqual(published); // (the kit that was made under the other rules is not shown)
    await expect(other.locator("#solve h3")).not.toHaveText(HEADING);
  } finally {
    await changed.close();
  }
});

test("every body that left a page of the remote build in these tests has the release the page was built for, whatever the section that sent it @once", async () => {
  expect(remote.release).toMatch(/^data-\d{4}-\d{2}-\d{2}$/);
  const paths = new Set(leaving.map((one) => one.path));
  expect([...paths].sort(), "every section sent something: the sliders and the buff sets, the Upgrade modes, a shared kit, the rates and the motes").toEqual(["/v1/best-kit", "/v1/kit/motes", "/v1/kit/value", "/v1/upgrade"]);
  expect(leaving.length).toBeGreaterThan(10);
  for (const { path, body, served, servedThen } of leaving) {
    expect(servedThen, `${path}: the list of another release had been served to the client of the page before this body left`).toBeGreaterThanOrEqual(1);
    expect(JSON.parse(body).expect_release, path).toBe(remote.release);
    // (a page that sent a body read the list of files with its client, and the client was served the list of another release at least once: a body that has the page's release then is not the list's)
    expect(served(), `${path}: the client of the page that sent it was served the list of another release`).toBeGreaterThanOrEqual(1);
  }
});
