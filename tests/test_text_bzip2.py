import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "codecs"))

from text_bzip2 import (bwt, decode, encode, inverse_bwt, mtf_decode,
                        mtf_encode, rle_decode, rle_encode)


def run() -> None:
    samples = (b"", b"a", b"banana", b"aaaa", b"abcabcabc", bytes(range(256)))
    for data in samples:
        if data:
            last, primary = bwt(data)
            assert inverse_bwt(last, primary) == data
        assert decode(encode(data)) == data

    mtf = mtf_encode(b"baaab")
    assert mtf == bytes((98, 98, 0, 0, 1))
    assert mtf_decode(mtf) == b"baaab"

    run_rle = rle_encode(b"A" * 600)
    assert run_rle[:3] == bytes((255, 65, 255))
    assert rle_decode(run_rle) == b"A" * 600

    text = b"to be or not to be that is the question " * 20
    packed = encode(text)
    assert decode(packed) == text
    assert len(packed) < len(text)
    assert packed[:4] == b"BZS1"

    data = bytes((i * 37 + 11) % 256 for i in range(2000))
    assert decode(encode(data)) == data

    try:
        decode(b"BAD")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid header accepted")


if __name__ == "__main__":
    run()
    print("text_bzip2 ok")
