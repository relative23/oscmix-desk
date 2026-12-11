"""What can be held of the Nix package without Nix: its pin, its files, its calls."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = (ROOT / "packaging/nix/package.nix").read_text()
MODULE = (ROOT / "packaging/nix/module.nix").read_text()


def test_the_source_hash_is_the_hash_of_the_series_revision():
    # The hash of a fetched revision cannot be computed here. The package names
    # the revision its hash belongs to, so a series that moves to another one
    # fails here until the package follows (from 2026-11-05 on it did not, and
    # the package did not build).
    series = json.loads((ROOT / "patches/backend-series.json").read_text())
    assert re.findall(r'revision = "([0-9a-f]{40})";', PACKAGE) == [series["upstream"]]
    assert "rev = revision;" in PACKAGE
    assert "series.upstream == revision" in PACKAGE


def test_every_file_the_package_takes_from_the_source_exists():
    start = PACKAGE.index("fileset = lib.fileset.unions (")
    files = PACKAGE[start:PACKAGE.index("++ map", start)]
    listed = re.findall(r"^\s+(\.\./\.\./[\w./-]+)$", files, flags=re.MULTILINE)
    assert "../../bin/oscmix-session" in listed
    assert len(listed) >= 10
    missing = [name for name in listed if not (ROOT / "packaging/nix" / name).resolve().exists()]
    assert not missing, missing
    read = re.findall(r"(?:readFile|\$\{)\s*(\.\./[\w./-]+)", PACKAGE + MODULE)
    assert read
    assert not [name for name in read if not (ROOT / "packaging/nix" / name).resolve().exists()]


def test_the_package_calls_only_payload_functions_that_exist():
    payload = (ROOT / "scripts/install-payload.sh").read_text()
    defined = set(re.findall(r"^(payload_\w+)\(\) \{$", payload, flags=re.MULTILINE))
    called = set(re.findall(r"\b(payload_\w+)\b", PACKAGE))
    assert called == {"payload_runtime", "payload_entry_points", "payload_backend"}
    assert called <= defined


def test_the_package_holds_no_mixer_window_of_another_toolkit():
    for text in (PACKAGE, MODULE, (ROOT / "packaging/nix/default.nix").read_text()):
        assert not re.search(r"gtk|launch|wrapGApps|glib", text, flags=re.IGNORECASE)
