#!/usr/bin/env python3
"""Write the notices a package of the desktop app carries for its toolkit.

Slint's wheel holds a list of its components and no licence text. This
gathers the texts from one folder of inputs, each taken only with the hash
that is known for it:

  <wheel> ...           the wheels packaging/slint-wheels.json pins
  <source archive>      Slint's source archive as the pins name it
  crates/<n>-<v>.crate  every crate the wheels' lists name, by the list's hash
  texts/<path>          the texts the pins name: Slint's map of its files'
                        licences, the licences that map names, and the
                        licences of code inside the binary that Slint's
                        list does not name

It writes packaging/slint-components.json and packaging/slint-notices.txt,
which are kept in the repository: run it again when the pinned Slint
changes. Nothing is fetched; --list prints where each input comes from.
"""

import argparse
import hashlib
import io
import json
import re
import sys
import tarfile
import tomllib
import zipfile
from pathlib import Path

#: The file names under which a crate keeps a licence or a notice.
NAMED = re.compile(r'(?i)^(licen[sc]e|copying|notice|copyright|unlicense|authors|patents)')
#: The folders of Slint's source that a wheel is built from.
BUILT_FROM = ('internal/', 'api/rs/', 'api/python/', 'helper_crates/', '**/')
#: The licences Slint offers for its own files; the package takes the first.
OWN = ('GPL-3.0-only', 'LicenseRef-Slint-Royalty-free-2.0', 'LicenseRef-Slint-Software-3.0')
HOLDER = 'Copyright © SixtyFPS GmbH <info@slint.dev>'
CRATES = 'https://static.crates.io/crates/%s/%s-%s.crate'
RULE = '-' * 78


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def taken(path, digest):
    """A file's bytes, only when they have the hash that is known for the file."""
    data = path.read_bytes()
    if sha256(data) != digest:
        raise ValueError('%s is not the file that is expected: sha256 %s, expected %s'
                         % (path.name, sha256(data), digest))
    return data


def plain(data):
    """A text as it is printed: lines without bare ends, one newline at the end.
    A text that is not UTF-8 is read as Windows-1252, which such licence files are."""
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        text = data.decode('cp1252')
    return '\n'.join(line.rstrip() for line in text.split('\n')).strip('\n') + '\n'


def identifiers(expression):
    """The licences and exceptions an expression names."""
    return {name for name in re.split(r'[ ()]+', expression)
            if name and name not in ('OR', 'AND', 'WITH')}


def listed(wheel):
    """The components a wheel's own list names, by name and version."""
    with zipfile.ZipFile(io.BytesIO(wheel)) as archive:
        lists = [name for name in archive.namelist() if name.endswith('.cyclonedx.json')]
        if len(lists) != 1:
            raise ValueError('a wheel holds %d lists of components' % len(lists))
        parts = json.loads(archive.read(lists[0]))['components']
    found = {}
    for part in parts:
        digests = [item['content'] for item in part.get('hashes', ())
                   if item['alg'] == 'SHA-256']
        found[(part['name'], part['version'])] = {
            'licence': part['licenses'][0]['expression'],
            'sha256': digests[0] if digests else None,
            'scope': part.get('scope', 'required')}
    return found


def merged(by_machine):
    """One list of all machines' components; each says where it is found."""
    everything = {}
    for machine in sorted(by_machine):
        for key, facts in by_machine[machine].items():
            known = everything.setdefault(key, dict(facts, machines=[]))
            if {name: known[name] for name in facts} != facts:
                raise ValueError('%s %s differs between the wheels' % key)
            known['machines'].append(machine)
    return [dict(name=key[0], version=key[1], **everything[key]) for key in sorted(everything)]


def crate(data):
    """A crate's licence files by their place in it, and its authors' names."""
    files, authors = [], []
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for member in sorted(archive.getmembers(), key=lambda member: member.name):
            inside = member.name.split('/', 1)[-1]
            name = inside.rsplit('/', 1)[-1]
            if not member.isfile():
                continue
            if inside == 'Cargo.toml':
                package = tomllib.loads(archive.extractfile(member).read().decode())['package']
                authors = [re.sub(r'\s*<[^>]*>', '', author).strip()
                           for author in package.get('authors', ())]
            elif NAMED.match(name) and not name.endswith('.rs'):
                files.append((inside, plain(archive.extractfile(member).read())))
    return files, authors


