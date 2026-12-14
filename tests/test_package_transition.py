"""The transitional DEB of the former GTK companion (scripts/package_transition.py).

dpkg and dpkg-deb are stand-ins that keep what they were given; the real
package is built, installed by `apt upgrade` and removed in the
distribution containers (tests/package_lifecycle.py).
"""

import json
import os
import subprocess
import sys

from support import repo_file

TOOLS = {
    'dpkg': '#!/bin/sh\necho amd64\n',
    'dpkg-deb': '#!/bin/sh\necho "$@" > "$TOLD/dpkg-deb"\nfor last; do :; done\n'
                'echo package > "$last"\n',
}
DRIVER = '''import json, sys
from pathlib import Path
import package_transition
root, stage, output = (Path(word) for word in sys.argv[1:4])
record = {'version': '0.11.0', 'development': True, 'package_revision': 2,
          'source_date_epoch': 1700000000,
          'os_release': 'NAME="Debian"\\nID=debian\\nVERSION_ID="13"\\n'}
said = package_transition.stage(root, stage)
artifact = package_transition.deb(stage, output, record)
print(json.dumps({'said': said, 'artifact': artifact.name, 'record': record}))
'''


def test_the_package_needs_the_app_of_its_version_and_holds_only_its_notice(tmp_path):
    tools, told, stage, output = (tmp_path / name for name in ('tools', 'told', 'stage', 'output'))
    for directory in (tools, told, output):
        directory.mkdir()
    for name, text in TOOLS.items():
        (tools / name).write_text(text)
        (tools / name).chmod(0o755)
    environment = dict(os.environ, PATH=str(tools) + os.pathsep + os.environ['PATH'],
                       TOLD=str(told), PYTHONPATH=str(repo_file('scripts')))
    done = subprocess.run([sys.executable, '-c', DRIVER, str(repo_file('packaging').parent),
                           str(stage), str(output)], env=environment, capture_output=True,
                          text=True, check=False, timeout=60)
    assert done.returncode == 0, done.stderr
    result = json.loads(done.stdout)
    assert (stage / 'DEBIAN/control').read_text() == '''Package: oscmix-desk-gtk
Version: 0.11.0~dev-2
Architecture: amd64
Maintainer: oscmix-desk contributors <noreply@github.com>
Section: oldlibs
Priority: optional
Depends: oscmix-desk-app (= 0.11.0~dev-2)
Homepage: https://github.com/relative23/oscmix-desk
Description: transitional package for oscmix-desk-app
 The GTK mixer of oscmix-desk is replaced by its desktop app,
 oscmix-desk-app. This package brings the app on an upgrade and holds
 nothing else. It can be removed safely.
'''
    held = sorted(str(path.relative_to(stage)) for path in stage.rglob('*') if path.is_file())
    assert held == ['DEBIAN/control', 'DEBIAN/postinst', 'usr/share/doc/oscmix-desk-gtk/copyright']
    # The companion's guard set its marker before it was replaced; this clears it.
    assert (stage / 'DEBIAN/postinst').read_text() == (
        '#!/bin/sh\nset -eu\nif [ "$1" = configure ]; then\n'
        '    rm -f /var/lib/oscmix-desk/gtk-package-update\nfi\n')
    assert (stage / 'DEBIAN/postinst').stat().st_mode & 0o777 == 0o755
    assert (stage / 'usr/share/doc/oscmix-desk-gtk/copyright').read_bytes() == (
        repo_file('COPYRIGHT').read_bytes())
    assert result['said'] == 'staged usr/share/doc/oscmix-desk-gtk/copyright'
    assert result['artifact'] == 'oscmix-desk-gtk_0.11.0~dev-2_amd64_debian13.deb'
    assert (result['record']['package_version'], result['record']['architecture']) == (
        '0.11.0~dev-2', 'amd64')
    assert (told / 'dpkg-deb').read_text().split()[:3] == [
        '--build', '--root-owner-group', '--uniform-compression']

