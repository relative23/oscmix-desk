"""An upgrade of a source installation removes the GTK mixer an earlier release put there."""

import pytest
from support import repo_file
from test_install_sh import make_fake_home, run


def former_mixer(home):
    """What a release up to 0.10.2 left of the GTK mixer: the mixer, its
    launcher with a backup, its menu entry with the icon and its settings
    schema."""
    data = home / ".local" / "share"
    files = [home / ".local/bin/oscmix-gtk", home / ".local/bin/oscmix-launch",
             home / ".local/bin/oscmix-launch.bak.20261101-120000",
             data / "applications/oscmix-gtk.desktop",
             data / "icons/hicolor/scalable/apps/oscmix.svg",
             data / "glib-2.0/schemas/oscmix.gschema.xml"]
    for path in files:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("of an earlier release\n")
    return files


TOOLS = ("glib-compile-schemas", "update-desktop-database", "gtk-update-icon-cache")


def logged_tools(tmp_path, log):
    """The three programs that take in a changed folder, as stubs that note
    their call and speak on both streams, as the real ones do of a folder
    they find emptied."""
    for tool in TOOLS:
        stub = tmp_path / "stub-bin" / tool
        stub.write_text('#!/bin/sh\necho "%s $@" >> "%s"\n'
                        'echo "%s: nothing found"\n'
                        'echo "%s: warning" >&2\n' % (tool, log, tool, tool))
        stub.chmod(0o755)


def test_an_upgrade_removes_the_gtk_mixer_of_an_earlier_release(tmp_path):
    home, env, log = make_fake_home(tmp_path)
    logged_tools(tmp_path, log)
    former = former_mixer(home)
    data = home / ".local" / "share"
    kept = [data / "applications/other.desktop", data / "glib-2.0/schemas/other.gschema.xml",
            data / "icons/hicolor/scalable/apps/other.svg", home / ".local/bin/oscmix-gtk-notes"]
    for path in kept:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("not the installer's to remove\n")
    result = run("install.sh", ["--no-build", "--no-udev"], env)
    assert result.returncode == 0, result.stderr + result.stdout
    # The icon is the desktop app's now, which the installation puts in its place.
    icon = data / "icons/hicolor/scalable/apps/oscmix.svg"
    assert not [path for path in former if path.exists() and path != icon]
    assert icon.read_bytes() == repo_file("desktop/oscmix.svg").read_bytes()
    assert all(path.read_text() == "not the installer's to remove\n" for path in kept)
    said = "removed the GTK mixer of an earlier release, its launcher and its menu entry"
    assert result.stdout.count(said) == 1
    calls = [line for line in log.read_text().splitlines() if line.startswith(TOOLS)]
    assert sorted(calls) == ["glib-compile-schemas %s" % (data / "glib-2.0/schemas"),
                             "gtk-update-icon-cache -q -t -f %s" % (data / "icons/hicolor"),
                             "update-desktop-database %s" % (data / "applications")]
    # What the three say is theirs: the installer's own lines stay clean.
    assert "nothing found" not in result.stdout + result.stderr
    assert ": warning" not in result.stdout + result.stderr


def test_an_installation_without_a_former_mixer_says_and_refreshes_nothing(tmp_path):
    _home, env, log = make_fake_home(tmp_path)
    logged_tools(tmp_path, log)
    result = run("install.sh", ["--no-build", "--no-udev"], env)
    assert result.returncode == 0, result.stderr + result.stdout
    assert "GTK mixer" not in result.stdout
    calls = log.read_text()
    assert not [tool for tool in TOOLS if tool in calls]


def test_the_uninstaller_removes_the_former_mixer_and_makes_its_caches_anew(tmp_path):
    home, env, log = make_fake_home(tmp_path)
    logged_tools(tmp_path, log)
    assert run("install.sh", ["--no-build", "--no-udev"], env).returncode == 0
    # A release up to 0.10.2 was installed over it by hand, as a copy from
    # another machine would be: the new installer never saw its mixer.
    former = former_mixer(home)
    data = home / ".local" / "share"
    kept = [data / "applications/other.desktop", data / "icons/hicolor/scalable/apps/other.svg"]
    for path in kept:
        path.write_text("not the uninstaller's to remove\n")
    log.write_text("")
    result = run("uninstall.sh", [], env)
    assert result.returncode == 0, result.stderr + result.stdout
    assert not [path for path in former if path.exists()]
    assert all(path.read_text() == "not the uninstaller's to remove\n" for path in kept)
    calls = [line for line in log.read_text().splitlines() if line.startswith(TOOLS)]
    assert sorted(calls) == ["glib-compile-schemas %s" % (data / "glib-2.0/schemas"),
                             "gtk-update-icon-cache -q -t -f %s" % (data / "icons/hicolor"),
                             "update-desktop-database %s" % (data / "applications")]
    assert "nothing found" not in result.stdout + result.stderr
    assert ": warning" not in result.stdout + result.stderr


def test_the_uninstaller_leaves_the_caches_alone_where_no_mixer_was(tmp_path):
    home, env, log = make_fake_home(tmp_path)
    logged_tools(tmp_path, log)
    assert run("install.sh", ["--no-build", "--no-udev"], env).returncode == 0
    # Folders of the user's own, with nothing of the mixer in them.
    for folder in ("glib-2.0/schemas", "applications", "icons/hicolor"):
        (home / ".local" / "share" / folder).mkdir(parents=True, exist_ok=True)
    log.write_text("")
    result = run("uninstall.sh", [], env)
    assert result.returncode == 0, result.stderr + result.stdout
    assert not [tool for tool in TOOLS if tool in log.read_text()]
    assert "nothing found" not in result.stdout + result.stderr


@pytest.mark.parametrize("left", ["applications/oscmix-gtk.desktop",
                                  "glib-2.0/schemas/oscmix.gschema.xml"])
def test_one_file_of_the_former_mixer_is_enough_for_the_uninstaller(tmp_path, left):
    """An installation someone tidied by hand: one of the two files of the
    mixer alone whose folders have a cache is all that is left of it. Its
    icon is the desktop app's now (test_install_app.py)."""
    home, env, log = make_fake_home(tmp_path)
    logged_tools(tmp_path, log)
    assert run("install.sh", ["--no-build", "--no-udev"], env).returncode == 0
    data = home / ".local" / "share"
    for folder in ("glib-2.0/schemas", "applications", "icons/hicolor"):
        (data / folder).mkdir(parents=True, exist_ok=True)
    (data / left).parent.mkdir(parents=True, exist_ok=True)
    (data / left).write_text("of an earlier release\n")
    log.write_text("")
    result = run("uninstall.sh", [], env)
    assert result.returncode == 0, result.stderr + result.stdout
    assert not (data / left).exists()
    calls = [line.split()[0] for line in log.read_text().splitlines() if line.startswith(TOOLS)]
    assert sorted(calls) == sorted(TOOLS)
