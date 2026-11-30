import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "codecs"))

from core.formats import read_ppm, write_ppm
from image_dct import _Y_BASE, _quant_table, decode, encode


def _mse(a: bytes, b: bytes) -> float:
    return sum((x - y) ** 2 for x, y in zip(a, b)) / len(a)


def run() -> None:
    assert sum(_quant_table(_Y_BASE, 90)) < sum(_quant_table(_Y_BASE, 10))

    w = h = 32
    solid = write_ppm(w, h, bytes((100, 150, 200)) * (w * h))
    packed = encode(solid, quality=90)
    assert packed[:4] == b"JDS1"
    _, _, rebuilt = read_ppm(decode(packed))
    assert _mse(bytes((100, 150, 200)) * (w * h), rebuilt) < 50

    w = h = 64
    pixels = bytearray()
    for y in range(h):
        for x in range(w):
            pixels.extend((x * 4, y * 4, ((x + y) * 3) % 256))
    photo = write_ppm(w, h, bytes(pixels))
    _, _, original = read_ppm(photo)

    _, _, low = read_ppm(decode(encode(photo, quality=10)))
    _, _, high = read_ppm(decode(encode(photo, quality=90)))
    mse_low = _mse(original, low)
    mse_high = _mse(original, high)
    assert mse_high < mse_low
    assert mse_high < 300

    try:
        decode(b"BAD")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid header accepted")


if __name__ == "__main__":
    run()
    print("image_dct ok")
