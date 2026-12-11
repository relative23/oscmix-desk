"""Package maintenance refusal and recovery, without root or a live package manager."""

import importlib.machinery
import importlib.util
import json
import os

import pytest
from support import repo_file


@pytest.fixture
def guard(tmp_path, monkeypatch):
    loader = importlib.machinery.SourceFileLoader(
        'package_guard', str(repo_file('packaging', 'package-guard')))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    monkeypatch.setattr(module, 'FENCE', tmp_path / 'maintenance')
    monkeypatch.setattr(module, 'APP_FENCE', tmp_path / 'app-maintenance')
    monkeypatch.setattr(module, 'APP_CODE', (tmp_path / 'app-code', tmp_path / 'vendor'))
    monkeypatch.setattr(module, 'BACKUPS', tmp_path / 'backups')
    monkeypatch.setattr(module, 'RECORD', tmp_path / 'package.json')
    monkeypatch.setattr(module, 'OSTREE_BOOTED', tmp_path / 'ostree-booted')
    monkeypatch.setattr(module, 'running', list)
    return module


@pytest.mark.parametrize('action', ['check', 'install', 'remove', 'finish'])
@pytest.mark.parametrize('component', ['core', 'app'])
def test_ostree_composition_does_not_touch_live_fences_or_inspect_host_processes(
        guard, monkeypatch, action, component):
    guard.OSTREE_BOOTED.touch()
    guard.FENCE.touch()
    guard.APP_FENCE.touch()
    monkeypatch.setenv('SYSTEMD_OFFLINE', '1')
    monkeypatch.setattr(guard.os, 'getuid', lambda: 0)
    monkeypatch.setattr(guard, 'running',
                        lambda names=None: pytest.fail('composition inspected live PID set'))
    monkeypatch.setattr(guard, 'preserve_unowned',
                        lambda: pytest.fail('composition backed up host'))
    monkeypatch.setattr(guard, 'clean_bytecode', lambda: pytest.fail('composition cleaned host'))
    monkeypatch.setattr(guard.sys, 'argv',
                        ['guard', action, '--component', component, '--rpm-scriptlet'])
    assert guard.main() == 0
    assert guard.FENCE.exists()
    assert guard.APP_FENCE.exists()


@pytest.mark.parametrize(('marker', 'offline', 'hook'), [
    (True, '1', False), (False, '1', True), (True, '0', True), (True, None, True),
])
def test_only_the_offline_ostree_rpm_hook_can_defer_maintenance(
        guard, monkeypatch, marker, offline, hook):
    if marker:
        guard.OSTREE_BOOTED.touch()
    if offline is None:
        monkeypatch.delenv('SYSTEMD_OFFLINE', raising=False)
    else:
        monkeypatch.setenv('SYSTEMD_OFFLINE', offline)
    monkeypatch.setattr(guard.os, 'getuid', lambda: 0)
    monkeypatch.setattr(guard, 'running', lambda: ['1234'])
    monkeypatch.setattr(guard.sys, 'argv',
                        ['guard', 'install', *(['--rpm-scriptlet'] if hook else [])])
    assert guard.main() == 1
    assert not guard.FENCE.exists()


@pytest.mark.parametrize('component', ['core', 'app'])
def test_finishing_one_component_does_not_clear_an_incomplete_other(
        guard, monkeypatch, component):
    guard.FENCE.touch()
    guard.APP_FENCE.touch()
    monkeypatch.setattr(guard.os, 'getuid', lambda: 0)
    monkeypatch.setattr(guard.sys, 'argv', ['guard', 'finish', '--component', component])
    assert guard.main() == 0
    assert guard.FENCE.exists() is (component != 'core')
    assert guard.APP_FENCE.exists() is (component != 'app')


@pytest.mark.parametrize('previous_failure', [False, True])
def test_busy_transaction_changes_no_files_and_keeps_an_existing_fence(
        guard, tmp_path, monkeypatch, previous_failure):
    if previous_failure:
        guard.FENCE.touch()
    monkeypatch.setattr(guard, 'running', lambda: ['124'])
    monkeypatch.setattr(guard, 'preserve_unowned',
                        lambda: pytest.fail('busy update reached file maintenance'))
    with pytest.raises(ValueError, match='still running PIDs: 124'):
        guard.begin(backup=True)
    assert guard.FENCE.exists() is previous_failure
    assert not guard.BACKUPS.exists()