def slint_map(text):
    """What Slint's map says of files in the folders a wheel is built from
    that are under another licence than Slint's own or have another holder."""
    notes = []
    for note in tomllib.loads(text)['annotations']:
        paths = note['path'] if isinstance(note['path'], list) else [note['path']]
        paths = [path for path in paths if path.startswith(BUILT_FROM)]
        expression = note.get('SPDX-License-Identifier', '')
        holder = note.get('SPDX-FileCopyrightText', '')
        if paths and not (expression == ' OR '.join(OWN) and holder == HOLDER):
            notes.append((paths, expression, holder))
    return notes


def notes_beside(source):
    """The licence notes that stand beside a file in Slint's source archive."""
    found = []
    with tarfile.open(fileobj=io.BytesIO(source)) as archive:
        for member in sorted(archive.getmembers(), key=lambda member: member.name):
            if member.isfile() and member.name.endswith('.license'):
                found.append((member.name.split('/', 1)[-1][:-len('.license')],
                              plain(archive.extractfile(member).read())))
    return found


class Texts:
    """Every distinct text once, numbered in the order of its first use."""

    def __init__(self):
        self.order, self.ids = [], {}

    def add(self, text, origin):
        if text not in self.ids:
            self.ids[text] = 'T%03d' % (len(self.order) + 1)
            self.order.append((self.ids[text], origin, text))
        return self.ids[text]


def component_lines(parts, crates, texts, licence):
    """A line for each component: what it is and which texts are its own."""
    lines = []
    for part in parts:
        where = '' if len(part['machines']) > 1 else ', only on ' + part['machines'][0]
        scope = '' if part['scope'] == 'required' else ', build only'
        head = '%s %s (%s%s%s)' % (part['name'], part['version'], part['licence'], where, scope)
        # A part without a hash is no crate of the registry: it is built from Slint's source.
        files, authors = ((), ()) if part['sha256'] is None else crates[
            (part['name'], part['version'])]
        if part['licence'] == ' OR '.join(OWN) and part['sha256'] is None:
            lines.append(head + ': from Slint\'s own source, see "Slint" above')
            continue
        if files:
            ids = [texts.add(text, '%s in %s %s' % (name, part['name'], part['version']))
                   for name, text in files]
            lines.append(head + ': ' + ' '.join(ids))
            continue
        # Without a file the text is the standard one, and only of a licence that is
        # offered alone or as a choice: a part of a conjunction would leave the rest out.
        chosen = [name for name in ('MIT', 'Apache-2.0') if name in part['licence'].split(' OR ')]
        if not chosen:
            raise ValueError('%s %s has no licence file and is under %r, for which no text '
                             'is known' % (part['name'], part['version'], part['licence']))
        ids = ' '.join(licence(name) for name in chosen)
        if part['sha256'] is None:
            lines.append('%s: from Slint\'s own source, %s; %s' % (head, HOLDER, ids))
        else:
            lines.append('%s: no license file in the crate; by %s; %s' % (
                head, ', '.join(authors) or 'its authors', ids))
    return lines


def document(pins, parts, crates, text, beside):
    """The notices as one text. `text` gives a pinned text by its name."""
    texts = Texts()

    def licence(name):
        return texts.add(text('slint/LICENSES/%s.txt' % name), 'the text of ' + name)

    def licences(expression):
        return ' '.join(licence(name) for name in sorted(identifiers(expression))
                        if name not in OWN)

    source = pins['source']
    out = [
        'Notices for Slint %s as a package of oscmix-desk\'s desktop app carries it'
        % pins['version'],
        '=' * 78, '',
        'Written by scripts/slint-notices.py from Slint\'s published wheels, their own',
        'list of components, the crates that list names, Slint\'s source archive, its',
        'map of its files\' licenses and the texts packaging/slint-wheels.json names.',
        'Do not edit it.', '',
        'Slint', RULE, '', HOLDER, '',
        'Slint is offered under the GNU General Public License, version 3 only, or one',
        'of two licenses of its own. The package takes it under the GNU General Public',
        'License, version 3: the text is the file LICENSE beside this one. Its source',
        'is the archive %s that Slint publishes (SHA-256' % source['file'],
        source['sha256'] + '),', 'together with the crates listed below.', '',
        'What Slint says of files in the folders a wheel is built from that are under',
        'another license or have another holder (the T numbers name texts below):', '']
    for paths, expression, holder in slint_map(text('slint/REUSE.toml')):
        out += ['  ' + path for path in paths]
        out += ['    ' + '; '.join(filter(None, (expression, holder, licences(expression)))), '']
    for name, note in beside:
        named = ' '.join(licences(found)
                         for found in re.findall(r'SPDX-License-Identifier: *(.+)', note))
        out += ['  ' + name] + ['    ' + line for line in note.splitlines() if line]
        out += ['    ' + named, '']
    out += ['Inside the binary and not in Slint\'s list', RULE, '',
            'Slint\'s list names the crates and not the code a crate is built with. This',
            'much of such code is known to be inside:', '']
    for part in pins['built_in']:
        ident = texts.add(text(part['text']), 'the license of ' + part['name'])
        out.append('%s (%s)%s: %s' % (part['name'], part['why'],
                                     '; ' + part['by'] if 'by' in part else '', ident))
    out += ['', 'Components (%d)' % len(parts), RULE, '',
            'Each line names a component, its license as Slint\'s list states it, and the',
            'texts below that its crate carries. A text that several carry is printed once,',
            'under the place where it was first found.', '']
    out += component_lines(parts, crates, texts, licence)
    out.append('')
    for ident, origin, body in texts.order:
        out += [RULE, '%s: %s' % (ident, origin), RULE, '', body.rstrip('\n'), '']
    return '\n'.join(out)


