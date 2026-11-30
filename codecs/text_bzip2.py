from core.bitstream import BitReader, BitWriter
from core.huffman import HuffmanTable, build_huffman, canonical_codes, frequencies

MAGIC = b"BZS1"
ESC = 255
_HEADER = 14


def suffix_array(data: bytes) -> list[int]:
    n = len(data)
    sa = list(range(n))
    rank = list(data)
    k = 1
    while k < n:
        key = lambda i: (rank[i], rank[(i + k) % n])
        sa.sort(key=key)
        new = [0] * n
        for j in range(1, n):
            a = sa[j - 1]
            b = sa[j]
            new[b] = new[a] + (key(a) != key(b))
        rank = new
        if rank[sa[-1]] == n - 1:
            break
        k <<= 1
    return sa


def bwt(data: bytes) -> tuple[bytes, int]:
    n = len(data)
    if n == 0:
        return b"", 0
    sa = suffix_array(data)
    last = bytes(data[(i - 1) % n] for i in sa)
    return last, sa.index(0)


def inverse_bwt(last: bytes, primary: int) -> bytes:
    n = len(last)
    if n == 0:
        return b""
    if primary < 0 or primary >= n:
        raise ValueError("invalid primary index")

    counts = [0] * 256
    occ = [0] * n
    for i, c in enumerate(last):
        counts[c] += 1
        occ[i] = counts[c]

    first = [0] * 256
    total = 0
    for c in range(256):
        first[c] = total
        total += counts[c]

    lf = [first[last[i]] + occ[i] - 1 for i in range(n)]
    out = bytearray()
    row = primary
    for _ in range(n):
        out.append(last[row])
        row = lf[row]
    out.reverse()
    return bytes(out)


def mtf_encode(data: bytes) -> bytes:
    table = list(range(256))
    out = bytearray()
    for b in data:
        idx = table.index(b)
        out.append(idx)
        table.pop(idx)
        table.insert(0, b)
    return bytes(out)


def mtf_decode(data: bytes) -> bytes:
    table = list(range(256))
    out = bytearray()
    for idx in data:
        if idx >= 256:
            raise ValueError("invalid mtf index")
        b = table[idx]
        out.append(b)
        table.pop(idx)
        table.insert(0, b)
    return bytes(out)


def rle_encode(data: bytes) -> bytes:
    out = bytearray()
    i = 0
    n = len(data)
    while i < n:
        value = data[i]
        j = i + 1
        while j < n and data[j] == value and j - i < 255:
            j += 1
        run = j - i
        if run >= 4 or value == ESC:
            while run:
                chunk = min(run, 255)
                out.append(ESC)
                out.append(value)
                out.append(chunk)
                run -= chunk
        else:
            out.extend([value] * run)
        i = j
    return bytes(out)


def rle_decode(data: bytes) -> bytes:
    out = bytearray()
    i = 0
    n = len(data)
    while i < n:
        value = data[i]
        i += 1
        if value == ESC:
            if i + 2 > n:
                raise ValueError("truncated rle escape")
            symbol = data[i]
            count = data[i + 1]
            i += 2
            if count == 0:
                raise ValueError("invalid rle count")
            out.extend([symbol] * count)
        else:
            out.append(value)
    return bytes(out)


def encode(data: bytes) -> bytes:
    if not data:
        return MAGIC + (0).to_bytes(4, "big") * 3 + (0).to_bytes(2, "big")

    last, primary = bwt(data)
    packed = rle_encode(mtf_encode(last))
    table = build_huffman(frequencies(packed))
    lengths = table.lengths()

    out = bytearray(MAGIC)
    out.extend(len(data).to_bytes(4, "big"))
    out.extend(primary.to_bytes(4, "big"))
    out.extend(len(packed).to_bytes(4, "big"))
    out.extend(len(lengths).to_bytes(2, "big"))
    for sym in sorted(lengths):
        out.append(sym)
        out.append(lengths[sym])

    writer = BitWriter()
    for sym in packed:
        table.write(writer, sym)
    out.extend(writer.getvalue())
    return bytes(out)


def decode(block: bytes) -> bytes:
    if len(block) < _HEADER or block[:4] != MAGIC:
        raise ValueError("invalid bzs block")

    pos = 4
    orig_len = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    primary = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    packed_len = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    nsyms = int.from_bytes(block[pos:pos + 2], "big")
    pos += 2

    lengths: dict[int, int] = {}
    for _ in range(nsyms):
        if pos + 2 > len(block):
            raise ValueError("truncated huffman header")
        sym = block[pos]
        length = block[pos + 1]
        pos += 2
        lengths[sym] = length

    table = HuffmanTable(canonical_codes(lengths))
    reader = BitReader(block[pos:])
    packed = bytes(table.read(reader) for _ in range(packed_len))
    last = mtf_decode(rle_decode(packed))
    if len(last) != orig_len:
        raise ValueError("length mismatch")

    data = inverse_bwt(last, primary)
    return data
