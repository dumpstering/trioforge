"""The files of the kit service's container image, worked out from the code.

::

    python scripts/image_files.py                      # the files, one path a line, relative to the repository
    python scripts/image_files.py --imports            # the third-party packages the service's modules import
    python scripts/image_files.py --copy /app          # copy those files into /app (what the Dockerfile does)

The service imports a part of the ``trioforge`` package and reads a few data files, and the image holds exactly that and nothing else:

* **The modules**: every module that ``trioforge.service.__main__`` and ``trioforge.service.app`` import, directly or through others (read from the source with ``ast``, so that an import inside a function counts, and a
  module that only a rare path imports is not left out), the ``__init__.py`` of each package on the way, and the source files that the precompute's code hash names. ``trioforge/service/modules.py`` works them out, and
  the engine hash (``trioforge.service.engine.hashed_files``) covers every one of them: the list here and the list there are one.
* **The data**: ``rules/``, ``derived/client/``, ``derived/catalog.json`` and ``derived/quests.json``. The engine hash covers the first two as well; the catalog is the data release, and the table of quests is what the
  held list is read with (the places of the quests say which items a held zone holds), which the service does when it starts.

Nothing else: no test, fixture, build folder, page template, node module or git data, and nothing of the repository's ``privacy/`` folder. Standard library only, so that it runs in the plain Python of the
image's first stage, before any package is installed.
"""

from __future__ import annotations

import argparse
import importlib.util
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "pipeline/trioforge"
DATA_DIRS = ("rules", "derived/client")
DATA_FILES = ("derived/catalog.json", "derived/quests.json")


def _modules(root: Path):
    """``trioforge/service/modules.py`` of ``root``, loaded by its path (the package is not importable here: its packages are not installed, and the module has no import of its own but the standard library's)."""
    path = root / PACKAGE / "service" / "modules.py"
    spec = importlib.util.spec_from_file_location("trioforge_service_modules", path)
    if spec is None or spec.loader is None or not path.is_file():
        raise ImageError(f"{PACKAGE}/service/modules.py is missing")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # (a dataclass or a decorator in it finds its module there)
    spec.loader.exec_module(module)
    return module


class ImageError(Exception):
    """The repository is not what the image is made from."""


def _relative(root: Path, paths) -> list[str]:
    return sorted(path.relative_to(root).as_posix() for path in paths)


def closure(root: Path = ROOT) -> tuple[list[str], set[str]]:
    """``(files, third party)``: the files of the package that the entry modules need (relative to ``root``, sorted), and the top-level names of the packages outside the standard library that they import."""
    modules = _modules(root)
    try:
        found, third = modules.closure(root / "pipeline")
    except modules.ImageError as error:
        raise ImageError(str(error)) from None
    return _relative(root, found), third


def hashed(root: Path = ROOT) -> list[str]:
    """The source files the hash of the engine covers, relative to ``root``: every source file of the package that the image holds."""
    modules = _modules(root)
    try:
        return _relative(root, modules.package_files(root / "pipeline"))
    except modules.ImageError as error:
        raise ImageError(str(error)) from None


def data_files(root: Path = ROOT) -> list[str]:
    found: list[str] = []
    for folder in DATA_DIRS:
        here = [path.relative_to(root).as_posix() for path in sorted((root / folder).rglob("*")) if path.is_file() and "__pycache__" not in path.parts]
        if not here:  # (a folder that is not there, or has no file, is a checkout that is not what the image is made from: the build stops, and does not make an image with no data)
            raise ImageError(f"{folder}/ is missing or has no file in it: the image would hold none of the data the service reads from it")
        found += here
    for name in DATA_FILES:
        if not (root / name).is_file():
            raise ImageError(f"{name} is missing")
        found.append(name)
    return found


def files(root: Path = ROOT) -> list[str]:
    """Every file of the image's application folder, relative to ``root`` and sorted: the modules (the files of the engine hash) and the data."""
    return sorted({*hashed(root), *data_files(root)})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The files of the kit service's container image.")
    parser.add_argument("--root", type=Path, default=ROOT, help="the repository (default: this one)")
    parser.add_argument("--imports", action="store_true", help="list the third-party packages the service's modules import, and stop")
    parser.add_argument("--copy", type=Path, metavar="DEST", help="copy the files into DEST (made if need be), keeping their paths, and say how many")
    options = parser.parse_args(argv)
    try:
        if options.imports:
            print("\n".join(sorted(closure(options.root)[1])))
            return 0
        listed = files(options.root)
        if options.copy is None:
            print("\n".join(listed))
            return 0
        for name in listed:
            target = options.copy / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(options.root / name, target)
        print(f"{len(listed)} files copied into {options.copy}")
        return 0
    except (ImageError, OSError, SyntaxError) as error:
        print(f"image_files: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
