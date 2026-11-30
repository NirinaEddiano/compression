"""Variante pedagogique de LZMA, ecrite a la main, sans dependance native.

Ce n'est PAS un fichier .xz ou .lzma officiel. C'est un conteneur maison LX01
qui reprend les principes LZMA : fenetre glissante LZ77, range coder binaire,
contexte d'etat (litteral ou match) et contextes en arbre pour les longueurs
et les distances.
"""

from core.bitstream import crc32, crc32_bytes
from core.lz77 import MATCH, encode as lz_encode
from core.range_coder import RangeDecoder, RangeEncoder

MAGIC = b"LX01"
_HEADER = 16


def encode(data: bytes) -> bytes:
    """Compresse des octets avec LZ + range coder a etats."""
    tokens = lz_encode(data)
    coder = RangeEncoder()
    state = 0
    position = 0

    for token in tokens:
        if token[0] == MATCH:
            _, length, distance = token
            coder.encode_bit(("lx_state", state), 1)
            coder.encode_tree(("lx_length", state), length - 3, 8)
            coder.encode_tree(("lx_distance", state), distance - 1, 16)
            state = 1
            position += length
        else:
            byte = token[1]
            previous = data[position - 1] if position else 0
            coder.encode_bit(("lx_state", state), 0)
            coder.encode_tree(("lx_literal", state, previous >> 4), byte, 8)
            state = 0
            position += 1

    out = bytearray(MAGIC)
    out.extend(len(data).to_bytes(4, "big"))
    out.extend(len(tokens).to_bytes(4, "big"))
    out.extend(crc32_bytes(data))
    out.extend(coder.finish())
    return bytes(out)


def decode(block: bytes) -> bytes:
    """Reconstruit les octets d'un bloc LX01."""
    if len(block) < _HEADER or block[:4] != MAGIC:
        raise ValueError("invalid lx1 block")

    pos = 4
    original_length = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    token_count = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    checksum = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    if token_count > original_length:
        raise ValueError("invalid lx1 token count")
    if original_length > len(block) * 65536 + 65536:
        raise ValueError("invalid lx1 length")

    coder = RangeDecoder(block[pos:])
    out = bytearray()
    state = 0
    for _ in range(token_count):
        # Le CRC verifie a la fin suffit : le range coder peut lire quelques
        # bits de padding apres le dernier symbole, sans erreur.
        kind = coder.decode_bit(("lx_state", state))
        if kind == 0:
            previous = out[-1] if out else 0
            out.append(coder.decode_tree(("lx_literal", state, previous >> 4), 8))
            state = 0
            continue

        length = coder.decode_tree(("lx_length", state), 8) + 3
        distance = coder.decode_tree(("lx_distance", state), 16) + 1
        if distance > len(out):
            raise ValueError("invalid match distance")
        source = len(out) - distance
        for _ in range(length):
            out.append(out[source])
            source += 1
        state = 1

    if len(out) != original_length:
        raise ValueError("length mismatch")
    if crc32(bytes(out)) != checksum:
        raise ValueError("bad lx1 checksum")
    return bytes(out)
