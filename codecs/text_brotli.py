"""Variante pedagogique de Brotli, ecrite a la main, sans dependance native.

Ce n'est PAS un fichier .br conforme a la RFC 7932. C'est un conteneur maison
BR01 qui reprend les principes essentiels : LZ77, codage par plages
(range coder) et contextes dependant de l'octet precedent.
"""

from core.bitstream import crc32, crc32_bytes
from core.lz77 import MATCH, encode as lz_encode
from core.range_coder import RangeDecoder, RangeEncoder

MAGIC = b"BR01"
_HEADER = 16


def encode(data: bytes) -> bytes:
    """Compresse des octets avec LZ77 + range coder contextuel."""
    tokens = lz_encode(data)
    coder = RangeEncoder()
    previous = 0
    position = 0

    for token in tokens:
        if token[0] == MATCH:
            _, length, distance = token
            coder.encode_bit(("br_kind",), 1)
            coder.encode_bits(("br_len",), length - 3, 8)
            coder.encode_bits(("br_dist",), distance - 1, 16)
            position += length
            previous = data[position - 1]
        else:
            byte = token[1]
            coder.encode_bit(("br_kind",), 0)
            coder.encode_bits(("br_lit", previous >> 4), byte, 8)
            previous = byte
            position += 1

    out = bytearray(MAGIC)
    out.extend(len(data).to_bytes(4, "big"))
    out.extend(len(tokens).to_bytes(4, "big"))
    out.extend(crc32_bytes(data))
    out.extend(coder.finish())
    return bytes(out)


def decode(block: bytes) -> bytes:
    """Reconstruit les octets d'un bloc BR01."""
    if len(block) < _HEADER or block[:4] != MAGIC:
        raise ValueError("invalid br1 block")

    pos = 4
    original_length = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    token_count = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    checksum = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    if token_count > original_length:
        raise ValueError("invalid br1 token count")
    if original_length > len(block) * 65536 + 65536:
        raise ValueError("invalid br1 length")

    coder = RangeDecoder(block[pos:])
    out = bytearray()
    for _ in range(token_count):
        # Le CRC verifie a la fin suffit : le range coder peut lire quelques
        # bits de padding apres le dernier symbole, sans erreur.
        if coder.decode_bit(("br_kind",)) == 0:
            previous = out[-1] if out else 0
            out.append(coder.decode_bits(("br_lit", previous >> 4), 8))
            continue

        length = coder.decode_bits(("br_len",), 8) + 3
        distance = coder.decode_bits(("br_dist",), 16) + 1
        if distance > len(out):
            raise ValueError("invalid match distance")
        source = len(out) - distance
        for _ in range(length):
            out.append(out[source])
            source += 1

    if len(out) != original_length:
        raise ValueError("length mismatch")
    if crc32(bytes(out)) != checksum:
        raise ValueError("bad br1 checksum")
    return bytes(out)
