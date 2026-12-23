// @vitest-environment jsdom
//
// The three cards under the picker on the home page (static/picker.js) and the link that the third class makes, run in jsdom against the baked page (fixtures/site/contract/home-main.html). "Best kit for my
// trio" and "Upgrade from the gear I own" take the visitor to the search box of the picker, the second asking for the Upgrade section of the trio that is picked; "Look up an item" puts the
// focus in the search box of the header when the page has one, is a plain link to the page of the items when the build has that page, and is not shown when the page has neither. The third class that
// is chosen moves the window to the link that points at the trio.

import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { initPicker } from "../pipeline/trioforge/site/static/picker.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const text = (name) => readFileSync(resolve(HERE, "../fixtures/site/contract", name), "utf8");
const LIVE = ["clr-pal-shd", "pal-mnk-ber"];

let navigate;

/** The home page as a build with no page of the items bakes it (the card of the lookup is hidden and goes nowhere), or as the committed page is, which has the page of the items (`items`: the card shown, a link to /items/). */
function mount({ header = "", items = false } = {}) {
  document.body.innerHTML = `<header class="site-header"><div class="bar">${header}</div></header>` + text("home-main.html");
  const lookup = document.querySelector('#entries a[data-go="search"]');
  if (items) {
    expect(lookup.getAttribute("href"), "the committed home page links to the page of the items").toBe("/items/");
    expect(lookup.closest("li").hidden).toBe(false);
  } else {
    lookup.setAttribute("href", "#");
    lookup.closest("li").hidden = true;
  }
  document.getElementById("picker").dataset.live = LIVE.join(" ");
  navigate = vi.fn();
  window.history.replaceState(null, "", "/");
  document.getElementById("picker").scrollIntoView = vi.fn();
  document.getElementById("picker-status").scrollIntoView = vi.fn();
  return initPicker(document, { navigate });
}

const $ = (selector) => document.querySelector(selector);
const card = (go) => $(`#entries a[data-go="${go}"]`);
const link = () => $("#picker-status a");
const pick = (...codes) => {
  for (const code of codes) {
    const box = $(`#picker input[value="${code}"]`);
    box.checked = true;
    box.dispatchEvent(new Event("change", { bubbles: true }));
  }
};
const click = (node) => {
  const event = new MouseEvent("click", { bubbles: true, cancelable: true });
  node.dispatchEvent(event);
  return event;
};

describe("the cards", () => {
  beforeEach(() => mount());

  it("are three, each a link marked with what it does, and the first two lead to the picker once the script runs", () => {
    expect([...document.querySelectorAll("#entries a[data-go]")].map((a) => a.dataset.go)).toEqual(["picker", "upgrade", "search"]);
    expect(card("picker").getAttribute("href")).toBe("#picker");
    expect(card("upgrade").getAttribute("href")).toBe("#picker");
    expect(card("search").getAttribute("href")).toBe("#");
  });

  it("have a third that is hidden, as no page of the items is in the build and the header has no search box: nothing is promised", () => {
    expect(card("search").closest("li").hidden).toBe(true);
    expect([...document.querySelectorAll("#entries li")].filter((li) => !li.hidden)).toHaveLength(2);
  });

  it("the first moves the focus to the search box and the window to the picker, and makes no history entry", () => {
    const event = click(card("picker"));
    expect(event.defaultPrevented).toBe(true);
    expect(document.activeElement).toBe($("#trio-search"));
    expect($("#picker").scrollIntoView).toHaveBeenCalled();
    expect($("#picker-goal").hidden).toBe(true);
  });

  it("the second does the same, says what happens next, and makes the trio that is picked open at its Upgrade section", () => {
    click(card("upgrade"));
    expect(document.activeElement).toBe($("#trio-search"));
    expect($("#picker-goal").hidden).toBe(false);
    expect($("#picker-goal").textContent).toBe("Pick three classes: the page of the trio opens at its Upgrade section.");
    pick("PAL", "MNK", "BER");
    expect(link().getAttribute("href")).toBe("/trio/pal-mnk-ber/#upgrade");
    expect(link().textContent).toBe("Open Paladin / Monk / Berserker: upgrade from your gear");
  });

  it("the second says what it did to a screen reader, as the description of the search box that has the focus, and the first takes the description back", () => {
    expect($("#trio-search").getAttribute("aria-describedby")).toBe("trio-search-hint");
    click(card("upgrade"));
    expect($("#trio-search").getAttribute("aria-describedby")).toBe("trio-search-hint picker-goal");
    expect(document.getElementById("picker-goal").textContent).not.toBe("");
    click(card("picker"));
    expect($("#trio-search").getAttribute("aria-describedby")).toBe("trio-search-hint");
  });

  it("the first takes the wish back: the trio that is picked opens at its top", () => {
    click(card("upgrade"));
    click(card("picker"));
    expect($("#picker-goal").hidden).toBe(true);
    pick("PAL", "MNK", "BER");
    expect(link().getAttribute("href")).toBe("/trio/pal-mnk-ber/");
    expect(link().textContent).toBe("Open Paladin / Monk / Berserker: best gear");
  });

  it("with no card used the link is what it always was", () => {
    pick("CLR", "PAL", "SHD");
    expect(link().getAttribute("href")).toBe("/trio/clr-pal-shd/");
    expect(link().textContent).toBe("Open Cleric / Paladin / Shadow Knight: best gear");
  });

  it("the Enter key in the box opens the page the link names, the Upgrade section included", () => {
    click(card("upgrade"));
    pick("PAL", "MNK", "BER");
    $("#trio-search").dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true }));
    expect(navigate).toHaveBeenCalledWith("/trio/pal-mnk-ber/#upgrade");
  });

  it("an address that was pasted keeps its own target, whatever the card said", () => {
    click(card("upgrade"));
    $("#trio-search").value = "https://trioforge.test/trio/pal-mnk-ber/?tier=4";
    $("#trio-search").dispatchEvent(new Event("input", { bubbles: true }));
    expect(link()?.getAttribute("href") ?? "").not.toContain("#upgrade");
  });
});

