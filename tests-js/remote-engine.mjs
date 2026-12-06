// The browser's own client for the tests of the remote client: the real worker core on the real solver and the files of the site fixture (as tests-js/engine-weighted-modes-client.test.mjs makes it),
// so that a result of the remote client can be held to what the optimizer in the browser gives for the same request. Nothing here is a test and nothing here is read by the site.

import { JSDOM } from "jsdom";
import { createEngineClient } from "../pipeline/trioforge/site/static/engine/client.js";
import { createScenarioEngine } from "../pipeline/trioforge/site/static/engine/scenario.js";
import { createWorkerCore } from "../pipeline/trioforge/site/static/engine/worker.js";
import { BASE, makeSite, siteFetch } from "./engine-site-fixture.mjs";
import { PAGE } from "./remote-harness.mjs";

/** A worker object for the engine's client: the core of a real worker behind it. */
class FakeWorker {
  constructor(core) {
    this.core = core;
    this.terminated = false;
    this.onmessage = null;
    this.onerror = null;
    this.onmessageerror = null;
    core.attach((message) => queueMicrotask(() => !this.terminated && this.onmessage?.({ data: structuredClone(message) })));
  }

  postMessage(data) {
    const copy = structuredClone(data);
    queueMicrotask(() => !this.terminated && this.core.handle(copy));
  }

  terminate() {
    this.terminated = true;
  }
}

/** The browser's own client over the real worker core and the real solver (`highs` is what `await loadHighs()` gives), with the files of the site fixture; the question is answered yes. */
export function engineClient(highs) {
  const site = makeSite();
  const fetching = siteFetch(site);
  const dom = new JSDOM('<!doctype html><html><body><main id="main"></main></body></html>', { url: PAGE });
  const pageFetch = async (url) => {
    const path = String(url);
    const text = path === "/engine-manifest.json" ? JSON.stringify(site.manifestJson) : path.startsWith("/engine-trios/") ? JSON.stringify(site.trioJson[path.slice("/engine-trios/".length).replace(/\.json$/, "")]) : undefined;
    if (text === undefined) return { ok: false, status: 404, text: async () => "not found" };
    return { ok: true, status: 200, text: async () => text };
  };
  const createWorker = () => {
    const engine = createScenarioEngine({ highs, fetchImpl: fetching.fetchImpl, baseUrl: BASE });
    let sink = () => {};
    const core = createWorkerCore({
      post: (message) => sink(message),
      loadManifest: async () => site.manifest,
      loadEngine: async () => ({
        version: "1.15.3",
        wasm: site.manifest.wasm.sha256,
        async solveModel() {
          throw new Error("no model here");
        },
        equipNow: (request, options) => engine.equipNow(request, options),
        farmPath: (request, options) => engine.farmPath(request, options),
        bestSets: (request, options) => engine.bestSets(request, options),
        everySlot: (request, options) => engine.everySlot(request, options),
        bestKit: (request, options) => engine.bestKit(request, options),
      }),
    });
    core.attach = (fn) => {
      sink = fn;
    };
    return new FakeWorker(core);
  };
  return createEngineClient({ window: dom.window, document: dom.window.document, fetch: pageFetch, createWorker, consent: { ask: async () => true }, trustedTypes: null });
}
