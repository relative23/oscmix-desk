"""The desktop app's payload: the app, exactly the pinned toolkit beside it with the
notices written for its components, the command and the desktop entry; nothing is
staged when the toolkit or its notices are other ones."""

import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import zipfile

import app_window
import pytest
from support import repo_file

STAGE = repo_file('scripts/stage-app.py')
PROJECT = STAGE.parent.parent
LIBRARY = 'usr/lib/oscmix-desk'
#: A toolkit that says where it was loaded from and ends the process. The real
#: one opens the display when it is imported, so no test imports it.
TOOLKIT = 'import sys\nsys.exit("fixture toolkit loaded from " + __file__)\n'
MEMBERS = {
    'slint/': '',
    'slint/__init__.py': TOOLKIT,
    'slint/slint.abi3.so': 'native fixture\n',
    'slint-9.8.7.dist-info/': '',
    'slint-9.8.7.dist-info/METADATA': 'Name: slint\nVersion: 9.8.7\n',
    'slint-9.8.7.dist-info/sboms/': '',
    'slint-9.8.7.dist-info/sboms/slint-python.cyclonedx.json': json.dumps({'components': [
        {'name': 'alpha', 'version': '1.0'}, {'name': 'beta', 'version': '2.1'}]}),
}
#: The components the fixture wheel's list names, as the notices' record keeps them.
COMPONENTS = [{'name': 'alpha', 'version': '1.0', 'machines': [platform.machine()]},
              {'name': 'beta', 'version': '2.1', 'machines': ['other', platform.machine()]},
              {'name': 'gamma', 'version': '0.3', 'machines': ['other']}]
NOTICES = 'toolkit notices fixture\n'
#: The wheel's files; the rest are its folders, as a real wheel lists them.
FILES = {member: text for member, text in MEMBERS.items() if not member.endswith('/')}


def wheel(directory, members=None, name='slint-9.8.7-fixture.whl'):
    path = directory / name
    with zipfile.ZipFile(path, 'w') as archive:
        for member, text in (MEMBERS if members is None else members).items():
            info = zipfile.ZipInfo(member)
            info.external_attr = (0o755 if member.endswith(('.so', '/')) else 0o644) << 16
            archive.writestr(info, text)
    return path


def pins(directory, pinned, machine=None, components=None, written_for='9.8.7'):
    """The pins of a wheel and, beside them, the notices with their record."""
    path = directory / 'pins.json'
    path.write_text(json.dumps({'version': '9.8.7', 'wheels': {machine or platform.machine(): {
        'file': pinned.name, 'sha256': hashlib.sha256(pinned.read_bytes()).hexdigest()}}}))
    (directory / 'slint-notices.txt').write_text(NOTICES)
    (directory / 'slint-components.json').write_text(json.dumps({
        'version': written_for, 'notices_sha256': hashlib.sha256(NOTICES.encode()).hexdigest(),
        'components': COMPONENTS if components is None else components}))
    return path


def cached_toolkit(tmp_path, home, env):
    """The toolkit of a source installation: the fixture wheel, which the pins
    name with an address of its own file, waiting in the installer's cache."""
    toolkit = tmp_path / 'toolkit'
    toolkit.mkdir(exist_ok=True)
    pinned = wheel(toolkit)
    record = pins(toolkit, pinned)
    written = json.loads(record.read_text())
    written['wheels'][platform.machine()]['url'] = pinned.as_uri()
    record.write_text(json.dumps(written))
    env.update(OSCMIX_SLINT_PINS=str(record), XDG_CACHE_HOME=str(home / '.cache'))
    cache = home / '.cache' / 'oscmix-desk'
    cache.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pinned, cache / pinned.name)
    return pinned


def stage(script, destination, toolkit, pinned):
    return subprocess.run([sys.executable, str(script), '--destdir', str(destination),
                           '--slint-wheel', str(toolkit), '--pins', str(pinned)],
                          capture_output=True, text=True, check=False)


def files(directory):
    return {str(path.relative_to(directory)) for path in directory.rglob('*') if path.is_file()}


def plain_environment():
    """No display and no toolkit choice of the machine the tests run on."""
    return {name: value for name, value in os.environ.items() if name not in (
        'PYTHONPATH', 'DISPLAY', 'WAYLAND_DISPLAY', 'SLINT_BACKEND', 'SLINT_TEST_SERVER',
        'SLINT_MCP_PORT')}


