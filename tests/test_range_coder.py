import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.range_coder import INIT, TOTAL, RangeDecoder, RangeEncoder, _update


def _bits(bits, contexts):
    encoder = RangeEncoder()
    for bit, context in zip(bits, contexts):
        encoder.encode_bit(context, bit)
    stream = encoder.finish()
    decoder = RangeDecoder(stream)
    return [decoder.decode_bit(context) for context in contexts]


def run() -> None:
    assert TOTAL == 2048
    assert INIT == 1024
    assert _update(1024, 0) > 1024
    assert _update(1024, 1) < 1024

    assert _bits([], []) == []
    assert _bits([0], [("c",)]) == [0]
    assert _bits([1], [("c",)]) == [1]

    rng = random.Random(4242)
    bits = [rng.randrange(2) for _ in range(2000)]
    contexts = [("ctx", index % 7) for index in range(len(bits))]
    assert _bits(bits, contexts) == bits

    biased = [1 if rng.random() < 0.9 else 0 for _ in range(1200)]
    contexts = [("bias", index % 5) for index in range(len(biased))]
    assert _bits(biased, contexts) == biased

    encoder = RangeEncoder()
    encoder.encode_tree(("tree",), 137, 8)
    decoder = RangeDecoder(encoder.finish())
    assert decoder.decode_tree(("tree",), 8) == 137

    encoder = RangeEncoder()
    encoder.encode_bits(("bits", 3), 137, 8)
    decoder = RangeDecoder(encoder.finish())
    assert decoder.decode_bits(("bits", 3), 8) == 137


if __name__ == "__main__":
    run()
    print("range_coder ok")
