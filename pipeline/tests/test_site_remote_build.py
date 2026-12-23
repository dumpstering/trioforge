"""The remote build: ``python -m trioforge.site.build --engine remote`` makes pages that ask the kit service (static/remote/) in place of the optimizer in the browser.

A remote build has no worker and no WebAssembly; its manifest names the service (an address: a path of the site, or the origin of another site) in place of the solver; its About page says what is sent to the
server; and a service on another site has its origin in the content security policy. A build with no setting is the browser's, and is what it was.
"""

from __future__ import annotations

import html
import json
import re
import shutil
import subprocess
from pathlib import Path

import frozen
import pytest
from test_site_build import need_node

from trioforge.site import build

REPO = Path(__file__).resolve().parents[2]
RESULTS = REPO / "fixtures" / "site" / "results"
SOURCES = REPO / "fixtures" / "site" / "sources-manifest.json"
STATIC = REPO / "pipeline" / "trioforge" / "site" / "static"
PRIVACY = "To work this out, the items and counts you enter are sent to TrioForge's server. They are not stored."
TOKEN = "0123456789abcdef0123456789abcdef"  # (an invented one)
UPGRADE_LEAD = "Your file is read in this browser and is never uploaded."
UPGRADE_LEAD_REMOTE = "Your file is read in this browser and is never uploaded; only the items and counts are sent, when you ask for an answer."


def make(out: Path, **more):
    return build.build(results=RESULTS, out=out, noindex=True, sources_manifest=SOURCES, rules=frozen.RULES_FILE, racials=frozen.RACIALS, without_item_catalog=True, **more)


@pytest.fixture(scope="module")
def sites(tmp_path_factory):
    need_node()
    base = tmp_path_factory.mktemp("remote-build")
    made = {}
    for name, more in (
        ("browser", {}),
        ("explicit", {"engine": "browser"}),
        ("remote", {"engine": "remote"}),
        ("elsewhere", {"engine": "remote", "service_address": "http://127.0.0.1:8790/v1"}),
        ("counted", {"engine": "remote", "analytics_token": TOKEN}),
        ("counted-browser", {"analytics_token": TOKEN}),
    ):
        made[name] = base / name
        make(made[name], **more)
    return made


def files_of(folder: Path) -> dict[str, bytes]:
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}


def manifest_of(folder: Path) -> dict:
    return json.loads((folder / "engine-manifest.json").read_text(encoding="utf-8"))


def test_the_default_build_is_the_browser_build_and_naming_the_browser_changes_nothing(sites) -> None:
    assert files_of(sites["browser"]) == files_of(sites["explicit"])
    manifest = manifest_of(sites["browser"])
    assert {"highs", "worker", "wasm", "client", "kitvalue"} <= set(manifest)
    assert "service" not in manifest
    assert any(name.startswith("assets/engine/worker-") for name in files_of(sites["browser"]))
    assert any(name.endswith(".wasm") for name in files_of(sites["browser"]))


def test_a_remote_build_has_no_worker_and_no_webassembly_and_its_manifest_names_the_service(sites) -> None:
    names = files_of(sites["remote"])
    scripts = sorted(name for name in names if name.startswith("assets/engine/") and not name.startswith("assets/engine/data/"))
    assert [re.sub(r"-[A-Z0-9]{8}\.js", "", name) for name in scripts] == ["assets/engine/client", "assets/engine/kitvalue"]
    assert not [name for name in names if name.endswith(".wasm") or "worker-" in name or "highs" in name]
    manifest = manifest_of(sites["remote"])
    assert set(manifest) == {"version", "data_release", "rules_version", "client", "kitvalue", "items", "trios", "service"}
    assert manifest["service"] == {"address": "/v1"}
    assert manifest["client"]["path"] in {"/" + name for name in scripts}
    assert manifest["kitvalue"]["sha256"] == __import__("hashlib").sha256(names[manifest["kitvalue"]["path"].lstrip("/")]).hexdigest()
    assert manifest_of(sites["elsewhere"])["service"] == {"address": "http://127.0.0.1:8790/v1"}
    # the data the pages read (the item table and the bundle of a trio) are published as they are, and the pages and the shards are the same (a page of a trio has the mark that says the build is a remote one, and
    # nothing else of it differs but the lead of the Upgrade section: test_the_trio_pages_of_a_remote_build_say_so_to_the_page_code_and_the_default_build_does_not)
    for name in names:
        if name.startswith(("data/", "trio/")) or name.startswith("assets/engine/data/") or name.startswith("engine-trios/"):
            unmarked = re.sub(rb' data-engine="remote"( data-rules-version="[^"]+")?', b"", names[name])  # (the mark and the rules version stamped beside it)
            assert unmarked.replace(UPGRADE_LEAD_REMOTE.encode(), UPGRADE_LEAD.encode()) == files_of(sites["browser"])[name], name


