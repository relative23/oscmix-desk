"""The desktop app's package: the app with the toolkit it was tested with.

It needs the exactly matching service beside it, declares what the
toolkit's native module needs of the system, and takes the place of the
GTK companion. Installing it starts nothing.
"""

import json
import platform
import shlex
import shutil

from package_formats import (
    arch_recipe,
    arch_version,
    deb_version,
    dpkg_deb,
    guard,
    makepkg,
    rpm_tree,
    rpmbuild,
    run,
)

NAME = 'oscmix-desk-app'
#: The package this one takes the place of: both hold the application's icon.
REPLACED = 'oscmix-desk-gtk'
#: The toolkit's native module. What it is linked against, the package
#: tools read from it; what it opens by name at run time is listed below.
MODULE = 'usr/lib/oscmix-desk/vendor/slint/slint.abi3.so'
#: The libraries the module opens for a window, on Wayland and on X11.
WINDOW = ('libxkbcommon.so.0', 'libxkbcommon-x11.so.0', 'libwayland-client.so.0',
          'libwayland-egl.so.1', 'libX11.so.6', 'libX11-xcb.so.1', 'libXcursor.so.1',
          'libXi.so.6', 'libXrender.so.1')
#: The libraries it opens to draw through the graphics card; without them
#: it draws by itself.
GRAPHICS = ('libEGL.so.1', 'libGL.so.1')
#: The same libraries by the names of their packages.
DEB_WINDOW = ('libxkbcommon0', 'libxkbcommon-x11-0', 'libwayland-client0', 'libwayland-egl1',
              'libx11-6', 'libx11-xcb1', 'libxcursor1', 'libxi6', 'libxrender1')
DEB_GRAPHICS = ('libegl1', 'libgl1')
#: Arch knows no recommended package: the small library that finds a
#: graphics driver is needed, the driver is not.
ARCH_NEEDED = ('python>=3.12', 'glibc', 'libgcc', 'libstdc++', 'fontconfig', 'freetype2',
               'libxkbcommon', 'libxkbcommon-x11', 'wayland', 'libx11', 'libxcursor', 'libxi',
               'libxrender', 'libglvnd')
#: What asks for the password before the app's key changes the packages. A
#: system without it shows the commands instead.
ASKS = 'pkexec'
#: What that key runs as root, by its place in the project: the program, how a
#: release's files are checked where no package repository does it, and what
#: the system says when it asks. Only packages hold it: no other installation
#: is updated by the system's package tool.
POLICY = 'io.github.relative23.oscmix-desk.policy'
UPDATER = {'packaging/app-update': ('usr/lib/oscmix-desk/app-update', 0o755),
           'packaging/repository/verify.py': ('usr/lib/oscmix-desk/signature-check.py', 0o644),
           'packaging/keys/oscmix-desk-archive.asc': ('usr/lib/oscmix-desk/archive-key.asc',
                                                      0o644),
           'packaging/' + POLICY: ('usr/share/polkit-1/actions/' + POLICY, 0o644)}
#: Every licence in the package: the project's own, the one Slint is taken
#: under, the font's, and those of the components and of the further code
#: in the toolkit's binary, whose texts are in Slint-NOTICES.txt.
LICENCES = ('GPL-3.0-or-later', 'GPL-3.0-only', '0BSD', 'Apache-2.0',
            'Apache-2.0 WITH LLVM-exception', 'BSD-2-Clause', 'BSD-3-Clause', 'CC-BY-ND-4.0',
            'CC-BY-SA-4.0', 'CC0-1.0', 'ISC', 'MIT', 'OFL-1.1', 'OFL-1.1-RFN', 'Unicode-3.0',
            'Unlicense', 'Zlib')
SUMMARY = 'Mixer window of oscmix-desk for the RME Fireface UCX II'

