// The manifest of a remote build (engine/manifest.js): version 2 with a `service` (the address of the kit service) in place of the optimizer's own files. A manifest with a service has no `highs`, `worker` or
// `wasm`, and one with none of them is what it was: the reader of the default build is as strict as it was.

import { describe, expect, it } from "vitest";
import { parseManifest } from "../pipeline/trioforge/site/static/engine/manifest.js";
import { makeSite } from "./engine-site-fixture.mjs";
import { serviceAddress } from "../pipeline/trioforge/site/static/remote/transport.js";
import { remoteManifest } from "./remote-harness.mjs";

const site = makeSite();
const clone = (value) => JSON.parse(JSON.stringify(value));

describe("a manifest with a service", () => {
  it("is read: the address, the release, the files the page loads in the places of the optimizer's, and no solver", () => {
    const read = parseManifest(remoteManifest(site));
    expect(read.service).toEqual({ address: "/v1" });
    expect(read).toMatchObject({ highs: null, worker: null, wasm: null, dataRelease: site.manifest.dataRelease });
    expect(read.client.path).toBe("/assets/engine/client-AAAAAAAA.js");
    expect(read.kitvalue.path).toBe("/assets/engine/kitvalue-CCCCCCCC.js");
    expect(read.items.path).toBe(site.manifest.items.path);
    expect([...read.trios.keys()]).toEqual([...site.manifest.trios.keys()]);
  });

  it("carries the service as the manifest has it: its address is for the remote client to check", () => {
    const manifest = remoteManifest(site, "http://127.0.0.1:8790/v1");
    expect(parseManifest(manifest).service).toEqual({ address: "http://127.0.0.1:8790/v1" });
    manifest.service = "/v1";
    expect(parseManifest(manifest).service).toBe("/v1");
  });

  it("is refused when it also has the solver: a build is a remote one or the browser's, never both", () => {
    for (const [name, value] of [["highs", "1.15.3"], ["worker", site.manifestJson.worker], ["wasm", site.manifestJson.wasm]]) {
      const manifest = remoteManifest(site);
      manifest[name] = clone(value);
      expect(() => parseManifest(manifest), name).toThrow(/names a service/);
    }
  });
});

describe("a manifest with no service", () => {
  it("is read as it was, with no `service` in what is read, and needs the solver as it did", () => {
    expect("service" in site.manifest).toBe(false);
    expect(site.manifest.worker.path).toMatch(/worker-/);
    for (const name of ["highs", "worker", "wasm"]) {
      const manifest = clone(site.manifestJson);
      delete manifest[name];
      expect(() => parseManifest(manifest), name).toThrow();
    }
  });
});

describe("the address of the service, as the remote client reads it from the manifest", () => {
  it("is a path of the site or the origin of another site, and nothing that a page could be sent astray by", () => {
    for (const address of ["/v1", "/api/v1", "http://127.0.0.1:8790", "https://service.example", "https://service.example:8443/v1", "http://localhost:8790/v1"]) {
      expect(serviceAddress(parseManifest(remoteManifest(site, address)).service), address).toBe(address);
    }
    for (const address of ["", "v1", "//evil.example/v1", "/v1/", "https://service.example/", "/v1?x=1", "/v1#x", "ftp://service.example", "javascript:alert(1)", "https://user@service.example", "/v 1", "https://", "/../v1", "/./v1", "/v1/..", "http://127.0.0.1:8790/..", "/%2e%2e/v1", `/${"a".repeat(100)}`, 5, null, {}]) {
      expect(serviceAddress({ address }), JSON.stringify(address)).toBeNull();
    }
  });

  it("is nothing but the address in a service, and none in a manifest with no service", () => {
    expect(serviceAddress({ address: "/v1", token: "x" })).toBeNull();
    expect(serviceAddress("/v1")).toBeNull();
    expect(serviceAddress(["/v1"])).toBeNull();
    expect(serviceAddress(undefined)).toBeNull();
    expect(serviceAddress(null)).toBeNull();
    expect(serviceAddress(site.manifest.service)).toBeNull();
  });
});
