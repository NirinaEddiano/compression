"""Lecteur GIF87a/GIF89a en Python pur, y compris LZW et animation.

Aucun Pillow, aucun module natif : les indices de couleur sont décodés par
notre table LZW, puis composés sur un canevas RGB. Les frames animées sont
restituées, avec transparence et dispositions 0/1/2/3.
"""


def _subblocks(data: bytes, pos: int) -> tuple[bytes, int]:
    out = bytearray()
    while pos < len(data):
        size = data[pos]
        pos += 1
        if size == 0:
            break
        out.extend(data[pos:pos + size])
        pos += size
    return bytes(out), pos


def _color_table(data: bytes, pos: int, size_code: int) -> tuple[list[tuple[int, int, int]], int]:
    count = 1 << (size_code + 1)
    end = pos + count * 3
    if end > len(data):
        raise ValueError("gif : table de couleurs tronquee")
    table = []
    for index in range(count):
        start = pos + index * 3
        table.append((data[start], data[start + 1], data[start + 2]))
    return table, end


def _lzw(data: bytes, min_code_size: int, expected: int) -> bytes:
    """Décode le flux LZW GIF en indices de couleur."""
    if min_code_size < 2 or min_code_size > 8:
        raise ValueError("gif : taille de code LZW invalide")
    clear = 1 << min_code_size
    end = clear + 1

    def fresh():
        return [bytes((i,)) for i in range(clear)] + [b"", b""]

    table = fresh()
    code_size = min_code_size + 1
    next_code = end + 1
    previous = None
    out = bytearray()
    bit = 0
    total_bits = len(data) * 8

    while len(out) < expected and bit + code_size <= total_bits:
        code = 0
        for shift in range(code_size):
            at = bit + shift
            code |= ((data[at >> 3] >> (at & 7)) & 1) << shift
        bit += code_size

        if code == clear:
            table = fresh()
            code_size = min_code_size + 1
            next_code = end + 1
            previous = None
            continue
        if code == end:
            break

        if code < len(table) and table[code]:
            entry = table[code]
        elif previous is not None and code == next_code:
            entry = previous + previous[:1]
        else:
            break

        out.extend(entry)
        if previous is not None and next_code < 4096:
            table.append(previous + entry[:1])
            next_code += 1
            if next_code == (1 << code_size) and code_size < 12:
                code_size += 1
        previous = entry

    if len(out) < expected:
        raise ValueError("gif : flux LZW incomplet")
    return bytes(out[:expected])


def _deinterlace(indices: bytes, width: int, height: int) -> bytes:
    rows = [b""] * height
    source = 0
    for start, step in ((0, 8), (4, 8), (2, 4), (1, 2)):
        for y in range(start, height, step):
            rows[y] = indices[source * width:(source + 1) * width]
            source += 1
    return b"".join(rows)


def _blank(width: int, height: int, color: tuple[int, int, int]) -> bytearray:
    return bytearray(bytes(color) * (width * height))


def decode_frames(data: bytes) -> tuple[int, int, list[bytes]]:
    """Retourne (largeur, hauteur, frames RGB), une frame par image du GIF."""
    if data[:6] not in (b"GIF87a", b"GIF89a") or len(data) < 13:
        raise ValueError("gif : en-tete invalide")
    width = int.from_bytes(data[6:8], "little")
    height = int.from_bytes(data[8:10], "little")
    packed = data[10]
    background = data[11]
    if width <= 0 or height <= 0:
        raise ValueError("gif : dimensions invalides")

    pos = 13
    if packed & 0x80:
        palette, pos = _color_table(data, pos, packed & 7)
    else:
        palette = [(0, 0, 0)]
    base_color = palette[background] if background < len(palette) else (0, 0, 0)
    canvas = _blank(width, height, base_color)
    saved = bytearray(canvas)

    frames = []
    transparent = None
    disposal = 0
    while pos < len(data):
        marker = data[pos]
        if marker == 0x3B:  # trailer
            break
        if marker == 0x21:  # extension
            if pos + 1 >= len(data):
                break
            label = data[pos + 1]
            payload, pos = _subblocks(data, pos + 2)
            if label == 0xF9 and len(payload) >= 4:
                flags = payload[0]
                transparent = payload[3] if flags & 1 else None
                disposal = (flags >> 2) & 7
            continue
        if marker != 0x2C:
            pos += 1
            continue
        if pos + 10 > len(data):
            raise ValueError("gif : descripteur d'image tronque")
        left = int.from_bytes(data[pos + 1:pos + 3], "little")
        top = int.from_bytes(data[pos + 3:pos + 5], "little")
        frame_w = int.from_bytes(data[pos + 5:pos + 7], "little")
        frame_h = int.from_bytes(data[pos + 7:pos + 9], "little")
        image_flags = data[pos + 9]
        pos += 10
        if frame_w <= 0 or frame_h <= 0:
            raise ValueError("gif : image de taille nulle")

        if image_flags & 0x80:
            local, pos = _color_table(data, pos, image_flags & 7)
        else:
            local = palette
        if pos >= len(data):
            raise ValueError("gif : taille de code manquante")
        min_code_size = data[pos]
        pos += 1
        compressed, pos = _subblocks(data, pos)
        indices = _lzw(compressed, min_code_size, frame_w * frame_h)
        if image_flags & 0x40:
            indices = _deinterlace(indices, frame_w, frame_h)

        if disposal == 2:
            canvas = _blank(width, height, base_color)
        elif disposal == 3:
            canvas = bytearray(saved)
        saved = bytearray(canvas)

        for y in range(frame_h):
            target_y = top + y
            if target_y >= height:
                continue
            for x in range(frame_w):
                target_x = left + x
                if target_x >= width:
                    continue
                index = indices[y * frame_w + x]
                if transparent is not None and index == transparent:
                    continue
                color = local[index] if index < len(local) else base_color
                offset = (target_y * width + target_x) * 3
                canvas[offset:offset + 3] = bytes(color)

        frames.append(bytes(canvas))
        transparent = None
        disposal = 0

    if not frames:
        raise ValueError("gif : aucune image trouvee")
    return width, height, frames


def decode(data: bytes) -> tuple[int, int, bytes]:
    """Compatibilité `read_image` : renvoie la dernière image composée."""
    width, height, frames = decode_frames(data)
    return width, height, frames[-1]


def gif_info(data: bytes) -> dict:
    width, height, frames = decode_frames(data)
    return {"width": width, "height": height, "frames": len(frames)}


if __name__ == "__main__":
    import sys
    with open(sys.argv[1], "rb") as handle:
        payload = handle.read()
    print(gif_info(payload))
