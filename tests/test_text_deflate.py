import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "codecs"))

from text_deflate import decode, distance_code, encode, length_code


def run() -> None:
    assert length_code(3) == (257, 0, 0)
    assert length_code(258) == (285, 0, 0)
    assert length_code(11) == (265, 1, 0)
    assert distance_code(1) == (0, 0, 0)
    assert distance_code(32768) == (29, 13, 8191)

    assert encode(b"")[:4] == b"DF01"
    assert decode(encode(b"")) == b""

    for data in (b"abc", b"abcabcabcabc", b"A" * 2000, bytes(range(256))):
        assert decode(encode(data)) == data

    text = b"the quick brown fox jumps over the lazy dog " * 40
    packed = encode(text)
    assert decode(packed) == text
    assert packed[:4] == b"DF01"
    assert len(packed) < len(text)

    data = bytes((i * 73 + 19) % 256 for i in range(3000))
    assert decode(encode(data)) == data

    try:
        decode(b"BAD")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid header accepted")


if __name__ == "__main__":
    run()
    print("text_deflate ok")
