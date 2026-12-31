"""The synthetic site fixture with more than one trio, for the browser tests of the trio finder (``scripts/preview.mjs``, ``TRIOFORGE_PREVIEW_TRIOS=1``).

The fixture holds one trio, and a finder with one trio has nothing to filter and no swap to follow. This makes, from the committed fixture, a copy of the results with copies of its trio under the
addresses of other trios (the files name their trio, so each copy is changed to say so), as ``test_site_home.py`` makes its trios: the copies hold the fixture's kits, so the classes they are named for
decide what the finder says of them and nothing else does. Each has a Shadow Knight or a Berserker, whom the fixture's default race (the Ogre) can start, and none has a class that the fixture's third race
(the Wood Elf) can start, and each opens on the Tank, so the fixture's default race and build hold.

    python pipeline/tests/preview_trios.py OUT      writes OUT/results

Nothing here is committed but this script: the copy is made again for each preview, under ``build/``, which git ignores. The script writes, and deletes (the ``results`` folder of an earlier copy),
only under the repository's ``build/`` directory: any other folder is refused before anything is touched.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FIXTURE = REPO / "fixtures" / "site" / "results"
BUILD = REPO / "build"
#: the trios of the copy besides the fixture's own (pal-mnk-ber): between them the filters "slows enemies" with "heals" and with "feigns death" find three trios, and a swap of one class of
#: pal-shd-shm (the Shaman for the Necromancer) leads to another
TRIOS = ("pal-shd-ber", "pal-shd-enc", "pal-shd-nec", "pal-shd-shm")


def folder_under_build(out: Path) -> Path:
    """The folder ``out`` resolved (``..`` and links followed), if it is a folder under the repository's ``build/`` directory; a ValueError, before anything is written or deleted, if it is not."""
    resolved = Path(out).resolve()
    if BUILD.resolve() not in resolved.parents:
        raise ValueError(f"{out} is not a folder under {BUILD}: this script writes nowhere else")
    return resolved


def reindex(folder: Path) -> None:
    """Bring the index of a runner-up folder up to date with the files in it (after the files were changed)."""
    index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
    for entry in index["files"]:
        body = (folder / entry["file"]).read_bytes()
        entry.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    (folder / "index.json").write_text(json.dumps(index), encoding="utf-8")


def make(out: Path) -> Path:
    """Write the copy of the fixture results with the other trios into ``out`` / ``results`` and return that folder."""
    root = folder_under_build(out)
    results = root / "results"
    if results.exists():
        shutil.rmtree(results)
    shutil.copytree(FIXTURE, results)
    for slug in TRIOS:
        folder = results / slug
        shutil.copytree(results / "pal-mnk-ber", folder)
        codes = [code.upper() for code in slug.split("-")]
        for path in folder.rglob("*.json"):
            document = json.loads(path.read_text(encoding="utf-8"))
            if path.name == "engine-l50.json":  # the bundle names its trio as three class codes, twice
                document["trio"] = document["profile_common"]["trio"] = codes
            else:
                document["trio"] = slug
                if "classes" in document:
                    document["classes"] = codes
            path.write_text(json.dumps(document), encoding="utf-8")
        reindex(folder / "runnerups")  # the runner-up files changed, so their index follows
    return results


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python pipeline/tests/preview_trios.py OUT   (a folder under build/)")
    try:
        print(make(Path(sys.argv[1])))
    except ValueError as error:
        sys.exit(str(error))
