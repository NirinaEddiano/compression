import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "codecs"))

from audio_mdct import decode, encode
from core.formats import read_wav, write_wav


def _snr(a: list[int], b: list[int]) -> float:
    signal = sum(x * x for x in a)
    noise = sum((x - y) ** 2 for x, y in zip(a, b))
    if noise == 0:
        return float("inf")
    return 10.0 * math.log10(signal / noise)


def run() -> None:
    original = [int(12000 * math.sin(2 * math.pi * 220 * i / 8000))
                for i in range(4000)]
    wav = write_wav(1, 8000, original)

    high = encode(wav, quality=90, m=32)
    assert high[:4] == b"AM01"
    _, _, rebuilt = read_wav(decode(high))
    assert len(rebuilt) == len(original)
    snr_high = _snr(original, rebuilt)
    assert snr_high > 18

    low = encode(wav, quality=50, m=32)
    _, _, rebuilt_low = read_wav(decode(low))
    snr_low = _snr(original, rebuilt_low)
    assert snr_high > snr_low
    assert len(high) < len(wav)

    silence = write_wav(1, 8000, [0] * 1000)
    assert read_wav(decode(encode(silence, m=32)))[2] == [0] * 1000

    left = [int(9000 * math.sin(2 * math.pi * 180 * i / 8000)) for i in range(2000)]
    right = [int(9000 * math.sin(2 * math.pi * 440 * i / 8000)) for i in range(2000)]
    stereo = write_wav(2, 8000, [v for pair in zip(left, right) for v in pair])
    _, _, got = read_wav(decode(encode(stereo, quality=90, m=32)))
    assert len(got) == 4000
    assert _snr(left, got[0::2]) > 15
    assert _snr(right, got[1::2]) > 15

    try:
        decode(b"BAD")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid header accepted")


if __name__ == "__main__":
    run()
    print("audio_mdct ok")
