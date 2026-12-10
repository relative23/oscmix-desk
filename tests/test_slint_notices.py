"""The notices of the desktop app's toolkit: written from inputs that are each taken
only with a known hash, a line for every component with the texts its crate carries,
and kept in the repository as the script wrote them."""

import hashlib
import io
import json
import subprocess
import sys
import tarfile
import zipfile

import pytest
from support import repo_file

SCRIPT = repo_file('scripts/slint-notices.py')
OWN = 'GPL-3.0-only OR LicenseRef-Slint-Royalty-free-2.0 OR LicenseRef-Slint-Software-3.0'
HOLDER = 'Copyright © SixtyFPS GmbH <info@slint.dev>'
RULE = '-' * 78
#: The crates of the fixture: their files, and the licence the wheels' lists state.
CRATES = {
    ('alpha', '1.0'): ('MIT OR Apache-2.0', {
        'Cargo.toml': '[package]\nname = "alpha"\n',
        'LICENSE-MIT': 'MIT text of alpha\n\nsecond paragraph\n',
        'LICENSE-APACHE': 'Apache text of alpha\n',
        'licenses': None,
        'src/license.rs': '// code, no licence\n'}),
    # The same text as alpha's, with other line endings and bare ends: one text.
    ('beta', '2.1'): ('MIT', {
        'Cargo.toml': '[package]\nname = "beta"\n',
        'LICENSE': 'MIT text of alpha  \r\n\r\nsecond paragraph\r\n\r\n',
        'docs/NOTICE.md': 'notice of beta\n'}),
    # A text that is not UTF-8: the quotation marks of Windows-1252.
    ('delta', '4.0'): ('BSD-3-Clause', {
        'Cargo.toml': '[package]\nname = "delta"\n',
        'COPYING': b'copying of delta, \x93quoted\x94\n'}),
    ('epsilon', '5.0'): ('MIT OR Apache-2.0 OR Zlib', {
        'Cargo.toml': '[package]\nname = "epsilon"\n'}),
    ('gamma', '0.3'): ('Apache-2.0', {
        'Cargo.toml': '[package]\nname = "gamma"\n'
                      'authors = ["Gamma Authors <gamma@example.org>", "Second Author"]\n',
        'src/lib.rs': '',
        'tests/Cargo.toml': '[package]\nname = "tests"\nauthors = ["Somebody Else"]\n'}),
    # A crate of the registry under Slint's own choice of licences is a crate like any.
    ('zeta', '1.0'): (OWN, {
        'Cargo.toml': '[package]\nname = "zeta"\n', 'LICENSE.md': 'text of zeta\n'}),
}
#: Slint's own parts in the lists: no crate, no hash.
INSIDE = {('i-slint-core', '9.8.7'): OWN, ('vtable', '0.5'): 'MIT OR Apache-2.0'}
REUSE = '''version = 1

[[annotations]]
path = ["internal/icons/**.svg", "docs/icons/**.svg"]
SPDX-FileCopyrightText = "Icon Makers"
SPDX-License-Identifier = "MIT"

[[annotations]]
path = "docs/**.md"
SPDX-FileCopyrightText = "Doc Writers"
SPDX-License-Identifier = "CC-BY-4.0"

[[annotations]]
path = ["internal/**.md"]
SPDX-FileCopyrightText = "%s"
SPDX-License-Identifier = "%s"

[[annotations]]
path = "helper_crates/**.md"
SPDX-FileCopyrightText = "%s"
SPDX-License-Identifier = "(MIT OR Apache-2.0 WITH OFL-1.1-RFN) AND MIT"

[[annotations]]
path = ["internal/extra/**"]
SPDX-FileCopyrightText = "Somebody Else"
SPDX-License-Identifier = "%s"
''' % (HOLDER, OWN, HOLDER, OWN)
TEXTS = {
    'slint/REUSE.toml': REUSE,
    'slint/LICENSES/MIT.txt': 'standard MIT\n',
    'slint/LICENSES/Apache-2.0.txt': 'standard Apache\n',
    'slint/LICENSES/OFL-1.1-RFN.txt': 'standard OFL\n',
    'skia/LICENSE': 'text of Skia\n',
    'wuffs/LICENSE': 'standard Apache\n',
}
BUILT_IN = [{'name': 'Skia', 'text': 'skia/LICENSE', 'why': 'the renderer'},
            {'name': 'Wuffs', 'text': 'wuffs/LICENSE', 'why': 'inside Skia',
             'by': 'Copyright Wuffs Authors'}]
