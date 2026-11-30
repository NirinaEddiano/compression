"""PNG reel, lu et ecrit en Python pur, sans zlib.

On decode nous-memes le flux DEFLATE (RFC 1951) contenu dans les chunks IDAT.
Le module ne depend que de core.bitstream pour le CRC32.
"""

from core.bitstream import crc32, crc32_bytes
from core.lz77 import LIT, MATCH, encode as lz_encode

SIGNATURE = b"\x89PNG\r\n\x1a\n"

_LENGTH_BASE = (
    3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17,
    19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115,
    131, 163, 195, 227, 258,
)
_LENGTH_EXTRA = (
    0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1,
    2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4,
    5, 5, 5, 5, 0,
)
_DIST_BASE = (
    1, 2, 3, 4, 5, 7, 9, 13, 17, 25,
    33, 49, 65, 97, 129, 193, 257, 385, 513, 769,
    1025, 1537, 2049, 3073, 4097, 6145, 8193, 12289, 16385, 24577,
)
_DIST_EXTRA = (
    0, 0, 0, 0, 1, 1, 2, 2, 3, 3,
    4, 4, 5, 5, 6, 6, 7, 7, 8, 8,
    9, 9, 10, 10, 11, 11, 12, 12, 13, 13,
)
_CLENGTH_ORDER = (16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15)


class _Bits:
    """Lecteur de bits DEFLATE : les bits vont du moins significant au plus."""

    def __init__(self, data: bytes) -> None:
        self.data = bytes(data)
        self.pos = 0

    def bit(self) -> int:
        if self.pos >= len(self.data) * 8:
            raise EOFError("deflate stream exhausted")
        value = (self.data[self.pos >> 3] >> (self.pos & 7)) & 1
        self.pos += 1
        return value

    def bits(self, count: int) -> int:
        value = 0
        for index in range(count):
            value |= self.bit() << index
        return value

    def align(self) -> None:
        self.pos = ((self.pos + 7) >> 3) << 3

    def take_bytes(self, count: int) -> bytes:
        self.align()
        start = self.pos >> 3
        end = start + count
        if end > len(self.data):
            raise EOFError("deflate stream exhausted")
        self.pos = end << 3
        return self.data[start:end]


def _huffman(lengths):
    maximum = max(lengths) if lengths else 0
    counts = [0] * (maximum + 1)
    for length in lengths:
        if length:
            counts[length] += 1
    next_code = [0] * (maximum + 2)
    code = 0
    for size in range(1, maximum + 1):
        code = (code + counts[size - 1]) << 1
        next_code[size] = code
    table = {}
    for symbol, length in enumerate(lengths):
        if length:
            table[(length, next_code[length])] = symbol
            next_code[length] += 1
    return table, maximum


def _symbol(bits, table, maximum):
    code = 0
    for length in range(1, maximum + 1):
        code = (code << 1) | bits.bit()
        found = table.get((length, code))
        if found is not None:
            return found
    raise ValueError("invalid huffman code")


def _fixed_trees():
    lengths = [8] * 144 + [9] * 112 + [7] * 24 + [8] * 8
    return _huffman(lengths), _huffman([5] * 32)


def _dynamic_trees(bits):
    hlit = bits.bits(5) + 257
    hdist = bits.bits(5) + 1
    hclen = bits.bits(4) + 4

    clengths = [0] * 19
    for index in range(hclen):
        clengths[_CLENGTH_ORDER[index]] = bits.bits(3)
    cl_table, cl_max = _huffman(clengths)

    lengths = []
    while len(lengths) < hlit + hdist:
        sym = _symbol(bits, cl_table, cl_max)
        if sym < 16:
            lengths.append(sym)
        elif sym == 16:
            if not lengths:
                raise ValueError("invalid repeat in code lengths")
            lengths.extend([lengths[-1]] * (bits.bits(2) + 3))
        elif sym == 17:
            lengths.extend([0] * (bits.bits(3) + 3))
        else:
            lengths.extend([0] * (bits.bits(7) + 11))
    if len(lengths) != hlit + hdist:
        raise ValueError("invalid code length count")

    return _huffman(lengths[:hlit]), _huffman(lengths[hlit:])


