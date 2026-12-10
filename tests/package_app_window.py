"""The installed desktop app before an X server; run by the package lifecycle check.

Started as an ordinary user inside ``xvfb-run`` in the disposable
container. The app's window must be there under the application's name,
must have drawn, and a request to end must end the app cleanly. Every
library the running app has open must belong to a package that the
app's package asks for.
"""

import base64
import hashlib
import json
import os
import re
import signal
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

if not Path('/.dockerenv').is_file() or os.getuid() == 0:
    raise RuntimeError('the window check needs an ordinary user in a disposable container')
kind = sys.argv[1]
APP = '/usr/bin/oscmix-desk-app'
NAME = 'oscmix-desk-app'
#: Arch: what each installed package asks for, and who provides a name.
ARCH, PROVIDED = {}, {}


def read(*command):
    return subprocess.run(command, capture_output=True, text=True, check=True,
                          timeout=60).stdout


def window_line():
    """The line of the X server's window list with a window of the app's
    class: ``0x... "title": ("instance" "class")  1440x900+0+0  +0+0``."""
    for line in read('xwininfo', '-root', '-tree').splitlines():
        if ' "%s")' % NAME in line:
            return line.strip()
    return None


def picture():
    """The screen as rows of red, green and blue bytes, from the X window dump."""
    dump = subprocess.run(['xwd', '-root', '-silent'], capture_output=True, check=True,
                          timeout=60).stdout
    header = struct.unpack('>25I', dump[:100])
    size, depth, width, height = header[0], header[3], header[4], header[5]
    order, bits, line, colours = header[7], header[11], header[12], header[19]
    assert (depth, bits, order) == (24, 32, 0), header
    start = size + colours * 12
    rows = []
    for y in range(height):
        row = dump[start + y * line:start + y * line + width * 4]
        rows.append(b''.join(row[x + 2:x + 3] + row[x + 1:x + 2] + row[x:x + 1]
                             for x in range(0, width * 4, 4)))
    return width, height, rows


def png(width, height, rows):
    def chunk(name, data):
        return (struct.pack('>I', len(data)) + name + data
                + struct.pack('>I', zlib.crc32(name + data)))

    return (b'\x89PNG\r\n\x1a\n'
            + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(b''.join(b'\x00' + row for row in rows), 9))
            + chunk(b'IEND', b''))


def owner(path):
    """The package that holds a file, or None."""
    command = {'deb': ['dpkg-query', '-S'], 'rpm': ['rpm', '-qf', '--queryformat', '%{NAME}\\n'],
               'arch': ['pacman', '-Qoq']}[kind]
    found = subprocess.run([*command, path], capture_output=True, text=True, timeout=60)
    if found.returncode and kind == 'deb' and path.startswith('/usr/'):
        # dpkg knows a file by the path its package names, which may be the
        # one before the merge of /lib into /usr/lib.
        found = subprocess.run([*command, path[4:]], capture_output=True, text=True,
                               timeout=60)
    if found.returncode:
        return None
    line = found.stdout.splitlines()[0]
    return line.split(':')[0] if kind == 'deb' else line


def asked(package):
    """The installed packages a package asks for, the recommended ones too."""
    if kind == 'deb':
        fields = read('dpkg-query', '-W', '-f', '${Pre-Depends}, ${Depends}, ${Recommends}',
                      package)
        names = set()
        for item in fields.split(','):
            for choice in item.split('|'):
                name = choice.split('(')[0].split(':')[0].strip()
                if name and subprocess.run(['dpkg-query', '-W', name], capture_output=True,
                                           timeout=60).returncode == 0:
                    providers = read('dpkg-query', '-W', '-f', '${Package}\\n', name)
                    names.update(providers.split())
                    break
        return names
    if kind == 'rpm':
        wanted = read('rpm', '-q', '--requires', '--recommends', package).splitlines()
        names = set()
        for need in wanted:
            need = need.split(' ')[0]
            if need.startswith('rpmlib('):
                continue
            found = subprocess.run(['rpm', '-q', '--whatprovides', '--queryformat',
                                    '%{NAME}\\n', need], capture_output=True, text=True,
                                   timeout=60)
            if found.returncode == 0:
                names.update(found.stdout.split())
        return names
    if not ARCH:
        # What every installed package asks for, also as an option, and provides.
        name = field = None
        for line in read('pacman', '-Qi').splitlines():
            if not line.startswith(' '):
                field, _, line = line.partition(':')
                field = field.strip()
            words = [re.split('[<>=:]', word)[0] for word in line.split('  ') if word.strip()]
            words = [word.strip() for word in words if word.strip() != 'None']
            if field == 'Name':
                name = words[0]
                ARCH[name] = set()
                PROVIDED.setdefault(name, set()).add(name)
            elif field == 'Provides':
                for word in words:
                    PROVIDED.setdefault(word, set()).add(name)
            elif field in ('Depends On', 'Optional Deps'):
                ARCH[name].update(words)
    return {provider for need in ARCH[package] for provider in PROVIDED.get(need, ())}


