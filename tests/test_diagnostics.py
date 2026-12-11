"""Host diagnosis uses identity evidence and does not control the host."""

import subprocess
import sys
from types import SimpleNamespace

import pytest

from oscmix_desk import desktop, diagnostics

# Exact endpoint, kernel owner and bridge association: test_control_identity.py.


@pytest.mark.parametrize('failure', [OSError('denied'), subprocess.TimeoutExpired('query', 3)])
def test_query_errors_are_bounded_and_actionable(monkeypatch, diagnostic_query, failure):
    def fail(*_args, **_kwargs):
        raise failure
    monkeypatch.setattr(subprocess, 'run', fail)
    with pytest.raises(OSError, match="gsettings"):
        diagnostic_query(['gsettings', 'list-recursively', 'oscmix'])


def test_query_is_an_argument_array_and_checks_exit_status(monkeypatch, diagnostic_query):
    calls = []
    answer = SimpleNamespace(returncode=0, stdout='  value\n', stderr='')
    monkeypatch.setattr(subprocess, 'run', lambda args, **kw:
                        calls.append((args, kw)) or answer)
    assert diagnostic_query(['systemctl', '--user', 'show']) == 'value'
    assert calls[0][1]['timeout'] == 3
    assert 'shell' not in calls[0][1]
    answer.returncode = 2
    with pytest.raises(OSError, match='exited 2'):
        diagnostic_query(['systemctl'])
    answer.stderr = 'specific error'
    with pytest.raises(OSError, match='specific error'):
        diagnostic_query(['systemctl'])


def test_query_captures_real_process_output_and_replaces_unusable_text(diagnostic_query):
    """Exercise subprocess semantics, without querying any host service or setting."""
    command = [sys.executable, '-c',
               ("import os,sys; os.write(1,b'  observed\\xff\\n'); "
                "os.write(2,b'problem \\xff'); sys.exit(int(sys.argv[1]))")]
    assert diagnostic_query([*command, '0']) == 'observed\ufffd'
    with pytest.raises(OSError, match='problem \ufffd'):
        diagnostic_query([*command, '7'])


def test_service_query_does_not_infer_verification(monkeypatch):
    monkeypatch.setattr(diagnostics, 'query', lambda _: 'LoadState=loaded\nActiveState=active\n')
    assert diagnostics.service_status()['ActiveState'] == 'active'
    monkeypatch.setattr(diagnostics, 'query', lambda _: 'MainPID=42\n')
    assert diagnostics.service_status()['state'] == 'unknown'


def test_service_query_failure_is_unavailable():
    assert diagnostics.service_status()['state'] == 'unavailable'


APP = 'oscmix-desk-app 9.8.7\nSlint 1.19.1b1'


@pytest.fixture
def service_version(monkeypatch):
    monkeypatch.setattr(desktop, '__version__', '9.8.7')


def test_the_app_is_asked_for_its_version_without_a_display_or_connection(
        monkeypatch, service_version):
    calls = []
    monkeypatch.setattr(desktop, 'query', lambda argv: calls.append(argv) or APP)
    assert desktop.inspect_desktop('/app') == desktop.DesktopStatus(
        '/app', None, '9.8.7', '1.19.1b1')
    assert calls == [['/app', '--version']]


@pytest.mark.parametrize('content', [
    '', 'ODK1', 'oscmix-desk-app', 'oscmix-desk-app 9.8.7', 'oscmix-desk-app 9.8.7\nSlint',
    'oscmix-gtk 9.8.7\nSlint 1.19.1b1', 'oscmix-desk-app 9.8.7 more\nSlint 1.19.1b1',
    'oscmix-desk-app 9.8.7\nSlint 1.19.1b1 more', 'oscmix-desk-app 9.8.7\nSlint 1.19.1b1\nmore',
    'said first\noscmix-desk-app 9.8.7\nSlint 1.19.1b1', 'oscmix-desk-app 9.8.7\nslint 1.19.1b1'])
def test_an_answer_that_is_not_the_apps_is_not_accepted(monkeypatch, service_version, content):
    monkeypatch.setattr(desktop, 'query', lambda _: content)
    assert desktop.inspect_desktop('/app') == desktop.DesktopStatus(
        '/app', "the desktop app's answer to --version is not understood")