def test_the_browsers_reader_takes_the_remote_manifest_and_the_remote_client_reads_its_address(sites) -> None:
    need_node()
    manifest_js = (STATIC / "engine" / "manifest.js").as_uri()
    transport_js = (STATIC / "remote" / "transport.js").as_uri()
    script = (
        "import { readFileSync } from 'node:fs';"
        f"import {{ parseManifest }} from {json.dumps(manifest_js)};"
        f"import {{ serviceAddress }} from {json.dumps(transport_js)};"
        "const read = (path) => parseManifest(JSON.parse(readFileSync(path, 'utf8')));"
        f"const remote = read({json.dumps(str(sites['remote'] / 'engine-manifest.json'))});"
        f"const elsewhere = read({json.dumps(str(sites['elsewhere'] / 'engine-manifest.json'))});"
        f"const browser = read({json.dumps(str(sites['browser'] / 'engine-manifest.json'))});"
        "console.log(JSON.stringify({ remote: [remote.worker, remote.wasm, remote.highs, serviceAddress(remote.service)], elsewhere: serviceAddress(elsewhere.service), browser: [browser.service, serviceAddress(browser.service)] }));"
    )
    done = subprocess.run(["node", "--input-type=module"], input=script, capture_output=True, text=True, check=False, cwd=REPO)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == {"remote": [None, None, None, "/v1"], "elsewhere": "http://127.0.0.1:8790/v1", "browser": [None, None]}


def test_the_about_page_says_what_is_sent_to_the_server_in_a_remote_build_and_what_it_said_in_the_default_one(sites) -> None:
    remote = html.unescape((sites["remote"] / "about" / "index.html").read_text(encoding="utf-8"))
    default = html.unescape((sites["browser"] / "about" / "index.html").read_text(encoding="utf-8"))
    assert PRIVACY in remote
    assert "sends no information about you anywhere" not in remote
    assert "agree to load the optimizer" not in remote
    assert "After you agree to send your items and counts to the server" in remote
    # what the page keeps in the browser is said in the same words as the default build's, but for the last sentence: the flag of the question is in session storage, for the browser session
    for words in ("session storage", "for the browser session", "nine things"):
        assert words in " ".join(remote.lower().split()), words
    # "None of it is sent anywhere by the site" is not true of a build that asks a server: it says when the items and counts go
    assert "None of it is sent anywhere by the site" not in remote
    assert "It is sent only when you ask for a calculation: the items and counts then go to TrioForge's server and are not stored there." in " ".join(remote.split())
    assert "None of it is sent anywhere by the site, except the request for the file of your trio that is said above." in " ".join(default.split())  # (a zone page asks this site for the file of a kept trio, which names it)
    assert PRIVACY not in default
    assert "sends no information about you anywhere" in default
    assert "After you agree to load the optimizer" in default


def test_the_about_page_of_a_remote_build_says_what_is_sent_to_the_server_with_page_counts_on_as_well(sites) -> None:
    counted = html.unescape((sites["counted"] / "about" / "index.html").read_text(encoding="utf-8"))
    text = " ".join(counted.split())
    assert "Page counts are on." in text  # (the paragraph about the counts is there, as it is in the default build)
    assert PRIVACY in text
    assert "worked out on TrioForge's server, not in your browser, and the page asks before the first one" in text
    assert "After you agree to send your items and counts to the server" in text
    # the default build with page counts says nothing of a server, and what it said before
    plain = " ".join(html.unescape((sites["counted-browser"] / "about" / "index.html").read_text(encoding="utf-8")).split())
    assert "Page counts are on." in plain and PRIVACY not in plain and "TrioForge's server" not in plain
    assert "After you agree to load the optimizer" in plain
    # without a token the paragraph is the one that opens with "TrioForge has no analytics", and it is said once
    assert " ".join(html.unescape((sites["remote"] / "about" / "index.html").read_text(encoding="utf-8")).split()).count(PRIVACY) == 1
    assert text.count(PRIVACY) == 1


