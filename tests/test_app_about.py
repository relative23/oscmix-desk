"""The About window's words: the notices the GNU General Public License asks
an interactive program to show, and where the licence texts are."""

import hashlib
import re
import subprocess
from pathlib import Path

import pytest
from support import PROJECT_ROOT, repo_file

from oscmix_desk_app import about

#: The project's folder, the checkout's also where a mutation run has copied the app.
CHECKOUT = repo_file('LICENSE').parent
#: The names one person's commits carry, as the window names that person.
NAMES = dict.fromkeys(('simon', 'relative23', 'Simon Buttadauro'),
                      'Simon Buttadauro (relative23)')
#: The relative23 logo for a dark ground, as its owner's brand files hold it.
LOGO = '1ac41326b8c728b0e2c035c8f727c30867808a2c3782572b7ecbf92922485d44'
#: Who commits without being a person; GitHub commits a merge made on its site.
BOTS = ('GitHub', 'dependabot', 'github-actions', 'renovate')


def people(log):
    """The authors and co-authors of a log, one a line in the order of the
    commits, as the window names them: each once, bots left out."""
    named = []
    for line in log.splitlines():
        name = re.sub(r'\s*<[^>]*>\s*$', '', line).strip()
        if not name or name.endswith('[bot]') or name in BOTS:
            continue
        person = NAMES.get(name, name)
        if person not in named:
            named.append(person)
    return named


def test_the_copyright_line_is_the_notice_s_own():
    assert repo_file('COPYRIGHT').read_text().splitlines()[1] == about.COPYRIGHT


def test_the_window_says_the_licence_the_warranty_and_every_part(monkeypatch):
    monkeypatch.setattr(about, 'toolkit_version', lambda: '1.19.1b1')
    shown = about.about_window('0.11.0', CHECKOUT / 'src/oscmix_desk_app')
    assert shown['app'][0] == 'Version 0.11.0'
    assert shown['app'][1] == 'Toolkit: Slint 1.19.1 (Python package 1.19.1b1)'
    assert shown['app'][2] == 'Copyright (C) 2026 oscmix-desk contributors'
    assert shown['app'][3] == 'Contributors: Simon Buttadauro (relative23)'
    terms = ' '.join(line for line in shown['terms'] if line)
    assert 'GNU General Public License' in terms
    assert 'version 3 of the License, or (at your option) any later version.' in terms
    assert 'ABSOLUTELY NO WARRANTY' in terms
    assert '' in shown['terms']
    assert ' '.join(shown['parts']) == (
        'oscmix (the backend): ISC license, Copyright (C) 2023-2024 Michael Forney; '
        'contributors: Michael Forney, meg33, David Honour, Simon Buttadauro (relative23). '
        'Slint (the toolkit): GNU General Public License, version 3, Copyright (C) SixtyFPS '
        'GmbH. Archivo (the font): SIL Open Font License 1.1, Copyright 2020 The Archivo '
        'Project Authors.')
    where = ' '.join(shown['where'])
    assert str(CHECKOUT) in where
    assert 'https://www.gnu.org/licenses/' in where


def test_the_window_names_the_project_s_page_and_where_to_ask_for_support(tmp_path):
    shown = about.about_window('0.11.0', tmp_path)
    assert shown['links'] == [
        {'label': 'GitHub', 'text': 'github.com/relative23/oscmix-desk',
         'address': 'https://github.com/relative23/oscmix-desk'},
        {'label': 'Support', 'text': 'github.com/relative23/oscmix-desk/issues',
         'address': 'https://github.com/relative23/oscmix-desk/issues'}]


def test_a_press_on_an_address_says_whether_there_was_a_browser():
    assert about.opened('https://example.invalid/a', True) == (
        'Opening https://example.invalid/a in the browser')
    assert about.opened('https://example.invalid/a', False) == (
        'No browser was found to open https://example.invalid/a')


def test_the_logo_is_the_owner_s_file_and_the_notice_names_it():
    logo = 'src/oscmix_desk_app/ui/img/relative23.svg'
    assert hashlib.sha256(repo_file(logo).read_bytes()).hexdigest() == LOGO
    assert logo in repo_file('COPYRIGHT').read_text()


def test_every_line_fits_the_window_s_cards():
    shown = about.about_window('0.11.0', repo_file('src/oscmix_desk_app'))
    for card in ('app', 'terms', 'parts', 'where'):
        assert all(len(line) <= about.WIDTH for line in shown[card])


def test_the_licence_texts_are_found_where_a_package_and_a_checkout_put_them(tmp_path):
    installed = tmp_path / 'usr'
    (installed / 'lib/oscmix-desk/oscmix_desk_app').mkdir(parents=True)
    folder = installed / 'share/licenses/oscmix-desk-app'
    folder.mkdir(parents=True)
    package = installed / 'lib/oscmix-desk/oscmix_desk_app'
    assert about.licences(package) == ''
    (folder / 'LICENSE').write_text('GPL')
    assert about.licences(package) == str(folder)
    assert about.licences(CHECKOUT / 'src/oscmix_desk_app') == str(CHECKOUT)
    assert about.licences(Path('/opt/elsewhere/oscmix_desk_app')) == ''


def test_without_the_texts_the_window_says_where_they_come_from(tmp_path):
    shown = about.about_window('0.11.0', tmp_path / 'oscmix_desk_app')
    assert shown['where'][0] == 'A package of the app carries the license texts and notices.'


def test_the_toolkit_is_named_by_its_release_and_its_python_package():
    assert about.toolkit('1.19.1b1') == 'Slint 1.19.1 (Python package 1.19.1b1)'
    assert about.toolkit('1.17.0b2') == 'Slint 1.17.0 (Python package 1.17.0b2)'
    assert about.toolkit('1.20.0') == 'Slint 1.20.0'
    assert about.toolkit('1.20.0rc1') == 'Slint 1.20.0rc1'
    assert about.toolkit('not found') == 'Slint not found'


def test_the_contributors_are_the_people_of_the_project_s_history():
    if not (PROJECT_ROOT / '.git').exists():
        pytest.skip('a source tree without its history')
    def git(*arguments):
        return subprocess.run(['git', '-C', str(PROJECT_ROOT), *arguments], check=True,
                              capture_output=True, text=True).stdout
    assert git('rev-parse', '--is-shallow-repository').strip() == 'false'
    log = git('log', '--reverse', '--format=%aN%n%(trailers:key=Co-authored-by,valueonly)')
    assert people(log) == list(about.CONTRIBUTORS)


def test_people_are_named_once_in_order_and_bots_not_at_all():
    log = ('simon\nAda Lovelace\n\nrelative23\ndependabot[bot]\nGitHub\n'
           'Grace Hopper <grace@example.invalid>\nrenovate\nSimon Buttadauro\n')
    assert people(log) == ['Simon Buttadauro (relative23)', 'Ada Lovelace', 'Grace Hopper']


def test_the_backend_s_contributors_were_read_at_the_revision_that_is_built():
    # about.BACKEND_CONTRIBUTORS is what `git log --reverse --format=%aN` and
    # the Co-authored-by lines of oscmix say at this revision, bots left out.
    # Another pin asks for the names to be read again.
    read_at = '89ed835ecf8118a21d1d451be7d71944fa5ec384'
    pin = re.search(r'^OSCMIX_REF="\$\{OSCMIX_REF:-([0-9a-f]{40})\}"$',
                    repo_file('install.sh').read_text(), re.MULTILINE)
    assert pin is not None
    assert pin[1] == read_at
