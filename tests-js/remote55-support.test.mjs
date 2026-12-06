// The helpers that the browser tests of the shipped mode at level 55 share (tests-e2e/remote55-support.mjs), where they can be run without a browser.
//
//   endElsewhere   ends the second server and service a test started over a folder of its own: the service is stopped, once, and the folder removed, whatever closing the server does

import { existsSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { endElsewhere } from "../tests-e2e/remote55-support.mjs";

describe("endElsewhere", () => {
  const folders = [];
  /** A folder with a file in it, and a server and a service that record what is done to them. */
  const started = ({ close = async () => {}, stop = () => {} } = {}) => {
    const folder = mkdtempSync(join(tmpdir(), "end-elsewhere-"));
    folders.push(folder);
    writeFileSync(join(folder, "kept-until-the-end.txt"), "x");
    const calls = [];
    return {
      folder,
      calls,
      server: { close: async () => (calls.push("close"), close()) },
      service: { stop: () => (calls.push("stop"), stop()) },
    };
  };
  afterEach(() => {
    for (const folder of folders.splice(0)) rmSync(folder, { recursive: true, force: true });
  });

  it("closes the server, stops the service once and removes the folder when all goes well", async () => {
    const world = started();
    await endElsewhere(world);
    expect(world.calls).toEqual(["close", "stop"]);
    expect(existsSync(world.folder)).toBe(false);
  });

  it("stops the service exactly once and removes the folder when closing the server rejects, and raises the server's failure", async () => {
    const failure = new Error("the server cannot be closed");
    const world = started({ close: async () => { throw failure; } });
    await expect(endElsewhere(world)).rejects.toBe(failure);
    expect(world.calls).toEqual(["close", "stop"]);
    expect(existsSync(world.folder)).toBe(false);
  });

  it("stops the service exactly once and removes the folder when closing the server throws at once", async () => {
    const failure = new Error("the server was never listening");
    const world = started();
    world.server.close = () => {
      world.calls.push("close");
      throw failure;
    };
    await expect(endElsewhere(world)).rejects.toBe(failure);
    expect(world.calls).toEqual(["close", "stop"]);
    expect(existsSync(world.folder)).toBe(false);
  });

  it("removes the folder when stopping the service fails, and raises that failure", async () => {
    const failure = new Error("the service is gone already");
    const world = started({ stop: () => { throw failure; } });
    await expect(endElsewhere(world)).rejects.toBe(failure);
    expect(world.calls).toEqual(["close", "stop"]);
    expect(existsSync(world.folder)).toBe(false);
  });
});
