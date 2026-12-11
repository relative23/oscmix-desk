"""An upgrade of a source installation removes the GTK mixer an earlier release put there."""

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
    assert not [path for path in former if path.exists()]
    assert all(path.read_text() == "not the installer's to remove\n" for path in kept)
    said = "removed the GTK mixer of an earlier release, its launcher and its menu entry"
    assert result.stdout.count(said) == 1
    calls = [line for line in log.read_text().splitlines() if line.startswith(TOOLS)]
    assert sorted(calls) == ["glib-compile-schemas %s" % (data / "glib-2.0/schemas"),
                             "gtk-update-icon-cache -q -t %s" % (data / "icons/hicolor"),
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
