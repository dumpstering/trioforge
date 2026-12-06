"""The site's own door to the kit service: ``--engine remote --service-origin https://service.example``.

The page then asks ``/v1`` of its own origin, and the folder holds a Cloudflare Pages worker (``_worker.js``, made from ``site/worker/proxy.js`` with the origin and the limits of the service written into its one line of
configuration) and a ``_routes.json`` that sends only ``/v1/*`` to it. Everything else of the folder is what a remote build without an origin makes, byte for byte, and the content security policy names no other origin.
The worker's own logic is held by ``tests-js/proxy-worker.test.mjs``; here are the build's side of it, and the built file run once under Node.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import frozen
import pytest
from test_site_build import need_node

from trioforge.service import schema
from trioforge.site import build

REPO = Path(__file__).resolve().parents[2]
RESULTS = REPO / "fixtures" / "site" / "results"
SOURCES = REPO / "fixtures" / "site" / "sources-manifest.json"
SOURCE = REPO / "pipeline" / "trioforge" / "site" / "worker" / "proxy.js"
ORIGIN = "https://kit-service-abc123-uc.a.run.app"


def make(out: Path, **more):
    return build.build(results=RESULTS, out=out, noindex=True, sources_manifest=SOURCES, rules=frozen.RULES_FILE, racials=frozen.RACIALS, without_item_catalog=True, engine="remote", **more)


@pytest.fixture(scope="module")
def sites(tmp_path_factory):
    need_node()
    base = tmp_path_factory.mktemp("proxy-build")
    made = {"plain": base / "plain", "proxy": base / "proxy"}
    make(made["plain"])
    make(made["proxy"], service_origin=ORIGIN)
    return made


def files_of(folder: Path) -> dict[str, bytes]:
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}


def test_the_folder_has_the_worker_and_the_routes_and_is_the_folder_of_a_remote_build_besides(sites) -> None:
    plain, proxy = files_of(sites["plain"]), files_of(sites["proxy"])
    assert set(proxy) - set(plain) == {"_worker.js", "_routes.json"} and set(plain) <= set(proxy)
    assert {name: content for name, content in proxy.items() if name not in ("_worker.js", "_routes.json")} == plain
    assert "_worker.js" not in plain and "_routes.json" not in plain


def test_only_v1_reaches_the_worker(sites) -> None:
    routes = json.loads((sites["proxy"] / "_routes.json").read_text(encoding="utf-8"))
    assert routes == {"version": 1, "include": ["/v1/*"], "exclude": []}
    assert build.render_routes() == (sites["proxy"] / "_routes.json").read_bytes()


def test_the_page_asks_its_own_origin_and_the_policy_names_no_other(sites) -> None:
    manifest = json.loads((sites["proxy"] / "engine-manifest.json").read_text(encoding="utf-8"))
    assert manifest["service"] == {"address": "/v1"}
    headers = (sites["proxy"] / "_headers").read_text(encoding="utf-8")
    policy = re.search(r"Content-Security-Policy: (.*)", headers).group(1)
    assert "connect-src 'self';" in policy and "://" not in policy and "wasm-unsafe-eval" not in policy
    assert headers == (sites["plain"] / "_headers").read_text(encoding="utf-8")


def test_the_origin_is_in_the_worker_and_in_no_other_file(sites) -> None:
    holding = [name for name, content in files_of(sites["proxy"]).items() if ORIGIN.encode() in content or b"run.app" in content]
    assert holding == ["_worker.js"]


def test_the_worker_is_its_source_with_the_one_line_of_configuration_made(sites) -> None:
    source = SOURCE.read_text(encoding="utf-8").splitlines()
    built = (sites["proxy"] / "_worker.js").read_text(encoding="utf-8").splitlines()
    assert build.PROXY_CONFIG_LINE in source and source.count(build.PROXY_CONFIG_LINE) == 1
    at = source.index(build.PROXY_CONFIG_LINE)
    assert built[:at] == source[:at] and built[at + 1 :] == source[at + 1 :] and len(built) == len(source)
    found = re.fullmatch(r"const CONFIG = (\{.*\});", built[at])
    assert found is not None
    assert json.loads(found.group(1)) == {"answerMs": 90000, "bodyBytes": schema.MAX_BODY_BYTES, "origin": ORIGIN, "readMs": 10000, "upgradeBodyBytes": schema.MAX_UPGRADE_BODY_BYTES}
    assert len((sites["proxy"] / "_worker.js").read_bytes()) <= build.LIMITS["worker"]


def test_the_built_worker_runs_under_node_and_asks_the_origin_it_was_built_for(sites) -> None:
    need_node()
    script = f"""
