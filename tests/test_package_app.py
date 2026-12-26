"""What the builders of the desktop app's package tell the package tools.

The tools themselves are stand-ins here that keep what they were given;
real packages are built and installed in the distribution containers
(``scripts/qualify-distribution.py --native``).
"""

import hashlib
import json
import os
import re
import subprocess
import sys
from xml.etree import ElementTree

import pytest
from support import repo_file

LICENCE = ('GPL-3.0-or-later AND GPL-3.0-only AND 0BSD AND Apache-2.0 AND '
           'Apache-2.0 WITH LLVM-exception AND BSD-2-Clause AND BSD-3-Clause AND CC-BY-ND-4.0 '
           'AND CC-BY-SA-4.0 AND CC0-1.0 AND ISC AND MIT AND OFL-1.1 AND OFL-1.1-RFN AND '
           'Unicode-3.0 AND Unlicense AND Zlib')
LINKED = 'libc6 (>= 2.35), libfontconfig1 (>= 2.12.6), libstdc++6 (>= 5.2)'
TOOLS = {
    'dpkg': '#!/bin/sh\necho amd64\n',
    'dpkg-shlibdeps': '#!/bin/sh\necho "$@" > "$TOLD/shlibdeps"\n'
                      'echo "shlibs:Depends=%s"\n' % LINKED,
    'dpkg-deb': '#!/bin/sh\necho "$@" > "$TOLD/dpkg-deb"\nfor last; do :; done\n'
                'echo package > "$last"\n',
    'rpm': '#!/bin/sh\nprintf x86_64\n',
    'rpmbuild': '''#!/usr/bin/env python3
import os, re, sys
from pathlib import Path
Path(os.environ['TOLD'], 'rpmbuild').write_text('\\n'.join(sys.argv[1:]) + '\\n')
top = Path(next(word for word in sys.argv if word.startswith('_topdir ')).split(' ', 1)[1])
spec = Path(sys.argv[-1]).read_text()
name, version, release = (re.search('(?m)^%s: (.+)$' % field, spec)[1]
                          for field in ('Name', 'Version', 'Release'))
(top / 'RPMS/x86_64').mkdir(parents=True)
(top / 'RPMS/x86_64' / ('%s-%s-%s.x86_64.rpm' % (name, version, release))).write_text('package')
''',
    'makepkg': '''#!/usr/bin/env python3
import os, re, sys
from pathlib import Path
Path(os.environ['TOLD'], 'makepkg').write_text(' '.join(sys.argv[1:]) + '\\n')
recipe = Path('PKGBUILD').read_text()
name, version, release = (re.search('(?m)^%s=(.+)$' % field, recipe)[1]
                          for field in ('pkgname', 'pkgver', 'pkgrel'))
Path('%s-%s-%s-x86_64.pkg.tar.zst' % (name, version, release)).write_text('package')
''',
}
DRIVER = '''import json, platform, sys
from pathlib import Path
platform.machine = lambda: 'x86_64'
import package_app
root, stage, work, output = (Path(word) for word in sys.argv[2:6])
record = {'version': '0.11.0', 'development': sys.argv[6] == 'development',
          'package_revision': 2, 'source_date_epoch': 1700000000,
          'os_release': 'NAME="Debian"\\nID=debian\\nVERSION_ID="13"\\n'}
artifact = package_app.BUILD[sys.argv[1]](root, stage, work, output, record)
print(json.dumps({'artifact': artifact.name, 'record': record}))
'''


