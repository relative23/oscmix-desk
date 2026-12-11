#!/usr/bin/env python3
"""Make the release asset that offers the source of the desktop app's toolkit.

A package of the desktop app holds Slint's binary, which the project takes
under the GPLv3, so every release offers beside its packages the source that
binary was built from: Slint's source archive as packaging/slint-wheels.json
pins it, every crate of crates.io that packaging/slint-components.json names,
and the source of the code built into the binary beyond its crates that the
pins name (``built_in_sources``: Skia, and the parts of Skia's third-party
code seen in the binary), each taken only with the hash that is known for it.
The asset is one uncompressed tar whose bytes depend on these inputs alone.

The inputs folder is laid out as scripts/slint-notices.py reads it:

  <source archive>      Slint's source archive as the pins name it
  crates/<n>-<v>.crate  every crate the record names with a hash
  built-in/<file>       every source of the pins' built_in_sources

--fetch downloads what the folder lacks or holds with another hash.
"""

import argparse
import concurrent.futures
import hashlib
import io
import json
import shutil
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CRATES = 'https://static.crates.io/crates/%s/%s-%s.crate'
#: The folder of the asset, and its name.
FOLDER = 'slint-%s-source'
README = '''The source of Slint {version} as the desktop app of oscmix-desk ships it

A package of oscmix-desk's desktop app (oscmix-desk-app) holds the Slint wheel
for its machine from PyPI, which the project takes under the GNU General
Public License, version 3. This archive holds the source that wheel is built
from, as it was published:

- {source}: Slint's source archive from PyPI
  ({url}), with Slint's own crates, its lock file and its licences;
- crates/: the {count} crates of crates.io that the wheels' lists of components
  name, each as crates.io serves it for its name and version;
- built-in/: the source of the code built into the binary beyond its crates:
{built}

SHA256SUMS lists the hash of every file. Each is the hash that the pins of
oscmix-desk (packaging/slint-wheels.json) or the wheels' lists of components
(packaging/slint-components.json) name for it. The licences of Slint and of
every component are in the source archive and in the crates; the notices a
package of the app carries (Slint-NOTICES.txt) collect them.
'''


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def inputs(pins, record):
    """Every input by its place in the folder, with its hash and its address."""
    if record['version'] != pins['version']:
        raise ValueError('the components record was written for Slint %s, the pins name %s'
                         % (record['version'], pins['version']))
    source = pins['source']
    found = [(source['file'], source['sha256'], source['url'])]
    found += [('crates/%s-%s.crate' % (part['name'], part['version']), part['sha256'],
               CRATES % (part['name'], part['name'], part['version']))
              for part in record['components'] if part['sha256']]
    found += [('built-in/' + item['file'], item['sha256'], item['url'])
              for item in pins['built_in_sources']]
    return found


def taken(path, digest):
    """A file's bytes, only when they have the hash that is known for the file."""
    data = path.read_bytes()
    if sha256(data) != digest:
        raise ValueError('%s is not the file that is expected: sha256 %s, expected %s'
                         % (path.name, sha256(data), digest))
    return data


def fetch(directory, wanted, workers=8):
    """Download every input the folder lacks or holds with another hash."""
    def one(item):
        name, digest, url = item
        target = directory / name
        if target.is_file() and sha256(target.read_bytes()) == digest:
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(url, timeout=60) as answer:  # noqa: S310
            data = answer.read()
        if sha256(data) != digest:
            raise ValueError('%s from %s has sha256 %s, expected %s'
                             % (name, url, sha256(data), digest))
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as partial:
            partial.write(data)
        Path(partial.name).replace(target)
        return True

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        return sum(pool.map(one, wanted))


def member(name, size, mode):
    info = tarfile.TarInfo(name)
    info.size, info.mode, info.mtime = size, mode, 0
    # No owner's name either: a new TarInfo has none.
    info.uid = info.gid = 0
    return info


def archive(directory, wanted, pins):
    """The asset's bytes: the folder's inputs, a README and their hashes."""
    top = FOLDER % pins['version']
    files = {name: taken(directory / name, digest) for name, digest, _ in wanted}
    source, inside = pins['source'], pins['built_in_sources']
    built = '\n'.join('  {}: {}, {} ({})'.format(item['file'], item['name'], item['why'],
                                                 item['url']) for item in inside)
    files['README'] = README.format(version=pins['version'], source=source['file'],
                                    url=source['url'], count=len(wanted) - 1 - len(inside),
                                    built=built).encode()
    files['SHA256SUMS'] = ''.join('%s  %s\n' % (sha256(data), name)
                                  for name, data in sorted(files.items())).encode()
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w', format=tarfile.PAX_FORMAT) as tar:
        folders = sorted({top} | {top + '/' + str(Path(name).parent)
                                  for name in files if '/' in name})
        for folder in folders:
            info = member(folder, 0, 0o755)
            info.type = tarfile.DIRTYPE
            tar.addfile(info)
        for name, data in sorted(files.items()):
            tar.addfile(member(top + '/' + name, len(data), 0o644), io.BytesIO(data))
    return buffer.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--inputs', type=Path, required=True, metavar='DIR',
                        help='the folder of inputs, laid out as this script\'s head says')
    parser.add_argument('--output', type=Path, required=True, metavar='DIR',
                        help='where slint-<version>-source.tar is written')
    parser.add_argument('--fetch', action='store_true',
                        help='download what the inputs folder lacks first')
    parser.add_argument('--pins', type=Path, default=ROOT / 'packaging/slint-wheels.json')
    args = parser.parse_args()
    try:
        pins = json.loads(args.pins.read_text())
        record = json.loads(args.pins.with_name('slint-components.json').read_text())
        wanted = inputs(pins, record)
        if args.fetch:
            print('fetched %d of %d inputs' % (fetch(args.inputs, wanted), len(wanted)))
        data = archive(args.inputs, wanted, pins)
    except (OSError, ValueError, KeyError) as error:
        print('cannot make the source asset: %s' % error, file=sys.stderr)
        return 1
    target = args.output / ((FOLDER % pins['version']) + '.tar')
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=args.output, delete=False) as partial:
        partial.write(data)
    shutil.move(partial.name, target)
    target.chmod(0o644)
    print('wrote %s (%d bytes, %d inputs)' % (target, len(data), len(wanted)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
