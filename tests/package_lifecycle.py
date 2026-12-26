"""Actual service and app package transitions, and the upgrade from the release
that had the GTK mixer as a companion; run only in a disposable CI container."""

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
#: The marker of the companion package of the releases up to 0.10.
GTK_FENCE = FENCE.with_name('gtk-package-update')
APP_FENCE = FENCE.with_name('app-package-update')
ICON = 'usr/share/icons/hicolor/scalable/apps/oscmix.svg'
#: A local repository with the new packages, for APT's own change-over.
REPOSITORY = Path('/srv/oscmix-repository')
APT = ['apt-get', '-o', 'Dir::Etc::sourcelist=' + str(REPOSITORY / 'sources.list'),
       '-o', 'Dir::Etc::sourceparts=-', '-o', 'APT::Get::List-Cleanup=0']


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


def migrate(*paths, expected=0):
    """Change over as a package manager does that reads what a package says of
    another: the app's package takes the place of the GTK companion. APT does
    it by `apt upgrade` (apt-get upgrade --with-new-pkgs) from a repository
    that holds the new packages, which the transitional package lets do the
    whole step; the conflict pacman asks about is answered with yes."""
    if kind == 'deb':
        if not REPOSITORY.exists():
            REPOSITORY.mkdir()
            for path in paths:
                shutil.copy2(path, REPOSITORY)
            (REPOSITORY / 'Packages').write_text(subprocess.run(
                ['dpkg-scanpackages', '--multiversion', '.'], cwd=REPOSITORY,
                capture_output=True, text=True, check=True).stdout)
            (REPOSITORY / 'sources.list').write_text(
                'deb [trusted=yes] file:' + str(REPOSITORY) + ' ./\n')
            run(APT + ['update'], timeout=300)
        return run(APT + ['upgrade', '--with-new-pkgs', '--yes', '--no-install-recommends'],
                   expected, timeout=300)
    command = {'rpm': RPM_INSTALL, 'arch': ['pacman', '-U', '--noconfirm', '--ask', '4']}[kind]
    return run(command + [str(path) for path in paths], expected, timeout=300)


def installed(name):
    if kind == 'deb':
        status = run(['dpkg-query', '-W', '-f', '${db:Status-Status}', name], expected=None)
        return status.returncode == 0 and status.stdout == 'installed'
    return run([*{'rpm': ['rpm', '-q'], 'arch': ['pacman', '-Q']}[kind], name],
               expected=None).returncode == 0


def installed_revision():
    return json.loads(Path('/usr/share/oscmix-desk/package.json').read_text())[
        'package_revision']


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


def app_status():
    """What the installed command line says of the desktop app and of its
    package's marker; it asks the app's command and opens no window.

    The report names the command as PATH gives it. Where /usr/sbin is
    /usr/bin (Fedora, Arch) root finds it under the first of the two, so
    the place is told here as the file it is."""
    report = json.loads(run(['/usr/bin/oscmix-session', '--status', '--json'],
                            expected=None).stdout)
    assert report['schema_version'] == 3
    desktop = report['sections']['desktop']
    if desktop['command'] is not None:
        assert Path(desktop['command']).name == 'oscmix-desk-app'
        desktop['command'] = os.path.realpath(desktop['command'])
    return desktop, report['sections']['installation']['maintenance']['app']


def cli():
    version = json.loads(Path('/usr/share/oscmix-desk/package.json').read_text())['version']
    assert run(['/usr/bin/oscmix-session', '--version']).stdout.strip() == version


def payload(package):
    return json.loads(package.with_suffix(package.suffix + '.json').read_text())['payload']


def desktop_sessions():
    """The app in a GNOME, a KDE and an Xfce session, where the image has them."""
    if 'VERSION_ID="24.04"' not in Path('/etc/os-release').read_text():
        return
    # A nested shell still needs a system bus, even though this disposable
    # container has no systemd service manager or hardware devices.
    if not Path('/run/dbus/pid').exists():
        Path('/run/dbus').mkdir(exist_ok=True)
        run(['dbus-daemon', '--system', '--fork'])
    with Path('/work/build/qualification/logind.log').open('w') as log:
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
                     '--desktop', desktop, '--output',
                     '/work/build/qualification/desktop-' + desktop], timeout=330)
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
# The release before had the GTK mixer as a companion package.
previous_gtk = artifact('previous', 'gtk')
first, repeated, second = [artifact(name) for name in ('package', 'repeated', 'upgraded')]
app, app_repeated, app_second = [artifact(name, 'app')
                                for name in ('package', 'repeated', 'upgraded')]
assert not payload(first).keys() & payload(app).keys(), 'core and app own the same file'
# The app's package takes the companion's place: the application's icon is in both.
assert payload(previous_gtk).keys() & payload(app).keys() == {ICON}
build_pairs = [(first, repeated), (app, app_repeated)]
# APT's transitional package of the companion, which needs the app.
transitional = [artifact('package', 'gtk')] if kind == 'deb' else []
if transitional:
    build_pairs.append((transitional[0], artifact('repeated', 'gtk')))
