// Build the site as a remote build and serve it, with the page's calls to the kit service passed on to the service, so that the page and the service are one origin:
//
//   node scripts/preview-remote.mjs [RESULTS_FOLDER] [--service http://127.0.0.1:8790]
//
// Run the service first for real results (the catalog the results were made from):
//
//   PYTHONPATH=pipeline TRIOFORGE_CATALOG=derived/catalog.json .venv/bin/python -m uvicorn trioforge.service.app:create_app --factory --port 8790
//
// With no --service the script starts the service itself, on a free port, over the invented catalog of the synthetic fixture, and serves the fixture's pages (the results folder is then the fixture's:
// another folder needs a service of its own). The site goes into build/dist-remote (git ignores it; $TRIOFORGE_PREVIEW_DIST names another folder, never site/dist) with --noindex, as a remote build, and is
// served on http://127.0.0.1:8788/ until you press Ctrl+C. A page that is served from another origin than the service's is not the way to look at it: the service answers a page of another origin only when its
// settings list that origin ($TRIOFORGE_SERVICE_CORS, empty by default), and a build whose service address is the origin of another site (--service-address) names it in the policy of the page.
//
// Other variables: TRIOFORGE_PREVIEW_PORT (the port to serve on, 8788), TRIOFORGE_RESULTS (the results folder), TRIOFORGE_NO_ITEM_CATALOG=1 (build real results without the item catalog),
// TRIOFORGE_SOURCES_MANIFEST (a sources manifest other than the default), TRIOFORGE_PYTHON (the Python that builds and runs the service).

import { mkdirSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { distFolder } from "./preview-plan.mjs";
import { buildRemote, frozenRoot, serveRemote, startService, writeFixtureCatalog } from "./remote-preview.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const FIXTURE = join(ROOT, "fixtures", "site", "results");

function fail(message) {
  console.error(`preview-remote: ${message}`);
  process.exit(2);
}

const args = process.argv.slice(2);
if (args.includes("-h") || args.includes("--help")) {
  console.log("usage: node scripts/preview-remote.mjs [RESULTS_FOLDER] [--service URL]   (see the comment at the top of the script)");
  process.exit(0);
}
let service;
const positional = [];
for (let at = 0; at < args.length; at += 1) {
  if (args[at] === "--service") {
    service = args[(at += 1)];
    if (service === undefined) fail("--service needs the origin of the service, such as http://127.0.0.1:8790");
  } else positional.push(args[at]);
}
if (positional.length > 1) fail("expected at most one argument besides --service: the results folder");
const port = Number(process.env.TRIOFORGE_PREVIEW_PORT ?? 8788);
if (!Number.isInteger(port) || port < 1 || port > 65535) fail("TRIOFORGE_PREVIEW_PORT must be a port number");
if (service !== undefined && !/^https?:\/\/[A-Za-z0-9.-]+(:[0-9]{1,5})?$/.test(service)) fail("the service is an origin such as http://127.0.0.1:8790, with no path");

const given = positional[0] ?? process.env.TRIOFORGE_RESULTS;
const results = given ? resolve(given) : FIXTURE;
const usingFixture = relative(FIXTURE, results) === "";
if (service === undefined && !usingFixture) fail("results other than the synthetic fixture need a service over their catalog: start it and give --service (see the top of the script)");
let dist;
try {
  dist = distFolder(ROOT, { ...process.env, TRIOFORGE_PREVIEW_DIST: process.env.TRIOFORGE_PREVIEW_DIST ?? "build/dist-remote" });
} catch (error) {
  fail(error.message);
}

let started = null;
let server = null;
function stop() {
  started?.stop();
}
for (const signal of ["SIGINT", "SIGTERM", "SIGBREAK", "SIGHUP"]) {
  process.on(signal, () => {
    stop();
    process.exit(0);
  });
}
process.on("exit", stop);

try {
  if (service === undefined) {
    const catalog = writeFixtureCatalog({ root: ROOT, folder: join(ROOT, "build", "preview-remote") });
    started = await startService({ root: ROOT, catalog, workers: 1, queue: 4, quiet: false, tablesRoot: frozenRoot(ROOT) });
    service = started.origin;
    console.log(`preview-remote: the kit service is on ${service} (the invented catalog of the fixture, the rules and client tables of fixtures/frozen-level-50)`);
  }
  mkdirSync(dirname(dist), { recursive: true });
  buildRemote({
    root: ROOT,
    results,
    out: dist,
    noItemCatalog: usingFixture || process.env.TRIOFORGE_NO_ITEM_CATALOG === "1",
    sourcesManifest: process.env.TRIOFORGE_SOURCES_MANIFEST ? resolve(process.env.TRIOFORGE_SOURCES_MANIFEST) : usingFixture ? join(ROOT, "fixtures", "site", "sources-manifest.json") : undefined,
  });
  server = await serveRemote({ dist, service, port });
  console.log(`preview-remote: serving ${dist} on ${server.origin}/ with /v1/ passed on to ${service}`);
} catch (error) {
  stop();
  fail(error.message);
}
