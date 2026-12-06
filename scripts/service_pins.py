"""The pins of the packages the kit service's image installs, worked out from the code and from the environment the tests run in.

::

    python scripts/service_pins.py > requirements-service.lock
    python scripts/lock_hashes.py --lock requirements-service.lock

The first command writes an exact ``name==version`` line for each package that the service imports (``scripts/image_files.py --imports``) and for everything those packages need on Linux (their
requirements, with the markers read for Linux and Python 3.12), at the versions installed in the Python that runs it: use the ``.venv`` the tests run on, so that the image holds what the tests ran against.
The second adds the sha256 of every file PyPI lists for each pin, and the image installs from the result with ``--require-hashes``. Nothing is installed or downloaded by the first; it reads the
metadata of what is installed. A package that is imported and not installed, or a requirement that is not installed, stops it with one line (an environment that lacks something cannot say what the image needs).
"""

from __future__ import annotations

import importlib.metadata as metadata
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
#: the environment the image runs in, for the markers of requirements (the base image is Debian on x86-64 with Python 3.12)
IMAGE_ENVIRONMENT = {
    "sys_platform": "linux", "platform_system": "Linux", "os_name": "posix", "platform_machine": "x86_64", "platform_python_implementation": "CPython", "implementation_name": "cpython",
    "python_version": "3.12", "python_full_version": "3.12.0", "extra": "",
}  # fmt: skip


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _image_files():
    spec = importlib.util.spec_from_file_location("image_files", ROOT / "scripts" / "image_files.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def pins(imported: set[str] | None = None) -> dict[str, str]:
    """``{package: version}`` of the packages whose top-level modules ``imported`` names (those the service imports by default) and of everything they need on Linux."""
    from packaging.requirements import Requirement  # (a dependency of pytest, which the environment of the tests has)

    names = _image_files().closure(ROOT)[1] if imported is None else imported
    providers = metadata.packages_distributions()
    pending: list[str] = []
    for module in sorted(names):
        if module not in providers:
            raise LookupError(f"{module} is imported by the service and no installed package provides it")
        pending += providers[module]
    found: dict[str, str] = {}
    while pending:
        name = pending.pop()
        key = canonical(name)
        if key in found:
            continue
        try:
            distribution = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            raise LookupError(f"{name} is needed and is not installed") from None
        found[key] = distribution.version
        for text in distribution.requires or []:
            requirement = Requirement(text)
            if requirement.marker is None or requirement.marker.evaluate(IMAGE_ENVIRONMENT):
                pending.append(requirement.name)
    return dict(sorted(found.items()))


def main() -> int:
    try:
        found = pins()
    except LookupError as error:
        print(f"service_pins: {error}", file=sys.stderr)
        return 1
    sys.stdout.write("".join(f"{name}=={version}\n" for name, version in found.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