SOURCE = {
    'slint-9.8.7/README.md': 'Slint\n',
    'slint-9.8.7/internal/font/Face.ttf.license':
        'SPDX-FileCopyrightText: Face Authors\n\nSPDX-License-Identifier: OFL-1.1-RFN\n',
    'slint-9.8.7/internal/odd.license': None,
    'slint-9.8.7/api/logo.svg.license':
        'SPDX-FileCopyrightText: Logo Makers\nSPDX-License-Identifier: MIT\n',
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def archive(members):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode='w:gz') as tar:
        for name, text in members.items():
            info = tarfile.TarInfo(name)
            if text is None:
                info.type = tarfile.DIRTYPE
                tar.addfile(info)
            else:
                body = text if isinstance(text, bytes) else text.encode()
                info.size = len(body)
                tar.addfile(info, io.BytesIO(body))
    return data.getvalue()


def wheel(parts, lists=1):
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as packed:
        packed.writestr('slint/__init__.py', '')
        for number in range(lists):
            packed.writestr('slint-9.8.7.dist-info/sboms/list%d.cyclonedx.json' % number,
                            json.dumps({'components': parts}))
    return data.getvalue()


def build(directory, stated=None, aarch64=None, texts=None, lists=1):
    """A folder of inputs and its pins. `stated` changes a licence in both wheels'
    lists, `aarch64` in that wheel's list alone."""
    folder = directory / 'inputs'
    hashes = {}
    for (name, version), (_, members) in CRATES.items():
        data = archive({'%s-%s/%s' % (name, version, inside): text
                        for inside, text in members.items()})
        path = folder / 'crates' / ('%s-%s.crate' % (name, version))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        hashes[(name, version)] = digest(data)
    pins = {'version': '9.8.7', 'wheels': {}, 'texts': {}, 'built_in': BUILT_IN}
    for machine in ('x86_64', 'aarch64'):
        licences = {**{key: licence for key, (licence, _) in CRATES.items()}, **INSIDE,
                    **(stated or {}), **((aarch64 or {}) if machine == 'aarch64' else {})}
        parts = []
        for (name, version), licence in licences.items():
            part = {'name': name, 'version': version, 'licenses': [{'expression': licence}]}
            if (name, version) in hashes:
                part['hashes'] = [{'alg': 'MD5', 'content': 'unused'},
                                  {'alg': 'SHA-256', 'content': hashes[(name, version)]}]
            if name == 'delta':
                part['scope'] = 'excluded'
            if name != 'delta' or machine == 'x86_64':
                parts.append(part)
        # Neither the lists nor the pins are in the order the notices have.
        data = wheel(parts[::-1], lists)
        name = 'slint-9.8.7-%s.whl' % machine
        (folder / name).write_bytes(data)
        pins['wheels'][machine] = {'file': name, 'sha256': digest(data),
                                   'url': 'https://wheels.example/' + name}
    source = archive(SOURCE)
    (folder / 'slint-9.8.7.tar.gz').write_bytes(source)
    pins['source'] = {'file': 'slint-9.8.7.tar.gz', 'sha256': digest(source),
                      'url': 'https://wheels.example/slint-9.8.7.tar.gz'}
    for name, text in {**TEXTS, **(texts or {})}.items():
        path = folder / 'texts' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        pins['texts'][name] = {'sha256': digest(text.encode()),
                               'url': 'https://texts.example/' + name}
    (directory / 'out').mkdir()
    (directory / 'pins.json').write_text(json.dumps(pins))
    return folder


