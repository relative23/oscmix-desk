"""The package checks' reading of an X window dump.

The checks themselves run only in the distribution containers, where the
dump is the X server's. Here the two forms a dump was seen in are held as
small dumps with the headers that were measured: four bytes a pixel on an X
server alone, and three bytes a pixel in lines with room for four where
Xfce's compositor holds windows of more than one kind of colour.
"""

import struct

import package_screen
import pytest

#: Two rows of three pixels, as red, green and blue.
PIXELS = [[(0x57, 0xC9, 0x8F), (0xF2, 0xC1, 0x4E), (0x10, 0x20, 0x30)],
          [(0x00, 0x00, 0x00), (0xFF, 0xFF, 0xFF), (0x39, 0x2D, 0x33)]]
ROWS = [bytes.fromhex("57c98f f2c14e 102030"), bytes.fromhex("000000 ffffff 392d33")]
#: A dump's 25 header words by their place: size, version, format, depth, width, height,
#: offset, byte order, unit, bit order, pad, bits a pixel, bytes a line, visual class,
#: three masks, bits a colour, colour map entries, colours, the window's size and place.
NAME = b"xwdump\x00"


def dump(bits, pad, visual, step):
    line = 3 * 4
    header = struct.pack(">25I", 100 + len(NAME), 7, 2, 24, 3, 2, 0, 0, 32, 0, pad, bits, line,
                         visual, 0xFF0000, 0xFF00, 0xFF, 8, 256, 256, 3, 2, 0, 0, 0)
    body = b""
    for row in PIXELS:
        packed = b"".join(bytes((blue, green, red)) + b"\x00" * (step - 3)
                          for red, green, blue in row)
        body += packed + b"\xAA" * (line - len(packed))
    return header + NAME + b"\x00" * (256 * 12) + body


@pytest.mark.parametrize(("bits", "pad", "visual", "step"), [(32, 32, 4, 4), (24, 8, 5, 3)])
def test_a_dump_is_read_in_both_forms_it_comes_in(bits, pad, visual, step):
    assert package_screen.decode(dump(bits, pad, visual, step)) == (3, 2, ROWS)


def test_a_dump_of_another_depth_is_refused():
    with pytest.raises(AssertionError):
        package_screen.decode(dump(16, 16, 4, 2))


def test_a_picture_file_holds_the_rows():
    data = package_screen.png(3, 2, ROWS)
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    assert data[16:24] == struct.pack(">II", 3, 2)