def built(tmp_path, kind, development=True):
    """Run one builder before the stand-in tools; what it made and said."""
    tools, told = tmp_path / 'tools', tmp_path / 'told'
    stage, work, output = tmp_path / 'stage', tmp_path / 'work', tmp_path / 'output'
    for directory in (tools, told, work, output):
        directory.mkdir()
    for name, text in TOOLS.items():
        (tools / name).write_text(text)
        (tools / name).chmod(0o755)
    module = stage / 'usr/lib/oscmix-desk/vendor/slint/slint.abi3.so'
    module.parent.mkdir(parents=True)
    module.write_bytes(b'the native module')
    (stage / 'usr/bin').mkdir(parents=True)
    (stage / 'usr/bin/oscmix-desk-app').write_text('#!/usr/bin/env python3\n')
    environment = dict(os.environ, PATH=str(tools) + os.pathsep + os.environ['PATH'],
                       TOLD=str(told), PYTHONPATH=str(repo_file('scripts')))
    done = subprocess.run(
        [sys.executable, '-c', DRIVER, kind, str(repo_file('packaging').parent), str(stage),
         str(work), str(output), 'development' if development else 'release'],
        env=environment, capture_output=True, text=True, check=False, timeout=120)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout), stage, work, output, told


def guarded(text, action, scriptlet=False, service=None):
    """Whether a script holds the package guard, told this action for the app."""
    arguments = [action, '--component', 'app', *(['--rpm-scriptlet'] if scriptlet else []),
                 *(['--service', service] if service else [])]
    return ('Keep package replacement/removal separate from running mixer processes' in text
            and 'args = parser.parse_args(%r)' % arguments in text)


def test_the_debian_package_asks_for_the_same_service_and_what_the_module_opens(tmp_path):
    said, stage, _work, output, told = built(tmp_path, 'deb')
    assert (stage / 'DEBIAN/control').read_text() == '''Package: oscmix-desk-app
Version: 0.11.0~dev-2
Architecture: amd64
Maintainer: oscmix-desk contributors <noreply@github.com>
Section: sound
Priority: optional
Pre-Depends: python3 (>= 3.12)
Depends: libc6 (>= 2.35), libfontconfig1 (>= 2.12.6), libstdc++6 (>= 5.2), oscmix-desk (= 0.11.0~dev-2), libxkbcommon0, libxkbcommon-x11-0, libwayland-client0, libwayland-egl1, libx11-6, libx11-xcb1, libxcursor1, libxi6, libxrender1
Recommends: libegl1, libgl1, pkexec
Breaks: oscmix-desk-gtk (<< 0.11.0~dev-2)
Replaces: oscmix-desk-gtk (<< 0.11.0~dev-2)
Homepage: https://github.com/relative23/oscmix-desk
Description: Mixer window of oscmix-desk for the RME Fireface UCX II
 The desktop app with the Slint toolkit it was tested with. It reaches
 the interface through the exactly matching oscmix-desk and takes the
 place of the GTK mixer. Installing starts nothing.
'''  # noqa: E501  (a control field is one line)
    # The module's needs are read from the staged module itself.
    assert (told / 'shlibdeps').read_text() == (
        '-O -e%s/usr/lib/oscmix-desk/vendor/slint/slint.abi3.so\n' % stage)
    assert said['artifact'] == 'oscmix-desk-app_0.11.0~dev-2_amd64_debian13.deb'
    assert (output / said['artifact']).read_text() == 'package\n'
    assert said['record']['package_version'] == '0.11.0~dev-2'
    assert said['record']['architecture'] == 'amd64'


def test_the_debian_scripts_fence_the_apps_package_and_finish_it(tmp_path):
    _said, stage, _work, _output, _told = built(tmp_path, 'deb', development=False)
    scripts = stage / 'DEBIAN'
    assert 'Version: 0.11.0-2\n' in (scripts / 'control').read_text()
    assert guarded((scripts / 'preinst').read_text(), 'install')
    assert guarded((scripts / 'prerm').read_text(), 'remove')
    assert (scripts / 'postinst').read_text() == '''#!/bin/sh
set -eu
if [ "$1" = configure ]; then
    /usr/lib/oscmix-desk/package-guard finish --component app
fi
'''
    # After a removal the service's helper may be gone: the end is in the script.
    removed = (scripts / 'postrm').read_text()
    assert removed.startswith('#!/bin/sh\nset -eu\ncase "$1" in\n  remove|purge)\n')
    assert guarded(removed, 'finish')
    for name in ('preinst', 'prerm', 'postinst', 'postrm'):
        assert (scripts / name).stat().st_mode & 0o777 == 0o755, name
    for name in ('preinst', 'prerm'):
        compile((scripts / name).read_text(), name, 'exec')


