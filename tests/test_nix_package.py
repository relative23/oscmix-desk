"""What can be held of the Nix package without Nix: its pin, its files, its calls."""

import json
import os
import re
import subprocess
import sys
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


def test_the_app_is_built_from_the_pinned_wheel_and_only_its_toolkit_is_patched():
    assert "slint = builtins.fromJSON (builtins.readFile ../../packaging/slint-wheels.json);" \
        in PACKAGE
    assert "pinned = slint.wheels.${stdenv.hostPlatform.parsed.cpu.name};" in PACKAGE
    assert re.search(r"fetchurl \{\s+url = pinned\.url;\s+name = pinned\.file;\s+"
                     r"sha256 = pinned\.sha256;\s+\}", PACKAGE)
    assert 'withApp ? stdenv.hostPlatform.system == "x86_64-linux",' in PACKAGE
    # The same stage as the other packages of the app, from the fetched wheel.
    assert 'python3 scripts/stage-app.py --destdir "$TMPDIR/app" --slint-wheel ${wheel}' \
        in PACKAGE
    # The backend's binaries stay as built and checked: only the toolkit is patched.
    assert "dontAutoPatchelf = true;" in PACKAGE
    assert re.findall(r"autoPatchelf (\S+)", PACKAGE) == ['"$out/lib/oscmix-desk/vendor"']
    assert '--set-default OSCMIX_BIN_APP "$out/bin/oscmix-desk-app"' in PACKAGE


def test_the_toolkit_finds_what_the_apps_other_packages_ask_for():
    # The window libraries of the Arch package, by their names in the package set.
    nix_names = {"fontconfig": "fontconfig", "freetype2": "freetype",
                 "libxkbcommon": "libxkbcommon", "libxkbcommon-x11": "libxkbcommon",
                 "wayland": "wayland", "libx11": "libx11", "libxcursor": "libxcursor",
                 "libxi": "libxi", "libxrender": "libxrender", "libglvnd": "libGL"}
    code = "import json, package_app; print(json.dumps(package_app.ARCH_NEEDED))"
    asked = json.loads(subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True,
        env=dict(os.environ, PYTHONPATH=str(ROOT / "scripts"))).stdout)
    window = [name for name in asked if name in nix_names]
    assert len(window) == 10
    inputs = PACKAGE[PACKAGE.index("buildInputs = ["):PACKAGE.index("dontAutoPatchelf")]
    opened = PACKAGE[PACKAGE.index("windowLibraries = ["):PACKAGE.index("];", PACKAGE.index(
        "windowLibraries = ["))]
    assert not [name for name in window
                if "    " + nix_names[name] + "\n" not in inputs + opened]
    assert 'patchelf --add-rpath "${lib.makeLibraryPath windowLibraries}"' in PACKAGE
