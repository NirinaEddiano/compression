from core.bitstream import BitReader, BitWriter
from core.huffman import HuffmanTable, build_huffman, canonical_codes
from core.lz77 import MATCH, encode as lz_encode

MAGIC = b"DF01"
_HEADER = 14

_LENGTH_BASE = (
    3, 4, 5, 6, 7, 8, 9, 10,
    11, 13, 15, 17,
    19, 23, 27, 31,
    35, 43, 51, 59,
    67, 83, 99, 115,
    131, 163, 195, 227,
    258,
)
_LENGTH_EXTRA = ((0,) * 8 + (1,) * 4 + (2,) * 4 + (3,) * 4 +
                 (4,) * 4 + (5,) * 4 + (0,))

_DIST_BASE = (
    1, 2, 3, 4, 5, 7, 9, 13, 17, 25,
    33, 49, 65, 97, 129, 193, 257, 385, 513, 769,
    1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577,
)
_DIST_EXTRA = (0, 0, 0, 0, 1, 1, 2, 2, 3, 3,
               4, 4, 5, 5, 6, 6, 7, 7, 8, 8,
               9, 9, 10, 10, 11, 11, 12, 12, 13, 13)


def length_code(length: int) -> tuple[int, int, int]:
    if length == 258:
        return 285, 0, 0
    for idx, base in enumerate(_LENGTH_BASE):
        extra = _LENGTH_EXTRA[idx]
        if base <= length < base + (1 << extra):
            return 257 + idx, extra, length - base
    raise ValueError("length out of range")


def distance_code(distance: int) -> tuple[int, int, int]:
    for idx, base in enumerate(_DIST_BASE):
        extra = _DIST_EXTRA[idx]
        if base <= distance < base + (1 << extra):
            return idx, extra, distance - base
    raise ValueError("distance out of range")


def _write_lengths(out: bytearray, lengths: dict[int, int]) -> None:
    out.extend(len(lengths).to_bytes(2, "big"))
    for sym in sorted(lengths):
        out.extend(sym.to_bytes(2, "big"))
        out.append(lengths[sym])


def _read_lengths(block: bytes, pos: int) -> tuple[dict[int, int], int]:
    if pos + 2 > len(block):
        raise ValueError("truncated huffman header")
    count = int.from_bytes(block[pos:pos + 2], "big")
    pos += 2
    lengths: dict[int, int] = {}
    for _ in range(count):
        if pos + 3 > len(block):
            raise ValueError("truncated huffman header")
        sym = int.from_bytes(block[pos:pos + 2], "big")
        lengths[sym] = block[pos + 2]
        pos += 3
    return lengths, pos


def encode(data: bytes) -> bytes:
    tokens = lz_encode(data)
    lit_freq: dict[int, int] = {}
    dist_freq: dict[int, int] = {}

    for tok in tokens:
        if tok[0] == MATCH:
            code, _, _ = length_code(tok[1])
            dcode, _, _ = distance_code(tok[2])
            lit_freq[code] = lit_freq.get(code, 0) + 1
            dist_freq[dcode] = dist_freq.get(dcode, 0) + 1
        else:
            lit_freq[tok[1]] = lit_freq.get(tok[1], 0) + 1

    lit_table = build_huffman(lit_freq)
    dist_table = build_huffman(dist_freq)

    out = bytearray(MAGIC)
    out.extend(len(data).to_bytes(4, "big"))
    out.extend(len(tokens).to_bytes(4, "big"))
    _write_lengths(out, lit_table.lengths())
    _write_lengths(out, dist_table.lengths())

    writer = BitWriter()
    for tok in tokens:
        if tok[0] == MATCH:
            code, extra, value = length_code(tok[1])
            lit_table.write(writer, code)
            if extra:
                writer.write_bits(value, extra)
            dcode, dextra, dvalue = distance_code(tok[2])
            dist_table.write(writer, dcode)
            if dextra:
                writer.write_bits(dvalue, dextra)
        else:
            lit_table.write(writer, tok[1])
    out.extend(writer.getvalue())
    return bytes(out)


def decode(block: bytes) -> bytes:
    if len(block) < _HEADER or block[:4] != MAGIC:
        raise ValueError("invalid df1 block")

    pos = 4
    orig_len = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    ntokens = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4

    lit_lengths, pos = _read_lengths(block, pos)
    dist_lengths, pos = _read_lengths(block, pos)
    lit_table = HuffmanTable(canonical_codes(lit_lengths))
    dist_table = HuffmanTable(canonical_codes(dist_lengths))

    reader = BitReader(block[pos:])
    out = bytearray()

    for _ in range(ntokens):
        sym = lit_table.read(reader)
        if sym < 256:
            out.append(sym)
            continue
        if sym == 256 or sym > 285:
            raise ValueError("invalid length symbol")
        idx = sym - 257
        extra = _LENGTH_EXTRA[idx]
        value = reader.read_bits(extra) if extra else 0
        length = _LENGTH_BASE[idx] + value

        dcode = dist_table.read(reader)
        if dcode >= 30:
            raise ValueError("invalid distance symbol")
        dextra = _DIST_EXTRA[dcode]
        dvalue = reader.read_bits(dextra) if dextra else 0
        distance = _DIST_BASE[dcode] + dvalue
        if distance == 0 or distance > len(out):
            raise ValueError("invalid distance")

        src = len(out) - distance
        for _ in range(length):
            out.append(out[src])
            src += 1

    if len(out) != orig_len:
        raise ValueError("length mismatch")
    return bytes(out)
