// Two decisions of scripts/preview.mjs, as plain functions so that tests-js/preview.test.mjs can hold them without a build or a browser.

import { resolve } from "node:path";

/** The folder `python -m trioforge.site.build --out site/dist` writes (a release build): no preview or browser test ever builds into it. */
export const RELEASE_DIST = "site/dist";
/** Where `npm run preview` builds when $TRIOFORGE_PREVIEW_DIST does not say otherwise (the browser tests name their own folders in playwright.config.mjs). */
export const DEFAULT_DIST = "site/dist-preview";

/**
 * The folder a preview builds the site into, as an absolute path under `root`. A value that comes to site/dist in any spelling (./site/dist, site/dist/, site/../site/dist, an absolute
 * path) is refused: the build replaces its output folder, and site/dist holds a release build.
 */
export function distFolder(root, env) {
  const folder = resolve(root, env.TRIOFORGE_PREVIEW_DIST ? env.TRIOFORGE_PREVIEW_DIST : DEFAULT_DIST);
  if (folder === resolve(root, RELEASE_DIST)) throw new Error(`a preview never builds into ${RELEASE_DIST}, which holds a release build: name another folder in TRIOFORGE_PREVIEW_DIST`);
  return folder;
}

/** The two variables that give the site build its optional settings (page counts, the Search Console file): a preview never inherits them from the shell, so that the setting a release is built with cannot reach a browser test. */
export const BUILD_SETTING_VARIABLES = ["TRIOFORGE_ANALYTICS_TOKEN", "TRIOFORGE_GOOGLE_VERIFICATION"];
/** The variable that makes a preview a build with page counts (the third server of the browser tests), and the shape of a token. */
export const PREVIEW_ANALYTICS_VARIABLE = "TRIOFORGE_PREVIEW_ANALYTICS_TOKEN";
const TOKEN = /^[0-9a-f]{32}$/;

/**
 * What a preview gives the site build: the arguments to add to its command line (`--analytics-token <token>` when $TRIOFORGE_PREVIEW_ANALYTICS_TOKEN is set, and only then; a value that is not 32 lower-case hex
 * characters is refused, without repeating it) and the environment it runs in, which is the given one without the variables of the build's own settings (BUILD_SETTING_VARIABLES).
 */
export function buildSettings(env) {
  const token = env[PREVIEW_ANALYTICS_VARIABLE];
  if (token !== undefined && token !== "" && !TOKEN.test(token)) throw new Error(`${PREVIEW_ANALYTICS_VARIABLE} must be 32 lower-case hex characters`);
  const clean = { ...env };
  for (const name of BUILD_SETTING_VARIABLES) delete clean[name];
  return { args: token ? ["--analytics-token", token] : [], env: clean };
}

/**
 * Which results the second preview (the one with the section Effects to exalt, TRIOFORGE_PREVIEW_EXALT=1) is built from.
 *
 *   given                  the results as they are: they have effects.json (and the exalt.json of each trio), as the results of a release do
 *   fixture-with-effects   a copy of the synthetic fixture results with the two files made for them by trioforge.effects.fixtures (the fixture was made before the layer)
 *   refuse                 results that are not the fixture and have no effects files: the files made for the fixture name the fixture's items, which other results do not have
 */
export function exaltResults({ usingFixture, hasEffects }) {
  if (hasEffects) return { use: "given" };
  if (usingFixture) return { use: "fixture-with-effects" };
  return {
    use: "refuse",
    message:
      "the results have no effects.json, which the section Effects to exalt needs, and the files made for the synthetic fixture cannot stand in for them (they name the fixture's items). " +
      "Use results of a precompute run that wrote the effects layer (a release's), or the fixture.",
  };
}

/**
 * Which results a preview is built from: the folder given on the command line, else $TRIOFORGE_RESULTS, else the synthetic fixture (`given` undefined). The catalog preview (TRIOFORGE_PREVIEW_CATALOG=1, the
 * fourth server of the browser tests) is the exception: it is always the small fixture that pipeline/tests/preview_catalog.py makes, whatever $TRIOFORGE_RESULTS says (its tests hold the pages to the creatures
 * that generator gives), and a folder given to it is refused.
 */
export function resultsChoice({ args, env }) {
  if (env.TRIOFORGE_PREVIEW_CATALOG === "1") {
    if (args.length > 0) throw new Error("TRIOFORGE_PREVIEW_CATALOG=1 builds the fixture that pipeline/tests/preview_catalog.py makes: it takes no results folder");
    return { catalog: true, given: undefined };
  }
  return { catalog: false, given: args[0] ?? env.TRIOFORGE_RESULTS };
}

/**
 * Whether a preview is the one for the trio finder (TRIOFORGE_PREVIEW_TRIOS=1, the fifth server of the browser tests): the fixture results with copies of their trio under the addresses of other
 * trios (pipeline/tests/preview_trios.py), so that there is something to filter and a swap to follow. It is always that fixture, whatever $TRIOFORGE_RESULTS says, and a folder given on the command
 * line is refused. It is not one of the other previews: `others` names the ones the environment also asks for, and a preview that is two things is refused.
 */
export function triosPreview({ args, env }) {
  if (env.TRIOFORGE_PREVIEW_TRIOS !== "1") return false;
  if (args.length > 0) throw new Error("TRIOFORGE_PREVIEW_TRIOS=1 builds the fixture that pipeline/tests/preview_trios.py makes: it takes no results folder");
  if (env.TRIOFORGE_PREVIEW_CATALOG === "1" || env.TRIOFORGE_PREVIEW_EXALT === "1") throw new Error("TRIOFORGE_PREVIEW_TRIOS, TRIOFORGE_PREVIEW_CATALOG and TRIOFORGE_PREVIEW_EXALT are three previews: set one");
  return true;
}