def reached(package):
    """Every installed package that installing this one brings."""
    seen, waiting = {package}, [package]
    while waiting:
        for name in asked(waiting.pop()):
            if name not in seen:
                seen.add(name)
                waiting.append(name)
    return seen


def opened(pid):
    """The files of shared libraries the process has open."""
    paths = set()
    for line in Path('/proc/%d/maps' % pid).read_text().splitlines():
        path = line.split(None, 5)[5] if len(line.split(None, 5)) == 6 else ''
        if path.startswith('/') and re.search(r'\.so(\.[0-9]+)*$', path):
            paths.add(os.path.realpath(path))
    return sorted(paths)


def shown(arguments, expected, name):
    """Start the app, wait for its window, look at it, and ask it to end."""
    environment = {key: value for key, value in os.environ.items()
                   if key not in ('WAYLAND_DISPLAY', 'SLINT_BACKEND')}
    app = subprocess.Popen([APP, '--size', '1440x900', *arguments], env=environment,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        deadline = time.monotonic() + 90
        while (line := window_line()) is None:
            assert app.poll() is None, ('the app ended before its window was there',
                                        app.communicate())
            assert time.monotonic() < deadline, 'no window of the app within 90 s'
            time.sleep(0.25)
        time.sleep(3)
        width, height, rows = picture()
        colours = len({row[x:x + 3] for row in rows[::7] for x in range(0, width * 3, 21)})
        libraries = opened(app.pid)
        app.send_signal(signal.SIGTERM)
        output, errors = app.communicate(timeout=30)
    finally:
        if app.poll() is None:
            app.kill()
            app.wait(timeout=10)
    data = png(width, height, rows)
    print(json.dumps({'app_window': name, 'line': line, 'exit': app.returncode,
                      'stdout': output, 'stderr': errors, 'screen': [width, height],
                      'colours': colours, 'png_sha256': hashlib.sha256(data).hexdigest(),
                      'png_base64': base64.b64encode(data).decode()}), flush=True)
    assert app.returncode == expected, (app.returncode, errors)
    # A screen that was not drawn on is one colour.
    assert colours >= 24, colours
    return libraries


# Without an interface the app shows an empty desk and says so; asked to
# end, it closes its window and leaves with success.
libraries = shown([], 0, 'no interface')
# The example runs until its window is closed: the request ends the process.
shown(['--demo', '--demo-time', '3'], -signal.SIGTERM, 'example')
brought = reached(NAME)
# FreeType from 2.14 on loads HarfBuzz for its hinting when it finds it
# installed, and on Debian and Ubuntu no package says so. FreeType draws
# without it: what comes with it is no need of the app's package.
optional = {owner(path) for path in libraries if Path(path).name.startswith('libharfbuzz.so')}
beside = set().union(*(reached(package) for package in optional - brought))
foreign = {}
for path in libraries:
    package = owner(path)
    if package not in brought | beside:
        foreign[path] = package
print(json.dumps({'app_libraries': [Path(path).name for path in libraries],
                  'packages_brought': len(brought), 'with_harfbuzz_only': sorted(beside - brought),
                  'not_brought': foreign}), flush=True)
assert not foreign, 'the app has libraries open that its package does not ask for'
print('INSTALLED APP: WINDOW UNDER ITS NAME, DRAWN, ENDED CLEANLY; EVERY OPEN LIBRARY IS '
      'ASKED FOR BY THE PACKAGE')
