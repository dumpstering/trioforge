// What the tests of the remote client share: the manifest of a remote build of the site fixture, a fetch that stands for the service (it records what it is sent and answers from the committed answers, or
// from a script), and the remote client and evaluator made over it. Nothing here is a test and nothing here is read by the site.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { JSDOM } from "jsdom";
import { createEngineClient } from "../pipeline/trioforge/site/static/remote/client.js";
import { createKit } from "../pipeline/trioforge/site/static/remote/kitvalue.js";
import { createService } from "../pipeline/trioforge/site/static/remote/transport.js";
import { ORIGIN, RELEASE, SLUG, makeSite } from "./engine-site-fixture.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
export const PAGE = `${ORIGIN}/trio/${SLUG}/`;
export const ADDRESS = "/v1";
/** The release and the rules version the fixture's pages are built for, as a remote build stamps them on the main element (`data-release` and, beside `data-engine="remote"`, `data-rules-version`), and the service's answers of the fixture say. */
export const PAGE_RELEASE = RELEASE.data_release;
export const PAGE_RULES = RELEASE.rules_version;

/** A page of the fixture as a remote build writes its main element: the release and the rules version it was built for (`release` and `rules` say others, null leaves the attribute out). */
export function remotePage({ release = PAGE_RELEASE, rules = PAGE_RULES } = {}) {
  const stamped = `${release === null ? "" : ` data-release="${release}"`} data-engine="remote"${rules === null ? "" : ` data-rules-version="${rules}"`}`;
  return new JSDOM(`<!doctype html><html><body><main id="main" data-page="trio"${stamped}></main></body></html>`, { url: PAGE });
}

/** The manifest a remote build writes (version 2 with a `service`, and no solver): the fixture's release, item table and trios, and the remote client and evaluator in the places of the optimizer's. */
export function remoteManifest(site = makeSite(), address = ADDRESS) {
  const { highs: _highs, worker: _worker, wasm: _wasm, ...rest } = site.manifestJson;
  return {
    ...rest,
    client: { path: "/assets/engine/client-AAAAAAAA.js", bytes: 9000, gzip: 3000 },
    kitvalue: { path: "/assets/engine/kitvalue-CCCCCCCC.js", bytes: 5000, gzip: 2000, sha256: "c".repeat(64) },
    service: { address },
  };
}

const json = (value, status = 200, headers = {}) => new Response(JSON.stringify(value), { status, headers: { "content-type": "application/json", ...headers } });

/** A body that comes in pieces of `size` bytes (a stream of lines does not arrive on a line boundary). */
function pieces(text, size) {
  const bytes = new TextEncoder().encode(text);
  let at = 0;
  return new ReadableStream({
    pull(controller) {
      if (at >= bytes.length) {
        controller.close();
        return;
      }
      controller.enqueue(bytes.slice(at, at + size));
      at += size;
    },
  });
}

/** The response of the service to a recorded answer: an object (one JSON document) or a list of parts (one JSON object a line). */
export function responseOf(answer, { size = 97 } = {}) {
  if (Array.isArray(answer)) return new Response(pieces(answer.map((part) => `${JSON.stringify(part)}\n`).join(""), size), { status: 200, headers: { "content-type": "application/x-ndjson" } });
  return json(answer);
}

/**
 * A fetch that stands for the site and the service. It serves the manifest of a remote build, answers a POST to the service from `answers` (a Map from the text of the body to the recorded answer, or a
 * function of the path and the body that gives a Response, an answer or undefined for none) and records every call in `calls` as `{path, body, init}`. A body the answers do not have is a 599.
 */
export function serviceFetch({ manifest = remoteManifest(), answers = new Map(), size } = {}) {
  const calls = [];
  const fetchImpl = async (url, init = {}) => {
    const address = new URL(String(url), PAGE);
    if (address.pathname === "/engine-manifest.json") return new Response(JSON.stringify(manifest), { status: 200, headers: { "content-type": "application/json" } });
    if (!address.pathname.startsWith(`${ADDRESS}/`) || init.method !== "POST") return new Response("not found", { status: 404 });
    const path = address.pathname.slice(ADDRESS.length);
    calls.push({ path, body: init.body, init });
    if (init.signal?.aborted) throw new DOMException("aborted", "AbortError");
    const made = await (typeof answers === "function" ? answers(path, init.body, init) : answers.get(init.body)); // (a function may hold the answer back: a promise)
    if (made instanceof Response) return made;
    if (made === undefined) return json({ error: { code: "internal", message: "no answer was recorded for this request" } }, 599);
    return responseOf(made, { size });
  };
  return { calls, fetchImpl };
}

