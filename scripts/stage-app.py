#!/usr/bin/env python3
"""Assemble the desktop app's package payload without installing anything.

The payload is the app's own files with its font, the toolkit beside
them, the command and the desktop entry. The toolkit is Slint's published
wheel for this machine, taken from a local file and accepted only with the
hash that packaging/slint-wheels.json pins: its files are staged as they
are. No network is used, nothing reaches the host and nothing is started.
"""

import argparse
import hashlib
import io
import json
import platform
import shutil
import sys
import zipfile
from pathlib import Path, PurePosixPath

LIBRARY = 'usr/lib/oscmix-desk'
LICENCES = 'usr/share/licenses/oscmix-desk-app'
#: What the app loads at run time: files of these kinds and, by its name,
#: the file through which Slint finds the window in the folder it is given.
SHIPPED = ('.py', '.slint', '.svg', '.ttf')
PROJECT_FILE = 'ui/slint-project.json'
#: The licence texts in the app's tree, by the name each has among the package's.
TEXTS = {'ui/fonts/OFL.txt': 'Archivo-OFL.txt'}


def pinned(pins, machine):
    """The toolkit's version and the wheel a package for this machine carries."""
    record = json.loads(pins.read_text())
    wheel = record['wheels'].get(machine)
    if wheel is None:
        raise ValueError('no Slint wheel is pinned for ' + machine + ' in ' + pins.name)
    return record['version'], wheel


def toolkit(wheel, version, expected):
    """The wheel's files by their place in it: only the pinned wheel, and
    only one that holds the toolkit's package and its metadata alone."""
    data = wheel.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != expected['sha256']:
        raise ValueError(wheel.name + ' is not the pinned ' + expected['file'] + ': sha256 '
                         + digest + ', pinned ' + expected['sha256'])
    tops = ('slint', 'slint-' + version + '.dist-info')
    files = {}
    # The archive is read from the bytes that were hashed, not from the file again.
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for member in archive.infolist():
            where = PurePosixPath(member.filename)
            if '..' in where.parts or where.parts[0] not in tops:
                raise ValueError('the wheel holds a file outside the toolkit: '
                                 + member.filename)
            if not member.is_dir():
                runs = bool((member.external_attr >> 16) & 0o111)
                files[where] = (archive.read(member), 0o755 if runs else 0o644)
    return files


def notices(pins, files, version, machine):
    """The notices of the toolkit's components, taken only when they were
    written for the components this wheel names."""
    written = json.loads(pins.with_name('slint-components.json').read_text())
    lists = [data for inside, (data, _) in files.items()
             if inside.name.endswith('.cyclonedx.json')]
    named = sorted((part['name'], part['version'])
                   for data in lists for part in json.loads(data)['components'])
    known = sorted((part['name'], part['version']) for part in written['components']
                   if machine in part['machines'])
    text = pins.with_name('slint-notices.txt')
    if len(lists) != 1 or written['version'] != version or named != known:
        raise ValueError('the notices beside ' + pins.name + ' were not written for the '
                         'components this wheel names: run scripts/slint-notices.py')
    if hashlib.sha256(text.read_bytes()).hexdigest() != written['notices_sha256']:
        raise ValueError(text.name + ' is not the text scripts/slint-notices.py wrote: '
                         'run it again')
    return text


def app_files(project):
    """The app's files as a package ships them. A file of a kind that is
    not shipped stops the build: left out silently, it would be missed
    only by the installed app."""
    source = project / 'src/oscmix_desk_app'
    files = []
    for path in sorted(source.rglob('*')):
        if not path.is_file() or '__pycache__' in path.parts:
            continue
        name = str(path.relative_to(source))
        if name in TEXTS:
            continue
        if path.suffix not in SHIPPED and name != PROJECT_FILE:
            raise ValueError('do not know whether the app needs '
                             + str(path.relative_to(project)) + ' at run time')
        files.append(path)
    return files


def place(source, target, mode):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    target.chmod(mode)


def stage(project, destination, wheel, pins, machine):
    version, expected = pinned(pins, machine)
    files = toolkit(wheel, version, expected)
    toolkit_notices = notices(pins, files, version, machine)
    for path in app_files(project):
        place(path, destination / LIBRARY / path.relative_to(project / 'src'), 0o644)
    for inside, (data, mode) in files.items():
        target = destination / LIBRARY / 'vendor' / inside
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        target.chmod(mode)
    place(project / 'bin/oscmix-desk-app', destination / 'usr/bin/oscmix-desk-app', 0o755)
    place(project / 'desktop/oscmix-desk-app.desktop',
          destination / 'usr/share/applications/oscmix-desk-app.desktop', 0o644)
    place(project / 'desktop/oscmix.svg',
          destination / 'usr/share/icons/hicolor/scalable/apps/oscmix.svg', 0o644)
    for name in ('LICENSE', 'COPYRIGHT'):
        place(project / name, destination / LICENCES / name, 0o644)
    for inside, name in TEXTS.items():
        place(project / 'src/oscmix_desk_app' / inside, destination / LICENCES / name, 0o644)
    place(toolkit_notices, destination / LICENCES / 'Slint-NOTICES.txt', 0o644)
    return version


def main():
    project = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--destdir', type=Path, required=True,
                        help='absolute, empty staging directory')
    parser.add_argument('--slint-wheel', type=Path, required=True,
                        help="the pinned Slint wheel for this machine, as a local file")
    parser.add_argument('--pins', type=Path, default=project / 'packaging/slint-wheels.json',
                        help='the pinned wheels (default: packaging/slint-wheels.json)')
    args = parser.parse_args()
    destination = args.destdir
    if not destination.is_absolute():
        raise ValueError('--destdir must name an absolute, empty staging directory')
    if destination.is_dir() and any(destination.iterdir()):
        raise ValueError('staging directory is not empty: ' + str(destination))
    version = stage(project, destination, args.slint_wheel, args.pins, platform.machine())
    print('staged the desktop app with Slint ' + version + ' in ' + str(destination)
          + '; nothing installed, nothing started')


if __name__ == '__main__':
    try:
        main()
    except KeyError as error:
        sys.stderr.write('cannot stage the desktop app: %s is missing in the pins or in the '
                         'record of the notices\n' % error)
        raise SystemExit(1) from error
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        sys.stderr.write('cannot stage the desktop app: ' + str(error) + '\n')
        raise SystemExit(1) from error
