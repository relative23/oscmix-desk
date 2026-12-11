"""Actual core, GTK and app package transitions; run only in a disposable CI container."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

if not Path('/.dockerenv').is_file() or os.getuid() != 0:
    raise RuntimeError('package lifecycle checks require a disposable root container')
kind = sys.argv[1]
FENCE = Path('/var/lib/oscmix-desk/package-update')
GTK_FENCE = FENCE.with_name('gtk-package-update')
APP_FENCE = FENCE.with_name('app-package-update')
ICON = 'usr/share/icons/hicolor/scalable/apps/oscmix.svg'


def run(args, expected=0, timeout=120):
    result = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
    item = dict(command=[str(arg) for arg in args], exit=result.returncode,
                stdout=result.stdout, stderr=result.stderr)
    print(json.dumps(item), flush=True)
    if expected is not None:
        assert result.returncode == expected, item
    return result


def artifact(directory, component='core'):
    suffix = {'deb': '*.deb', 'rpm': '*.rpm', 'arch': '*.pkg.tar.zst'}[kind]
    paths = [path for path in Path('/work/build/qualification', directory).glob(suffix)
             if json.loads(path.with_suffix(path.suffix + '.json').read_text())
             .get('component', 'core') == component]
    assert len(paths) == 1, paths
    return paths[0]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


# The packages under test are unsigned build artifacts; signing happens only in the
# repository layer, whose own qualification installs them signed. RPM 6.1 (Fedora 45)
# defaults to _pkgverify_level all, so ask for what Fedora 44 required: digests.
RPM_INSTALL = ['rpm', '--define', '_pkgverify_level digest', '-Uvh', '--oldpackage',
               '--replacepkgs']


def install(*paths, expected=0):
    command = {'deb': ['dpkg', '-i'], 'rpm': RPM_INSTALL,
               'arch': ['pacman', '-U', '--noconfirm']}[kind]
    return run(command + [str(path) for path in paths], expected)


def remove(*names, expected=0):
    command = {'deb': ['dpkg', '--purge'], 'rpm': ['rpm', '-e'],
               'arch': ['pacman', '-R', '--noconfirm']}[kind]
    return run(command + list(names), expected)


def installed_revision(gtk=False):
    name = 'gtk-package.json' if gtk else 'package.json'
    return json.loads(Path('/usr/share/oscmix-desk', name).read_text())['package_revision']


def app_revision():
    return json.loads(Path('/usr/share/oscmix-desk/app-package.json').read_text())[
        'package_revision']


def busy_as(name):
    """A process that a package guard takes for the program of this name."""
    helper = Path(tempfile.mkdtemp(prefix='oscmix-lifecycle-')) / name
    helper.write_text('#!/usr/bin/python3\nimport time\ntime.sleep(120)\n')
    helper.chmod(0o755)
    process = subprocess.Popen([str(helper)])
    time.sleep(0.2)
    return process


def cli():
    version = json.loads(Path('/usr/share/oscmix-desk/package.json').read_text())['version']
    assert run(['/usr/bin/oscmix-session', '--version']).stdout.strip() == version


def payload(package):
    return json.loads(package.with_suffix(package.suffix + '.json').read_text())['payload']


def desktop_sessions(subject):
    """The mixer or the app in a GNOME, a KDE and an Xfce session, where the
    image has them."""
    if 'VERSION_ID="24.04"' not in Path('/etc/os-release').read_text():
        return
    # A nested shell still needs a system bus, even though this disposable
    # container has no systemd service manager or hardware devices.
    if not Path('/run/dbus/pid').exists():
        Path('/run/dbus').mkdir(exist_ok=True)
        run(['dbus-daemon', '--system', '--fork'])
    with Path('/work/build/qualification/logind-%s.log' % subject).open('w') as log:
        logind = subprocess.Popen(['/usr/lib/systemd/systemd-logind'], stdout=log, stderr=log)
        try:
            for _attempt in range(50):
                bus = subprocess.run(['busctl', '--system', 'list', '--no-pager'],
                                     capture_output=True, text=True, check=True, timeout=5)
                if any(line.startswith('org.freedesktop.login1 ') and
                       line.split()[1] == str(logind.pid) for line in bus.stdout.splitlines()):
                    break
                assert logind.poll() is None, 'container logind exited'
                time.sleep(0.1)
            else:
                raise AssertionError('container logind did not acquire its bus name')
            for desktop in ('gnome', 'kde', 'xfce'):
                run(['runuser', '-u', 'tester', '--', 'env', 'OSCMIX_QUALIFY_DESKTOP=1',
                     'xvfb-run', '-a', '-s', '-screen 0 1600x1000x24', 'dbus-run-session',
                     '--', '/usr/bin/python3', 'tests/desktop_session.py',
                     '--desktop', desktop, '--subject', subject, '--output',
                     '/work/build/qualification/desktop-%s-%s' % (subject, desktop)],
                    timeout=330)
        finally:
            logind.terminate()
            logind.wait(timeout=10)


def verify_files(package):
    for relative, digest in payload(package).items():
        path = Path('/') / relative
        if relative.startswith('usr/share/doc/') and not path.exists():
            print(json.dumps({'optional_docs_excluded_by_container_policy': relative}), flush=True)
            continue
        assert sha(path) == digest, relative


previous = artifact('previous')
first, repeated, second = [artifact(name) for name in ('package', 'repeated', 'upgraded')]
gtk, gtk_repeated, gtk_second = [artifact(name, 'gtk')
                                for name in ('package', 'repeated', 'upgraded')]
assert not payload(first).keys() & payload(gtk).keys(), 'core and GTK own the same file'
# The app's package is built beside the folders the repositories are made of,
# each time with the service's package it needs: that one is the same file.
app, app_repeated, app_second = [artifact('app/' + name, 'app')
                                for name in ('package', 'repeated', 'upgraded')]
for name, service in (('package', first), ('repeated', repeated), ('upgraded', second)):
    assert sha(artifact('app/' + name)) == sha(service), name
    assert not [path for path in Path('/work/build/qualification', name).iterdir()
                if path.name.startswith('oscmix-desk-app')], name
assert not payload(first).keys() & payload(app).keys(), 'core and app own the same file'
# The app's package takes the companion's place: the application's icon is in both.
assert payload(gtk).keys() & payload(app).keys() == {ICON}
build_pairs = [(first, repeated), (gtk, gtk_repeated), (app, app_repeated)]
if kind != 'arch':
    client_first, client_repeated, client_second = [artifact(name, 'repository')
                                                   for name in ('package', 'repeated', 'upgraded')]
    assert not payload(client_first).keys() & (payload(first).keys() | payload(gtk).keys())
    build_pairs.append((client_first, client_repeated))
for a, b in build_pairs:
    equal = sha(a) == sha(b)
    print(json.dumps(dict(reproducible=equal, artifact=a.name,
                          first=sha(a), repeated=sha(b))), flush=True)
    assert equal, 'independent builds were not byte-identical'

config = Path('/home/tester/.config/oscmix')
(config / 'profiles').mkdir(parents=True, exist_ok=True)
# As in a real home, the folder of the user's settings is the user's own: a
# desktop's settings service writes there for the user's session.
shutil.chown(config.parent, 'tester')
preserved = {config / 'routing.conf': '# custom routing\n',
             config / 'profiles/tracking.conf': '# custom profile\n',
             config / 'active-profile': 'tracking\n'}
for path, content in preserved.items():
    path.write_text(content)
install(previous)
verify_files(previous)
cli()
# cli() ran as root and left bytecode of its own; only the package's counts.
cache = Path('/usr/lib/oscmix-desk/oscmix_desk/__pycache__')
shutil.rmtree(cache, ignore_errors=True)
install(first)
verify_files(first)
if kind == 'deb':
    # py3compile without the private directory compiled nothing (0.8.0).
    assert any(cache.glob('*.pyc')), 'the package did not byte-compile its runtime'
cli()
assert not Path('/usr/bin/oscmix-gtk').exists()
assert not (config / 'service-allowed').exists()
run(['runuser', '-u', 'tester', '--', '/opt/qa/bin/python', 'tests/package_migration.py'])
install(gtk)
verify_files(gtk)
verify_files(first)
assert installed_revision() == 1
assert not FENCE.exists()
assert not GTK_FENCE.exists()
# dpkg can unpack before checking Depends: the GTK fence must then stay
# until a matching package is successfully configured.
rejected = install(gtk_second, expected=None)
assert rejected.returncode != 0
install(gtk)
assert not GTK_FENCE.exists()
remove('oscmix-desk-gtk')
assert not Path('/usr/bin/oscmix-gtk').exists()
assert not Path('/usr/share/glib-2.0/schemas/oscmix.gschema.xml').exists()
verify_files(first)
install(gtk)
run(['runuser', '-u', 'tester', '--', 'env', 'OSCMIX_QUALIFY_DESKTOP=1', 'GDK_BACKEND=x11',
     'XDG_CURRENT_DESKTOP=Xvfb', 'xvfb-run', '-a', 'dbus-run-session', '--',
     '/usr/bin/python3', 'tests/gtk_control.py', '--backend', '/usr/bin/oscmix',
     '--gtk', '/usr/bin/oscmix-gtk', '--session', '/usr/bin/oscmix-session',
     '--launcher', '/usr/bin/oscmix-launch',
     '--output', '/work/build/qualification/desktop'], timeout=180)
desktop_sessions('gtk')
preserved[config / 'service-allowed'] = 'activation opt-in fixture\n'
(config / 'service-allowed').write_text(preserved[config / 'service-allowed'])
helper = Path(tempfile.mkdtemp(prefix='oscmix-lifecycle-')) / 'oscmix-gtk'
helper.write_text('#!/usr/bin/python3\nimport time\ntime.sleep(60)\n')
helper.chmod(0o755)
busy = subprocess.Popen([str(helper)])
try:
    time.sleep(0.2)
    refusal = install(second, gtk_second, expected=None)
    assert refusal.returncode != 0
    assert 'still running PIDs' in refusal.stderr + refusal.stdout
    assert installed_revision() == 1
    assert installed_revision(True) == 1
    refused_remove = remove('oscmix-desk-gtk', expected=None)
    assert refused_remove.returncode != 0
finally:
    busy.terminate()
    busy.wait(timeout=5)
install(second, gtk_second)
verify_files(second)
verify_files(gtk_second)
assert installed_revision() == 2
assert installed_revision(True) == 2
cli()
assert not FENCE.exists()
assert not GTK_FENCE.exists()
FENCE.touch()
GTK_FENCE.touch()
install(gtk_second)
assert FENCE.exists(), 'GTK repair cleared the incomplete core transaction'
assert not GTK_FENCE.exists()
install(second)
assert not FENCE.exists()
install(first, gtk)
assert installed_revision() == 1
assert installed_revision(True) == 1
cli()
remove('oscmix-desk-gtk')
install(previous)
verify_files(previous)
cli()
assert all(path.read_text() == content for path, content in preserved.items())
install(first, gtk)
verify_files(first)
verify_files(gtk)
remove('oscmix-desk-gtk')
# The desktop app's package, beside the exactly matching service.
install(app)
verify_files(app)
verify_files(first)
assert app_revision() == 1
assert not APP_FENCE.exists()
# As with the companion: a package unpacked before its Depends are checked
# keeps its fence until a matching one is configured.
rejected = install(app_second, expected=None)
assert rejected.returncode != 0
if kind == 'deb':
    # Unpacked beside a service of another version: the app does not start.
    assert APP_FENCE.exists()
    unfinished = run(['runuser', '-u', 'tester', '--', '/usr/bin/oscmix-desk-app', '--demo'],
                     expected=1)
    assert str(APP_FENCE) in unfinished.stderr
install(app)
assert not APP_FENCE.exists()
run(['runuser', '-u', 'tester', '--', 'env', 'HOME=/home/tester', 'xvfb-run', '-a', '-s',
     '-screen 0 1440x900x24', 'dbus-run-session', '--', '/usr/bin/python3',
     'tests/package_app_window.py', kind], timeout=420)
# A text that changes while the window stands is laid out as one it starts with.
run(['runuser', '-u', 'tester', '--', 'env', 'HOME=/home/tester', 'xvfb-run', '-a', '-s',
     '-screen 0 1440x900x24', 'dbus-run-session', '--', '/usr/bin/python3',
     'tests/package_app_late.py'], timeout=420)
# The installed app and the installed command line before the installed backend:
# only the MIDI is simulated.
run(['runuser', '-u', 'tester', '--', 'env', 'HOME=/home/tester', 'xvfb-run', '-a', '-s',
     '-screen 0 1440x900x24', 'dbus-run-session', '--', '/usr/bin/python3',
     'tests/package_app_backend.py', '--output', '/work/build/qualification/app-backend'],
    timeout=420)
# The same inside a desktop's own session, on its kind of display.
desktop_sessions('app')
# Root starting the app leaves bytecode beside the package's files.
as_root = 'import sys; sys.path.insert(0, "/usr/lib/oscmix-desk"); import oscmix_desk_app.board'
run(['/usr/bin/python3', '-c', as_root])
assert list(Path('/usr/lib/oscmix-desk/oscmix_desk_app').rglob('*.pyc'))
busy = busy_as('oscmix-desk-app')
try:
    refusal = install(second, app_second, expected=None)
    assert refusal.returncode != 0
    assert 'still running PIDs' in refusal.stderr + refusal.stdout
    assert installed_revision() == 1
    assert app_revision() == 1
    refused_remove = remove('oscmix-desk-app', expected=None)
    assert refused_remove.returncode != 0
    assert ('close the desktop app before changing its package'
            in refused_remove.stderr + refused_remove.stdout)
    assert not APP_FENCE.exists()
finally:
    busy.terminate()
    busy.wait(timeout=5)
# Nothing a service runs from is in the app's package: it changes beside one.
busy = busy_as('oscmix-session')
try:
    install(app)
    assert not APP_FENCE.exists()
finally:
    busy.terminate()
    busy.wait(timeout=5)
install(second, app_second)
verify_files(second)
verify_files(app_second)
assert installed_revision() == 2
assert app_revision() == 2
assert not FENCE.exists()
assert not APP_FENCE.exists()
APP_FENCE.touch()
unfinished = run(['runuser', '-u', 'tester', '--', '/usr/bin/oscmix-desk-app', '--demo'],
                 expected=1)
assert ('oscmix-desk-app: the installation is being changed, or a change was left unfinished '
        '(%s)' % APP_FENCE) in unfinished.stderr
install(second)
assert APP_FENCE.exists(), 'core repair cleared the incomplete app transaction'
install(app_second)
assert not APP_FENCE.exists()
install(first, app)
assert installed_revision() == 1
assert app_revision() == 1
remove('oscmix-desk-app')
for path in ('/usr/bin/oscmix-desk-app', '/usr/lib/oscmix-desk/oscmix_desk_app',
             '/usr/lib/oscmix-desk/vendor', '/usr/share/applications/oscmix-desk-app.desktop',
             '/usr/share/licenses/oscmix-desk-app', '/' + ICON):
    assert not Path(path).exists(), path
assert not APP_FENCE.exists()
verify_files(first)
if kind == 'rpm':
    # Make systemctl try an unavailable manager inside this disposable
    # container. These are real RPM scriptlet failures, not command doubles.
    # Both failed installation and removal must retain maintenance until
    # an explicit successful repair completes all integration steps.
    booted = Path('/run/systemd/system')
    assert not booted.exists()
    for operation in ('install', 'remove'):
        booted.mkdir(parents=True)
        try:
            failure = (install(first, expected=None) if operation == 'install'
                       else remove('oscmix-desk', expected=None))
            assert 'scriptlet failed' in failure.stderr
            assert FENCE.exists(), 'system manager failure cleared maintenance'
        finally:
            booted.rmdir()
        install(first)
        verify_files(first)
        assert not FENCE.exists()
remove('oscmix-desk')
assert not Path('/usr/bin/oscmix-session').exists()
assert not FENCE.exists()
assert not GTK_FENCE.exists()
assert not APP_FENCE.exists()
assert all(path.read_text() == content for path, content in preserved.items())
remaining = list(Path('/usr/lib/oscmix-desk').rglob('*'))
assert not any(path.is_file() for path in remaining), remaining
if kind != 'arch':
    for package in (client_first, client_second, client_first):
        install(package)
        verify_files(package)
        status = json.loads(run(['/usr/bin/oscmix-repository', 'status']).stdout)
        assert status['enabled'] is False
        assert status['maintenance'] is False
        assert status['native_key_pending'] is False
        assert not Path('/usr/bin/oscmix-session').exists()
    remove('oscmix-desk-repository')
    assert not Path('/usr/bin/oscmix-repository').exists()
    assert all(path.read_text() == content for path, content in preserved.items())
print(json.dumps(dict(lifecycle='passed', reproducible=True, companion=True, app=True,
                      actual_previous_version=previous.name)), flush=True)
