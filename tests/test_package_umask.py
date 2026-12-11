"""A package's modes do not follow the umask of whoever builds it.

The build gives folders and written files their modes through the umask, and
every tool it starts inherits it. Found on 2026-12-10: under 077 and under 0
`dpkg-deb` refused the control folder, and under 077 the RPM and the Arch
package were built with folders and files only root may open. Real packages
were built under 0, 022 and 077 in the distribution containers and compared
byte for byte; here the script runs up to the backend it is not given.
"""

import os
import shutil
import stat
import subprocess
import sys

import pytest
from support import repo_file


@pytest.mark.parametrize('mask', [0o000, 0o077])
def test_the_build_works_under_the_umask_022_whatever_the_builders_is(tmp_path, mask):
    tools, told = tmp_path / 'tools', tmp_path / 'told'
    tools.mkdir()
    # Git is the first tool the build starts: the stand-in notes the umask it
    # was started with and hands on to the real one.
    (tools / 'git').write_text(
        '#!/bin/sh\numask >> "$TOLD"\nexec %s "$@"\n' % shutil.which('git'))
    (tools / 'git').chmod(0o755)
    (tmp_path / 'no-backend').mkdir()
    output = tmp_path / 'output'
    done = subprocess.run(
        [sys.executable, str(repo_file('scripts/build-package.py')), '--format', 'deb',
         '--backend-source', str(tmp_path / 'no-backend'), '--output', str(output),
         '--development'],
        capture_output=True, text=True, check=False, cwd=tmp_path, timeout=120, umask=mask,
        env=dict(os.environ, PATH=str(tools) + os.pathsep + os.environ['PATH'],
                 TOLD=str(told)))
    # The build ends where it asks the folder for the backend's commit.
    assert done.returncode == 1
    assert 'backend preparation/check failed' in done.stderr
    assert stat.S_IMODE(output.stat().st_mode) == 0o755
    started = told.read_text().split()
    assert started
    assert set(started) == {'0022'}
