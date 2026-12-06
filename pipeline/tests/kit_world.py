"""The data that the kit math is asked about in the tests, and what the reference's cases ask of it.

The catalog is the reference's (``kit_reference_fixture.catalog``: the site fixture's invented items with the Lore weapons of its family and three items more), written as a file; a trio's context is made from it
as the service makes one (``grid.Context`` with the eight buff sets). :func:`browser_shaped` turns what Python answers for a case of ``fixtures/site/kit-reference.json`` into the shape the browser's answer has, so
that the two are compared as documents.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import engine_fixture as ef
from invented_catalog import inputs
from kit_reference_fixture import catalog

from trioforge import kitvalue, upgrade
from trioforge.model.items import ItemVec, at_tier
from trioforge.motes import mote_order
from trioforge.precompute import grid


def exact(value: Any) -> str:
    return f"{value.numerator}/{value.denominator}"


class KitWorld:
    """The reference catalog as a file, the item table made of it, and a context for each trio asked for."""

    def __init__(self, directory: Path) -> None:
        self.path = Path(directory) / "catalog.json"
        self.path.write_bytes(json.dumps(catalog(), sort_keys=True, separators=(",", ":")).encode("utf-8"))
        self.index = upgrade.catalog_index(json.loads(self.path.read_text(encoding="utf-8"))["items"])
        self._contexts: dict[str, grid.Context] = {}

    def context(self, trio: str) -> grid.Context:
        if trio not in self._contexts:
            self._contexts[trio] = grid.Context(inputs(tuple(code.upper() for code in trio.split("-")), self.path)[0], buff_sets=grid.ALL_BUFFS)
        return self._contexts[trio]

    def item(self, ident: str | None, trio: str = "pal-mnk-ber") -> ItemVec | None:
        """The item an ident names at its tier, or None for an empty place and for a key the item table does not have."""
        if ident is None:
            return None
        key, _, tier = ident.rpartition("@")
        record = self.index.get(key)
        return None if record is None else at_tier(dict(record), int(tier), self.context(trio).rules)


def answer_of(world: KitWorld, case: dict[str, Any]) -> dict[str, Any]:
    """What ``trioforge.kitvalue`` and ``trioforge.motes`` answer for a case of the reference, in the shape of the browser's answer."""
    ctx, view = world.context(case["trio"]), case["view"]
    procs = ef.proc_table() if case["world"] == "procs" else ctx.options.procs
    weights = case["weights"] or {}
    profile = ctx.view_profile(
        view["race"], view["role"], view["buffs"], view["evidence"], case["setup"], deity=view["deity"], reincarnations=view["reincarnations"],
        multipliers=weights.get("multipliers"), custom=weights.get("custom"), regen_T=weights.get("regenT"),
    )  # fmt: skip
    buffset = ctx.buffsets[view["buffs"]]
    limit = case["searchLimit"] or kitvalue.BUFF_SEARCH_LIMIT
    items = [world.item(ident, case["trio"]) for ident in case["kit"]]
    if case["ask"] == "value":
        places = [(at, item) for at, (ident, item) in enumerate(zip(case["kit"], items, strict=True)) if ident is not None]
        found = kitvalue.value_kit(
            profile, buffset, places, procs=procs, made_for=case["madeFor"], offers_bow=ctx.offers_bow(view["race"], view["evidence"]), search_limit=limit
        )  # fmt: skip
        shown = {
            "value": float(found.F), "F": exact(found.F), "buffs": list(found.buffs), "counted": found.counted, "left": [{"slotIndex": at, "reason": reason} for at, reason in found.left],
            "setup": found.setup, "hasteAssumed": found.haste_assumed, "exact": found.exact, "evaluations": found.evaluations,
        }  # fmt: skip
        return {**shown, "named": True} if found.named else shown
    if case["ask"] == "best_buffs":
        searched = kitvalue.best_buffs(profile, items, case["setup"], buffset, limit, procs=procs)
        return {"buffs": list(searched.chosen), "exact": searched.exact, "F": exact(searched.F)}
    if case["ask"] == "rates":
        rated = kitvalue.rates_of(profile, items, case["setup"], buffset, limit, procs=procs)
        return {"F": exact(rated.F), "exact": rated.exact, "rates": None if rated.rates is None else numbers(rated.rates)}
    searched = None if case["chosen"] is not None else kitvalue.best_buffs(profile, items, case["setup"], buffset, limit, procs=procs)
    chosen = list(case["chosen"] if searched is None else searched.chosen)
    order = mote_order(profile, items, world.index, ctx.rules, case["setup"], buffset, chosen, case["motes"], procs=procs)
    steps = [
        {
            "index": step.index, "place": step.place, "key": step.key, "from": step.from_tier, "to": step.to_tier, "motes": step.motes, "spent": step.spent, "gain": exact(step.gain), "F": exact(step.F),
            "moved": [[name, exact(change)] for name, change in step.moved],
        }
        for step in order.steps
    ]  # fmt: skip
    return {
        "buffs": chosen, "exact": None if searched is None else searched.exact, "start": exact(order.start), "steps": steps, "ending": order.ending, "left": order.left, "spent": order.spent,
        "nextRun": order.next_run,
    }  # fmt: skip


def numbers(rates: dict[str, Any]) -> dict[str, Any]:
    """The rates as numbers, as the browser gives them (its ``toNumber()`` of an exact change)."""
    return {name: numbers(rate) if isinstance(rate, dict) else float(rate) for name, rate in rates.items()}
