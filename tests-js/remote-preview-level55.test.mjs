// The level-55 results of the browser tests are made by the maker of pipeline/tests/level55_fixture.py, which scripts/remote-preview.mjs runs (makeLevel55). The script makes no folder of its own before the maker has
// accepted the folder it is given (the maker refuses one inside a tree it reads, and makes none then), and a folder of results that is kept for the next start is kept only if the maker wrote its completion mark, which it
// does last: a folder with no mark (a run that stopped, or one of an older maker) is made again, never reused, and so is a folder whose mark says it is not the one asked for (another level, the other variant of the
// catalog, other rules than the root's, a data release that is not the one of its own expect.json, a maker whose files are not the root's as they are now, rules whose bytes are not the root's) or that lacks a file of the set.
// The maker itself is the stand-in of this test: nothing is run.

import { createHash } from "node:crypto";
import { appendFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("node:child_process", async (importOriginal) => ({ ...(await importOriginal()), spawnSync: vi.fn() }));

import { spawnSync } from "node:child_process";
import { LEVEL55_MAKER_FILES, LEVEL55_MARK, level55Made, makeLevel55 } from "../scripts/remote-preview.mjs";

let scratch = "";
beforeEach(() => {
  scratch = mkdtempSync(join(tmpdir(), "level55-made-"));
  spawnSync.mockReset();
});
afterEach(() => {
  rmSync(scratch, { recursive: true, force: true });
});

describe("makeLevel55", () => {
  it("makes no folder before the maker has accepted it, and none when the maker refuses it", () => {
    const folder = join(scratch, "world", "made");
    spawnSync.mockReturnValue({ status: 1, stderr: "refused: the folder is inside a tree that is read" });
    expect(() => makeLevel55({ root: scratch, folder })).toThrow(/could not make the level-55 results/);
    expect(existsSync(folder)).toBe(false);
    expect(existsSync(join(scratch, "world"))).toBe(false);
  });

  it("leaves the making of the folder to the maker: the script gives it the folder and makes none itself", () => {
    const folder = join(scratch, "world", "made");
    spawnSync.mockReturnValue({ status: 0, stdout: `${join(folder, "results")}\n` });
    const made = makeLevel55({ root: scratch, folder });
    expect(spawnSync.mock.calls[0][1].slice(1)).toEqual([folder]);
    expect(existsSync(folder)).toBe(false); // (the stand-in maker made nothing, and the script did not)
    expect(made).toEqual({ results: join(folder, "results"), catalog: join(folder, "catalog.json"), expect: join(folder, "expect.json"), sources: join(folder, "sources-manifest.json") });
  });
});

describe("a folder of level-55 results is kept only if it has the mark of the maker and the mark says it is the one asked for", () => {
  const RULES = "2031-05-18";
  const RELEASE = "data-2031-05-17";
  const sha256 = (text) => createHash("sha256").update(text).digest("hex");
  /** The files of the maker that the mark records the SHA-256 of, and what the root of these tests holds in each. */
  const MAKER_FILES = ["level55_fixture.py", "engine_fixture.py", "shard_fixture.py", "precompute_items.py"];
  const FILES = Object.fromEntries(MAKER_FILES.map((name) => [name, `# ${name}, as the root has it\n`]));
  const FILES_HASHED = () => Object.fromEntries(Object.entries(FILES).map(([name, text]) => [name, sha256(text)]));
  /**
   * The checkout the folder is asked for (`rules/rules.json` with its version, and the four files of the maker in `pipeline/tests/`) and a folder that is made whole for it: every file of the set (`results/items.json` among
   * them), and the mark the maker writes, as it writes it: the SHA-256 of each file of the maker and of the bytes of the rules file.
   */
  function world({ mark = {}, expectJson = { data_release: RELEASE }, skip = [], rules = RULES } = {}) {
    // (`rules` is the version the rules file says, or null for a rules file that has no version: an undefined takes the default, as any destructuring default does)
    const root = join(scratch, "root");
    mkdirSync(join(root, "rules"), { recursive: true });
    const rulesText = JSON.stringify(rules === null ? { rules: [] } : { version: rules, rules: [] });
    writeFileSync(join(root, "rules", "rules.json"), rulesText);
    mkdirSync(join(root, "pipeline", "tests"), { recursive: true });
    for (const [name, text] of Object.entries(FILES)) writeFileSync(join(root, "pipeline", "tests", name), text);
    const folder = join(scratch, "world");
    mkdirSync(join(folder, "results"), { recursive: true });
    if (skip.includes("results")) rmSync(join(folder, "results"), { recursive: true });
    else if (!skip.includes("items.json")) writeFileSync(join(folder, "results", "items.json"), "{}");
    if (!skip.includes("catalog.json")) writeFileSync(join(folder, "catalog.json"), "{}");
    if (!skip.includes("expect.json")) writeFileSync(join(folder, "expect.json"), typeof expectJson === "string" ? expectJson : JSON.stringify(expectJson));
    if (!skip.includes("sources-manifest.json")) writeFileSync(join(folder, "sources-manifest.json"), "{}");
    const made = { level: 55, variant: false, rules_version: RULES, data_release: RELEASE, maker_sha256: FILES_HASHED(), rules_sha256: sha256(rulesText) };
    if (mark !== null) writeFileSync(join(folder, LEVEL55_MARK), typeof mark === "string" ? mark : JSON.stringify({ ...made, ...mark }, null, 1) + "\n");
    return { root, folder };
  }

  it("is made whole when it has the mark and the mark is the one asked for: level 55, the variant asked, the rules of the root and the release of its own expect.json", () => {
    const { root, folder } = world();
    expect(level55Made(folder, { root, variant: false })).toBe(true);
    expect(level55Made(folder, { root })).toBe(true); // (no variant asked is the base catalog)
    const asked = world({ mark: { variant: true } });
    expect(level55Made(asked.folder, { root: asked.root, variant: true })).toBe(true);
  });

  it("is not made whole when it has every other file and not the mark, or no folder at all", () => {
    const { root, folder } = world({ mark: null });
    expect(level55Made(folder, { root, variant: false }), "everything but the mark").toBe(false);
    expect(level55Made(join(scratch, "nothing"), { root, variant: false }), "no folder").toBe(false);
  });

  /** Every case below writes one world that differs from the control (`world()` with no option) by the one fault its name says: `undefined` is a field the written file does not have (`JSON.stringify` leaves it out), `null` for `rules` is a rules file with no version. */
  const REFUSED = [
    ["a mark that holds nothing", { mark: "{}" }],
    ["a mark that is not a document", { mark: "not json" }],
    ["a mark that is a list", { mark: "[]" }],
    ["a mark that is null", { mark: "null" }],
    ["an empty mark", { mark: "" }],
    ["another level", { mark: { level: 50 } }],
    ["the level as a text", { mark: { level: "55" } }],
    ["no level", { mark: { level: undefined } }],
    ["the other variant of the catalog", { mark: { variant: true } }],
    ["a variant that is a text", { mark: { variant: "false" } }],
    ["no variant", { mark: { variant: undefined } }],
    ["other rules than the root's", { mark: { rules_version: "2031-05-19" } }],
    ["no rules version", { mark: { rules_version: undefined } }],
    ["a data release that is not the one of its own expect.json", { mark: { data_release: "data-2031-05-18" } }],
    ["no data release in the mark", { mark: { data_release: undefined } }],
    ["no data release in its expect.json", { expectJson: {} }],
    ["an expect.json that is not a document", { expectJson: "{" }],
    ["no results folder", { skip: ["results"] }],
    ["no catalog", { skip: ["catalog.json"] }],
    ["no expect.json", { skip: ["expect.json"] }],
    ["no sources manifest", { skip: ["sources-manifest.json"] }],
    ["no items table in the results", { skip: ["items.json"] }],
    ["a rules version that is empty on both sides", { rules: "", mark: { rules_version: "" } }],
    ["a data release that is empty on both sides", { expectJson: { data_release: "" }, mark: { data_release: "" } }],
    ["a rules file with no version", { rules: null }],
    ["a rules file with no version and a mark with no rules version", { rules: null, mark: { rules_version: undefined } }],
    ["no data release in its expect.json and none in the mark", { expectJson: {}, mark: { data_release: undefined } }],
    ["a mark with no hashes of the maker", { mark: { maker_sha256: undefined } }],
    ["hashes of the maker that are a list", { mark: { maker_sha256: [] } }],
    ["hashes of the maker that are null", { mark: { maker_sha256: null } }],
    ["hashes of the maker that are a text", { mark: { maker_sha256: "level55_fixture.py" } }],
    ["hashes of the maker that are empty", { mark: { maker_sha256: {} } }],
    ["a hash of the maker that is a number", { mark: { maker_sha256: { ...FILES_HASHED(), "engine_fixture.py": 1 } } }],
    ["a hash of the maker that is not the file's", { mark: { maker_sha256: { ...FILES_HASHED(), "shard_fixture.py": "0".repeat(64) } } }],
    ["a hash of the maker written in capital letters", { mark: { maker_sha256: { ...FILES_HASHED(), "shard_fixture.py": FILES_HASHED()["shard_fixture.py"].toUpperCase() } } }],
    ["a mark with no rules hash", { mark: { rules_sha256: undefined } }],
    ["a rules hash that is not the file's", { mark: { rules_sha256: "0".repeat(64) } }],
    ["a rules hash that is a list", { mark: { rules_sha256: [] } }],
  ];

  it.each(REFUSED)("is made again for %s", (_what, options) => {
    const { root, folder } = world(options);
    expect(level55Made(folder, { root, variant: false })).toBe(false);
  });

  /** Everything a case writes, as one text: the files of the folder and of the rules (a file that is not there is null, a folder is "<folder>"), written into a fresh world. */
  function written(options) {
    rmSync(join(scratch, "root"), { recursive: true, force: true });
    rmSync(join(scratch, "world"), { recursive: true, force: true });
    const { root, folder } = world(options);
    const read = (path) => (existsSync(path) ? (statSync(path).isFile() ? readFileSync(path, "utf8") : "<folder>") : null);
    return { rules: read(join(root, "rules", "rules.json")), text: JSON.stringify(["results", "results/items.json", "catalog.json", "expect.json", "sources-manifest.json", LEVEL55_MARK].map((name) => read(join(folder, name))).concat(read(join(root, "rules", "rules.json")))) };
  }

  it("has no case that writes what the control writes, and no two cases that write the same: each differs from the others by the fault it names", () => {
    const control = written({}).text;
    const seen = new Map();
    for (const [what, options] of REFUSED) {
      const { text } = written(options);
      expect(text === control, `${what}: writes what the control writes`).toBe(false);
      expect(seen.get(text), `${what}: writes what the case before writes`).toBeUndefined();
      seen.set(text, what);
    }
    expect(seen.size).toBe(REFUSED.length);
  });

  it("writes no field for a case that names a field as missing: a field of undefined is left out of the file, and the rules file of a case about its version has no version", () => {
    for (const [what, options] of REFUSED) {
      const { rules, text } = written(options);
      if (typeof options.mark === "object" && options.mark !== null) {
        const mark = JSON.parse(JSON.parse(text)[5]);
        for (const [key, value] of Object.entries(options.mark)) if (value === undefined) expect(Object.hasOwn(mark, key), `${what}: ${key}`).toBe(false);
      }
      if (/rules file with no version/.test(what)) expect(Object.hasOwn(JSON.parse(rules), "version"), what).toBe(false);
    }
  });

  it("is made again when the root's rules are not the ones the folder was made with, and when the variant asked is not the one the folder was made for", () => {
    const { root, folder } = world();
    writeFileSync(join(root, "rules", "rules.json"), JSON.stringify({ version: "2031-06-01", rules: [] }));
    expect(level55Made(folder, { root, variant: false }), "the rules of the root changed after the folder was made").toBe(false);
    const other = world();
    expect(level55Made(other.folder, { root: other.root, variant: true }), "the base folder, the variant asked").toBe(false);
  });

  it("is made again when the root has no rules, or its rules have no version, and when results is a file and not a folder", () => {
    const { root, folder } = world();
    writeFileSync(join(root, "rules", "rules.json"), "{}");
    expect(level55Made(folder, { root, variant: false })).toBe(false);
    rmSync(join(root, "rules"), { recursive: true, force: true });
    expect(level55Made(folder, { root, variant: false })).toBe(false);
    const made = world();
    rmSync(join(made.folder, "results"), { recursive: true, force: true });
    writeFileSync(join(made.folder, "results"), "{}");
    expect(level55Made(made.folder, { root: made.root, variant: false })).toBe(false);
  });

  it.each(MAKER_FILES)("is made again when %s of the root is not the file the folder was made with: one edit of it in the copy of the root", (name) => {
    const { root, folder } = world();
    expect(level55Made(folder, { root, variant: false }), "the control: the root as the folder was made with it").toBe(true);
    appendFileSync(join(root, "pipeline", "tests", name), "# an edit\n");
    expect(level55Made(folder, { root, variant: false })).toBe(false);
    writeFileSync(join(root, "pipeline", "tests", name), FILES[name]);
    expect(level55Made(folder, { root, variant: false }), "the file as it was is the file the folder was made with").toBe(true);
  });

  it.each(MAKER_FILES)("is made again when %s is not in the root at all", (name) => {
    const { root, folder } = world();
    rmSync(join(root, "pipeline", "tests", name));
    expect(level55Made(folder, { root, variant: false })).toBe(false);
  });

  it("is made again when the rules file of the root changes in its bytes and keeps its version", () => {
    const { root, folder } = world();
    const path = join(root, "rules", "rules.json");
    const text = readFileSync(path, "utf8");
    writeFileSync(path, JSON.stringify({ version: RULES, rules: [], changed: true }));
    expect(level55Made(folder, { root, variant: false }), "the same version, other bytes").toBe(false);
    writeFileSync(path, `${text}\n`);
    expect(level55Made(folder, { root, variant: false }), "a line break more").toBe(false);
    writeFileSync(path, text);
    expect(level55Made(folder, { root, variant: false }), "the bytes as they were").toBe(true);
  });

  it("is made again when the mark records one file of the maker more or less than the four it records", () => {
    const { root, folder } = world();
    const mark = JSON.parse(readFileSync(join(folder, LEVEL55_MARK), "utf8"));
    for (const hashes of [{ ...mark.maker_sha256, "invented_catalog.py": mark.maker_sha256["engine_fixture.py"] }, Object.fromEntries(Object.entries(mark.maker_sha256).slice(1))]) {
      writeFileSync(join(folder, LEVEL55_MARK), JSON.stringify({ ...mark, maker_sha256: hashes }));
      expect(level55Made(folder, { root, variant: false }), Object.keys(hashes).join(",")).toBe(false);
    }
  });

  it("is made again when the results folder has no items table, and when the table is a folder", () => {
    const { root, folder } = world();
    rmSync(join(folder, "results", "items.json"));
    mkdirSync(join(folder, "results", "items.json"));
    expect(level55Made(folder, { root, variant: false })).toBe(false);
  });

  it.each(["catalog.json", "sources-manifest.json", "expect.json"])("is made again when %s is a folder and not a file", (name) => {
    const { root, folder } = world();
    expect(level55Made(folder, { root, variant: false }), "the control: a file").toBe(true);
    rmSync(join(folder, name));
    mkdirSync(join(folder, name));
    expect(level55Made(folder, { root, variant: false })).toBe(false);
  });

  it("is the mark the maker writes: the name is the one of COMPLETE in pipeline/tests/level55_fixture.py", () => {
    const maker = readFileSync(resolve("pipeline/tests/level55_fixture.py"), "utf8");
    expect(maker).toContain(`COMPLETE = "${LEVEL55_MARK}"`);
  });

  it("records the files the maker records: the list of names is the one of MAKER_FILES in pipeline/tests/level55_fixture.py", () => {
    const maker = readFileSync(resolve("pipeline/tests/level55_fixture.py"), "utf8");
    expect(LEVEL55_MAKER_FILES).toEqual(MAKER_FILES);
    expect(maker).toContain(`MAKER_FILES = (${MAKER_FILES.map((name) => JSON.stringify(name)).join(", ")})`);
  });
});
