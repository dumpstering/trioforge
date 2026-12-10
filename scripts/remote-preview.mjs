// The pieces of the preview of a remote build (scripts/preview-remote.mjs and tests-e2e/remote.spec.mjs): the build of the site that asks the kit service, a small server that serves it with the headers of
// site/_headers and passes /v1/ on to the service (so that the page and the service are one origin, and the page needs no CORS), and the start of the service itself on a free port.
//
//   buildRemote({root, results, out, service, ...})       python -m trioforge.site.build --engine remote, as scripts/preview.mjs builds a preview (--noindex; the fixture has no item catalog)
//   serveRemote({dist, service, port})                    {origin, close()}: the folder `dist` on 127.0.0.1, with the headers of its `_headers` file, and /v1/ passed on to `service`
//   makeLevel55({root, folder})                            {results, catalog, expect}: the level-55 results of the fixture (the real precompute, live rules), the catalog and what Python answers for them; level55Made(folder) says whether a folder was made whole
//   startService({root, catalog, port, tablesRoot})        {origin, stop()}: the kit service on 127.0.0.1, over the catalog and the tables of `tablesRoot` (the checkout's when none), ready when it answers GET /v1/meta
//   servePages({root, dist, port, bindings})               {origin, stop()}: `wrangler pages dev` on a built folder, as Cloudflare Pages serves it (its _headers, its _routes.json, its _worker.js); a binding (a secret of the
//                                                          worker, such as the throwaway key of a local check) goes to wrangler in a `.dev.vars` file of a temporary folder that is removed with it, never on a command line
//
// Nothing here is part of the site. A process is ended by its id (the service and its workers with `taskkill /T` on Windows), never by its name.

