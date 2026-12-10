# Kit service: what the page asks, what Python answers, what is missing

Written against branch `rebuild` (equal to the live site), data release `data-2026-11-24`, rules `2026-11-19`, Python solver HiGHS 1.15.1 (the browser's copy is 1.15.3).
Every claim has `file:line` evidence. Times are measured on the maintainer's PC, one trio (`pal-mnk-ber`), a single run of each case with 1 to 3 repeats; repeats agree to within about
10 percent, but this is not a load test.

## 1. Summary

- The page asks the browser engine for four kinds of answer: a **best kit** for a view, the **Upgrade** answers (Equip now, farm path, best 2 and 3 sets, Every slot),
  the **value of a given kit** (shared link, buff choice, exchange rates, motes) and the **exalt placement**. Nothing else is sent to the worker (`engine/worker.js:454`;
  no page code calls the raw-model kind, `grep` of `trio.js` and `ui/` finds only `runScenario`).
- Python has a function for almost every one. What is missing is mostly plumbing that lives in test code today (weights, reincarnations, the four buff sets, backstab),
  plus one real gap: valuing an arbitrary kit with a search for the best buffs (about 340 lines of JavaScript, nothing in Python).
- Cost per request, warm: 1.0 to 1.6 s for a default best kit, 1.8 to 4.3 s with changed weights, 0.06 to 3.1 s for the Upgrade answers, 16 to 24 s for a farm path of 8 steps.
  One trio held in memory is about 125 MB resident (peak 377 MB while loading); each further trio adds about 37 MB.

## 2. Inventory: what the page sends, which Python code answers it

"Same inputs" means Python takes the page's inputs as they are, with no new code.

| # | Request (client call) | Inputs | What the page shows | Python function | Same inputs? | Agreement shown by |
|---|---|---|---|---|---|---|
| R1 | A published view (not a solve): `trio.js:1268` `loadShard` | file `<evidence>-<own\|group>.json`; row picked by race, role, tier, setup | kit, value, totals, race table, runner-ups | rows made by `precompute/grid.py:843` `solve_chunk` | yes (stored) | `tests-js/shard-parity.test.mjs` on real results (`CONTRIBUTING.md:77-85`) |
| R2 | Best kit: `ui/weights.js:498-512`, `:533` (300 ms pause, 60 s budget `:76-77`) | trio, level; scenario {race, role, buffs, evidence, setup, reincarnations 0-49, backstab any\|main}; tier 0-10; weights {multipliers, custom, regenT} | the 22-place kit, value, exact F, assumed haste, label, stats line for reincarnations | `grid.py:706` `Context.pool` -> `solver/prune.py:619` `prune` -> `grid.py:753` `_solve_one` (or `solver/haste.py:126` `solve_scenario`) | partly: defaults yes; weights, reincarnations, 4 buff sets, backstab need plumbing (G1-G4) | `fixtures/site/best-kit.json` (`pipeline/tests/engine_fixture.py:555`), `tests-js/best-kit-parity.test.mjs`, `best-kit-weights.test.mjs`, `fixtures/backstab`, `fixtures/reincarnation` |
| R3 | Equip now (step 0 of the farm path): `ui/upgrade-answer.js:921-936` | scenario as R2 (no backstab, no tier), owned `[[ident,count]]` (at most 1,000), weights | kit at the owned tiers, where each copy is | `upgrade.py:297` `equip_now` | yes, given a profile (G1, G2) | `fixtures/site/equip-now.json`, `weighted.json` |
| R4 | Farm path, 8 steps, streamed: same request, `ui/upgrade-answer.js:1142` | R3 plus tierMode {ready4 \| arrives D 0-4 \| fixed N 0-10}, steps 1-8 | next addition, gain, cost to reach the tier, then one line per step | `upgrade.py:438` `farm_path` | yes, but returns a list at the end, no budget, no stop (G6) | `fixtures/site/weighted.json`, `upgrade-view.json`, `tests-js/engine-path.test.mjs` |
| R5 | Best 2 and 3 sets: `upgrade-answer.js:754` | R4 with k = 2 or 3 | the additions and the gain over Equip now | `upgrade.py:483` `best_sets` | yes | `fixtures/site/weighted.json` |
| R6 | Every slot: `upgrade-answer.js:770` | R4 plus the 22-place kit of Equip now, its buff ids, limit 3 | for each place the three best swaps | `upgrade.py:521` `every_slot` | yes | `fixtures/site/weighted.json` |
| R7 | Value of a given kit (shared link `#k=`): `ui/shared-kit.js:238` -> `engine/kitvalue.js:293` | race, role, buffs, evidence, places `[{slot,key,tier}]`, setup marker | value, F, best buffs, setup read from the hands, haste, "left out" reasons (unknown item, class, race, hands, Lore) | none (nearest: `model/formulas.py:1122` `evaluate_truthful`, a given buff total) | no (G5) | `fixtures/site/kit-values.json` is made by re-solving with the kit as the owned set (`engine_fixture.py:442`), so it only covers kits already in their best arrangement |
| R8 | Best buffs of a kit (motes panel): `ui/motes.js:449` -> `kitvalue.js:404` | as R7, with the view's setup and weights | the buff ids held fixed | none | no (G5) | same |
| R9 | Exchange rates: `ui/weights.js:909` -> `kitvalue.js:416` | as R8 | what one more point of STA, STR, WIS, INT, AC, DEX, MANA, END, haste, a resist is worth | partly: `checks/exchange.py:42` `ExchangeRates` takes a published kit, has AGI, CHA, HP, ATK, no END | no (G5) | `tests-js/engine-rates.test.mjs` |
| R10 | Mote order: `ui/motes.js:455` -> `kitvalue.js:399`, `engine/motes.js:93` | R8 plus the number of motes | the order in which to spend void-touched motes | `motes.py:112` `mote_order` | yes | `fixtures/site/mote-orders.json`, `tests-js/motes.test.mjs` |
| R11 | Exalt placement for a kit: `ui/exalt.js`, `ui/exalt-plan.js` (274 lines) | trio, race, role, tier, kit; the files `effects.json`, `exalt.json` | which effect goes on which item, the no-room list | `effects/plan.py:109` `plan_kit` with `effects/layer.py:276` `layer` | yes; needs the effect context (`effects/files.py:92` `build`) in memory | `tests-js/exalt-plan.test.mjs`, `fixtures/effects` |
| R12 | Decode `#k=`, read a gear dump, match names: `input/kitcode.js`, `kitdecode.js`, `kitlocation.js` (561 lines), `input/dump.js`, `match.js` (965) | text typed or pasted | the owned list, the kit places | none | n/a: stays in the browser (G8) | `tests-js/kitcode*.test.mjs`, `dump*.test.mjs` |
| R13 | Raw model solve `{kind:"model"}`: `engine/worker.js:454` | a MILP document | nothing (no page code sends it) | `solver/_highs.py` | n/a: drop | `tests-js/engine-solve-parity.test.mjs` |

`closing.js`, named in the task, does not exist in this checkout (the word only appears in comments of `solve.js` and `upgrade-answer.js`).
Locks and excludes are not implemented anywhere: `engine/protocol.js:524` says they "will be" fields. The page has no deity control; `deity` and the weapon tier rate
(`options.weaponTierRate`, `scenario.js:97`) are accepted by the protocol and by Python (`make_profile(deity=)`, `at_tier(weapon_pct=)`) but no page code sends them.

### The page's inputs, one by one

| Input (control) | Values | Python today |
|---|---|---|
| race, role, tier, evidence | 16 races, up to 4 builds per trio (6 exist), 0-10, wiki\|strict | yes (`make_profile` `profile.py:641`; the page offers only the scope's tiers, `CONTRIBUTING.md:116`) |
| Weapon setup | `1h-shield`, `2h`, `dw`, `stick`, `ranged` | yes (`weapons.setups_for`); the page passes the shard's best setup, never "best" |
| Buffs | `own`, `group`, `group+enchanter`, `raid`, each with `+haste` (8 keys, `export/browser.py:216`) | `buffs.buffsets()` has all 8 (`buffs.py:135,423`, `spell_haste=`); `grid.Context` builds `own`, `group` only (`grid.py:163,695`) |
| Weight sliders | 5 groups x {0.5, 1, 2} | `roles.weights_override` (`roles.py:308`); put on a profile by `dataclasses.replace`, test code only (`engine_fixture.py:577`, `fixture_cases.py:493-504`) |
| Priorities | 8 stats x {0, 0.5, 1, 2, 4}, turned into custom weights in the page (`ui/priority-weights.js:57`) | custom weights: same as sliders |
| Regen window | 0-60 min | same function |
| Reincarnations | 0-49 | the model reads `profile.reincarnations` (`solver/model.py:1008-1019`), but `Profile.reincarnations` is fixed at 0 (`profile.py:465`); tests copy the profile into a namespace (`tests/reincarnation_fixture.py:69`) |
| Backstab weapon | none, `any`, `main` (trios with a Rogue) | `BuildOptions.backstab` (`solver/model.py:234`) and `prune` honour it; `Context.options` never sets it |
| Owned gear | up to 1,000 `[ident,count]` | yes, as `{ItemVec: count}`; but see G7 |
| Tier mode | ready4, arrives D, fixed N | yes (`model/tiers.py:77`, `upgrade.scored_candidates` `:604`); the candidate list is built in test code (`engine_fixture.py:748`) |

## 3. Gaps

JavaScript line counts are of the code that has no Python twin ("about" marks my estimate); the Python change is the smallest that closes it.

| Id | Only in JavaScript, or Python lacks an input | JS lines | Smallest Python change |
|---|---|---|---|
| G1 | Custom weights, sliders, regen window on a profile (`engine/view.js:46`, `engine/weights.js`) | 72 + 271 (Python `weights_override` is 105 lines and exists) | a public `with_weights(profile, multipliers, custom, regen_T)`; promote `engine_fixture._composed` (10 lines) |
| G2 | Reincarnations (`view.js:27`, plus the cap code in `evaluate.js`, `model.js`) | about 60 (Python solver and evaluator already do it) | a `reincarnations` field on `Profile` (left out of `to_dict` at 0, so hashes do not move) and a `make_profile` argument: about 10 lines |
| G3 | Buff sets `group+enchanter`, `raid` and the `+haste` twins | about 20 | `Context(config, buff_sets=...)` calling `buffsets(..., spell_haste=)` that exists: about 8 lines |
| G4 | Backstab requirement in a view | about 30 in `bestkit.js`, `scenario.js` | `dataclasses.replace(ctx.options, backstab=...)`; catch `NoPiercerError` (`solver/model.py:170`): about 6 lines |
| G5 | Value of an arbitrary kit with the best buffs, setup read from the hands, per-item "left out" reasons, exchange rates, best buffs for a motes kit (`kitvalue.js:104-440`) | about 340 | one function `value_kit(profile, kit, buffset, setup=None)`: branch-and-bound over the optional buffs on top of `evaluate_truthful`, hand rules from `weapons.allowed_in_hand`; rates by the one-point method of `checks/exchange.py`; about 150-200 lines and a new parity fixture **Closed:** `pipeline/trioforge/kitvalue.py` (`value_kit`, `best_buffs`, `rates_of`, `hands_of`, `reason_of`), held to the browser's own code (see 7.1). |
| G6 | A farm path that streams steps, ends on a time budget or a stop, and labels "best found, not proven" (`engine/path.js:530-718`; the browser plumbing around it is `client.js` 1,163 and `worker.js` 553 lines, which an HTTP layer replaces) | about 190 | make `farm_path` a generator and pass `time_limit` into `upgrade._solve` (`upgrade.py:284`) and `solve_scenario` (it has the argument): about 25 lines; the HTTP side is new |
| G7 | The item table covers every wearable item in the catalog, including `hidden` items (`owned_only`, `export/browser.py:945,953`); `select_items` (`grid.py:347`) keeps only strict and wiki items usable by the trio, so Python cannot build a vector for an owned item outside that set | `items.js` 537 | a catalog-wide `{key: record}` in the service and `at_tier` on demand: about 15 lines |
| G8 | Kit-link codec and gear-dump reader (no Python twin) | 561 + 965 | none: keep in the browser and send idents only (this keeps the gear text, and the `#k=` fragment, off the server) |
| G9 | Request checking: allowlists, limits, 1,000-entry owned set, 6-digit weights (`protocol.js`) | 1,604 | new request schema in the service; the limits are in `protocol.js:122-147` |
| G10 | The page's own checks of a release (`trio.js:1263`, `engine/manifest.js`) | about 340 | answers carry the version fields of section 4; see open question 8 |

Everything else in `engine/` (13,422 lines in all: model builder, evaluator, solver wrapper, pruning, rational arithmetic) duplicates `solver/`, `model/` and `upgrade.py`
and would be deleted. The browser engine takes no tie stage (`canonical: false`, `scenario.js:504-607`); Python's batch does (`grid.py:765-771`). A browser answer can therefore differ from a published row among exactly equal kits
(the owned sets of the parity fixtures are chosen so that they do not meet such a tie, `engine_fixture.py:16-17`).

## 4. Published data

**One row** of a shard (`precompute/shards.py:69`): `[race, role, tier, setup, kit, F, gain, totals, buffs, haste]`, for example
`["HUM","tank",0,"1h-shield",0,16219.03,7879.62,0,0,51]`; `kit`, `totals`, `buffs` index tables in the same file (22 places per kit, 14 totals, spell ids).
**Keys.** A file is `(trio, evidence, buff set own|group)`; a row is `(race, role, tier, setup)`; a chunk (the batch unit) is `(evidence, buffs, role, setup, tier)` with
all 16 races (`grid.py:234`). The scope is tiers +0, +4, +10 for every trio and all 11 tiers for `pal-mnk-ber` (`CONTRIBUTING.md:116`). A published row exists only for the
default weights, no reincarnations, no backstab requirement, deity none, buff sets `own` and `group` without the haste twin; the page uses it only then (`trio.js:865`).
`pal-mnk-ber` `wiki-own.json` holds 1,232 rows (16 races x 7 build-setup pairs x 11 tiers).

| File | pal-mnk-ber raw / gzip | Loaded |
|---|---|---|
| trio page HTML with the default answer baked in | about 60 KB | first paint, with `app.js` (41 KB), `site.css` (53 KB), `boot.js` (sizes of the last site build here, 30 Oct) |
| `wiki-own.json`, `wiki-group.json` | 150 KB / 36 KB each | when a view needs them (`trio.js:1268`); `strict-*` 35 KB / 3 KB |
| `runnerups/<role>.json` (`tank`, `melee`) | 165 KB / 18 KB, 162 KB / 16 KB | when runner-ups open |
| `robust.json` | 1.9 KB | when the seals open |
| `exalt.json` + shared `effects.json` | 7 KB + 56 KB | when the browser is idle after first paint (`trio.js:650`) |
| `defaults.json` | 4 KB | the build bakes it into the page |
| `engine-l50.json` (bundle), `items.json` (item table, all trios) | 35 KB / 7 KB, 1.93 MB / 185 KB | only when the optimizer, the Upgrade section or a shared kit is used |
| engine client, worker, WebAssembly, kit evaluator | 63 KB, 297 KB, 3.5 MB, 65 KB | after the visitor agrees to load the optimizer (`client.js:11-16`) |

**Newest release on this PC.** `data-2026-11-24`, in the release checkout's `build/data-2026-11-24/results/`: 560 trio folders, 46,174 files, 500.7 MB, of which 327.3 MB
(39,635 files) are chunk files (intermediate) and about 175 MB are published (shards 63.7 MB, runner-ups 76.5 MB, bundles 23.0 MB, exalt 6.2 MB, defaults 2.5 MB, robust
1.4 MB, `items.json` 1.9 MB). The release asset is a 30.8 MB `.tar.gz`; its pointer is `releases/data-2026-11-24.json`.

**Version identifiers and where each is checked.**

| Identifier | Made by | Checked by |
|---|---|---|
| `data_release` (`data-YYYY-MM-DD`, the catalog date) | `grid.py:517` `load_inputs` | every file of a run must agree (`site/data.py:718-724`); the page refuses a file of another release (`trio.js:1263`); the manifests (`engine/manifest.js`, `ManifestReleaseError`) |
| `rules_version` (`2026-11-19`) | `rules.py:100` | `site/data.py:718`, `oldresults.py:106` `stale`; the item table and bundle carry it (`site/data.py:1327`) |
| `inputs` (fingerprint of the catalog file and every item key and level) | `export/browser.py:986` | `site/data.py:1331-1334,1651`: a trio whose bundle and item table differ is refused |
| chunk `fingerprint` (catalog, rules, race table, client tables, spells, solver options, code hash) | `grid.py:562-575` | `shards.load_chunk`: a damaged or stale chunk is redone |
| `code_hash` | `grid.py:499`: hash of `model/`, `solver/`, `effects/` and five files | `precompute/release.py:303,351`; the release build refuses a tree that changed under it (`CONTRIBUTING.md:161`) |
| pointer: `asset_sha256`, `catalog_sha256`, `snapshot_id`, `solver`, `build_options` | `precompute/release.py:1971` | `release.py:1493` |

`grid._code_hash` does not cover `upgrade.py`, `motes.py` or any service module, so an answer of the service needs a second hash over them.

## 5. Measured cost (trio `pal-mnk-ber`, tank, `dw`, +4, wiki evidence, own buffs, race OGR)

Cold = a fresh process to the first answer: start-up (import 0.4 s, `load_inputs` 1.3 s, `Context` 0.3 s = 2.0 s) plus the first call. Warm = a repeat in the same process.
Best kit goes through the batch's own `grid._solve_one` after `ctx.pool` and `prune`; the batch's published value for OGR (20,196.63) was reproduced to the cent. The
weight cases put a composed profile into the context's profile cache so that the same function runs (a script device, not product code).

| Case | Cold (s) | Warm (s) | Without the tie stage, cold / warm (s) |
|---|---|---|---|
| (a) Best kit, one race, default | 3.6 | 1.6 (build 0.14, solve 1.25, pool and prune about 0.25) | 3.2 / 1.0 |
| Same, whole view of 16 races (`solve_chunk`, one race audited unpruned) | 28.0 | 25.9 (the release run recorded 33 s for this view, with other chunks running beside it) | |
| Same, one race with its audit (`solve_chunk` on `[OGR]`) | 5.4 | 3.2 | |
| (b) One weight changed: AC slider x2 | 6.6 | 4.3 | 3.9 / 1.8 |
| (b) One weight changed: custom ATK weight 3 | 3.7 | 1.75 | |
| Slowest kind of view: tank, `1h-shield`, +0 (three races canonical, two plain) | | 7.9 to 10.0 | 2.5 to 3.1 (warm) |
| (c) Equip now, 22 owned items / 222 owned items | 2.2 / 2.5 | 0.06 / 0.48 | |
| (c) Every slot (candidates 1,453), 22 / 222 owned | 4.5 / 4.7 | 2.45 / 2.75 | |
| (c) Best 2 sets, 22 / 222 owned | 3.3 / 4.6 | 1.1 / 2.7 | |
| (c) Best 3 sets, 22 / 222 owned | 3.8 / 5.2 | 1.6 / 3.1 | 3.7 / 1.55 (222 owned) |
| (c) Farm path, 8 steps, 22 / 222 owned | 19.8 / 25.9 | 17.1 / 23.8 | 17.8 / 15.9 (222 owned) |

The Upgrade cases use the +0 best kit of the view as the owned set; the 222-item set adds 200 seeded random items of the pool at +0 to +2. Building the candidates
(1,453 items at +4) takes 0.04 s. The batch's own record for this trio: 242 chunks, 3,872 scenarios, 5,253 seconds summed over the chunks, so 1.4 s a scenario on average. `docs/DECISIONS.md`
(2026-10-14 entry) records the whole grid at 2,825,460 scenarios, about 681 CPU hours, which is why only 3 of 11 tiers are published.

**Memory.** Peak resident 377 MB while loading (parsing the 13.7 MB catalog), then 120 to 125 MB for one trio, flat over repeated solves (a farm path reached 141 MB once).
The operating system also reports about 1.1 GB of committed (private) memory; the resident figure is the one to size on.
**Threads.** Four solves on four threads took 3.0 s against 6.0 s one after another: the interpreter lock is released only in part, so a pool of processes is needed.

## 6. What a long-running service holds, and the cost of loading it

| Held | Size or time (measured unless marked) |
|---|---|
| Python, numpy, HiGHS | import 0.4 s, 42 MB resident |
| Catalog, 11,445 items | file 13.7 MB; parsing 0.37 s; 66 MB while parsed (`load_inputs` reads it again for every trio) |
| Rules, race table, client tables (`derived/client`: base data, skill caps 1.7 MB, AC, spells) | about 0.3 s to load, and again inside every `Context` (0.29 s is mostly this); no cache in `model/tables.py:79` |
| Per trio: `Config` (1,400 to 1,760 items, spells, weapon-proc table), `Context` (buff sets, profile cache, item vectors per tier) | `load_inputs` 1.1 to 1.3 s (catalog read 0.37 s, client tables about 0.3 s, proc table about 0.25 s: profiler figures, rounded), `Context` 0.3 to 0.4 s; **about 37 MB per trio** (6 trios: 308 MB resident, peak 564 MB) |
| All 560 trios held eagerly | estimate 20 GB and 15 minutes; not workable as written. Items are shared by most trios, so a catalog-wide `ItemVec` per `(key, tier)` would cut this a great deal (not measured) |
| Effect context for the exalt placement (`effects/files.py:92`) | not measured; the proc-table part of it is about 0.25 s (profiler figure) |
| Published rows | 175 MB raw; keep on disk or object storage, read per file |
| Item table for owned items (G7) | 1.93 MB file; about 11,000 records |

Cold start for one trio is about 2.0 s; a first request for another trio is about 1.6 s (0.4 s if catalog and tables are shared). Each worker process needs its own copy (the batch
does the same: `grid.py:988` `init_worker` builds one `Context` per process).

## 7. Proposed HTTP API

JSON over HTTPS. Every answer carries `versions` {`data_release`, `rules_version`, `engine_hash` (the code hash of section 4 widened to `upgrade.py`, `motes.py`, `kitvalue.py` and the service),
`highs`}. The numbers in the examples below are illustrative. A request may carry `expect_release`; on a mismatch the service answers 409 `release-changed` and the page offers a reload, as it does today (`trio.js:1263`).

| Endpoint | Answers | Stored or solved |
|---|---|---|
| `GET /v1/meta` | versions, trio list, levels, races, builds | stored |
| `POST /v1/best-kit` | R1, R2 | **stored** when the view is a published row (default weights, buffs `own`/`group` without haste, no reincarnations, no backstab, tier in scope); else **solved**, then cached by the store key |
| `POST /v1/upgrade` (streams one JSON object per line: `step 0` = Equip now, `step 1..8`, `done`; `mode`: `farm-path`, `best-sets`, `every-slot`) | R3-R6 | solved; never stored across visitors (it holds a gear list) |
| `POST /v1/kit/value` (`want`: `value`, `best_buffs`, `rates`) | R7-R9 | computed (0.05 to 0.8 s; 3.6 to 4.9 s when the search for the buffs uses all its calls; see 7.1) |
| `POST /v1/kit/motes` | R10 | computed (0.4 to 2 s; up to 6.1 s for every mote after a search that uses all its calls; see 7.1) |
| `POST /v1/kit/exalt` | R11 | stored for the default kit (`exalt.json`), else computed |
| `DELETE /v1/jobs/{id}` | stop a running stream | n/a |

`POST /v1/best-kit`:

```json
{ "trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "setup": "dw", "tier": 4,
  "evidence": "wiki", "buffs": "group+haste", "reincarnations": 0, "backstab": null,
  "weights": { "multipliers": { "AC": 2 }, "custom": { "ATK": 3 }, "regenT": null },
  "budget_ms": 60000, "expect_release": "data-2026-11-24" }
```
```json
{ "versions": { "data_release": "data-2026-11-24", "rules_version": "2026-11-19", "engine_hash": "...", "highs": "1.15.1" },
  "key": "k1:3f9a...", "source": "solved", "status": "optimal", "proven": true, "label": null,
  "setup": "dw", "F": "<exact value as a reduced p/q>", "value": 20196.63,
  "kit": ["w34890@4", "w42651@4", null, "... 22 places"], "buffs": [1453], "haste_assumed": 55,
  "totals": { "ac": 490, "hp": 6670, "mana": 2165, "end": 5869, "haste": 55, "atk": 212, "fire": 23, "...": 0 },
  "stats": null, "elapsed_ms": 1650 }
```
`setup` may be `"best"`: the service solves each setup of the role and returns the best (2 to 4 solves). `totals` is new: the browser's answers have none for a solved view
(`trio.js:1899`), Python has it (`grid.py:653` `totals_vector`).

`POST /v1/upgrade`, first line of the stream:

```json
{ "mode": "farm-path", "trio": "pal-mnk-ber", "level": 50,
  "scenario": { "race": "OGR", "role": "tank", "buffs": "own", "evidence": "wiki", "setup": "dw", "reincarnations": 0 },
  "owned": [["w34890@0", 1], ["w42651@2", 2]], "tier_mode": { "mode": "ready4" }, "steps": 8,
  "weights": { "multipliers": { "AC": 2 } }, "budget_ms": 60000 }
```
```json
{ "type": "step", "index": 1, "ident": "w73125@4", "kind": "new", "source_tier": null, "cost": { "exp": 0, "copies_at_arrival": 1, "potentials": 0 },
  "F": "...", "value": 20321.4, "gain": 124.8, "kit": ["..."], "buffs": [1453], "haste_assumed": 55 }
{ "type": "done", "stopped": "limit", "steps": 8, "elapsed_ms": 23800 }
```

**Held items.** `rules/held.json` keeps items out of every kit until their numbers in the new expansion are known, and a visitor may own any item of the catalog, so an owned item that the list holds is left out of what
the visitor owns before any solve (Equip now, the farm path, the best sets and Every slot all start from the owned items). The keys that were left out are the field `held` of the first part of the stream
(`HELD_FIELD` of `service/schema.py`; `step 0` in every mode): `"held": ["w141"]`, each key once, in the order of the owned list, and there only when some were left out, so that every other answer is the answer it was, a page that
does not read it ignores it and a page that does takes its absence as none. The values are those of the same request without those items. An Every slot request whose `kit` wears a held item is refused (`bad-kit`: a kit wears
what is owned; the message says the item is held). A candidate is never a held item: the candidates are the items the catalog gives at the level strict or wiki, and the release check holds every held item hidden or disputed there; the service checks the same
when it starts, and does not start when an item of the list is open to candidates. The kit endpoints are held to the list as well: the value of a kit that came in a link leaves a held item out and tells it
(the reason `held`, see 7.1), and the best buffs, the rates and the motes, which take the kit as it is, refuse a kit that wears one (`bad-kit`, field `kit`, "An item of the kit is held until its numbers in the new expansion are known.").

The set is `release.held_items` (the function is `trioforge.data.heldset.held_items`, which the image holds and the release module's imports are not), worked out once when the service starts and given to its workers; a list that
cannot be read (a file that is missing, an item the catalog does not have) stops the start. `TRIOFORGE_SERVICE_HELD` is `list` (when it is not set or empty: the held list of the rules of the tables root) or `none` (nothing is held:
for a service over invented items, whose catalog the checkout's list does not fit; the image never sets it).

### 7.1 The kit endpoints

A kit is a visitor's gear: each request is a job of its own (no single flight, no store key), nothing of it is kept or logged, and the limits and the data refuse before a worker is asked. A kit is 22 places in the order of
`GET /v1/meta` `places` (HEAD, FACE, EAR, EAR, NECK, SHOULDERS, ARMS, BACK, WRIST, WRIST, HANDS, FINGER, FINGER, CHEST, LEGS, FEET, WAIST, RANGE, ANY, ANY, PRIMARY, SECONDARY), each `null` or an item `key@tier` (a tier 0 to 10); an item is
any wearable item of the catalog, including those outside the trio's pool.

`POST /v1/kit/value`: `want` is one of three. `value` is a kit as a shared link carries it: its setup is read from the hands, and what cannot be worn is left out and told (`unknown`, `held`, `slot`, `class`, `race`, `deity`, `hands`, `lore`, in
that order; `held` is an item that the held list keeps out of every kit), so it takes no `setup` and no `weights` and may carry `made_for: "ranged"`, the marker of the Bow setup. `best_buffs` and `rates` take the kit as the page shows it, with the view's `setup` and `weights`, and no left-out rules
(an item the catalog lacks is the refusal `unknown-item`, and a held item is the refusal `bad-kit`).

```json
{ "want": "value", "trio": "pal-mnk-ber", "level": 50, "race": "OGR", "role": "tank", "buffs": "group", "evidence": "wiki", "deity": null, "reincarnations": 0, "kit": ["w90001@4", null, "..."] }
{ "versions": {}, "want": "value", "F": "<p/q>", "value": 19328.58, "buffs": [20, 43, 145], "counted": 19, "left": [{ "index": 0, "place": "HEAD", "reason": "class" }],
  "setup": "dw", "haste_assumed": 25, "exact": true, "evaluations": 50, "named": false, "elapsed_ms": 40 }
```
`best_buffs` answers `{F, value, buffs, exact}`; `rates` answers `{F, value, exact, rates}` with `rates` = `{STA, STR, WIS, INT, AC, DEX, MANA, END, HASTE, schools: {FIRE, COLD, MAGIC, POISON, DISEASE}, resist}` (what one more
point is worth, in the units of the kit's value) or `null` for a kit with no worn item that is no weapon and no shield. The rates, `value` and the `gain_value` of a step are numbers (floats, as the browser's `toNumber` of an exact
change); `F` and the `F`, `gain` and `moved` of a step are the exact `p/q`. `exact` is about the search for the buffs and so about `F` alone: it is false when the search ran out of its 6,000 calls, and `F` is then at least that.
The search makes 1 to 644 calls under the group buffs and 135 to 6,000 under the raid buffs in the reference's cases; a Human shield build of the Cleric's trio under the raid buffs uses all 6,000 for any kit, a whole one, two items or none
(3.6 to 4.9 s, and 4.3 to 6.1 s for every mote after it), and the browser's answer for it is `exact: false` too.

`POST /v1/kit/motes` takes the same view and kit with `setup` and `weights`, `chosen` (the ids of the buffs held fixed, rising; `null`: the best buffs of the kit are searched out first, and `exact` says whether they are the best) and
`motes` (a whole number from 0; `null`: every mote that can be spent). It answers the greedy order as `{buffs, exact, start, steps: [{line, index, place, key, from, to, motes, spent, gain, F, moved}], ending, left, spent, next_run}`,
`ending` being `top`, `motes` or `no-gain`. Buffs held that cannot be on together (not buffs of the set, two that exclude each other, more than the set allows) are the refusal `bad-chosen`.

Python is held to the browser's own answers: `tests-js/kit-reference.mjs` calls `valueOfKit`, `bestBuffsOfKit`, `ratesOfKit` and `moteWalkOf` for the 196 cases of `fixtures/site/kit-reference.json` (seven trios of an invented catalog), and
`pipeline/tests/test_kitvalue_parity.py` and `pipeline/tests/service/test_service_kit.py` compare every number, as an exact fraction where it is one and as the same float where it is not. Its 196 cases include the searches that run out of their calls by themselves.

**Store key** (what identifies a kit, so that a stored answer is reusable by any visitor): `engine` = (`data_release`, `rules_version`, `engine_hash`, `highs`, `canonical` true) and
`trio, level, race, role, setup, tier, evidence, buff set, spell-haste flag, reincarnations, backstab, deity, weapon tier rate, weights_key`. `weights_key` is the canonical
text of `engine/bestkit.js:104` `weightsKey`: sliders at x1, empty tables and a null window dropped, names sorted, numbers to 6 significant digits. The answer depends on
nothing else, so it can be shared. Slider and priority settings make the key space unbounded (243 slider settings alone, 390,625 priority settings), so only the settings
a visitor actually asks for will fill the store.

## 8. Open questions

1. **Privacy.** The page tells the visitor that "nothing about your gear leaves this page" (`engine/client.js:271`), and a kit link lives in the address fragment, which a browser never sends, and is never counted (`first.js:1-9`, `CONTRIBUTING.md:117`). A service receives owned lists, kits and weights. Decide
   the new statement, the log policy (no gear in logs, no stored owned sets), and whether R12 stays in the browser (proposed).
2. **Tie stage.** Canonical (as the published rows) costs 1.5 to 3.5 times the plain solve (1.6 against 1.0 s, 4.3 against 1.8 s, 9 against 2.8 s on the slowest views, farm path 23.8 against 15.9 s).
   Canonical gives the same kit as the shard among equal kits; plain is what visitors get today.
3. **Tiers outside the scope.** 559 trios publish 3 of 11 tiers. Solving +1 to +3 and +5 to +9 on request costs about 1.6 s a race (up to 10 s); offer them, or keep the three.
4. **Farm path latency.** 17 to 24 s for 8 steps: stream steps, cap the steps, or run it as a job.
5. **Capacity and hosting.** A request is 1 to 24 s of one core and 125 to 400 MB per worker; the site is static today. Needs a host for container-sized processes, a process pool,
   a queue, per-visitor limits and a cache that stops a changed weight from costing a solve every time. No traffic figure exists to size it.
6. **`setup: "best"`** multiplies the cost by the number of setups of the role (2 to 4).
7. **Owned items outside the trio's pool** (hidden, not-for-bis, other classes): G7 needs the whole wearable catalog in memory, shared by all trios.
8. **Version skew.** The page is hashed static assets cached for a year (`site/_headers`); the service is released separately. Define how an old page meets a new service
   (the 409 above), and whether the service keeps the previous release for a while.
9. **Locks and excludes** are announced (`protocol.js:524`) but built nowhere; decide before the request shape freezes.
10. **Memory per trio** (37 MB) is a design fact to fix before the service exists: share item vectors and tables across trios, or load trios on demand with a size limit.

## 9. Decisions

**Order of work.** The service first replaces the browser engine behind the page's existing client interface. The page code, the generator and the published files stay
as they are: a published view (R1) is still a static file and never touches the service, so it costs nothing and works when the service is down. Only R2 to R11 go to the service.
A new web app is a later step and no part of this one.

| Question | Decision |
|---|---|
| 1 Privacy | Gear text and kit links stay in the browser (R12). The service receives item idents with counts, the view and the weights. It stores nothing of a request except a best-kit answer under the store key (never an owned list), and its logs hold no request bodies. The page's sentence about gear changes to say exactly this when the service goes live. |
| 2 Tie stage | Solved requests are plain, as visitors get today; their store key carries `canonical: false`. Published rows stay canonical. |
| 3 Tiers outside the scope | Not in this step. |
| 4 Farm path | Streamed step by step as today; every stream has a time budget and can be stopped. |
| 5 Capacity | A pool of worker processes; a bounded queue (full: 503 with `retry_after`); per-visitor limits at the edge. |
| 6 `setup: "best"` | Not offered; the page sends the setup, as today. |
| 7 Owned items outside the pool | A catalog-wide item index in each worker. |
| 8 Version skew | Every answer carries `versions`; a request with another `expect_release` gets 409 and the page offers a reload. |
| 9 Locks and excludes | Not in the request shape. |
| 10 Memory | Catalog and client tables are loaded once per worker process and shared by its trios; trios are loaded on demand and the least recently used one is dropped above a limit. |

**Solved best kits** are kept in memory per process in this step (answers are deterministic for a store key); a store shared by all visitors comes with the deployment.
**Where the code lives.** `pipeline/trioforge/service/`: pure functions (`engine.py`) under a thin HTTP layer (`app.py`), request and answer types with their limits in `schema.py`.
FastAPI and uvicorn; their pins are in `requirements-service.txt`.
**Solver options** are not changed by the service work; that is a separate change with its own test.

## 10. The container

`Dockerfile` makes the service an image for Cloud Run (`docker build -t trioforge-service .`). The image holds what the service imports and reads and nothing else: the 70 modules of `pipeline/trioforge/` that
`trioforge.service.__main__` and `trioforge.service.app` reach through their imports (`scripts/image_files.py` reads them from the source, function-level imports included, and adds the files the engine hash covers, so
that the hash worked out in the image is the hash of the checkout), `rules/`, `derived/client/`, `derived/catalog.json`, `derived/quests.json` (the held list is read with it), and the 22 packages of `requirements-service.lock` (made with `scripts/lock_hashes.py` from the
versions the tests run on: the service's and the engine's pins and what they need on Linux, none of the test packages), installed from wheels with `--require-hashes`. The base is `python:3.12-slim` by digest,
the user is 10001, pip is taken out, and the entry point is `python -m trioforge.service`: no shell, `0.0.0.0:$PORT` (8080 when unset), a clean end on SIGTERM (a connection still open has 4 seconds, then the pool
is closed and every worker ended: 1.2 seconds in the measurements below with a kit being solved, and 5.5 seconds, exit status 0, with a farm path of eight steps under way, whose connection is cut at the end of the grace).

**Measured on the maintainer's PC** (Docker Desktop, the real catalog of `data-2026-11-24`, `scripts/container-measure.py`; one run of each, the figures agree to a tenth between runs):

| | `--cpus 2 --memory 2g` (the settings of the image) | `--cpus 1 --memory 1g`, the same settings | `--cpus 1 --memory 1g`, one worker |
|---|---|---|---|
| image | 244 MB (base 119, packages 101, application 18, bytecode 2) | the same | the same |
| start to the first good `/v1/meta` | 2.5 to 2.7 s | 4.3 s | 3.1 s |
| first best kit (a worker loads the trio) | 1.4 s | 1.8 s | 1.6 s |
| the smoke check (11 checks, with `--results`) | 6.8 s | 7.5 s | 6.9 s |
| resident memory after it | 488 MiB (service 139, workers 169 and 167, resource tracker 13) | 490 MiB | 327 MiB |
| control group in use after it, and its peak | 419 MiB | 420 MiB | 281 MiB |
| 10 best kits at once, each for another race | 10 answered, 0 refused, slowest 4.6 s | 10 answered, 0 refused, slowest 8.8 s | 9 answered, 1 refused (503), slowest 8.0 s |
| 14 best kits at once | 10 answered, 4 refused (503), slowest 4.5 s | | |

The pool takes `workers + queue` jobs (10 with the settings of the image), so ten at once all wait their turn and the eleventh is a 503 with `Retry-After`. A solve takes 0.9 s of a CPU, so ten of them
take 4.6 s on two and 8.8 s on one.

**The settings** (`ENV` of the Dockerfile; each is what `ServiceSettings.from_env` reads): `TRIOFORGE_SERVICE_WORKERS=2`, one for each vCPU (a solve is one core, and the interpreter lock is released only in
part: section 5); `TRIOFORGE_SERVICE_QUEUE=8`, so that a burst of ten is answered and a farm path that holds a worker for 20 seconds makes the ones behind it wait at the most 80 seconds, which the request
time-out of the deployment covers; `TRIOFORGE_SERVICE_TRIOS=12`, the trios a worker keeps. The memory is what chose the last: the section 6 estimate of 37 MB for a trio was made before the catalog and the tables were
shared by the trios of a process, and measured now a trio costs about 5 MiB.

| trios a worker keeps (25 different trios asked, two workers) | 4 | 8 | 16 | 25 |
|---|---|---|---|---|
| resident memory of a worker | 170 MiB | 191 and 203 MiB | 235 and 255 MiB | 257 and 258 MiB |
| all the processes | 494 MiB | 550 MiB | 646 MiB | 670 MiB |
| control group peak | 428 MiB | 508 MiB | 577 MiB | 624 MiB |

So 12 trios in each of two workers are under 700 MiB, and the 2 GiB of the deployment leaves room for a solve and for the 377 MB that the first parse of the catalog peaks at. A container of 1 GiB would do with
the same settings (peak 432 MiB after the burst); one vCPU wants one worker.

## 11. The site's own origin

The site is static files on Cloudflare Pages, deployed by direct upload of the built folder, and the page asks the service at `/v1` of its own origin, so that it needs no CORS and the content security policy names no other
origin. Something on the site has to pass `/v1` on to the service. The choice is a Pages **worker** (`_worker.js` in the folder, "advanced mode") over **Functions** (a `functions/` folder): the build writes one plain
file from `pipeline/trioforge/site/worker/proxy.js`, which the tests import and run as it is, and nothing has to be compiled at deploy (a `functions/` folder is compiled by wrangler at deploy, and a worker file is
what a direct upload and a drag-and-drop both take). `_worker.js` makes the worker take every request of the site, so a `_routes.json` (`{"version": 1, "include": ["/v1/*"], "exclude": []}`) says that only `/v1/*`
invokes it: any other path is a static file, served with no invocation and with the headers of `_headers`.

What Cloudflare's documentation says that this rests on (read on 1 December 2026): a `_worker.js` in the output folder is advanced mode and the `functions/` folder is ignored; the worker has to give the paths it does
not handle to the static files (`env.ASSETS.fetch`), which this one does for any path outside `/v1` that reaches it; `_routes.json` takes `include` and `exclude` (`exclude` wins), at most 100 rules of at most 100
characters, and a path not included invokes nothing; **`_headers` applies to static files only, and not to responses a Pages Function makes**, so the headers of an answer of the worker are its own (the three below);
Workers have no limit on the time of an HTTP response while the client is there, 10 ms of CPU for a request on the free plan and up to six connections to wait on at once, and a Pages Function counts against the Workers
quota of requests. A body passed through untouched costs next to no CPU.

The proxy is `createProxy` of `proxy.js`: the five routes with their methods are a table, matched exactly; the address asked is the configured origin and the path of the table; the body of a POST is read to the
service's own limit (16 KiB, 128 KiB for the Upgrade) in at most 10 s and goes on as it was; the service gets `Content-Type: application/json` and no other header; the answer is streamed through untouched, with its status
and its headers (the canonical content type the worker has checked, the cache rule, `Retry-After`, and on every answer of the worker `X-Content-Type-Options: nosniff` and a policy of `default-src 'none'`), and cancelled with the
visitor; a service that cannot be reached (502), has not finished its answer, body included, in 90 s (504 before the headers, the answer ends where it is after them) or answers what is not its own (502) is the JSON answer
`unavailable` that the page reads as a calculation that is not there; a platform at capacity (429, or 503 that is not the service's JSON) is the service's `busy`. The 90 seconds are between the 85 the service has (section 12) and
the 120 s of the Cloud Run time-out.

Not decided here: rate limits at Cloudflare (they need the domain's zone), and whether the edge compresses or holds back a stream of lines in production, which no local run can tell (the smoke check against the
deployed site fails a stream that comes all at once).

## 12. What the checks of the container, the proxy and the page's client changed

* **What is deployed is what was built.** The tag of the image is the data release and the first 12 digits of the image's own id, so it names the code, the lock, `rules/`, `derived/` and the base; the push is skipped only for a tag whose digest this machine
  pushed for this image, any other digest under the tag stops the deploy, and `gcloud run deploy` takes the image by `@sha256` digest. The engine hash covers every module of the package the image holds (`service/modules.py` works the list out, `scripts/image_files.py`
  loads it by path, so the hash and the image cannot differ), every file of `rules/` and `derived/client/` and the solver options; the catalog is the data release. `docker build` is for `linux/amd64`, and every deploy passes workers, queue and trios.
* **The time a request can take.** A job waits for a worker for at most 20 s (`MAX_WAIT_S`, then the answer is `busy` with `retry_after`) and works for at most 60 s and the 5 s past it: 20 + 60 + 5 = 85, the service has answered by 85 s. The page waits for a best kit or an Upgrade for all of that and 5 s to carry the answer, 20 + 60 + 5 + 5 = 90 s (`jobLimitMs` of `static/remote/service.js`, which a test reads and holds to the service's numbers), so a full pool reads as busy, try again, and never as a time-out. A kit (its value, its best buffs, its rates, the order of motes) is short and waits for a worker for at most 5 s
  (`KIT_MAX_WAIT_S`, then `busy`), works for at most 20 s (`KIT_BUDGET_S`) and has the 5 s past it: 30 s, and the page's limit for a call of a kit is those and 5 s to carry the answer, 35 s
  (`KIT_LIMIT_MS`), so a full pool reads as busy and not as a time-out. The site's worker gives up on the whole
  of an answer at 90 s (the 85 and 5 s to carry it), the platform at 120 s, and a test holds each to the one before. A worker that died while it was idle is replaced before the job is sent to it, and the time its start takes is not the job's.
* **A key between the worker and the service** (`TRIOFORGE_SERVICE_PROXY_KEY` and `SERVICE_KEY`, `X-TrioForge-Proxy`): the service's address is public, so with a key set it refuses (403, before it reads any of the body) whatever does not carry it (the spaces and tabs around the value of the header are no part of it, as HTTP has it). The value is read
  from a secret by name by the deploy script and from the environment by the service, and is never written down, and the local run of the door gives it to wrangler in a `.dev.vars` file of a temporary folder, never on a command line.
* **A stopping service writes no traceback.** The server cancels the requests that are still open when the grace of their connection is over; the outermost layer of the application ends such a request (a stream with a last `done` line that says `error`, a
  response that has not begun with `busy`) and nothing is raised for the server to log. A client that went away while its body was read is no fault either.
* **The page's client.** The context call has the call's signal; a cancelled job says nothing; a 429 is the busy state and any other status that is not the service's JSON is "not available now", as is the service's own 403 `forbidden` (the key between the worker and the service is missing or wrong: a fault of the site); an answer has a size limit; the consent gate fails closed in a remote
  build; an indexable remote build takes no plain `http://` address; the motes box asks once the visitor has stopped typing and ends the request of a number that is gone.
