"""The installed desktop app before the installed backend, with simulated MIDI; run by
the package lifecycle check.

Started as an ordinary user inside ``xvfb-run`` in the disposable
container. The app is started by its own command and finds the backend as
a user's app does: by the desk's configuration, the process table and the
control socket. No ALSA, USB or PCM is opened; what the app and the desk's
command line send is read where the interface would receive it. The window
is read as an assistive tool reads it (``package_access``) and by the
colour of the lamp in its status bar. With ``--desktop`` the check runs
inside a desktop session: the app must have taken the session's kind of
display, and the lamp is looked for anywhere on the screen, which the
desktop's compositor draws.

- The app connects, asks the interface for its state and writes nothing
  else. Its window is there, and its status bar names the interface as
  read, the lamp in the colour of a read interface.
- Two profiles applied by the installed command line go through one after
  the other while the app is connected. The app sends nothing of its own
  after them and shows the interface read again.
- When the backend ends in the middle of an operation the command line
  says so and keeps its mark. A backend that takes its place is found by
  the app itself, which asks for the state and writes nothing else.
- Of an app started while an operation holds the interface nothing
  reaches the interface before the operation is over; then it shows the
  interface read. While a later operation holds the interface the bar
  says so, the lamp in the colour of waiting. A key pressed in the window
  meanwhile is lit at once and reaches the interface, once, when the
  operation has ended.

Whether the app itself asks for the state after an operation cannot be
told here: the backend asks at the end of every operation. The test of
the app's line holds that before a scripted connection
(``tests/test_app_link.py``).
"""

import argparse
import base64
import hashlib
import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

import package_access as access
from control_peer import BEGIN, BUSY, SimulatedMidi, lease, wait_for
from package_screen import picture, png, window_line
from support import control_owner, fake_proc

if not Path('/.dockerenv').is_file() or os.getuid() == 0:
    raise RuntimeError('the check needs an ordinary user in a disposable container')
NAME = 'oscmix-desk-app'
#: The word that asks the interface for its state.
ASK = (0x3e04, 0x67cd)
#: The volume of the outputs 5 and 7 in tenths of a decibel, as the two
#: profiles set them, and the interface's report of its sample rate (96 kHz).
OUTPUT_5, OUTPUT_7, RATE = 0x600, 0x680, (0x3065, 5)
MINUS_30, MINUS_20 = 0xfed4, 0xff38
#: The status bar's lamp before a read interface and before one the app
#: waits for (Theme.ok, Theme.warn). The lamp has 26 pixels of its colour.
READY, WAITING, LAMP = bytes((0x57, 0xc9, 0x8f)), bytes((0xf2, 0xc1, 0x4e)), 16
#: How long a command may take to start and reach the interface.
START = 20
#: The status bar's texts from left to right (the interface, the state, a
#: tag): of an interface the app has read (with the rate the interface said,
#: and without one), of one it is reading, of one a desk operation holds.
INTERFACE = 'Fireface UCX II'
RATED = [INTERFACE + ' ' + chr(0xb7) + ' 96 kHz', 'Ready']
READ = [INTERFACE, 'Ready']
READING = [INTERFACE + ': reading its state', '', 'Not read yet']
HELD = [INTERFACE + ': a desk operation is setting it, changes wait', '']
#: The second input's mute, the key the check presses.
KEY, MUTE_2 = 'Mic 2 mute', 0x40