def test_an_app_of_another_version_than_the_service_is_a_problem(monkeypatch, service_version):
    monkeypatch.setattr(desktop, 'query', lambda _: 'oscmix-desk-app 9.8.6\nSlint 1.19.1b1')
    assert desktop.inspect_desktop('/app') == desktop.DesktopStatus(
        '/app', 'the desktop app is of version 9.8.6, this service of 9.8.7; '
        'install both from one build', '9.8.6', '1.19.1b1')


def test_an_app_without_its_toolkit_is_a_problem(monkeypatch, service_version):
    monkeypatch.setattr(desktop, 'query', lambda _: 'oscmix-desk-app 9.8.7\nSlint not found')
    assert desktop.inspect_desktop('/app') == desktop.DesktopStatus(
        '/app', 'the desktop app does not find its toolkit, Slint; install its package again',
        '9.8.7', None)


@pytest.mark.parametrize('override', [False, True])
def test_the_inspection_resolves_the_actual_command_before_it_asks(
        tmp_path, monkeypatch, service_version, override):
    binary = tmp_path / ('selected-app' if override else 'oscmix-desk-app')
    binary.write_text('#!/bin/sh\nexit 0\n')
    binary.chmod(0o755)
    monkeypatch.delenv('OSCMIX_BIN_APP', raising=False)
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setenv('PATH', str(tmp_path))
    if override:
        monkeypatch.setenv('OSCMIX_BIN_APP', str(binary))
    calls = []
    monkeypatch.setattr(desktop, 'query', lambda argv: calls.append(argv) or APP)
    result = desktop.inspect_desktop()
    assert result.command == str(binary)
    assert result.problem is None
    assert calls == [[str(binary), '--version']]


def test_a_missing_app_is_diagnosed_before_anything_is_asked(monkeypatch):
    monkeypatch.setattr(desktop, 'resolve_binary', lambda *_: None)
    monkeypatch.setattr(desktop, 'query', lambda _: pytest.fail('asked a command'))
    assert desktop.inspect_desktop() == desktop.DesktopStatus(
        None, 'oscmix-desk-app is not installed; the package of that name brings the mixer '
              'window')


def test_service_query_preserves_all_requested_status_fields(monkeypatch):
    from oscmix_desk.constants import SERVICE_UNIT

    fields = {
        'LoadState': 'loaded', 'ActiveState': 'active', 'UnitFileState': 'enabled',
        'MainPID': '42', 'StatusText': 'waiting for device',
        'FragmentPath': '/usr/lib/systemd/user/oscmix.service',
        # What the desktop app's start of the service is checked against.
        'ExecStart': '/usr/bin/oscmix-session', 'Environment': 'OSCMIX_CONFIG=/desk',
        'EnvironmentFiles': '/etc/private-desk', 'UnsetEnvironment': 'XDG_CONFIG_HOME',
    }

    def query(argv):
        assert argv[:4] == ['systemctl', '--user', 'show', '--no-pager']
        assert argv[-1] == SERVICE_UNIT
        requested = argv[4].removeprefix('--property=').split(',')
        assert sorted(requested) == sorted(fields)
        return '\n'.join(key + '=' + fields[key] for key in requested)

    monkeypatch.setattr(diagnostics, 'query', query)
    assert diagnostics.service_status() == {'state': 'observed', **fields}


@pytest.mark.parametrize('missing', ['LoadState', 'ActiveState'])
def test_service_report_missing_either_required_state_is_unknown(monkeypatch, missing):
    values = {'LoadState': 'loaded', 'ActiveState': 'active'}
    values.pop(missing)
    monkeypatch.setattr(diagnostics, 'query',
                        lambda _: '\n'.join(k + '=' + v for k, v in values.items()))
    assert diagnostics.service_status() == {
        'state': 'unknown', 'detail': 'incomplete systemd service report'}


@pytest.mark.parametrize('source', ['registration', 'manager'])
def test_unavailable_service_report_retains_the_failure_detail(monkeypatch, source):
    from oscmix_desk import hostservice

    def fail(*_args):
        raise OSError('cannot read selected manager')

    if source == 'registration':
        monkeypatch.setattr(hostservice, 'registered', fail)
    else:
        monkeypatch.setattr(diagnostics, 'query', fail)
    assert diagnostics.service_status() == {
        'state': 'unavailable', 'detail': 'cannot read selected manager'}