def test_unowned_system_files_are_copied_with_modes_and_manifest(guard, tmp_path, monkeypatch):
    legacy = tmp_path / 'old-root-install'
    legacy.write_text('custom legacy resume hook\n')
    legacy.chmod(0o750)
    monkeypatch.setattr(guard, 'SYSTEM_FILES', [str(legacy)])
    monkeypatch.setattr(guard, 'owned', lambda path: False)
    guard.begin(backup=True)
    assert guard.FENCE.exists()
    manifest, = guard.BACKUPS.glob('*/manifest.json')
    item, = json.loads(manifest.read_text())
    saved = guard.Path(item['backup'])
    assert saved.read_bytes() == legacy.read_bytes()
    assert saved.stat().st_mode == legacy.stat().st_mode
    assert saved.stat().st_uid == os.getuid()
    assert item['original'] == str(legacy)


def test_a_file_is_owned_when_any_package_database_claims_it(guard, monkeypatch):
    # A Fedora host with dpkg installed answered from dpkg's empty database,
    # and the package's own files were moved aside as legacy (until 0.8.1).
    asked = []

    def run(command, **_kwargs):
        asked.append(command[0])
        return guard.subprocess.CompletedProcess(command, 0 if command[0] == 'rpm' else 1)

    monkeypatch.setattr(guard.shutil, 'which', lambda tool: '/usr/bin/' + tool)
    monkeypatch.setattr(guard.subprocess, 'run', run)
    assert guard.owned(guard.Path('/usr/bin/oscmix-session'))
    assert asked == ['dpkg-query', 'rpm']
    monkeypatch.setattr(guard.subprocess, 'run',
                        lambda command, **_k: guard.subprocess.CompletedProcess(command, 1))
    assert not guard.owned(guard.Path('/usr/bin/oscmix-session'))


def test_unreadable_proc_data_cannot_be_taken_as_no_running_mixer(guard, tmp_path):
    loader = importlib.machinery.SourceFileLoader(
        'guard_process_scan', str(repo_file('packaging', 'package-guard')))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    entry = tmp_path / '1234'
    (entry / 'cmdline').mkdir(parents=True)
    with pytest.raises(IsADirectoryError):
        module.running(tmp_path)


def test_cleanup_removes_only_generated_bytecode(guard, tmp_path, monkeypatch):
    cache = tmp_path / '__pycache__'
    cache.mkdir()
    (cache / 'model.cpython-314.pyc').write_bytes(b'cached')
    custom = cache / 'custom-note.txt'
    custom.write_text('preserve unknown data')
    monkeypatch.setattr(guard, 'CACHE', cache)
    guard.clean_bytecode()
    assert list(cache.iterdir()) == [custom]
    assert custom.read_text() == 'preserve unknown data'


def test_interpreted_cli_and_backend_are_both_detected(tmp_path):
    loader = importlib.machinery.SourceFileLoader(
        'guard_detect', str(repo_file('packaging', 'package-guard')))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    for pid, args in [('11', b'/usr/bin/python3\0/usr/bin/oscmix-session\0'),
                      ('12', b'/usr/bin/oscmix\0-r\0udp!127.0.0.1!22752\0'),
                      ('13', b'/usr/bin/unrelated\0')]:
        entry = tmp_path / pid
        entry.mkdir()
        (entry / 'cmdline').write_bytes(args)
    assert sorted(module.running(tmp_path)) == ['11', '12']


def started(tmp_path):
    """Three made-up processes: a service, the backend and the desktop app."""
    for pid, args in [('21', b'/usr/bin/python3\0/usr/bin/oscmix-session\0'),
                      ('22', b'/usr/bin/oscmix\0-r\0udp!127.0.0.1!22752\0'),
                      ('23', b'/usr/bin/python3\0/usr/bin/oscmix-desk-app\0--demo\0')]:
        entry = tmp_path / 'proc' / pid
        entry.mkdir(parents=True)
        (entry / 'cmdline').write_bytes(args)
    return tmp_path / 'proc'


def test_the_running_app_is_a_mixer_and_the_only_one_its_own_package_waits_for(tmp_path):
    loader = importlib.machinery.SourceFileLoader(
        'guard_app_scan', str(repo_file('packaging', 'package-guard')))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    proc = started(tmp_path)
    assert sorted(module.running(proc)) == ['21', '22', '23']
    assert module.running(proc, names=module.APP) == ['23']
    assert module.APP == ('oscmix-desk-app',)