class Surroundings:
    """What the app and the command line see of the machine: a desk with two
    profiles, an interface in the process table and the backend that holds
    its control socket."""

    def __init__(self, root, backend, desktop=None):
        self.root, self.backend = root, backend
        shared = root / 's'
        shared.mkdir(parents=True)
        self.endpoint = shared / '2a39-3fd9-00000000.control'
        self.config = root / 'routing.conf'
        self.config.write_text('[device]\nserial=00000000\n[output:5]\nvolume=-33\n')
        (root / 'profiles').mkdir()
        for name, channel, value in (('a', 5, -30), ('b', 7, -20)):
            (root / 'profiles' / (name + '.conf')).write_text(
                '[output:%d]\nvolume=%d\n' % (channel, value))
        self.marker = root / 'active-profile'
        self.marker.write_text('previous\n')
        usb = root / 'sysfs/1-1'
        usb.mkdir(parents=True)
        (usb / 'idVendor').write_text('2a39\n')
        (usb / 'idProduct').write_text('3fd9\n')
        guard = root / 'bin'
        guard.mkdir()
        (guard / 'systemctl').write_text('#!/bin/sh\nexit 1\n')
        (guard / 'systemctl').chmod(0o755)
        self.proc = fake_proc(root / 'proc', boxes=[(24, '00000000')])
        self.environment = dict(
            os.environ, OSCMIX_LOCK_DIR=str(shared), OSCMIX_SYSFS_USB=str(usb.parent),
            OSCMIX_SYSTEM_CONFIG=str(root / 'absent'), OSCMIX_CONFIG=str(self.config),
            OSCMIX_SEQ_DEV=str(root / 'no-sequencer'), OSCMIX_NO_NOTIFY='1',
            OSCMIX_PROC_ROOT=str(self.proc), PATH=str(guard) + ':/usr/bin:/bin',
            HOME=str(root / 'home'), XDG_CONFIG_HOME=str(root / 'config'),
            XDG_STATE_HOME=str(root / 'state'))
        # Outside a desktop session the screen is an X server's alone.
        for name in ('SLINT_BACKEND', 'NOTIFY_SOCKET',
                     *(() if desktop else ('WAYLAND_DISPLAY',))):
            self.environment.pop(name, None)
        for name in ('home', 'config', 'state'):
            (root / name).mkdir(mode=0o700)
        self.holder = None
        self.logs = []

    def interface(self):
        """A backend at the desk's control socket, shown in the process table
        in the place of the one before."""
        midi = SimulatedMidi(self.backend, self.endpoint)
        if self.holder is not None:
            for pid in (self.holder, self.holder + 1):
                shutil.rmtree(self.proc / str(pid))
        self.holder = midi.child.pid
        control_owner(self.proc, self.endpoint, self.holder, 24)
        return midi

    def started(self, name, command):
        handle = (self.root / (name + '.log')).open('w+')
        child = subprocess.Popen([str(word) for word in command], env=self.environment,
                                 stdout=handle, stderr=subprocess.STDOUT)
        self.logs.append((child, handle))
        return child, handle

    def end(self):
        for child, handle in self.logs:
            if child.poll() is None:
                child.kill()
            child.wait(timeout=5)
            handle.close()


def said(item, code=0):
    """What a command printed, once it ended with the expected code."""
    child, handle = item
    actual = child.wait(timeout=20)
    handle.flush()
    handle.seek(0)
    output = handle.read()
    assert actual == code, (actual, output)
    return output


def asked(midi):
    return midi.registers().count(ASK)


def set_volumes(midi):
    return [(register, value) for register, value in midi.registers()
            if register in (OUTPUT_5, OUTPUT_7)]


def answering(midi, predicate, *registers, timeout=25):
    """Let the interface report until something has happened: an operation
    reads back what it wrote, and the app's question may fall anywhere."""
    following = [0.]

    def answered():
        now = time.monotonic()
        if now >= following[0]:
            midi.inject(*registers)
            following[0] = now + .1
        return predicate()

    wait_for(answered, timeout=timeout)


def lamp(rows, colour, anywhere=False):
    """How many pixels at the left end of the status bar have this colour,
    or anywhere on the screen: nothing else in the window has it."""
    if anywhere:
        return sum(row[x:x + 3] == colour for row in rows for x in range(0, len(row), 3))
    return sum(row[x * 3:x * 3 + 3] == colour for row in rows[-24:] for x in range(24))