def sources(pins, parts):
    """Every input by its place in the folder, with where it comes from."""
    found = [(item['file'], item['url'])
             for item in [*pins['wheels'].values(), pins['source']]]
    found += [('texts/' + name, item['url']) for name, item in pins['texts'].items()]
    found += [('crates/%s-%s.crate' % (part['name'], part['version']),
               CRATES % (part['name'], part['name'], part['version']))
              for part in parts if part['sha256']]
    return found


def components(pins, directory):
    """The wheels' components as one list, from the pinned wheels alone."""
    return merged({machine: listed(taken(directory / wheel['file'], wheel['sha256']))
                   for machine, wheel in pins['wheels'].items()})


def written(pins, directory):
    """The notices and the record of what they were written for."""
    parts = components(pins, directory)
    crates = {(part['name'], part['version']): crate(taken(
        directory / 'crates' / ('%s-%s.crate' % (part['name'], part['version'])),
        part['sha256'])) for part in parts if part['sha256']}

    def text(name):
        if name not in pins['texts']:
            raise ValueError('the pins name no text ' + name)
        return plain(taken(directory / 'texts' / name, pins['texts'][name]['sha256']))

    source = taken(directory / pins['source']['file'], pins['source']['sha256'])
    notices = document(pins, parts, crates, text, notes_beside(source))
    lines = ',\n'.join('  ' + json.dumps(part, sort_keys=True) for part in parts)
    record = ('{\n "version": %s,\n "notices_sha256": %s,\n "components": [\n%s\n ]\n}\n'
              % (json.dumps(pins['version']), json.dumps(sha256(notices.encode())), lines))
    return notices, record, len(parts)


def main():
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--inputs', type=Path, required=True, metavar='DIR',
                        help='the folder of inputs, laid out as this script\'s head says')
    parser.add_argument('--pins', type=Path, default=root / 'packaging/slint-wheels.json',
                        help='the pinned Slint (default: packaging/slint-wheels.json)')
    parser.add_argument('--output', type=Path, metavar='DIR',
                        help='where the two files are written (default: beside the pins)')
    parser.add_argument('--list', action='store_true',
                        help='print each input and where it comes from; write nothing')
    args = parser.parse_args()
    try:
        pins = json.loads(args.pins.read_text())
        if args.list:
            wheels = all((args.inputs / wheel['file']).is_file()
                         for wheel in pins['wheels'].values())
            for name, url in sources(pins, components(pins, args.inputs) if wheels else ()):
                print(name + '\t' + url)
            if not wheels:
                print('the crates are listed once the wheels are in ' + str(args.inputs),
                      file=sys.stderr)
            return 0
        notices, record, count = written(pins, args.inputs)
    except KeyError as error:
        print('cannot write the notices: %s is missing' % error, file=sys.stderr)
        return 1
    except (OSError, ValueError, tarfile.TarError, zipfile.BadZipFile) as error:
        print('cannot write the notices: %s' % error, file=sys.stderr)
        return 1
    output = args.output or args.pins.parent
    (output / 'slint-notices.txt').write_text(notices)
    (output / 'slint-components.json').write_text(record)
    print('wrote the notices of %d components to %s' % (count, output))
    return 0


if __name__ == '__main__':
    sys.exit(main())