describe("the card that looks things up, on a build with a page of the items", () => {
  it("is shown and is a plain link to the page when the header has no search box: the click is left alone", () => {
    mount({ items: true });
    expect(card("search").closest("li").hidden).toBe(false);
    expect(card("search").getAttribute("href")).toBe("/items/");
    const event = click(card("search"));
    expect(event.defaultPrevented).toBe(false);
  });

  it("puts the focus in the search box of the header when there is one, and keeps the visitor on the page", () => {
    mount({ items: true, header: '<form role="search"><input type="search" id="header-box"></form>' });
    const event = click(card("search"));
    expect(event.defaultPrevented).toBe(true);
    expect(document.activeElement).toBe($("#header-box"));
  });
});

describe("the card that looks things up, on a build with no page of the items", () => {
  it("is shown when the header has a search box, and puts the focus in it", () => {
    mount({ header: '<form role="search"><input type="search" id="header-box"></form>' });
    expect(card("search").closest("li").hidden).toBe(false);
    const event = click(card("search"));
    expect(event.defaultPrevented).toBe(true);
    expect(document.activeElement).toBe($("#header-box"));
    expect(window.location.hash).toBe("");
  });

  it("takes any search box of the header, and none of the picker's own", () => {
    mount({ header: '<input type="search" id="other-box">' });
    expect(card("search").closest("li").hidden).toBe(false);
    click(card("search"));
    expect(document.activeElement).toBe($("#other-box"));
  });

  it("stays hidden when the header has none (the box of the picker is not one)", () => {
    mount();
    expect(card("search").closest("li").hidden).toBe(true);
  });
});

describe("the link that the third class makes", () => {
  it("is brought into the window when the third chip is chosen, and not for the first two", () => {
    mount();
    pick("PAL", "MNK");
    expect($("#picker-status").scrollIntoView).not.toHaveBeenCalled();
    pick("BER");
    expect($("#picker-status").scrollIntoView).toHaveBeenCalledWith({ block: "nearest" });
  });

  it("is not brought into the window by what is typed (the visitor is at the box)", () => {
    mount();
    $("#trio-search").value = "pal mnk ber";
    $("#trio-search").dispatchEvent(new Event("input", { bubbles: true }));
    expect(link().getAttribute("href")).toBe("/trio/pal-mnk-ber/");
    expect($("#picker-status").scrollIntoView).not.toHaveBeenCalled();
  });

  it("is marked on the status line that holds it, and not on one that holds plain words: only the link is kept at the bottom of a phone's window, never words that would lie over the chips", () => {
    mount();
    expect($("#picker-status").classList.contains("has-link")).toBe(false);
    pick("PAL");
    expect($("#picker-status").textContent).toBe("Pick 2 more classes.");
    expect($("#picker-status").classList.contains("has-link")).toBe(false);
    pick("MNK", "BER");
    expect(link()).not.toBeNull();
    expect($("#picker-status").classList.contains("has-link")).toBe(true);
    document.getElementById("class-BER").checked = false;
    document.getElementById("class-BER").dispatchEvent(new Event("change", { bubbles: true }));
    expect($("#picker-status").classList.contains("has-link")).toBe(false);
    pick("WAR", "CLR");
    expect($("#picker-status").textContent).toMatch(/coming soon/);
    expect($("#picker-status").classList.contains("has-link")).toBe(false);
  });

  it("moves the search box clear of it when it comes of what is typed, once: the box may stand where the link is kept, and the window keeps room above the link for what it scrolls to", () => {
    mount();
    $("#trio-search").scrollIntoView = vi.fn();
    $("#trio-search").value = "pal mnk";
    $("#trio-search").dispatchEvent(new Event("input", { bubbles: true }));
    expect(link()).toBeNull();
    expect($("#trio-search").scrollIntoView).not.toHaveBeenCalled();
    $("#trio-search").value = "pal mnk ber";
    $("#trio-search").dispatchEvent(new Event("input", { bubbles: true }));
    expect(link()).not.toBeNull();
    expect($("#trio-search").scrollIntoView).toHaveBeenCalledTimes(1);
    expect($("#trio-search").scrollIntoView).toHaveBeenCalledWith({ block: "nearest" });
    $("#trio-search").value = "pal mnk ber ";
    $("#trio-search").dispatchEvent(new Event("input", { bubbles: true }));
    expect($("#trio-search").scrollIntoView, "not again while the link stays").toHaveBeenCalledTimes(1);
  });

  it("does not move the search box for the third chip: the link is brought into the window instead", () => {
    mount();
    $("#trio-search").scrollIntoView = vi.fn();
    pick("PAL", "MNK", "BER");
    expect($("#trio-search").scrollIntoView).not.toHaveBeenCalled();
    expect($("#picker-status").scrollIntoView).toHaveBeenCalledWith({ block: "nearest" });
  });

  it("is not made for a trio that is not built", () => {
    mount();
    pick("WAR", "CLR", "PAL");
    expect(link()).toBeNull();
    expect($("#picker-status").scrollIntoView).not.toHaveBeenCalled();
  });
});