def test_the_stored_data_paragraph_of_a_remote_build_with_page_counts_says_it_too(sites) -> None:
    counted = " ".join(html.unescape((sites["counted"] / "about" / "index.html").read_text(encoding="utf-8")).split())
    assert "None of it is sent anywhere by the site" not in counted
    assert "It is sent only when you ask for a calculation: the items and counts then go to TrioForge's server and are not stored there." in counted


def test_the_trio_pages_of_a_remote_build_say_so_to_the_page_code_and_the_default_build_does_not(sites) -> None:
    remote = (sites["remote"] / "trio" / "pal-mnk-ber" / "index.html").read_text(encoding="utf-8")
    default = (sites["browser"] / "trio" / "pal-mnk-ber" / "index.html").read_text(encoding="utf-8")
    assert len(re.findall(r'<main[^>]*[ ]data-engine="remote"', remote)) == 1
    assert "data-engine" not in default
    # nothing else of the page differs but the names of the files of the build, the mark and the lead of the Upgrade section, which says what is sent (test_the_lead_of_the_upgrade_section_...)
    names = lambda text: re.sub(r"-[A-Z0-9]{8}[.]", "-X.", text)  # noqa: E731
    stamped = re.sub(r' data-engine="remote" data-rules-version="[^"]+"', "", names(remote))  # (the mark, with the rules version that is stamped beside it: test_every_page_that_can_call_the_service_...)
    assert stamped.replace(UPGRADE_LEAD_REMOTE, UPGRADE_LEAD) == names(default)


def test_the_lead_of_the_upgrade_section_says_what_is_sent_in_a_remote_build_and_is_the_default_builds_in_the_default_one(sites) -> None:
    for name, wanted in (("remote", UPGRADE_LEAD_REMOTE), ("elsewhere", UPGRADE_LEAD_REMOTE), ("counted", UPGRADE_LEAD_REMOTE), ("browser", UPGRADE_LEAD), ("explicit", UPGRADE_LEAD), ("counted-browser", UPGRADE_LEAD)):
        page = (sites[name] / "trio" / "pal-mnk-ber" / "index.html").read_text(encoding="utf-8")
        found = re.search(r'<section class="upgrade"[^>]*>.*?<h2[^>]*>[^<]*</h2>\s*<p class="note">(.*?)</p>', page, re.DOTALL)
        assert found is not None and found.group(1) == wanted, name
    assert UPGRADE_LEAD_REMOTE == "Your file is read in this browser and is never uploaded; only the items and counts are sent, when you ask for an answer."
    assert UPGRADE_LEAD == "Your file is read in this browser and is never uploaded."


def test_the_sentence_is_the_same_in_the_build_and_in_the_client() -> None:
    assert build.REMOTE_PRIVACY == PRIVACY
    text = (STATIC / "remote" / "service.js").read_text(encoding="utf-8")
    assert re.search(r'export const PRIVACY = "([^"]*)";', text).group(1) == PRIVACY


ACCEPTED = ["/v1", "/api/v1", "/a", "http://127.0.0.1:8790", "https://service.example", "https://service.example:8443/v1", "http://localhost:8790/v1", "https://a-b.c.example/x/y"]
REFUSED = [
    "", "v1", "//evil.example/v1", "/v1/", "https://service.example/", "/v1?x=1", "/v1#x", "ftp://service.example", "javascript:alert(1)", "https://user@service.example", "/v 1", "https://",
    "/../v1", "/./v1", "/v1/..", "http://127.0.0.1:8790/..", "/%2e%2e/v1", "/" + "a" * 100, "https://" + "a" * 101, 5, None, {},
]  # fmt: skip