import { spawn, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { chmodSync, createReadStream, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import http from "node:http";
import net from "node:net";
import { tmpdir } from "node:os";
import { delimiter, extname, join, normalize, relative, resolve } from "node:path";

const TYPES = new Map([
  [".html", "text/html; charset=utf-8"],
  [".js", "text/javascript; charset=utf-8"],
  [".css", "text/css; charset=utf-8"],
  [".json", "application/json"],
  [".png", "image/png"],
  [".svg", "image/svg+xml"],
  [".ico", "image/x-icon"],
  [".txt", "text/plain; charset=utf-8"],
  [".xml", "application/xml"],
  [".wasm", "application/wasm"],
  [".webmanifest", "application/manifest+json"],
]);
/** What a proxy does not pass on, in either direction (RFC 9110, section 7.6.1). */
const HOP_BY_HOP = new Set(["connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailer", "transfer-encoding", "upgrade"]);

/** The blocks of a `_headers` file: `[{pattern, headers: [[name, value]]}]`. A line with no indent is a path pattern, an indented line a header of the block above it. */
export function parseHeaders(text) {
  const blocks = [];
  for (const line of text.split(/\r?\n/)) {
    if (line.trim() === "" || line.trim().startsWith("#")) continue;
    if (!/^\s/.test(line)) {
      blocks.push({ pattern: line.trim(), headers: [] });
      continue;
    }
    const at = line.indexOf(":");
    if (blocks.length === 0 || at < 0) continue;
    blocks.at(-1).headers.push([line.slice(0, at).trim(), line.slice(at + 1).trim()]);
  }
  return blocks;
}

/** Whether a path is one of a pattern of `_headers`: a path, or a path with a `*` for the rest. */
const matches = (pattern, path) => (pattern.endsWith("*") ? path.startsWith(pattern.slice(0, -1)) : path === pattern);

/** The headers a path gets: the headers of every block whose pattern holds it, in the order of the file. */
export function headersFor(blocks, path) {
  return blocks.filter((block) => matches(block.pattern, path)).flatMap((block) => block.headers);
}

/** The file of a path in `dist`: the path itself, or its index.html when it ends with a slash or names a folder; null for a path that leaves the folder or has no file. */
function fileOf(dist, path) {
  let decoded;
  try {
    decoded = decodeURIComponent(path);
  } catch {
    return null;
  }
  if (decoded.includes("\0") || decoded.includes("\\")) return null;
  const target = normalize(join(dist, decoded.endsWith("/") ? `${decoded}index.html` : decoded));
  const inside = relative(dist, target);
  if (inside.startsWith("..") || resolve(inside) === inside) return null;
  return existsSync(target) && statSync(target).isFile() ? target : null;
}

/**
 * Serve `dist` on 127.0.0.1 (`port` 0 for a free one) as Cloudflare Pages does for this site: the headers of `_headers` for each path, a path that names a folder redirected to its slash, the 404 page for a
 * path that has no file, and every request under /v1/ passed on to `service` (the origin of the kit service, `http://127.0.0.1:8790`): the body goes up as it arrives and the answer comes back as it is made (a
 * stream of lines is not held back), and a page that goes away closes the connection to the service, which ends the job.
 */
export function serveRemote({ dist, service, port = 0 }) {
  const root = resolve(dist);
  const blocks = existsSync(join(root, "_headers")) ? parseHeaders(readFileSync(join(root, "_headers"), "utf8")) : [];
  const upstream = new URL(service);
  const send = (response, status, headers, path, body) => {
    const sent = {};
    for (const [name, value] of headersFor(blocks, path)) sent[name] = sent[name] === undefined ? value : `${sent[name]}, ${value}`;
    response.writeHead(status, { ...sent, ...headers });
    response.end(body);
  };

  function pass(request, response) {
    const headers = Object.fromEntries(Object.entries(request.headers).filter(([name]) => !HOP_BY_HOP.has(name) && name !== "host"));
    const forwarded = http.request({ hostname: upstream.hostname, port: upstream.port, path: request.url, method: request.method, headers }, (answer) => {
      const back = Object.fromEntries(Object.entries(answer.headers).filter(([name]) => !HOP_BY_HOP.has(name)));
      response.writeHead(answer.statusCode, back);
      answer.pipe(response);
      answer.on("error", () => response.destroy());
    });
    forwarded.on("error", () => {
      if (!response.headersSent) {
        response.writeHead(502, { "Content-Type": "application/json", "Cache-Control": "no-store" });
        response.end(JSON.stringify({ error: { code: "internal", message: "The service is not there." } }));
      } else response.destroy();
    });
    // a page that goes away (a Stop, a closed tab) ends the job at the service: its connection is closed
    response.on("close", () => {
      if (!response.writableFinished) forwarded.destroy();
    });
    request.pipe(forwarded);
  }

  const server = http.createServer((request, response) => {
    const path = (request.url ?? "/").split("?")[0];
    if (path === "/v1" || path.startsWith("/v1/")) {
      pass(request, response);
      return;
    }
    if (request.method !== "GET" && request.method !== "HEAD") {
      send(response, 405, { Allow: "GET, HEAD" }, path, "");
      return;
    }
    const file = fileOf(root, path);
    if (file !== null) {
      const headers = { "Content-Type": TYPES.get(extname(file)) ?? "application/octet-stream" };
      const sent = {};
      for (const [name, value] of headersFor(blocks, path)) sent[name] = sent[name] === undefined ? value : `${sent[name]}, ${value}`;
      response.writeHead(200, { ...sent, ...headers });
      if (request.method === "HEAD") response.end();
      else createReadStream(file).pipe(response);
      return;
    }
    if (!path.endsWith("/") && fileOf(root, `${path}/`) !== null) {
      send(response, 308, { Location: `${path}/${(request.url ?? "").slice(path.length)}` }, path, "");
      return;
    }
    const missing = fileOf(root, "/404.html");
    send(response, 404, { "Content-Type": "text/html; charset=utf-8" }, path, missing === null ? "not found" : readFileSync(missing));
  });
  return new Promise((resolveStart, reject) => {
    server.once("error", reject);
    server.listen(port, "127.0.0.1", () => {
      server.off("error", reject);
      const { port: bound } = server.address();
      resolveStart({
        origin: `http://127.0.0.1:${bound}`,
        close: () => new Promise((done) => (server.closeAllConnections(), server.close(() => done()))),
      });
    });
  });
}

/** A port that is free on 127.0.0.1 now. */
export function freePort() {
  return new Promise((resolvePort, reject) => {
    const probe = net.createServer();
    probe.once("error", reject);
    probe.listen(0, "127.0.0.1", () => {
      const { port } = probe.address();
      probe.close(() => resolvePort(port));
    });
  });
}

/** The Python of the repository (the `.venv` one, as scripts/preview.mjs finds it), or the one named by $TRIOFORGE_PYTHON. */
export function pythonOf(root) {
  if (process.env.TRIOFORGE_PYTHON) return process.env.TRIOFORGE_PYTHON;
  const venv = process.platform === "win32" ? join(root, ".venv", "Scripts", "python.exe") : join(root, ".venv", "bin", "python");
  if (existsSync(venv)) return venv;
  return process.platform === "win32" ? "python" : "python3";
}

const pythonEnv = (root, more = {}) => ({ ...process.env, PYTHONPATH: [join(root, "pipeline"), process.env.PYTHONPATH].filter(Boolean).join(delimiter), PYTHONUTF8: "1", ...more });

const FIXTURE_RESULTS = (root) => join(root, "fixtures", "site", "results");
const FIXTURE_SOURCES = (root) => join(root, "fixtures", "site", "sources-manifest.json");
/** The frozen level-50 root (`fixtures/frozen-level-50`): the rules and the client tables the committed fixtures belong to, laid out like the checkout. A build of the fixture results is built with its rules file, and the service that answers for the fixture reads its tables from it. */
export const frozenRoot = (root) => join(root, "fixtures", "frozen-level-50");

/**
 * Build the site as a remote build (`--engine remote`) into `out`: a preview (`--noindex`), from `results` (the synthetic fixture by default, which has no item catalog and its own sources manifest), for the service
 * at `address` (a path of the site, `/v1`, which the server above passes on, or the origin of another). The fixture results are built with the frozen rules and the frozen racial abilities (`rules`, `racials`; other results with the checkout's, which is what they were made with). Throws when the build fails.
 */
export function buildRemote({ root, results = FIXTURE_RESULTS(root), out, address = "/v1", serviceOrigin, noItemCatalog = results === FIXTURE_RESULTS(root), sourcesManifest = noItemCatalog ? FIXTURE_SOURCES(root) : undefined, rules = results === FIXTURE_RESULTS(root) ? join(frozenRoot(root), "rules", "rules.json") : undefined, racials = results === FIXTURE_RESULTS(root) ? join(frozenRoot(root), "derived", "racials.json") : undefined }) {
  // (with a service origin the page asks /v1 of its own origin, which the site's worker passes on: the build takes the origin and no address)
  const args = ["-m", "trioforge.site.build", "--results", results, "--out", out, "--noindex", "--engine", "remote", ...(serviceOrigin ? ["--service-origin", serviceOrigin] : ["--service-address", address])];
  if (noItemCatalog) args.push("--no-item-catalog");
  if (sourcesManifest) args.push("--sources-manifest", sourcesManifest);
  if (rules) args.push("--rules", rules);
  if (racials) args.push("--racials", racials);
  const made = spawnSync(pythonOf(root), args, { cwd: root, stdio: "inherit", env: pythonEnv(root) });
  if (made.error || made.status !== 0) throw new Error(`the remote build failed${made.error ? `: ${made.error.message}` : ` (exit status ${made.status})`}`);
}

/** The invented catalog of the site fixture, written under `folder` (the catalog the fixture's pages were made from, which the service answers over); the path of the file. */
export function writeFixtureCatalog({ root, folder }) {
  mkdirSync(folder, { recursive: true });
  const made = spawnSync(pythonOf(root), [join(root, "pipeline", "tests", "invented_catalog.py"), folder], { cwd: root, encoding: "utf8", env: pythonEnv(root, { PYTHONPATH: [join(root, "pipeline"), join(root, "pipeline", "tests")].join(delimiter) }) });
  if (made.error || made.status !== 0) throw new Error(`could not write the catalog of the fixture: ${made.stderr ?? made.error?.message}`);
  return made.stdout.trim().split(/\r?\n/).at(-1);
}

/** The mark that the maker of the level-55 results writes last (pipeline/tests/level55_fixture.py: COMPLETE): a folder that has it was made whole. */
export const LEVEL55_MARK = "complete.json";
/** The level of the results the maker makes (pipeline/tests/level55_fixture.py: LEVEL). */
const LEVEL55 = 55;
/** What a file says, as a document, or null when there is no such file or it is not one. */
function documentOf(path) {
  try {
    return JSON.parse(readFileSync(path, "utf8"));
  } catch {
    return null;
  }
}
const isDocument = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
const isText = (value) => typeof value === "string" && value !== "";
const isFolder = (path) => {
  try {
    return statSync(path).isDirectory();
  } catch {
    return false;
  }
};
const isFile = (path) => {
  try {
    return statSync(path).isFile();
  } catch {
    return false;
  }
};
/** The files of `pipeline/tests` that the mark records the SHA-256 of (pipeline/tests/level55_fixture.py: MAKER_FILES): the maker, and the three files the invented catalog and the grid come from. */
export const LEVEL55_MAKER_FILES = ["level55_fixture.py", "engine_fixture.py", "shard_fixture.py", "precompute_items.py"];
/** The SHA-256 of the bytes of a file in lower-case hexadecimal, or null when it cannot be read. */
function sha256Of(path) {
  try {
    return createHash("sha256").update(readFileSync(path)).digest("hex");
  } catch {
    return null;
  }
}

/**
 * Whether a folder of level-55 results was made whole AND is the one asked for, so that it may be used again; any other folder is made again. It has the mark of the maker, and the mark says what the folder is and what
 * made it: level 55, the variant of the catalog asked for (`variant`, the base catalog when it is not given), the rules of `root` (its `rules/rules.json`: `rules_version` is that file's `version`, and `rules_sha256` is
 * the SHA-256 of its bytes), the data release of the folder's own `expect.json` (which comes from the invented catalog through Python's engine: no file of the tree gives it to this script), and `maker_sha256`, a map from
 * the name of each file of `LEVEL55_MAKER_FILES` (and no other name) to the SHA-256 of that file of the root, at `pipeline/tests/` (the maker's own files at the time it ran: an edit of the invented catalog or of the grid
 * with no change of a version string is an edit of one of them). `rules_version` and `data_release` have to be a text that is not empty on both sides, and a file of the root that cannot be read is a refusal; and the files of
 * the set are there, each a file and not a folder (`results/` with its `items.json`, `catalog.json`, `expect.json`, `sources-manifest.json`). A folder with no mark (a run that stopped, or one of an older maker, whose mark has no hashes), a mark that is
 * not a document, and a mark that says anything else, is not made whole for this ask. What the mark does not cover: `derived/client/`, the code under `pipeline/trioforge`, and the shard item rows under `fixtures/site/results`
 * that `engine_fixture.shard_items` reads. The stakes are low: a folder is kept only for the wrong worlds (tests-e2e/remote55.spec.mjs: `keep`).
 */
export function level55Made(folder, { root, variant = false } = {}) {
  if (typeof root !== "string") return false;
  const mark = documentOf(join(folder, LEVEL55_MARK));
  const expected = documentOf(join(folder, "expect.json"));
  const rules = documentOf(join(root, "rules", "rules.json"));
  if (!isDocument(mark) || !isDocument(expected) || !isDocument(rules)) return false;
  if (mark.level !== LEVEL55 || mark.variant !== Boolean(variant)) return false;
  if (!isText(rules.version) || !isText(mark.rules_version) || mark.rules_version !== rules.version) return false;
  if (!isText(expected.data_release) || !isText(mark.data_release) || mark.data_release !== expected.data_release) return false;
  const hashed = mark.maker_sha256;
  if (!isDocument(hashed)) return false;
  const names = Object.keys(hashed);
  if (names.length !== LEVEL55_MAKER_FILES.length || !LEVEL55_MAKER_FILES.every((name) => names.includes(name))) return false;
  for (const name of LEVEL55_MAKER_FILES) {
    const now = sha256Of(join(root, "pipeline", "tests", name));
    if (now === null || hashed[name] !== now) return false;
  }
  const rulesNow = sha256Of(join(root, "rules", "rules.json"));
  if (rulesNow === null || mark.rules_sha256 !== rulesNow) return false;
  return isFolder(join(folder, "results")) && isFile(join(folder, "results", "items.json")) && isFile(join(folder, "catalog.json")) && isFile(join(folder, "sources-manifest.json"));
}

/**
 * The level-55 results of the site fixture, made by the real precompute from the invented catalog with the LIVE rules and client tables of `root` (pipeline/tests/level55_fixture.py: about 25 seconds), under
 * `folder`: `{results, catalog, expect, sources}`, the folder of results (a page builds from it), the catalog the service answers over, the file of what Python answers for the same questions, and the sources manifest of the items; `variant` is the catalog with the one invented earring more that the tests of the haste rule need. The frozen level-50 root is refused by the maker.
 */
export function makeLevel55({ root, folder, variant = false }) {
  // (no folder is made here: the maker makes it once it has accepted it, and refuses a folder that lies in a tree it reads before it makes anything)
  const made = spawnSync(pythonOf(root), [join(root, "pipeline", "tests", "level55_fixture.py"), folder, ...(variant ? ["--variant"] : [])], { cwd: root, encoding: "utf8", env: pythonEnv(root, { PYTHONPATH: [join(root, "pipeline"), join(root, "pipeline", "tests")].join(delimiter) }) });
  if (made.error || made.status !== 0) throw new Error(`could not make the level-55 results: ${made.stderr ?? made.error?.message}`);
  return { results: made.stdout.trim().split(/\r?\n/).at(-1), catalog: join(folder, "catalog.json"), expect: join(folder, "expect.json"), sources: join(folder, "sources-manifest.json") };
}

/** Wait until `GET path` (`/v1/meta`, the service's) of the server answers 200, or fail after `ms`. */
async function waitForService(origin, child, ms, path = "/v1/meta", headers = {}) {
  const until = Date.now() + ms;
  for (;;) {
    if (child.exitCode !== null) throw new Error(`the server stopped at once (exit status ${child.exitCode})`);
    try {
      const answer = await fetch(`${origin}${path}`, { headers });
      if (answer.ok) return;
    } catch {
      // not up yet
    }
    if (Date.now() > until) throw new Error("the server did not come up");
    await new Promise((done) => setTimeout(done, 250));
  }
}

/**
 * Start the kit service (uvicorn over `trioforge.service.app:create_app`) on 127.0.0.1 over the catalog at `catalog`, with the workers and the queue the settings below say; resolves when it answers. `tablesRoot` is the
 * root of the rules and the client tables it reads (`TRIOFORGE_SERVICE_TABLES_ROOT`: the frozen root for the fixture, which was made at level 50; none is the checkout's). `held` is where the service has its held items from
 * (`TRIOFORGE_SERVICE_HELD`): `list`, the held list of the tables root (the frozen root holds nothing, and a copy of it may hold an item of its own), or `none`, which holds nothing: it is for the checkout's own rules over an
 * invented catalog, whose items the checkout's held list does not name (a service that cannot work its list out does not start). It is `list` for a root of its own and `none` for the checkout's, and the shell's setting is
 * never taken. `stop()` ends it by its id (and its workers with it).
 */
export async function startService({ root, catalog, port, workers = 1, queue = 4, trios = 2, cors = "", proxyKey = "", tablesRoot = "", held = tablesRoot === "" ? "none" : "list", quiet = true, wait = 120_000 }) {
  const bound = port ?? (await freePort());
  const env = pythonEnv(root, {
    TRIOFORGE_CATALOG: catalog,
    TRIOFORGE_SERVICE_WORKERS: String(workers),
    TRIOFORGE_SERVICE_QUEUE: String(queue),
    TRIOFORGE_SERVICE_TRIOS: String(trios),
    TRIOFORGE_SERVICE_CORS: cors,
    TRIOFORGE_SERVICE_PROXY_KEY: proxyKey, // (the key between the proxy and the service: empty is none, as in a local run)
    TRIOFORGE_SERVICE_TABLES_ROOT: tablesRoot, // (empty is none: the checkout's rules and client tables, never what the shell holds)
    TRIOFORGE_SERVICE_HELD: held, // (where the held items come from: see above, and never what the shell holds)
  });
  const child = spawn(pythonOf(root), ["-m", "uvicorn", "trioforge.service.app:create_app", "--factory", "--host", "127.0.0.1", "--port", String(bound), "--log-level", "warning"], {
    cwd: root,
    env,
    stdio: quiet ? "ignore" : "inherit",
  });
  const origin = `http://127.0.0.1:${bound}`;
  const stop = () => {
    if (child.exitCode !== null || child.signalCode !== null || child.pid === undefined) return;
    if (process.platform === "win32") spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
    else child.kill("SIGTERM");
  };
  try {
    await waitForService(origin, child, wait, "/v1/meta", proxyKey === "" ? {} : { "X-TrioForge-Proxy": proxyKey }); // (a service that has a key answers 403 to the call that has none)
  } catch (error) {
    stop();
    throw error;
  }
  return { origin, stop, child };
}

/** What a binding may be called and hold, to be written as a line of a `.dev.vars` file (dotenv): a name of letters, digits and underscores, and a value of one line with no space, quote, dollar sign or backslash (a dotenv file would read them). */
const BINDING_NAME = /^[A-Za-z_][A-Za-z0-9_]{0,63}$/;
const BINDING_VALUE = /^[\x21\x23\x25-\x5b\x5d-\x7e]{1,500}$/;

/** Take a folder away. A process that has just been ended (wrangler and the workerd under it) lets go of its files a moment later on Windows, so a refusal is tried again for up to 15 seconds; a folder that cannot be removed is left (it is small, under the temporary folder) and nothing is thrown, so that whatever is still to be stopped is stopped. */
function removeFolder(folder) {
  for (let attempt = 0; attempt < 75; attempt += 1) {
    try {
      rmSync(folder, { recursive: true, force: true });
      return;
    } catch {
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 200);
    }
  }
}

/**
 * The folder wrangler runs in, a new one under the temporary folder: it holds the state wrangler keeps (`.wrangler/`) and, for the bindings of the worker (its secrets, such as the throwaway key of a local check),
 * the `.dev.vars` file that wrangler reads there. A value goes in that file and nowhere else: not on the command line, where every program of the computer can read it, and not in the environment of wrangler.
 * Returns the folder and `remove()`, which takes it away.
 */
function pagesFolder(bindings) {
  for (const [name, value] of Object.entries(bindings)) {
    if (!BINDING_NAME.test(name) || typeof value !== "string" || !BINDING_VALUE.test(value)) throw new Error(`the binding ${BINDING_NAME.test(name) ? name : "(a name)"} cannot be put in a .dev.vars file: a name of letters, digits and underscores, a value of one line with no space, quote, dollar sign or backslash`);
  }
  const folder = mkdtempSync(join(tmpdir(), "trioforge-pages-"));
  if (Object.keys(bindings).length > 0) {
    const file = join(folder, ".dev.vars");
    writeFileSync(file, `${Object.entries(bindings).map(([name, value]) => `${name}="${value}"`).join("\n")}\n`, { mode: 0o600 });
    chmodSync(file, 0o600);
  }
  return { folder, remove: () => removeFolder(folder) };
}

/**
 * Serve a built folder with `wrangler pages dev` on 127.0.0.1 (`port` undefined for a free one), as Cloudflare Pages does: the headers of `_headers` for the static files, `_routes.json` to say which paths
 * reach `_worker.js`, and the worker itself. `bindings` are the secrets of the worker (SERVICE_KEY is the key between it and the service): wrangler reads them from a `.dev.vars` file of a temporary folder that
 * it runs in (see `pagesFolder`), so no value is on a command line. Resolves when the home page answers; `stop()` ends wrangler and the workerd under it by their ids and removes the folder. `output` is where
 * wrangler's own lines go ("ignore" by default).
 */
export async function servePages({ root, dist, port, bindings = {}, output = "ignore", wait = 120_000 }) {
  const wrangler = join(root, "node_modules", "wrangler", "bin", "wrangler.js");
  if (!existsSync(wrangler)) throw new Error("wrangler is not installed: run `npm ci --ignore-scripts`");
  const here = pagesFolder(bindings);
  let child;
  let stopped = false;
  const stop = () => {
    if (stopped) return;
    stopped = true;
    if (child !== undefined && child.exitCode === null && child.signalCode === null && child.pid !== undefined) {
      if (process.platform === "win32") spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
      else child.kill("SIGTERM");
    }
    here.remove();
  };
  try {
    const bound = port ?? (await freePort());
    child = spawn(process.execPath, [wrangler, "pages", "dev", resolve(dist), "--ip", "127.0.0.1", "--port", String(bound), "--compatibility-date", "2026-09-26"], {
      cwd: here.folder,
      env: { ...process.env, WRANGLER_SEND_METRICS: "false" },
      stdio: output,
    });
    const origin = `http://127.0.0.1:${bound}`;
    await waitForService(origin, child, wait, "/");
    return { origin, stop, child };
  } catch (error) {
    stop();
    throw error;
  }
}
