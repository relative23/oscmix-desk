"""The app's own font: the file, its licence, and the window that draws with it."""

import hashlib

import pytest
from app_window import AVAILABLE, REASON, running
from support import repo_file

#: Archivo's variable file and its licence as google/fonts published them on 2026-12-08.
ARCHIVO = '0e094a7d3c7c4c25cf1310c4b30014f1dae9332220b1c2c88f4fa996f0b05053'
LICENCE = '108b4e57c9c796d3d38d0428ca7ee39de47ad93187302718d9b2d8864b9b716b'
#: The menu bar's eight words, each as many pixels wide as Archivo sets it. Another font
#: sets them differently (Liberation Sans, without "Desk": 19, 21, 28, 30, 37, 45, 25);
#: measure them again when the toolkit or the menu bar's type changes.
WORDS = [20, 22, 27, 28, 31, 39, 44, 26]


def font_file(name):
    return repo_file('src', 'oscmix_desk_app', 'ui', 'fonts', name)


def words(picture, left, right, top, bottom):
    """How wide each word in a band of the picture is: runs of columns with ink, a word
    ending where more than three columns are bare."""
    ground = picture.pixel(left, top)
    widths, first, last = [], None, left
    for x in range(left, right):
        inked = any(max(abs(a - b) for a, b in zip(picture.pixel(x, y), ground, strict=True)) > 48
                    for y in range(top, bottom))
        if inked:
            first, last = (x if first is None else first), x
        elif first is not None and x - last > 3:
            widths.append(last - first + 1)
            first = None
    return widths


def test_the_font_is_archivo_as_published_with_its_licence_beside_it():
    assert hashlib.sha256(font_file('Archivo.ttf').read_bytes()).hexdigest() == ARCHIVO
    licence = font_file('OFL.txt')
    assert hashlib.sha256(licence.read_bytes()).hexdigest() == LICENCE
    assert licence.read_text().startswith(
        'Copyright 2020 The Archivo Project Authors (https://github.com/Omnibus-Type/Archivo)\n'
        '\nThis Font Software is licensed under the SIL Open Font License, Version 1.1.\n')
    assert sorted(path.name for path in font_file('OFL.txt').parent.iterdir()) == [
        'Archivo.ttf', 'OFL.txt']


@pytest.mark.skipif(not AVAILABLE, reason=REASON)
def test_the_window_draws_its_texts_with_the_apps_font():
    with running() as window:
        picture = window.picture()
    assert words(picture, 8, 420, 2, 24) == WORDS