def run(directory, *more, output=None):
    """The script, started in the folder of inputs with the place of its output."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), '--inputs', str(directory / 'inputs'), '--pins',
         str(directory / 'pins.json'), *more,
         *(('--output', str(directory / 'out')) if output is None else output)],
        cwd=directory / 'inputs', capture_output=True, text=True, check=False)


def refused(directory, words):
    result = run(directory)
    assert result.returncode == 1
    assert result.stderr.startswith('cannot write the notices: ')
    assert words in result.stderr
    assert result.stdout == ''
    assert list((directory / 'out').iterdir()) == []
    return result


#: What the script writes for the fixture, but for the source archive's hash.
EXPECTED = '''Notices for Slint 9.8.7 as a package of oscmix-desk's desktop app carries it
==============================================================================

Written by scripts/slint-notices.py from Slint's published wheels, their own
list of components, the crates that list names, Slint's source archive, its
map of its files' licenses and the texts packaging/slint-wheels.json names.
Do not edit it.

Slint
RULE

Copyright © SixtyFPS GmbH <info@slint.dev>

Slint is offered under the GNU General Public License, version 3 only, or one
of two licenses of its own. The package takes it under the GNU General Public
License, version 3: the text is the file LICENSE beside this one. Its source
is the archive slint-9.8.7.tar.gz that Slint publishes (SHA-256
SOURCE),
together with the crates listed below.

What Slint says of files in the folders a wheel is built from that are under
another license or have another holder (the T numbers name texts below):

  internal/icons/**.svg
    MIT; Icon Makers; T001

  helper_crates/**.md
    (MIT OR Apache-2.0 WITH OFL-1.1-RFN) AND MIT; HOLDER; T002 T001 T003

  internal/extra/**
    OWN; Somebody Else

  api/logo.svg
    SPDX-FileCopyrightText: Logo Makers
    SPDX-License-Identifier: MIT
    T001

  internal/font/Face.ttf
    SPDX-FileCopyrightText: Face Authors
    SPDX-License-Identifier: OFL-1.1-RFN
    T003

Inside the binary and not in Slint's list
RULE

Slint's list names the crates and not the code a crate is built with. This
much of such code is known to be inside:

Skia (the renderer): T004
Wuffs (inside Skia); Copyright Wuffs Authors: T002

Components (8)
RULE

Each line names a component, its license as Slint's list states it, and the
texts below that its crate carries. A text that several carry is printed once,
under the place where it was first found.

alpha 1.0 (MIT OR Apache-2.0): T005 T006
beta 2.1 (MIT): T006 T007
delta 4.0 (BSD-3-Clause, only on x86_64, build only): T008
epsilon 5.0 (MIT OR Apache-2.0 OR Zlib): no license file in the crate; by its authors; T001 T002
gamma 0.3 (Apache-2.0): no license file in the crate; by Gamma Authors, Second Author; T002
i-slint-core 9.8.7 (OWN): from Slint's own source, see "Slint" above
vtable 0.5 (MIT OR Apache-2.0): from Slint's own source, HOLDER; T001 T002
zeta 1.0 (OWN): T009

RULE
T001: the text of MIT
RULE

standard MIT

RULE
T002: the text of Apache-2.0
RULE

standard Apache

RULE
T003: the text of OFL-1.1-RFN
RULE

standard OFL

RULE
T004: the license of Skia
RULE

text of Skia

RULE
T005: LICENSE-APACHE in alpha 1.0
RULE

Apache text of alpha

RULE
T006: LICENSE-MIT in alpha 1.0
RULE

MIT text of alpha

second paragraph

RULE
T007: docs/NOTICE.md in beta 2.1
RULE

notice of beta

RULE
T008: COPYING in delta 4.0
RULE

copying of delta, OPENquotedCLOSE

RULE
T009: LICENSE.md in zeta 1.0
RULE

text of zeta
'''.replace('RULE', RULE).replace('OWN', OWN).replace('HOLDER', HOLDER).replace(
    'OPEN', chr(0x201c)).replace('CLOSE', chr(0x201d))


def test_the_notices_name_every_component_with_the_texts_its_crate_carries(tmp_path):
    folder = build(tmp_path)
    result = run(tmp_path)
    assert result.returncode == 0, result.stderr
    assert result.stdout == 'wrote the notices of 8 components to %s\n' % (tmp_path / 'out')
    source = digest((folder / 'slint-9.8.7.tar.gz').read_bytes())
    assert (tmp_path / 'out/slint-notices.txt').read_text() == EXPECTED.replace('SOURCE', source)


def test_the_record_says_what_the_notices_were_written_for(tmp_path):
    folder = build(tmp_path)
    assert run(tmp_path).returncode == 0
    written = (tmp_path / 'out/slint-components.json').read_text()
    record = json.loads(written)
    assert record['version'] == '9.8.7'
    assert record['notices_sha256'] == digest((tmp_path / 'out/slint-notices.txt').read_bytes())
    both = ['aarch64', 'x86_64']
    assert [(part['name'], part['version'], part['licence'], part['machines'], part['scope'])
            for part in record['components']] == [
        ('alpha', '1.0', 'MIT OR Apache-2.0', both, 'required'),
        ('beta', '2.1', 'MIT', both, 'required'),
        ('delta', '4.0', 'BSD-3-Clause', ['x86_64'], 'excluded'),
        ('epsilon', '5.0', 'MIT OR Apache-2.0 OR Zlib', both, 'required'),
        ('gamma', '0.3', 'Apache-2.0', both, 'required'),
        ('i-slint-core', '9.8.7', OWN, both, 'required'),
        ('vtable', '0.5', 'MIT OR Apache-2.0', both, 'required'),
        ('zeta', '1.0', OWN, both, 'required')]
    assert [part['sha256'] for part in record['components']] == [
        *(digest((folder / 'crates' / name).read_bytes()) for name in (
            'alpha-1.0.crate', 'beta-2.1.crate', 'delta-4.0.crate', 'epsilon-5.0.crate',
            'gamma-0.3.crate')),
        None, None, digest((folder / 'crates/zeta-1.0.crate').read_bytes())]
    # A component a line, so that a change of the pinned Slint reads as its diff.
    assert len(written.splitlines()) == 4 + 8 + 2


def test_the_two_files_are_written_beside_the_pins_unless_another_place_is_named(tmp_path):
    build(tmp_path)
    result = run(tmp_path, output=())
    assert result.returncode == 0, result.stderr
    assert result.stdout == 'wrote the notices of 8 components to %s\n' % tmp_path
    assert sorted(path.name for path in tmp_path.iterdir() if path.is_file()) == [
        'pins.json', 'slint-components.json', 'slint-notices.txt']
    assert list((tmp_path / 'out').iterdir()) == []


@pytest.mark.parametrize('name', [
    'slint-9.8.7-x86_64.whl', 'slint-9.8.7.tar.gz', 'crates/alpha-1.0.crate',
    'texts/skia/LICENSE', 'texts/slint/REUSE.toml', 'texts/slint/LICENSES/MIT.txt'])
def test_an_input_is_taken_only_with_the_hash_that_is_known_for_it(tmp_path, name):
    path = build(tmp_path) / name
    known = digest(path.read_bytes())
    path.write_bytes(path.read_bytes() + b'\n')
    refused(tmp_path, '%s is not the file that is expected: sha256 %s, expected %s' % (
        path.name, digest(path.read_bytes()), known))
    path.unlink()
    assert "[Errno 2] No such file or directory: '%s'" % path in refused(tmp_path, '').stderr


def test_wheels_that_differ_about_a_component_are_refused(tmp_path):
    build(tmp_path, aarch64={('alpha', '1.0'): 'MIT'})
    refused(tmp_path, 'alpha 1.0 differs between the wheels')


@pytest.mark.parametrize('lists', [0, 2])
def test_a_wheel_holds_one_list_of_components(tmp_path, lists):
    build(tmp_path, lists=lists)
    refused(tmp_path, 'a wheel holds %d lists of components' % lists)


@pytest.mark.parametrize('licence', [
    'Zlib', 'Apache-2.0 AND Unicode-3.0', 'Apache-2.0 WITH LLVM-exception',
    '(MIT OR Apache-2.0) AND Unicode-3.0'])
def test_a_crate_without_a_licence_file_is_taken_only_under_a_licence_with_a_known_text(
        tmp_path, licence):
    build(tmp_path, stated={('gamma', '0.3'): licence})
    refused(tmp_path, 'gamma 0.3 has no licence file and is under %r, for which no text is '
                      'known' % licence)


def test_a_licence_slints_map_names_needs_a_pinned_text(tmp_path):
    build(tmp_path, texts={'slint/REUSE.toml': REUSE.replace(
        '"Icon Makers"\nSPDX-License-Identifier = "MIT"',
        '"Icon Makers"\nSPDX-License-Identifier = "CC0-1.0"')})
    refused(tmp_path, 'the pins name no text slint/LICENSES/CC0-1.0.txt')


def test_pins_that_lack_a_part_are_refused_in_words(tmp_path):
    build(tmp_path)
    pins = json.loads((tmp_path / 'pins.json').read_text())
    del pins['built_in']
    (tmp_path / 'pins.json').write_text(json.dumps(pins))
    assert refused(tmp_path, '').stderr == "cannot write the notices: 'built_in' is missing\n"


def test_the_inputs_are_listed_with_where_each_comes_from(tmp_path):
    folder = build(tmp_path)
    listed = run(tmp_path, '--list')
    lines = [
        'slint-9.8.7-x86_64.whl\thttps://wheels.example/slint-9.8.7-x86_64.whl',
        'slint-9.8.7-aarch64.whl\thttps://wheels.example/slint-9.8.7-aarch64.whl',
        'slint-9.8.7.tar.gz\thttps://wheels.example/slint-9.8.7.tar.gz',
        'texts/slint/REUSE.toml\thttps://texts.example/slint/REUSE.toml',
        'texts/slint/LICENSES/MIT.txt\thttps://texts.example/slint/LICENSES/MIT.txt',
        'texts/slint/LICENSES/Apache-2.0.txt\thttps://texts.example/slint/LICENSES/Apache-2.0.txt',
        ('texts/slint/LICENSES/OFL-1.1-RFN.txt\t'
         'https://texts.example/slint/LICENSES/OFL-1.1-RFN.txt'),
        'texts/skia/LICENSE\thttps://texts.example/skia/LICENSE',
        'texts/wuffs/LICENSE\thttps://texts.example/wuffs/LICENSE',
        'crates/alpha-1.0.crate\thttps://static.crates.io/crates/alpha/alpha-1.0.crate',
        'crates/beta-2.1.crate\thttps://static.crates.io/crates/beta/beta-2.1.crate',
        'crates/delta-4.0.crate\thttps://static.crates.io/crates/delta/delta-4.0.crate',
        'crates/epsilon-5.0.crate\thttps://static.crates.io/crates/epsilon/epsilon-5.0.crate',
        'crates/gamma-0.3.crate\thttps://static.crates.io/crates/gamma/gamma-0.3.crate',
        'crates/zeta-1.0.crate\thttps://static.crates.io/crates/zeta/zeta-1.0.crate']
    assert (listed.returncode, listed.stdout.splitlines(), listed.stderr) == (0, lines, '')
    # The crates are named by the wheels' lists: without a wheel only the rest is listed.
    (folder / 'slint-9.8.7-aarch64.whl').unlink()
    early = run(tmp_path, '--list')
    assert (early.returncode, early.stdout.splitlines()) == (0, lines[:9])
    assert early.stderr == 'the crates are listed once the wheels are in %s\n' % folder
    assert list((tmp_path / 'out').iterdir()) == []


def test_the_pinned_inputs_are_listed_from_the_projects_own_pins(tmp_path):
    listed = subprocess.run([sys.executable, str(SCRIPT), '--inputs', str(tmp_path), '--list'],
                            capture_output=True, text=True, check=False)
    assert listed.returncode == 0
    lines = listed.stdout.splitlines()
    assert len(lines) == 3 + 11
    packages = 'https://files.pythonhosted.org/packages/'
    assert lines[2] == ('slint-1.19.1b1.tar.gz\t' + packages + '37/d9/'
                        '93de714e0fbc3dd0de609a076e64eeaaa63f706302e0426efdc51b7a4da6/'
                        'slint-1.19.1b1.tar.gz')
    assert lines[3] == ('texts/slint/REUSE.toml\thttps://raw.githubusercontent.com/slint-ui/'
                        'slint/5d235f5fbf237c74d18c1c6af4dd1821fe46acd0/REUSE.toml')
    assert listed.stderr == 'the crates are listed once the wheels are in %s\n' % tmp_path