def shows(args, name, texts, colour, patience=60):
    """Wait for the app's window to say these texts in its status bar and
    for its lamp in this colour; the screen is kept in the log either way.
    An app that starts may take its time; a window that stands must follow
    at once, and a held operation ends by itself after 90 s."""
    seen = access.reads(texts, patience)
    inside = args.desktop is not None
    deadline = time.monotonic() + min(patience, 30)
    while True:
        width, height, rows = picture()
        counts = {'ready': lamp(rows, READY, inside), 'waiting': lamp(rows, WAITING, inside)}
        other = 'waiting' if colour is READY else 'ready'
        lit = counts[other] == 0 and counts['ready'] + counts['waiting'] >= LAMP
        if lit or time.monotonic() >= deadline:
            break
        time.sleep(0.5)
    data = png(width, height, rows)
    (args.output / (name + '.png')).write_bytes(data)
    print(json.dumps(dict(counts, app_backend=name, bar=seen, line=window_line(NAME),
                          png_sha256=hashlib.sha256(data).hexdigest(),
                          png_base64=base64.b64encode(data).decode())), flush=True)
    assert seen[-1][1] == texts, (name, seen)
    assert lit, (name, counts)


def display(args):
    """The kind of display the app's window is on: an X server's when the
    X server lists a window of the app, a Wayland compositor's when the
    window is there for an assistive tool and the X server knows none.
    Inside a desktop it must be the session's kind."""
    assert access.window() is not None
    kind = 'x11' if window_line(NAME) is not None else 'wayland'
    assert kind == (os.environ['XDG_SESSION_TYPE'] if args.desktop else 'x11'), kind
    return kind


def words(midi, register):
    return [value for at, value in midi.registers() if at == register]


