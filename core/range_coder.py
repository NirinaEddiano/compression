"""Codeur de plages binaires ecrit a la main, sans dependance externe.

Le principe est le meme que celui utilise par LZMA et par la partie entropie
de Brotli : on divise un intervalle en deux selon une probabilite, puis on
met cette probabilite a jour apres chaque bit (un "contexte").

L'implementation suit les invariants classiques du codage arithmetique :
low et high restent sur 32 bits, les bits identiques en tete sont emis des
que possible, et les sous-ecoulements sont comptes. Rien n'est importe.
"""

TOTAL = 2048
INIT = TOTAL // 2
MOVE_BITS = 5

_STATE_BITS = 32
_FULL = 1 << _STATE_BITS
_MASK = _FULL - 1
_HALF = 1 << (_STATE_BITS - 1)
_QUARTER = _HALF >> 1


def _update(probability: int, bit: int) -> int:
    if bit == 0:
        return probability + ((TOTAL - probability) >> MOVE_BITS)
    return probability - (probability >> MOVE_BITS)


class RangeEncoder:
    def __init__(self) -> None:
        self.low = 0
        self.high = _MASK
        self.underflow = 0
        self.probabilities: dict[tuple, int] = {}
        self._byte = 0
        self._filled = 0
        self.out = bytearray()

    def _write_bit(self, bit: int) -> None:
        self._byte = (self._byte << 1) | (bit & 1)
        self._filled += 1
        if self._filled == 8:
            self.out.append(self._byte)
            self._byte = 0
            self._filled = 0

    def _shift(self) -> None:
        bit = (self.low >> (_STATE_BITS - 1)) & 1
        self._write_bit(bit)
        for _ in range(self.underflow):
            self._write_bit(bit ^ 1)
        self.underflow = 0
        self.low = (self.low << 1) & _MASK
        self.high = ((self.high << 1) & _MASK) | 1

    def _underflow(self) -> None:
        self.underflow += 1
        self.low = (self.low << 1) ^ _HALF
        self.high = ((self.high ^ _HALF) << 1) | _HALF | 1

    def encode_bit(self, context: tuple, bit: int) -> None:
        probability = self.probabilities.get(context, INIT)
        span = self.high - self.low + 1
        if bit == 0:
            sym_low, sym_high = 0, TOTAL - probability
        else:
            sym_low, sym_high = TOTAL - probability, TOTAL
        old_low = self.low
        self.low = old_low + sym_low * span // TOTAL
        self.high = old_low + sym_high * span // TOTAL - 1
        self.probabilities[context] = _update(probability, bit)

        while ((self.low ^ self.high) & _HALF) == 0:
            self._shift()
        while self.low & ~self.high & _QUARTER:
            self._underflow()

    def encode_bits(self, context_prefix, value: int, count: int) -> None:
        prefix = tuple(context_prefix)
        for shift in range(count - 1, -1, -1):
            self.encode_bit(prefix + (shift,), (value >> shift) & 1)

    def encode_tree(self, context_prefix, value: int, count: int) -> None:
        """Codage en arbre binaire, comme les contextes de LZMA."""
        prefix = 1
        base = tuple(context_prefix)
        for shift in range(count - 1, -1, -1):
            bit = (value >> shift) & 1
            self.encode_bit(base + (prefix,), bit)
            prefix = (prefix << 1) | bit

    def finish(self) -> bytes:
        # Les bits d'underflow sont deja emis par _shift() des que le code
        # sort de la zone centrale. Le bit final marque la fin du flux.
        self._write_bit(1)
        if self._filled:
            self._byte <<= 8 - self._filled
            self.out.append(self._byte)
            self._byte = 0
            self._filled = 0
        return bytes(self.out)


class RangeDecoder:
    def __init__(self, data: bytes) -> None:
        self.data = bytes(data)
        self.pos = 0
        self.low = 0
        self.high = _MASK
        self.code = 0
        self.probabilities: dict[tuple, int] = {}
        self.exhausted = False
        for _ in range(_STATE_BITS):
            self.code = (self.code << 1) | self._read_bit()

    def _read_bit(self) -> int:
        byte_index = self.pos >> 3
        if byte_index >= len(self.data):
            # On ne continue pas sur un flux infini de zeros : un bloc
            # tronque doit echouer au lieu de produire une sortie fausse.
            self.exhausted = True
            return 0
        bit = (self.data[byte_index] >> (7 - (self.pos & 7))) & 1
        self.pos += 1
        return bit

    def _shift(self) -> None:
        self.code = ((self.code << 1) & _MASK) | self._read_bit()

    def _underflow(self) -> None:
        self.code = ((self.code & _HALF) |
                     ((self.code << 1) & (_MASK >> 1)) |
                     self._read_bit())

    def decode_bit(self, context: tuple) -> int:
        probability = self.probabilities.get(context, INIT)
        span = self.high - self.low + 1
        offset = self.code - self.low
        value = ((offset + 1) * TOTAL - 1) // span
        bit = 1 if value >= TOTAL - probability else 0
        self.probabilities[context] = _update(probability, bit)

        if bit == 0:
            sym_high = TOTAL - probability
        else:
            sym_high = TOTAL
        self.high = self.low + sym_high * span // TOTAL - 1
        if bit == 1:
            self.low += (TOTAL - probability) * span // TOTAL

        while ((self.low ^ self.high) & _HALF) == 0:
            self._shift()
            self.low = (self.low << 1) & _MASK
            self.high = ((self.high << 1) & _MASK) | 1
        while self.low & ~self.high & _QUARTER:
            self._underflow()
            self.low = (self.low << 1) ^ _HALF
            self.high = ((self.high ^ _HALF) << 1) | _HALF | 1
        return bit

    def decode_bits(self, context_prefix, count: int) -> int:
        prefix = tuple(context_prefix)
        value = 0
        for shift in range(count - 1, -1, -1):
            value = (value << 1) | self.decode_bit(prefix + (shift,))
        return value

    def decode_tree(self, context_prefix, count: int) -> int:
        prefix = 1
        value = 0
        base = tuple(context_prefix)
        for _ in range(count):
            bit = self.decode_bit(base + (prefix,))
            value = (value << 1) | bit
            prefix = (prefix << 1) | bit
        return value
