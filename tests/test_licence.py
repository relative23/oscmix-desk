"""The project states its licence the same way everywhere: the GNU GPL, version 3 or
later, for its own files, and ISC for the changes it offers to oscmix."""
# The licence file alone does not say "or later": the notice COPYRIGHT does, so it goes
# wherever the licence goes.

import hashlib
import re
import subprocess
import sys

from support import repo_file
from test_install_sh import backend_identity_stub

#: SHA-256 of the licence's text as gnu.org publishes it (gpl-3.0.txt).
GPL3 = '3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986'
ISC_GRANT = ('Permission to use, copy, modify, and/or distribute this software for any purpose\n'
             'with or without fee is hereby granted, provided that the above copyright notice\n'
             'and this permission notice appear in all copies.\n')
PACKAGING = ('scripts/package_formats.py', 'scripts/package_gtk.py',
             'scripts/package_repository_client.py', 'packaging/nix/package.nix')


def flowed(*parts):
    """A file's text with every run of white space as one blank."""
    return ' '.join(repo_file(*parts).read_text().split())


def test_the_licence_file_is_the_gpl_version_3_as_published():
    assert hashlib.sha256(repo_file('LICENSE').read_bytes()).hexdigest() == GPL3


def test_the_readme_names_the_licence_the_patches_and_the_old_releases():
    readme = flowed('README.md')
    assert ('oscmix-desk is free software under the GNU General Public License, version 3 or '
            '(at your option) any later version, and comes without any warranty: the notice '
            'is in [COPYRIGHT](COPYRIGHT), the license in [LICENSE](LICENSE).') in readme
    assert ('Releases up to 0.10.2 were published under the MIT license and stay under it.'
            in readme)
    assert "are offered under ISC, oscmix's own license" in readme
    assert 'the packages declare GPL-3.0-or-later, ISC and Unlicense.' in readme
    assert ('Archivo, is under the SIL Open Font License 1.1 '
            '([OFL.txt](src/oscmix_desk_app/ui/fonts/OFL.txt)).') in readme
    assert ('A package of the desktop app holds the Slint toolkit, which it takes under the '
            'GNU General Public License, version 3; the notices of Slint, of its components '
            'and of the code inside its binary are in '
            '[packaging/slint-notices.txt](packaging/slint-notices.txt).') in readme
    assert ('(https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](LICENSE)'
            in readme)
    assert 'license-MIT' not in readme
    assert 'MIT licensed' not in readme


def test_the_notice_names_the_version_the_holders_and_the_other_licences():
    notice = repo_file('COPYRIGHT').read_text()
    assert notice.startswith('oscmix-desk\nCopyright (C) 2026 oscmix-desk contributors\n\n')
    said = ' '.join(notice.split())
    assert ('you can redistribute it and/or modify it under the terms of the GNU General Public '
            'License as published by the Free Software Foundation, either version 3 of the '
            'License, or (at your option) any later version.') in said
    assert 'WITHOUT ANY WARRANTY' in said
    assert 'up to 0.10.2 were published under the MIT license and stay under it.' in said
    assert 'Copyright (C) 2023-2024 Michael Forney, under the ISC license.' in said
    assert 'Its intpack.h is under the Unlicense.' in said
    assert 'patches/ and builds the backend with are offered under the ISC license' in said
    assert 'version 3, is the file LICENSE beside this one;' in said
    assert "in oscmix's own LICENSE, which a package carries as oscmix-LICENSE." in said
    assert ('The text is patches/LICENSE, which a package carries as oscmix-patches-LICENSE.'
            in said)
    assert ('Archivo, Copyright 2020 The Archivo Project Authors, under the SIL Open Font '
            'License, version 1.1. The text is src/oscmix_desk_app/ui/fonts/OFL.txt, which a '
            'package of the app carries as Archivo-OFL.txt.') in said
    assert ('A package of the desktop app holds the Slint toolkit, Copyright (C) SixtyFPS '
            'GmbH, which it takes under the GNU General Public License, version 3. The notices '
            'of Slint, of its components and of the code inside its binary are '
            'packaging/slint-notices.txt, which a package of the app carries as '
            'Slint-NOTICES.txt.') in said
    contributing = flowed('CONTRIBUTING.md')
    assert ('a contribution is taken under the same license. A change to oscmix in '
            '[`patches/`](patches/README.md) is taken under ISC') in contributing


def test_the_changes_offered_to_oscmix_are_under_isc():
    text = repo_file('patches/LICENSE').read_text()
    assert ISC_GRANT in text
    assert '\nCopyright © 2026 oscmix-desk contributors\n' in text
    assert 'Copyright © 2023-2024 Michael Forney' in ' '.join(text.split())
    assert text.rstrip().endswith('THIS SOFTWARE.')
    guide = flowed('patches/README.md')
    assert ('The changes themselves are offered under the same ISC licence ([LICENSE](LICENSE) '
            'in this directory)') in guide
    assert 'under the GNU General Public License, version 3 or later' in guide
    assert 'MIT' not in guide


