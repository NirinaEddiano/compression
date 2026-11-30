import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "codecs"))

from core.formats import read_ppm, write_ppm
from core.png import read_png
from image_png8 import _filter_rows, _unfilter_rows, decode, encode


def run() -> None:
    raw = bytes((i * 7 + 3) % 256 for i in range(64))
    assert _unfilter_rows(_filter_rows(raw, 8, 8), 8, 8) == raw

    w = 32
    h = 24
    palette = ((20, 40, 60), (200, 30, 40), (30, 190, 70), (220, 220, 30))
    pixels = bytearray()
    for y in range(h):
        for x in range(w):
            pixels.extend(palette[(x // 4 + y // 4) % 4])
    ppm = write_ppm(w, h, bytes(pixels))
    assert read_ppm(ppm) == (w, h, bytes(pixels))

    png = encode(ppm, max_colors=16)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    # Le resultat doit etre un vrai PNG : un lecteur standard doit pouvoir
    # lire l'en-tete zlib du chunk IDAT et retrouver les pixels RGB.
    assert read_png(png) == (w, h, bytes(pixels))
    assert decode(png) == ppm

    w = 64
    h = 64
    pixels = bytearray()
    for y in range(h):
        for x in range(w):
            pixels.extend((x * 4, y * 4, (x + y) * 2))
    photo = write_ppm(w, h, bytes(pixels))
    rebuilt = decode(encode(photo, max_colors=64))
    rw, rh, rp = read_ppm(rebuilt)
    assert (rw, rh) == (w, h)
    _, _, op = read_ppm(photo)
    mse = sum((a - b) ** 2 for a, b in zip(op, rp)) / len(op)
    assert mse < 1000

    bad = bytearray(png)
    bad[-1] ^= 1
    try:
        decode(bytes(bad))
    except ValueError:
        pass
    else:
        raise AssertionError("bad crc accepted")


if __name__ == "__main__":
    run()
    print("image_png8 ok")
