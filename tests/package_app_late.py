"""The installed desktop app's window when its texts change late; run by the package
lifecycle check.

Started as an ordinary user inside ``xvfb-run`` in the disposable
container. What takes its width from a text must follow the text when
it changes after the window is there. With the toolkit's own binary it
did not: its Skia renderer forgets what it measured of the texts before
the window had a surface, and what was laid out from such a measure kept
it, so the status bar cut a later sentence at the first one's width. The
window tests cannot see that: they run the toolkit's development binary,
which draws every picture whole. So the installed app's window is shown
twice on its example desk, with the same texts changed before the window
is there and after it has stood for a while, and both screens must be
the same pixel for pixel.

``window MOMENT`` is the window itself: MOMENT is ``before`` or the file
whose appearance tells the window to change its texts.
"""

import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from package_screen import picture, png, window_line

if not Path('/.dockerenv').is_file() or os.getuid() == 0:
    raise RuntimeError('the window check needs an ordinary user in a disposable container')
#: Where the app's package keeps the app and, in ``vendor``, its toolkit.
INSTALLED = '/usr/lib/oscmix-desk'
NAME = 'oscmix-desk-app'
#: How long a window stands before it is changed or looked at: the first
#: picture of the window check's own runs came up to 1.3 s after the window.
SETTLED = 3.0


def change(board):
    """What the session and a hand change in a moment: the interface's line
    and the kind of data in the status bar, a channel's name, a solo."""
    board.interface = 'Fireface UCX II: a desk operation is setting it, changes wait'
    board.presence = 'waiting'
    board.example = False
    board.unread = True
    board.rename('input', 0, 'Lead vocal')
    board.press('input', 1, 'solo')


class Late:
    """Stands where the session stands in the window: its tick changes the
    texts once, when the file is there."""

    def __init__(self, board, told):
        self._board, self._told = board, told

    def tick(self):
        if self._told is None or not self._told.exists():
            return False
        self._told = None
        change(self._board)
        return True

    def flush(self):
        return None

    def read_again(self):
        return None

    def start_service(self):
        return None


def window(moment):
    sys.path[:0] = [INSTALLED + '/vendor', INSTALLED]
    from oscmix_desk_app import demo, startup

    startup.choose_backend(os.environ)
    from oscmix_desk_app.adapter import MixerWindow

    board = demo.demo_board()
    if moment == 'before':
        change(board)
    told = None if moment == 'before' else Path(moment)
    shown = MixerWindow(board, demo.demo_levels, clock=lambda: 1.0, session=Late(board, told))
    shown.open_at(1440, 900)
    shown.run()


def screens(moment):
    """The screen of a window that has stood for a while, and the screen as
    long after the window was told to change its texts."""
    environment = {key: value for key, value in os.environ.items()
                   if key not in ('WAYLAND_DISPLAY', 'SLINT_BACKEND')}
    app = subprocess.Popen([sys.executable, __file__, 'window', str(moment)], env=environment,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        deadline = time.monotonic() + 90
        while window_line(NAME) is None:
            assert app.poll() is None, ('the window ended before it was there',
                                        app.communicate())
            assert time.monotonic() < deadline, 'no window within 90 s'
            time.sleep(0.25)
        time.sleep(SETTLED)
        first = picture()
        if moment != 'before':
            moment.touch()
        time.sleep(SETTLED)
        second = picture()
        assert app.poll() is None, ('the window ended by itself', app.communicate())
    finally:
        app.kill()
        app.communicate(timeout=30)
    return first, second


def told(name, screen):
    data = png(*screen)
    return {'app_late_texts': name, 'png_sha256': hashlib.sha256(data).hexdigest(),
            'png_base64': base64.b64encode(data).decode()}


def differing(one, other):
    """How many pixels of two screens differ, and the box around them."""
    width, height, rows = one
    places = [(x, y) for y in range(height) if rows[y] != other[2][y]
              for x in range(width) if rows[y][x * 3:x * 3 + 3] != other[2][y][x * 3:x * 3 + 3]]
    box = [min(x for x, _ in places), min(y for _, y in places),
           max(x for x, _ in places), max(y for _, y in places)] if places else None
    return len(places), box


if sys.argv[1:2] == ['window']:
    window(sys.argv[2])
    raise SystemExit(0)
_, before = screens('before')
with tempfile.TemporaryDirectory() as folder:
    plain, late = screens(Path(folder, 'change'))
count, box = differing(before, late)
changed, _ = differing(plain, late)
print(json.dumps({'app_late_texts': 'compared', 'pixels_that_differ': count, 'box': box,
                  'pixels_the_change_moved': changed}), flush=True)
if count or not changed:
    print(json.dumps(told('changed before the window', before)), flush=True)
    print(json.dumps(told('changed in the window', late)), flush=True)
# The texts did change on the screen: two windows that both ignored them
# would be the same as well.
assert changed > 1000, changed
assert count == 0, ('texts that change in the window are not drawn as texts the window '
                    'starts with: %d pixels differ in the box %s' % (count, box))
print('INSTALLED APP: TEXTS THAT CHANGE IN THE WINDOW ARE LAID OUT AS TEXTS IT STARTS WITH')