def inflate(data: bytes) -> bytes:
    """Decode un flux DEFLATE complet (blocs stocke, fixe ou dynamique)."""
    bits = _Bits(data)
    out = bytearray()
    while True:
        final = bits.bit()
        kind = bits.bits(2)
        if kind == 0:
            bits.align()
            length = bits.bits(16)
            nlength = bits.bits(16)
            if (length ^ 0xFFFF) != nlength:
                raise ValueError("invalid stored block")
            out.extend(bits.take_bytes(length))
        elif kind in (1, 2):
            if kind == 1:
                lit, dist = _fixed_trees()
            else:
                lit, dist = _dynamic_trees(bits)
            lit_table, lit_max = lit
            dist_table, dist_max = dist
            while True:
                sym = _symbol(bits, lit_table, lit_max)
                if sym < 256:
                    out.append(sym)
                elif sym == 256:
                    break
                else:
                    index = sym - 257
                    if index >= len(_LENGTH_BASE):
                        raise ValueError("invalid length code")
                    length = _LENGTH_BASE[index] + bits.bits(_LENGTH_EXTRA[index])
                    dsym = _symbol(bits, dist_table, dist_max)
                    if dsym >= len(_DIST_BASE):
                        raise ValueError("invalid distance code")
                    distance = _DIST_BASE[dsym] + bits.bits(_DIST_EXTRA[dsym])
                    if distance == 0 or distance > len(out):
                        raise ValueError("invalid match distance")
                    source = len(out) - distance
                    for _ in range(length):
                        out.append(out[source])
                        source += 1
        else:
            raise ValueError("reserved deflate block")
        if final:
            break
    return bytes(out)


class _OutBits:
    """Ecrivain DEFLATE : premier bit ecrit = bit de poids faible de l'octet."""

    def __init__(self) -> None:
        self.out = bytearray()
        self.acc = 0
        self.count = 0

    def bit(self, value: int) -> None:
        self.acc |= (value & 1) << self.count
        self.count += 1
        if self.count == 8:
            self.out.append(self.acc)
            self.acc = 0
            self.count = 0

    def lsb(self, value: int, count: int) -> None:
        """Extra bits DEFLATE : valeur ecrite du bit faible au bit fort."""
        for index in range(count):
            self.bit((value >> index) & 1)

    def code(self, value: int, length: int) -> None:
        """Code Huffman : ecrit du bit fort au bit faible."""
        for index in range(length - 1, -1, -1):
            self.bit((value >> index) & 1)

    def value(self) -> bytes:
        out = bytearray(self.out)
        if self.count:
            out.append(self.acc)
        return bytes(out)


def _length_code(length: int) -> tuple[int, int, int]:
    for index, base in enumerate(_LENGTH_BASE):
        extra = _LENGTH_EXTRA[index]
        if base <= length < base + (1 << extra):
            return 257 + index, extra, length - base
    raise ValueError("length out of range")


def _distance_code(distance: int) -> tuple[int, int, int]:
    for index, base in enumerate(_DIST_BASE):
        extra = _DIST_EXTRA[index]
        if base <= distance < base + (1 << extra):
            return index, extra, distance - base
    raise ValueError("distance out of range")


def _fixed_code(symbol: int) -> tuple[int, int]:
    if symbol <= 143:
        return 0x30 + symbol, 8
    if symbol <= 255:
        return 0x190 + symbol - 144, 9
    if symbol <= 279:
        return symbol - 256, 7
    return 0xC0 + symbol - 280, 8


def deflate(data: bytes) -> bytes:
    """Compresse en DEFLATE fixe (RFC 1951), sans en-tete zlib."""
    bits = _OutBits()
    bits.bit(1)  # BFINAL
    bits.bit(1)  # BTYPE bit 0
    bits.bit(0)  # BTYPE bit 1 -> 01 = Huffman fixe

    for token in lz_encode(bytes(data)):
        if token[0] == LIT:
            code, length = _fixed_code(token[1])
            bits.code(code, length)
            continue
        if token[0] != MATCH:
            raise ValueError("invalid lz77 token")
        _, length, distance = token
        symbol, extra, value = _length_code(length)
        code, size = _fixed_code(symbol)
        bits.code(code, size)
        if extra:
            bits.lsb(value, extra)
        dsymbol, dextra, dvalue = _distance_code(distance)
        bits.code(dsymbol, 5)
        if dextra:
            bits.lsb(dvalue, dextra)

    code, size = _fixed_code(256)
    bits.code(code, size)
    return bits.value()


def _deflate_stored(data: bytes) -> bytes:
    """Ecrit des blocs DEFLATE stores : simple, valide, sans dépendance."""
    out = bytearray()
    offset = 0
    while offset < len(data):
        chunk = data[offset:offset + 65535]
        offset += len(chunk)
        out.append(1 if offset >= len(data) else 0)
        out.extend(len(chunk).to_bytes(2, "little"))
        out.extend((len(chunk) ^ 0xFFFF).to_bytes(2, "little"))
        out.extend(chunk)
    if not out:
        out.extend((1).to_bytes(1, "little"))
        out.extend((0).to_bytes(2, "little"))
        out.extend((0xFFFF).to_bytes(2, "little"))
    return bytes(out)


