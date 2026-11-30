def _make_crc_table() -> tuple[int, ...]:
    table = []
    for i in range(256):
        c = i
        for _ in range(8):
            c = (c >> 1) ^ (0xEDB88320 if c & 1 else 0)
        table.append(c)
    return tuple(table)


_CRC_TABLE = _make_crc_table()


class BitWriter:
    def __init__(self) -> None:
        self.out = bytearray()
        self.acc = 0
        self.nbits = 0

    def write_bit(self, bit: int) -> None:
        self.acc = (self.acc << 1) | (bit & 1)
        self.nbits += 1
        if self.nbits == 8:
            self.out.append(self.acc)
            self.acc = 0
            self.nbits = 0

    def write_bits(self, value: int, n: int) -> None:
        for i in range(n - 1, -1, -1):
            self.write_bit((value >> i) & 1)

    def write_bytes(self, data: bytes) -> None:
        self.align()
        self.out.extend(data)

    def align(self) -> None:
        if self.nbits:
            self.out.append(self.acc << (8 - self.nbits))
            self.acc = 0
            self.nbits = 0

    def getvalue(self) -> bytes:
        out = bytearray(self.out)
        if self.nbits:
            out.append(self.acc << (8 - self.nbits))
        return bytes(out)

    def bit_count(self) -> int:
        return len(self.out) * 8 + self.nbits


class BitReader:
    def __init__(self, data: bytes) -> None:
        self.data = bytes(data)
        self.pos = 0

    def read_bit(self) -> int:
        if self.pos >= len(self.data) * 8:
            raise EOFError("bitstream exhausted")
        byte = self.data[self.pos >> 3]
        bit = (byte >> (7 - (self.pos & 7))) & 1
        self.pos += 1
        return bit

    def read_bits(self, n: int) -> int:
        value = 0
        for _ in range(n):
            value = (value << 1) | self.read_bit()
        return value

    def read_bytes(self, n: int) -> bytes:
        self.align()
        start = self.pos >> 3
        end = start + n
        if end > len(self.data):
            raise EOFError("bitstream exhausted")
        self.pos = end << 3
        return self.data[start:end]

    def align(self) -> None:
        self.pos = ((self.pos + 7) >> 3) << 3

    def remaining(self) -> int:
        return len(self.data) * 8 - self.pos


def crc32(data: bytes) -> int:
    c = 0xFFFFFFFF
    for b in data:
        c = (c >> 8) ^ _CRC_TABLE[(c ^ b) & 0xFF]
    return c ^ 0xFFFFFFFF


def crc32_bytes(data: bytes) -> bytes:
    return crc32(data).to_bytes(4, "big")
