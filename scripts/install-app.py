#!/usr/bin/env python3
"""Install the desktop app for one user, as install.sh does by default.

The toolkit is the Slint wheel that packaging/slint-wheels.json pins for this
machine: a file given with --slint-wheel, or else the one in the cache, or
else downloaded from the address the pins name. Whatever its origin, it is
taken only with the pinned hash (scripts/stage-app.py checks it). The stage
is the one a package is made of; its parts go under the user's prefix: the
app and the toolkit beside the service's runtime, the command beside the
service's, the menu entry with the command's full path, the icon, and the
licence texts where the app's About window looks for them.

The app imports the service's modules from the runtime folder it shares
with them, so an app of an earlier installation does not stay beside a new
service: where the new one cannot be installed, and with --remove, the
earlier one is taken away.
"""

import argparse
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
#: The parts of the runtime folder that are the app's.
FOLDERS = ('oscmix_desk_app', 'vendor')
ENTRY = 'applications/oscmix-desk-app.desktop'
ICONS = 'icons/hicolor'
ICON = ICONS + '/scalable/apps/oscmix.svg'


class Places:
    """Where the app's parts go for this user."""

    def __init__(self, args):
        self.lib = args.lib_dir
        self.command = args.bin_dir / 'oscmix-desk-app'
        self.data = args.data_dir
        # Beside the prefix of the runtime folder, where the About window looks.
        self.licences = args.lib_dir.parent.parent / 'share/licenses/oscmix-desk-app'

    def parts(self):
        return ([self.lib / name for name in FOLDERS]
                + [self.command, self.data / ENTRY, self.data / ICON, self.licences])


def wheel(pins, cache, given=None):
    """The pinned wheel: the given file as it is, or the cached one, which is
    downloaded first where it is missing or not the pinned file."""
    if given is not None:
        return given
    record = json.loads(pins.read_text())
    expected = record['wheels'].get(platform.machine())
    if expected is None:
        raise ValueError('no Slint wheel is pinned for ' + platform.machine())
    cached = cache / expected['file']
    if cached.is_file() and hashlib.sha256(cached.read_bytes()).hexdigest() == expected['sha256']:
        return cached
    cache.mkdir(parents=True, exist_ok=True)
    print('downloading ' + expected['url'], flush=True)
    with (tempfile.NamedTemporaryFile(dir=cache, delete=False) as partial,
          urllib.request.urlopen(expected['url'], timeout=60) as answer):  # noqa: S310
        shutil.copyfileobj(answer, partial)
    Path(partial.name).replace(cached)
    return cached


def desktop_entry(source, target, command):
    """The menu entry, with the command's full path: the desktop session's
    PATH need not hold the user's bin folder. Desktop values and Exec
    arguments have separate escaping rules; the path survives both."""
    argument = '"' + ''.join('\\' + ch if ch in '\\"`$' else ch for ch in str(command)) + '"'
    value = (argument.replace('\\', '\\\\').replace('\n', '\\n').replace('\r', '\\r')
             .replace('\t', '\\t'))
    lines = source.read_text().splitlines()
    target.write_text('\n'.join('Exec=' + value if line.startswith('Exec=') else line
                                for line in lines) + '\n')


def replace_folder(new, target):
    """Put a folder in the place of another on one file system."""
    previous = target.with_name(target.name + '.previous')
    if previous.exists():
        shutil.rmtree(previous)
    if target.exists():
        target.replace(previous)
    new.replace(target)
    if previous.exists():
        shutil.rmtree(previous)


def icon_cache(data):
    """A cache of the user's icons that an earlier release made names the icon
    as it was: it is made anew. Where there is none, none is made, since a
    cache nothing keeps current would hide the icons other programs add."""
    icons = data / ICONS
    if (icons / 'icon-theme.cache').is_file() and shutil.which('gtk-update-icon-cache'):
        # Forced: left to itself the tool does not always make a cache anew.
        subprocess.run(['gtk-update-icon-cache', '-q', '-t', '-f', str(icons)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)


def remove(places):
    """Take the app's parts away; whether there were any."""
    found = False
    for part in places.parts():
        if part.is_dir() and not part.is_symlink():
            shutil.rmtree(part)
        elif part.exists() or part.is_symlink():
            part.unlink()
        else:
            continue
        found = True
    if found:
        icon_cache(places.data)
    return found


def install(args, places):
    toolkit = wheel(args.pins, args.cache_dir, args.slint_wheel)
    places.lib.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.app-stage.', dir=places.lib) as temporary:
        stage = Path(temporary)
        subprocess.run([sys.executable, str(PROJECT / 'scripts/stage-app.py'),
                        '--destdir', str(stage), '--slint-wheel', str(toolkit),
                        '--pins', str(args.pins)], check=True, stdout=subprocess.DEVNULL)
        staged = stage / 'usr'
        for name in FOLDERS:
            replace_folder(staged / 'lib/oscmix-desk' / name, places.lib / name)
        places.licences.parent.mkdir(parents=True, exist_ok=True)
        replace_folder(staged / 'share/licenses/oscmix-desk-app', places.licences)
        places.command.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(staged / 'bin/oscmix-desk-app', places.command)
        places.command.chmod(0o755)
        for name in (ENTRY, ICON):
            (places.data / name).parent.mkdir(parents=True, exist_ok=True)
        desktop_entry(staged / 'share' / ENTRY, places.data / ENTRY, places.command)
        shutil.copyfile(staged / 'share' / ICON, places.data / ICON)
    icon_cache(places.data)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--lib-dir', type=Path, required=True,
                        help="the service's runtime folder, ~/.local/lib/oscmix-desk")
    parser.add_argument('--bin-dir', type=Path, required=True)
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--cache-dir', type=Path, required=True)
    parser.add_argument('--slint-wheel', type=Path,
                        help='the pinned wheel as a file; downloaded where not given')
    parser.add_argument('--pins', type=Path, default=PROJECT / 'packaging/slint-wheels.json')
    parser.add_argument('--remove', action='store_true',
                        help='take the app of an earlier installation away')
    args = parser.parse_args()
    places = Places(args)
    if args.remove:
        if remove(places):
            print('removed the desktop app of an earlier installation')
        return 0
    try:
        install(args, places)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.stderr.write('cannot install the desktop app: ' + str(error) + '\n')
        if remove(places):
            sys.stderr.write('the desktop app of the earlier installation was removed: it '
                             'would load the service of this one\n')
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