def test_the_payload_is_the_app_the_pinned_toolkit_the_command_and_the_desktop_entry(tmp_path):
    toolkit = wheel(tmp_path)
    destination = tmp_path / 'stage'
    result = stage(STAGE, destination, toolkit, pins(tmp_path, toolkit))
    assert result.returncode == 0, result.stderr
    staged = files(destination)
    vendor = {path for path in staged if path.startswith(LIBRARY + '/vendor/')}
    assert vendor == {LIBRARY + '/vendor/' + member for member in FILES}
    for member, text in FILES.items():
        assert (destination / LIBRARY / 'vendor' / member).read_text() == text
    assert (destination / LIBRARY / 'vendor/slint/slint.abi3.so').stat().st_mode & 0o777 == 0o755
    assert (destination / LIBRARY / 'vendor/slint/__init__.py').stat().st_mode & 0o777 == 0o644
    app = {path for path in staged if path.startswith(LIBRARY + '/oscmix_desk_app/')}
    for name in ('__init__.py', '__main__.py', 'adapter.py', 'ui/app.slint', 'ui/typein.slint',
                 'ui/slint-project.json', 'ui/img/segments-3.svg', 'ui/fonts/Archivo.ttf'):
        assert (destination / LIBRARY / 'oscmix_desk_app' / name).read_bytes() == (
            PROJECT / 'src/oscmix_desk_app' / name).read_bytes()
    source = PROJECT / 'src/oscmix_desk_app'
    assert len(app) == 1 + len([path for path in source.rglob('*') if path.is_file()
                                and path.suffix in ('.py', '.slint', '.svg', '.ttf')
                                and '__pycache__' not in path.parts])
    assert [path for path in app if '__pycache__' in path or path.endswith('.json')] == [
        LIBRARY + '/oscmix_desk_app/ui/slint-project.json']
    assert staged - vendor - app == {
        'usr/bin/oscmix-desk-app',
        'usr/share/applications/oscmix-desk-app.desktop',
        'usr/share/icons/hicolor/scalable/apps/oscmix.svg',
        'usr/share/licenses/oscmix-desk-app/LICENSE',
        'usr/share/licenses/oscmix-desk-app/COPYRIGHT',
        'usr/share/licenses/oscmix-desk-app/Archivo-OFL.txt',
        'usr/share/licenses/oscmix-desk-app/Slint-NOTICES.txt',
    }
    assert (destination / 'usr/bin/oscmix-desk-app').stat().st_mode & 0o777 == 0o755
    entry = (destination / 'usr/share/applications/oscmix-desk-app.desktop').read_text()
    assert 'Exec=oscmix-desk-app\n' in entry
    assert 'Icon=oscmix\n' in entry
    for name in ('LICENSE', 'COPYRIGHT'):
        assert (destination / 'usr/share/licenses/oscmix-desk-app' / name).read_bytes() == (
            PROJECT / name).read_bytes()
    # The font's licence goes with the package's licences, not among the app's files.
    assert (destination / 'usr/share/licenses/oscmix-desk-app/Archivo-OFL.txt').read_bytes() == (
        PROJECT / 'src/oscmix_desk_app/ui/fonts/OFL.txt').read_bytes()
    assert not [path for path in app if path.endswith('.txt')]
    assert (destination / 'usr/share/licenses/oscmix-desk-app/Slint-NOTICES.txt').read_text() == (
        NOTICES)


def test_the_staged_command_runs_the_staged_app_with_the_staged_toolkit(tmp_path):
    toolkit = wheel(tmp_path)
    destination = tmp_path / 'stage'
    assert stage(STAGE, destination, toolkit, pins(tmp_path, toolkit)).returncode == 0
    # Without site packages only the stage can hold the app and a toolkit.
    command = [sys.executable, '-S', str(destination / 'usr/bin/oscmix-desk-app')]
    helped = subprocess.run([*command, '--help'], env=plain_environment(), cwd=tmp_path,
                            capture_output=True, text=True, check=False)
    assert helped.returncode == 0, helped.stderr
    assert helped.stdout.startswith('usage: oscmix-desk-app ')
    refused = subprocess.run(command, env=plain_environment(), cwd=tmp_path,
                             capture_output=True, text=True, check=False)
    assert refused.returncode == 1
    assert refused.stderr.startswith('oscmix-desk-app: no display: ')
    # Another toolkit that this Python finds does not come before the staged one.
    (tmp_path / 'elsewhere/slint').mkdir(parents=True)
    (tmp_path / 'elsewhere/slint/__init__.py').write_text(
        'raise SystemExit("another toolkit was loaded")\n')
    started = subprocess.run([*command, '--demo'], cwd=tmp_path, capture_output=True, text=True,
                             check=False,
                             env=dict(plain_environment(), WAYLAND_DISPLAY='fixture-display',
                                      PYTHONPATH=str(tmp_path / 'elsewhere')))
    assert started.stderr == 'fixture toolkit loaded from %s\n' % (
        destination / LIBRARY / 'vendor/slint/__init__.py')
    assert started.returncode == 1