def _adler32(data: bytes) -> int:
    first = 1
    second = 0
    for byte in data:
        first = (first + byte) % 65521
        second = (second + first) % 65521
    return (second << 16) | first


def _chunk(kind: bytes, data: bytes) -> bytes:
    out = bytearray()
    out.extend(len(data).to_bytes(4, "big"))
    out.extend(kind)
    out.extend(data)
    out.extend(crc32_bytes(kind + data))
    return bytes(out)


def _paeth(a: int, b: int, c: int) -> int:
    prediction = a + b - c
    da = abs(prediction - a)
    db = abs(prediction - b)
    dc = abs(prediction - c)
    if da <= db and da <= dc:
        return a
    if db <= dc:
        return b
    return c


def _unpack(line: bytes, depth: int, count: int):
    if depth == 8:
        return list(line[:count])
    if depth == 16:
        # On sort sur 8 bits : l'octet de poids fort est la conversion
        # lineaire la plus simple et reste valable pour l'alpha.
        return [line[index * 2] for index in range(count)]
    mask = (1 << depth) - 1
    values = []
    for byte in line:
        for shift in range(8 - depth, -1, -depth):
            if len(values) >= count:
                return values
            values.append((byte >> shift) & mask)
    return values


_ADAM7 = ((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
          (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2))


def _decode_rows(raw: bytes, pos: int, stride: int, rows_count: int,
                 filter_bpp: int) -> tuple[list[bytearray], int]:
    """Applique les filtres PNG et renvoie les lignes d'un passage."""
    rows = []
    previous = bytearray(stride)
    for _ in range(rows_count):
        if pos >= len(raw):
            raise ValueError("truncated png image data")
        mode = raw[pos]
        pos += 1
        line = bytearray(raw[pos:pos + stride])
        if len(line) != stride:
            raise ValueError("truncated png image data")
        pos += stride
        for index in range(stride):
            left = line[index - filter_bpp] if index >= filter_bpp else 0
            above = previous[index]
            upper_left = previous[index - filter_bpp] if index >= filter_bpp else 0
            if mode == 0:
                continue
            if mode == 1:
                line[index] = (line[index] + left) & 255
            elif mode == 2:
                line[index] = (line[index] + above) & 255
            elif mode == 3:
                line[index] = (line[index] + ((left + above) // 2)) & 255
            elif mode == 4:
                line[index] = (line[index] + _paeth(left, above, upper_left)) & 255
            else:
                raise ValueError("invalid png filter")
        rows.append(line)
        previous = line
    return rows, pos


def _over_white(color: tuple[int, int, int], alpha: int) -> bytes:
    """Compose une couleur sur fond blanc (notre sortie est toujours RGB)."""
    if alpha >= 255:
        return bytes(color)
    rest = 255 - alpha
    return bytes((color[index] * alpha + 255 * rest) // 255
                 for index in range(3))


def _rows_to_rgb(rows: list[bytearray], width: int, depth: int, color_type: int,
                 palette: bytes | None, transparency: bytes | None) -> bytes:
    """Convertit des lignes decrites en pixels RGB 8 bits composes sur blanc."""
    out = bytearray()
    for line in rows:
        values = _unpack(line, depth, width * {
            0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type])
        if color_type == 3:
            if palette is None:
                raise ValueError("palette png without palette")
            for index in values:
                start = index * 3
                if start + 3 > len(palette):
                    raise ValueError("invalid palette index")
                alpha = (transparency[index]
                         if transparency is not None and index < len(transparency)
                         else 255)
                out.extend(_over_white(tuple(palette[start:start + 3]), alpha))
        elif color_type in (0, 4):
            gray_key = None
            if color_type == 0 and transparency is not None and len(transparency) >= 2:
                gray_key = transparency[0]
            for index in range(0, len(values), 2 if color_type == 4 else 1):
                value = values[index]
                if depth < 8:
                    value = value * 255 // ((1 << depth) - 1)
                alpha = (values[index + 1] if color_type == 4 else
                         (255 if gray_key is None else
                          (0 if value == gray_key else 255)))
                out.extend(_over_white((value, value, value), alpha))
        elif color_type == 2:
            key = None
            if transparency is not None and len(transparency) >= 6:
                key = tuple(transparency[index]
                            for index in range(0, 6, 2))
            for index in range(0, len(values), 3):
                rgb = (values[index], values[index + 1], values[index + 2])
                out.extend(_over_white(rgb, 0 if rgb == key else 255))
        else:
            for index in range(0, len(values), 4):
                rgb = (values[index], values[index + 1], values[index + 2])
                out.extend(_over_white(rgb, values[index + 3]))
    return bytes(out)


def read_png(data: bytes) -> tuple[int, int, bytes]:
    """Decode un PNG en pixels RGB, y compris les images entrelacees Adam7."""
    if not data.startswith(SIGNATURE):
        raise ValueError("not a png file")

    pos = 8
    header = None
    palette = None
    transparency = None
    idat = bytearray()
    while pos + 8 <= len(data):
        size = int.from_bytes(data[pos:pos + 4], "big")
        kind = data[pos + 4:pos + 8]
        end = pos + 8 + size
        if end + 4 > len(data):
            raise ValueError("truncated png chunk")
        chunk = data[pos + 8:end]
        crc = int.from_bytes(data[end:end + 4], "big")
        if crc32(kind + chunk) != crc:
            raise ValueError("bad png crc")
        if kind == b"IHDR":
            if size != 13:
                raise ValueError("invalid png header")
            header = chunk
        elif kind == b"PLTE":
            palette = chunk
        elif kind == b"tRNS":
            transparency = chunk
        elif kind == b"IDAT":
            idat.extend(chunk)
        elif kind == b"IEND":
            break
        pos = end + 4

    if header is None or not idat:
        raise ValueError("png without header or data")
    if len(idat) < 6 or ((idat[0] << 8) | idat[1]) % 31:
        raise ValueError("invalid zlib header in png")
    zlib_stream = bytes(idat)

    width = int.from_bytes(header[0:4], "big")
    height = int.from_bytes(header[4:8], "big")
    depth = header[8]
    color_type = header[9]
    compression = header[10]
    filtering = header[11]
    interlace = header[12]
    if width <= 0 or height <= 0:
        raise ValueError("invalid png size")
    if compression or filtering or interlace not in (0, 1):
        raise ValueError("unsupported png mode")

    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type)
    if channels is None:
        raise ValueError("unsupported png color type")
    if depth not in (1, 2, 4, 8, 16):
        raise ValueError("unsupported png bit depth")
    if color_type in (2, 4, 6) and depth not in (8, 16):
        raise ValueError("unsupported png bit depth")
    if color_type == 3 and depth == 16:
        raise ValueError("invalid palette png bit depth")
    if color_type == 3 and palette is None:
        raise ValueError("palette png without palette")

    raw = inflate(zlib_stream[2:-4])
    if int.from_bytes(zlib_stream[-4:], "big") != _adler32(raw):
        raise ValueError("bad zlib checksum in png")

    bits_per_pixel = channels * depth
    filter_bpp = max(1, (bits_per_pixel + 7) // 8)
    pixels = bytearray(width * height * 3)
    pos = 0

    passes = _ADAM7 if interlace else ((0, 0, 1, 1),)
    for x_start, y_start, x_step, y_step in passes:
        pass_w = ((width - x_start + x_step - 1) // x_step
                  if width > x_start else 0)
        pass_h = ((height - y_start + y_step - 1) // y_step
                  if height > y_start else 0)
        if pass_w <= 0 or pass_h <= 0:
            continue
        stride = (pass_w * bits_per_pixel + 7) // 8
        rows, pos = _decode_rows(raw, pos, stride, pass_h, filter_bpp)
        converted = _rows_to_rgb(rows, pass_w, depth, color_type,
                                 palette, transparency)
        for row in range(pass_h):
            y = y_start + row * y_step
            base = y * width * 3
            source = row * pass_w * 3
            if x_step == 1:
                target = base + x_start * 3
                pixels[target:target + pass_w * 3] = converted[
                    source:source + pass_w * 3]
            else:
                for column in range(pass_w):
                    x = x_start + column * x_step
                    target = base + x * 3
                    pixels[target:target + 3] = converted[
                        source + column * 3:source + column * 3 + 3]

    return width, height, bytes(pixels)


def write_png(width: int, height: int, pixels: bytes) -> bytes:
    """Ecrit un vrai PNG RGB 8 bits, lisible par n'importe quel lecteur."""
    if len(pixels) != width * height * 3:
        raise ValueError("ppm size mismatch")

    raw = bytearray()
    for row in range(height):
        raw.append(0)
        raw.extend(pixels[row * width * 3:(row + 1) * width * 3])
    raw = bytes(raw)

    header = bytearray(13)
    header[0:4] = width.to_bytes(4, "big")
    header[4:8] = height.to_bytes(4, "big")
    header[8] = 8
    header[9] = 2
    stream = b"\x78\x01" + _deflate_stored(raw) + _adler32(raw).to_bytes(4, "big")

    out = bytearray(SIGNATURE)
    out.extend(_chunk(b"IHDR", bytes(header)))
    out.extend(_chunk(b"IDAT", stream))
    out.extend(_chunk(b"IEND", b""))
    return bytes(out)
