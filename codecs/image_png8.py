from core.bitstream import crc32_bytes
from core.formats import read_image, write_ppm
from core.png import _adler32, deflate as deflate_raw, inflate

SIGNATURE = b"\x89PNG\r\n\x1a\n"
_TOLERANCE = 1
# 5 bits par canal : au plus 32768 seaux au lieu de millions de couleurs exactes.
# Cela borne le cout du median cut sur une grande photo, en Python pur.
_BUCKET_SHIFT = 3


def _bucket(color: tuple[int, int, int]) -> tuple[int, int, int]:
    return (color[0] >> _BUCKET_SHIFT,
            color[1] >> _BUCKET_SHIFT,
            color[2] >> _BUCKET_SHIFT)


def _box_score(box: list[tuple[tuple[int, int, int], int]]) -> int:
    lo = [255, 255, 255]
    hi = [0, 0, 0]
    total = 0
    for color, count in box:
        total += count
        for c in range(3):
            if color[c] < lo[c]:
                lo[c] = color[c]
            if color[c] > hi[c]:
                hi[c] = color[c]
    return total * max(hi[c] - lo[c] for c in range(3))


def _median_cut(colors: dict[tuple[int, int, int], int],
                max_colors: int) -> list[tuple[int, int, int]]:
    # `colors` mappe un seau sur (couleur representante, nombre de pixels).
    boxes = [[item for item in colors.values()]]
    while len(boxes) < max_colors:
        best_idx = -1
        best_score = 0
        for idx, box in enumerate(boxes):
            score = _box_score(box)
            if score > best_score:
                best_idx = idx
                best_score = score
        if best_idx < 0 or best_score <= _TOLERANCE:
            break

        box = boxes.pop(best_idx)
        lo = [255, 255, 255]
        hi = [0, 0, 0]
        for color, _ in box:
            for c in range(3):
                if color[c] < lo[c]:
                    lo[c] = color[c]
                if color[c] > hi[c]:
                    hi[c] = color[c]
        channel = max(range(3), key=lambda c: hi[c] - lo[c])
        box.sort(key=lambda item: item[0][channel])

        total = sum(count for _, count in box)
        acc = 0
        mid = len(box) // 2
        for idx, (_, count) in enumerate(box):
            acc += count
            if acc * 2 >= total:
                mid = idx + 1
                break
        mid = max(1, min(mid, len(box) - 1))
        boxes.append(box[:mid])
        boxes.append(box[mid:])

    palette = []
    for box in boxes:
        total = sum(count for _, count in box)
        color = tuple(int(sum(c[channel] * n for c, n in box) / total + 0.5)
                      for channel in range(3))
        palette.append(color)
    return palette


def _nearest_index(color: tuple[int, int, int],
                   palette: list[tuple[int, int, int]]) -> int:
    best_idx = 0
    best_dist = None
    for idx, other in enumerate(palette):
        dist = ((color[0] - other[0]) ** 2 +
                (color[1] - other[1]) ** 2 +
                (color[2] - other[2]) ** 2)
        if best_dist is None or dist < best_dist:
            best_idx = idx
            best_dist = dist
            if dist == 0:
                break
    return best_idx


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _predict(filter_type: int, left: int, up: int, upleft: int) -> int:
    if filter_type == 0:
        return 0
    if filter_type == 1:
        return left
    if filter_type == 2:
        return up
    if filter_type == 3:
        return (left + up) >> 1
    return _paeth(left, up, upleft)


def _filter_rows(indices: bytes, width: int, height: int) -> bytes:
    out = bytearray()
    prev = bytes(width)
    # Sur une grande image, essayer 5 filtres par ligne coute cher en Python
    # pur. On garde les deux filtres les plus utiles au-dessus d'un million
    # de pixels ; le PNG reste parfaitement valide.
    filters = range(5) if width * height <= 1_000_000 else (0, 1)
    for y in range(height):
        row = indices[y * width:(y + 1) * width]
        best_type = 0
        best_score = None
        best_row = None
        for filter_type in filters:
            filtered = bytearray(width)
            score = 0
            for i in range(width):
                left = row[i - 1] if i else 0
                up = prev[i]
                upleft = prev[i - 1] if i else 0
                value = (row[i] - _predict(filter_type, left, up, upleft)) & 0xFF
                filtered[i] = value
                score += abs(value if value < 128 else value - 256)
            if best_score is None or score < best_score:
                best_type = filter_type
                best_score = score
                best_row = filtered
        out.append(best_type)
        out.extend(best_row)
        prev = row
    return bytes(out)


def _unfilter_rows(data: bytes, width: int, height: int) -> bytes:
    if len(data) != height * (width + 1):
        raise ValueError("filtered size mismatch")
    out = bytearray()
    prev = bytes(width)
    pos = 0
    for _ in range(height):
        filter_type = data[pos]
        pos += 1
        if filter_type > 4:
            raise ValueError("invalid png filter")
        row = bytearray(data[pos:pos + width])
        pos += width
        for i in range(width):
            left = row[i - 1] if i else 0
            up = prev[i]
            upleft = prev[i - 1] if i else 0
            row[i] = (row[i] + _predict(filter_type, left, up, upleft)) & 0xFF
        out.extend(row)
        prev = row
    return bytes(out)


def _chunk(kind: bytes, payload: bytes) -> bytes:
    return (len(payload).to_bytes(4, "big") + kind + payload +
            crc32_bytes(kind + payload))


def _zlib_wrap(data: bytes) -> bytes:
    """Enveloppe zlib standard attendue dans un chunk IDAT."""
    raw = deflate_raw(data)
    return (bytes((0x78, 0x01)) + raw +
            _adler32(data).to_bytes(4, "big"))