RPM_SPEC = '''Name: oscmix-desk-app
Version: @VERSION@
Release: @RELEASE@
Summary: @SUMMARY@
License: @LICENCE@
URL: https://github.com/relative23/oscmix-desk
Source0: payload.tar
Requires: oscmix-desk%{?_isa} = @VERSION@-@RELEASE@
Requires: python3 >= 3.12
@NEEDED@
Obsoletes: oscmix-desk-gtk < @VERSION@-@RELEASE@
Requires(pre): /usr/bin/python3
%global debug_package %{nil}
%global _build_id_links none
# The toolkit is shipped as its wheel holds it: nothing strips or rewrites it.
%global __os_install_post %{nil}
%global __provides_exclude_from ^/usr/lib/oscmix-desk/vendor/.*$

%description
The desktop app of oscmix-desk with the Slint toolkit it was tested with.
It reaches the interface through the exactly matching oscmix-desk and
takes the place of the GTK mixer. Installing starts nothing.

%prep
%build
%install
mkdir -p %{buildroot}
tar -xf %{SOURCE0} -C %{buildroot}

%pre
/usr/bin/python3 -I <<'PYTHON_GUARD'
@INSTALL_GUARD@
PYTHON_GUARD

%preun
if [ "$1" -eq 0 ]; then
/usr/bin/python3 -I <<'PYTHON_GUARD'
@REMOVE_GUARD@
PYTHON_GUARD
fi

%postun
if [ "$1" -eq 0 ]; then
/usr/bin/python3 -I <<'PYTHON_GUARD'
@FINISH_GUARD@
PYTHON_GUARD
fi

%posttrans
/usr/lib/oscmix-desk/package-guard finish --component app --rpm-scriptlet

%files
%defattr(-,root,root)
/usr/bin/oscmix-desk-app
/usr/lib/oscmix-desk/oscmix_desk_app
/usr/lib/oscmix-desk/vendor
/usr/lib/oscmix-desk/app-update
/usr/lib/oscmix-desk/signature-check.py
/usr/lib/oscmix-desk/archive-key.asc
/usr/share/polkit-1/actions/@POLICY@
/usr/share/oscmix-desk/app-package.json
/usr/share/applications/oscmix-desk-app.desktop
/usr/share/icons/hicolor/scalable/apps/oscmix.svg
%license /usr/share/licenses/oscmix-desk-app
'''

ARCH_INSTALL = '''#!/bin/bash
post_install() {
    /usr/lib/oscmix-desk/package-guard finish --component app || return 1
}
post_upgrade() { post_install; }
post_remove() {
    /usr/bin/python3 -I <<'PYTHON_GUARD'
@FINISH_GUARD@
PYTHON_GUARD
}
'''

PKGBUILD = '''pkgname=oscmix-desk-app
pkgver=@VERSION@
pkgrel=@REVISION@
pkgdesc=@SUMMARY@
arch=(@ARCH@)
url='https://github.com/relative23/oscmix-desk'
license=(@LICENCE@)
depends=(@DEPENDS@)
optdepends=('polkit: install a new version from the app')
conflicts=('oscmix-desk-gtk')
replaces=('oscmix-desk-gtk')
options=('!debug' '!strip')
install=oscmix-desk.install
source=('payload.tar')
sha256sums=('@HASH@')
package() {
    cp -a "$srcdir/usr" "$pkgdir/"
}
'''


def updater(root, stage):
    """Put what the app's update key runs into a staged tree."""
    for source, (place, mode) in UPDATER.items():
        target = stage / place
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / source, target)
        target.chmod(mode)


def toolkit(root):
    """The pinned wheel of this machine, for the package's record."""
    pins = json.loads((root / 'packaging/slint-wheels.json').read_text())
    wheel = pins['wheels'][platform.machine()]
    return {'version': pins['version'], 'wheel': wheel['file'], 'sha256': wheel['sha256']}


def unchanged(record):
    """A package tool must not have stripped or rewritten a staged file:
    the toolkit's module is the one the tests ran."""
    changed = sorted(name for name, digest in record['staged_payload'].items()
                     if record['payload'].get(name) != digest)
    if changed:
        raise ValueError('the package does not hold these files as they were staged: '
                         + ', '.join(changed))


