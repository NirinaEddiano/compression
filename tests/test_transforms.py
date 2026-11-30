import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.transforms import (dct1d, dct2d, haar2d, idct1d, idct2d,
                             ihaar2d, imdct, mdct, overlap_add)


def run() -> None:
    line = [float((i * 17 + 9) % 256) for i in range(8)]
    assert max(abs(a - b) for a, b in zip(line, idct1d(dct1d(line)))) < 1e-9

    block = [float((i * 13 + 7) % 256) for i in range(64)]
    back = idct2d(dct2d(block))
    assert max(abs(a - b) for a, b in zip(block, back)) < 1e-9

    flat = [128.0] * 64
    coeffs = dct2d(flat)
    assert abs(coeffs[0] - 1024.0) < 1e-9
    assert max(abs(coeffs[i]) for i in range(1, 64)) < 1e-9

    img = [float((i * 29 + 5) % 256) for i in range(64)]
    for levels in (0, 1, 2):
        wave = haar2d(img, 8, 8, levels)
        rebuilt = ihaar2d(wave, 8, 8, levels)
        assert max(abs(a - b) for a, b in zip(img, rebuilt)) < 1e-9

    const_wave = haar2d([7.0] * 64, 8, 8, 1)
    assert max(abs(const_wave[r * 8 + c] - 14.0)
               for r in range(4) for c in range(4)) < 1e-9
    assert max(abs(const_wave[i]) for i in range(64)
               if i // 8 >= 4 or i % 8 >= 4) < 1e-9

    m = 8
    x = [math.sin(0.11 * i) + 0.3 * math.cos(0.37 * i) for i in range(40)]

    pre = x[m - 1::-1] + x[0:m]
    first = imdct(mdct(pre))
    tail = first[m:]
    out = []
    for start in range(0, len(x) + m, m):
        b = x[start:start + 2 * m]
        b += [0.0] * (2 * m - len(b))
        piece, tail = overlap_add(tail, mdct(b))
        out.extend(piece)
    out = out[:len(x)]
    assert max(abs(a - b) for a, b in zip(x, out)) < 1e-9


if __name__ == "__main__":
    run()
    print("transforms ok")
