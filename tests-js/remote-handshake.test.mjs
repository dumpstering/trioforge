// The release handshake of the page and the kit service.
//
// A page says in every request which release it was built for (`expect_release`: the `data-release` of its main element, never the release the site's manifest lists when the first request goes out, which a tab
// opened before a release and used after it would read as the new one), and reads in every answer what the answer was made under (`versions`: the data release AND the rules version, because a release name is
// the catalog's date and two releases can share it). An answer made under another release, or under other rules, is not shown: the page offers the reload it offers for a service that has changed.
//
//   the senders          the places that make a request of the service are listed, and a sweep of the source fails for one that is not
//   the requests         every body that leaves has the page's release in the key where its builder put it (a sweep over the traffic of every case of the client and of the evaluator)
//   the answers          an answer of another release or of other rules is refused as a service that has changed; one with no `versions` is not the service's
//   the notice           release-changed and unknown-level are the page's reload notice, and no other refusal changes its words

import { readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it, vi } from "vitest";
import { NOT_AVAILABLE, ServiceError, UPDATED_TEXT, errorOf } from "../pipeline/trioforge/site/static/remote/service.js";
import { createService } from "../pipeline/trioforge/site/static/remote/transport.js";
import { cases } from "./remote-cases.mjs";
import { PAGE, PAGE_RELEASE, PAGE_RULES, driveRemote, readJson, remoteClient, remoteKit, remotePage, serviceFetch } from "./remote-harness.mjs";

const STATIC = resolve(dirname(fileURLToPath(import.meta.url)), "../pipeline/trioforge/site/static");
const ANSWERS = readJson("fixtures/site/remote-answers.json");
const ALL = cases();
const caseNamed = (start) => ALL.find((c) => c.name.startsWith(start));
const BEST = caseNamed("best-kit/00");
const PATH = caseNamed("farm-path/00");
const SETS = ALL.find((c) => c.call === "runScenario" && c.request.mode === "best-sets");
const VALUE = caseNamed("kit/value a bow");
const answerOf = (c) => ANSWERS.cases[c.name][0];
const NEWER = "data-2031-05-17";

// ---- the senders ----------------------------------------------------------------------------------------------------------------------------

/**
 * What a folder of the site's static files may hold besides scripts: the style and data files, which the sweep reads as it reads the scripts (`READ_TOO`), and the pictures, which it does not read (a file of any other kind
 * could be a script, and fails the sweep until it is listed here).
 */
const NOT_SCRIPTS = [".css", ".json", ".png"];
const READ_TOO = [".css", ".json"];

const SITE = resolve(STATIC, "..");

/** Every file under a folder, whatever the folder: [path, name relative to `root`, with `/`]. */
function filesOf(dir = STATIC, root = STATIC) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return name === "__pycache__" ? [] : filesOf(path, root);
    return [[path, relative(root, path).replaceAll("\\", "/")]];
  });
}

/**
 * Every file the site ships that could name or make a request, by its name: the scripts under static/ (the code of the page, of the remote client and of the browser engine alike: a remote build imports some of the
 * engine's modules, and a default build runs all of it), the style and data files under static/ (`.css` and `.json`: a script can import a data file, and a style file can ask for an address), the worker that is copied
 * into a build as `_worker.js` (`worker/`) and every template (`templates/`: a template is HTML, and could hold a script of its own). Every file of those last two folders is read, whatever it is called. The name of a file
 * says its root (`static/ui/weights.js`, `worker/proxy.js`, `templates/trio.html.j2`), so that a file of one root cannot stand for, or hide, a file of another root that has the same path below it.
 */
const sources = () =>
  Object.fromEntries([
    ...filesOf().filter(([, name]) => name.endsWith(".js") || READ_TOO.some((end) => name.endsWith(end))).map(([path, name]) => [path, `static/${name}`]),
    ...filesOf(join(SITE, "worker"), SITE).map(([path, name]) => [path, name]),
    ...filesOf(join(SITE, "templates"), SITE).map(([path, name]) => [path, name]),
  ].map(([path, name]) => [name, readFileSync(path, "utf8")]));

/** What a file of `sources()` is, by its name: markup (a template), a style file, a data file, or a script (the code under static/, and every file of the worker's folder, whatever it is called). */
const kindOf = (file) => (file.startsWith("templates/") ? "template" : file.startsWith("static/") && file.endsWith(".css") ? "style" : file.startsWith("static/") && file.endsWith(".json") ? "data" : "script");
const EVERY_KIND = ["script", "template", "style", "data"];
const NOT_A_TEMPLATE = ["script", "style", "data"];

/** A dot, and what may stand between it and the name after it: white space, a line break, a comment of either kind (`svc. post`, `svc.\npost`). */
const DOT = String.raw`\.(?:\s|\/\*[\s\S]*?\*\/|\/\/[^\n]*\n)*`;
/** The mark of a name after a dot: `tail` is what follows the dot (and may hold `${DOT}` for a dot of its own). */
const dotted = (tail) => new RegExp(DOT + tail, "g");

