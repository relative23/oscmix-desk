"""The source installation brings the desktop app: the app and its pinned toolkit beside the
service's runtime, the command, the menu entry, the icon and the licence texts. An app left
out, or one it cannot install, does not stay from an earlier installation: it would load the
service's new modules."""

import os
import subprocess

import pytest
from support import repo_file
from test_install_former_mixer import logged_tools
from test_install_sh import make_fake_home, run
from test_package_app_stage import NOTICES, TOOLKIT, plain_environment

from oscmix_desk.constants import __version__
from oscmix_desk_app.about import licences

pytestmark = pytest.mark.skipif(bool(os.environ.get("MUTANT_UNDER_TEST")),
                                reason="subprocess tests cannot observe mutants")


def parts(home):
    """Where the app's parts are in a source installation."""
    lib = home / ".local/lib/oscmix-desk"
    data = home / ".local/share"
    return {"app": lib / "oscmix_desk_app", "toolkit": lib / "vendor",
            "command": home / ".local/bin/oscmix-desk-app",
            "entry": data / "applications/oscmix-desk-app.desktop",
            "icon": data / "icons/hicolor/scalable/apps/oscmix.svg",
            "licences": data / "licenses/oscmix-desk-app"}


def left(home):
    return sorted(name for name, path in parts(home).items() if path.exists())


def test_an_installation_brings_the_app_its_toolkit_entry_icon_and_licences(tmp_path):
    (tmp_path / "with space").mkdir()
    home, env, _ = make_fake_home(tmp_path / "with space")
    result = run("install.sh", ["--no-build", "--no-udev"], env)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "installing the desktop app to %s" % (home / ".local/lib/oscmix-desk") in result.stdout
    found = parts(home)
    assert (found["app"] / "ui/app.slint").read_bytes() == repo_file(
        "src/oscmix_desk_app/ui/app.slint").read_bytes()
    assert (found["toolkit"] / "slint/__init__.py").read_text() == TOOLKIT
    assert found["command"].read_bytes() == repo_file("bin/oscmix-desk-app").read_bytes()
    assert found["command"].stat().st_mode & 0o777 == 0o755
    # The menu runs the command by its full path, quoted for the space.
    entry = found["entry"].read_text().splitlines()
    shipped = repo_file("desktop/oscmix-desk-app.desktop").read_text().splitlines()
    assert [line for line in entry if line not in shipped] == [
        'Exec="%s/with space/home/.local/bin/oscmix-desk-app"' % tmp_path]
    assert [line for line in shipped if line not in entry] == ["Exec=oscmix-desk-app"]
    assert found["icon"].read_bytes() == repo_file("desktop/oscmix.svg").read_bytes()
    assert sorted(path.name for path in found["licences"].iterdir()) == [
        "Archivo-OFL.txt", "COPYRIGHT", "LICENSE", "Slint-NOTICES.txt"]
    assert (found["licences"] / "Slint-NOTICES.txt").read_text() == NOTICES
    # The About window names the folder, and the command finds the app, the
    # service's modules and the toolkit beside them.
    assert licences(found["app"]) == str(found["licences"])
    answer = subprocess.run([str(found["command"]), "--version"], env=plain_environment(),
                            capture_output=True, text=True, check=False, timeout=60)
    assert answer.stdout == "oscmix-desk-app %s\nSlint 9.8.7\n" % __version__
    # Repeated, the installation leaves nothing of the app before it, and its
    # icon is not taken for the GTK mixer's.
    stale = [found["app"] / "earlier.py", found["toolkit"] / "slint/earlier.py"]
    for path in stale:
        path.write_text("of the earlier installation\n")
    again = run("install.sh", ["--no-build", "--no-udev"], env)
    assert again.returncode == 0, again.stderr + again.stdout
    assert "GTK mixer" not in again.stdout
    assert left(home) == sorted(found)
    assert not [path for path in stale if path.exists()]


