// The server of the remote preview (scripts/remote-preview.mjs): it serves a built site with the headers of its `_headers` file as Cloudflare Pages does, and passes /v1/ on to the kit service so that the page and
// the service are one origin. The service here is a small server of the test's own, which says what it was sent and when a page went away.

import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import http from "node:http";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { freePort, headersFor, parseHeaders, servePages, serveRemote } from "../scripts/remote-preview.mjs";

const HEADERS = readFileSync(resolve("site/_headers"), "utf8");

describe("the headers file", () => {
  it("is read as blocks of a path pattern and its headers, and a path gets the headers of every block that holds it", () => {
    const blocks = parseHeaders(HEADERS);
    expect(blocks.map((block) => block.pattern)).toEqual(["/*", "/assets/*"]);
    const page = Object.fromEntries(headersFor(blocks, "/trio/pal-mnk-ber/"));
    expect(page["Content-Security-Policy"]).toContain("connect-src 'self';");
    expect(page["X-Content-Type-Options"]).toBe("nosniff");
    expect(page["Cache-Control"]).toBeUndefined();
    const asset = Object.fromEntries(headersFor(blocks, "/assets/app-AAAAAAAA.js"));
    expect(asset["Cache-Control"]).toBe("public, max-age=31536000, immutable");
    expect(asset["Content-Security-Policy"]).toBe(page["Content-Security-Policy"]);
  });

  it("takes comments and blank lines for nothing, and a header with no block above it for nothing", () => {
    expect(parseHeaders("# a note\n  Orphan: x\n\n/a\n  X-One: 1\n  X-Two: a: b\n")).toEqual([{ pattern: "/a", headers: [["X-One", "1"], ["X-Two", "a: b"]] }]);
    expect(headersFor(parseHeaders("/exact\n  X-One: 1\n"), "/exact/more")).toEqual([]);
  });
});

/** A request to the preview, with the answer as text (a raw request: a path that fetch would tidy up is sent as it is). */
function ask(origin, { path = "/", method = "GET", body, headers = {} } = {}) {
  return new Promise((resolveAsk, reject) => {
    const url = new URL(origin);
    const request = http.request({ hostname: url.hostname, port: url.port, path, method, headers }, (response) => {
      const chunks = [];
      response.on("data", (chunk) => chunks.push(chunk));
      response.on("end", () => resolveAsk({ status: response.statusCode, headers: response.headers, text: Buffer.concat(chunks).toString("utf8") }));
    });
    request.on("error", reject);
    request.end(body);
  });
}