def test_the_rpm_names_the_service_the_libraries_and_the_package_it_replaces(tmp_path):
    said, _stage, _work, output, told = built(tmp_path, 'rpm')
    assert said['artifact'] == 'oscmix-desk-app-0.11.0-0.dev.2.x86_64_debian13.rpm'
    spec = (output / 'oscmix-desk-app-0.11.0-0.dev.2.x86_64_debian13.spec').read_text()
    assert spec.startswith('''Name: oscmix-desk-app
Version: 0.11.0
Release: 0.dev.2
Summary: Mixer window of oscmix-desk for the RME Fireface UCX II
License: %s
URL: https://github.com/relative23/oscmix-desk
Source0: payload.tar
Requires: oscmix-desk%%{?_isa} = 0.11.0-0.dev.2
Requires: python3 >= 3.12
Requires: libxkbcommon.so.0()(64bit)
Requires: libxkbcommon-x11.so.0()(64bit)
Requires: libwayland-client.so.0()(64bit)
Requires: libwayland-egl.so.1()(64bit)
Requires: libX11.so.6()(64bit)
Requires: libX11-xcb.so.1()(64bit)
Requires: libXcursor.so.1()(64bit)
Requires: libXi.so.6()(64bit)
Requires: libXrender.so.1()(64bit)
Recommends: libEGL.so.1()(64bit)
Recommends: libGL.so.1()(64bit)
Recommends: /usr/bin/pkexec
Obsoletes: oscmix-desk-gtk < 0.11.0-0.dev.2
Requires(pre): /usr/bin/python3
''' % LICENCE)
    # Nothing strips or rewrites the toolkit, and its module is no library
    # that another package could ask this one for.
    assert '\n%global __os_install_post %{nil}\n' in spec
    assert '\n%global __provides_exclude_from ^/usr/lib/oscmix-desk/vendor/.*$\n' in spec
    assert spec.endswith('''
%files
%defattr(-,root,root)
/usr/bin/oscmix-desk-app
/usr/lib/oscmix-desk/oscmix_desk_app
/usr/lib/oscmix-desk/vendor
/usr/lib/oscmix-desk/app-update
/usr/lib/oscmix-desk/signature-check.py
/usr/lib/oscmix-desk/archive-key.asc
/usr/share/polkit-1/actions/io.github.relative23.oscmix-desk.policy
/usr/share/oscmix-desk/app-package.json
/usr/share/applications/oscmix-desk-app.desktop
/usr/share/icons/hicolor/scalable/apps/oscmix.svg
%license /usr/share/licenses/oscmix-desk-app
''')
    sections = dict(re.findall(r'(?ms)^%(pre|preun|postun|posttrans)\n(.*?)(?=^%\w+\n)',
                               spec + '%end\n'))
    # RPM goes on with a package whose service was refused in the same
    # transaction: the app's package asks for the service of its build itself.
    assert guarded(sections['pre'].replace('%%', '%'), 'install', scriptlet=True,
                   service='0.11.0~dev-2')
    assert guarded(sections['preun'].replace('%%', '%'), 'remove', scriptlet=True)
    assert guarded(sections['postun'].replace('%%', '%'), 'finish', scriptlet=True)
    # Only a removal, not an upgrade, runs the two removal scripts.
    assert sections['preun'].startswith('if [ "$1" -eq 0 ]; then\n')
    assert sections['postun'].startswith('if [ "$1" -eq 0 ]; then\n')
    assert sections['posttrans'].strip() == (
        '/usr/lib/oscmix-desk/package-guard finish --component app --rpm-scriptlet')
    assert '@' not in re.sub(r"(?s)<<'PYTHON_GUARD'.*?PYTHON_GUARD", '', spec)
    assert (told / 'rpmbuild').read_text().splitlines()[0] == '-bb'
    assert said['record']['package_version'] == '0.11.0-0.dev.2'
    assert said['record']['architecture'] == 'x86_64'


