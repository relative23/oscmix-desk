"""The About window's words: the notices the GNU General Public License asks
an interactive program to show, and where the licence texts are."""

from pathlib import Path

from support import repo_file

from oscmix_desk_app import about


def test_the_copyright_line_is_the_notice_s_own():
    assert repo_file('COPYRIGHT').read_text().splitlines()[1] == about.COPYRIGHT


def test_the_window_says_the_licence_the_warranty_and_every_part():
    shown = about.about_window('0.11.0', repo_file('src/oscmix_desk_app'))
    assert shown['app'][0] == 'Version 0.11.0'
    assert shown['app'][1].startswith('Toolkit: Slint ')
    assert shown['app'][2] == 'Copyright (C) 2026 oscmix-desk contributors'
    terms = ' '.join(line for line in shown['terms'] if line)
    assert 'GNU General Public License' in terms
    assert 'version 3 of the License, or (at your option) any later version.' in terms
    assert 'ABSOLUTELY NO WARRANTY' in terms
    assert '' in shown['terms']
    assert ' '.join(shown['parts']) == (
        'oscmix (the backend): ISC license, Copyright (C) 2023-2024 Michael Forney. '
        'Slint (the toolkit): GNU General Public License, version 3, Copyright (C) SixtyFPS '
        'GmbH. Archivo (the font): SIL Open Font License 1.1, Copyright 2020 The Archivo '
        'Project Authors.')
    where = ' '.join(shown['where'])
    assert str(repo_file('LICENSE').parent) in where
    assert 'https://www.gnu.org/licenses/' in where


def test_every_line_fits_the_window_s_cards():
    shown = about.about_window('0.11.0', repo_file('src/oscmix_desk_app'))
    for card in ('terms', 'parts', 'where'):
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
    assert about.licences(repo_file('src/oscmix_desk_app')) == str(repo_file('LICENSE').parent)
    assert about.licences(Path('/opt/elsewhere/oscmix_desk_app')) == ''


def test_without_the_texts_the_window_says_where_they_come_from(tmp_path):
    shown = about.about_window('0.11.0', tmp_path / 'oscmix_desk_app')
    assert shown['where'][0] == 'A package of the app carries the license texts and notices.'