def test_a_command_that_names_the_apps_package_is_not_the_running_app(tmp_path):
    """The package bears the program's name. Taken for the app, the package
    manager's own process would keep the package from ever being changed."""
    loader = importlib.machinery.SourceFileLoader(
        'guard_package_name', str(repo_file('packaging', 'package-guard')))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    for pid, args in [('31', b'apt\0install\0oscmix-desk-app\0'),
                      ('32', b'dpkg\0--purge\0oscmix-desk-app\0'),
                      ('33', b'rpm\0-e\0oscmix-desk-app\0'),
                      ('34', b'/usr/bin/pacman\0-R\0--noconfirm\0oscmix-desk-app\0'),
                      ('35', b'oscmix-desk-app\0--demo\0'),
                      ('36', b'python3\0-I\0./oscmix-desk-app\0'),
                      # A program that is no package's name counts as any word, as before.
                      ('37', b'sudo\0oscmix-session\0')]:
        entry = tmp_path / pid
        entry.mkdir()
        (entry / 'cmdline').write_bytes(args)
    assert sorted(module.running(tmp_path)) == ['35', '36', '37']
    assert sorted(module.running(tmp_path, names=module.APP)) == ['35', '36']


@pytest.mark.parametrize('action', ['install', 'remove'])
def test_the_apps_package_changes_beside_a_running_service(guard, monkeypatch, action):
    asked = []

    def running(names=guard.MIXERS):
        asked.append(names)
        return [] if names == ('oscmix-desk-app',) else ['21', '22']

    monkeypatch.setattr(guard, 'running', running)
    monkeypatch.setattr(guard, 'preserve_unowned',
                        lambda: pytest.fail('nothing of the app was ever installed by hand'))
    monkeypatch.setattr(guard, 'clean_bytecode',
                        lambda cache=None: cache or pytest.fail('the app cleaned core files'))
    monkeypatch.setattr(guard.os, 'getuid', lambda: 0)
    monkeypatch.setattr(guard.sys, 'argv', ['guard', action, '--component', 'app'])
    assert guard.main() == 0
    assert asked == [('oscmix-desk-app',)]
    assert guard.APP_FENCE.exists()
    assert not guard.FENCE.exists()
    assert not guard.BACKUPS.exists()


def test_the_guard_no_longer_knows_the_gtk_companion(guard, monkeypatch, capsys):
    # The companion's own scripts hold the guard they were built with.
    monkeypatch.setattr(guard.sys, 'argv', ['guard', 'finish', '--component', 'gtk'])
    with pytest.raises(SystemExit) as stopped:
        guard.main()
    assert stopped.value.code == 2
    assert "argument --component: invalid choice: 'gtk'" in capsys.readouterr().err


RELEASED = dict(version='0.11.0', development=False, package_revision=2)


@pytest.mark.parametrize(('record', 'marker', 'wanted'), [
    # The installed service is the one of the app's build.
    (RELEASED, False, '0.11.0-2'),
    (dict(RELEASED, development=True), False, '0.11.0~dev-2'),
    # The service's own change is under way: what is installed says nothing yet.
    (dict(RELEASED, package_revision=1), True, '0.11.0-2'),
    (None, True, '0.11.0-2'),
])
def test_the_apps_package_goes_on_beside_the_service_of_its_build(
        guard, monkeypatch, record, marker, wanted):
    if record is not None:
        guard.RECORD.write_text(json.dumps(record))
    if marker:
        guard.FENCE.touch()
    monkeypatch.setattr(guard, 'running', lambda names=guard.MIXERS: [])
    monkeypatch.setattr(guard.os, 'getuid', lambda: 0)
    monkeypatch.setattr(guard.sys, 'argv',
                        ['guard', 'install', '--component', 'app', '--service', wanted])
    assert guard.main() == 0
    assert guard.APP_FENCE.exists()
    assert guard.FENCE.exists() is marker


@pytest.mark.parametrize(('record', 'found'), [
    # RPM goes on to the app's package although the service's was refused.
    (json.dumps(dict(RELEASED, package_revision=1)), '0.11.0-1'),
    (json.dumps(dict(RELEASED, version='0.10.2')), '0.10.2-2'),
    (json.dumps(dict(RELEASED, development=True)), '0.11.0~dev-2'),
    (None, 'none'), ('not a record', 'none'), ('[]', 'none'), ('{"version": "0.11.0"}', 'none'),
])
@pytest.mark.parametrize('fenced', [False, True])
def test_the_apps_package_is_refused_where_its_service_was(
        guard, monkeypatch, capsys, record, found, fenced):
    if record is not None:
        guard.RECORD.write_text(record)
    if fenced:
        guard.APP_FENCE.touch()
    monkeypatch.setattr(guard, 'running', lambda names=guard.MIXERS: [])
    monkeypatch.setattr(guard.os, 'getuid', lambda: 0)
    monkeypatch.setattr(guard.sys, 'argv',
                        ['guard', 'install', '--component', 'app', '--service', '0.11.0-2'])
    assert guard.main() == 1
    assert capsys.readouterr().err == (
        'oscmix-desk package: the desktop app of oscmix-desk 0.11.0-2 goes with the service '
        'of that build, which is neither installed nor being installed (found: %s)\n' % found)
    # Nothing of the app was changed: it starts as before, unless a change
    # before this one was left unfinished.
    assert guard.APP_FENCE.exists() is fenced
    assert not guard.FENCE.exists()


