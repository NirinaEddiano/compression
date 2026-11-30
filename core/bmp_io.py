"""Lecteur BMP non compressé (8, 24 et 32 bits) écrit en Python pur."""

from .formats import write_ppm


def bmp_info(data: bytes) -> dict:
    if len(data) < 54 or data[:2] != b"BM":
        raise ValueError("bmp : en-tête absent")
    offset = int.from_bytes(data[10:14], "little")
    width = int.from_bytes(data[18:22], "little", signed=True)
    height = int.from_bytes(data[22:26], "little", signed=True)
    bits = int.from_bytes(data[28:30], "little")
    compression = int.from_bytes(data[30:34], "little")
    if width <= 0 or height == 0:
        raise ValueError("bmp : dimensions invalides")
    return {
        "width": width,
        "height": abs(height),
        "bits": bits,
        "compression": compression,
        "offset": offset,
        "top_down": height < 0,
    }


def decode(data: bytes) -> tuple[int, int, bytes]:
    """Décode un BMP et retourne (largeur, hauteur, RGB)."""
    info = bmp_info(data)
    if info["compression"] != 0:
        raise ValueError("bmp : seul le mode non compressé est pris en charge")
    width = info["width"]
    height = info["height"]
    bits = info["bits"]
    offset = info["offset"]
    if bits not in (8, 24, 32):
        raise ValueError("bmp : profondeur non prise en charge")

    palette = []
    if bits == 8:
        count = int.from_bytes(data[46:50], "little")
        if count == 0:
            count = 1 << bits
        for idx in range(count):
            pos = 14 + 40 + idx * 4
            if pos + 4 > len(data):
                raise ValueError("bmp : palette tronquée")
            blue, green, red = data[pos], data[pos + 1], data[pos + 2]
            palette.append((red, green, blue))

    bpp = bits // 8
    stride = ((width * bits + 31) // 32) * 4
    pixels = bytearray(width * height * 3)
    for row in range(height):
        source_row = row if info["top_down"] else height - 1 - row
        start = offset + source_row * stride
        if start + stride > len(data):
            raise ValueError("bmp : données image tronquées")
        for x in range(width):
            pos = start + x * bpp
            if bits == 8:
                red, green, blue = palette[data[pos]]
            elif bits == 24:
                blue, green, red = data[pos], data[pos + 1], data[pos + 2]
            else:
                blue, green, red = data[pos], data[pos + 1], data[pos + 2]
            dst = (row * width + x) * 3
            pixels[dst] = red
            pixels[dst + 1] = green
            pixels[dst + 2] = blue
    return width, height, bytes(pixels)


def write_bmp(width: int, height: int, pixels: bytes) -> bytes:
    """Écrit un BMP 24 bits, pour les tests et les exemples."""
    if len(pixels) != width * height * 3:
        raise ValueError("bmp : taille des pixels invalide")
    stride = ((width * 24 + 31) // 32) * 4
    rows = bytearray()
    for y in range(height - 1, -1, -1):
        row = bytearray()
        for x in range(width):
            pos = (y * width + x) * 3
            row.extend((pixels[pos + 2], pixels[pos + 1], pixels[pos]))
        row.extend(bytes(stride - len(row)))
        rows.extend(row)
    offset = 54
    total = offset + len(rows)
    header = bytearray(b"BM")
    header.extend(total.to_bytes(4, "little"))
    header.extend(bytes(4))
    header.extend(offset.to_bytes(4, "little"))
    header.extend((40).to_bytes(4, "little"))
    header.extend(width.to_bytes(4, "little", signed=True))
    header.extend(height.to_bytes(4, "little", signed=True))
    header.extend((1).to_bytes(2, "little"))
    header.extend((24).to_bytes(2, "little"))
    header.extend(bytes(24))
    return bytes(header) + bytes(rows)


def to_ppm(data: bytes) -> bytes:
    width, height, pixels = decode(data)
    return write_ppm(width, height, pixels)


if __name__ == "__main__":
    import sys
    width, height, pixels = decode(open(sys.argv[1], "rb").read())
    print("bmp ok", width, height, len(pixels))
