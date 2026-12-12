#!/usr/bin/env python3
"""Grab a screenshot from the running firmware over the serial console.

    python3 tools/screenshot.py /dev/ttyACM1 out.png

The board must be built with CONFIG_MUSICBOX_SCREENSHOT=y. Note: opening the
port can reset the board through the USB-UART bridge, so the capture may show
the screen as it is right after boot.
"""
import base64
import struct
import sys
import time
import zlib

import serial


def write_png(path, w, h, rgb):
    def chunk(tag, data):
        c = tag + data
        return struct.pack('>I', len(data)) + c + struct.pack('>I', zlib.crc32(c) & 0xFFFFFFFF)
    raw = b''.join(b'\x00' + rgb[y * w * 3:(y + 1) * w * 3] for y in range(h))
    with open(path, 'wb') as f:
        f.write(b'\x89PNG\r\n\x1a\n')
        f.write(chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)))
        f.write(chunk(b'IDAT', zlib.compress(raw, 6)))
        f.write(chunk(b'IEND', b''))


def main():
    port, out = sys.argv[1], sys.argv[2]
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = port, 115200, 1
    s.dtr = False
    s.rts = False
    s.open()
    # Opening the port may reset the board through the USB-UART bridge's
    # DTR/RTS lines. Wait until it has booted (or the line is quiet) first.
    start = last = time.time()
    while time.time() - start < 8:
        chunk = s.read(4096)
        if chunk:
            last = time.time()
            if b'app: ready' in chunk:
                time.sleep(0.5)
                break
        elif time.time() - last > 1.0:
            break
    s.reset_input_buffer()
    s.write(b'S')

    w = h = None
    data = bytearray()
    deadline = time.time() + 120
    while time.time() < deadline:
        line = s.readline().decode('ascii', 'replace').strip()
        if line.startswith('SCREENSHOT BEGIN'):
            w, h = map(int, line.split()[2:4])
        elif line.startswith('@') and w:
            data += base64.b64decode(line[1:])
        elif line.startswith('SCREENSHOT END'):
            break
    else:
        sys.exit('timed out')

    pix = zlib.decompress(bytes(data))
    if len(pix) != w * h * 2:
        sys.exit(f'bad size: got {len(pix) // 2} pixels, expected {w * h}')
    rgb = bytearray()
    for (c,) in struct.iter_unpack('<H', pix):
        rgb += bytes((((c >> 11) & 0x1F) * 255 // 31,
                      ((c >> 5) & 0x3F) * 255 // 63,
                      (c & 0x1F) * 255 // 31))
    write_png(out, w, h, bytes(rgb))
    print(f'{out}: {w}x{h}, {len(data)} bytes compressed')


if __name__ == '__main__':
    main()