const calls = [];
globalThis.fetch = async (url, init) => {{
  calls.push([url, init.method, Object.keys(init.headers)]);
  return new Response('{{"ok":true}}', {{ status: 200, headers: {{ "Content-Type": "application/json" }} }});
}};
const worker = (await import({json.dumps((sites["proxy"] / "_worker.js").as_uri())})).default;
const assets = {{ fetch: async () => new Response("static") }};
const meta = await worker.fetch(new Request("https://site.example/v1/meta"), {{ ASSETS: assets }});
const kit = await worker.fetch(new Request("https://site.example/v1/best-kit", {{ method: "POST", body: "{{}}" }}), {{ ASSETS: assets }});
const other = await worker.fetch(new Request("https://site.example/v1/nothing"), {{ ASSETS: assets }});
const page = await worker.fetch(new Request("https://site.example/trio/pal-mnk-ber/"), {{ ASSETS: assets }});
console.log(JSON.stringify({{ calls, statuses: [meta.status, kit.status, other.status, page.status], page: await page.text() }}));
"""
    done = subprocess.run(["node", "--input-type=module"], input=script, capture_output=True, text=True, check=False, cwd=REPO)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == {"calls": [[f"{ORIGIN}/v1/meta", "GET", []], [f"{ORIGIN}/v1/best-kit", "POST", ["Content-Type"]]], "statuses": [200, 200, 404, 200], "page": "static"}


def test_the_files_of_a_site_list_the_two_when_the_build_has_a_proxy() -> None:
    trios = [build.TrioFiles("pal-mnk-ber", ("tank",), (0, 4, 10), (50,))]
    assets = ["assets/app-AAAAAAAA.js"]
    plain = build.site_files(trios, assets=assets, noindex=True)
    with_proxy = build.site_files(trios, assets=assets, noindex=True, proxy=True)
    assert [name for name in with_proxy if name not in plain] == ["_worker.js", "_routes.json"] and [name for name in with_proxy if name in plain] == plain


def test_the_worker_has_a_budget_of_its_own_and_is_not_page_script(tmp_path, monkeypatch) -> None:
    monkeypatch.setitem(build.LIMITS, "worker", 1000)
    with pytest.raises(build.BuildError, match=r"_worker\.js is \d+\.\d KB \(limit 0 KB\)"):
        make(tmp_path / "big", service_origin=ORIGIN)
    assert not (tmp_path / "big").exists()


def test_a_source_without_its_line_of_configuration_is_refused(tmp_path, monkeypatch) -> None:
    bare = tmp_path / "proxy.js"
    bare.write_text("export default {};\n", encoding="utf-8")
    monkeypatch.setattr(build, "PROXY_WORKER", bare)
    with pytest.raises(build.BuildError, match="one line of configuration"):
        build.render_proxy_worker(ORIGIN)
    bare.write_text(f"{build.PROXY_CONFIG_LINE}\n{build.PROXY_CONFIG_LINE}\n", encoding="utf-8")
    with pytest.raises(build.BuildError, match="one line of configuration"):
        build.render_proxy_worker(ORIGIN)


GOOD = ["https://service.example", "https://service.example:8443", "https://kit-service-abc123-uc.a.run.app", "http://127.0.0.1:8790", "http://localhost"]
BAD = [
    "", "service.example", "https://", "https://service.example/", "https://service.example/v1", "https://service.example?x=1", "https://service.example#x", "https://user:pass@service.example", "ftp://service.example",
    "https://service.example:99999999", "https://service.exa mple", "https://" + "a" * 101, "//service.example", "/v1", None, 5, ["https://service.example"],
]  # fmt: skip


@pytest.mark.parametrize("origin", GOOD)
def test_an_origin_is_a_scheme_a_host_and_perhaps_a_port(origin) -> None:
    assert build.check_service_origin(origin) == origin


@pytest.mark.parametrize("origin", BAD)
def test_nothing_else_is_an_origin(origin) -> None:
    with pytest.raises(build.BuildError, match="service origin"):
        build.check_service_origin(origin)


def test_the_build_refuses_what_it_cannot_make_before_it_makes_anything(tmp_path) -> None:
    with pytest.raises(build.BuildError, match="remote build"):
        build.build(results=RESULTS, out=tmp_path / "a", noindex=True, sources_manifest=SOURCES, rules=frozen.RULES_FILE, racials=frozen.RACIALS, without_item_catalog=True, service_origin=ORIGIN)
    with pytest.raises(build.BuildError, match="two ways"):
        make(tmp_path / "b", service_origin=ORIGIN, service_address="/v1")
    with pytest.raises(build.BuildError, match="service origin"):
        make(tmp_path / "c", service_origin="https://service.example/v1")
    with pytest.raises(build.BuildError, match="https"):
        build.build(results=RESULTS, out=tmp_path / "d", noindex=False, owner="somebody", sources_manifest=SOURCES, rules=frozen.RULES_FILE, racials=frozen.RACIALS, without_item_catalog=True, engine="remote", service_origin="http://service.example")
    assert not any((tmp_path / name).exists() for name in "abcd")


def test_the_command_line_takes_the_origin_and_says_what_it_did(tmp_path, capsys) -> None:
    need_node()
    out = tmp_path / "cli"
    arguments = ["--results", str(RESULTS), "--out", str(out), "--noindex", "--no-item-catalog", "--sources-manifest", str(SOURCES), "--rules", str(frozen.RULES_FILE), "--racials", str(frozen.RACIALS), "--engine", "remote"]
    assert build.main([*arguments, "--service-origin", ORIGIN]) == 0
    printed = capsys.readouterr().out
    assert f"service origin: _worker.js (" in printed and f"passes /v1/* on to {ORIGIN} (_routes.json sends nothing else to it)" in printed
    assert (out / "_worker.js").is_file() and (out / "_routes.json").is_file()
    assert build.main([*arguments, "--service-origin", ORIGIN, "--service-address", "/v1"]) == 2
    assert "two ways" in capsys.readouterr().err
    assert build.main([*arguments[:-2], "--service-origin", ORIGIN]) == 2
    assert "remote build" in capsys.readouterr().err
    # a build with no origin has neither file, whatever it is built for
    assert build.main([*arguments, "--service-address", "https://service.example"]) == 0
    assert not (out / "_worker.js").exists() and not (out / "_routes.json").exists()
