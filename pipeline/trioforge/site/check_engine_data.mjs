// The browser engine's own readers, run on the data files that the site build is about to publish (site/build.py, check_engine_data). The build reads the item table
// and the bundles with its own reader (site/data.py) and holds them to the limits of the engine's; this script is the other half: it asks the engine itself.
//
//   * the item table: readItemTable (items.js), and then atTier at every tier from 0 to 10 for every record, under the rules of the first bundle that is read (the twin stops at +10);
//   * each bundle: readBundle (profile.js), the compilation of its tier and weapon rules (checkTierRules), and assembleProfile for every race, role, buff set and
//     evidence level that the bundle lists. The tier and weapon rules of all the bundles must be the same: the item table is worked out under one set.
//
// It reads one JSON document from the standard input, `{items: {name, text}, bundles: [{name, text}], top?}` (the names are those of the results: `items.json`,
// `pal-mnk-ber/engine-l50.json`; the texts are the files as they will be published; `top` is the highest tier of the world of the release, a whole number from 10 to 11, and 10 when the job has none),
// and writes one JSON document to the standard output,
// `{problems: [{file, record, message}], more, checked: {records, tiers, bundles, profiles}}`: a refusal names the file and, when it is about one, the record
// (an item key, or the race, role, buff set and evidence level of a profile). It exits with a status other than 0 only if it cannot do its work. It reads nothing else and
// writes nothing.
//
// The top of the world. The twin is frozen at +10 and is never taught more (a site for a world that goes higher is a remote build, which asks the server), but this check runs in every build, so it has to
// read what such a world publishes. For a `top` above 10 the bundles must say that top (`tier_rules.max_tier`), and the twin's readers are run on the same data with that one number read as 10: its own readers
// and `atTier` at every tier from 0 to 10, and no tier above, which Python and the service own. A job with no `top` is the world of +10, as it was, and the twin's own refusal of any other `max_tier` stands.

import { readFileSync } from "node:fs";
import { Rational } from "./static/engine/rational.js";
import { atTier, checkTierRules, readItemTable } from "./static/engine/items.js";
import { assembleProfile, readBundle } from "./static/engine/profile.js";
import { MAX_TIER, TIER_CEILING } from "./static/engine/tiers.js";

const MAX_PROBLEMS = 20;

const input = JSON.parse(readFileSync(0, "utf8"));
const top = input.top === undefined ? MAX_TIER : input.top;
if (!Number.isInteger(top) || top < MAX_TIER || top > TIER_CEILING) {
  process.stderr.write(`the job's top is not a whole number from ${MAX_TIER} to ${TIER_CEILING}\n`);
  process.exit(2);
}
const problems = [];
let more = 0;
const checked = { records: 0, tiers: MAX_TIER + 1, bundles: 0, profiles: 0 };

const note = (file, record, message) => {
  if (problems.length < MAX_PROBLEMS) problems.push({ file, record, message });
  else more += 1;
};
/** What an error says, on one line and not too long: a message of the engine names the part, never the file. */
const said = (error) => String(error?.message ?? error).replace(/\s+/g, " ").slice(0, 300);

/**
 * For a world whose top is above the twin's: the bundle must name that top (`tier_rules.max_tier`, an exact "p/q" text), and the twin reads it with that one number written as its own 10, which is what
 * it checks the rest of the rules and the items under. The document is changed in place, and only here: what the build publishes is the text it was given.
 */
function twinView(document, wanted) {
  const rules = document?.tier_rules;
  if (rules === null || typeof rules !== "object" || typeof rules.max_tier !== "string") throw new Error("bundle.tier_rules.max_tier is missing");
  let said;
  try {
    said = Rational.parse(rules.max_tier);
  } catch {
    throw new Error("bundle.tier_rules.max_tier is not a rational p/q");
  }
  if (!said.isInteger() || said.numerator !== BigInt(wanted)) throw new Error(`bundle.tier_rules.max_tier is not the highest tier of the world of the release (${wanted})`);
  rules.max_tier = `${MAX_TIER}/1`;
}

let rules = null; // the first bundle that was read: the item table is worked out under its tier and weapon rules
let rulesText = null;

for (const { name, text } of input.bundles) {
  let bundle;
  try {
    const document = JSON.parse(text);
    if (top > MAX_TIER) twinView(document, top);
    bundle = readBundle(document);
  } catch (error) {
    note(name, null, said(error));
    continue;
  }
  try {
    checkTierRules(bundle);
  } catch (error) {
    note(name, null, `the tier or weapon rules cannot be used: ${said(error)}`);
    continue;
  }
  const mine = JSON.stringify([bundle.tier_rules, bundle.weapon_rules]);
  if (rules === null) {
    rules = bundle;
    rulesText = mine;
  } else if (mine !== rulesText) {
    note(name, null, "has tier or weapon rules that differ from the first bundle's: the item table is worked out under one set");
    continue;
  }
  checked.bundles += 1;
  for (const race of bundle.races) {
    for (const role of Object.keys(bundle.roles)) {
      for (const buffs of Object.keys(bundle.buffs)) {
        for (const evidence of bundle.evidence_levels) {
          if (bundle.roles[role].setups_by_evidence[evidence].length === 0) continue; // (a role that has no setup at a level is not offered there: there is no profile of it)
          checked.profiles += 1;
          try {
            assembleProfile(bundle, { race: race.code, role, buffs, evidence });
          } catch (error) {
            note(name, `${race.code} ${role} ${buffs} ${evidence}`, said(error));
          }
        }
      }
    }
  }
}

let table = null;
try {
  const document = JSON.parse(input.items.text);
  try {
    table = readItemTable(document);
  } catch (error) {
    // the reader counts the records (record 12 is the twelfth); the build names the item
    const found = /record (\d+)/.exec(String(error?.message));
    const raw = found === null || !Array.isArray(document?.items) ? undefined : document.items[Number(found[1]) - 1];
    const key = raw !== null && typeof raw === "object" ? (raw.key ?? (typeof raw.id === "number" ? `w${raw.id}` : null)) : null;
    note(input.items.name, typeof key === "string" ? key : null, said(error));
  }
} catch (error) {
  note(input.items.name, null, said(error));
}
if (table !== null && rules === null) {
  note(input.items.name, null, "cannot be worked out at any tier: no bundle could be read, and the rules of the tiers are in the bundles");
}
if (table !== null && rules !== null) {
  for (const [key, record] of table.records) {
    checked.records += 1;
    for (let tier = 0; tier <= MAX_TIER; tier += 1) {
      try {
        atTier(record, tier, rules);
      } catch (error) {
        note(input.items.name, key, `at +${tier}: ${said(error)}`);
        break; // the first tier that fails is the one that is told
      }
    }
  }
}

process.stdout.write(`${JSON.stringify({ problems, more, checked })}\n`);