@pytest.mark.parametrize('arguments', [
    ['install', '--component', 'app'],                           # DEB and Arch ask nothing
    ['remove', '--component', 'app', '--service', '0.11.0-2'],   # asked of an install alone
])
def test_the_service_is_asked_for_only_by_an_install_of_the_app_that_names_it(
        guard, monkeypatch, arguments):
    guard.RECORD.write_text(json.dumps(dict(RELEASED, package_revision=1)))
    monkeypatch.setattr(guard, 'running', lambda names=guard.MIXERS: [])
    monkeypatch.setattr(guard.os, 'getuid', lambda: 0)
    monkeypatch.setattr(guard.sys, 'argv', ['guard', *arguments])
    assert guard.main() == 0


@pytest.mark.parametrize('record', [RELEASED, dict(RELEASED, development=True),
                                    dict(version='1.2.3', development=False,
                                         package_revision=14)])
def test_the_guard_names_a_build_as_the_package_builder_does(guard, record):
    spec = importlib.util.spec_from_file_location(
        'package_formats', repo_file('scripts', 'package_formats.py'))
    formats = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(formats)
    assert guard.build(record) == formats.deb_version(record)


@pytest.mark.parametrize(('component', 'said'), [
    ('app', ('oscmix-desk package: close the desktop app before changing its package; '
             'still running PIDs: 23\n')),
    ('core', ('oscmix-desk package: stop mixer services, manual sessions and companion '
              'mixers before changing the package; still running PIDs: 23\n')),
])
@pytest.mark.parametrize('action', ['check', 'install', 'remove'])
def test_a_running_app_keeps_its_package_and_the_services_from_changing(
        guard, monkeypatch, capsys, component, said, action):
    monkeypatch.setattr(guard, 'running',
                        lambda names=guard.MIXERS: ['23'] if 'oscmix-desk-app' in names else [])
    monkeypatch.setattr(guard, 'preserve_unowned',
                        lambda: pytest.fail('a busy change reached file maintenance'))
    monkeypatch.setattr(guard.os, 'getuid', lambda: 0)
    monkeypatch.setattr(guard.sys, 'argv', ['guard', action, '--component', component])
    assert guard.main() == 1
    assert capsys.readouterr().err == said
    assert not guard.APP_FENCE.exists()
    assert not guard.FENCE.exists()


def test_removing_the_app_cleans_the_bytecode_beside_its_files_only(
        guard, tmp_path, monkeypatch):
    app, vendor = guard.APP_CODE
    stray = [app / '__pycache__/board.cpython-313.pyc',
             app / 'ui/__pycache__/x.cpython-313.pyc',
             vendor / 'slint/__pycache__/models.cpython-313.pyc']
    kept = [app / 'board.py', vendor / 'slint/models.py',
            vendor / 'slint/__pycache__/note.txt']
    core = tmp_path / 'core-cache'
    monkeypatch.setattr(guard, 'CACHE', core)
    for path in [*stray, *kept, core / 'config.cpython-313.pyc']:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'fixture')
    monkeypatch.setattr(guard, 'running', lambda names=guard.MIXERS: [])
    monkeypatch.setattr(guard.os, 'getuid', lambda: 0)
    monkeypatch.setattr(guard.sys, 'argv', ['guard', 'remove', '--component', 'app'])
    assert guard.main() == 0
    assert not any(path.exists() for path in stray)
    assert all(path.read_bytes() == b'fixture' for path in kept)
    # An emptied cache folder goes, one with a file nobody generated stays.
    assert not (app / '__pycache__').exists()
    assert not (app / 'ui/__pycache__').exists()
    assert (vendor / 'slint/__pycache__').is_dir()
    assert (core / 'config.cpython-313.pyc').read_bytes() == b'fixture'


def test_installing_the_app_leaves_bytecode_alone(guard, monkeypatch):
    app, _vendor = guard.APP_CODE
    cached = app / '__pycache__/board.cpython-313.pyc'
    cached.parent.mkdir(parents=True)
    cached.write_bytes(b'fixture')
    monkeypatch.setattr(guard, 'running', lambda names=guard.MIXERS: [])
    monkeypatch.setattr(guard.os, 'getuid', lambda: 0)
    monkeypatch.setattr(guard.sys, 'argv', ['guard', 'install', '--component', 'app'])
    assert guard.main() == 0
    assert cached.read_bytes() == b'fixture'
