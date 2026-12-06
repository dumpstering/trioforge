// A local run of the site's own door to the kit service, as Cloudflare Pages runs it:
//
//   node scripts/proxy-check.mjs
//
// It starts the kit service (on the invented catalog of the synthetic fixture, on a free port), builds the fixture site as a remote build for that origin (`--engine remote --service-origin ...`: the folder has
// `_worker.js` and `_routes.json`), serves the folder with `wrangler pages dev` (which reads `_headers`, `_routes.json` and `_worker.js` as Pages does), and then checks, through the site's own origin:
//
//   * a page and a missing page are static files with the headers of `_headers` (and the policy has no origin but its own), and a path that `_routes.json` keeps from the worker is served by no worker;
//   * the routes of /v1 are the five of the service, with their methods: another path is a JSON 404, another method a JSON 405, a body over the limit a JSON 413 that the service never sees;
//   * the smoke check of the service (scripts/service-smoke.py) passes through it unchanged, the stream of the Upgrade arriving in pieces;
//   * a service that is not there is the JSON answer `unavailable`, and the page's own files are still served;
//   * with a key between the proxy and the service (a random one made for the run: the service refuses every call without it, the worker is given it as SERVICE_KEY), the site answers as it did, the service
//     answers 403 to a call that comes past the site, and a site whose worker has no key is refused by it: a 403 that comes through as it is. The key goes to the service in its environment and to wrangler
//     in a `.dev.vars` file of a temporary folder that is removed with it, never on a command line.
//
// Exit status 0 when every check passed, 1 when any did not. Nothing is deployed and nothing leaves this machine. Everything it starts is ended by its id.

import { spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { buildRemote, frozenRoot, pythonOf, servePages, startService, writeFixtureCatalog } from "./remote-preview.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const DIST = join(ROOT, "build", "dist-proxy");
const FOLDER = join(ROOT, "build", "proxy-check");
const PROBE = join(ROOT, "build", "dist-proxy-probe");
const KEYED = join(ROOT, "build", "dist-proxy-keyed");

let failed = 0;
function check(name, ok, detail = "") {
  if (!ok) failed += 1;
  console.log(`${ok ? "ok  " : "FAIL"}  ${name}${detail ? `: ${detail}` : ""}`);
}

let service = null;
let pages = null;
function stopAll() {
  pages?.stop();
  service?.stop();
}
for (const signal of ["SIGINT", "SIGTERM", "SIGBREAK", "SIGHUP"]) {
  process.on(signal, () => {
    stopAll();
    process.exit(1);
  });
}
process.on("exit", stopAll);

async function ask(origin, path, init = {}) {
  const answer = await fetch(origin + path, { redirect: "manual", ...init });
  return { status: answer.status, headers: answer.headers, text: await answer.text() };
}

try {
  mkdirSync(FOLDER, { recursive: true });
  const catalog = writeFixtureCatalog({ root: ROOT, folder: FOLDER });
  service = await startService({ root: ROOT, catalog, workers: 1, queue: 4, tablesRoot: frozenRoot(ROOT) });
  buildRemote({ root: ROOT, out: DIST, serviceOrigin: service.origin });
  pages = await servePages({ root: ROOT, dist: DIST });
  const site = pages.origin;
  console.log(`proxy-check: the service is on ${service.origin}, the site (wrangler pages dev) on ${site}`);

  // static files, with the headers of the site's _headers
  const home = await ask(site, "/");
  const policy = home.headers.get("content-security-policy") ?? "";
  check("a page is a static file with the headers of _headers", home.status === 200 && policy.includes("default-src 'self'") && home.headers.get("x-content-type-options") === "nosniff");
  check("the policy names no origin but the site's own", policy.includes("connect-src 'self';") && !policy.includes("127.0.0.1") && !policy.includes("http:") && !policy.includes("https:"), policy.match(/connect-src[^;]*/)?.[0]);
  const missing = await ask(site, "/nothing-here");
  check("a path with no file is the 404 page, with the same headers", missing.status === 404 && missing.text.includes("<html") && (missing.headers.get("content-security-policy") ?? "") !== "");
  const routes = JSON.parse(readFileSync(join(DIST, "_routes.json"), "utf8"));
  check("_routes.json sends only /v1/* to the worker", JSON.stringify(routes) === JSON.stringify({ version: 1, include: ["/v1/*"], exclude: [] }));

  // the routes of /v1
  const meta = await ask(site, "/v1/meta");
  check("GET /v1/meta is the service's, JSON, not cached", meta.status === 200 && meta.headers.get("content-type") === "application/json" && meta.headers.get("cache-control") === "no-store" && JSON.parse(meta.text).versions !== undefined);
  const nothing = await ask(site, "/v1/nothing");
  check("another path under /v1 is a JSON 404", nothing.status === 404 && JSON.parse(nothing.text).error.code === "not-found");
  const wrong = await ask(site, "/v1/meta", { method: "POST", body: "{}" });
  check("another method on a route is a JSON 405 that says which", wrong.status === 405 && wrong.headers.get("allow") === "GET" && JSON.parse(wrong.text).error.code === "method-not-allowed");
  const big = await ask(site, "/v1/best-kit", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pad: "x".repeat(17 * 1024) }) });
  check("a body over the limit is a JSON 413", big.status === 413 && JSON.parse(big.text).error.code === "too-large");
  const cookie = await ask(site, "/v1/meta", { headers: { Cookie: "session=secret", Authorization: "Bearer secret" } });
  check("a request with a cookie and an authorization is answered, and sets no cookie", cookie.status === 200 && !cookie.headers.has("set-cookie"));

  // the smoke check of the service, through the site
  const release = JSON.parse(meta.text).versions.data_release;
  const smoke = spawnSync(pythonOf(ROOT), ["-I", join(ROOT, "scripts", "service-smoke.py"), site, "--expect-release", release], { cwd: ROOT, encoding: "utf8", timeout: 600_000 });
  const lines = smoke.stdout.trim().split(/\r?\n/);
  check("the smoke check passes through the site", smoke.status === 0, lines.at(-1));
  for (const line of lines) if (line.startsWith("FAIL")) console.log(`      ${line}`);
  check("the Upgrade stream went through it to its done line", lines.some((line) => line.startsWith("ok") && line.includes("upgrade stream")), lines.find((line) => line.includes("upgrade stream")));

  // which paths reach the worker: the same folder with a worker that answers 418 to whatever reaches it, and never gives a request to the static files
  rmSync(PROBE, { recursive: true, force: true });
  cpSync(DIST, PROBE, { recursive: true });
  writeFileSync(join(PROBE, "_worker.js"), 'export default { fetch: () => new Response("the worker", { status: 418 }) };\n');
  const probe = await servePages({ root: ROOT, dist: PROBE });
  try {
    const [page, trio, data, asset, route, other] = await Promise.all(["/", "/trio/pal-mnk-ber/", "/data/pal-mnk-ber/wiki-own.json", "/engine-manifest.json", "/v1/meta", "/v1/anything"].map((path) => ask(probe.origin, path)));
    check("only /v1/* reaches the worker: pages, data and the manifest are static files", [page, trio, data, asset].every((answer) => answer.status === 200 && answer.text !== "the worker"), [page, trio, data, asset].map((answer) => answer.status).join(" "));
    check("and every path under /v1/ does", route.status === 418 && other.status === 418, `${route.status} ${other.status}`);
  } finally {
    probe.stop();
  }

  // a key between the proxy and the service (a random one, for this run: it is not printed, and is the value of nothing)
  const key = randomBytes(24).toString("hex");
  const keyed = await startService({ root: ROOT, catalog, workers: 1, queue: 4, proxyKey: key, tablesRoot: frozenRoot(ROOT) });
  let withKey = null;
  let withoutKey = null;
  try {
    buildRemote({ root: ROOT, out: KEYED, serviceOrigin: keyed.origin });
    withKey = await servePages({ root: ROOT, dist: KEYED, bindings: { SERVICE_KEY: key } });
    withoutKey = await servePages({ root: ROOT, dist: KEYED });
    const through = await ask(withKey.origin, "/v1/meta");
    check("with the key, the site's worker passes /v1/meta through to a service that has one", through.status === 200 && JSON.parse(through.text).versions !== undefined, `${through.status}`);
    const keyedSmoke = spawnSync(pythonOf(ROOT), ["-I", join(ROOT, "scripts", "service-smoke.py"), withKey.origin], { cwd: ROOT, encoding: "utf8", timeout: 600_000 });
    check("the smoke check passes through the site to the keyed service", keyedSmoke.status === 0, keyedSmoke.stdout.trim().split(/\r?\n/).at(-1));
    const direct = await ask(keyed.origin, "/v1/meta");
    check("a call that comes past the site is refused by the service, 403, with its fixed sentence", direct.status === 403 && JSON.parse(direct.text).error?.code === "forbidden", `${direct.status}`);
    const guess = await ask(keyed.origin, "/v1/meta", { headers: { "X-TrioForge-Proxy": "a guess" } });
    check("and so is a call with a wrong key", guess.status === 403, `${guess.status}`);
    const visitor = await ask(withKey.origin, "/v1/meta", { headers: { "X-TrioForge-Proxy": "a guess" } });
    check("a key that a visitor sends is not passed on: the worker's own is", visitor.status === 200, `${visitor.status}`);
    const none = await ask(withoutKey.origin, "/v1/meta", { headers: { "X-TrioForge-Proxy": key } });
    check("a worker with no key is refused by the keyed service, and a key a visitor sends does not make up for it", none.status === 403 && JSON.parse(none.text).error?.code === "forbidden", `${none.status}`);
    check("the value of the key is in no answer of the site or of the service", ![through.text, direct.text, guess.text, visitor.text, none.text].some((text) => text.includes(key)));
  } finally {
    withKey?.stop();
    withoutKey?.stop();
    keyed.stop();
  }

  // a service that is not there
  service.stop();
  service = null;
  await new Promise((done) => setTimeout(done, 500));
  const gone = await ask(site, "/v1/meta");
  const body = (() => {
    try {
      return JSON.parse(gone.text);
    } catch {
      return {};
    }
  })();
  check("a service that is not there is the JSON unavailable answer", gone.status === 502 && body.error?.code === "unavailable" && body.error?.message === "The calculation is not available now.", `${gone.status}`);
  const stillHome = await ask(site, "/");
  check("the pages are still served", stillHome.status === 200);
} catch (error) {
  failed += 1;
  console.log(`FAIL  proxy-check: ${error.message}`);
} finally {
  stopAll();
}
console.log(failed === 0 ? "proxy-check: every check passed" : `proxy-check: ${failed} check(s) failed`);
process.exit(failed === 0 ? 0 : 1);
