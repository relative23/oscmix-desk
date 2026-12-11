"""The app does not start from files a package is replacing, or left half replaced."""

import importlib.machinery
import importlib.util
import sys

import pytest
from support import repo_file

from oscmix_desk_app import startup
from oscmix_desk_app.__main__ import main as start


def test_with_no_marker_the_app_may_start(tmp_path):
    assert startup.maintenance_refusal([str(tmp_path / 'absent'), str(tmp_path / 'none')]) is None


@pytest.mark.parametrize('standing', [0, 1])
def test_a_standing_marker_is_named(tmp_path, standing):
    markers = [str(tmp_path / 'package-update'), str(tmp_path / 'app-package-update')]
    (tmp_path / markers[standing]).touch()
    assert startup.maintenance_refusal(markers) == (
        'the installation is being changed, or a change was left unfinished (%s). '
        'Finish or repair the package, then start the app again.' % markers[standing])


def test_a_marker_that_cannot_be_looked_at_is_no_leave_to_start(tmp_path):
    (tmp_path / 'file').write_text('not a folder')
    assert startup.maintenance_refusal([str(tmp_path / 'file/marker')]) == (
        'cannot tell whether the installation is being changed: Not a directory')


def test_the_markers_are_the_ones_the_packages_set():
    loader = importlib.machinery.SourceFileLoader(
        'guard_markers', str(repo_file('packaging', 'package-guard')))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    guard = importlib.util.module_from_spec(spec)
    loader.exec_module(guard)
    assert (str(guard.FENCE), str(guard.APP_FENCE)) == startup.MAINTENANCE
    assert startup.MAINTENANCE == ('/var/lib/oscmix-desk/package-update',
                                   '/var/lib/oscmix-desk/app-package-update')


@pytest.mark.parametrize('arguments', [[], ['--demo']])
@pytest.mark.parametrize('display', [True, False])
def test_while_a_marker_stands_neither_the_desk_nor_the_example_is_started(
        arguments, display, tmp_path, monkeypatch, capsys):
    marker = tmp_path / 'app-package-update'
    marker.touch()
    monkeypatch.setattr(startup, 'MAINTENANCE', (str(tmp_path / 'package-update'), str(marker)))
    # With a display the marker alone keeps the app from starting; without
    # one the marker is still what is said, the reason that has to go first.
    for name in ('WAYLAND_DISPLAY', 'DISPLAY', 'SLINT_BACKEND'):
        monkeypatch.delenv(name, raising=False)
    if display:
        monkeypatch.setenv('WAYLAND_DISPLAY', 'fixture-display')
    assert start(arguments) == 1
    assert capsys.readouterr().err == (
        'oscmix-desk-app: the installation is being changed, or a change was left unfinished '
        '(%s). Finish or repair the package, then start the app again.\n' % marker)
    assert 'slint' not in sys.modules