def test_every_package_declares_the_project_under_the_gpl_version_3_or_later():
    formats = repo_file('scripts/package_formats.py').read_text()
    assert formats.count('\nLicense: GPL-3.0-or-later AND ISC AND Unlicense\n') == 1
    assert formats.count("\nlicense=('GPL-3.0-or-later' 'ISC' 'Unlicense')\n") == 1
    companion = repo_file('scripts/package_gtk.py').read_text()
    assert companion.count('\nLicense: GPL-3.0-or-later AND ISC AND Unlicense\n') == 1
    client = repo_file('scripts/package_repository_client.py').read_text()
    assert client.count('\nLicense: GPL-3.0-or-later\n') == 1
    nix = repo_file('packaging/nix/package.nix').read_text()
    assert re.search(r'license = \[\s+lib\.licenses\.gpl3Plus\s+lib\.licenses\.isc\s+'
                     r'lib\.licenses\.unlicense', nix)
    for name in PACKAGING:
        text = repo_file(name).read_text()
        assert len(re.findall(r'(?m)^License:|^license=|license = \[', text)) == (
            2 if name == 'scripts/package_formats.py' else 1), name
        assert not re.search(r'\bMIT\b|licenses\.mit\b', text), name


def test_the_nix_package_carries_the_notice_and_the_three_texts():
    nix = repo_file('packaging/nix/package.nix').read_text()
    assert ('        ../../LICENSE\n        ../../COPYRIGHT\n        ../../patches/LICENSE\n'
            in nix)
    for source, name in (('LICENSE', 'LICENSE'), ('COPYRIGHT', 'COPYRIGHT'),
                         ('backend/LICENSE', 'oscmix-LICENSE'),
                         ('patches/LICENSE', 'oscmix-patches-LICENSE')):
        line = '    install_file 644 %s "$out/share/licenses/oscmix-desk/%s"\n' % (source, name)
        assert nix.count(line) == 1, line


def test_a_package_with_the_backend_carries_the_notice_and_the_three_texts(tmp_path):
    backend = tmp_path / 'backend'
    (backend / 'gtk').mkdir(parents=True)
    for name in ('oscmix', 'alsaseqio', 'gtk/oscmix-gtk'):
        (backend / name).write_text(backend_identity_stub())
        (backend / name).chmod(0o755)
    (backend / 'LICENSE').write_text('backend licence fixture\n')
    (backend / '.oscmix-desk-source.json').write_text('{"fixture": true}\n')
    (backend / 'gtk/oscmix.gschema.xml').write_text('<schemalist/>\n')
    for package, options in (('oscmix-desk', []), ('oscmix-desk-gtk', ['--gtk-only'])):
        stage = tmp_path / package
        subprocess.run(['bash', str(repo_file('scripts/stage-install.sh')), '--destdir',
                        str(stage), '--backend', str(backend), *options],
                       capture_output=True, text=True, check=True)
        texts = stage / 'usr/share/licenses' / package
        assert sorted(path.name for path in texts.iterdir()) == [
            'COPYRIGHT', 'LICENSE', 'oscmix-LICENSE', 'oscmix-patches-LICENSE']
        assert hashlib.sha256((texts / 'LICENSE').read_bytes()).hexdigest() == GPL3
        assert (texts / 'COPYRIGHT').read_bytes() == repo_file('COPYRIGHT').read_bytes()
        assert (texts / 'oscmix-LICENSE').read_text() == 'backend licence fixture\n'
        assert ISC_GRANT in (texts / 'oscmix-patches-LICENSE').read_text()


def test_the_repository_package_carries_the_notice_and_the_licence(tmp_path):
    code = ("import sys; from pathlib import Path; from package_repository_client import stage; "
            "stage(Path(sys.argv[1]), Path(sys.argv[2]), "
            "{'manager': 'apt', 'target': 'debian13', 'source_date_epoch': 1700000000})")
    root = repo_file('COPYRIGHT').parent
    subprocess.run([sys.executable, '-c', code, str(root), str(tmp_path / 'stage')],
                   cwd=root / 'scripts', capture_output=True, text=True, check=True)
    texts = tmp_path / 'stage/usr/share/licenses/oscmix-desk-repository'
    assert sorted(path.name for path in texts.iterdir()) == ['COPYRIGHT', 'LICENSE']
    assert hashlib.sha256((texts / 'LICENSE').read_bytes()).hexdigest() == GPL3
    assert (texts / 'COPYRIGHT').read_bytes() == repo_file('COPYRIGHT').read_bytes()
