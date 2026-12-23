// Holds the sums of the browser (static/ui/capabilities-core.js) to the ones Python made (trioforge/capabilities.py): the input is a file that pipeline/tests/test_trios_parity.py wrote, with
// the table the site writes and, for every trio, what Python says of it. The output is one line of JSON, {checked, mismatches}, which the test reads. Not a test of vitest's own: run by pytest.

import { readFileSync } from "node:fs";
import { classPasses, combine, readTable, slugCodes, swaps, trioPasses } from "../pipeline/trioforge/site/static/ui/capabilities-core.js";

const { document, expected, live } = JSON.parse(readFileSync(process.argv[2], "utf8"));
const model = readTable(document);
const liveSet = new Set(live);
const mismatches = [];
let checked = 0;

for (const [slug, want] of Object.entries(expected)) {
  const codes = slugCodes(slug);
  const rows = combine(model, codes).map((row) => [row.cap.key, row.state, row.classes, row.cells.map((cell) => cell.value), row.cells.map((cell) => cell.only), row.limited]);
  checked += 1;
  if (JSON.stringify(rows) !== JSON.stringify(want.rows)) mismatches.push(`${slug}: rows`);
  const passes = model.filters.filter((flt) => trioPasses(model, flt, codes)).map((flt) => flt.key);
  if (JSON.stringify(passes) !== JSON.stringify(want.passes)) mismatches.push(`${slug}: filters ${JSON.stringify(passes)} against ${JSON.stringify(want.passes)}`);
  for (const [name, set] of [["swaps", null], ["swaps in the pages", liveSet]]) {
    const found = swaps(model, codes, set);
    const written = Object.fromEntries(Object.entries(found).map(([out, list]) => [out, list.map((swap) => [swap.into, swap.slug, swap.gains, swap.losses, swap.maybe])]));
    const key = set === null ? "swaps" : "swaps_live";
    if (JSON.stringify(written) !== JSON.stringify(want[key])) mismatches.push(`${slug}: ${name}`);
  }
}
for (const [index, flt] of model.filters.entries()) {
  const classes = model.classes.map((cls) => cls.code).filter((code) => flt.conditions.every((condition) => classPasses(model, code, condition)));
  if (JSON.stringify(classes) !== JSON.stringify(document.filter_classes[index])) mismatches.push(`filter ${flt.key}: classes that meet every condition`);
}
console.log(JSON.stringify({ checked, mismatches: mismatches.slice(0, 20), count: mismatches.length }));