/** The tags of a template that load a file or an address, with their attributes (a `>` inside a value of an attribute ends the tag early: no tag of ours has one). */
const LOADING_TAG = /<(?:img|script|iframe|link|embed|object)(?![\w-])[^>]*>/gi;
const ADDRESS_ATTRIBUTE = /[\s"'](?:src|srcset|href|data|xlink:href)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))/gi;
/** A file of the site, as a template says it: a built file (`{{ assets.css }}`) or a literal path of plain characters with no scheme and no `//` start. Anything else (an address, an expression of the page, an entity) is not. */
const A_FILE_OF_THE_SITE = /^(?:\{\{\s*assets\.\w+\s*\}\}|(?!\/\/)[\w.\/-]+)$/;
/** How many loading tags of a template hold an address that is not a file of the site; a tag with no address attribute holds none. */
function loadingTagsOutsideTheSite(text) {
  let count = 0;
  for (const [tag] of text.matchAll(LOADING_TAG)) {
    const addresses = [...tag.matchAll(ADDRESS_ATTRIBUTE)].map(([, double, single, bare]) => (double ?? single ?? bare).trim());
    if (addresses.some((address) => !A_FILE_OF_THE_SITE.test(address))) count += 1;
  }
  return count;
}

/** An address of `url(` that is relative to the page's own files: it starts with a plain character (not a `/`, a `$`, a quote or a brace) and has no scheme before its first `/`. */
const A_RELATIVE_ADDRESS = /^(?![a-z][a-z0-9+.-]*:)[\w.#-]/i;
const A_URL = /(?<![\w$.])url\(\s*["']?\s*([^)"']*)/g;
const A_URL_OF_ANY_CASE = new RegExp(A_URL.source, "gi");
/**
 * How many `url(` of a text hold an address that is not relative to the page's own files (a scheme, a root address, an address with no scheme but two slashes, a value of a script such as `${address}`). In a style file the
 * name is read in any letter case (`URL(`, `Url(`: a style file has no `new URL(` to tell it from); in a script it is the lower-case one, since a `new URL(` of a script is not a function of a style, and a method of that
 * name (`.url(`) is not either.
 */
function urlsOutsideTheSite(text, kind) {
  let count = 0;
  for (const [, address] of text.matchAll(kind === "style" ? A_URL_OF_ANY_CASE : A_URL)) if (!A_RELATIVE_ADDRESS.test(address.trim())) count += 1;
  return count;
}

/** How many `@import` of a text hold a string (in either quotes, in any letter case) that is not relative to the page's own files: an address with a scheme, a root address, an address with no scheme but two slashes. (`@import url(` is the mark of `url(`.) */
function importsOutsideTheSite(text) {
  let count = 0;
  for (const [, double, single] of text.matchAll(/@import\s*(?:"([^"]*)"|'([^']*)')/gi)) if (!A_RELATIVE_ADDRESS.test((double ?? single).trim())) count += 1;
  return count;
}

/**
 * What makes a request, or could, anywhere in a file the site ships. The sweep is a tripwire against an ordinary change of our own code that sends past the transport, not a sandbox: code that hides a sender on purpose is
 * out of its reach. Every mark is a count of mentions of its name wherever it stands, a call or not, in a comment as in code: a comment is not cut out, because the way to cut one out needs to know the strings (a `" // "` before
 * a call is not a comment), and a sentence that mentions a name is counted and listed as well. A mark is `[name, pattern]` or `[name, pattern, kinds]`: a pattern is a regular expression or a function of the text that gives
 * a count, and `kinds` (`kindOf`) says which files it is counted in, every file by default.
 *
 * What the marks are.
 *  - Fetch: the word `fetch`, the names the page gives to the fetch it is handed (`fetchFn`, `fetchImpl`, and `fetchJson`, which `trio.js` keeps as `this.fetchJson` and hands to the sections), `fetchTextWithin`, which takes the
 *    options of a request, `fetchLater`, and the word as a string (`globalThis["fetch"]`).
 *  - The service: any string that holds its path (`/v1`), the places that go through the transport (`createService` by its name wherever it stands, an import under another name included, and the builders of a body, by their
 *    bare name wherever it stands (`bestKitBody`, `upgradeBody`, `kitBody`, an import under another name or an optional call included) and as a call (`bestKitBody(`, `upgradeBody(`, `kitBody(`)), and the transport's
 *    `.post` and `.stream` wherever they stand, with white space, a line break or a comment between the dot and the name (`svc. post(`, `svc.\npost.bind(`, `const send = svc.post`),
 *    through a bracket (`["post"]`, `["stream"]`), as an optional call (`.post?.(`, `.stream?.(`) and destructured out of it (`{ post`, `{ stream`, `, post`, `, stream`, `post:` and `stream:` as a key or a rename, and the same
 *    keys in quotes: `"post":`, `"stream":`).
 *  - The other ways out of a page, by the name of the thing wherever it stands (`new window.Image`, `const W = window.Worker`, `self.importScripts?.(`): XMLHttpRequest, sendBeacon, EventSource, WebSocket, `Request`, `Image`, `Audio`,
 *    `Worker` (and `SharedWorker`) and `importScripts`; a dynamic `import(` of an address (the stylesheet and the script of a file are asked for too); and the page's own GET wrappers (`loadJson`, `getJson`, `fetchBytes`)
 *    and its own wrappers of a dynamic import (`importModule`, `loadEngine`), each by its bare name: a call of a wrapper is a load that the one `import(` it holds does not count again.
 *  - A form that submits: `<form`, `.submit` and `.submit(`, `requestSubmit`, `["submit"]`, `.submit.call(`, `prototype.submit` and `HTMLFormElement`; and a request made through `Reflect` (any mention of it:
 *    `Reflect.construct`, `Reflect["construct"]`, `Reflect.apply`).
 *  - An element made to load: `createElement(` with a literal tag that sends or loads (`"form"`, `"img"`, `"script"`, `"iframe"`, `"link"`, `"a"`, and `"video"`, `"audio"`, `"source"`, `"embed"`, `"object"`, any quote),
 *    `createElementNS`, and a property that gives an element a source (`.src`, `.srcset`).
 *  - Markup written as a string, for `innerHTML`: in a script, a style or a data file, every mention of `<img`, `<script`, `<iframe`, `<link`, `<embed` and `<object`; in a template, only a tag of those whose `src`, `srcset`,
 *    `href` or `data` is an address that is not a file of the site (`A_FILE_OF_THE_SITE`).
 *  - The style and data files under static/, which are read as the scripts are: every mark above counts in them, and so does `url(` with an address that is not relative to the page's own files (`urlsOutsideTheSite`; in a
 *    style file the name is read in any letter case), and in a style file an `@import` of a string that is not relative to the page's own files (`importsOutsideTheSite`).
 * A script outside the folders above that a page module imports by a relative path is in the bundle the build makes, and the build refuses it (`check_bundle_inputs` of site/build.py: a bundle may be made of files under
 * static/ and the solver package only), so this sweep need not look for one.
 *
 * What it does not see, and is not asked to: names built from strings or data (`globalThis["fet" + "ch"]`, a name read from a JSON file, a tag held in a variable: `createElement(tag)`); access by position
 * (`Object.values(service)[i]`); aliases through a variable (the name in `const W = window.Worker` is counted, what is done with `W` is not followed); and other web APIs (caches, FontFace, WebTransport, `window.open`,
 * `location`, audioWorklet, serviceWorker, `RTCPeerConnection`, `navigation.navigate`). Also:
 *  - an element that is made or given an address through the page's own helpers: `el("img", { src })` (a tag held in a string that a helper reads), and `setAttribute("src", ...)` (the name of the attribute is a string;
 *    the mark `.src` is the property);
 *  - `image-set(` with a string, in a style file (`url(` and `@import` are read, a bare string in `image-set(` is not);
 *  - a template tag whose attribute holds a Jinja `>` (`{% if a > b %}`): the tag is read up to the first `>`, so the attributes after it are not seen;
 *  - the markup of `<video>`, `<audio>`, `<source>`, `<base>` and `<track>` in a template or a string of a script (they are made by `createElement` and marked there, not as markup);
 *  - an `@import` with a block comment between it and its string (`@import`, a comment, then `"https://..."`), which is not read as an `@import` of a string, and an `@import` in the inline `<style>` of a
 *    template or in a style string that a script writes (the `@import` mark reads the style files under static/ alone).
 */
const MARKS = [
  ["fetch", /(?<![\w$])fetch(?![\w$])/g],
  ["fetchFn", /(?<![\w$])fetchFn(?![\w$])/g],
  ["fetchImpl", /(?<![\w$])fetchImpl(?![\w$])/g],
  ["fetchJson", /(?<![\w$])fetchJson(?![\w$])/g],
  ["fetchTextWithin", /(?<![\w$])fetchTextWithin(?![\w$])/g],
  ["fetchLater", /(?<![\w$])fetchLater(?![\w$])/g],
  ['"fetch" as a string', /["'`]fetch["'`]/g],
  ["new Request(", /\bnew\s+Request\s*\(/g],
  ["Request", /(?<![\w$])Request(?![\w$])/g],
  ["new Image", /\bnew\s+Image\b/g],
  ["<form", /<form(?![\w-])/gi],
  [".submit(", dotted(String.raw`submit\s*(?:\?${DOT}\s*)?\(`)],
  [".submit", dotted(String.raw`submit(?![\w$])`)],
  ["requestSubmit(", /(?<![\w$])requestSubmit\s*(?:\?\.\s*)?\(/g],
  ["requestSubmit", /(?<![\w$])requestSubmit(?![\w$])/g],
  ["import(", /(?<![\w$.])import\s*\(/g],
  ["loadJson", /(?<![\w$])loadJson(?![\w$])/g],
  ["getJson", /(?<![\w$])getJson(?![\w$])/g],
  ["fetchBytes", /(?<![\w$])fetchBytes(?![\w$])/g],
  ["importModule", /(?<![\w$])importModule(?![\w$])/g],
  ["loadEngine", /(?<![\w$])loadEngine(?![\w$])/g],
  ["Reflect.construct", /\bReflect\s*\.\s*construct\b/g],
  ["Reflect", /(?<![\w$])Reflect(?![\w$])/g],
  ["createElement(form|img|script|iframe|link|a)", /\bcreateElement\s*(?:\?\.\s*)?\(\s*["'`](?:form|img|script|iframe|link|a)["'`]/gi],
  ["createElement(video|audio|source|embed|object)", /\bcreateElement\s*(?:\?\.\s*)?\(\s*["'`](?:video|audio|source|embed|object)["'`]/gi],
  ["createElementNS", /(?<![\w$])createElementNS(?![\w$])/g],
  [".src", dotted(String.raw`src(?:set)?(?![\w$])`)],
  ['["submit"]', /\[\s*["'`]submit["'`]\s*\]/g],
  [".submit.call(", dotted(String.raw`submit\s*${DOT}(?:call|apply|bind)(?![\w$])`)],
  ["prototype.submit", /\bprototype\s*\.\s*submit(?![\w$])/g],
  ["HTMLFormElement", /HTMLFormElement/g],
  ["Image(", /(?<![\w$])Image\s*\(/g],
  ["Image", /(?<![\w$])Image(?![\w$])/g],
  ["Audio", /(?<![\w$])Audio(?![\w$])/g],
  ["Worker(", /(?<![\w$])(?:Shared)?Worker\s*\(/g],
  ["Worker", /(?<![\w$])(?:Shared)?Worker(?![\w$])/g],
  ["importScripts(", /(?<![\w$])importScripts\s*\(/g],
  ["importScripts", /(?<![\w$])importScripts(?![\w$])/g],
  ["{ post", /\{\s*post(?![\w$])/g],
  ["{ stream", /\{\s*stream(?![\w$])/g],
  [", post", /,\s*post(?![\w$])/g],
  [", stream", /,\s*stream(?![\w$])/g],
  ["post:", /(?<![\w$.])post\s*:(?!:)/g],
  ["stream:", /(?<![\w$.])stream\s*:(?!:)/g],
  ['"post":', /["'`]post["'`]\s*:/g],
  ['"stream":', /["'`]stream["'`]\s*:/g],
  ["XMLHttpRequest", /XMLHttpRequest/g],
  ["sendBeacon", /sendBeacon/g],
  ["EventSource", /EventSource/g],
  ["WebSocket", /WebSocket/g],
  ["/v1", /\/v1/g],
  ['method: "POST"', /method:\s*["']POST["']/g],
  [".post", dotted(String.raw`post(?![\w$])`)],
  [".stream", dotted(String.raw`stream(?![\w$])`)],
  [".post?.(", dotted(String.raw`post\s*\?${DOT}\s*\(`)],
  [".stream?.(", dotted(String.raw`stream\s*\?${DOT}\s*\(`)],
  ['["post"]', /\[\s*["'`]post["'`]\s*\]/g],
  ['["stream"]', /\[\s*["'`]stream["'`]\s*\]/g],
  ["bestKitBody(", /(?<!function )\bbestKitBody\s*\(/g],
  ["upgradeBody(", /(?<!function )\bupgradeBody\s*\(/g],
  ["kitBody(", /(?<!function )\bkitBody\s*\(/g],
  ["bestKitBody", /(?<![\w$])bestKitBody(?![\w$])/g],
  ["upgradeBody", /(?<![\w$])upgradeBody(?![\w$])/g],
  ["kitBody", /(?<![\w$])kitBody(?![\w$])/g],
  ["createService(", /(?<!function )\bcreateService\s*\(/g],
  ["createService", /(?<![\w$])createService(?![\w$])/g],
  ["<img|script|iframe|link|embed|object", /<(?:img|script|iframe|link|embed|object)(?![\w-])/gi, NOT_A_TEMPLATE],
  ["<img|script|iframe|link|embed|object (an address outside the site)", loadingTagsOutsideTheSite, ["template"]],
  ["url(", urlsOutsideTheSite],
  ["@import (an address outside the site)", importsOutsideTheSite, ["style"]],
];

/**
 * Every way out of the page, by file and count (the raw text of every script the site ships: `engine/` and every other folder under static/ included, the style and data files under static/, the worker and the templates). All requests of the service
 * leave through the one `send` of the transport, which is the one place that calls fetch with a body for it, and all of them but the transport's own are the three places that call it: the best kit (the sliders, the
 * backstab choice, the reincarnations and the buff set of the weights section), the Upgrade stream (Equip now, the farm path, the best sets and Every slot) and the evaluator's `ask` (the value of a shared kit, the
 * best buffs, the exchange rates and the order of motes). The sections of the page call the client and the evaluator and never the service. The other places that name fetch are the ones that read the site's own files
 * (the list of files, the item table, the data of a trio and of the effects) and the browser engine's; none of them sends a body, and none names the service. The worker is the proxy: it sends the request of a page on
 * to the service, and nothing else. A file that is not listed has none of these marks. A count is of every mention, in a comment as in code: the counts of `fetch` are mostly the page's fetch handed from one place to the next.
 */
const SENDERS = {
  "static/app.js": { fetch: 8, "import(": 3 }, // (the page hands its fetch down to the sections, and to the three modules of the pages of zones, of items and of the trio finder, which it loads by an import when they are needed: the control For my trio, the detail of the kits of an item and the finder)
  "static/can-open.js": { fetch: 2, "import(": 1 }, // (the page's fetch, handed on to the section "What this trio can do", and the load of the section's code the first time it is opened)
  "static/counter.js": { "createElement(form|img|script|iframe|link|a)": 1, ".src": 1 }, // (the script element of the page counter, made by the page's own code, and the address it is given)
  "static/engine/client.js": { fetch: 3, fetchFn: 4, fetchTextWithin: 4, "Worker(": 2, Worker: 3 }, // (the browser engine's own fetch: the list of files and the data; the worker it starts from the file the manifest names, and two sentences and a test of the window that say how)
  "static/engine/download.js": { fetch: 2, fetchImpl: 2, "import(": 1, fetchBytes: 1 }, // (two sentences, the parameter and the one call)
  "static/engine/kitvalue.js": { fetchImpl: 4, fetchTextWithin: 2, fetchBytes: 2 },
  "static/engine/model.js": { Reflect: 1 }, // (the keys of an object that is checked)
  "static/engine/manifest.js": { fetch: 1, fetchImpl: 2, fetchTextWithin: 1, "/v1": 1 }, // (the helper that reads a text within a time, which takes the options of a request; a sentence that gives the form of the address of the service in the list of files)
  "static/engine/profile.js": { Reflect: 1 }, // (the keys of an object that is checked)
  "static/engine/protocol.js": { Reflect: 1 }, // (the keys of a message that is checked)
  "static/engine/scenario.js": { fetch: 2, fetchImpl: 5, fetchTextWithin: 2, fetchBytes: 2 },
  "static/engine/solve.js": { Reflect: 1 }, // (the keys of an object that is checked)
  "static/engine/worker.js": { fetch: 2, fetchImpl: 8, fetchTextWithin: 2, fetchBytes: 3, loadEngine: 4, "{ post": 2, "post:": 1, Worker: 1 }, // (the worker's own `post` is its handle on `postMessage`, not the transport's; a sentence says what it runs in; `loadEngine` is the worker core's own loader of the solver: a sentence, its parameter, its call and the key that gives it)
  "static/input/kitcode.js": { fetch: 1 }, // (a sentence)
  "static/notfound.js": { "createElement(form|img|script|iframe|link|a)": 1 }, // (the link of the 404 page)
  "static/picker.js": { "createElement(form|img|script|iframe|link|a)": 2 }, // (a link of the picker, and the link to the search of the site that it offers for words that name no class)
  "static/searchbox.js": { fetch: 3, "import(": 1 }, // (the one request of the search of the site: a get, with no body, of the page's own index of names (data/search.json), made the first time the box of the header is used, with the load of the code that works it)
  "static/spoil-on.js": { fetch: 1 }, // (the one request of the spoiler filter: a get, with no body, of the page's own list of the new items, and only while the filter is on; tests-js/spoil.test.mjs holds that it is the one)
  "static/spoil.js": { "import(": 1 }, // (the load of the module above, the first time the filter is on)
  "static/remote/client.js": { fetch: 4, '"fetch" as a string': 1, ".post": 1, ".stream": 1, "stream:": 1, "bestKitBody(": 1, "upgradeBody(": 1, bestKitBody: 2, upgradeBody: 2, "createService(": 1, createService: 3, Worker: 1 }, // (bestKit, upgrade, and the service the client makes when it is not given one, from the fetch it is handed; the import and a sentence name the maker, and a sentence names the worker it does without)
  "static/remote/kitvalue.js": { ".post": 1, "kitBody(": 1, kitBody: 2, "createService(": 1, createService: 3 }, // (ask: valueOfKit, bestBuffsOfKit, ratesOfKit and moteWalkOf; the import, a sentence and the call that makes the service)
  "static/remote/service.js": { "/v1": 7, "bestKitBody(": 1, "upgradeBody(": 1, "kitBody(": 1, bestKitBody: 2, upgradeBody: 2, kitBody: 2 }, // (the paths of the service and the builders of a body)
  "static/remote/transport.js": { fetch: 5, fetchFn: 3, fetchTextWithin: 2, "/v1": 2, 'method: "POST"': 1, ".post": 1, ".stream": 1, "{ stream": 1, ", post": 1, ", stream": 1, "stream:": 1, "createService(": 1, createService: 2 }, // (send: the one request with a body that leaves the page for the service; the read of the list of files; `{ stream: true }` is the option of the decoder that reads the stream, and `{ context, post, stream }` is the transport's own return)
  "static/trio.js": { fetch: 12, fetchJson: 9, "import(": 7, loadJson: 4, loadEngine: 6, "createElement(form|img|script|iframe|link|a)": 3 }, // (the page's fetch, kept as `fetchJson` and handed to the sections, the section Pet gear's and the row of presets' among them, and the load of their code (and that of the glance block and its comparison); `loadJson` also reads the presets for the row; the rest are sentences)
  "static/tt-policy.js": { Worker: 1 }, // (a sentence: the policy's address of a script may be a worker's)
  "static/tt-record.js": { Worker: 2 }, // (two sentences of the same)
  "static/ui/can.js": { fetch: 2 }, // (the one request of the section "What this trio can do": a get of the table of the trio finder, a file the page names; tests-js/can-section.test.mjs holds that it asks for that file alone)
  "static/ui/exalt.js": { fetch: 3, getJson: 5, ".src": 1 }, // (the two files of the effects, and a sentence; `.src` is the effects file's own table of sources, not an element's)
  "static/ui/item-use.js": { fetch: 2, fetchJson: 2 }, // (the one request of the detail of an item: a get, with no body, of the page's own file of the kits that name the item, only when the detail is opened; the parameter and the call)
  "static/ui/finder.js": { fetch: 2 }, // (the one request of the trio finder: a get of its table, a file the page names; tests-js/finder-page.test.mjs holds that it asks for that file alone)
  "static/ui/motes.js": { fetchImpl: 4, "import(": 1, fetchBytes: 2, importModule: 2, loadEngine: 2 }, // (handed on to the read of the evaluator's file; `importModule` is the wrapper of the one `import(`, given the engine loader the page hands down when there is one)
  "static/ui/pets.js": { fetch: 3, getJson: 2 }, // (the one GET of the file of the section Pet gear, the trio's own, with no body: the page's fetch is handed in, and a sentence and the parameter name it)
  "static/ui/shared-kit.js": { fetch: 2, fetchImpl: 1, "import(": 1, fetchBytes: 2, importModule: 2, loadEngine: 3 },
  "static/ui/upgrade-answer.js": { "import(": 1, loadEngine: 5 }, // (the engine client, imported from the address the manifest names)
  "static/ui/upgrade-input.js": { fetch: 5, fetchImpl: 5, fetchTextWithin: 2, '"fetch" as a string': 1, "import(": 2, fetchBytes: 2, loadEngine: 5 },
  "static/ui/weights.js": { fetch: 2, fetchImpl: 6, fetchJson: 2, fetchTextWithin: 3, "import(": 1, loadJson: 1, fetchBytes: 4, importModule: 3, loadEngine: 2 }, // (`fetchImpl` is `app.fetchJson`: the list of files, the data of a trio and the item table)
  "static/ui/zone.js": { fetch: 2, fetchJson: 2 }, // (the one request of the control For my trio: a get, with no body, of the page's own file of the trio, only when a trio is chosen; the parameter and the call)
  "templates/base.html.j2": { "<img|script|iframe|link|embed|object (an address outside the site)": 3, "<form": 1 }, // (the picture of the pair of ogres in the footer, whose address the template makes from the name of the site's own art file; the form of the search box in the header of every page: a get to /search/, which the policy (form-action 'self') lets go to this site and nowhere else; the canonical link, which names the page, and the icon, which is a data address: neither loads anything from another place)
  "worker/proxy.js": { fetch: 5, fetchFn: 7, '"fetch" as a string': 1, "/v1": 13, 'method: "POST"': 4, Request: 1 }, // (the proxy asks the service's origin, once, and the worker passes a path that is not the service's on to the site's files; a sentence names the class of what it is handed)
};

/** The count of every mark in every script of `texts` (a map from the name of a file to its text), as {file: {mark: count}}, the marks that are not there left out. */
function tally(texts) {
  const out = {};
  for (const [file, text] of Object.entries(texts)) {
    const kind = kindOf(file);
    for (const [mark, pattern, kinds = EVERY_KIND] of MARKS) {
      if (!kinds.includes(kind)) continue;
      const count = typeof pattern === "function" ? pattern(text, kind) : (text.match(pattern) ?? []).length;
      if (count > 0) (out[file] ??= {})[mark] = count;
    }
  }
  return out;
}

/** What differs between two tallies, one line for each file and mark: `file: mark was N, is M`. */
function changes(found, listed) {
  const lines = [];
  for (const file of [...new Set([...Object.keys(found), ...Object.keys(listed)])].sort()) {
    for (const mark of new Set([...Object.keys(found[file] ?? {}), ...Object.keys(listed[file] ?? {})])) {
      const was = listed[file]?.[mark] ?? 0;
      const is = found[file]?.[mark] ?? 0;
      if (was !== is) lines.push(`${file}: ${mark} was ${was}, is ${is}`);
    }
  }
  return lines;
}

describe("the senders", () => {
  it("are listed, by file and count, over every script the site ships, comments included: a change of a count fails with the file and the mark", () => {
    expect(changes(tally(sources()), SENDERS)).toEqual([]);
  });

  it("are looked for in every folder under static/, the browser engine's included, and in the worker and the templates, and no file of another kind than a script or the plain data and style files is under static/", () => {
    const names = filesOf().map(([, name]) => name);
    const scriptNames = Object.keys(sources());
    for (const folder of ["static/engine/", "static/remote/", "static/ui/", "static/input/", "worker/", "templates/"]) expect(scriptNames.some((name) => name.startsWith(folder)), folder).toBe(true);
    expect(scriptNames).toEqual(expect.arrayContaining(["worker/proxy.js", "templates/trio.html.j2", "templates/base.html.j2"]));
    expect(scriptNames.length).toBeGreaterThan(40);
    expect(names.filter((name) => !name.endsWith(".js") && !NOT_SCRIPTS.some((end) => name.endsWith(end)))).toEqual([]);
  });

  it("names every file by its root, so that a file of one root cannot stand for or hide a file of another that has the same path below it", () => {
    const names = Object.keys(sources());
    expect(names.filter((name) => !/^(?:static|worker|templates)\//.test(name))).toEqual([]);
    expect(names.filter((name) => name.startsWith("static/")).every((name) => statSync(join(STATIC, name.slice("static/".length))).isFile())).toBe(true);
    expect(names.filter((name) => name.startsWith("worker/")).every((name) => statSync(join(SITE, name)).isFile())).toBe(true);
    expect(names.filter((name) => name.startsWith("templates/")).every((name) => statSync(join(SITE, name)).isFile())).toBe(true);
    expect(new Set(names).size).toBe(names.length);
    // the same path below two roots is two files with two names
    expect(["static/ui/weights.js", "worker/proxy.js"].every((name) => names.includes(name))).toBe(true);
  });

  // what a script that sends something out of its own looks like, put into a copy of a real script (or a script of its own) in memory: the sweep names the file and the mark of each
  const UNLISTED = [
    ['a method written in lower case ("post" is the same method to the browser)', "static/ui/weights.js", 'fetch("/v1/best-kit", { method: "post", body: JSON.stringify({}) });', ["fetch", "/v1"]],
    ["a key in quotes", "static/ui/weights.js", 'fetch("/v1/best-kit", { "method": "POST", body: JSON.stringify({}) });', ["fetch", "/v1"]],
    ["a template literal", "static/ui/weights.js", "fetch(`/v1/best-kit`, { method: `POST`, body: JSON.stringify({}) });", ["fetch", "/v1"]],
    ["a method that is a variable", "static/ui/weights.js", 'const method = "POST"; fetch(address, { method, body: JSON.stringify({}) });', ["fetch"]],
    ["a GET of the service", "static/ui/weights.js", 'fetch("/v1/meta");', ["fetch", "/v1"]],
    ["a sender in the browser engine's own list of files", "static/engine/manifest.js", 'fetch("/v1/best-kit", { method: "POST", body: JSON.stringify({}) });', ["fetch", "/v1"]],
    ['a string that holds " // " before the call (a line that a regex for comments would cut in two)', "static/ui/weights.js", 'const note = " // "; fetch("/v1/best-kit", { method: "POST", body: JSON.stringify({}) });', ["fetch", "/v1"]],
    ["a request for the value of a kit that takes its release from the list of files", "static/ui/weights.js", 'fetch("/v1/kit/value", { method: "post", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ expect_release: listed.dataRelease }) });', ["fetch", "/v1"]],
    ["the name the page gives to its fetch", "static/ui/weights.js", "await fetchFn(address, { method: m, body });", ["fetchFn"]],
    ["the other name the page gives to its fetch", "static/ui/shared-kit.js", "await fetchImpl(address, { method: m, body });", ["fetchImpl"]],
    ["a fetch under another name", "static/ui/weights.js", "const send = window.fetch.bind(window); send(address, { method: m, body });", ["fetch"]],
    ["a fetch under another name, with no receiver", "static/ui/weights.js", "const send = fetch; send(address);", ["fetch"]],
    ["a fetch looked up by its name", "static/ui/weights.js", 'globalThis["fetch"](address);', ['"fetch" as a string']],
    ["a request made apart from the call", "static/ui/weights.js", "const request = new Request(address, { method: m }); await go(request);", ["new Request("]],
    ["an XMLHttpRequest", "static/ui/motes.js", 'const call = new XMLHttpRequest(); call.open("POST", address);', ["XMLHttpRequest"]],
    ["a beacon", "static/ui/motes.js", "navigator.sendBeacon(address, body);", ["sendBeacon"]],
    ["an EventSource", "static/ui/motes.js", "new EventSource(address);", ["EventSource"]],
    ["a WebSocket", "static/ui/motes.js", "new WebSocket(address);", ["WebSocket"]],
    ["a string that holds the service's path, whatever calls it", "static/ui/motes.js", 'const where = "/v1" + "/best-kit";', ["/v1"]],
    ["a call of the transport from a section of the page", "static/ui/motes.js", "await service.post(path, body);", [".post"]],
    ["a body of its own", "static/ui/motes.js", "const wire = bestKitBody(request, release);", ["bestKitBody("]],
    ["a script of a folder that is not looked at today", "static/art/sender.js", 'fetch("/v1/best-kit", { method: "POST" });', ["fetch", "/v1"]],
    ["a script in a folder of its own", "static/extra/sender.js", 'new Request("/v1/best-kit");', ["new Request(", "/v1"]],
    // the plain ways to send that a call mark with no space in it, or a list of names, does not see
    ["a call with a space before its bracket", "static/ui/weights.js", 'fetch ("/v1/best-kit", { method: "post", body });', ["fetch", "/v1"]],
    ["a call with a space before its bracket, through the window", "static/ui/weights.js", 'win.fetch (addr + "/best-kit", { method: "post", body });', ["fetch"]],
    ["a call with a line break before its bracket", "static/ui/weights.js", "fetch\n(addr, { method: m, body });", ["fetch"]],
    ["a request with a space before its bracket", "static/rogue-new.js", 'const request = new Request (addr + "/best-kit", { method: "post", body });', ["new Request("]],
    ["a body builder with a space before its bracket", "static/ui/motes.js", "const wire = bestKitBody (request, release);", ["bestKitBody("]],
    ["the page's own fetch, handed to the sections (`fetchJson`), called with an address of the service", "static/ui/weights.js", 'await app.fetchJson(listed.service.address + "/best-kit", { method: "post", body });', ["fetchJson"]],
    ["the page's own fetch, called from the page", "static/trio.js", 'await this.fetchJson(address + "/best-kit", { method: "post", body });', ["fetchJson"]],
    ["the helper of the list of files, which takes the options of a request", "static/ui/motes.js", 'await fetchTextWithin(fetchImpl, address, { method: "post", body }, 5000);', ["fetchTextWithin"]],
    ["a fetch returned from a function", "static/ui/weights.js", "const get = () => { return window.fetch.call(window, address, init); };", ["fetch"]],
    ["a fetch called through call, after await", "static/ui/weights.js", "await window.fetch.call(window, address, init);", ["fetch"]],
    ["a fetch called as an optional call", "static/ui/weights.js", "await window.fetch?.(address, init);", ["fetch"]],
    ["a fetch taken out of the window", "static/ui/weights.js", "const { fetch: go } = window; await go(address, init);", ["fetch"]],
    ["a fetch handed to Reflect.apply with a comment in front of it", "static/ui/weights.js", "Reflect.apply(/***/ fetch, window, [address, init]);", ["fetch"]],
    ["a script of a file that is new", "static/rogue-new.js", 'fetch ("/v1/best-kit", { method: "POST", body: "{}" });', ["fetch", "/v1"]],
    ["the worker that passes the routes on, which sends from the edge", "worker/proxy.js", 'fetch("/v1/best-kit", { method: "POST", body: "{}" });', ["fetch", "/v1"]],
    ["a second script of the worker's folder", "worker/other.js", 'fetch(origin + "/v1/best-kit");', ["fetch", "/v1"]],
    ["a template", "templates/trio.html.j2", '<script>fetch("/v1/best-kit", { method: "POST", body: "{}" });</script>', ["fetch", "/v1"]],
    // the ways to send that have no call of fetch and no path of the service in them: the address the page has read from the list of files is all they need
    ["a form made in a script, that submits", "static/ui/weights.js", 'const form = document.createElement("form"); form.method = "POST"; form.action = listed.service.address + "/best-kit"; form.submit();', [".submit("]],
    ["a form that submits, with a space before its bracket", "static/ui/motes.js", "form.submit ();", [".submit("]],
    ["a form that submits through its optional call", "static/ui/motes.js", "form.submit?.();", [".submit("]],
    ["a form that is submitted by its request", "static/ui/motes.js", "form.requestSubmit();", ["requestSubmit("]],
    ["a form in a template", "templates/trio.html.j2", '<form action="https://api.example/best-kit" method="POST"><input name="x"></form>', ["<form"]],
    ["a form in a script, as markup", "static/ui/weights.js", 'host.innerHTML = `<form action="${address}/best-kit" method="post"></form>`;', ["<form"]],
    ["a form in capital letters", "templates/base.html.j2", '<FORM action="https://api.example/best-kit" method="POST">', ["<form"]],
    ["a picture with a source", "static/ui/weights.js", 'const picture = new Image(); picture.src = listed.service.address + "/meta";', ["new Image"]],
    ["a picture with a source, with a space or a line break in the name", "static/ui/motes.js", "const picture = new  Image (); picture.src = address;", ["new Image"]],
    ["a dynamic import of an address", "static/ui/weights.js", 'await import(listed.service.address + "/meta");', ["import("]],
    ["a dynamic import with a space before its bracket", "static/ui/motes.js", "const loaded = await import (address);", ["import("]],
    ["the page's own GET of a file, handed to the sections (`loadJson`)", "static/ui/weights.js", 'const list = await app.loadJson(listed.service.address + "/meta");', ["loadJson"]],
    ["the GET of a file of the effects section (`getJson`)", "static/ui/exalt.js", 'const reply = await getJson(env.address + "/meta");', ["getJson"]],
    ["the GET of bytes (`fetchBytes`)", "static/ui/weights.js", 'const bytes = await fetchBytes(listed.service.address + "/meta");', ["fetchBytes"]],
    ["a call of the transport that is an optional call", "static/ui/motes.js", "await service.post?.(path, body);", [".post?.("]],
    ["a stream of the transport that is an optional call", "static/ui/motes.js", "await service.stream?.(path, body, handlers);", [".stream?.("]],
    ["a call of the transport through a bracket", "static/ui/motes.js", 'await service["post"](path, body);', ['["post"]']],
    ["a stream of the transport through a bracket", "static/ui/motes.js", 'await service["stream"](path, body, handlers);', ['["stream"]']],
    ["a request made through Reflect.construct", "static/ui/weights.js", "const request = Reflect.construct(Request, [address, init]);", ["Reflect.construct"]],
    ["the transport's post taken as a value, handed on under another name", "static/ui/motes.js", "const send = service.post; await send(path, body);", [".post"]],
    ["the transport's post bound to it", "static/ui/motes.js", "const send = service.post.bind(service); await send(path, body);", [".post"]],
    ["the transport's stream taken as a value", "static/ui/motes.js", "const open = service.stream; await open(path, body, handlers);", [".stream"]],
    ["the transport's stream called through call", "static/ui/motes.js", "await service.stream.call(service, path, body, handlers);", [".stream"]],
    ["a request made through Reflect.construct, with white space", "static/ui/motes.js", "const request = Reflect . construct (Request, [address]);", ["Reflect.construct"]],
    // the same ways out, written so that the plain marks above do not see them: a name in a bracket, a method called through its prototype, a picture or a form made by an element
    ["a form made by createElement and submitted through a bracket", "static/ui/weights.js", 'const f = doc.createElement("form"); f.action = address + "/best-kit"; f["submit"]();', ["createElement(form|img|script|iframe|link|a)", '["submit"]']],
    ["a form made by createElement and submitted through a bracket, in single quotes", "static/ui/motes.js", "const f = doc.createElement('form'); f.action = address; f['submit']();", ["createElement(form|img|script|iframe|link|a)", '["submit"]']],
    ["a form submitted through the prototype of its class", "static/ui/weights.js", "HTMLFormElement.prototype.submit.call(f);", ["HTMLFormElement", "prototype.submit", ".submit.call("]],
    ["a form submitted through the prototype of its class, bound", "static/ui/motes.js", "const go = HTMLFormElement.prototype.submit.bind(f); go();", ["HTMLFormElement", "prototype.submit", ".submit.call("]],
    ["a form submitted through call, with white space", "static/ui/motes.js", "f.submit . call (f);", [".submit.call("]],
    ["a picture made by createElement, with a source", "static/ui/weights.js", 'const i = doc.createElement("img"); i.src = address + "/meta";', ["createElement(form|img|script|iframe|link|a)"]],
    ["a picture made by createElement, in backticks", "static/ui/motes.js", "const i = doc.createElement(`img`); i.src = address;", ["createElement(form|img|script|iframe|link|a)"]],
    ["a script element with a source", "static/ui/weights.js", 'const s = doc.createElement("script"); s.src = address + "/meta"; doc.head.append(s);', ["createElement(form|img|script|iframe|link|a)"]],
    ["a frame element with a source", "static/ui/motes.js", 'const frame = document.createElement ("iframe"); frame.src = address;', ["createElement(form|img|script|iframe|link|a)"]],
    ["a link element with a reference", "static/ui/motes.js", 'const sheet = document.createElement("link"); sheet.href = address;', ["createElement(form|img|script|iframe|link|a)"]],
    ["an anchor element, clicked", "static/ui/motes.js", 'const a = document.createElement("a"); a.href = address; a.click();', ["createElement(form|img|script|iframe|link|a)"]],
    ["an element made through an optional call", "static/ui/motes.js", 'const i = doc.createElement?.("img");', ["createElement(form|img|script|iframe|link|a)"]],
    ["a picture made through the window", "static/ui/weights.js", "const picture = new window.Image(); picture.src = address;", ["Image("]],
    ["a picture made through the window, with a space", "static/ui/motes.js", "const picture = new globalThis.Image (); picture.src = address;", ["Image("]],
    ["a picture made through Reflect.construct", "static/ui/motes.js", "const picture = Reflect.construct(window.Image, []); picture.src = address;", ["Reflect", "Reflect.construct"]],
    ["a request made through Reflect, with the name in a bracket", "static/ui/weights.js", 'const request = Reflect["construct"](Request, [address, init]);', ["Reflect"]],
    ["a request made through Reflect.apply of the class", "static/ui/motes.js", "const send = Reflect.apply(Function.prototype.call, window.fetch, [window, address]);", ["Reflect", "fetch"]],
    ["a worker made from an address", "static/ui/weights.js", 'const worker = new Worker(address + "/meta");', ["Worker("]],
    ["a worker made from an address, with a space and through the window", "static/ui/motes.js", "const worker = new window.Worker (address);", ["Worker("]],
    ["a shared worker made from an address", "static/ui/motes.js", "const worker = new SharedWorker(address);", ["Worker("]],
    ["a worker's own loader of scripts", "static/engine/worker.js", "importScripts(address + '/meta');", ["importScripts("]],
    ["a worker's own loader of scripts, with a space", "static/engine/worker.js", "self.importScripts (address);", ["importScripts("]],
    ["the transport's post destructured out of the service", "static/ui/motes.js", "const { post } = service; await post(path, body);", ["{ post"]],
    ["the transport's stream destructured out of the service", "static/ui/motes.js", "const { stream } = service; await stream(path, body, handlers);", ["{ stream"]],
    ["the transport's post destructured as the second name of several", "static/ui/motes.js", "const { stream, post } = service; await post(path, body);", [", post"]],
    ["the transport's stream destructured as the second name of several, on its own line", "static/ui/motes.js", "const {\n  post,\n  stream\n} = service; await stream(path, body, handlers);", ["{ post", ", stream"]],
    ["the transport's post destructured under another name", "static/ui/motes.js", "const { post: send } = service; await send(path, body);", ["{ post", "post:"]],
    ["the transport's stream destructured under another name, as the second of several", "static/ui/motes.js", "const { post: send, stream: open } = service; await open(path, body, handlers);", ["{ post", "post:", ", stream", "stream:"]],
    ["the transport's stream destructured under another name, as the first of several", "static/ui/motes.js", "const { stream: open, post: send } = service; await send(path, body);", ["{ stream", "stream:", ", post", "post:"]],
    ["the transport's post as a parameter that is destructured", "static/ui/motes.js", "export const run = ({ post }, path, body) => post(path, body);", ["{ post"]],
    ["the transport's post given a name by a key of an object", "static/ui/motes.js", "const tools = { post: service.post, stream: service.stream };", ["post:", "stream:"]],
    // white space, a line break or a comment between a dot and the name that follows it
    ["the transport's post called with a space after the dot", "static/ui/motes.js", "await service. post(path, body);", [".post"]],
    ["the transport's post called with a line break after the dot", "static/ui/motes.js", "await service.\npost(path, body);", [".post"]],
    ["the transport's post called with a comment after the dot", "static/ui/motes.js", "await service./* a comment */post(path, body);", [".post"]],
    ["the transport's post called with a line comment after the dot", "static/ui/motes.js", "await service.// a comment\npost(path, body);", [".post"]],
    ["the transport's stream called with a space after the dot", "static/ui/motes.js", "await service. stream(path, body, handlers);", [".stream"]],
    ["the transport's stream called with a line break after the dot", "static/ui/motes.js", "await service.\nstream(path, body, handlers);", [".stream"]],
    ["the transport's post called as an optional call, with a space after the dot", "static/ui/motes.js", "await service. post ?. (path, body);", [".post?.("]],
    ["the transport's stream called as an optional call, with a space after the dot", "static/ui/motes.js", "await service. stream ?. (path, body, handlers);", [".stream?.("]],
    ["a form that submits, with a space after the dot", "static/ui/weights.js", "form. submit();", [".submit(", ".submit"]],
    ["a form that submits, with a line break after the dot", "static/ui/weights.js", "form.\nsubmit();", [".submit(", ".submit"]],
    ["a form that submits through its optional call, with a space after the dot", "static/ui/weights.js", "form. submit?.();", [".submit(", ".submit"]],
    ["a form submitted through call, with a space after the dot", "static/ui/weights.js", "HTMLFormElement.prototype. submit . call (f);", [".submit.call(", ".submit"]],
    ["a form's submit bound, with a space after the dot", "static/ui/weights.js", "const go = f. submit . bind (f); go();", [".submit.call(", ".submit"]],
    // the method of a form taken as a value, and every mention of the name that submits
    ["a form's submit taken as a value", "static/ui/weights.js", "const go = form.submit; go.call(form);", [".submit"]],
    ["a form's submit taken as a value, with a space after the dot", "static/ui/weights.js", "const go = form. submit; go.call(form);", [".submit"]],
    ["a form's requestSubmit taken as a value", "static/ui/weights.js", "const go = form.requestSubmit; go.call(form);", ["requestSubmit"]],
    ["a form's requestSubmit called through call", "static/ui/weights.js", "f.requestSubmit.call(f);", ["requestSubmit"]],
    ["a form's requestSubmit called through a bracket", "static/ui/weights.js", 'f["requestSubmit"]();', ["requestSubmit"]],
    ["a form's requestSubmit called as an optional call", "static/ui/weights.js", "f.requestSubmit?.();", ["requestSubmit"]],
    // every mention of the names of a class or a function that sends, not only a call of it
    ["a request made through the window", "static/ui/weights.js", 'return new window.Request(address + "/best-kit", { method: "post", body });', ["Request"]],
    ["the Request class taken as a value", "static/ui/weights.js", 'const Req = Request; return new Req(address + "/best-kit");', ["Request"]],
    ["the Request class taken out of the window", "static/ui/weights.js", "const { Request: Req } = window; await go(new Req(address));", ["Request"]],
    ["a picture made through the window, with no bracket", "static/ui/weights.js", "const picture = new window.Image; picture.src = address;", ["Image"]],
    ["the Image class taken as a value", "static/ui/weights.js", "const Pic = window.Image; const picture = new Pic(); picture.src = address;", ["Image"]],
    ["the Worker class taken as a value", "static/ui/weights.js", "const W = window.Worker; return new W(address);", ["Worker"]],
    ["the SharedWorker class taken as a value", "static/ui/weights.js", "const W = window.SharedWorker; return new W(address);", ["Worker"]],
    ["a worker's loader of scripts, as an optional call", "static/engine/worker.js", "self.importScripts?.(address);", ["importScripts"]],
    ["a worker's loader of scripts, through call", "static/engine/worker.js", "self.importScripts.call(self, address);", ["importScripts"]],
    ["a worker's loader of scripts, through a bracket", "static/engine/worker.js", 'self["importScripts"](address);', ["importScripts"]],
    ["the transport made through another name of its import", "static/ui/motes.js", 'import { createService as make } from "../remote/transport.js";', ["createService"]],
    ["the transport's maker taken as a value", "static/ui/motes.js", "const make = remote.createService; make(options);", ["createService"]],
    ["the transport made through another name, and its post taken out by a key in quotes", "static/ui/motes.js", 'import { createService as mk } from "../remote/transport.js";\nconst { "post": go } = mk(options); await go(path, body);', ["createService", '"post":']],
    // the other ways to send or to load that a page has
    ["a deferred fetch with a body", "static/ui/motes.js", "fetchLater(address, { method: m, body });", ["fetchLater"]],
    ["a deferred fetch of the window", "static/ui/motes.js", "window.fetchLater(address, init);", ["fetchLater"]],
    ["a picture element made in a namespace", "static/ui/weights.js", 'const i = doc.createElementNS("http://www.w3.org/1999/xhtml", "img"); i.src = address;', ["createElementNS"]],
    ["a form element made in a namespace", "static/ui/weights.js", 'const f = doc.createElementNS("http://www.w3.org/1999/xhtml", "form"); f.action = address;', ["createElementNS"]],
    ["an svg picture made in a namespace, the namespace held in a variable", "static/ui/weights.js", 'const i = doc.createElementNS(SVG, "image"); i.setAttribute("href", address);', ["createElementNS"]],
    ["the namespaced maker of elements taken as a value", "static/ui/weights.js", "const make = doc.createElementNS.bind(doc); make(NS, tag);", ["createElementNS"]],
    ["a sound made from an address", "static/ui/motes.js", "const sound = new Audio(address); await sound.play();", ["Audio"]],
    ["a sound made from an address, through the window", "static/ui/motes.js", "const sound = new window.Audio(address);", ["Audio"]],
    ["the Audio class taken as a value", "static/ui/motes.js", "const Sound = window.Audio; new Sound(address);", ["Audio"]],
    ...["video", "audio", "source", "embed", "object"].map((tag) => [`a ${tag} element made by createElement`, "static/ui/motes.js", `const e = document.createElement("${tag}"); e.src = address; document.body.append(e);`, ["createElement(video|audio|source|embed|object)"]]),
    ["a video element made by createElement, in single quotes", "static/ui/motes.js", "const e = document.createElement('video'); e.src = address;", ["createElement(video|audio|source|embed|object)"]],
    ["a video element made by createElement, in backticks and capital letters", "static/ui/motes.js", "const e = document.createElement(`VIDEO`); e.src = address;", ["createElement(video|audio|source|embed|object)"]],
    ["a video element made through an optional call, with a space", "static/ui/motes.js", 'const e = doc.createElement ?. ("video");', ["createElement(video|audio|source|embed|object)"]],
    ["an element that is given a source through a property", "static/ui/weights.js", 'doc.querySelector(".logo").src = address;', [".src"]],
    ["an element that is given a list of sources through a property, with a space after the dot", "static/ui/weights.js", 'doc.querySelector(".logo"). srcset = address;', [".src"]],
    // the transport's post and stream destructured out of it with a key in quotes, first or after another name
    ["the transport's post destructured by a key in quotes", "static/ui/motes.js", 'const { "post": send } = service; await send(path, body);', ['"post":']],
    ["the transport's stream destructured by a key in quotes", "static/ui/motes.js", 'const { "stream": open } = service; await open(path, body, handlers);', ['"stream":']],
    ["the transport's post destructured by a key in single quotes, after another name", "static/ui/motes.js", "const { stream, 'post': send } = service; await send(path, body);", ['"post":']],
    ["the transport's stream destructured by a key in quotes, after another name", "static/ui/motes.js", 'const { post, "stream": open } = service; await open(path, body, handlers);', ['"stream":']],
    ["the transport's stream destructured by a key in quotes, on its own line", "static/ui/motes.js", 'const {\n  post,\n  "stream": open,\n} = service;', ['"stream":']],
    // markup written as a string in a script (for innerHTML or insertAdjacentHTML): every mention of the tags that load, whatever they hold
    ...["img", "script", "iframe", "link", "embed", "object"].map((tag) => [`a ${tag} written as markup in a script`, "static/ui/weights.js", `host.innerHTML = \`<${tag} src="\${address}/meta">\`;`, ["<img|script|iframe|link|embed|object"]]),
    ["a picture written as markup in a script, in capital letters", "static/ui/motes.js", "host.insertAdjacentHTML('beforeend', '<IMG SRC=\"' + address + '\">');", ["<img|script|iframe|link|embed|object"]],
    ["a picture written as markup in a script, with a source that is a file of the site", "static/ui/motes.js", "host.innerHTML = '<img src=\"/assets/art/coin.png\">';", ["<img|script|iframe|link|embed|object"]],
    ["a picture written as markup in a worker's script", "worker/proxy.js", "const page = '<img src=\"x\">';", ["<img|script|iframe|link|embed|object"]],
    // markup of a template: a tag that loads, with a source or a reference that is not a file of the site
    ["a picture of another site in a template", "templates/trio.html.j2", '<img src="https://api.example/meta">', ["<img|script|iframe|link|embed|object (an address outside the site)"]],
    ["a script of another site in a template", "templates/trio.html.j2", '<script src="https://api.example/a.js"></script>', ["<img|script|iframe|link|embed|object (an address outside the site)"]],
    ["a frame of another site in a template", "templates/trio.html.j2", '<iframe src="https://api.example/frame"></iframe>', ["<img|script|iframe|link|embed|object (an address outside the site)"]],
    ["a stylesheet of another site in a template", "templates/trio.html.j2", '<link rel="stylesheet" href="https://api.example/a.css">', ["<img|script|iframe|link|embed|object (an address outside the site)"]],
    ["an embed of another site in a template", "templates/trio.html.j2", '<embed src="https://api.example/e">', ["<img|script|iframe|link|embed|object (an address outside the site)"]],
    ["an object of another site in a template", "templates/trio.html.j2", '<object data="https://api.example/o"></object>', ["<img|script|iframe|link|embed|object (an address outside the site)"]],
    ["a picture with an address with no scheme, in a template", "templates/trio.html.j2", '<img src="//api.example/meta">', ["<img|script|iframe|link|embed|object (an address outside the site)"]],
    ["a picture with a list of sources, in a template", "templates/trio.html.j2", '<img srcset="https://api.example/meta 2x">', ["<img|script|iframe|link|embed|object (an address outside the site)"]],
    ["a picture whose address is a value of the page, in a template", "templates/trio.html.j2", '<img src="{{ listed.service.address }}/meta">', ["<img|script|iframe|link|embed|object (an address outside the site)"]],
    ["a picture in capital letters, with an address in no quotes, in a template", "templates/base.html.j2", "<IMG SRC=https://api.example/meta>", ["<img|script|iframe|link|embed|object (an address outside the site)"]],
    ["a picture in single quotes over two lines, in a template", "templates/base.html.j2", "<img\n  alt='x'\n  src='https://api.example/meta'>", ["<img|script|iframe|link|embed|object (an address outside the site)"]],
    ["a picture whose scheme is written as an entity, in a template", "templates/trio.html.j2", '<img src="&#104;ttps://api.example/meta">', ["<img|script|iframe|link|embed|object (an address outside the site)"]],
    ["a picture with a root address of the service, in a template (a root address is a file of the site to this mark, and the path of the service is the mark of the path)", "templates/trio.html.j2", '<img src="/v1/meta">', ["/v1"]],
    // the style and data files under static/ are read as well: the service's path, fetch and the other names, and an address in url( that is not a file of the site
    ["a style file that asks the service for a picture", "static/site.css", 'body { background-image: url("/v1/meta"); }', ["/v1", "url("]],
    ["a style file with a root address that is not the service's", "static/site.css", "body { background-image: url('/elsewhere/a.png'); }", ["url("]],
    ["a style file with an address of another site", "static/art/art.css", ".x { background: url(https://api.example/x.png); }", ["url("]],
    ["a style file with an address with no scheme", "static/art/art.css", ".x { background: url( //api.example/x.png ); }", ["url("]],
    ["a style file with a data address", "static/art/art.css", '.x { background: url("data:image/svg+xml,%3Csvg%3E"); }', ["url("]],
    ["a data file that names fetch and the path of the service", "static/ui/cfg.json", '{"f":"fetch","u":"/v1/best-kit"}', ["fetch", '"fetch" as a string', "/v1"]],
    ["a data file of the art that names the transport's post", "static/art/manifest.json", '{"post": "x"}', ['"post":']],
    ["a data file that holds markup for a script to write", "static/art/manifest.json", '{"html": "<img src=\\"x\\">"}', ["<img|script|iframe|link|embed|object"]],
    // the page's own wrappers of a dynamic import (each is one `import(` that is listed, so a call of the wrapper is a load that no other mark sees), and the builders of a body by their bare name
    ["the page's wrapper of a dynamic import, called with an address of the service", "static/ui/weights.js", 'export async function loadIt(importModule, addr) { return await importModule(addr + "/meta"); }', ["importModule"]],
    ["the engine loader the page is handed, called with an address of the service", "static/ui/upgrade-answer.js", 'export async function loadIt(loadEngine, addr) { return await loadEngine(addr + "/meta"); }', ["loadEngine"]],
    ["the wrapper of a dynamic import taken as a value", "static/ui/motes.js", "const go = app.importModule; await go(address);", ["importModule"]],
    ["the engine loader taken as a value, with a default", "static/ui/shared-kit.js", "const load = env.loadEngine ?? ((url) => fetchBytes(url));", ["loadEngine"]],
    ["the body of a best kit, built by a function imported under another name", "static/ui/motes.js", 'import { bestKitBody as mk } from "../remote/service.js";\nexport function wire(request, release) { return mk(request, release); }', ["bestKitBody"]],
    ["the three builders of a body, as optional calls", "static/ui/motes.js", 'export function wire(request, release) { return [bestKitBody?.(request, release), upgradeBody?.(request, release), kitBody?.("value", request, release)]; }', ["bestKitBody", "upgradeBody", "kitBody"]],
    ["the body of an Upgrade, taken as a value", "static/ui/motes.js", "const build = remote.upgradeBody; await send(path, build(request));", ["upgradeBody"]],
    ["the body of the value of a kit, taken as a value", "static/ui/motes.js", "const build = remote.kitBody; await send(path, build(kind, request));", ["kitBody"]],
    // a style file asks for an address by a string of `@import` as well as by `url(`, and `url(` is a function of any letter case
    ["a style file that imports a sheet of another site by a string", "static/site.css", '@import "https://api.example/x.css";', ["@import (an address outside the site)"]],
    ["a style file that imports a sheet by a root address", "static/site.css", '@import "/elsewhere/x.css";', ["@import (an address outside the site)"]],
    ["a style file that imports a sheet by an address with no scheme", "static/site.css", '@import "//api.example/x.css";', ["@import (an address outside the site)"]],
    ["a style file that imports a sheet by a string in single quotes, in capital letters", "static/art/art.css", "@IMPORT 'https://api.example/x.css';", ["@import (an address outside the site)"]],
    ["a style file that imports a sheet by a string, with no white space after the rule", "static/art/art.css", '@import"https://api.example/x.css";', ["@import (an address outside the site)"]],
    ["a style file that asks for a picture of another site with the function in capital letters", "static/site.css", 'body { background-image: URL("https://api.example/x.png"); }', ["url("]],
    ["a style file that asks for a root address with the function in capital letters", "static/site.css", 'body { background-image: URL("/elsewhere/x.png"); }', ["url("]],
    ["a style file that asks for an address with the function in mixed case", "static/art/art.css", ".x { background: Url(https://api.example/x.png); }", ["url("]],
  ];

  it.each(UNLISTED)("fails for a sender nobody listed: %s", (_what, file, code, marks) => {
    const copy = { ...sources(), [file]: `${sources()[file] ?? ""}\n${code}\n` };
    const found = changes(tally(copy), SENDERS);
    expect(found.length).toBeGreaterThan(0);
    for (const mark of marks) expect(found.some((line) => line.startsWith(`${file}: ${mark} was`)), `${file} ${mark}: ${found.join("; ")}`).toBe(true);
  });

  it("reads the style and data files under static/ as it reads the scripts, and not the pictures", () => {
    const names = Object.keys(sources());
    const written = filesOf().map(([, name]) => name);
    const texts = written.filter((name) => name.endsWith(".css") || name.endsWith(".json"));
    expect(texts.length).toBeGreaterThan(2);
    for (const name of texts) expect(names, name).toContain(`static/${name}`);
    for (const name of written.filter((name) => name.endsWith(".png"))) expect(names, name).not.toContain(`static/${name}`);
  });

  it("does not count a tag of a template whose address is a file of the site, a tag with no address, or an address in url( that is relative to the page's own files", () => {
    const quiet = {
      "templates/trio.html.j2": [
        '<link rel="stylesheet" href="{{ assets.css }}">',
        '<script src="{{ assets.boot }}"></script>',
        '<script type="module" src="{{ assets.app }}"></script>',
        '<img src="/assets/art/coin.png" alt="">',
        '<img src="art/coin.png" alt="">',
        '<img src="coin.png" alt="">',
        "<script>const x = 1;</script>",
        '<a href="https://example.org/">a link that is not a loaded one</a>',
        '<a href="/rules/#x"><span>a link</span></a>',
      ].join("\n"),
      "static/art/art.css": ':root{--a:url("emblem.png");--b:url(tile.png);--c:url(  "sub/tile.png"  );--d:url(#clip);--e:url(../art/x.png);--f:URL("emblem.png");--g:Url(tile.png)}\n@import "./art/x.css";\n@import \'sub/x.css\';\n@import "../x.css";',
      "static/ui/weights.js": 'const base = new URL("a/b", location.href); const same = new URL(base);',
    };
    for (const [file, code] of Object.entries(quiet)) expect(changes(tally({ ...sources(), [file]: `${sources()[file] ?? ""}\n${code}\n` }), SENDERS), file).toEqual([]);
  });

  it("counts each tag of a template that has an address outside the site, and none of the tags that have a file of the site", () => {
    const base = sources()["templates/trio.html.j2"];
    const two = changes(tally({ ...sources(), "templates/trio.html.j2": `${base}\n<img src="art/a.png"><img src="https://api.example/a"><img src="https://api.example/b">\n` }), SENDERS);
    expect(two).toEqual(["templates/trio.html.j2: <img|script|iframe|link|embed|object (an address outside the site) was 0, is 2"]);
  });

  it("counts a tag written as markup in a script by the mark of scripts alone, whatever its address is", () => {
    const weights = sources()["static/ui/weights.js"];
    for (const code of ["host.innerHTML = '<img src=\"https://api.example/x\">';", "host.innerHTML = '<img src=\"/assets/art/coin.png\">';", "host.innerHTML = '<script></script>';"]) {
      expect(changes(tally({ ...sources(), "static/ui/weights.js": `${weights}\n${code}\n` }), SENDERS), code).toEqual(["static/ui/weights.js: <img|script|iframe|link|embed|object was 0, is 1"]);
    }
  });

  it("fails as well for a sender that is taken out of a place that is listed, and for one that is added where one is listed (the count is the count)", () => {
    const transport = sources()["static/remote/transport.js"];
    const listed = SENDERS["static/remote/transport.js"].fetchFn;
    expect(changes(tally({ ...sources(), "static/remote/transport.js": transport.replace("await fetchFn(", "await other(") }), SENDERS)).toEqual([`static/remote/transport.js: fetchFn was ${listed}, is ${listed - 1}`]);
    expect(changes(tally({ ...sources(), "static/remote/transport.js": `${transport}
fetchFn(address, { method: "POST" });` }), SENDERS)).toEqual(expect.arrayContaining([`static/remote/transport.js: fetchFn was ${listed}, is ${listed + 1}`]));
    // a space or a line break before the bracket of a call that is listed changes no count, and does not hide a call: the call is a mention of the name
    expect(changes(tally({ ...sources(), "static/remote/transport.js": transport.replace("await fetchFn(", "await fetchFn (") }), SENDERS)).toEqual([]);
  });

  it("none of them reads the release the site's manifest lists: the release in a request is the page's, which the transport says", () => {
    for (const file of ["static/remote/client.js", "static/remote/kitvalue.js", "static/remote/service.js"]) {
      expect(sources()[file], file).not.toMatch(/dataRelease|listed\.release|manifest\.release|data_release/);
    }
  });
});

// ---- the requests ---------------------------------------------------------------------------------------------------------------------------

describe("what the transport sends", () => {
  const sentBy = async (page, body, how = "post", answer = { versions: { data_release: PAGE_RELEASE, rules_version: PAGE_RULES } }) => {
    const served = serviceFetch({ answers: () => answer });
    const service = createService({ fetch: served.fetchImpl, window: page.window, location: PAGE });
    const call = how === "post" ? service.post("/best-kit", body) : service.stream("/upgrade", body, { onLine() {} });
    await call.catch(() => {});
    return served.calls.map((c) => c.body);
  };

  it("has the release of the page in the key where the builder put it, whatever the builder was given", async () => {
    const page = remotePage({ release: NEWER });
    const [wire] = await sentBy(page, { trio: "pal-mnk-ber", expect_release: "data-2026-10-14", budget_ms: 5 });
    expect(wire).toBe(`{"trio":"pal-mnk-ber","expect_release":"${NEWER}","budget_ms":5}`);
    const [streamed] = await sentBy(page, { mode: "farm-path", expect_release: "data-2000-01-01", steps: 2 }, "stream");
    expect(streamed).toBe(`{"mode":"farm-path","expect_release":"${NEWER}","steps":2}`);
  });

  it("puts the release in a body whose builder left it out, and in one whose builder gave it a value that is not a release", async () => {
    const page = remotePage({ release: NEWER });
    expect((await sentBy(page, { trio: "x" }))[0]).toBe(`{"trio":"x","expect_release":"${NEWER}"}`);
    for (const odd of [null, undefined, "", 5, "data-1999-12-31", { release: NEWER }]) {
      const [wire] = await sentBy(page, { trio: "x", expect_release: odd });
      expect(JSON.parse(wire).expect_release, String(odd)).toBe(NEWER);
    }
  });

  it("does not read the manifest's release for it: a manifest that lists another one changes nothing", async () => {
    const page = remotePage({ release: NEWER });
    const manifest = { ...(await import("./remote-harness.mjs")).remoteManifest(), data_release: "data-2040-01-01" };
    const served = serviceFetch({ manifest, answers: () => ({ versions: { data_release: NEWER, rules_version: PAGE_RULES } }) });
    const service = createService({ fetch: served.fetchImpl, window: page.window, location: PAGE });
    await service.post("/best-kit", { expect_release: manifest.data_release });
    expect(JSON.parse(served.calls[0].body).expect_release).toBe(NEWER);
  });

  it("sends nothing for a page that does not say which release it was built for, and says that the calculation is not available, whatever it says of its rules", async () => {
    for (const [release, rules] of [[null, PAGE_RULES], ["", PAGE_RULES], [null, null], ["", ""]]) {
      const served = serviceFetch({ answers: () => ({}) });
      const service = createService({ fetch: served.fetchImpl, window: remotePage({ release, rules }).window, location: PAGE });
      await expect(service.post("/best-kit", { trio: "x" })).rejects.toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
      await expect(service.stream("/upgrade", { mode: "farm-path" }, { onLine() {} })).rejects.toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
      expect(served.calls, `${release} ${rules}`).toEqual([]);
    }
    const bare = createService({ fetch: serviceFetch().fetchImpl, window: { location: { href: PAGE } }, location: PAGE }); // (no document at all)
    await expect(bare.post("/best-kit", {})).rejects.toMatchObject({ code: "unavailable" });
  });

  it("sends nothing for a page of a remote build from before the rules version was stamped (it has its release and no rules version) and gives it the reload notice: a reload brings a page that has both", async () => {
    for (const rules of [null, ""]) {
      const served = serviceFetch({ answers: () => ({}) });
      const service = createService({ fetch: served.fetchImpl, window: remotePage({ rules }).window, location: PAGE });
      const notice = { code: "engine-load", message: UPDATED_TEXT, updated: true };
      await expect(service.post("/best-kit", { trio: "x" })).rejects.toMatchObject(notice);
      await expect(service.stream("/upgrade", { mode: "farm-path" }, { onLine() {} })).rejects.toMatchObject(notice);
      expect(served.calls, String(rules)).toEqual([]);
    }
  });

  it("has the page's release in every body that leaves for every case of the client and the evaluator, a page of another release than the manifest's (the sweep over the traffic)", async () => {
    let bodies = 0;
    for (const c of ALL) {
      const { calls } = await driveRemote(c, { release: NEWER });
      for (const call of calls) {
        const body = JSON.parse(call.body);
        expect(body.expect_release, `${c.name} ${call.path}`).toBe(NEWER);
        bodies += 1;
      }
    }
    expect(bodies).toBeGreaterThanOrEqual(ALL.length); // (every case sent something, through the real client or the real evaluator and the real transport: only the network is the test's)
  });
});

// ---- the answers ----------------------------------------------------------------------------------------------------------------------------

describe("what the transport takes of an answer", () => {
  const MADE = { data_release: PAGE_RELEASE, rules_version: PAGE_RULES };
  const serviceOf = (answers, page = remotePage()) => createService({ fetch: serviceFetch({ answers: () => answers }).fetchImpl, window: page.window, location: PAGE });
  const updated = { code: "engine-load", message: UPDATED_TEXT, updated: true };

  it("shows an answer made under the release and the rules of the page", async () => {
    const answer = { versions: { ...MADE, engine_hash: "0".repeat(64), highs: "1.15.1" }, value: 5 };
    expect(await serviceOf(answer).post("/best-kit", {})).toEqual(answer);
  });

  it("refuses an answer made under another release, or under other rules, as a service that has changed", async () => {
    for (const versions of [{ ...MADE, data_release: "data-2026-12-08" }, { ...MADE, rules_version: "2026-12-08" }, { data_release: "data-2026-12-08", rules_version: "2026-12-08" }]) {
      const error = await serviceOf({ versions, value: 5 }).post("/best-kit", {}).catch((e) => e);
      expect(error, JSON.stringify(versions)).toBeInstanceOf(ServiceError);
      expect(error, JSON.stringify(versions)).toMatchObject(updated);
    }
  });

  it("does not take for its own an answer that says nothing of what it was made under", async () => {
    for (const answer of [{ value: 5 }, { versions: null }, { versions: {} }, { versions: { data_release: PAGE_RELEASE } }, { versions: { rules_version: PAGE_RULES } }, { versions: [PAGE_RELEASE, PAGE_RULES] }, { versions: { data_release: 5, rules_version: PAGE_RULES } }]) {
      await expect(serviceOf(answer).post("/best-kit", {}), JSON.stringify(answer)).rejects.toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
    }
  });

  /** What a stream gives the page, and how it ended: every part given on, and the error (null for none). */
  const streamed = async (parts, page) => {
    const seen = [];
    const error = await serviceOf(parts, page).stream("/upgrade", {}, { onLine: (part) => seen.push(part) }).then(() => null, (e) => e);
    return { seen: seen.map((part) => `${part.type}${part.index ?? ""}`), error };
  };
  const OTHER = { data_release: "data-2026-12-08", rules_version: "2026-12-08" };
  const STEP = (index, versions) => ({ type: "step", index, ...(versions === undefined ? {} : { versions }) });
  const DONE = { type: "done", stopped: "limit", steps: 1, elapsed_ms: 1 };

  it("takes an empty release or an empty rules version for a missing one: the answer is not the service's, it is not a service that has changed", async () => {
    for (const versions of [{ ...MADE, data_release: "" }, { ...MADE, rules_version: "" }, { data_release: "", rules_version: "" }, { data_release: "data-2026-12-08", rules_version: "" }, { data_release: "", rules_version: "2026-12-08" }]) {
      await expect(serviceOf({ versions, value: 5 }).post("/best-kit", {}), JSON.stringify(versions)).rejects.toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
      const seen = [];
      const error = await serviceOf([STEP(0, versions), STEP(1)]).stream("/upgrade", {}, { onLine: (part) => seen.push(part) }).catch((e) => e);
      expect(error, JSON.stringify(versions)).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
      expect(seen).toEqual([]);
    }
  });

  it("looks at the first part of a stream that has an answer, whatever its type: made under another release or other rules, it ends there and not a part of it is shown", async () => {
    for (const part of [STEP(0, { ...MADE, rules_version: "2026-12-08" }), { type: "set", versions: OTHER }, { type: "slots", versions: OTHER }, { type: "notice", versions: OTHER }, { versions: OTHER }]) {
      const { seen, error } = await streamed([part, STEP(1), DONE]);
      expect(error, JSON.stringify(part)).toMatchObject(updated);
      expect(seen, JSON.stringify(part)).toEqual([]);
    }
  });

  it("gives on a stream made under the page's release and rules, whatever the type of its first part; the parts after it say nothing of it", async () => {
    for (const first of [STEP(0, MADE), { type: "set", versions: MADE }, { type: "slots", versions: MADE }, { type: "notice", versions: MADE }]) {
      const { seen, error } = await streamed([first, STEP(1), DONE]);
      expect(error, first.type).toBeNull();
      expect(seen, first.type).toEqual([`${first.type}${first.index ?? ""}`, "step1", "done"]);
    }
  });

  it("does not take for its own a stream whose first part is not a step: a set, a slots or a part of a type the page does not know that says nothing of what it was made under is refused, and not given on", async () => {
    for (const first of [{ type: "set" }, { type: "slots" }, { type: "notice" }, {}, { type: "set", versions: null }, { type: "slots", versions: {} }, { type: "set", versions: { data_release: PAGE_RELEASE } }, { type: "set", versions: [PAGE_RELEASE, PAGE_RULES] }]) {
      const { seen, error } = await streamed([first, { type: "set" }, DONE]);
      expect(error, JSON.stringify(first)).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
      expect(seen, JSON.stringify(first)).toEqual([]);
    }
  });

  it("looks at a later part that carries versions as well: other release or other rules end the stream there, the parts before it were the page's, and a later part that carries none is given on", async () => {
    for (const later of [OTHER, { ...MADE, rules_version: "2026-12-08" }, { ...MADE, data_release: "data-2026-12-08" }]) {
      for (const part of [{ type: "step", index: 1, versions: later }, { type: "set", versions: later }, { type: "slots", versions: later }, { type: "notice", versions: later }]) {
        const { seen, error } = await streamed([STEP(0, MADE), part, STEP(2), DONE]);
        expect(error, JSON.stringify(part)).toMatchObject(updated);
        expect(seen, JSON.stringify(part)).toEqual(["step0"]);
      }
    }
    for (const later of [null, {}, { data_release: PAGE_RELEASE }]) {
      const { seen, error } = await streamed([STEP(0, MADE), { type: "step", index: 1, versions: later }, DONE]);
      expect(error, JSON.stringify(later)).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
      expect(seen, JSON.stringify(later)).toEqual(["step0"]);
    }
    expect(await streamed([STEP(0, MADE), STEP(1, MADE), STEP(2), DONE])).toEqual({ seen: ["step0", "step1", "step2", "done"], error: null });
  });

  it("gives on a stream that is a done and nothing else (a worker that died before it made anything), and an empty one", async () => {
    expect(await streamed([DONE])).toEqual({ seen: ["done"], error: null });
    expect(await streamed([{ type: "done", stopped: "error", steps: 0, elapsed_ms: 0, error: { code: "internal", message: "x" } }])).toEqual({ seen: ["done"], error: null });
    expect(await streamed([])).toEqual({ seen: [], error: null });
  });

  it("refuses a part that comes after a done as not the service's, and a done that came before any checked part is not given on then", async () => {
    for (const after of [STEP(0, MADE), STEP(1), { type: "set", versions: MADE }, { type: "slots", versions: OTHER }, { type: "notice" }, {}, DONE]) {
      const { seen, error } = await streamed([DONE, after]);
      expect(error, JSON.stringify(after)).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
      expect(seen, JSON.stringify(after)).toEqual([]);
    }
    for (const after of [STEP(1), STEP(1, MADE), STEP(2, OTHER), { type: "set" }, DONE]) {
      const { seen, error } = await streamed([STEP(0, MADE), DONE, after]);
      expect(error, JSON.stringify(after)).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
      expect(seen, JSON.stringify(after)).toEqual(["step0", "done"]); // (the step and the end were the service's and given on; the part after the end is the one that is refused)
    }
  });

  it("looks at the versions a done carries", async () => {
    const late = await streamed([STEP(0, MADE), { ...DONE, versions: OTHER }]);
    expect(late.error).toMatchObject(updated);
    expect(late.seen).toEqual(["step0"]); // (the step before it was the page's; the end of a stream of another release is not given on)
    const lone = await streamed([{ ...DONE, versions: OTHER }]);
    expect(lone.error).toMatchObject(updated);
    expect(lone.seen).toEqual([]); // (no part of a stream that was made under another release is given on)
    expect(await streamed([{ ...DONE, versions: MADE }])).toEqual({ seen: ["done"], error: null });
  });

  it("does not take for its own a stream whose first part says nothing of it", async () => {
    for (const first of [{ type: "step", index: 0 }, { type: "step", index: 0, versions: {} }, { type: "step", index: 0, versions: { data_release: PAGE_RELEASE } }]) {
      const seen = [];
      const error = await serviceOf([first, { type: "done" }]).stream("/upgrade", {}, { onLine: (part) => seen.push(part) }).catch((e) => e);
      expect(error).toMatchObject({ code: "unavailable", message: NOT_AVAILABLE });
      expect(seen).toEqual([]);
    }
  });
});

// ---- the notice -----------------------------------------------------------------------------------------------------------------------------

describe("the reload notice", () => {
  it("is the words of a service that has changed for release-changed and for unknown-level, whatever the status, and for those two only", () => {
    const notice = { code: "engine-load", message: UPDATED_TEXT, updated: true };
    expect(errorOf(409, { code: "release-changed", message: "x" })).toEqual(notice);
    expect(errorOf(409, null)).toEqual(notice);
    expect(errorOf(404, { code: "unknown-level", message: "The service has no data for this level." })).toEqual(notice);
    expect(errorOf(404, { code: "unknown-level" })).toEqual(notice);
    // no other refusal of the service has other words than it had
    const words = "The service's own words.";
    const same = (code, status, expected) => expect(errorOf(status, { code, message: words }), `${code} ${status}`).toEqual(expected);
    for (const code of ["bad-json", "bad-request", "bad-trio", "bad-level", "bad-race", "bad-role", "bad-setup", "bad-tier", "bad-evidence", "bad-buffs", "bad-reincarnations", "bad-backstab", "bad-deity", "bad-weights", "bad-budget", "bad-expect-release", "bad-mode", "bad-scenario", "bad-owned", "unknown-item", "bad-tier-mode", "bad-steps", "bad-k", "bad-limit", "bad-kit", "bad-want", "bad-made-for", "bad-chosen", "bad-motes", "bad-view", "no-bow", "too-large", "slow-body"]) {
      same(code, code === "too-large" ? 413 : code === "slow-body" ? 408 : code === "no-bow" ? 422 : 400, { code: "bad-request", message: words });
    }
    same("unknown-trio", 404, { code: "bad-request", message: words });
    same("no-piercer", 422, { code: "bad-request", message: words, serviceCode: "no-piercer" });
    same("forbidden", 403, { code: "unavailable", message: NOT_AVAILABLE });
    same("unavailable", 502, { code: "unavailable", message: NOT_AVAILABLE });
    same("busy", 503, { code: "busy", message: "The server is busy. Try again in a moment.", retryAfter: null });
    same("timeout", 504, { code: "watchdog", message: "The server did not finish in time, and the request was stopped." });
    same("internal", 500, { code: "internal", message: "The server could not work this out." });
    expect(errorOf(404, null)).toEqual({ code: "bad-request", message: "The server would not take the request." });
  });

  const asks = {
    evaluator: (options) => remoteKit(options).kit.valueOfKit(structuredClone(VALUE.args)).catch((e) => e),
    bestKit: async (options) => {
      const made = remoteClient(options);
      try {
        return await made.client.runScenario(structuredClone(BEST.request)).catch((e) => e);
      } finally {
        made.client.dispose();
      }
    },
    stream: async (options) => {
      const made = remoteClient(options);
      try {
        return await made.client.runScenario(structuredClone(PATH.request)).catch((e) => e);
      } finally {
        made.client.dispose();
      }
    },
  };
  const refusal = (status, error) => new Response(JSON.stringify({ error }), { status, headers: { "content-type": "application/json" } });

  it("is what the page shows for release-changed and for unknown-level, by the client's best kit, its stream and the evaluator", async () => {
    for (const [status, error] of [[409, { code: "release-changed", message: "The service now has another data release than the one expected." }], [404, { code: "unknown-level", message: "The service has no data for this level." }]]) {
      for (const [name, ask] of Object.entries(asks)) {
        const answer = await ask({ answers: () => refusal(status, error) });
        expect(answer, `${name} ${error.code}`).toMatchObject({ code: "engine-load", message: UPDATED_TEXT });
        if (name === "evaluator") expect(answer.dataUpdated, name).toBe(true);
      }
    }
  });

  it("marks the client updated for an unknown level as for a release that changed: the notice shows and nothing more is asked", async () => {
    const shown = vi.fn();
    const made = remoteClient({ answers: () => refusal(404, { code: "unknown-level", message: "x" }), consent: { ask: async () => true, updated: shown, close() {} } });
    await expect(made.client.runScenario(structuredClone(BEST.request))).rejects.toMatchObject({ code: "engine-load", message: UPDATED_TEXT });
    expect(made.client.stats().updated).toBe(true);
    expect(shown).toHaveBeenCalled();
    await expect(made.client.runScenario(structuredClone(BEST.request))).rejects.toMatchObject({ code: "engine-load" });
    expect(made.calls).toHaveLength(1);
  });

  it("is what the page shows for an answer made under another release or other rules, though the service said 200, and the kit is not given to the page", async () => {
    for (const versions of [{ ...answerOf(BEST).versions, data_release: "data-2026-12-08" }, { ...answerOf(BEST).versions, rules_version: "2026-12-08" }]) {
      const shown = vi.fn();
      const made = remoteClient({ answers: () => ({ ...answerOf(BEST), versions }), consent: { ask: async () => true, updated: shown, close() {} } });
      const result = await made.client.runScenario(structuredClone(BEST.request)).catch((e) => e);
      expect(result).toMatchObject({ code: "engine-load", message: UPDATED_TEXT });
      expect(result.kit).toBeUndefined();
      expect(made.client.stats().updated).toBe(true);
      expect(shown).toHaveBeenCalled();
      const evaluated = await remoteKit({ answers: () => ({ ...answerOf(VALUE), versions }) }).kit.valueOfKit(structuredClone(VALUE.args)).catch((e) => e);
      expect(evaluated).toMatchObject({ code: "engine-load", dataUpdated: true });
    }
  });

  it("is what the page shows for an Upgrade answer made under other rules, whatever part says it and whatever the mode, and no step and no result is given to the page", async () => {
    const OTHER_RULES = { ...answerOf(PATH)[0].versions, rules_version: "2026-12-08" };
    const withVersions = (parts, at, versions) => parts.map((part, index) => (index === at ? { ...part, versions } : part));
    const modes = [
      [PATH, "farm-path"],
      [SETS, "best-sets"],
      [ALL.find((c) => c.call === "runScenario" && c.request.mode === "every-slot"), "every-slot"],
      [caseNamed("equip-now/00"), "equip-now"],
    ];
    for (const [c, mode] of modes) {
      const parts = answerOf(c);
      const shown = vi.fn();
      const steps = [];
      const made = remoteClient({ answers: () => withVersions(parts, 0, OTHER_RULES), consent: { ask: async () => true, updated: shown, close() {} } });
      const result = await made.client.runScenario(structuredClone(c.request), { onStep: (step) => steps.push(step) }).catch((e) => e);
      made.client.dispose();
      expect(result, mode).toMatchObject({ code: "engine-load", message: UPDATED_TEXT });
      expect(result.kind, mode).toBeUndefined();
      expect(steps, mode).toEqual([]);
      expect(shown, mode).toHaveBeenCalled();
      // the same stream with a `set` (or a `slots`) in front of its first part, which says it and is a part of a kind the page used not to look at
      const kinds = parts.filter((part) => part.type === "set" || part.type === "slots");
      if (kinds.length > 0) {
        const bare = [{ ...kinds[0], versions: OTHER_RULES }, { type: "done", stopped: "limit", steps: 0, elapsed_ms: 1 }];
        const again = remoteClient({ answers: () => bare });
        expect(await again.client.runScenario(structuredClone(c.request)).catch((e) => e), `${mode} without a step 0`).toMatchObject({ code: "engine-load", message: UPDATED_TEXT });
        again.client.dispose();
      }
    }
    // a path whose later step was made under other rules: the steps before it were shown, it and the ones after it are not
    const late = remoteClient({ answers: () => withVersions(answerOf(PATH), 2, OTHER_RULES) });
    const got = [];
    expect(await late.client.runScenario(structuredClone(PATH.request), { onStep: (step) => got.push(step.index ?? got.length) }).catch((e) => e)).toMatchObject({ code: "engine-load", message: UPDATED_TEXT });
    late.client.dispose();
    expect(got).toHaveLength(2);
  });

  it("is what the page shows for a page of a remote build from before the rules version was stamped, by the client's best kit and its stream and by the evaluator, and nothing is sent; a page with no release is not available", async () => {
    for (const rules of [null, ""]) {
      for (const [name, ask] of Object.entries(asks)) {
        const shown = vi.fn();
        const options = { rules, answers: () => ({}), consent: { ask: async () => true, updated: shown, close() {}, granted: () => true, grant() {} } };
        const made = name === "evaluator" ? remoteKit(options) : remoteClient(options);
        const answer = await (name === "evaluator" ? made.kit.valueOfKit(structuredClone(VALUE.args)) : made.client.runScenario(structuredClone((name === "bestKit" ? BEST : PATH).request))).catch((e) => e);
        made.client?.dispose();
        expect(answer, `${name} ${String(rules)}`).toMatchObject({ code: "engine-load", message: UPDATED_TEXT });
        if (name === "evaluator") expect(answer.dataUpdated, name).toBe(true);
        else expect(shown, name).toHaveBeenCalled();
        expect(made.calls, name).toEqual([]);
      }
    }
    for (const [name, ask] of Object.entries(asks)) {
      const answer = await ask({ release: null, answers: () => ({}) });
      expect(answer, name).toMatchObject({ message: NOT_AVAILABLE });
      expect(answer.code, name).not.toBe("engine-load");
    }
  });

  it("gives the page the answer when the release and the rules are its own, for the best kit, the stream and the evaluator", async () => {
    const best = remoteClient({ answers: () => answerOf(BEST) });
    expect(await best.client.runScenario(structuredClone(BEST.request))).toMatchObject({ kind: "scenario", mode: "best-kit", status: "optimal" });
    best.client.dispose();
    const path = remoteClient({ answers: () => answerOf(PATH) });
    expect(await path.client.runScenario(structuredClone(PATH.request))).toMatchObject({ kind: "scenario", mode: "farm-path" });
    path.client.dispose();
    const sets = remoteClient({ answers: () => answerOf(SETS) });
    expect(await sets.client.runScenario(structuredClone(SETS.request))).toMatchObject({ kind: "scenario", mode: "best-sets" });
    sets.client.dispose();
    expect(await remoteKit({ answers: () => answerOf(VALUE) }).kit.valueOfKit(structuredClone(VALUE.args))).toMatchObject({ exact: true });
  });
});

// ---- what a browser keeps -------------------------------------------------------------------------------------------------------------------

describe("the caches", () => {
  const SITE = resolve(dirname(fileURLToPath(import.meta.url)), "../pipeline/trioforge/site");
  const everyFile = (dir, keep) =>
    readdirSync(dir).flatMap((name) => {
      const path = join(dir, name);
      return statSync(path).isDirectory() ? (name === "__pycache__" ? [] : everyFile(path, keep)) : keep(name) ? [path] : [];
    });

  it("the site registers no service worker: nothing in its scripts, its templates or its build asks the browser for one, and no header allows one", () => {
    const files = [...everyFile(join(SITE, "static"), (name) => name.endsWith(".js")), ...everyFile(join(SITE, "templates"), () => true), ...everyFile(join(SITE, "worker"), () => true), join(SITE, "build.py"), resolve(SITE, "../../../site/_headers")];
    expect(files.length).toBeGreaterThan(40);
    for (const file of files) expect(readFileSync(file, "utf8"), file).not.toMatch(/serviceWorker|Service-Worker-Allowed|navigator\.serviceWorker|ServiceWorkerRegistration/);
  });

  it("the file of headers writes one cache rule, for the hashed files of /assets/, and none for the pages", () => {
    const text = readFileSync(resolve(SITE, "../../../site/_headers"), "utf8");
    expect(text.match(/cache-control/gi)).toHaveLength(1);
    expect(text).toMatch(/\/assets\/\*\n\s+Cache-Control: public, max-age=31536000, immutable/);
  });
});