def test_the_arch_package_takes_the_companions_place(tmp_path):
    said, _stage, work, output, told = built(tmp_path, 'arch')
    assert said['artifact'] == 'oscmix-desk-app-0.11.0.dev-2-x86_64.pkg.tar.zst'
    payload = hashlib.sha256((work / 'arch/payload.tar').read_bytes()).hexdigest()
    recipe = (output / 'oscmix-desk-app-0.11.0.dev-2-x86_64.pkg.tar.zst.PKGBUILD').read_text()
    assert recipe == '''pkgname=oscmix-desk-app
pkgver=0.11.0.dev
pkgrel=2
pkgdesc='Mixer window of oscmix-desk for the RME Fireface UCX II'
arch=(x86_64)
url='https://github.com/relative23/oscmix-desk'
license=(GPL-3.0-or-later GPL-3.0-only 0BSD Apache-2.0 'Apache-2.0 WITH LLVM-exception' BSD-2-Clause BSD-3-Clause CC-BY-ND-4.0 CC-BY-SA-4.0 CC0-1.0 ISC MIT OFL-1.1 OFL-1.1-RFN Unicode-3.0 Unlicense Zlib)
depends=(oscmix-desk=0.11.0.dev-2 'python>=3.12' glibc libgcc libstdc++ fontconfig freetype2 libxkbcommon libxkbcommon-x11 wayland libx11 libxcursor libxi libxrender libglvnd)
optdepends=('polkit: install a new version from the app')
conflicts=('oscmix-desk-gtk')
replaces=('oscmix-desk-gtk')
options=('!debug' '!strip')
install=oscmix-desk.install
source=('payload.tar')
sha256sums=('%s')
package() {
    cp -a "$srcdir/usr" "$pkgdir/"
}
''' % payload  # noqa: E501  (an array is one line)
    script = (work / 'arch/oscmix-desk.install').read_text()
    assert script.startswith('''#!/bin/bash
post_install() {
    /usr/lib/oscmix-desk/package-guard finish --component app || return 1
}
post_upgrade() { post_install; }
post_remove() {
''')
    parts = dict(re.findall(r'(?ms)^(post_remove|_oscmix_prepare|pre_remove)\(\) \{\n(.*?)^\}',
                            script))
    assert guarded(parts['post_remove'], 'finish')
    assert guarded(parts['_oscmix_prepare'], 'install')
    assert guarded(parts['pre_remove'], 'remove')
    assert 'pre_install() { _oscmix_prepare; }\npre_upgrade() { _oscmix_prepare; }\n' in script
    # The matching service is needed where the package is installed, not here.
    assert (told / 'makepkg').read_text() == '--noconfirm --nodeps\n'
    assert said['record']['package_version'] == '0.11.0.dev-2'


def test_arch_refuses_a_change_of_the_apps_package_before_the_transaction():
    hook = repo_file('packaging/01-oscmix-desk-app-maintenance.hook').read_text()
    assert hook == '''[Trigger]
Operation = Install
Operation = Upgrade
Operation = Remove
Type = Package
Target = oscmix-desk-app

[Action]
Description = Refusing changes to the mixer app while it is running
When = PreTransaction
Exec = /usr/lib/oscmix-desk/package-guard remove --component app
AbortOnFail
'''
    # The hook has to be there before the app's package changes: the service's has it.
    formats = repo_file('scripts/package_formats.py').read_text()
    assert ("('00-oscmix-desk-maintenance.hook', '01-oscmix-desk-app-maintenance.hook')"
            in formats)
    # pacman runs hooks in the order of their names, and a hook that refuses
    # ends the run: the service's is asked first, so that the app's has set
    # no marker where the service's package refuses a change of both.
    hooks = sorted(path.name for path in repo_file('packaging').glob('*.hook'))
    assert hooks == ['00-oscmix-desk-maintenance.hook',
                     '01-oscmix-desk-app-maintenance.hook']


