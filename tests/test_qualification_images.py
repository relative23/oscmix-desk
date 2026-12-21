"""The disposable qualification images install what the installer tells users.

2026-11-13: the Debian/Ubuntu images installed `gcc make` while the installer and
the README name build-essential. On Ubuntu 26.04.1 gcc-15 only recommends
libc6-dev, so the backend build stopped at `assert.h` and the image tested a
setup no user is told to create.
"""

import importlib.util
import json
import os
import re
import subprocess
import sys

import pytest
from support import repo_file


def qualification():
    spec = importlib.util.spec_from_file_location(
        "qualify_distribution", repo_file("scripts", "qualify-distribution.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_debian_and_ubuntu_images_install_the_documented_build_prerequisites():
    module = qualification()
    installed = set(module.APT.split("install -y", 1)[1].split())
    preflight = repo_file("scripts", "install-preflight.py").read_text()
    for family in ("debian", "ubuntu"):
        hint = re.search(r"'%s': 'apt install ([^']+)'" % family, preflight)
        assert hint, family
        missing = set(hint.group(1).split()) - installed
        assert not missing, (family, sorted(missing))


def test_the_debian_and_ubuntu_images_hold_what_the_apps_package_asks_for():
    # A package is installed there by its file, which brings nothing along:
    # a name the image lacks would leave the app's package unconfigured.
    code = ("import json, package_app; "
            "print(json.dumps(package_app.DEB_WINDOW + package_app.DEB_GRAPHICS))")
    asked = json.loads(subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True,
        env=dict(os.environ, PYTHONPATH=str(repo_file("scripts")))).stdout)
    assert len(asked) == 11
    module = qualification()
    for target in ("debian13", "ubuntu2404", "ubuntu2604"):
        installed = set(module.TARGETS[target][3].split("install -y", 1)[1].split())
        assert not set(asked) - installed, (target, sorted(set(asked) - installed))


def test_every_native_image_builds_the_apps_package_from_the_pinned_wheel():
    module = qualification()
    for target, (_base, _needs, kind, _packaging) in module.TARGETS.items():
        if kind is None:
            continue
        recipe = module.dockerfile(target, "1" * 40, "2" * 40, True, True, "3" * 40)
        builds = [line for line in recipe.splitlines() if " --with-app" in line]
        assert len(builds) == 3, target
        # The service's and the app's package come from one build, into the
        # folder the signed repositories are made of.
        for line, folder in zip(builds, ("package", "repeated", "upgraded"), strict=True):
            assert line.endswith(" --output /work/build/qualification/" + folder
                                 + " --with-app --slint-wheel /tmp/slint-wheel/*.whl"), target
        # Only the release before is built with its GTK companion, which an
        # upgrade has to take away.
        beside = [line for line in recipe.splitlines() if " --with-gtk" in line]
        assert len(beside) == 1, target
        assert beside[0].startswith(
            "RUN git worktree add --detach /tmp/previous-source " + "3" * 40
            + " && python3 /tmp/previous-source/scripts/build-package.py "), target
        assert beside[0].endswith(
            " --output /work/build/qualification/previous --with-gtk"), target
        # The wheel is fetched from where the pins say, before the first build.
        fetch = recipe.index("json.load(open('packaging/slint-wheels.json'))['wheels']"
                             "[platform.machine()]")
        assert fetch < recipe.index(builds[0]), target
        assert "urllib.request.urlretrieve(wheel['url'], '/tmp/slint-wheel/' + wheel['file'])" \
            in recipe


def test_the_source_image_holds_the_pinned_wheel_for_the_installer():
    # The source qualification runs without a network: the installer is given
    # the wheel the image fetched, and builds no package.
    module = qualification()
    for target in module.TARGETS:
        recipe = module.dockerfile(target, "1" * 40, "2" * 40, False, True, "3" * 40)
        assert "urllib.request.urlretrieve(wheel['url'], '/tmp/slint-wheel/' + wheel['file'])" \
            in recipe, target
        assert " --with-app" not in recipe, target
    script = repo_file("scripts/test-distribution.sh").read_text()
    assert "\n./install.sh --manual --no-udev --slint-wheel /tmp/slint-wheel/*.whl\n" in script


@pytest.mark.parametrize(("failure", "hosts", "installs", "success"), [
    ("none", ["download"], 1, True),
    ("first", ["download", "cdn"], 1, True),
    ("both", ["download", "cdn"], 0, False),
    ("install", ["download"], 1, False),
])
def test_leap_bounds_each_download_and_never_retries_an_install(
        tmp_path, failure, hosts, installs, success):
    # Run the image's dependency step with a simulated timeout. No network
    # access and no package manager on the host.
    native = failure in ("first", "install")
    recipe = qualification().dockerfile("opensuse16", "a", "b", native, True, "c")
    command = next(line for line in recipe.splitlines() if line.startswith("RUN "))
    assert command.startswith("RUN bash /tmp/qualify-leap.sh ")
    packages = command.split()[3:]
    assert "alsa-devel" in packages
    assert ("rpm-build" in packages) == native

    timeout = tmp_path / "timeout"
    timeout.write_text("""#!/bin/sh
echo "timed $*"
case "$FAILURE:$*" in
    first:*download.opensuse.org*|both:*) exit 124 ;;
esac
shift 2
exec "$@"
""")
    zypper = tmp_path / "zypper"
    zypper.write_text("""#!/bin/sh
echo "zypp $*"
case "$FAILURE:$*" in
    install:*--no-refresh*) exit 4 ;;
esac
""")
    for tool in (timeout, zypper):
        tool.chmod(0o755)
    env = dict(os.environ, PATH=str(tmp_path) + os.pathsep + os.environ["PATH"],
               TMPDIR=str(tmp_path), FAILURE=failure)
    run = subprocess.run(["bash", repo_file("scripts/qualify-leap.sh"), *packages],
                         text=True, capture_output=True, env=env, check=False, timeout=10)
    assert (run.returncode == 0) == success, run.stderr
    lines = run.stdout.splitlines()
    repos = [line.split()[-2] for line in lines if " addrepo " in line]
    assert repos == [f"https://{host}.opensuse.org/distribution/leap/16.0/repo/oss/x86_64"
                     for host in hosts]
    assert all("--gpgcheck-strict" in line for line in lines if " addrepo " in line)
    timed = [line for line in lines if line.startswith("timed ")]
    assert len(timed) == len(hosts)
    for line in timed:
        assert line.startswith("timed --kill-after=15s 360s zypper ")
        assert " install --download-only " in line
    assert sum(" --no-refresh install " in line for line in lines) == installs
