"""Run the GTK mixer or the desktop app before the installed backend in an isolated
GNOME/KDE Wayland or Xfce/X11 session."""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

#: The screen a session gets: room for the app's window as it opens by itself.
SIZE = '1600x1000'


def run(args, env):
    return subprocess.run(args, env=env, capture_output=True, text=True, check=True, timeout=20)


def stop(child):
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)


def session(args):
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    runtime = root / 'runtime'
    runtime.mkdir(mode=0o700)
    wayland = args.desktop != 'xfce'
    name = {'gnome': 'GNOME', 'kde': 'KDE', 'xfce': 'XFCE'}[args.desktop]
    env = dict(os.environ, XDG_RUNTIME_DIR=str(runtime), HOME=str(root / 'home'),
               XDG_CONFIG_HOME=str(root / 'config'), XDG_DATA_HOME=str(root / 'data'),
               XDG_CACHE_HOME=str(root / 'cache'), XDG_CURRENT_DESKTOP=name,
               XDG_SESSION_TYPE='wayland' if wayland else 'x11',
               LIBGL_ALWAYS_SOFTWARE='1', NO_AT_BRIDGE='0',
               # The size of a nested GNOME shell's one monitor.
               MUTTER_DEBUG_DUMMY_MODE_SPECS=SIZE)
    env.pop('WAYLAND_DISPLAY', None)
    env.pop('GDK_BACKEND', None)
    env.pop('SESSION_MANAGER', None)
    for key in ('HOME', 'XDG_CONFIG_HOME', 'XDG_DATA_HOME', 'XDG_CACHE_HOME'):
        Path(env[key]).mkdir(mode=0o700)
    keys = ['DISPLAY', 'HOME', 'XDG_RUNTIME_DIR', 'XDG_CONFIG_HOME',
            'XDG_DATA_HOME', 'XDG_CACHE_HOME', 'XDG_CURRENT_DESKTOP',
            'XDG_SESSION_TYPE']
    # Session startup itself activates services such as xfconfd. They must
    # inherit this session's writable directories from the private bus.
    run(['dbus-update-activation-environment', *keys], env)
    if args.desktop == 'gnome':
        executable = 'gnome-shell'
        command = [executable, '--wayland', '--wayland-display=wayland-test', '--no-x11']
        if '--nested' in run([executable, '--help'], env).stdout:
            command.append('--nested')
    elif args.desktop == 'kde':
        executable = 'kwin_wayland'
        command = [executable, '--x11-display=' + env['DISPLAY'], '--socket=wayland-test',
                   '--width', SIZE.split('x')[0], '--height', SIZE.split('x')[1],
                   '--no-lockscreen', '--no-global-shortcuts']
    else:
        executable = 'xfce4-session'
        command = [executable]
    version = run([executable, '--version'], env).stdout.strip()
    children = []
    with (root / 'session.log').open('w') as log:
        try:
            children.append(subprocess.Popen(command, env=env, stdout=log, stderr=log))
            deadline = time.monotonic() + 30
            while time.monotonic() < deadline:
                if children[0].poll() is not None:
                    raise AssertionError('desktop exited; see ' + str(root / 'session.log'))
                if wayland:
                    ready = (runtime / 'wayland-test').exists()
                else:
                    ready = 'window id #' in run(
                        ['xprop', '-root', '_NET_SUPPORTING_WM_CHECK'], env).stdout
                if ready:
                    break
                time.sleep(0.2)
            else:
                raise AssertionError('desktop startup timed out')
            env['GDK_BACKEND'] = 'wayland' if wayland else 'x11'
            if wayland:
                env['WAYLAND_DISPLAY'] = 'wayland-test'
            keys.append('GDK_BACKEND')
            if wayland:
                keys.append('WAYLAND_DISPLAY')
            run(['dbus-update-activation-environment', *keys], env)
            if args.desktop == 'gnome':
                # A GNOME session begins in its overview, which shows every
                # window small: leave it, as a user does by choosing a window.
                shell = ['gdbus', 'call', '--session', '--dest', 'org.gnome.Shell',
                         '--object-path', '/org/gnome/Shell', '--method']
                deadline = time.monotonic() + 40
                while True:
                    time.sleep(1)
                    subprocess.run([*shell, 'org.freedesktop.DBus.Properties.Set',
                                    'org.gnome.Shell', 'OverviewActive', '<false>'],
                                   env=env, capture_output=True, text=True, timeout=20)
                    said = subprocess.run([*shell, 'org.freedesktop.DBus.Properties.Get',
                                           'org.gnome.Shell', 'OverviewActive'], env=env,
                                          capture_output=True, text=True, timeout=20)
                    if '<false>' in said.stdout:
                        break
                    assert time.monotonic() < deadline, (
                        'the overview stayed: ' + said.stdout + said.stderr)
            if args.desktop == 'kde':
                children.append(subprocess.Popen(['plasmashell', '--no-respawn'],
                    env=dict(env, QT_QPA_PLATFORM='wayland'), stdout=log, stderr=log))
                time.sleep(2)
                assert children[-1].poll() is None, 'Plasma shell failed'
            check = {'gtk': [
                'tests/gtk_control.py', '--backend', '/usr/bin/oscmix',
                '--gtk', '/usr/bin/oscmix-gtk', '--session', '/usr/bin/oscmix-session',
                '--launcher', '/usr/bin/oscmix-launch'],
                     'app': ['tests/package_app_backend.py', '--desktop', args.desktop]}
            result = subprocess.run(
                [sys.executable, *check[args.subject], '--output', str(root / args.subject)],
                env=env, capture_output=True, text=True, timeout=240)
            (root / (args.subject + '-transcript.log')).write_text(
                result.stdout + result.stderr)
            assert result.returncode == 0, result.stdout + result.stderr
            if args.subject == 'app':
                # One screen of the desktop with the app in it goes to the run's
                # log, for whoever reads the run: under a held operation it shows
                # the bar's sentence and the waiting lamp.
                print(moment(result.stdout, 'operation-holds'), flush=True)
        finally:
            for child in reversed(children):
                stop(child)
    report = dict(desktop=name, version=version, command=command, ok=True,
                  rendering='software, nested in Xvfb; a ' + env['XDG_SESSION_TYPE']
                            + ' session',
                  subject=args.subject,
                  outcome=json.loads((root / args.subject / 'result.json').read_text()))
    (root / 'result.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report), flush=True)


def moment(output, name):
    """The app check's record of one moment, the screen's picture in it."""
    for line in output.splitlines():
        if line.startswith('{') and json.loads(line).get('app_backend') == name:
            return line
    raise AssertionError('the check kept no record of ' + name)


def main():
    if not Path('/.dockerenv').is_file() or os.environ.get('OSCMIX_QUALIFY_DESKTOP') != '1':
        raise RuntimeError('requires a disposable container and explicit desktop qualification')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--desktop', choices=['gnome', 'kde', 'xfce'], required=True)
    parser.add_argument('--subject', choices=['gtk', 'app'], required=True,
                        help='what is started in the session and checked there')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        session(args)
    except Exception:
        for transcript in sorted(args.output.glob('*.log')):
            print(str(transcript) + '\n' + transcript.read_text(), file=sys.stderr, flush=True)
        raise


if __name__ == '__main__':
    main()
