# The frozen level-50 world

This folder is a committed copy of the rules and the client tables as they were when the game's level cap was 50 (rules version 2026-11-19, data release data-2026-11-24):

- `rules/rules.json` and `rules/races.json`,
- `rules/held.json`, the held list of the world: it holds nothing (the items the live list keeps out of every kit belong to the expansion that came after this world was frozen), and the kit service, which reads the held list of its tables root, can answer for this world,
- every file of `derived/client/`,
- `derived/catalog.json`, the item catalog (data release data-2026-11-24), which the committed fixtures that name items were made from,
- `derived/racials.json`, the racial abilities of the races as the race cards of a trio page show them (the site build's `--racials`).

It is laid out like the checkout, so it can be passed wherever a root or a rules file is taken: `tables.load(root)`, the site build's `--rules`, the `--root` of the fixture generators and the service's tables root (`TRIOFORGE_SERVICE_TABLES_ROOT`).

**Everything committed under `fixtures/` belongs to this world.** A test that reads a committed fixture runs against this root, with the current code, so the live `rules/` and `derived/client/` are free to move to a new level without touching the fixtures. A fixture generator run with `--root fixtures/frozen-level-50` makes what it made when the files were copied, and the tests that compare it with the committed file are not touched by an edit of the live files.

**These files are never regenerated from the live ones, and never edited to follow them.** A test (`pipeline/tests/test_frozen_world.py`) pins each file by its SHA-256, so a change here is always deliberate: it is a change of the fixtures' world, and it comes with the regenerated fixtures.

The copies of `rules/races.json` and `derived/client/` hold game facts that are Daybreak's, as the files they were copied from do: `LICENSE-DATA` names these copies among the files that fall outside the CC BY-SA grant. The copies of `derived/catalog.json` and `derived/racials.json` carry the licence terms of the files they were copied from (CC BY-SA 4.0, with the attribution each file itself names): `LICENSE-DATA` names them beside the other copies.

The catalog of the checkout is refreshed with every data release, and a test that states a fact about it (its schema, its contents, the checks of real items) reads that live file. A test, generator or build that consumes a committed level-50 fixture reads the catalog of this root (`frozen.CATALOG` in the tests), so a refresh of the live catalog does not move what the fixtures are held to.

The rules schema is not copied: `trioforge.rules` reads the checkout's `rules/rules.schema.json` for every rules file, the frozen one included, so a change of that schema that the frozen rules do not satisfy is a change of this world as well and has to be made with that in mind.
