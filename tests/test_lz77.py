import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.lz77 import LIT, MATCH, decode, encode


def run() -> None:
    assert encode(b"") == []
    assert decode([]) == b""

    assert encode(b"abcdef") == [(LIT, 97), (LIT, 98), (LIT, 99),
                                  (LIT, 100), (LIT, 101), (LIT, 102)]

    tokens = encode(b"abcabcabcabc")
    assert tokens == [(LIT, 97), (LIT, 98), (LIT, 99), (MATCH, 9, 3)]
    assert decode(tokens) == b"abcabcabcabc"

    long_run = b"A" * 1000
    tokens = encode(long_run, max_match=10)
    assert decode(tokens) == long_run
    assert all(t[1] <= 10 for t in tokens if t[0] == MATCH)

    data = bytes((i * 37 + 11) % 256 for i in range(500))
    data += b"repeat-repeat-repeat"
    data += bytes((i * 53 + 3) % 256 for i in range(300))
    for window, chain in ((32, 1), (256, 4), (32768, 16)):
        packed = encode(data, window_size=window, max_chain=chain)
        assert decode(packed) == data

    overlap = b"xyz" * 40
    assert decode(encode(overlap, max_match=64)) == overlap


if __name__ == "__main__":
    run()
    print("lz77 ok")