def test_the_command_starts_from_a_checkout_and_says_when_it_finds_no_app(tmp_path):
    command = repo_file('bin/oscmix-desk-app')
    helped = subprocess.run([sys.executable, '-S', str(command), '--help'],
                            env=plain_environment(), cwd=tmp_path, capture_output=True,
                            text=True, check=False)
    assert helped.returncode == 0, helped.stderr
    assert helped.stdout.startswith('usage: oscmix-desk-app ')
    (tmp_path / 'bin').mkdir()
    alone = shutil.copy(command, tmp_path / 'bin/oscmix-desk-app')
    lost = subprocess.run([sys.executable, '-S', alone, '--help'], env=plain_environment(),
                          cwd=tmp_path, capture_output=True, text=True, check=False)
    assert lost.returncode == 1
    assert lost.stderr.startswith('oscmix-desk-app: cannot find the oscmix_desk_app package')


def test_a_wheel_that_is_not_the_pinned_one_is_refused_and_nothing_is_staged(tmp_path):
    pinned = pins(tmp_path, wheel(tmp_path))
    other = wheel(tmp_path, dict(MEMBERS, **{'slint/slint.abi3.so': 'another native\n'}),
                  name='slint-9.8.7-other.whl')
    result = stage(STAGE, tmp_path / 'stage', other, pinned)
    assert result.returncode == 1
    assert 'slint-9.8.7-other.whl is not the pinned slint-9.8.7-fixture.whl' in result.stderr
    assert hashlib.sha256(other.read_bytes()).hexdigest() in result.stderr
    assert not (tmp_path / 'stage').exists()


def test_a_pinned_file_that_is_no_wheel_or_is_missing_is_refused_in_words(tmp_path):
    broken = tmp_path / 'slint-9.8.7-fixture.whl'
    broken.write_text('no archive\n')
    pinned = pins(tmp_path, broken)
    result = stage(STAGE, tmp_path / 'stage', broken, pinned)
    assert result.returncode == 1
    assert result.stderr == 'cannot stage the desktop app: File is not a zip file\n'
    missing = stage(STAGE, tmp_path / 'stage', tmp_path / 'absent.whl', pinned)
    assert missing.returncode == 1
    assert missing.stderr.startswith('cannot stage the desktop app: [Errno 2] ')
    assert not (tmp_path / 'stage').exists()


def test_a_machine_without_a_pinned_wheel_is_refused(tmp_path):
    toolkit = wheel(tmp_path)
    result = stage(STAGE, tmp_path / 'stage', toolkit,
                   pins(tmp_path, toolkit, machine='fixture-machine'))
    assert result.returncode == 1
    assert result.stderr == ('cannot stage the desktop app: no Slint wheel is pinned for '
                             + platform.machine() + ' in pins.json\n')
    assert not (tmp_path / 'stage').exists()


@pytest.mark.parametrize('member', [
    'sitecustomize.py', 'slintx/__init__.py', 'slint-0.0.1.dist-info/METADATA',
    'slint/../../outside.py', '/outside.py'])
def test_a_wheel_with_a_file_outside_the_toolkit_is_refused(tmp_path, member):
    toolkit = wheel(tmp_path, dict(MEMBERS, **{member: 'outside\n'}))
    result = stage(STAGE, tmp_path / 'stage', toolkit, pins(tmp_path, toolkit))
    assert result.returncode == 1
    assert 'the wheel holds a file outside the toolkit: ' + member in result.stderr
    assert not (tmp_path / 'stage').exists()
    assert not list(tmp_path.rglob('outside.py'))


