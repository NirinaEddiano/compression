import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "codecs"))

from audio_adpcm import decode, encode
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
    channels, rate, parsed = read_wav(wav)
    assert (channels, rate) == (1, 8000)
    assert parsed == original

    packed = encode(wav)
    assert packed[:4] == b"AD01"
    rebuilt_wav = decode(packed)
    _, _, rebuilt = read_wav(rebuilt_wav)
    assert len(rebuilt) == len(original)
    assert _snr(original, rebuilt) > 12
    assert len(packed) < len(wav)

    silence = write_wav(1, 8000, [0] * 1000)
    assert read_wav(decode(encode(silence)))[2] == [0] * 1000

    left = [int(9000 * math.sin(2 * math.pi * 180 * i / 8000)) for i in range(2000)]
    right = [int(9000 * math.sin(2 * math.pi * 440 * i / 8000)) for i in range(2000)]
    stereo = write_wav(2, 8000, [v for pair in zip(left, right) for v in pair])
    _, _, got = read_wav(decode(encode(stereo)))
    assert len(got) == 4000
    assert _snr(left, got[0::2]) > 10
    assert _snr(right, got[1::2]) > 10

    try:
        decode(b"BAD")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid header accepted")


if __name__ == "__main__":
    run()
    print("audio_adpcm ok")