def test_the_build_and_the_page_take_the_same_service_addresses() -> None:
    for address in ACCEPTED:
        assert build.check_service_address(address) == address
    for address in REFUSED:
        with pytest.raises(build.BuildError, match="service address"):
            build.check_service_address(address)
    need_node()
    transport_js = (STATIC / "remote" / "transport.js").as_uri()
    script = (
        f"import {{ serviceAddress }} from {json.dumps(transport_js)};"
        f"const asked = {json.dumps([*ACCEPTED, *[a for a in REFUSED if isinstance(a, str)]])};"
        "console.log(JSON.stringify(asked.map((address) => serviceAddress({ address }))));"
    )
    done = subprocess.run(["node", "--input-type=module"], input=script, capture_output=True, text=True, check=False, cwd=REPO)
    assert done.returncode == 0, done.stderr
    accepted = [address for address in json.loads(done.stdout) if address is not None]
    assert accepted == ACCEPTED


def test_the_policy_names_the_origin_of_a_service_on_another_site_and_nothing_else() -> None:
    text = (REPO / "site" / "_headers").read_text(encoding="utf-8")
    plain = build.render_headers(text, noindex=False)
    # (a remote build loads no WebAssembly, so its policy has no 'wasm-unsafe-eval' and nothing else of the default's is changed)
    own = plain.replace(" 'wasm-unsafe-eval'", "")
    assert build.render_headers(text, noindex=False, service="/v1") == own
    assert build.render_headers(text, noindex=False, service=None) == plain
    other = build.render_headers(text, noindex=False, service="https://service.example:8443/v1")
    assert other == own.replace("connect-src 'self';", "connect-src 'self' https://service.example:8443;")
    both = build.render_headers(text, noindex=True, analytics=True, service="http://127.0.0.1:8790")
    assert "connect-src 'self' http://127.0.0.1:8790 https://cloudflareinsights.com;" in both
    assert both.count("http://127.0.0.1:8790") == 1
    with pytest.raises(build.BuildError, match="service address"):
        build.render_headers(text, noindex=False, service="https://service.example/")


def test_the_policy_of_a_remote_build_drops_wasm_unsafe_eval_and_the_default_builds_is_unchanged(sites) -> None:
    default = (sites["browser"] / "_headers").read_text(encoding="utf-8")
    remote = (sites["remote"] / "_headers").read_text(encoding="utf-8")
    elsewhere = (sites["elsewhere"] / "_headers").read_text(encoding="utf-8")
    assert "script-src 'self' 'wasm-unsafe-eval';" in default
    assert "wasm-unsafe-eval" not in remote and "script-src 'self';" in remote
    assert "wasm-unsafe-eval" not in elsewhere
    assert remote == default.replace(" 'wasm-unsafe-eval'", "")
    text = (REPO / "site" / "_headers").read_text(encoding="utf-8")
    counted = build.render_headers(text, noindex=False, analytics=True, service="/v1")
    assert "script-src 'self' https://static.cloudflareinsights.com;" in counted and "wasm-unsafe-eval" not in counted
    assert "script-src 'self' 'wasm-unsafe-eval' https://static.cloudflareinsights.com;" in build.render_headers(text, noindex=False, analytics=True)


def _policy_of(headers: str) -> str:
    lines = [line.strip() for line in headers.splitlines() if line.strip().startswith("Content-Security-Policy:")]
    assert len(lines) == 1
    return lines[0].partition(":")[2].strip()