def test_a_given_wheel_is_taken_and_a_missing_one_downloaded(tmp_path):
    home, env, _ = make_fake_home(tmp_path)
    cache = home / ".cache/oscmix-desk"
    wheel = tmp_path / "toolkit/slint-9.8.7-fixture.whl"
    (cache / wheel.name).unlink()
    given = run("install.sh", ["--no-build", "--no-udev", "--slint-wheel", str(wheel)], env)
    assert given.returncode == 0, given.stderr + given.stdout
    assert "downloading" not in given.stdout
    assert not list(cache.iterdir())
    assert left(home) == sorted(parts(home))
    fetched = run("install.sh", ["--no-build", "--no-udev"], env)
    assert fetched.returncode == 0, fetched.stderr + fetched.stdout
    assert "downloading %s\n" % wheel.as_uri() in fetched.stdout
    assert [path.name for path in cache.iterdir()] == [wheel.name]
    assert (cache / wheel.name).read_bytes() == wheel.read_bytes()
    # A cached file that is not the pinned one is fetched anew.
    (cache / wheel.name).write_bytes(b"cut short")
    renewed = run("install.sh", ["--no-build", "--no-udev"], env)
    assert renewed.returncode == 0, renewed.stderr + renewed.stdout
    assert "downloading %s\n" % wheel.as_uri() in renewed.stdout
    assert (cache / wheel.name).read_bytes() == wheel.read_bytes()


def test_an_app_left_out_takes_the_earlier_one_away(tmp_path):
    home, env, _ = make_fake_home(tmp_path)
    assert run("install.sh", ["--no-build", "--no-udev"], env).returncode == 0
    result = run("install.sh", ["--no-build", "--no-udev", "--without-app"], env)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "removed the desktop app of an earlier installation" in result.stdout
    assert left(home) == []
    assert (home / ".local/bin/oscmix-session").is_file()
    again = run("install.sh", ["--no-build", "--no-udev", "--without-app"], env)
    assert again.returncode == 0, again.stderr + again.stdout
    assert "desktop app of an earlier" not in again.stdout


def test_an_app_that_cannot_be_installed_leaves_the_service_and_no_earlier_app(tmp_path):
    home, env, _ = make_fake_home(tmp_path)
    assert run("install.sh", ["--no-build", "--no-udev"], env).returncode == 0
    other = tmp_path / "other.whl"
    other.write_bytes(b"not the pinned wheel")
    result = run("install.sh", ["--no-build", "--no-udev", "--slint-wheel", str(other)], env)
    assert result.returncode == 1
    assert "cannot install the desktop app" in result.stderr
    assert "the desktop app of the earlier installation was removed" in result.stderr
    assert "--slint-wheel FILE, or leave the app out with --without-app" in result.stderr
    assert "installation complete." in result.stdout
    assert left(home) == []
    assert (home / ".local/bin/oscmix-session").is_file()


def test_a_cache_of_the_users_icons_is_made_anew_where_one_is(tmp_path):
    home, env, log = make_fake_home(tmp_path)
    logged_tools(tmp_path, log)
    hicolor = home / ".local/share/icons/hicolor"
    hicolor.mkdir(parents=True)
    (hicolor / "icon-theme.cache").write_bytes(b"of an earlier release")
    for script in ("install.sh", "uninstall.sh"):
        log.write_text("")
        result = run(script, ["--no-build", "--no-udev"] if script == "install.sh" else [], env)
        assert result.returncode == 0, result.stderr + result.stdout
        assert [line for line in log.read_text().splitlines() if "update" in line] == [
            "gtk-update-icon-cache -q -t -f %s" % hicolor]
        assert "nothing found" not in result.stdout + result.stderr


def test_the_uninstaller_takes_the_app_and_the_cached_wheel_away(tmp_path):
    home, env, _ = make_fake_home(tmp_path)
    assert run("install.sh", ["--no-build", "--no-udev"], env).returncode == 0
    result = run("uninstall.sh", [], env)
    assert result.returncode == 0, result.stderr + result.stdout
    assert left(home) == []
    assert not (home / ".cache/oscmix-desk").exists()