describe("the preview", () => {
  let dist;
  let upstream;
  let upstreamUrl;
  let preview;
  const seen = { requests: [], closed: 0 };

  beforeAll(async () => {
    dist = mkdtempSync(join(tmpdir(), "remote-preview-"));
    mkdirSync(join(dist, "assets"), { recursive: true });
    mkdirSync(join(dist, "trio", "x"), { recursive: true });
    mkdirSync(join(dist, "v1x"), { recursive: true });
    writeFileSync(join(dist, "_headers"), HEADERS);
    writeFileSync(join(dist, "index.html"), "<p>home</p>");
    writeFileSync(join(dist, "404.html"), "<p>gone</p>");
    writeFileSync(join(dist, "trio", "x", "index.html"), "<p>trio</p>");
    writeFileSync(join(dist, "assets", "app-AAAAAAAA.js"), "export {};");
    writeFileSync(join(dist, "v1x", "index.html"), "<p>not the service</p>");
    upstream = http.createServer((request, response) => {
      const chunks = [];
      request.on("data", (chunk) => chunks.push(chunk));
      request.on("end", () => {
        seen.requests.push({ method: request.method, url: request.url, body: Buffer.concat(chunks).toString("utf8"), headers: request.headers });
        if (request.url.startsWith("/v1/stream")) {
          response.writeHead(200, { "Content-Type": "application/x-ndjson", "Cache-Control": "no-store" });
          response.write('{"type":"step","index":0}\n');
          response.on("close", () => {
            seen.closed += 1;
          });
          return;
        }
        if (request.url.startsWith("/v1/busy")) {
          response.writeHead(503, { "Content-Type": "application/json", "Retry-After": "5" });
          response.end('{"error":{"code":"busy","retry_after":5}}');
          return;
        }
        response.writeHead(200, { "Content-Type": "application/json", "X-Seen": "yes" });
        response.end('{"ok":true}');
      });
    });
    await new Promise((done) => upstream.listen(0, "127.0.0.1", done));
    upstreamUrl = `http://127.0.0.1:${upstream.address().port}`;
    preview = await serveRemote({ dist, service: upstreamUrl });
  });

  afterAll(async () => {
    await preview.close();
    await new Promise((done) => {
      upstream.closeAllConnections();
      upstream.close(done);
    });
    rmSync(dist, { recursive: true, force: true });
  });

  it("serves a file with the headers of its path and the type of its name, and the index of a folder", async () => {
    const home = await ask(preview.origin, { path: "/" });
    expect(home).toMatchObject({ status: 200, text: "<p>home</p>" });
    expect(home.headers["content-type"]).toBe("text/html; charset=utf-8");
    expect(home.headers["content-security-policy"]).toContain("connect-src 'self';");
    expect(home.headers["cache-control"]).toBeUndefined();
    const asset = await ask(preview.origin, { path: "/assets/app-AAAAAAAA.js" });
    expect(asset.headers["content-type"]).toBe("text/javascript; charset=utf-8");
    expect(asset.headers["cache-control"]).toBe("public, max-age=31536000, immutable");
    expect((await ask(preview.origin, { path: "/trio/x/" })).text).toBe("<p>trio</p>");
    expect((await ask(preview.origin, { path: "/trio/x/", method: "HEAD" })).text).toBe("");
  });

  it("sends a folder without its slash to the slash, and a path with no file to the 404 page, with its status", async () => {
    const folder = await ask(preview.origin, { path: "/trio/x?k=1" });
    expect(folder.status).toBe(308);
    expect(folder.headers.location).toBe("/trio/x/?k=1");
    const missing = await ask(preview.origin, { path: "/nothing" });
    expect(missing).toMatchObject({ status: 404, text: "<p>gone</p>" });
    expect(missing.headers["content-security-policy"]).toBeDefined();
  });

  it("serves nothing outside the folder, and nothing but a read of a file", async () => {
    for (const path of ["/../package.json", "/%2e%2e/package.json", "/assets/../../package.json", "/%2e%2e%2f%2e%2e%2fpackage.json", "/assets\\..\\..\\package.json", "/%00"]) {
      const answer = await ask(preview.origin, { path });
      expect(answer.status, path).toBe(404);
      expect(answer.text).toBe("<p>gone</p>");
    }
    expect((await ask(preview.origin, { path: "/", method: "POST", body: "x" })).status).toBe(405);
  });

  it("passes /v1/ on to the service, as it was sent: the method, the path and the query, the body and its type", async () => {
    seen.requests.length = 0;
    const body = '{"trio":"pal-mnk-ber"}';
    const answer = await ask(preview.origin, { path: "/v1/best-kit?x=1", method: "POST", body, headers: { "Content-Type": "application/json", "Content-Length": String(body.length) } });
    expect(answer).toMatchObject({ status: 200, text: '{"ok":true}' });
    expect(answer.headers["x-seen"]).toBe("yes");
    expect(seen.requests).toHaveLength(1);
    expect(seen.requests[0]).toMatchObject({ method: "POST", url: "/v1/best-kit?x=1", body });
    expect(seen.requests[0].headers["content-type"]).toBe("application/json");
    expect((await ask(preview.origin, { path: "/v1/meta" })).text).toBe('{"ok":true}');
    // the folder v1x is a folder of the site, and is not the service's
    expect((await ask(preview.origin, { path: "/v1x/" })).text).toBe("<p>not the service</p>");
  });

  it("passes the answer of a refusal on with its status and its Retry-After", async () => {
    const answer = await ask(preview.origin, { path: "/v1/busy", method: "POST", body: "{}" });
    expect(answer.status).toBe(503);
    expect(answer.headers["retry-after"]).toBe("5");
    expect(JSON.parse(answer.text)).toEqual({ error: { code: "busy", retry_after: 5 } });
  });

  it("does not hold a stream back: a line comes when the service writes it, and a page that goes away closes the connection to the service", async () => {
    seen.closed = 0;
    const url = new URL(preview.origin);
    const first = await new Promise((resolveFirst, reject) => {
      const request = http.request({ hostname: url.hostname, port: url.port, path: "/v1/stream", method: "POST" }, (response) => {
        response.once("data", (chunk) => resolveFirst({ line: chunk.toString("utf8"), request, response }));
      });
      request.on("error", reject);
      request.end("{}");
    });
    expect(first.line).toBe('{"type":"step","index":0}\n'); // (the service has not finished: only the first line was written)
    expect(first.response.headers["content-type"]).toBe("application/x-ndjson");
    first.request.destroy(); // the page goes away
    await expect.poll(() => seen.closed, { timeout: 5000 }).toBe(1);
  });

  it("is a 502 with the service's own kind of refusal when the service is not there", async () => {
    const lone = await serveRemote({ dist, service: "http://127.0.0.1:9" });
    try {
      const answer = await ask(lone.origin, { path: "/v1/best-kit", method: "POST", body: "{}" });
      expect(answer.status).toBe(502);
      expect(JSON.parse(answer.text).error.code).toBe("internal");
    } finally {
      await lone.close();
    }
  });
});

