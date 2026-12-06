// Writes fixtures/site/remote-requests.json: for each case of tests-js/remote-cases.mjs, the exact JSON the remote client sends to the service (the path and the body as text, in the order the client
// sends them). The file is the golden of tests-js/remote-requests.test.mjs, and the requests that pipeline/tests/remote_fixture.py asks the service to answer.
//
//   node tests-js/remote-requests.mjs                 write the file
//
// A change to what the client sends changes the file; read the difference before it is committed.

import { writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { cases } from "./remote-cases.mjs";
import { PAGE_RELEASE, PAGE_RULES, driveRemote } from "./remote-harness.mjs";

const OUT = resolve(dirname(fileURLToPath(import.meta.url)), "../fixtures/site/remote-requests.json");

/**
 * What a service that has nothing to say answers, so that a case that asks twice (the page finds the buffs of a kit and then holds them for the order of motes) goes on to its second call: the best
 * buffs are the reference's, and the order of motes is empty.
 */
const stubAnswers = (c) => (path, body) => {
  const versions = { data_release: PAGE_RELEASE, rules_version: PAGE_RULES }; // (every answer of the service says what it was made under, and the page looks)
  if (path === "/kit/value" && JSON.parse(body).want === "best_buffs") return { versions, F: "0/1", value: 0, exact: true, buffs: c.reference?.browser?.buffs ?? c.reference?.buffs ?? [] };
  if (path === "/kit/motes") return { versions, buffs: [], exact: null, start: "0/1", steps: [], ending: "top", left: 0, spent: 0, next_run: null };
  return undefined;
};

/** What the client sends for each case: the calls, as `{path, body}` with the body as the text that went on the wire. */
export async function sentFor(all = cases()) {
  const found = [];
  for (const c of all) {
    const { calls } = await driveRemote(c, { answers: stubAnswers(c) });
    found.push({ name: c.name, world: c.world, sends: calls.map((call) => ({ path: call.path, body: call.body })) });
  }
  return found;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const found = await sentFor();
  writeFileSync(OUT, `${JSON.stringify({ release: "data-2026-10-14", cases: found }, null, 1)}\n`);
  console.log(`wrote ${found.length} cases to ${OUT}`);
}