@pytest.mark.parametrize('components', [
    COMPONENTS[:1] + COMPONENTS[2:],
    [*COMPONENTS, {'name': 'delta', 'version': '4.0', 'machines': [platform.machine()]}],
    [dict(COMPONENTS[0], version='1.1'), *COMPONENTS[1:]],
    [dict(COMPONENTS[0], machines=['other']), *COMPONENTS[1:]],
    [COMPONENTS[0], dict(COMPONENTS[1], name='betas'), COMPONENTS[2]],
], ids=['one less', 'one more', 'another version', 'another machine', 'another name'])
def test_notices_written_for_other_components_than_the_wheel_names_are_refused(
        tmp_path, components):
    toolkit = wheel(tmp_path)
    result = stage(STAGE, tmp_path / 'stage', toolkit,
                   pins(tmp_path, toolkit, components=components))
    assert result.returncode == 1
    assert result.stderr == (
        'cannot stage the desktop app: the notices beside pins.json were not written for the '
        'components this wheel names: run scripts/slint-notices.py\n')
    assert not (tmp_path / 'stage').exists()


def test_notices_of_another_slint_or_for_a_wheel_without_a_list_are_refused(tmp_path):
    toolkit = wheel(tmp_path)
    other = stage(STAGE, tmp_path / 'stage', toolkit,
                  pins(tmp_path, toolkit, written_for='9.8.6'))
    assert other.returncode == 1
    assert 'were not written for the components this wheel names' in other.stderr
    # A wheel that lists nothing is not covered by a record that lists nothing.
    bare = wheel(tmp_path, {member: text for member, text in MEMBERS.items()
                            if 'sboms' not in member}, name='slint-9.8.7-bare.whl')
    unlisted = stage(STAGE, tmp_path / 'stage', bare, pins(tmp_path, bare, components=[]))
    assert unlisted.returncode == 1
    assert 'were not written for the components this wheel names' in unlisted.stderr
    assert not (tmp_path / 'stage').exists()


def test_notices_that_were_changed_or_are_missing_are_refused(tmp_path):
    toolkit = wheel(tmp_path)
    pinned = pins(tmp_path, toolkit)
    (tmp_path / 'slint-notices.txt').write_text(NOTICES + 'one more line\n')
    changed = stage(STAGE, tmp_path / 'stage', toolkit, pinned)
    assert changed.returncode == 1
    assert changed.stderr == ('cannot stage the desktop app: slint-notices.txt is not the text '
                              'scripts/slint-notices.py wrote: run it again\n')
    (tmp_path / 'slint-notices.txt').unlink()
    missing = stage(STAGE, tmp_path / 'stage', toolkit, pinned)
    assert missing.returncode == 1
    assert missing.stderr.startswith('cannot stage the desktop app: [Errno 2] ')
    assert 'slint-notices.txt' in missing.stderr
    (tmp_path / 'slint-components.json').unlink()
    unrecorded = stage(STAGE, tmp_path / 'stage', toolkit, pinned)
    assert unrecorded.returncode == 1
    assert 'slint-components.json' in unrecorded.stderr
    assert not (tmp_path / 'stage').exists()


def test_a_record_of_the_notices_that_lacks_a_part_is_refused_in_words(tmp_path):
    toolkit = wheel(tmp_path)
    pinned = pins(tmp_path, toolkit)
    record = json.loads((tmp_path / 'slint-components.json').read_text())
    del record['notices_sha256']
    (tmp_path / 'slint-components.json').write_text(json.dumps(record))
    result = stage(STAGE, tmp_path / 'stage', toolkit, pinned)
    assert result.returncode == 1
    assert result.stderr == ("cannot stage the desktop app: 'notices_sha256' is missing in "
                             "the pins or in the record of the notices\n")
    assert not (tmp_path / 'stage').exists()


def fixture_project(directory, extra=None):
    """A small project around a copy of the script: what it ships is written out here."""
    project = directory / 'project'
    for name, text in {
            'src/oscmix_desk_app/__init__.py': '',
            'src/oscmix_desk_app/ui/app.slint': 'export component AppWindow {}\n',
            'src/oscmix_desk_app/ui/img/mark.svg': '<svg/>\n',
            'src/oscmix_desk_app/ui/fonts/Face.ttf': 'font fixture\n',
            'src/oscmix_desk_app/ui/fonts/OFL.txt': 'font licence fixture\n',
            'src/oscmix_desk_app/ui/slint-project.json': '{}\n',
            'src/oscmix_desk_app/__pycache__/__init__.cpython-312.pyc': 'cache\n',
            'src/oscmix_desk_app/ui/__pycache__/stale.py': 'cache\n',
            'bin/oscmix-desk-app': '#!/bin/sh\n',
            'desktop/oscmix-desk-app.desktop': '[Desktop Entry]\n',
            'desktop/oscmix.svg': '<svg/>\n',
            'LICENSE': 'license fixture\n',
            'COPYRIGHT': 'notice fixture\n',
            **(extra or {})}.items():
        (project / name).parent.mkdir(parents=True, exist_ok=True)
        (project / name).write_text(text)
    (project / 'scripts').mkdir()
    return shutil.copy(STAGE, project / 'scripts/stage-app.py')


