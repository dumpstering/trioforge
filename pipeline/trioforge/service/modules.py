"""The modules of the package that the kit service's container image holds, worked out from the source.

The image holds exactly the modules that ``trioforge.service.__main__`` and ``trioforge.service.app`` import, directly or through others, the ``__init__.py`` of each package on the way, and the source files that
the code hash of the precompute names (:data:`HASHED_DIRS` and :data:`HASHED_FILES` here, read from ``precompute/grid.py`` for the first of its two lists) with the service's own. The engine hash covers every one of them
(:func:`trioforge.service.engine.hashed_files`), and ``scripts/image_files.py`` copies every one of them into the image: both read this module, so that what the hash covers and what the image holds cannot differ.

The imports are read from the source with ``ast``, so that an import inside a function counts, and a module that only a rare path imports is not left out. Standard library only: ``scripts/image_files.py``
loads this file by its path, in the plain Python of the image's first stage, before any package is installed and before the package can be imported.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

__all__ = ["ENTRIES", "ImageError", "closure", "normalized", "package_files"]

#: what the container runs (``python -m trioforge.service``) and the application it serves
ENTRIES = ("trioforge.service.__main__", "trioforge.service.app")
#: the source files besides the closure of the imports that the hash covers and the image holds: those of the precompute's own code hash (``CODE_DIRS`` and ``CODE_FILES`` of ``precompute/grid.py``, read from it), the files below
HASHED_FILES = ("upgrade.py", "motes.py", "kitvalue.py")
HASHED_DIRS = ("service",)


class ImageError(Exception):
    """The repository is not what the image is made from."""


def normalized(data: bytes) -> bytes:
    """The bytes of a file as the hash reads them: the line endings of a checkout on Windows are not a change."""
    return data.replace(b"\r\n", b"\n")


def _module_file(base: Path, name: str) -> Path | None:
    """The source file of a module of the package (``trioforge.model.items``) in the folder ``base`` that holds the package, or None when ``name`` is not one of its modules."""
    path = base / Path(*name.split("."))
    for candidate in (path.with_suffix(".py"), path / "__init__.py"):
        if candidate.is_file():
            return candidate
    return None


def _imports(path: Path, name: str, is_package: bool) -> tuple[set[str], set[str]]:
    """``(modules, third party)``: the names of the modules of ``trioforge`` that the file imports (a ``from a import b`` names ``a`` and ``a.b``, the second counted only when it is a module) and the top-level
    names of every other import. ``name`` is the dotted name of the file's own module, for the imports that are relative."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    package = name if is_package else name.rpartition(".")[0]
    modules: set[str] = set()
    outside: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                (modules if alias.name.split(".")[0] == "trioforge" else outside).add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = package.split(".")
                if node.level - 1 > len(parts) - 1:
                    raise ImageError(f"{path}: a relative import that leaves the package")
                prefix = ".".join(parts[: len(parts) - (node.level - 1)])
                target = f"{prefix}.{node.module}" if node.module else prefix
            else:
                target = node.module or ""
            if target.split(".")[0] == "trioforge":
                modules.add(target)
                modules.update(f"{target}.{alias.name}" for alias in node.names if alias.name != "*")
            elif target:
                outside.add(target)
    return modules, outside


def closure(base: Path) -> tuple[list[Path], set[str]]:
    """``(files, third party)``: the source files of the package that the entry modules need (paths under ``base``, the folder that holds the ``trioforge`` package; sorted), and the top-level names of the packages
    outside the standard library that they import."""
    seen: dict[str, Path] = {}
    third: set[str] = set()
    pending = list(ENTRIES)
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        path = _module_file(base, name)
        if path is None:  # (a name that is no module of the package: ``from trioforge.model.items import at_tier`` names ``trioforge.model.items.at_tier``)
            continue
        seen[name] = path
        for parent in range(1, name.count(".") + 1):  # (a package's own __init__ runs first, and so is needed)
            pending.append(name.rsplit(".", parent)[0])
        modules, outside = _imports(path, name, path.name == "__init__.py")
        pending.extend(modules)
        third.update(item.split(".")[0] for item in outside)
    return sorted(set(seen.values())), {item for item in third if item not in sys.stdlib_module_names}


def _grid_lists(package: Path) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """``CODE_DIRS`` and ``CODE_FILES`` of ``precompute/grid.py``, read without importing it."""
    constants: dict[str, tuple[str, ...]] = {}
    for node in ast.parse((package / "precompute" / "grid.py").read_text(encoding="utf-8")).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id in ("CODE_DIRS", "CODE_FILES"):
            constants[node.targets[0].id] = tuple(ast.literal_eval(node.value))
    if set(constants) != {"CODE_DIRS", "CODE_FILES"}:
        raise ImageError("precompute/grid.py has no CODE_DIRS and CODE_FILES to read")
    return constants["CODE_DIRS"], constants["CODE_FILES"]


def package_files(base: Path) -> list[Path]:
    """Every source file of the package that the image holds, under ``base``, sorted: the closure of the entry modules, the files of the precompute's code hash and of ``service/``, and the ``__init__.py`` of every
    package above any of them."""
    package = base / "trioforge"
    found, _ = closure(base)
    wanted = set(found)
    code_dirs, code_files = _grid_lists(package)
    for name in (*code_dirs, *HASHED_DIRS):
        wanted.update((package / name).glob("*.py"))
    wanted.update(package / name for name in (*code_files, *HASHED_FILES))
    missing = sorted(path for path in wanted if not path.is_file())
    if missing:
        raise ImageError(f"a file of the engine hash is missing: {missing[0].relative_to(base).as_posix()}")
    for path in list(wanted):
        for parent in path.relative_to(base).parents:
            if parent.parts and (base / parent / "__init__.py").is_file():
                wanted.add(base / parent / "__init__.py")
    return sorted(wanted)
