"""The notices of the desktop app's toolkit as the repository keeps them: written for
the pinned Slint, a line for each of its components, every text that is named, and the
components of the toolkit the tests run with."""

import hashlib
import importlib.metadata
import json
import platform
import re

import pytest
from support import repo_file

OWN = 'GPL-3.0-only OR LicenseRef-Slint-Royalty-free-2.0 OR LicenseRef-Slint-Software-3.0'
HOLDER = 'Copyright © SixtyFPS GmbH <info@slint.dev>'
RULE = '-' * 78


def digest(data):
    return hashlib.sha256(data).hexdigest()


def kept():
    pins = json.loads(repo_file('packaging/slint-wheels.json').read_text())
    record = json.loads(repo_file('packaging/slint-components.json').read_text())
    return pins, record, repo_file('packaging/slint-notices.txt').read_text()


def test_the_kept_notices_are_the_ones_written_for_the_pinned_slint():
    pins, record, notices = kept()
    assert record['version'] == pins['version']
    assert record['notices_sha256'] == digest(notices.encode())
    parts = record['components']
    assert (len(parts), len([part for part in parts if part['sha256']])) == (513, 495)
    assert sorted(part['name'] for part in parts if part['machines'] != ['aarch64', 'x86_64']) == [
        'multiversion', 'multiversion-macros', 'target-features']
    assert all(part['machines'] in (['aarch64', 'x86_64'], ['x86_64']) for part in parts)
    assert set(pins['wheels']) == {'aarch64', 'x86_64'}
    for item in [pins['source'], *pins['wheels'].values()]:
        assert item['url'].startswith('https://files.pythonhosted.org/packages/')
        assert item['url'].endswith('/' + item['file'])
    for name, item in pins['texts'].items():
        assert re.fullmatch('[0-9a-f]{64}', item['sha256']), name
        # A text comes from a commit, not from a branch that moves.
        assert re.fullmatch(r'https://raw\.githubusercontent\.com/[\w.-]+/[\w.-]+/[0-9a-f]{40}/.+',
                            item['url']), name
    assert {part['text'] for part in pins['built_in']} <= set(pins['texts'])


def test_every_component_of_the_kept_notices_has_its_line_and_every_text_is_there():
    _, record, notices = kept()
    headed = re.findall(r'(?m)^(T\d{3}): ', notices)
    assert headed == ['T%03d' % number for number in range(1, len(headed) + 1)]
    assert len(headed) == 287
    named = set()
    for part in record['components']:
        head = '%s %s (%s' % (part['name'], part['version'], part['licence'])
        lines = [line for line in notices.splitlines() if line.startswith(head)]
        assert len(lines) == 1, head
        ids = re.findall(r'T\d{3}', lines[0].split('): ', 1)[1])
        if part['licence'] == OWN:
            assert lines[0].endswith('): from Slint\'s own source, see "Slint" above')
        else:
            assert ids, head
        named.update(ids)
    assert named <= set(headed)
    # What no component names is named by Slint's map or is inside the binary. Wuffs
    # has the text of the Apache licence that crates carry too: T009 is theirs as well.
    assert sorted(set(headed) - named) == ['T001', 'T004', 'T005', 'T006', 'T007', 'T008',
                                           'T010']


def test_the_kept_notices_name_slint_and_what_its_binary_holds_beyond_the_crates():
    pins, _, notices = kept()
    for words in (
            HOLDER,
            'The package takes it under the GNU General Public\nLicense, version 3:',
            'is the archive %s that Slint publishes (SHA-256\n%s),' % (
                pins['source']['file'], pins['source']['sha256']),
            '  **/MadeWithSlint-**.svg\n',
            '    CC-BY-ND-4.0; ' + HOLDER + '; T001\n',
            ('  internal/common/sharedfontique/Inter-VariableFont.ttf\n'
             '    SPDX-FileCopyrightText: Copyright 2020 The Inter Project Authors'),
            '    SPDX-License-Identifier: OFL-1.1-RFN\n    T006\n',
            'Skia (the Skia renderer: skia-bindings 0.157.0 builds Skia m157): T007\n',
            'skcms (Skia\'s colour module): T008\n',
            ('Wuffs (built into Skia: the x86-64 binary names wuffs-v0.3.c); '
             'Copyright 2017 The Wuffs Authors: T009\n'),
            'Vulkan Memory Allocator (built into Skia: the x86-64 binary holds its symbols): T010',
            'T001: the text of CC-BY-ND-4.0\n' + RULE + '\n\nCreative Commons Attribution-No',
            'T006: the text of OFL-1.1-RFN\n',
            'T007: the license of Skia\n' + RULE + '\n\nCopyright (c) 2011 Google Inc.',
            ('T010: the license of Vulkan Memory Allocator\n' + RULE + '\n\n'
             'Copyright (c) 2017-2026 Advanced Micro Devices, Inc.')):
        assert words in notices, words


def test_the_kept_record_names_the_components_of_the_installed_toolkit():
    pins, record, _ = kept()
    try:
        files = importlib.metadata.files('slint') or []
    except importlib.metadata.PackageNotFoundError:
        pytest.skip('Slint is not installed')
    assert importlib.metadata.version('slint') == pins['version']
    lists = [path for path in files if path.name.endswith('.cyclonedx.json')]
    assert len(lists) == 1
    named = sorted((part['name'], part['version'])
                   for part in json.loads(lists[0].read_text())['components'])
    assert named == sorted((part['name'], part['version']) for part in record['components']
                           if platform.machine() in part['machines'])
