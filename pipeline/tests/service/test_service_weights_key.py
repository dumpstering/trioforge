"""The text that identifies the weights of a request in the store key is the text the browser makes: `weightsKey` of `engine/bestkit.js`.

The expected texts below were produced by running that very function with Node, over the JSON text of each request's weights (JSON.parse of the text, as the page's request is read), with::

    import { weightsKey } from "<repository>/pipeline/trioforge/site/static/engine/bestkit.js";
    for (const text of cases) console.log(JSON.stringify([text, weightsKey(JSON.parse(text))]));

(null is the weights that are the role's own: none, every slider at x1, no custom weight and no window.) Python parses the same text with json.loads and must make the same key to the character: the
tables sorted by name, a slider at x1 left out, a number printed as JavaScript prints it (2, not 2.0; 0.000001, not 1e-06). A second test asks Node again when it is there, so that a change of the JavaScript is seen.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from trioforge.service.schema import js_number, parse_weights, weights_key

REPO = Path(__file__).resolve().parents[3]
BESTKIT = REPO / "pipeline" / "trioforge" / "site" / "static" / "engine" / "bestkit.js"

#: (the JSON text of the weights of a request, what weightsKey of bestkit.js made of it)
CASES = [
    ('{}', None),
    ('{"multipliers":{"AC":1}}', None),
    ('{"multipliers":{},"custom":{},"regenT":null}', None),
    ('{"regenT":null}', None),
    ('{"multipliers":{"AC":2}}', '[[["AC",2]],[],null]'),
    ('{"multipliers":{"SV":2,"AC":0.5}}', '[[["AC",0.5],["SV",2]],[],null]'),
    ('{"multipliers":{"ATK+HASTE":2,"AC":1}}', '[[["ATK+HASTE",2]],[],null]'),
    ('{"multipliers":{"AC":2.0}}', '[[["AC",2]],[],null]'),
    ('{"custom":{"ATK":3}}', '[[],[["ATK",3]],null]'),
    ('{"custom":{"HP":3,"ATK":0.25,"SV":40}}', '[[],[["ATK",0.25],["HP",3],["SV",40]],null]'),
    ('{"custom":{"SV_FIRE":7.5,"SV_COLD":12.5,"SV":1}}', '[[],[["SV",1],["SV_COLD",12.5],["SV_FIRE",7.5]],null]'),
    ('{"custom":{"ATK":0}}', '[[],[["ATK",0]],null]'),
    ('{"regenT":10}', '[[],[],10]'),
    ('{"regenT":0}', '[[],[],0]'),
    ('{"regenT":59.5}', '[[],[],59.5]'),
    ('{"multipliers":{"regen":2},"regenT":10}', '[[["regen",2]],[],10]'),
    ('{"custom":{"DEX":0.000001}}', '[[],[["DEX",0.000001]],null]'),
    ('{"custom":{"CHA":0.000015}}', '[[],[["CHA",0.000015]],null]'),
    ('{"custom":{"END":999.999,"HP":1000}}', '[[],[["END",999.999],["HP",1000]],null]'),
    ('{"custom":{"ATK":1e-6,"HP":1.5e-5,"MANA":123456e-3}}', '[[],[["ATK",0.000001],["HP",0.000015],["MANA",123.456]],null]'),
    ('{"multipliers":{"MANA":0.5,"AC":2,"ATK+HASTE":0.5,"SV":2,"regen":0.5},"custom":{"HP":3,"ATK":0.5},"regenT":5}', '[[["AC",2],["ATK+HASTE",0.5],["MANA",0.5],["SV",2],["regen",0.5]],[["ATK",0.5],["HP",3]],5]'),
]  # fmt: skip


def key_of(text):
    return weights_key(parse_weights(json.loads(text)))


def test_there_are_enough_cases_and_they_are_of_every_kind():
    assert len(CASES) >= 12
    keys = [key for _, key in CASES]
    assert keys.count(None) >= 3 and len({key for key in keys if key}) >= 15


@pytest.mark.parametrize(("text", "expected"), CASES, ids=[text[:60] for text, _ in CASES])
def test_the_key_of_the_weights_is_the_text_the_browser_makes(text, expected):
    assert key_of(text) == expected


def test_no_weights_at_all_have_no_key():
    assert weights_key(None) is None


def test_the_order_the_tables_are_written_in_does_not_change_the_key():
    a = key_of('{"custom":{"ATK":3,"HP":2},"multipliers":{"AC":2,"SV":0.5}}')
    b = key_of('{"multipliers":{"SV":0.5,"AC":2},"custom":{"HP":2,"ATK":3}}')
    assert a == b == '[[["AC",2],["SV",0.5]],[["ATK",3],["HP",2]],null]'


@pytest.mark.parametrize(
    ("number", "text"),
    [(2, "2"), (2.0, "2"), (0.5, "0.5"), (1e-6, "0.000001"), (1.5e-5, "0.000015"), (123.456, "123.456"), (1000, "1000"), (1000.0, "1000"), (0, "0"), (0.0, "0"), (59.5, "59.5"), (999.999, "999.999"), (0.25, "0.25")],
)
def test_a_number_is_printed_as_javascript_prints_it(number, text):
    assert js_number(number) == text


needs_node = pytest.mark.skipif(shutil.which("node") is None and os.environ.get("TRIOFORGE_REQUIRE_NODE") != "1", reason="Node is not installed")


@needs_node
def test_node_makes_these_texts_now(tmp_path):
    """The literal texts above are what the JavaScript made when they were written; this asks it again (the file is written outside the repository and imported by its address)."""
    assert shutil.which("node"), "TRIOFORGE_REQUIRE_NODE is set and Node is not there"
    script = tmp_path / "keys.mjs"
    script.write_text(
        f"import {{ weightsKey }} from {json.dumps(BESTKIT.as_uri())};\n"
        f"const cases = {json.dumps([text for text, _ in CASES])};\n"
        "console.log(JSON.stringify(cases.map((text) => weightsKey(JSON.parse(text)))));\n",
        encoding="utf-8",
    )
    done = subprocess.run(["node", str(script)], capture_output=True, text=True, timeout=120, check=True)
    assert json.loads(done.stdout) == [key for _, key in CASES]
