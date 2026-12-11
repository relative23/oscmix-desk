"""The vendor payload runs from its final layout and starts nothing while staged."""

import os
import subprocess
import sys

from support import repo_file
from test_install_sh import backend_identity_stub

from oscmix_desk import __version__


def test_stage_runs_and_does_not_activate_a_new_desk(tmp_path):
    project = repo_file('scripts/stage-install.sh').parent.parent
    backend = tmp_path / 'backend'
    backend.mkdir()
    for name in ('oscmix', 'alsaseqio'):
        binary = backend / name
        binary.write_text(backend_identity_stub())
        binary.chmod(0o755)
    (backend / 'LICENSE').write_text('backend license fixture\n')
    (backend / '.oscmix-desk-source.json').write_text('{"fixture": true}\n')
    stage = tmp_path / 'stage'
    result = subprocess.run(['bash', str(project / 'scripts/stage-install.sh'),
                             '--destdir', str(stage), '--backend', str(backend)],
                            capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    env = dict(os.environ)
    version = subprocess.run([sys.executable, str(stage / 'usr/bin/oscmix-session'),
                              '--version'], env=env, capture_output=True, text=True, check=True)
    assert version.stdout.strip() == __version__
    assert (stage / 'usr/bin/oscmix-setup').is_file()
    unit = (stage / 'usr/lib/systemd/user/oscmix.service').read_text()
    assert 'ExecStart=/usr/bin/oscmix-session' in unit
    assert unit.count('ConditionPathExists=%E/oscmix/service-allowed') == 1
    # Only a change of the service's own package keeps the service from starting.
    assert [line for line in unit.splitlines() if line.startswith('ConditionPathExists=!')] \
        == ['ConditionPathExists=!/var/lib/oscmix-desk/package-update']
    assert not list(stage.rglob('service-allowed'))
    assert not list(stage.rglob('routing.conf'))
    assert not list(stage.rglob('*.wants'))
    resume = stage / 'usr/lib/systemd/system/oscmix-resume.service'
    assert resume.read_bytes() == (project / 'systemd/oscmix-resume.service').read_bytes()
    assert (stage / 'usr/lib/systemd/system-sleep/oscmix').stat().st_mode & 0o111
    assert not (stage / 'usr/share/applications/oscmix-gtk.desktop').exists()


def test_stage_refuses_to_merge_into_an_existing_installation(tmp_path):
    (tmp_path / 'existing').write_text('keep\n')
    result = subprocess.run(['bash', str(repo_file('scripts/stage-install.sh')),
                             '--destdir', str(tmp_path), '--backend', str(tmp_path)],
                            capture_output=True, text=True, check=False)
    assert result.returncode != 0
    assert 'not empty' in result.stderr
    assert (tmp_path / 'existing').read_text() == 'keep\n'


def test_a_backend_built_with_the_gtk_mixer_stages_none_of_it(tmp_path):
    backend = tmp_path / 'backend'
    (backend / 'gtk').mkdir(parents=True)
    for name in ('oscmix', 'alsaseqio', 'gtk/oscmix-gtk'):
        (backend / name).write_text(backend_identity_stub())
        (backend / name).chmod(0o755)
    (backend / 'LICENSE').write_text('backend license\n')
    (backend / '.oscmix-desk-source.json').write_text('{"fixture": true}\n')
    (backend / 'gtk/oscmix.gschema.xml').write_text('<schemalist/>\n')
    stage = tmp_path / 'stage'
    subprocess.run(['bash', str(repo_file('scripts/stage-install.sh')),
                    '--destdir', str(stage), '--backend', str(backend)],
                   capture_output=True, text=True, check=True)
    assert sorted(path.name for path in (stage / 'usr/bin').iterdir()) == [
        'alsaseqio', 'oscmix', 'oscmix-launch', 'oscmix-session', 'oscmix-setup']
    assert not (stage / 'usr/share/glib-2.0').exists()
    assert not (stage / 'usr/share/applications').exists()
    assert not (stage / 'usr/share/icons').exists()


def test_the_companion_can_no_longer_be_staged(tmp_path):
    for option in ('--with-gtk', '--gtk-only'):
        result = subprocess.run(['bash', str(repo_file('scripts/stage-install.sh')),
                                 '--destdir', str(tmp_path / 'stage'), '--backend',
                                 str(tmp_path), option],
                                capture_output=True, text=True, check=False)
        assert result.returncode == 2
        assert result.stderr == 'unknown option: ' + option + '\n'
