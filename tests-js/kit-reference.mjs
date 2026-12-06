// The reference answers of the kit math: what the browser's own code answers (static/engine/kitvalue.js: `valueOfKit`, `bestBuffsOfKit`, `ratesOfKit` and `moteWalkOf`) for a list of cases.
// Python's value of a kit (trioforge/model/kitvalue.py) and the service built on it are held to these answers, exactly (pipeline/tests/test_kit_reference.py).
//
// It reads the inputs (the data of the worlds and the cases), written by pipeline/tests/kit_reference_fixture.py, and writes the answers:
//
//   node tests-js/kit-reference.mjs INPUTS.json ANSWERS.json
//
//   INPUTS   {worlds: {name: {items: path, bundles: {trio: path}}}, cases: [case]}   the paths are of the item table and the bundles that the exporter wrote
//   case     {world, trio, ask, view: {race, role, buffs, evidence, deity, reincarnations}, kit: [22 x "key@tier" or null], setup, weights, madeFor, chosen, motes, searchLimit}
//            `ask` is "value", "best_buffs", "rates" or "motes"; the rest is what the page gives the function that `ask` names (a case leaves out what its function does not take)
//   ANSWERS  {answers: [answer]}, one for each case, in its order: the function's own answer as plain data (an exact value is its reduced "p/q" text)
//
// To make the fixture again (the cases are drawn from a fixed seed, so the same bytes come out): PYTHONPATH=pipeline python pipeline/tests/kit_reference_fixture.py

import { readFileSync, writeFileSync } from "node:fs";
import { readItemTable } from "../pipeline/trioforge/site/static/engine/items.js";
import { bestBuffsOfKit, moteWalkOf, ratesOfKit, valueOfKit } from "../pipeline/trioforge/site/static/engine/kitvalue.js";
import { collect } from "../pipeline/trioforge/site/static/engine/motes.js";

const [inputsPath, answersPath] = process.argv.slice(2);
const inputs = JSON.parse(readFileSync(inputsPath, "utf8"));
const read = (path) => JSON.parse(readFileSync(path, "utf8"));
const worlds = Object.fromEntries(Object.entries(inputs.worlds).map(([name, world]) => [name, { records: readItemTable(read(world.items)).records, bundles: world.bundles }]));
const bundles = new Map();
const bundleOf = (world, trio) => {
  const path = worlds[world].bundles[trio];
  if (!bundles.has(path)) bundles.set(path, read(path));
  return bundles.get(path);
};

/** The places of a kit of idents, as the page gives them: `{slotIndex, key, tier}` for each place that is not empty. */
const placesOf = (kit) =>
  kit.flatMap((ident, slotIndex) => (ident === null ? [] : [{ slotIndex, key: ident.slice(0, ident.lastIndexOf("@")), tier: Number(ident.slice(ident.lastIndexOf("@") + 1)) }]));
/** What a case leaves out is not given, so that the function's own defaults are what is held. */
const given = (values) => Object.fromEntries(Object.entries(values).filter(([, value]) => value !== null));

function answerOf(row) {
  const view = { bundle: bundleOf(row.world, row.trio), records: worlds[row.world].records, ...given(row.view), places: placesOf(row.kit) };
  const extra = given({ searchLimit: row.searchLimit });
  if (row.ask === "value") return valueOfKit({ ...view, ...extra, ...given({ madeFor: row.madeFor }) });
  const shown = { ...view, ...given({ weights: row.weights }), setup: row.setup };
  if (row.ask === "best_buffs") return bestBuffsOfKit({ ...shown, ...extra });
  if (row.ask === "rates") return ratesOfKit({ ...shown, ...extra });
  // the order of motes, as the page asks for it: the buffs held fixed are given, or the best ones of the kit are searched out first
  const found = row.chosen === null ? bestBuffsOfKit({ ...shown, ...extra }) : null;
  const chosen = found === null ? row.chosen : found.buffs;
  const order = collect(moteWalkOf({ ...shown, chosen, motes: row.motes }));
  const steps = order.steps.map((step) => ({
    index: step.index,
    place: step.place,
    key: step.key,
    from: step.from,
    to: step.to,
    motes: step.motes,
    spent: step.spent,
    gain: step.gain.toString(),
    F: step.F.toString(),
    moved: step.moved.map(([name, amount]) => [name, amount.toString()]),
  }));
  return { buffs: chosen, exact: found === null ? null : found.exact, start: order.start.toString(), steps, ending: order.ending, left: order.left, spent: order.spent, nextRun: order.nextRun };
}

writeFileSync(answersPath, JSON.stringify({ answers: inputs.cases.map(answerOf) }));
