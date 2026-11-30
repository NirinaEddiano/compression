import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "codecs"))

from text_brotli import MAGIC, decode, encode


def run() -> None:
    assert MAGIC == b"BR01"

    assert encode(b"")[:4] == MAGIC
    assert decode(encode(b"")) == b""

    for data in (b"abc", b"abcabcabcabc", b"A" * 2000, bytes(range(256))):
        assert decode(encode(data)) == data

    text = b"the quick brown fox jumps over the lazy dog " * 40
    packed = encode(text)
    assert decode(packed) == text
    assert packed[:4] == MAGIC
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
    print("text_brotli ok")