describe("the throwaway key of a local check goes to wrangler in a file of a temporary folder, never on a command line", () => {
  const KEY = "0123456789abcdef-the-throwaway-key-0123456789abcdef";
  // a stand-in for wrangler: it notes its arguments, its folder and the `.dev.vars` file that wrangler reads there, and answers 200 on the port it is given
  const FAKE = [
    'import fs from "node:fs";',
    'import http from "node:http";',
    'import path from "node:path";',
    'import { fileURLToPath } from "node:url";',
    'const here = path.dirname(fileURLToPath(import.meta.url));',
    'const port = Number(process.argv[process.argv.indexOf("--port") + 1]);',
    'const devVars = fs.existsSync(".dev.vars") ? fs.readFileSync(".dev.vars", "utf8") : null;',
    'fs.writeFileSync(path.join(here, "..", "..", "..", "noted.json"), JSON.stringify({ argv: process.argv.slice(2), cwd: process.cwd(), devVars, env: Object.keys(process.env) }));',
    'http.createServer((request, response) => response.end("up")).listen(port, "127.0.0.1");',
  ].join("\n");
  let root;
  let dist;

  beforeAll(() => {
    root = mkdtempSync(join(tmpdir(), "pages-stand-in-"));
    mkdirSync(join(root, "node_modules", "wrangler", "bin"), { recursive: true });
    writeFileSync(join(root, "node_modules", "wrangler", "bin", "wrangler.js"), FAKE);
    writeFileSync(join(root, "package.json"), '{"type":"module"}');
    dist = join(root, "dist");
    mkdirSync(dist);
  });

  afterAll(() => {
    rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 });
  });

  const noted = () => JSON.parse(readFileSync(join(root, "noted.json"), "utf8"));

  it("puts a binding in `.dev.vars` of a folder of its own under the temporary folder, runs wrangler there, and takes the folder away with it; no argument and no variable carries the value", async () => {
    rmSync(join(root, "noted.json"), { force: true });
    const pages = await servePages({ root, dist, port: await freePort(), bindings: { SERVICE_KEY: KEY }, wait: 30_000 });
    let where;
    try {
      const note = noted();
      where = note.cwd;
      expect(note.argv.join(" "), "the value is on no command line").not.toContain(KEY);
      expect(note.argv, "wrangler is not given the binding as an argument").not.toContain("--binding");
      expect(note.devVars).toMatch(new RegExp(`^SERVICE_KEY="?${KEY}"?\r?\n?$`));
      expect(resolve(where).startsWith(resolve(tmpdir())), "its folder is a temporary one, not the repository").toBe(true);
      expect(resolve(where)).not.toBe(resolve(root));
      expect(note.env, "the value is not put in the environment either").not.toContain("SERVICE_KEY");
    } finally {
      pages.stop();
    }
    await new Promise((done) => setTimeout(done, 300));
    expect(existsSync(where), "the folder is removed when it is stopped").toBe(false);
  });

  it("runs wrangler with no `.dev.vars` when there is no binding, and a name or a value that cannot be put in the file is refused before anything starts", async () => {
    rmSync(join(root, "noted.json"), { force: true });
    const pages = await servePages({ root, dist, port: await freePort(), wait: 30_000 });
    try {
      expect(noted().devVars).toBeNull();
    } finally {
      pages.stop();
    }
    for (const bad of [{ "BAD NAME": "x" }, { SERVICE_KEY: "two\nlines" }, { SERVICE_KEY: 'a"quote' }, { SERVICE_KEY: "" }]) {
      await expect(servePages({ root, dist, port: await freePort(), bindings: bad, wait: 5_000 }), JSON.stringify(bad)).rejects.toThrow(/binding/);
    }
  });
});
