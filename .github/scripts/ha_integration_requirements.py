#!/usr/bin/env python3
"""Print the integration requirements the installed Home Assistant pins, as `package==version`.

pytest-homeassistant installs Home Assistant but not the requirements of every integration the
tests load. HA's own manifests (components/<integration>/manifest.json) say which version each
needs, so those pins are derived here instead of hand-kept in requirements_test.txt. Install the
output after requirements_test.txt (tests.yaml, ci-local.sh). Stdlib only, run with the test
venv's Python; the manifests are read as files, never imported.

Exit 1, naming the integration, when a manifest no longer pins its package exactly once.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

# (integration, package) pairs whose package the tests need and pytest-homeassistant does not
# install. The one list: tests/ha/test_versions.py loads this module for it.
# aiohasupervisor: mqtt's config flow imports it (the hassio manifest pins it).
INTEGRATION_REQUIREMENTS = [
    ("workday", "holidays"),
    ("utility_meter", "cronsim"),
    ("sql", "sqlparse"),
    ("hassio", "aiohasupervisor"),
]


def components_dir() -> Path:
    """Return the installed homeassistant's components folder (find_spec does not import HA)."""
    spec = importlib.util.find_spec("homeassistant")
    if spec is None or not spec.submodule_search_locations:
        raise SystemExit("homeassistant is not installed in this Python")
    return Path(next(iter(spec.submodule_search_locations))) / "components"


def manifest_pin(component: str, package: str, components: Path | None = None) -> str:
    """Return the `package==X` version that HA's manifest for `component` requires."""
    manifest = (components or components_dir()) / component / "manifest.json"
    wanted = [
        r.partition("==")[2]
        for r in json.loads(manifest.read_text())["requirements"]
        if r.startswith(f"{package}==")
    ]
    if len(wanted) != 1:
        raise LookupError(f"Home Assistant's {component} manifest no longer pins {package}")
    return wanted[0]


def main() -> int:
    """Print one pin per line; return 1 when a manifest no longer pins its package."""
    try:
        for component, package in INTEGRATION_REQUIREMENTS:
            print(f"{package}=={manifest_pin(component, package)}")
    except LookupError as err:
        print(
            f"ERROR: {err}: update INTEGRATION_REQUIREMENTS in {Path(__file__).name}",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
