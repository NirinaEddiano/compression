import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "codecs"))

from text_lz4 import decode, encode


def run() -> None:
    assert encode(b"") == b""
    assert decode(b"") == b""

    assert decode(encode(b"abc")) == b"abc"
    assert decode(encode(b"abcabcabcabc")) == b"abcabcabcabc"
    assert encode(b"abcabcabcabc")[0] == 0x30

    run_data = b"A" * 1000
    packed = encode(run_data)
    assert decode(packed) == run_data
    assert len(packed) < len(run_data) // 10

    literals = bytes((i * 7 + 3) % 256 for i in range(300))
    data = literals + literals
    assert decode(encode(data)) == data

    noise = bytes((i * 73 + 19) % 256 for i in range(1000))
    assert decode(encode(noise)) == noise

    prefix = bytes((i * 31 + 7) % 256 for i in range(66000))
    marker = b"DISTANT-MATCH-DISTANT-MATCH-"
    far = prefix + marker + prefix[-200:] + marker
    assert decode(encode(far)) == far

    for bad in (b"\x10", b"\x30abc\xff\xff", b"\xf0\xff"):
        try:
            decode(bad)
        except (ValueError, IndexError):
            pass
        else:
            raise AssertionError("invalid block accepted: " + repr(bad))


if __name__ == "__main__":
    run()
    print("text_lz4 ok")
