import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "codecs"))

from core.bitstream import crc32_bytes
from core.formats import read_image, read_ppm
from core.png import SIGNATURE, _adler32, inflate, read_png
from image_dct import decode as dct_decode
from image_dct import encode as dct_encode
from image_png8 import decode as png8_decode
from image_png8 import encode as png8_encode


def _chunk(kind, payload):
    return (len(payload).to_bytes(4, "big") + kind + payload +
            crc32_bytes(kind + payload))


def _stored(data):
    out = bytearray((0x01,))
    size = len(data)
    out.extend(size.to_bytes(2, "little"))
    out.extend((size ^ 0xFFFF).to_bytes(2, "little"))
    out.extend(data)
    return bytes(out)


def _png(width, height, raw, color_type, extra=b"", depth=8,
         interlace=0, transparency=None):
    header = (width.to_bytes(4, "big") + height.to_bytes(4, "big") +
              bytes((depth, color_type, 0, 0, interlace)))
    out = bytearray(SIGNATURE)
    out.extend(_chunk(b"IHDR", header))
    if color_type == 3:
        out.extend(_chunk(b"PLTE", extra))
    if transparency is not None:
        out.extend(_chunk(b"tRNS", transparency))
    payload = _stored(raw)
    stream = bytes((0x78, 0x01)) + payload + _adler32(raw).to_bytes(4, "big")
    out.extend(_chunk(b"IDAT", stream))
    out.extend(_chunk(b"IEND", b""))
    return bytes(out)


class _Bits:
    def __init__(self):
        self.bits = []

    def field(self, value, count):
        for shift in range(count):
            self.bits.append((value >> shift) & 1)

    def code(self, value, count):
        for shift in range(count - 1, -1, -1):
            self.bits.append((value >> shift) & 1)

    def bytes(self):
        out = bytearray()
        for i in range(0, len(self.bits), 8):
            value = 0
            for shift, bit in enumerate(self.bits[i:i + 8]):
                value |= bit << shift
            out.append(value)
        return bytes(out)


def run() -> None:
    assert inflate(_stored(b"hello from scratch")) == b"hello from scratch"

    bits = _Bits()
    bits.field(1, 1)
    bits.field(1, 2)
    bits.code(0x30 + 65, 8)
    bits.code(0, 7)
    assert inflate(bits.bytes()) == b"A"

    width, height = 4, 3
    pixels = bytes(range(36))
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        rows.extend(pixels[y * width * 3:(y + 1) * width * 3])
    png_rgb = _png(width, height, bytes(rows), 2)
    assert read_png(png_rgb) == (width, height, pixels)
    assert read_image(png_rgb) == (width, height, pixels)

    filtered = bytearray()
    previous = bytes(width * 3)
    for y in range(height):
        row = pixels[y * width * 3:(y + 1) * width * 3]
        filtered.append(2)
        for i, value in enumerate(row):
            filtered.append((value - previous[i]) & 0xFF)
        previous = row
    assert read_png(_png(width, height, bytes(filtered), 2))[2] == pixels

    palette = bytes((255, 0, 0, 0, 255, 0, 0, 0, 255))
    indices = bytes((0, 1, 2, 2, 1, 0))
    png_palette = _png(3, 2, bytes((0, 0, 1, 2, 0, 2, 1, 0)), 3, palette)
    assert read_png(png_palette)[2] == bytes((
        255, 0, 0, 0, 255, 0, 0, 0, 255,
        0, 0, 255, 0, 255, 0, 255, 0, 0,
    ))

    rgba = bytes((255, 0, 0, 0, 0, 0, 255, 255))
    png_alpha = _png(2, 1, b"\x00" + rgba, 6)
    assert read_png(png_alpha)[2] == bytes((
        255, 255, 255, 0, 0, 255,
    ))

    gray_bits = bytes((0b10010000,))
    png_gray = _png(8, 1, b"\x00" + gray_bits, 0, depth=1)
    assert read_png(png_gray)[2] == bytes((
        255, 255, 255, 0, 0, 0, 0, 0, 0,
        255, 255, 255, 0, 0, 0, 0, 0, 0,
        0, 0, 0, 0, 0, 0,
    ))

    iw, ih = 4, 4
    source = bytes(value for y in range(ih) for x in range(iw)
                   for value in (x * 40 + y * 3, y * 50, (x + y) * 20))
    adam7 = bytearray()
    for x_start, y_start, x_step, y_step in (
            (0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
            (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)):
        rows = []
        for y in range(y_start, ih, y_step):
            row = bytearray()
            for x in range(x_start, iw, x_step):
                row.extend(source[(y * iw + x) * 3:(y * iw + x) * 3 + 3])
            if row:
                rows.append(b"\x00" + bytes(row))
        if rows:
            adam7.extend(b"".join(rows))
    png_interlaced = _png(iw, ih, bytes(adam7), 2, interlace=1)
    assert read_png(png_interlaced) == (iw, ih, source)

    packed = png8_encode(png_rgb, max_colors=256)
    rebuilt = png8_decode(packed)
    assert read_ppm(rebuilt) == (width, height, pixels)

    jds = dct_encode(png_rgb, quality=90)
    rebuilt = dct_decode(jds)
    r_width, r_height, _ = read_ppm(rebuilt)
    assert (r_width, r_height) == (width, height)


if __name__ == "__main__":
    run()
    print("png input ok")