def test_the_payload_holds_what_the_app_loads_and_no_bytecode(tmp_path):
    toolkit = wheel(tmp_path)
    result = stage(fixture_project(tmp_path), tmp_path / 'stage', toolkit,
                   pins(tmp_path, toolkit))
    assert result.returncode == 0, result.stderr
    assert {path for path in files(tmp_path / 'stage') if '/oscmix_desk_app/' in path} == {
        LIBRARY + '/oscmix_desk_app/__init__.py',
        LIBRARY + '/oscmix_desk_app/ui/app.slint',
        LIBRARY + '/oscmix_desk_app/ui/slint-project.json',
        LIBRARY + '/oscmix_desk_app/ui/img/mark.svg',
        LIBRARY + '/oscmix_desk_app/ui/fonts/Face.ttf',
    }
    assert (tmp_path / 'stage/usr/share/licenses/oscmix-desk-app/Archivo-OFL.txt').read_text() == (
        'font licence fixture\n')


@pytest.mark.parametrize('name', ['ui/fonts/NOTES.txt', 'ui/img/slint-project.json',
                                  'slint-project.json'])
def test_a_file_of_a_kind_the_stage_does_not_know_stops_it(name, tmp_path):
    toolkit = wheel(tmp_path)
    script = fixture_project(tmp_path, {'src/oscmix_desk_app/' + name: 'notes\n'})
    result = stage(script, tmp_path / 'stage', toolkit, pins(tmp_path, toolkit))
    assert result.returncode == 1
    assert ('do not know whether the app needs src/oscmix_desk_app/%s at run time' % name
            in result.stderr)
    assert not (tmp_path / 'stage').exists()


@pytest.mark.skipif(not app_window.AVAILABLE, reason=app_window.REASON)
def test_the_app_shows_its_window_from_a_stage(tmp_path):
    """A file the window needs and the stage leaves out is missed only by an
    installed app, so the real app runs here from a stage of the real files.
    The toolkit is the tests' own: the stage's is the fixture."""
    toolkit = wheel(tmp_path)
    destination = tmp_path / 'stage'
    assert stage(STAGE, destination, toolkit, pins(tmp_path, toolkit)).returncode == 0
    # The service's modules, which the app talks through, are another package's.
    path = os.pathsep.join([str(destination / LIBRARY), str(PROJECT / 'src')])
    with app_window.started(['-m', 'oscmix_desk_app', '--demo', '--demo-time', '1'],
                            {'PYTHONPATH': path}) as window:
        assert window.has('Vocal Mic')


def test_a_stage_that_holds_something_or_has_no_absolute_place_is_refused(tmp_path):
    toolkit = wheel(tmp_path)
    pinned = pins(tmp_path, toolkit)
    held = tmp_path / 'held'
    held.mkdir()
    (held / 'keep').write_text('keep\n')
    result = stage(STAGE, held, toolkit, pinned)
    assert result.returncode == 1
    assert 'staging directory is not empty' in result.stderr
    assert files(held) == {'keep'}
    relative = subprocess.run([sys.executable, str(STAGE), '--destdir', 'stage',
                               '--slint-wheel', str(toolkit), '--pins', str(pinned)],
                              cwd=tmp_path, capture_output=True, text=True, check=False)
    assert relative.returncode == 1
    assert '--destdir must name an absolute, empty staging directory' in relative.stderr
    assert not (tmp_path / 'stage').exists()


def test_the_pinned_wheels_are_of_the_version_the_app_is_tested_with():
    record = json.loads(repo_file('packaging/slint-wheels.json').read_text())
    requirements = repo_file('requirements-app.txt').read_text().splitlines()
    assert 'slint==' + record['version'] in requirements
    assert set(record['wheels']) == {'aarch64', 'x86_64'}
    for machine, pinned in record['wheels'].items():
        assert pinned['file'] == 'slint-%s-cp311-abi3-manylinux_2_35_%s.whl' % (
            record['version'], machine)
        assert re.fullmatch('[0-9a-f]{64}', pinned['sha256'])