def test_the_licence_field_names_every_licence_in_the_package():
    found = {'GPL-3.0-or-later', 'OFL-1.1'}  # the project's own files, the font Archivo
    for part in json.loads(repo_file('packaging/slint-components.json').read_text())[
            'components']:
        if 'LicenseRef-Slint' in part['licence']:
            found.add('GPL-3.0-only')  # the one of Slint's three that the package takes
            continue
        kept = part['licence'].replace('Apache-2.0 WITH LLVM-exception', 'with-exception')
        found.update(word for word in re.split(r'[ ()]+', kept)
                     if word and word not in ('OR', 'AND'))
    assert 'WITH' not in found
    found.remove('with-exception')
    found.add('Apache-2.0 WITH LLVM-exception')
    # What Slint's map names beyond its components: icons, its logo, the font Inter.
    pins = json.loads(repo_file('packaging/slint-wheels.json').read_text())
    found.update(name.removeprefix('slint/LICENSES/').removesuffix('.txt')
                 for name in pins['texts'] if name.startswith('slint/LICENSES/'))
    assert sorted(found) == sorted(LICENCE.split(' AND '))


def test_a_file_the_package_tool_changed_stops_the_build(tmp_path):
    code = '''import package_app
staged = {'usr/bin/oscmix-desk-app': 'aa', 'usr/lib/oscmix-desk/vendor/slint/slint.abi3.so': 'bb',
          'usr/share/oscmix-desk/app-package.json': 'cc'}
package_app.unchanged({'staged_payload': staged, 'payload': dict(staged, extra='dd')})
for packaged in (dict(staged, **{'usr/lib/oscmix-desk/vendor/slint/slint.abi3.so': 'stripped'}),
                 {name: digest for name, digest in staged.items() if 'json' not in name}):
    try:
        package_app.unchanged({'staged_payload': staged, 'payload': packaged})
    except ValueError as error:
        print(error)
'''
    done = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True,
                          check=True, env=dict(os.environ, PYTHONPATH=str(repo_file('scripts'))))
    assert done.stdout == (
        'the package does not hold these files as they were staged: '
        'usr/lib/oscmix-desk/vendor/slint/slint.abi3.so\n'
        'the package does not hold these files as they were staged: '
        'usr/share/oscmix-desk/app-package.json\n')


def test_the_packages_record_names_the_toolkit_of_this_machine(tmp_path):
    (tmp_path / 'packaging').mkdir()
    (tmp_path / 'packaging/slint-wheels.json').write_text(json.dumps({
        'version': '9.8.7', 'wheels': {
            'x86_64': {'file': 'slint-9.8.7-x86_64.whl', 'sha256': 'aa11', 'url': 'https://x'},
            'aarch64': {'file': 'slint-9.8.7-aarch64.whl', 'sha256': 'bb22', 'url': 'https://a'},
        }}))
    code = ("import json, platform, sys; from pathlib import Path; import package_app\n"
            "platform.machine = lambda: 'aarch64'\n"
            "print(json.dumps(package_app.toolkit(Path(sys.argv[1]))))")
    done = subprocess.run([sys.executable, '-c', code, str(tmp_path)], capture_output=True,
                          text=True, check=True,
                          env=dict(os.environ, PYTHONPATH=str(repo_file('scripts'))))
    assert json.loads(done.stdout) == {'version': '9.8.7', 'wheel': 'slint-9.8.7-aarch64.whl',
                                       'sha256': 'bb22'}


