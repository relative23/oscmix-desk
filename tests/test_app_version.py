"""The app says its version and its toolkit's, and opens no window for it."""

import sys
from importlib import metadata

import pytest
from support import repo_file

from oscmix_desk import constants
from oscmix_desk_app import startup
from oscmix_desk_app.__main__ import main as start


def pinned_toolkit():
    """The toolkit's version as requirements-app.txt pins it."""
    (pin,) = [line for line in repo_file('requirements-app.txt').read_text().splitlines()
              if line.startswith('slint==')]
    return pin.removeprefix('slint==')


def test_the_answer_names_the_app_and_the_toolkit_its_files_name(monkeypatch):
    asked = []
    monkeypatch.setattr(startup.metadata, 'version', lambda name: asked.append(name) or '1.19.1b1')
    assert startup.version_text('1.2.3') == 'oscmix-desk-app 1.2.3\nSlint 1.19.1b1'
    assert asked == ['slint']


def test_a_missing_toolkit_is_said_and_not_an_error(monkeypatch):
    def absent(name):
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(startup.metadata, 'version', absent)
    assert startup.version_text('1.2.3') == 'oscmix-desk-app 1.2.3\nSlint not found'


def test_the_command_answers_without_a_display_the_toolkit_or_a_finished_installation(
        tmp_path, monkeypatch, capsys):
    marker = tmp_path / 'app-package-update'
    marker.touch()
    monkeypatch.setattr(startup, 'MAINTENANCE', (str(marker),))
    for name in ('WAYLAND_DISPLAY', 'DISPLAY', 'SLINT_BACKEND'):
        monkeypatch.delenv(name, raising=False)
    try:
        toolkit = metadata.version('slint')
    except metadata.PackageNotFoundError:
        toolkit = 'not found'
    else:
        assert toolkit == pinned_toolkit()
    assert start(['--version']) == 0
    said = capsys.readouterr()
    assert said.out == 'oscmix-desk-app %s\nSlint %s\n' % (constants.__version__, toolkit)
    assert said.err == ''
    # The toolkit picks its display when it is loaded; nothing here loads it.
    assert 'slint' not in sys.modules


@pytest.mark.parametrize('arguments', [['--version', '--demo'], ['--demo', '--version']])
def test_asked_for_its_version_the_app_opens_nothing(arguments, monkeypatch, capsys):
    monkeypatch.setattr('oscmix_desk_app.__main__._example',
                        lambda *_: pytest.fail('opened the example'))
    assert start(arguments) == 0
    assert capsys.readouterr().out.startswith('oscmix-desk-app ')
