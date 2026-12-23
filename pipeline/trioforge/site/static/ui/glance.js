// The glance block of the trio page: the verdict on the weapons, the buttons that choose another setup, "Compare the setups" and the strip of the caps. The page is made with all of it for the view it opens on (the
// words are the generator's, view.py, and a test holds them to this file's), and with the buttons that work without this code (a press of one asks the page script, which loads this chunk when the view changes). This
// chunk is loaded only when the block has to say something else than it was made with: when the view changes (a choice of race, build, tier, weapons or buffs, or an address that asks for another view than the
// page's own) or when the comparison is opened. A page that is opened and read loads none of it.
//
//   initGlance(app, env) -> { paint(view), caps(), toggleCompare() }
//   app   the page's own object (trio.js): the elements it reads (`q`, `radios`, `doc`, `root`), what it knows of the view (`displayed`, `shown`, `setupLabel`, `setupPhrase`, `roleLabel`, `raceName`, `slotLabel`, `noMelee`), and what it
//         does (`chooseSetup`, `loadShard`, `track`, `dataUpdated`, `reload`, `announce`)
//   env   { fmtInt, displayInt, fmtSigned, tierLabel, loadCompare }   the words of the page's numbers (this file may not import what the page script imports: the build would load a shared chunk with the page), and the way to
//         the code of the comparison, which is another chunk that comes only when it is opened
//
// What `paint(view)` draws: the verdict and the line about the weapons shown (weapons.js `weaponsVerdict`, from the shard the view came from, with the setup the page opens on for it as best), one button for each other
// setup of the build (the page's own, drawn again in place, so that a button that has the focus keeps it), and the comparison again when it is open. `caps()` draws the strip of the caps from the totals table and the
// rows of the kit (weapons.js `readTotals`, `readKit` and `capsStrip`), which it reads and works nothing out of: it is called after the table is drawn, so the two say the same numbers.

import { aheadTenths, capsStrip, groupsLine, readKit, readTotals, tenthsText, weaponOptions, weaponsVerdict } from "../weapons.js";

const NOT_LOADED_COMPARE = "Couldn't load the comparison. Reload the page to try again.";
const LOADING_COMPARE = "Loading the comparison…";
const COMPARE_WORDS = "Compare the setups";