if kind != 'arch':
    client_first, client_repeated, client_second = [artifact(name, 'repository')
                                                   for name in ('package', 'repeated', 'upgraded')]
    assert not payload(client_first).keys() & (payload(first).keys() | payload(app).keys())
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
preserved[config / 'service-allowed'] = 'activation opt-in fixture\n'
(config / 'service-allowed').write_text(preserved[config / 'service-allowed'])
# The release before with its GTK companion: the upgrade takes the companion
# away and brings the app in its place.
install(previous, previous_gtk)
verify_files(previous)
verify_files(previous_gtk)
cli()
assert installed('oscmix-desk-gtk')
# A mixer of the old companion that still runs keeps the upgrade from starting.
busy = busy_as('oscmix-gtk')
try:
    refusal = migrate(first, app, *transitional, expected=None)
    assert refusal.returncode != 0
    assert 'still running PIDs' in refusal.stderr + refusal.stdout
    verify_files(previous)
    verify_files(previous_gtk)
    assert installed('oscmix-desk-gtk')
    assert not installed('oscmix-desk-app')
finally:
    busy.terminate()
    busy.wait(timeout=5)
migrate(first, app, *transitional)
verify_files(first)
verify_files(app)
assert installed_revision() == 1
assert app_revision() == 1
for package in transitional:
    # It stands in the companion's place, holds only its notice, and goes.
    verify_files(package)
    assert payload(package).keys() == {'usr/share/doc/oscmix-desk-gtk/copyright'}
    remove('oscmix-desk-gtk')
    verify_files(app)
assert not installed('oscmix-desk-gtk')
# Nothing of the companion is left but the icon, which is the app's now.
assert 'usr/bin/oscmix-gtk' in payload(previous_gtk)
left = [name for name in payload(previous_gtk).keys() - {ICON} if Path('/', name).exists()]
assert not left, left
# The mixer's launcher was the service's: the release before held it, and it
# goes with the upgrade. Nothing in the menu still points to it.
assert 'usr/bin/oscmix-launch' in payload(previous)
assert 'usr/bin/oscmix-launch' not in payload(first)
assert not Path('/usr/bin/oscmix-launch').exists()
assert sorted(path.name for path in Path('/usr/share/applications').glob('oscmix*')) == [
    'oscmix-desk-app.desktop']
assert not FENCE.exists()
assert not GTK_FENCE.exists()
assert not APP_FENCE.exists()
cli()
assert all(path.read_text() == content for path, content in preserved.items())
remove('oscmix-desk-app')
assert app_status() == (
    dict(command=None, version=None, toolkit=None,
         problem='oscmix-desk-app is not installed; its package or ./install.sh brings the '
                 'mixer window'),
    {'pending': False})
# The desktop app's package, beside the exactly matching service.
install(app)
verify_files(app)
verify_files(first)
assert app_revision() == 1
assert not APP_FENCE.exists()
# The command line names the app as its own command tells it: the service's
# version and the toolkit the package brings.
installed_app = dict(
    command='/usr/bin/oscmix-desk-app', problem=None,
    version=json.loads(Path('/usr/share/oscmix-desk/package.json').read_text())['version'],
    toolkit=json.loads(Path('packaging/slint-wheels.json').read_text())['version'])
assert app_status() == (installed_app, {'pending': False})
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
    assert app_status() == (installed_app, {
        'pending': True, 'detail': 'repair/reinstall this package before starting the '
                                   'desktop app'})
install(app)
assert not APP_FENCE.exists()
# A small laptop's screen: the window opens there with a smaller picture.
run(['runuser', '-u', 'tester', '--', 'env', 'HOME=/home/tester', 'xvfb-run', '-a', '-s',
     '-screen 0 1366x768x24', 'dbus-run-session', '--', '/usr/bin/python3',
     'tests/package_app_window.py', kind], timeout=420)
# A text that changes while the window stands is laid out as one it starts with.
run(['runuser', '-u', 'tester', '--', 'env', 'HOME=/home/tester', 'xvfb-run', '-a', '-s',
     '-screen 0 1440x900x24', 'dbus-run-session', '--', '/usr/bin/python3',
     'tests/package_app_late.py'], timeout=420)
# The About window hands the project's addresses to the desktop's browser.
run(['runuser', '-u', 'tester', '--', 'env', 'HOME=/home/tester', 'xvfb-run', '-a', '-s',
     '-screen 0 1440x900x24', 'dbus-run-session', '--', '/usr/bin/python3',
     'tests/package_app_about.py'], timeout=420)
# The installed app and the installed command line before the installed backend:
# only the MIDI is simulated.
run(['runuser', '-u', 'tester', '--', 'env', 'HOME=/home/tester', 'xvfb-run', '-a', '-s',
     '-screen 0 1440x900x24', 'dbus-run-session', '--', '/usr/bin/python3',
     'tests/package_app_backend.py', '--output', '/work/build/qualification/app-backend'],
    timeout=420)
# The same inside a desktop's own session, on its kind of display.
desktop_sessions()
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
    # But never ahead of its service: where the service's package refuses a
    # change of both, the app that is installed stays the one that runs.
    refusal = install(second, app_second, expected=None)
    assert refusal.returncode != 0
    assert 'still running PIDs' in refusal.stderr + refusal.stdout
    assert installed_revision() == 1
    assert not FENCE.exists()
    if kind == 'deb':
        # dpkg goes on to the app's package and unpacks it; it stays
        # unconfigured beside the older service, and its marker keeps the
        # app from starting until both are installed.
        assert APP_FENCE.exists()
        assert not installed('oscmix-desk-app')
    else:
        assert app_revision() == 1
        verify_files(app)
        assert not APP_FENCE.exists()
        assert installed('oscmix-desk-app')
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
print(json.dumps(dict(lifecycle='passed', reproducible=True, app=True,
                      companion_replaced=previous_gtk.name,
                      actual_previous_version=previous.name)), flush=True)
