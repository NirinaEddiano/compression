import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.bitstream import BitReader, BitWriter, crc32, crc32_bytes


def run() -> None:
    w = BitWriter()
    w.write_bits(0b1011, 4)
    w.write_bit(0)
    w.write_bits(0b11, 2)
    w.write_bytes(b"AB")
    packed = w.getvalue()

    r = BitReader(packed)
    assert r.read_bits(4) == 0b1011
    assert r.read_bit() == 0
    assert r.read_bits(2) == 0b11
    r.align()
    assert r.read_bytes(2) == b"AB"
    assert r.remaining() == 0

    w2 = BitWriter()
    w2.write_bits(0b101, 3)
    assert w2.getvalue() == b"\xa0"
    w2.align()
    assert w2.getvalue() == b"\xa0"
    assert w2.bit_count() == 8

    assert crc32(b"") == 0
    assert crc32(b"123456789") == 0xCBF43926
    assert crc32_bytes(b"123456789") == bytes.fromhex("cbf43926")


if __name__ == "__main__":
    run()
    print("bitstream ok")