def test_an_app_that_cannot_be_run_is_a_diagnostic():
    # The suite answers every host query with a failure of its own.
    assert desktop.inspect_desktop('/app') == desktop.DesktopStatus(
        '/app', 'cannot ask the desktop app for its version: '
        'host query isolated by the test suite')


def enabled():
    return {'LoadState': 'loaded', 'UnitFileState': 'enabled',
            'ExecStart': '{ path=/usr/bin/oscmix-session ; argv[]=/usr/bin/oscmix-session ; '
                         'ignore_errors=no ; }'}


@pytest.mark.parametrize(('change', 'message'), [
    ({'LoadState': 'not-found'}, 'manual'),
    ({'UnitFileState': 'disabled'}, 'not enabled'),
    ({'EnvironmentFiles': '/etc/custom'}, 'environment files'),
    ({'UnsetEnvironment': 'XDG_CONFIG_HOME'}, 'unsets environment'),
    ({'ExecStart': 'unknown'}, 'custom or unknown'),
    ({'ExecStart': 'argv[]=/usr/bin/oscmix-session --config /other ; ignore_errors=no'}, 'custom'),
])
def test_the_desktop_app_never_starts_an_unapproved_or_custom_session(change, message):
    assert message in diagnostics.service_start_problem(None, {**enabled(), **change})


def test_service_and_desktop_app_must_resolve_the_same_desk(tmp_path, monkeypatch):
    path = tmp_path / 'routing.conf'
    path.write_text('')
    monkeypatch.setenv('HOME', str(tmp_path))
    monkeypatch.setattr(diagnostics, 'query', lambda _:
                        'HOME=%s\nOSCMIX_CONFIG=%s\n' % (tmp_path, path))
    assert diagnostics.service_start_problem(path, enabled()) is None
    changed = {**enabled(), 'Environment': 'OSCMIX_CONFIG=/other'}
    assert 'different' in diagnostics.service_start_problem(path, changed)
    monkeypatch.setattr(diagnostics, 'query', lambda _: 'HOME=/someone-else\n')
    assert 'different' in diagnostics.service_start_problem(path, enabled())


def test_unreadable_service_environment_is_not_permission_to_start(monkeypatch):
    def unreadable(_argv):
        raise OSError('no user manager')

    monkeypatch.setattr(diagnostics, 'query', unreadable)
    assert 'cannot establish' in diagnostics.service_start_problem(None, enabled())


def test_missing_service_command_cannot_be_treated_as_the_default_session():
    service = enabled()
    service.pop('ExecStart')
    assert 'unknown service command' in diagnostics.service_start_problem(None, service)


@pytest.mark.parametrize('source', ['manager', 'unit'])
def test_the_desk_s_path_is_compared_with_spaces_and_equals(tmp_path, monkeypatch, source):
    path = tmp_path / 'desk space=a=b.conf'
    path.write_text('')
    monkeypatch.setenv('HOME', str(tmp_path))
    manager_path = path if source == 'manager' else tmp_path / 'other.conf'
    monkeypatch.setattr(diagnostics, 'query', lambda _:
                        'HOME=%s\nOSCMIX_CONFIG=%s\n' % (tmp_path, manager_path))
    service = enabled()
    if source == 'unit':
        service['Environment'] = '"OSCMIX_CONFIG=%s"' % path
    assert diagnostics.service_start_problem(path, service) is None
    assert 'different' in diagnostics.service_start_problem(tmp_path / 'other.conf', service)


@pytest.mark.parametrize('changed', [None, {'Maintenance': 'true'}, {'UserID': '0'},
                                    {'ConfiguredHome': '/other/home'},
                                    {'Configuration': '/other/desk'},
                                    {'ActiveState': 'inactive'}])
@pytest.mark.parametrize('manager', ['openrc', 'runit'])
def test_a_host_service_must_be_this_user_s_ready_desk(tmp_path, monkeypatch, changed, manager):
    import os

    desk = tmp_path / 'routing.conf'
    desk.write_text('')
    monkeypatch.setenv('HOME', str(tmp_path))
    report = dict(LoadState='loaded', UnitFileState='enabled', manager=manager,
                  Maintenance='false', UserID=str(os.getuid()), ConfiguredHome=str(tmp_path),
                  Configuration=str(desk), ActiveState='active')
    report.update(changed or {})
    problem = diagnostics.service_start_problem(desk, report)
    assert bool(problem) == bool(changed)
    assert diagnostics.service_start_problem(None, report) is not None
