"""The window and the desktop entry are one application to a desktop: the window says
the entry's name as its application id, before it is there."""

import os
import subprocess
import sys

from support import repo_file

from oscmix_desk_app import startup

ENTRY = repo_file('desktop/oscmix-desk-app.desktop')
#: A toolkit that says what the app asks of it, in order, and ends where the window
#: would be loaded. The real one opens the display, so no test imports it.
TOOLKIT = '''import sys


def set_xdg_app_id(name):
    sys.stderr.write('application id ' + name + '\\n')


def load_file(path):
    sys.exit('the window is loaded')
'''


def test_the_application_id_is_the_desktop_entrys_name():
    assert ENTRY.name == startup.APP_ID + '.desktop'
    lines = ENTRY.read_text().splitlines()
    # X11 tells an application by its window class, Wayland by the id itself.
    assert 'StartupWMClass=' + startup.APP_ID in lines
    assert 'Exec=oscmix-desk-app' in lines
    assert startup.APP_ID == 'oscmix-desk-app'


def test_the_menu_names_the_app_as_its_window_does_and_not_as_rme_s_own():
    # The menu and the window's title are one name. RME and Fireface are
    # trademarks of RME: they describe what the app is for and help a search,
    # but the app's name is the project's.
    lines = ENTRY.read_text().splitlines()
    title = [line.strip() for line in repo_file('src/oscmix_desk_app/ui/app.slint')
             .read_text().splitlines() if line.strip().startswith('title: "oscmix')]
    assert title == ['title: "oscmix-desk";']
    assert 'Name=oscmix-desk' in lines
    assert 'GenericName=Fireface Mixer' in lines
    assert 'Keywords=RME;Fireface;UCX;TotalMix;mixer;audio;routing;' in lines


def test_the_window_says_its_application_id_before_it_is_loaded(tmp_path):
    (tmp_path / 'slint').mkdir()
    (tmp_path / 'slint/__init__.py').write_text(TOOLKIT)
    environment = {name: value for name, value in os.environ.items()
                   if name not in ('DISPLAY', 'SLINT_BACKEND', 'SLINT_TEST_SERVER',
                                   'SLINT_MCP_PORT')}
    started = subprocess.run(
        [sys.executable, str(repo_file('bin/oscmix-desk-app')), '--demo'], cwd=tmp_path,
        env=dict(environment, WAYLAND_DISPLAY='fixture-display', PYTHONPATH=str(tmp_path)),
        capture_output=True, text=True, check=False, timeout=60)
    assert started.stderr == 'application id oscmix-desk-app\nthe window is loaded\n'
    assert started.returncode == 1