def test_the_smoke_check_expects_the_policy_the_build_writes_for_each_engine_and_reads_the_engine_as_the_build_writes_it(sites) -> None:
    """scripts/smoke_live.mjs works out the policy of a site by its own transformation of the committed one; this holds it to the build's, for the browser engine and the remote one, with and without page counts and
    for a service that is a path of the site and for services on another site, so that the two cannot drift."""
    need_node()
    text = (REPO / "site" / "_headers").read_text(encoding="utf-8")
    cases = [(engine, counted, address) for engine in ("browser", "remote") for counted in (False, True) for address in (ACCEPTED if engine == "remote" else [None])]
    wanted = [
        _policy_of(build.render_headers(text, noindex=False, analytics=counted, service=address if engine == "remote" else None)) for engine, counted, address in cases
    ]
    script = (
        "import { readFileSync } from 'node:fs';"
        f"import {{ expectedHeaders, serviceOfManifest }} from {json.dumps((REPO / 'scripts' / 'smoke_live.mjs').as_uri())};"
        f"const text = readFileSync({json.dumps(str(REPO / 'site' / '_headers'))}, 'utf8');"
        f"const cases = {json.dumps(cases)};"
        f"const refused = {json.dumps(REFUSED)};"
        "const said = (manifest) => { try { return serviceOfManifest(manifest); } catch { return 'refused'; } };"
        "console.log(JSON.stringify({"
        "  policies: cases.map(([engine, counted, address]) => expectedHeaders(text, { analytics: counted, service: address })['content-security-policy']),"
        "  read: cases.map(([engine, counted, address]) => said(address === null ? { version: 2 } : { service: { address } })),"
        "  refused: refused.map((address) => said({ service: { address } })),"
        "}));"
    )
    done = subprocess.run(["node", "--input-type=module"], input=script, capture_output=True, text=True, check=False, cwd=REPO)
    assert done.returncode == 0, done.stderr
    found = json.loads(done.stdout)
    assert found["policies"] == wanted
    assert found["read"] == [address for _, _, address in cases], "the check reads the address of the service back as the manifest names it, and no service as the browser engine"
    assert found["refused"] == ["refused"] * len(REFUSED), "the check refuses the addresses that the build refuses"
    # the policy of the live engine really is what the build wrote into the _headers of a remote site, and the check's policy for it is that
    assert wanted[cases.index(("remote", False, "/v1"))] == _policy_of((sites["remote"] / "_headers").read_text(encoding="utf-8"))
    assert wanted[cases.index(("remote", True, "/v1"))] == _policy_of((sites["counted"] / "_headers").read_text(encoding="utf-8"))
    assert wanted[cases.index(("browser", False, None))] == _policy_of((sites["browser"] / "_headers").read_text(encoding="utf-8"))
    assert wanted[cases.index(("browser", True, None))] == _policy_of((sites["counted-browser"] / "_headers").read_text(encoding="utf-8"))


LOOPBACK = ["http://127.0.0.1:8790","http://127.0.0.1", "http://127.1.2.3:80/v1", "http://localhost", "http://localhost:8790/v1"]
PLAIN_HTTP = ["http://service.example", "http://service.example:8790/v1", "http://10.0.0.5:8790", "http://0.0.0.0:8790", "http://127.0.0.1.evil.example", "http://localhost.evil.example", "http://128.0.0.1", "http://127.1"]


def test_an_indexable_remote_build_refuses_a_service_that_is_plain_http_whatever_the_host_and_a_preview_takes_it(tmp_path, capsys) -> None:
    """A published page must not call the visitor's own machine, so an indexable build takes no plain ``http://`` address at all, loopback included. A preview (``--noindex``) takes any."""
    for address in [*PLAIN_HTTP, *LOOPBACK]:
        with pytest.raises(build.BuildError, match="https"):
            build.check_service_security(address, noindex=False)
        build.check_service_security(address, noindex=True)  # (a preview may ask a service on a plain address, a loopback one first of all)
    for address in ["https://service.example", "https://service.example:8443/v1", "/v1", "/api/v1"]:
        build.check_service_security(address, noindex=False)
        build.check_service_security(address, noindex=True)
    with pytest.raises(build.BuildError, match="visitor's own machine") as refused:
        build.check_service_security("http://127.0.0.1:8790", noindex=False)
    assert refused.value.args[0].endswith("(build with --noindex for a preview of a service on this computer)")  # (the words of the way out, spaces and all)
    # the build says so before it reads the results or makes a folder
    with pytest.raises(build.BuildError, match="https"):
        build.build(results=RESULTS, out=tmp_path / "indexable", noindex=False, owner="somebody", sources_manifest=SOURCES, rules=frozen.RULES_FILE, racials=frozen.RACIALS, without_item_catalog=True, engine="remote", service_address="http://service.example")
    assert not (tmp_path / "indexable").exists()
    code = build.main(["--results", str(RESULTS), "--out", str(tmp_path / "cli"), "--owner", "somebody", "--no-item-catalog", "--sources-manifest", str(SOURCES), "--rules", str(frozen.RULES_FILE), "--racials", str(frozen.RACIALS), "--engine", "remote", "--service-address", "http://service.example"])
    assert code == 2
    assert "https" in capsys.readouterr().err
    assert not (tmp_path / "cli").exists()


def test_a_service_address_is_for_a_remote_build_and_an_engine_is_one_of_two(tmp_path) -> None:
    with pytest.raises(build.BuildError, match="remote build"):
        make(tmp_path / "a", service_address="/v1")
    with pytest.raises(build.BuildError, match="engine is one of"):
        make(tmp_path / "b", engine="worker")
    with pytest.raises(build.BuildError, match="service address"):
        make(tmp_path / "c", engine="remote", service_address="https://service.example/")
    assert not any((tmp_path / name).exists() for name in "abc")