def exercise(args):
    there = Surroundings(args.output, args.backend.resolve(), args.desktop)
    profile = [str(args.session.resolve()), '--config', str(there.config), '--profile']
    result = {}
    # Inside a desktop the window opens as it does for a user, at its own size.
    size = [] if args.desktop else ['--size', '1440x900']
    midi = there.interface()
    observer = midi.connect()
    try:
        app, _ = there.started('app-first', [args.app.resolve(), *size])
        wait_for(lambda: ASK in midi.registers(), timeout=30)
        midi.inject((OUTPUT_5, -330), RATE)
        # The app takes an interface for read once its answer has ended.
        shows(args, 'connected', RATED, READY)
        result['display'] = display(args)
        assert midi.registers() == [ASK], midi.registers()
        result['app_alone'] = 'asked for the state; wrote nothing else; lamp of a read interface'

        first = there.started('profile-a', [*profile, 'a'])
        wait_for(lambda: (OUTPUT_5, MINUS_30) in midi.registers(), timeout=START)
        second = there.started('profile-b', [*profile, 'b'])
        assert observer.request(BEGIN)[2] == BUSY
        # The acknowledged write alone publishes no verified profile.
        assert first[0].poll() is None
        assert second[0].poll() is None
        assert there.marker.read_text() == 'previous\n'
        assert (OUTPUT_7, MINUS_20) not in midi.registers()
        answering(midi, lambda: first[0].poll() is not None, (OUTPUT_5, -300))
        assert "applied 'a' and verified it at the device" in said(first)
        assert there.marker.read_text() == 'a\n'
        wait_for(lambda: (OUTPUT_7, MINUS_20) in midi.registers(), timeout=START)
        answering(midi, lambda: second[0].poll() is not None, (OUTPUT_7, -200))
        assert "applied 'b' and verified it at the device" in said(second)
        assert there.marker.read_text() == 'b\n'
        assert set_volumes(midi) == [(OUTPUT_5, MINUS_30), (OUTPUT_7, MINUS_20)]
        # The app adds nothing of its own to what the operations left.
        until = time.monotonic() + 2
        answering(midi, lambda: time.monotonic() >= until,
                  (OUTPUT_5, -300), (OUTPUT_7, -200), RATE)
        assert set(midi.registers()) <= {ASK, (OUTPUT_5, MINUS_30), (OUTPUT_7, MINUS_20)}
        assert set_volumes(midi) == [(OUTPUT_5, MINUS_30), (OUTPUT_7, MINUS_20)]
        shows(args, 'after-two-profiles', RATED, READY)
        assert app.poll() is None
        result['two_profiles'] = ('applied one after the other and verified by the '
                                  "interface's reports; the app sent nothing of its own")

        lost = there.started('profile-lost', [*profile, 'a'])
        wait_for(lambda: midi.registers().count((OUTPUT_5, MINUS_30)) == 2, timeout=START)
        midi.child.terminate()
        midi.child.wait(timeout=3)
        assert 'backend operation did not finish' in said(lost, code=4)
        assert there.marker.read_text() == 'b\n'
        assert app.poll() is None
        observer.close()
        midi.close()

        midi = there.interface()
        observer = midi.connect()
        wait_for(lambda: ASK in midi.registers(), timeout=START)
        time.sleep(1.5)
        assert midi.registers() == [ASK], midi.registers()
        assert app.poll() is None
        result['another_backend'] = ('the command line kept its mark; the app found the new '
                                     'backend itself, asked for the state and wrote nothing')
        app.send_signal(signal.SIGTERM)
        assert app.wait(timeout=20) == 0, app.returncode
        assert midi.registers() == [ASK], midi.registers()

        # The other order: the operation holds the interface when the app starts.
        first = there.started('profile-first', [*profile, 'a'])
        wait_for(lambda: (OUTPUT_5, MINUS_30) in midi.registers(), timeout=START)
        app, _ = there.started('app-second', [args.app.resolve(), *size])
        shows(args, 'waiting', READING, WAITING)
        assert asked(midi) == 1, midi.registers()
        answering(midi, lambda: first[0].poll() is not None, (OUTPUT_5, -300))
        assert "applied 'a' and verified it at the device" in said(first)
        shows(args, 'read-after-the-operation', READ, READY)
        # An interface that was read is waited for only while an operation holds
        # it, and a key pressed meanwhile reaches it afterwards, once.
        assert access.checked(KEY) is False
        with lease(observer):
            shows(args, 'operation-holds', HELD, WAITING, patience=15)
            access.press(KEY)
            wait_for(lambda: access.checked(KEY), timeout=START)
            time.sleep(1)
            assert words(midi, MUTE_2) == [], midi.registers()
        wait_for(lambda: words(midi, MUTE_2), timeout=START)
        shows(args, 'operation-over', READ, READY)
        time.sleep(1)
        assert words(midi, MUTE_2) == [1], midi.registers()
        assert access.checked(KEY) is True
        assert set(midi.registers()) <= {ASK, (OUTPUT_5, MINUS_30), (MUTE_2, 1)}
        assert set_volumes(midi) == [(OUTPUT_5, MINUS_30)]
        app.send_signal(signal.SIGTERM)
        assert app.wait(timeout=20) == 0, app.returncode
        result['operation_first'] = ('nothing of the app reached the interface before the '
                                     'operation was over; the bar waited only while an '
                                     'operation held the interface, and a key pressed '
                                     'meanwhile reached it afterwards, once')
    except BaseException:
        print(json.dumps({'app_backend': 'failed', 'registers': midi.registers(),
                          'backend_log': midi.log()[-3000:]}), flush=True)
        for child, handle in there.logs:
            handle.flush()
            handle.seek(0)
            print(json.dumps({'app_backend': 'log', 'command': child.args[:4],
                              'exit': child.poll(), 'output': handle.read()[-3000:]}),
                  flush=True)
        raise
    finally:
        there.end()
        observer.close()
        midi.close()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', type=Path, default=Path('/usr/bin/oscmix'))
    parser.add_argument('--app', type=Path, default=Path('/usr/bin/oscmix-desk-app'))
    parser.add_argument('--session', type=Path, default=Path('/usr/bin/oscmix-session'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--desktop', help="the desktop session the check runs in: its "
                                          "compositor draws the screen, so the window is "
                                          "read by the accessibility bus alone")
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    access.enable()
    result = exercise(args)
    result.update(ok=True, backend=str(args.backend.resolve()), app=str(args.app.resolve()),
                  session=str(args.session.resolve()),
                  transport='ODK1 with simulated MIDI; no ALSA, USB or PCM')
    (args.output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result), flush=True)
    print('INSTALLED APP AND COMMAND LINE BEFORE THE INSTALLED BACKEND: ONE AFTER THE OTHER, '
          'NOTHING REPLAYED')


if __name__ == '__main__':
    main()