def _zlib_unwrap(stream: bytes) -> bytes:
    if len(stream) < 6:
        raise ValueError("truncated zlib stream")
    cmf, flg = stream[0], stream[1]
    if (cmf & 0x0F) != 8 or (cmf >> 4) > 7 or flg & 0x20:
        raise ValueError("unsupported zlib header")
    if ((cmf << 8) | flg) % 31:
        raise ValueError("invalid zlib header")
    raw = inflate(stream[2:-4])
    if _adler32(raw) != int.from_bytes(stream[-4:], "big"):
        raise ValueError("bad zlib checksum")
    return raw


def encode(ppm: bytes, max_colors: int = 256, progress=None) -> bytes:
    if max_colors < 1 or max_colors > 256:
        raise ValueError("palette size out of range")
    if progress:
        progress("png8 : lecture de l'image...")
    width, height, pixels = read_image(ppm)
    if progress:
        progress("png8 : " + str(width) + "x" + str(height) + " -> histogramme...")

    # Histogramme borne : on regroupe les couleurs par seaux de 5 bits par
    # canal. Une photo de 12 millions de pixels ne cree plus 12 millions
    # d'entrees, mais au plus 32768 seaux.
    counts: dict[tuple[int, int, int], int] = {}
    sums: dict[tuple[int, int, int], list[int]] = {}
    for i in range(0, len(pixels), 3):
        color = (pixels[i], pixels[i + 1], pixels[i + 2])
        key = _bucket(color)
        counts[key] = counts.get(key, 0) + 1
        acc = sums.get(key)
        if acc is None:
            sums[key] = [color[0], color[1], color[2]]
        else:
            acc[0] += color[0]
            acc[1] += color[1]
            acc[2] += color[2]

    hist = {}
    for key, count in counts.items():
        acc = sums[key]
        hist[key] = (tuple(value // count for value in acc), count)

    # Si l'image a peu de couleurs, on repasse en mode EXACT : c'est le cas
    # des PNG palette et des images synthetiques. On ne fait cette seconde
    # lecture que quand le nombre de seaux permet de rester sous max_colors.
    exact = False
    if len(hist) <= max_colors:
        exact_counts = {}
        for i in range(0, len(pixels), 3):
            color = (pixels[i], pixels[i + 1], pixels[i + 2])
            exact_counts[color] = exact_counts.get(color, 0) + 1
        if len(exact_counts) <= max_colors:
            hist = {color: (color, count)
                    for color, count in exact_counts.items()}
            exact = True

    if progress:
        progress("png8 : " + str(len(hist)) + " seaux -> palette " +
                 str(max_colors) + " couleurs...")
    palette = _median_cut(hist, max_colors)
    if progress:
        progress("png8 : palette prete, quantification des pixels...")

    # Le cache est keye par couleur exacte pour les petites images, par seau
    # pour les photos : au plus 32768 appels a _nearest_index dans les deux cas.
    cache: dict[tuple[int, int, int], int] = {}
    indices = bytearray(width * height)
    k = 0
    for i in range(0, len(pixels), 3):
        color = (pixels[i], pixels[i + 1], pixels[i + 2])
        key = color if exact else _bucket(color)
        idx = cache.get(key)
        if idx is None:
            idx = _nearest_index(hist[key][0], palette)
            cache[key] = idx
        indices[k] = idx
        k += 1

    if progress:
        progress("png8 : filtrage des lignes puis DEFLATE...")
    filtered = _filter_rows(bytes(indices), width, height)
    header = (width.to_bytes(4, "big") + height.to_bytes(4, "big") +
              bytes((8, 3, 0, 0, 0)))
    plte = b"".join(bytes(color) for color in palette)

    out = bytearray(SIGNATURE)
    out.extend(_chunk(b"IHDR", header))
    out.extend(_chunk(b"PLTE", plte))
    out.extend(_chunk(b"IDAT", _zlib_wrap(filtered)))
    out.extend(_chunk(b"IEND", b""))
    return bytes(out)


def decode(png: bytes) -> bytes:
    if png[:8] != SIGNATURE:
        raise ValueError("invalid png signature")

    pos = 8
    header = None
    palette = None
    idat = bytearray()

    while pos + 12 <= len(png):
        length = int.from_bytes(png[pos:pos + 4], "big")
        kind = png[pos + 4:pos + 8]
        end = pos + 8 + length
        if end + 4 > len(png):
            raise ValueError("truncated png chunk")
        payload = png[pos + 8:end]
        crc = png[end:end + 4]
        if crc32_bytes(kind + payload) != crc:
            raise ValueError("bad png crc")

        if kind == b"IHDR":
            header = payload
        elif kind == b"PLTE":
            palette = payload
        elif kind == b"IDAT":
            idat.extend(payload)
        elif kind == b"IEND":
            break
        pos = end + 4

    if header is None or len(header) != 13:
        raise ValueError("missing ihdr")
    width = int.from_bytes(header[:4], "big")
    height = int.from_bytes(header[4:8], "big")
    if header[8] != 8 or header[9] != 3 or header[10:13] != b"\x00\x00\x00":
        raise ValueError("unsupported png format")
    if palette is None or len(palette) % 3 or not palette:
        raise ValueError("missing or invalid palette")

    indices = _unfilter_rows(_zlib_unwrap(bytes(idat)), width, height)
    pixels = bytearray()
    ncolors = len(palette) // 3
    for idx in indices:
        if idx >= ncolors:
            raise ValueError("invalid palette index")
        pixels.extend(palette[idx * 3:idx * 3 + 3])
    return write_ppm(width, height, bytes(pixels))
