# Effects plan fixtures

`plan-parity.json` holds the plans of the effects layer that the browser's matcher is held to: for each case a kit and the weapon setup it is worn under, the plan Python makes for it and the effects that find no room, and a table of where the kit evaluator counts a weapon proc (a weapon, a place and a setup). It is made by

```
PYTHONPATH=pipeline python -m trioforge.effects.fixtures --root fixtures/frozen-level-50 --catalog fixtures/frozen-level-50/derived/catalog.json
```

and the tests (`pipeline/tests/test_effects_fixtures.py`) make it again from the same inputs and fail when the committed file differs.

## Where it stands

It belongs to the frozen level-50 world (`fixtures/frozen-level-50`), like everything under `fixtures/`. The command takes the root it is run with and has no default: it reads that root's rules (the judgment of the effects layer and the learn limit), its effect spell text (`derived/client/effect-spells.json`, which must have been made for the learn limit of those rules) and, unless `--catalog` names another, its catalog. A run with no `--root` is refused, and a run that would write this committed file from any root but the frozen one is refused too, so that a bare run after the live files move to another level cannot rewrite it with the numbers of that level.

`--check` says whether the committed file is what the command makes from the frozen root (it is, before and after the live files move), and `--site COPY` writes the two files of the effects layer into a copy of the fixture results (`pipeline/tests/exalt_preview.py` does the same, from the frozen root, for the previews).

The test that runs the command with the live files made unreadable (`test_the_effects_fixtures_command_with_the_live_files_poisoned` in `pipeline/tests/test_fixture_world_poisoned.py`) passes: the command reads the frozen root and nothing of the checkout's rules, spell text or catalog.
