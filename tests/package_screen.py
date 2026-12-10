"""The X server's screen and its windows, for the checks of the installed desktop app."""

import struct
import subprocess
import zlib


def read(*command):
    return subprocess.run(command, capture_output=True, text=True, check=True,
                          timeout=60).stdout


def window_line(name):
    """The line of the X server's window list with a window of the class
    ``name``: ``0x... "title": ("instance" "class")  1440x900+0+0  +0+0``."""
    for line in read('xwininfo', '-root', '-tree').splitlines():
        if ' "%s")' % name in line:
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
