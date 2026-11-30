import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "codecs"))

from core.formats import read_ppm, write_ppm
from image_dct import encode as dct_encode
from video_ip import decode, encode


def _moving_square(x0: int, y0: int) -> bytes:
    w = h = 64
    pixels = bytearray()
    for y in range(h):
        for x in range(w):
            if x0 <= x < x0 + 16 and y0 <= y < y0 + 16:
                pixels.extend((230, 40, 40))
            else:
                pixels.extend((x * 3, y * 3, 120))
    return write_ppm(w, h, bytes(pixels))


def _psnr(a: bytes, b: bytes) -> float:
    mse = sum((x - y) ** 2 for x, y in zip(a, b)) / len(a)
    if mse == 0:
        return float("inf")
    return 10.0 * math.log10(255.0 * 255.0 / mse)


def run() -> None:
    frames = [_moving_square(4 + i * 2, 4 + i * 2) for i in range(8)]
    blob = encode(frames, quality=85, gop=8, block=16, search=8)
    assert blob[:4] == b"VD01"

    rebuilt = decode(blob)
    assert len(rebuilt) == len(frames)
    assert all(read_ppm(f)[:2] == (64, 64) for f in rebuilt)

    values = []
    for original, got in zip(frames, rebuilt):
        _, _, a = read_ppm(original)
        _, _, b = read_ppm(got)
        values.append(_psnr(a, b))
    assert min(values) > 25

    single_i = len(dct_encode(frames[0], 85))
    assert len(blob) < single_i * len(frames)

    still = [frames[0]] * 4
    blob_still = encode(still, quality=85, gop=8, block=16, search=8)
    got_still = decode(blob_still)
    assert len(got_still) == 4
    assert len(blob_still) < len(blob)

    empty = encode([])
    assert decode(empty) == []

    try:
        decode(b"BAD")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid header accepted")


if __name__ == "__main__":
    run()
    print("video_ip ok")