def test_the_command_line_takes_both_settings(tmp_path, capsys) -> None:
    need_node()
    out = tmp_path / "cli"
    code = build.main(["--results", str(RESULTS), "--out", str(out), "--noindex", "--no-item-catalog", "--sources-manifest", str(SOURCES), "--rules", str(frozen.RULES_FILE), "--racials", str(frozen.RACIALS), "--engine", "remote", "--service-address", "https://service.example"])
    assert code == 0
    printed = capsys.readouterr().out
    assert "engine: remote (the kit service at https://service.example; no worker and no WebAssembly)" in printed
    assert manifest_of(out)["service"] == {"address": "https://service.example"}
    assert "connect-src 'self' https://service.example;" in (out / "_headers").read_text(encoding="utf-8")
    shutil.rmtree(out)
    assert build.main(["--results", str(RESULTS), "--out", str(out), "--noindex", "--no-item-catalog", "--sources-manifest", str(SOURCES), "--rules", str(frozen.RULES_FILE), "--racials", str(frozen.RACIALS), "--service-address", "/v1"]) == 2
    assert "remote build" in capsys.readouterr().err
    assert not out.exists()


def main_tag(page: str) -> str:
    found = re.findall(r"<main\b[^>]*>", page)
    assert len(found) == 1, found
    return found[0]


def pages_of(folder: Path) -> dict[str, str]:
    return {path.relative_to(folder).as_posix(): path.read_text(encoding="utf-8") for path in sorted(folder.rglob("*.html"))}


def test_every_page_that_can_call_the_service_carries_the_release_of_the_results_it_was_built_from_and_a_remote_build_the_rules_version_too(sites) -> None:
    """The page says in every request which release it was built for (its ``data-release``), and compares what an answer was made under, the data release and the rules version, with its own (``static/remote/transport.js``). A release name is
    the catalog's date, so the rules version is stamped as well, and only in a remote build, as ``data-rules-version`` beside ``data-engine="remote"`` in the same tag: the other builds' tag is what it was (the contract fixtures pin it). The only pages that can call the
    service are the trio pages (``static/app.js`` starts the page code of a trio page only), and each of them has both."""
    stamped = {}
    for slug in sorted(path.name for path in RESULTS.iterdir() if path.is_dir()):
        documents = [json.loads(path.read_text(encoding="utf-8")) for path in sorted((RESULTS / slug).glob("*.json"))]
        stamped[slug] = {(document["data_release"], document["rules_version"]) for document in documents if "data_release" in document and "rules_version" in document}
        assert len(stamped[slug]) == 1, (slug, stamped[slug])
    assert stamped and all(len(pair) == 1 for pair in stamped.values())
    for name, folder in sites.items():
        remote = name in ("remote", "elsewhere", "counted")
        seen = set()
        for path, page in pages_of(folder).items():
            if 'data-page="trio"' not in page:
                assert "data-release" not in page and "data-engine" not in page and "data-rules-version" not in page, (name, path)  # (no other page asks the service, and none says which release it is for)
                continue
            tag = main_tag(page)
            slug = path.split("/")[1]
            (release, rules), = stamped[slug]
            assert f'data-release="{release}"' in tag, (name, path, tag)
            if remote:
                assert f'data-engine="remote" data-rules-version="{rules}"' in tag, (name, path, tag)
            else:
                assert "data-rules-version" not in tag and "data-engine" not in tag, (name, path, tag)
            seen.add(slug)
        assert seen == set(stamped), (name, seen)


def test_the_tag_of_the_main_element_of_a_trio_page_is_the_contract_fixtures_in_the_default_build(sites) -> None:
    """The browser build's tag is held by the contract fixtures: it is made as before, with no rules version."""
    for folder in sorted((REPO / "fixtures" / "site").glob("contract*")):
        pinned = (folder / "trio-main.html").read_text(encoding="utf-8")
        assert "data-rules-version" not in pinned
    assert "data-rules-version" not in main_tag((sites["browser"] / "trio" / "pal-mnk-ber" / "index.html").read_text(encoding="utf-8"))
