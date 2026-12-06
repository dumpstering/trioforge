// What a remote build loads: the remote client and the remote evaluator are bundles of their own (the page loads them from the manifest, in the places of the optimizer's client and evaluator), and they hold
// no worker, no solver, no model builder and no evaluator. The modules they do hold are small and are named here: the protocol that checks a request and a reply, the readers of the manifest, exact fractions
// and the plain-data helper.

import { dirname, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";
import { describe, expect, it } from "vitest";

const STATIC = resolve(dirname(fileURLToPath(import.meta.url)), "../pipeline/trioforge/site/static");

/** The files of the site's own code that a bundle of `entry` is made of, relative to the static folder, and the packages it imports. */
async function inputsOf(entry) {
  const made = await build({ entryPoints: [resolve(STATIC, entry)], bundle: true, write: false, metafile: true, format: "esm", platform: "browser", logLevel: "silent", external: ["node:*"] });
  return Object.keys(made.metafile.inputs).map((path) => relative(STATIC, resolve(path)).split("\\").join("/")).sort();
}

const KEPT = ["engine/manifest.js", "engine/plain.js", "engine/protocol.js", "engine/rational.js"];

describe("what a remote build's scripts are made of", () => {
  it("is, for the client, its own modules (the session's yes is one of them, which the evaluator shares) and four small ones of the engine: nothing of the worker, the solver, the model builder or the evaluator", async () => {
    expect(await inputsOf("remote/client.js")).toEqual([...KEPT, "remote/client.js", "remote/consent.js", "remote/service.js", "remote/transport.js"].sort());
  });

  it("is, for the evaluator, its own modules and the same small ones", async () => {
    expect(await inputsOf("remote/kitvalue.js")).toEqual([...KEPT, "remote/consent.js", "remote/kitvalue.js", "remote/service.js", "remote/transport.js"].sort());
  });

  it("holds none of the modules of the engine that work something out", async () => {
    const heavy = ["client", "worker", "scenario", "bestkit", "model", "evaluate", "kitvalue", "solve", "milpjson", "highs-data", "path", "candidates", "prune", "view", "weights", "profile", "items", "procs", "motes"];
    for (const entry of ["remote/client.js", "remote/kitvalue.js"]) {
      const found = await inputsOf(entry);
      for (const name of heavy) expect(found, `${entry}: ${name}`).not.toContain(`engine/${name}.js`);
    }
  });
});