export function initGlance(app, env) {
  const doc = app.doc;
  const glance = app.q("#glance");
  const actions = app.q("#glance-actions");
  const panel = app.q("#compare");
  const box = app.q("#caps");
  let compare = null; // what the code of the comparison made of the panel, once it was loaded: {draw, fail}
  let open = false; // is the panel opened? It is drawn again for every view while it is
  let token = 0; // the count of the draws of the comparison (one that is no longer the last is not made)

  const make = (tag, text, className) => {
    const node = doc.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  const field = (name) => app.root.querySelector('[data-f="' + name + '"]');

  /** Say which items an element names, for the spoiler filter (the page's own `markItem`: the keys with a space between, none for none). */
  const markItem = (node, keys, name = "data-item") => {
    if (!node) return;
    const list = keys.filter((key) => typeof key === "string" && key !== "");
    if (list.length === 0 && name !== "data-item") node.removeAttribute(name);
    else node.setAttribute(name, list.join(" "));
  };

  /** The view the page shows, as one word: what the comparison is for (a late answer for another view is not drawn). */
  const viewKey = () => {
    const d = app.displayed;
    return [d.race, d.role, d.tier, d.ev, d.buffs, d.setup].join("|");
  };

  // ---- the comparison ----------------------------------------------------------------------------------------------------------------

  /** The button that opens the comparison: the page is made with it for a build that has other setups, and it is made here for a build the visitor chose that has. */
  function compareToggle() {
    let toggle = app.q("#compare-toggle");
    if (toggle || !actions) return toggle;
    toggle = make("button", undefined, "btn-quiet compare-toggle");
    toggle.append("Compare ", make("span", "the setups", "wide")); // (a phone shows the first word: the row of buttons has no room for more, and the name for a screen reader is the whole)
    toggle.setAttribute("aria-label", COMPARE_WORDS);
    toggle.setAttribute("type", "button");
    toggle.id = "compare-toggle";
    toggle.setAttribute("aria-expanded", "false");
    toggle.setAttribute("aria-controls", "compare");
    actions.append(toggle);
    return toggle;
  }

  function failed(error) {
    if (error?.dataUpdated === true) {
      app.dataUpdated(); // (the site was published again: the one line of every page that meets that)
      return;
    }
    const button = make("button", "Reload", "btn");
    button.setAttribute("type", "button");
    button.addEventListener("click", () => app.reload());
    panel.replaceChildren(make("p", NOT_LOADED_COMPARE, "note"), button);
    app.announce?.(NOT_LOADED_COMPARE);
  }

  /**
   * Draw the comparison for the view that was shown when it was asked for (`mine`: its key and the words of the view), from the shard that came for it. A draw that is no longer the last, or is for a view that is not the one
   * shown any more (an older request that comes late), is not made: the numbers of one view never stand under the words of another.
   */
  async function drawCompare(shard, asked = { key: viewKey(), shown: app.displayed }) {
    if (!panel || !open) return;
    const mine = ++token;
    try {
      if (compare === null) {
        const module = await env.loadCompare();
        compare ??= module.initCompare(panel, {
          doc,
          words: { fmtInt: env.fmtInt, displayInt: env.displayInt, fmtSigned: env.fmtSigned, aheadTenths, tenthsText },
          slotLabel: (index) => app.slotLabel(index),
          onShow: (setup) => app.chooseSetup(setup),
          reload: () => app.reload(),
        });
      }
    } catch (error) {
      if (mine === token) failed(error);
      return;
    }
    if (mine !== token || !open || viewKey() !== asked.key) return;
    const shown = asked.shown;
    const scenarios = shard.setupsFor(shown.role).flatMap((setup) => {
      const found = shard.scenario(shown.race, shown.role, shown.tier, setup);
      return found ? [{ setup, label: app.setupLabel(setup), phrase: app.setupPhrase(setup) ?? setup, value: found.value, haste: found.totals.haste, kit: found.kit }] : [];
    });
    compare.draw({ caption: `Weapon setups for ${app.raceName(shown.race)} · ${app.roleLabel(shown.role)} · ${env.tierLabel(shown.tier)}, best first`, shown: shown.setup, best: shown.best, scenarios });
  }

  /** "Compare the setups" was pressed: open the panel (its code and the shard of the view come now), or close it. */
  function toggleCompare() {
    const toggle = compareToggle();
    if (!panel || !toggle) return;
    open = !open;
    toggle.setAttribute("aria-expanded", String(open));
    panel.hidden = !open;
    if (!open) {
      token += 1; // (an answer that is on its way is for a panel that is closed)
      return;
    }
    if (compare === null || panel.childElementCount === 0) {
      panel.replaceChildren(make("p", LOADING_COMPARE, "note"));
      app.announce?.(LOADING_COMPARE);
    }
    const d = app.displayed;
    const asked = { key: viewKey(), shown: d };
    const shard = app.shown !== null ? Promise.resolve(app.shown.shard) : app.loadShard(d.ev, d.buffs.replace(/\+haste$/, "") === "own" ? "own" : "group");
    app.track(shard.then((found) => drawCompare(found, asked), failed));
  }

  // ---- the verdict and the buttons ----------------------------------------------------------------------------------------------------

  function paint(view) {
    if (!glance) return;
    const scenario = view === null ? null : view.scenario;
    const shown = scenario === null ? app.displayed.setup : scenario.setup;
    const offered = view === null ? app.displayed.offered : view.offered;
    if (view !== null) {
      const options = weaponOptions(view.offered, (setup) => view.shard.scenario(scenario.race, scenario.role, scenario.tier, setup));
      const said = weaponsVerdict({ options, shown, defaultSetup: view.best, noMelee: app.noMelee(scenario.role), exact: view.exact === true });
      const sentence = field("verdict");
      const weapons = field("verdict-weapons");
      if (sentence) sentence.textContent = said.text;
      if (weapons) weapons.textContent = said.names;
      markItem(weapons, said.keys);
      const line = app.q("#verdict");
      if (line) line.hidden = said.text === "";
      const copy = app.q(".verdict-mirror"); // (the sentence where the weapons are chosen: the same words, from the same call)
      if (copy) {
        copy.textContent = said.text;
        copy.hidden = said.text === "";
      }
    }
    app.q(".verdict-mirror")?.removeAttribute("data-stale");
    app.q(".verdict-mirror")?.removeAttribute("data-failed");
    const others = offered.filter((setup) => setup !== shown);
    if (actions) {
      actions.hidden = others.length === 0;
      const toggle = others.length === 0 ? app.q("#compare-toggle") : compareToggle();
      const buttons = [...actions.querySelectorAll(".setup-switch")];
      others.forEach((setup, at) => {
        let button = buttons[at];
        if (!button) {
          button = make("button", undefined, "btn-quiet setup-switch");
          button.setAttribute("type", "button");
          actions.insertBefore(button, toggle);
        }
        button.setAttribute("data-setup", setup);
        const label = `Show ${app.setupPhrase(setup) ?? setup}`;
        if (button.textContent !== label) button.textContent = label;
      });
      for (const extra of buttons.slice(others.length)) extra.remove();
      if (toggle) toggle.hidden = others.length === 0;
      if (others.length === 0 && open) {
        // a build with one setup has nothing to compare: the comparison closes with the buttons that opened it
        open = false;
        token += 1;
        toggle?.setAttribute("aria-expanded", "false");
        if (panel) panel.hidden = true;
      }
    }
    glance.removeAttribute("data-stale");
    glance.removeAttribute("data-failed");
    if (view !== null && open) app.track(drawCompare(view.shard, { key: viewKey(), shown: app.displayed }));
  }

  // ---- the strip of the caps ---------------------------------------------------------------------------------------------------------

  function caps() {
    if (!box) return;
    const { chips, groups, key } = capsStrip(readTotals(app.root), { scoresHaste: !app.noMelee(app.displayed.role), kit: readKit(app.root), setup: app.displayed.setup });
    box.hidden = chips.length === 0;
    if (chips.length === 0) return;
    let folded = app.q("#caps-toggle");
    let list = box.querySelector(".caps-list");
    let legend = box.querySelector(".caps-key");
    if (!folded || !list || !legend) {
      folded = make("button", undefined, "btn-quiet caps-toggle");
      folded.setAttribute("type", "button");
      folded.id = "caps-toggle";
      folded.setAttribute("aria-expanded", "false");
      folded.setAttribute("aria-controls", "caps-body");
      list = make("ul", undefined, "caps-list");
      legend = make("p", undefined, "caps-key");
      const body = make("div", undefined, "caps-body");
      body.id = "caps-body";
      body.append(list, legend);
      box.replaceChildren(folded, body);
    }
    const line = groupsLine(groups);
    if (folded.textContent !== line) folded.textContent = line;
    legend.textContent = key;
    list.setAttribute("data-rules", [...new Set(chips.filter((chip) => chip.href !== null).map((chip) => chip.href.replace("/rules/#", "")))].join(" ")); // (the rules the figures follow: the page's own words for it)
    list.replaceChildren(
      ...chips.map((chip) => {
        const li = make("li", undefined, chip.state);
        const main = make("a"); // (the whole of what the chip says is a link to the table of totals, where the row is)
        main.setAttribute("href", "#totals");
        const head = make("span");
        head.append(make("strong", chip.label), " ", make("span", chip.figure));
        const foot = make("span");
        foot.append(make("strong", chip.words));
        if (chip.open) foot.append(" ", make("span", chip.open, "open-test"));
        if (chip.worn) {
          const worn = make("span", `best worn item ${chip.worn}%`, "cap-worn");
          markItem(worn, chip.wornKeys, "data-item-also"); // (the note says the haste of an item: while the spoiler filter hides the item, it hides the note)
          foot.append(" ", worn);
        }
        if (chip.note) foot.append(" ", make("span", chip.note, "cap-note"));
        main.append(head, " ", foot);
        li.append(main);
        if (chip.href !== null) {
          const rule = make("a", "Rule");
          rule.setAttribute("href", chip.href);
          rule.setAttribute("aria-label", `Rule: ${chip.rule}`);
          li.append(" ", rule);
        }
        return li;
      }),
    );
  }

  return { paint, caps, toggleCompare };
}
