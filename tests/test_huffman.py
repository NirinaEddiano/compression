import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.bitstream import BitReader, BitWriter
from core.huffman import build_huffman, canonical_codes, frequencies


def run() -> None:
    data = b"abbcccddddeeeee"
    table = build_huffman(frequencies(data))

    w = BitWriter()
    for b in data:
        table.write(w, b)
    packed = w.getvalue()

    r = BitReader(packed)
    out = bytes(table.read(r) for _ in data)
    assert out == data

    one = build_huffman({65: 10})
    assert one.lengths() == {65: 1}
    w2 = BitWriter()
    one.write(w2, 65)
    one.write(w2, 65)
    r2 = BitReader(w2.getvalue())
    assert [one.read(r2), one.read(r2)] == [65, 65]

    lengths = {97: 1, 98: 2, 99: 2}
    codes = canonical_codes(lengths)
    assert codes == {97: (0, 1), 98: (2, 2), 99: (3, 2)}


if __name__ == "__main__":
    run()
    print("huffman ok")