/** A page of the fixture, and the remote client over a service fetch (the question is answered yes unless `consent` says otherwise). */
export function remoteClient({ manifest, answers, size, consent = { ask: async () => true, updated() {}, close() {} }, storage = null, release, rules, ...more } = {}) {
  const dom = remotePage({ release, rules });
  const served = serviceFetch({ manifest, answers, size });
  const client = createEngineClient({ window: dom.window, document: dom.window.document, fetch: served.fetchImpl, consent, storage, ...more });
  return { ...served, client, dom };
}

/** The remote evaluator over a service fetch (the visitor has agreed to the calls unless `consent` is another: remote-consent.test.mjs holds what is done without the yes). */
export function remoteKit({ manifest, answers, size, consent = { granted: () => true, grant() {} }, release, rules } = {}) {
  const served = serviceFetch({ manifest, answers, size });
  const dom = remotePage({ release, rules });
  const service = createService({ fetch: served.fetchImpl, window: dom.window, location: PAGE });
  return { ...served, kit: createKit(service, { consent }), dom };
}

export const readJson = (path) => JSON.parse(readFileSync(resolve(ROOT, path), "utf8"));

/** A walk of the motes as plain data, as tests-js/kit-reference.mjs writes it for the browser's: an exact value is its reduced "p/q" text. */
export function plainWalk(walk, buffs, exact) {
  const steps = [];
  for (let step = walk.step(); step !== null; step = walk.step()) {
    steps.push({
      index: step.index,
      place: step.place,
      key: step.key,
      from: step.from,
      to: step.to,
      motes: step.motes,
      spent: step.spent,
      gain: step.gain.toString(),
      F: step.F.toString(),
      moved: step.moved.map(([name, amount]) => [name, amount.toString()]),
    });
  }
  return { buffs, exact, start: walk.start.toString(), steps, ending: walk.ending(), left: walk.left(), spent: walk.spent(), nextRun: walk.nextRun() };
}

/**
 * Run a case of tests-js/remote-cases.mjs through the remote client (or the remote evaluator) over a service fetch: `{result, steps, calls, error}`. A call that fails leaves `error` and the calls
 * that were made (a case is run with no answers to write down what the client sends).
 */
export async function driveRemote(c, options = {}) {
  const steps = [];
  if (c.call === "runScenario") {
    const made = remoteClient(options);
    try {
      const result = await made.client.runScenario(structuredClone(c.request), { onStep: (step) => steps.push(step) });
      return { result, steps, calls: made.calls };
    } catch (error) {
      return { error, steps, calls: made.calls };
    } finally {
      made.client.dispose();
    }
  }
  const made = remoteKit(options);
  try {
    if (c.call === "moteWalkOf") {
      const { chosen, motes, ...shown } = c.args;
      let exact = null;
      if (c.findBuffs) {
        // the page finds the buffs of the kit first, and holds them fixed
        const found = await made.kit.bestBuffsOfKit(shown);
        exact = found.exact;
        steps.push(found);
      }
      const held = c.findBuffs ? c.reference.browser.buffs : chosen;
      const walk = await made.kit.moteWalkOf({ ...shown, chosen: held, motes });
      return { result: plainWalk(walk, held, exact), steps, calls: made.calls };
    }
    return { result: await made.kit[c.call](structuredClone(c.args)), steps, calls: made.calls };
  } catch (error) {
    return { error, steps, calls: made.calls };
  }
}

/**
 * The fields of a result that differ between the two clients on purpose: the time. The browser's engine times its own solve in the worker, the service times its work and leaves out what the connection
 * took, and the fixture holds the service's time as 0. Nothing else may differ: a field of a result is the same document in both.
 */
export const DIFFERENCES = Object.freeze(["elapsedMs"]);

/** A result without the fields that differ on purpose (a step as well; the field is taken out of a copy, and out of a list of steps). */
export const comparable = (value) => {
  if (Array.isArray(value)) return value.map(comparable);
  if (value === null || typeof value !== "object") return value;
  return Object.fromEntries(Object.entries(value).filter(([name]) => !DIFFERENCES.includes(name)).map(([name, item]) => [name, comparable(item)]));
};
