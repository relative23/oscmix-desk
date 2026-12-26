"""The installed desktop app's About window opens the project's addresses; run by the
package lifecycle check.

Started as an ordinary user inside ``xvfb-run`` in the disposable
container. The window tests draw with the toolkit's testing backend,
which only notes an address; here the installed app hands it to a
browser, as the desktop names it (``BROWSER``): a script that writes down
what it was given. No network is needed or there. Without any browser the
window must say so. The window is read and its controls are pressed as an
assistive tool does it (``package_access``).
"""

import json
import os
import signal
import subprocess
import tempfile
import time
from pathlib import Path

import package_access as access

if not Path('/.dockerenv').is_file() or os.getuid() == 0:
    raise RuntimeError('the check needs an ordinary user in a disposable container')
PAGE = 'https://github.com/relative23/oscmix-desk'
SUPPORT = 'https://github.com/relative23/oscmix-desk/issues'
LINKS = {'GitHub: github.com/relative23/oscmix-desk': PAGE,
         'Support: github.com/relative23/oscmix-desk/issues': SUPPORT}


def wait(what, answer, seconds=60):
    deadline = time.monotonic() + seconds
    while not (found := answer()):
        assert time.monotonic() < deadline, what
        time.sleep(0.25)
    return found


def press(name):
    """Press a control once it is there: an open menu and a window come a
    moment after the press that asked for them."""
    wait('no control named ' + name, lambda: access.called(name))
    access.press(name)


def visit(browser):
    """Open the About window of an app with this browser and press both
    addresses. Returned is what the status bar said after each press."""
    environment = {key: value for key, value in os.environ.items()
                   if key not in ('WAYLAND_DISPLAY', 'SLINT_BACKEND')}
    app = subprocess.Popen(['/usr/bin/oscmix-desk-app', '--demo'],
                           env=environment | browser, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True)
    try:
        wait('no window of the app within 90 s', access.window, 90)
        press('Help menu')
        press('Help menu: About oscmix-desk')
        said = []
        for link, address in LINKS.items():
            press(link)
            said.append(wait('the status bar says nothing of ' + address, lambda address=address: [
                text for text in access.bar() or () if address in text.split()]))
        app.send_signal(signal.SIGTERM)
        output, errors = app.communicate(timeout=30)
    except AssertionError as failed:
        raise AssertionError(*failed.args, 'the app %s' % (
            'runs' if app.poll() is None else 'ended with %d' % app.returncode)) from failed
    finally:
        app.kill()
        app.communicate(timeout=30)
    # The example runs until its window is closed: the request ends the process.
    ended = (app.returncode, output, errors)
    assert ended[:2] == (-signal.SIGTERM, ''), ended
    # Without a graphics card the system's EGL notes that on stderr; a fault
    # in what a press starts shows there too, and only there.
    assert 'Traceback' not in errors, ended
    return said


access.enable()
with tempfile.TemporaryDirectory() as folder:
    given = Path(folder, 'given')
    browser = Path(folder, 'browser')
    browser.write_text('#!/bin/sh\nprintf "%%s\\n" "$#" "$@" >> %s\n' % given)
    browser.chmod(0o755)
    said = visit({'BROWSER': str(browser)})
    assert said == [['Opening %s in the browser' % PAGE],
                    ['Opening %s in the browser' % SUPPORT]], said
    lines = wait('the browser was not given both addresses', lambda: given.is_file() and (
        len(found := given.read_text().splitlines()) == 4 and found))
    assert lines == ['1', PAGE, '1', SUPPORT], lines
    # A desktop without a browser: no program of that kind is in reach.
    empty = Path(folder, 'empty')
    empty.mkdir()
    (empty / 'python3').symlink_to('/usr/bin/python3')
    nothing = visit({'BROWSER': '', 'PATH': str(empty)})
    assert nothing == [['No browser was found to open ' + PAGE],
                       ['No browser was found to open ' + SUPPORT]], nothing
print(json.dumps({'app_about': 'passed', 'opened': lines[1::2]}), flush=True)