def test_the_installed_record_of_the_app_has_its_own_name(tmp_path):
    code = ("import sys; from pathlib import Path; import package_formats\n"
            "for component in ('core', 'app'):\n"
            "    package_formats.installed_metadata(Path(sys.argv[1]), "
            "{'component': component})")
    # The stage of the app comes without the folder of the records.
    subprocess.run([sys.executable, '-c', code, str(tmp_path)], check=True,
                   env=dict(os.environ, PYTHONPATH=str(repo_file('scripts'))))
    assert sorted(path.name for path in (tmp_path / 'usr/share/oscmix-desk').iterdir()) == [
        'app-package.json', 'package.json']
    assert json.loads((tmp_path / 'usr/share/oscmix-desk/app-package.json').read_text()) == {
        'component': 'app'}


@pytest.mark.parametrize(('options', 'said'), [
    (['--backend-source', '.', '--with-app'], '--with-app and --slint-wheel go together'),
    (['--backend-source', '.', '--slint-wheel', 'slint.whl'],
     '--with-app and --slint-wheel go together'),
    (['--repository-client-only', '--with-app', '--slint-wheel', 'slint.whl'],
     '--repository-client-only cannot build app or Arch packages'),
])
def test_the_app_is_built_only_with_its_toolkit_and_beside_the_service(tmp_path, options, said):
    done = subprocess.run(
        [sys.executable, str(repo_file('scripts/build-package.py')), '--format', 'deb',
         '--output', str(tmp_path / 'output'), '--development', *options],
        capture_output=True, text=True, check=False, cwd=tmp_path, timeout=120)
    assert done.returncode == 2
    assert done.stderr.endswith('build-package.py: error: %s\n' % said)
    assert not (tmp_path / 'output').exists()


def test_the_package_brings_what_the_update_key_runs_as_root(tmp_path):
    stage = ('import sys; from pathlib import Path; import package_app; '
             'package_app.updater(*map(Path, sys.argv[1:]))')
    subprocess.run([sys.executable, '-c', stage, str(repo_file('packaging').parent),
                    str(tmp_path)], check=True, timeout=60,
                   env=dict(os.environ, PYTHONPATH=str(repo_file('scripts'))))
    staged = {str(path.relative_to(tmp_path)): (path.read_bytes(), path.stat().st_mode & 0o7777)
              for path in tmp_path.rglob('*') if path.is_file()}
    policy = 'io.github.relative23.oscmix-desk.policy'
    assert staged == {
        'usr/lib/oscmix-desk/app-update': (repo_file('packaging/app-update').read_bytes(), 0o755),
        'usr/lib/oscmix-desk/signature-check.py': (
            repo_file('packaging/repository/verify.py').read_bytes(), 0o644),
        'usr/lib/oscmix-desk/archive-key.asc': (
            repo_file('packaging/keys/oscmix-desk-archive.asc').read_bytes(), 0o644),
        'usr/share/polkit-1/actions/' + policy: (repo_file('packaging', policy).read_bytes(),
                                                 0o644)}
    # The helper finds the other two where they are staged, and runs with the
    # system's Python, which takes nothing from the caller's environment.
    helper = staged['usr/lib/oscmix-desk/app-update'][0].decode()
    assert helper.startswith('#!/usr/bin/python3 -I\n')
    assert "HERE = Path('/usr/lib/oscmix-desk')" in helper
    assert "HERE / 'archive-key.asc'" in helper
    assert "HERE / 'signature-check.py'" in helper


def test_the_system_asks_for_an_administrator_every_time():
    text = repo_file('packaging/io.github.relative23.oscmix-desk.policy').read_text()
    [action] = ElementTree.fromstring(text).findall('action')  # noqa: S314 -- our own file
    assert action.get('id') == 'io.github.relative23.oscmix-desk.update'
    # Without "_keep" the answer counts once; nobody gets by without one.
    assert {each.tag: each.text for each in action.find('defaults')} == {
        'allow_any': 'auth_admin', 'allow_inactive': 'auth_admin', 'allow_active': 'auth_admin'}
    [path] = action.findall('annotate')
    assert (path.get('key'), path.text) == (
        'org.freedesktop.policykit.exec.path', '/usr/lib/oscmix-desk/app-update')
    assert 'new version of oscmix-desk' in action.find('message').text
