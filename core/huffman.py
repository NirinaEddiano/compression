from .bitstream import BitReader, BitWriter


def frequencies(data: bytes) -> dict[int, int]:
    counts: dict[int, int] = {}
    for b in data:
        counts[b] = counts.get(b, 0) + 1
    return counts


def build_lengths(freq: dict[int, int]) -> dict[int, int]:
    items = []
    counter = 0
    for sym, weight in sorted(freq.items()):
        if weight > 0:
            items.append([weight, counter, sym, None, None])
            counter += 1

    if not items:
        return {}
    if len(items) == 1:
        return {items[0][2]: 1}

    while len(items) > 1:
        items.sort(key=lambda x: (x[0], x[1]))
        a = items.pop(0)
        b = items.pop(0)
        items.append([a[0] + b[0], counter, None, a, b])
        counter += 1

    lengths: dict[int, int] = {}

    def walk(node, depth: int) -> None:
        if node[2] is not None:
            lengths[node[2]] = depth or 1
            return
        walk(node[3], depth + 1)
        walk(node[4], depth + 1)

    walk(items[0], 0)
    return lengths


def canonical_codes(lengths: dict[int, int]) -> dict[int, tuple[int, int]]:
    if not lengths:
        return {}
    max_len = max(lengths.values())
    bl_count = [0] * (max_len + 1)
    for length in lengths.values():
        bl_count[length] += 1

    code = 0
    next_code = [0] * (max_len + 1)
    for bits in range(1, max_len + 1):
        code = (code + bl_count[bits - 1]) << 1
        next_code[bits] = code

    codes: dict[int, tuple[int, int]] = {}
    for sym in sorted(lengths):
        length = lengths[sym]
        codes[sym] = (next_code[length], length)
        next_code[length] += 1
    return codes


class HuffmanTable:
    def __init__(self, codes: dict[int, tuple[int, int]]) -> None:
        self.codes = codes
        self.table = {(length, code): sym for sym, (code, length) in codes.items()}
        self.max_len = max((length for _, length in codes.values()), default=0)

    def write(self, writer: BitWriter, sym: int) -> None:
        code, length = self.codes[sym]
        writer.write_bits(code, length)

    def read(self, reader: BitReader) -> int:
        code = 0
        for length in range(1, self.max_len + 1):
            code = (code << 1) | reader.read_bit()
            sym = self.table.get((length, code))
            if sym is not None:
                return sym
        raise ValueError("invalid huffman code")

    def lengths(self) -> dict[int, int]:
        return {sym: length for sym, (_, length) in self.codes.items()}


def build_huffman(freq: dict[int, int]) -> HuffmanTable:
    return HuffmanTable(canonical_codes(build_lengths(freq)))
