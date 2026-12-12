// The check that the site build runs on the data it is about to publish (pipeline/trioforge/site/check_engine_data.mjs): the twin's own readers, on the item table and the bundles. The twin stops at +10
// and is never taught more, so for a world whose top is 11 the job says so (`top`, absent is 10) and the check reads the same data with the bundle's `max_tier` written as the twin's 10, and checks
// the items at 0 to 10 and no further: Python and the service own +11. Run as the build runs it: a Node process, the job on its standard input, the report on its standard output.

import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it, vi } from "vitest";

// each case starts Node as the build does, and some start it several times: a busy machine takes longer than the 15 s of a test that works in memory
vi.setConfig({ testTimeout: 90_000 });

const ROOT = new URL("../", import.meta.url);
const SCRIPT = fileURLToPath(new URL("pipeline/trioforge/site/check_engine_data.mjs", ROOT));
const read = (path) => readFileSync(new URL(path, ROOT), "utf8");
const ITEMS = read("fixtures/site/results/items.json");
const BUNDLE = JSON.parse(read("fixtures/site/results/pal-mnk-ber/engine-l50.json"));

/** The job the build hands over: the item table and one bundle (whose max_tier is `maxTier` as an exact text), and the world's top when there is one. */
function job({ maxTier = "10/1", top, items = ITEMS } = {}) {
  const bundle = { ...BUNDLE, tier_rules: { ...BUNDLE.tier_rules, max_tier: maxTier } };
  return { items: { name: "items.json", text: items }, bundles: [{ name: "pal-mnk-ber/engine-l50.json", text: JSON.stringify(bundle) }], ...(top === undefined ? {} : { top }) };
}

function run(value) {
  const done = spawnSync(process.execPath, [SCRIPT], { input: JSON.stringify(value), encoding: "utf8", timeout: 60_000 });
  return { status: done.status, stderr: done.stderr, report: done.stdout === "" ? null : JSON.parse(done.stdout) };
}

describe("a job with no top", () => {
  it("is the world of +10: the data the build has always published has no problem, and every record is worked out at 0 to 10", () => {
    const { status, report } = run(job());
    expect(status).toBe(0);
    expect(report.problems).toEqual([]);
    expect(report.more).toBe(0);
    expect(report.checked).toMatchObject({ tiers: 11, bundles: 1 });
    expect(report.checked.records).toBeGreaterThan(0);
    expect(report.checked.profiles).toBeGreaterThan(0);
  });

  it("is the same as a job whose top is 10", () => {
    expect(run(job({ top: 10 }))).toEqual(run(job()));
  });

  it("still has the twin refuse a bundle that says another highest tier: the twin's own message, which names the field", () => {
    const { status, report } = run(job({ maxTier: "11/1" }));
    expect(status).toBe(0);
    expect(report.problems[0]).toEqual({ file: "pal-mnk-ber/engine-l50.json", record: null, message: "the tier or weapon rules cannot be used: bundle.tier_rules.max_tier must be 10" });
  });
});

describe("a job whose top is 11", () => {
  it("has no problem when the bundle says 11, and reports the same work: the twin's 0 to 10 for every record, and every profile", () => {
    const plain = run(job());
    const top = run(job({ maxTier: "11/1", top: 11 }));
    expect(top.status).toBe(0);
    expect(top.report.problems).toEqual([]);
    expect(top.report.checked).toEqual(plain.report.checked);
    expect(top.report.checked.tiers).toBe(11);
  });

  it("names the bundle when it says another highest tier than the world's, and the item table cannot be worked out then", () => {
    for (const maxTier of ["10/1", "12/1", "9/1"]) {
      const { status, report } = run(job({ maxTier, top: 11 }));
      expect(status, maxTier).toBe(0);
      expect(report.problems[0], maxTier).toEqual({ file: "pal-mnk-ber/engine-l50.json", record: null, message: "bundle.tier_rules.max_tier is not the highest tier of the world of the release (11)" });
      expect(report.problems[1].file, maxTier).toBe("items.json");
    }
  });

  it("does not let +11 hide what the twin refuses at 0 to 10: a record the twin cannot read is named, as it is for a world of 10", () => {
    const document = JSON.parse(ITEMS);
    document.items[0] = { ...document.items[0], stats: { NOT_A_STAT: 1 } };
    const key = document.items[0].key ?? `w${document.items[0].id}`;
    const items = JSON.stringify(document);
    const ten = run(job({ items }));
    const eleven = run(job({ items, maxTier: "11/1", top: 11 }));
    expect(ten.report.problems).toHaveLength(1);
    expect(ten.report.problems[0].file).toBe("items.json");
    expect(eleven.report.problems).toEqual(ten.report.problems);
    expect(JSON.stringify(eleven.report.problems)).toContain(key);
  });
});

describe("a job whose top is not a top", () => {
  it("is refused, with the status of a check that cannot do its work, and nothing on the standard output", () => {
    for (const top of [9, 12, 0, -1, 10.5, "11", null, true, [11], {}]) {
      const { status, stderr, report } = run(job({ maxTier: "11/1", top }));
      expect(status, String(top)).toBe(2);
      expect(stderr, String(top)).toContain("the job's top is not a whole number from 10 to 11");
      expect(report, String(top)).toBeNull();
    }
  });
});