def deb(root, stage, work, output, record):
    version = deb_version(record)
    architecture = run(['dpkg', '--print-architecture'])
    debian = work / 'debian'
    debian.mkdir()
    (debian / 'control').write_text(
        'Source: oscmix-desk\nMaintainer: oscmix-desk contributors '
        '<noreply@github.com>\nSection: sound\nPriority: optional\n\n'
        'Package: ' + NAME + '\nArchitecture: any\nDescription: ' + SUMMARY + '\n')
    linked = run(['dpkg-shlibdeps', '-O', '-e' + str(stage / MODULE)], cwd=work)
    older = REPLACED + ' (<< ' + version + ')'
    control = stage / 'DEBIAN'
    control.mkdir()
    (control / 'control').write_text(
        'Package: ' + NAME + '\nVersion: ' + version + '\nArchitecture: ' + architecture
        + '\nMaintainer: oscmix-desk contributors <noreply@github.com>\nSection: sound\n'
        'Priority: optional\nPre-Depends: python3 (>= 3.12)\nDepends: '
        + ', '.join([linked.removeprefix('shlibs:Depends='),
                     'oscmix-desk (= ' + version + ')', *DEB_WINDOW])
        + '\nRecommends: ' + ', '.join((*DEB_GRAPHICS, ASKS)) + '\nBreaks: ' + older
        + '\nReplaces: ' + older + '\nHomepage: https://github.com/relative23/oscmix-desk\n'
        'Description: ' + SUMMARY + '\n'
        ' The desktop app with the Slint toolkit it was tested with. It reaches\n'
        ' the interface through the exactly matching oscmix-desk and takes the\n'
        ' place of the GTK mixer. Installing starts nothing.\n')
    for script_name, action in [('preinst', 'install'), ('prerm', 'remove')]:
        (control / script_name).write_text(guard(root, action, 'app'))
        (control / script_name).chmod(0o755)
    (control / 'postinst').write_text('''#!/bin/sh
set -eu
if [ "$1" = configure ]; then
    /usr/lib/oscmix-desk/package-guard finish --component app
fi
''')
    (control / 'postinst').chmod(0o755)
    # postrm may run after the service's package, and its helper, have gone.
    (control / 'postrm').write_text('''#!/bin/sh
set -eu
case "$1" in
  remove|purge)
    /usr/bin/python3 -I <<'PYTHON_GUARD'
''' + guard(root, 'finish', 'app') + '''
PYTHON_GUARD
    ;;
esac
''')
    (control / 'postrm').chmod(0o755)
    return dpkg_deb(stage, output, NAME, version, architecture, record)


def rpm(root, stage, work, output, record):
    top, release = rpm_tree(stage, work, record)
    needed = (['Requires: %s()(64bit)' % name for name in WINDOW]
              + ['Recommends: %s()(64bit)' % name for name in GRAPHICS]
              + ['Recommends: /usr/bin/' + ASKS])
    spec = RPM_SPEC
    for key, value in {
        'VERSION': record['version'], 'RELEASE': release, 'SUMMARY': SUMMARY,
        'LICENCE': ' AND '.join(LICENCES), 'POLICY': POLICY, 'NEEDED': '\n'.join(needed),
        # RPM alone goes on with a package whose service was refused.
        'INSTALL_GUARD': guard(root, 'install', 'app', rpm_scriptlet=True,
                               service=deb_version(record)).replace('%', '%%'),
        'REMOVE_GUARD': guard(root, 'remove', 'app', rpm_scriptlet=True).replace('%', '%%'),
        'FINISH_GUARD': guard(root, 'finish', 'app', rpm_scriptlet=True).replace('%', '%%'),
    }.items():
        spec = spec.replace('@' + key + '@', value)
    return rpmbuild(top, spec, release, output, record)


def arch(root, stage, work, output, record):
    recipe, payload_hash = arch_recipe(root, stage, work, record, ARCH_INSTALL, 'app')
    version = arch_version(record)
    service = 'oscmix-desk=' + version + '-' + str(record['package_revision'])
    pkgbuild = PKGBUILD
    for key, value in {
        'VERSION': version, 'REVISION': str(record['package_revision']),
        'SUMMARY': shlex.quote(SUMMARY), 'ARCH': shlex.quote(platform.machine()),
        'LICENCE': ' '.join(shlex.quote(name) for name in LICENCES),
        'DEPENDS': ' '.join(shlex.quote(item) for item in (service, *ARCH_NEEDED)),
        'HASH': payload_hash,
    }.items():
        pkgbuild = pkgbuild.replace('@' + key + '@', value)
    return makepkg(recipe, pkgbuild, output, record, nodeps=True)


BUILD = {'deb': deb, 'rpm': rpm, 'arch': arch}
