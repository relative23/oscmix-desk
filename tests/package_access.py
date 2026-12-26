"""The installed desktop app's window as an assistive tool reads it, for the package
checks.

The app puts its window on the accessibility bus of the session: every
control with its name, its state and what can be done with it, and the
status bar's texts. That reading does not depend on who draws the screen,
so it holds inside a desktop's own compositor too, where a picture of the
screen is the compositor's and not the app's.
"""

import subprocess
import time

import gi

gi.require_version('Atspi', '2.0')
from gi.repository import Atspi, GLib  # noqa: E402

BAR = 'Status bar'


def status(method, *arguments):
    """Ask the switch that says whether an assistive tool is there."""
    return subprocess.run(
        ['gdbus', 'call', '--session', '--dest', 'org.a11y.Bus', '--object-path',
         '/org/a11y/bus', '--method', 'org.freedesktop.DBus.Properties.' + method,
         'org.a11y.Status', *arguments], capture_output=True, text=True)


def enable():
    """Say on the session's bus that an assistive tool is there: a toolkit
    builds its tree only for one, and the user's desktop setting must not
    decide whether a check sees a window. at-spi2-core 2.62 dropped
    ScreenReaderEnabled and answers InvalidArgs for it."""
    for name in ('IsEnabled', 'ScreenReaderEnabled'):
        done = status('Set', name, '<true>')
        if done.returncode and not (name == 'ScreenReaderEnabled'
                                    and 'org.freedesktop.DBus.Error.InvalidArgs' in done.stderr):
            raise subprocess.CalledProcessError(done.returncode, done.args, done.stdout,
                                                done.stderr)
    # at-spi2-core 2.52 and 2.56 (Ubuntu 24.04, Debian 13) keep the switch in
    # the user's settings and say "off" again where they cannot write them;
    # 2.62 keeps it itself.
    kept = status('Get', 'IsEnabled')
    assert kept.stdout.strip() == '(<true>,)', (
        'the accessibility bus did not keep its switch: is ~/.config the user\'s own?',
        kept.stdout, kept.stderr)


def below(item, limit=4000):
    """An entry and everything under it, read anew."""
    pending = [item]
    while pending and limit > 0:
        item = pending.pop()
        if item is None:
            continue
        limit -= 1
        try:
            yield item
            pending.extend(item.get_child_at_index(index)
                           for index in range(item.get_child_count()))
        except GLib.Error:
            continue


def window():
    """The app's window: the one frame of the session that has a status bar.
    None while there is none. An application that has ended may still be
    listed for a moment and answers nothing."""
    desktop = Atspi.get_desktop(0)
    for at in range(desktop.get_child_count()):
        try:
            application = desktop.get_child_at_index(at)
            for frame in children(application):
                frame.clear_cache()
                if any(part.get_name() == BAR for part in children(frame)):
                    return frame
        except GLib.Error:
            continue
    return None


def children(item):
    return [item.get_child_at_index(index) for index in range(item.get_child_count())]


def bar():
    """The status bar's texts from left to right, or None without a window."""
    frame = window()
    if frame is None:
        return None
    try:
        for part in children(frame):
            if part.get_name() == BAR:
                return [text.get_name() for text in children(part)]
    except GLib.Error:
        return None
    return None


def called(name):
    """Everything in the app's window that has this name. An entry that goes
    away while the window is read, as a line of a menu that closes, is
    passed over."""
    found = []
    for item in below(window()):
        try:
            if item.get_name() == name:
                found.append(item)
        except GLib.Error:
            continue
    return found


def named(name):
    """The control of this name in the app's window."""
    found = called(name)
    assert len(found) == 1, (name, len(found), 'window' if window() else 'no window')
    return found[0]


def checked(name):
    states = named(name).get_state_set()
    return states.contains(Atspi.StateType.CHECKED) or states.contains(Atspi.StateType.PRESSED)


def press(name):
    """Do what a control of this name offers, as an assistive tool does it
    for a user: no pointer and no key is involved."""
    item = named(name)
    assert item.get_n_actions() == 1, (name, item.get_n_actions())
    assert item.do_action(0), name


def reads(texts, seconds=60):
    """Wait for the status bar to hold exactly these texts. Says what it
    held on the way, each with the seconds since the wait began."""
    started = time.monotonic()
    seen = []
    while True:
        held = bar()
        if not seen or seen[-1][1] != held:
            seen.append((round(time.monotonic() - started, 1), held))
        if held == texts or time.monotonic() - started >= seconds:
            return seen
        time.sleep(0.25)
