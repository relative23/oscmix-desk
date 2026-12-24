"""The transitional DEB of the former GTK companion.

The releases up to 0.10.2 shipped the GTK mixer as ``oscmix-desk-gtk``, which
needs the service of exactly its own version. With nothing of that name in
0.11.0, ``apt upgrade`` would keep the service back, and
``apt full-upgrade`` would remove the companion without bringing the app. This
package of the same name, at the version of the app, holds nothing but its
copyright notice and needs the app: ``apt upgrade`` and ``apt full-upgrade``
then upgrade the service, put this package in the companion's place and
install the app. It may be removed once it is installed. RPM and pacman need
no such package: the app's own package obsoletes and replaces the companion.
Every release after 0.11.0 brings it again: one that is still installed needs
the app of exactly its own version and would keep a newer app back.

The companion's own scripts set its marker before it is replaced, and only a
companion that followed would have cleared it: the transitional package's
one script does.
"""

import shutil

from package_formats import deb_version, dpkg_deb, run

NAME = 'oscmix-desk-gtk'
#: The package that takes the companion's place.
APP = 'oscmix-desk-app'
#: The marker the companion's guard sets while the companion changes.
MARKER = '/var/lib/oscmix-desk/gtk-package-update'
SUMMARY = 'transitional package for oscmix-desk-app'


def stage(root, destination):
    """The payload: the notice of the project's licences, nothing else.
    What the stage said, for the build's log."""
    notice = destination / 'usr/share/doc' / NAME / 'copyright'
    notice.parent.mkdir(parents=True)
    shutil.copyfile(root / 'COPYRIGHT', notice)
    return 'staged ' + str(notice.relative_to(destination))


def deb(stage_root, output, record):
    version = deb_version(record)
    architecture = run(['dpkg', '--print-architecture'])
    control = stage_root / 'DEBIAN'
    control.mkdir()
    (control / 'control').write_text(
        'Package: ' + NAME + '\nVersion: ' + version + '\nArchitecture: ' + architecture
        + '\nMaintainer: oscmix-desk contributors <noreply@github.com>\nSection: oldlibs\n'
        'Priority: optional\nDepends: ' + APP + ' (= ' + version + ')\n'
        'Homepage: https://github.com/relative23/oscmix-desk\n'
        'Description: ' + SUMMARY + '\n'
        ' The GTK mixer of oscmix-desk is replaced by its desktop app,\n'
        ' oscmix-desk-app. This package brings the app on an upgrade and holds\n'
        ' nothing else. It can be removed safely.\n')
    (control / 'postinst').write_text('#!/bin/sh\nset -eu\nif [ "$1" = configure ]; then\n'
                                      '    rm -f ' + MARKER + '\nfi\n')
    (control / 'postinst').chmod(0o755)
    return dpkg_deb(stage_root, output, NAME, version, architecture, record)
