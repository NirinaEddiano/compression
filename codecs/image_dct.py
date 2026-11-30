from core.bitstream import BitReader, BitWriter
from core.formats import read_image, write_ppm
from core.huffman import HuffmanTable, build_huffman, canonical_codes, frequencies
from core.transforms import dct2d, idct2d

MAGIC = b"JDS1"
EOB = 0x00
ZRL = 0xF0
_HEADER = 15

_ZIGZAG = (
    0, 1, 8, 16, 9, 2, 3, 10,
    17, 24, 32, 25, 18, 11, 4, 5,
    12, 19, 26, 33, 40, 48, 41, 34,
    27, 20, 13, 6, 7, 14, 21, 28,
    35, 42, 49, 56, 57, 50, 43, 36,
    29, 22, 15, 23, 30, 37, 44, 51,
    58, 59, 52, 45, 38, 31, 39, 46,
    53, 60, 61, 54, 47, 55, 62, 63,
)

_Y_BASE = (
    16, 11, 10, 16, 24, 40, 51, 61,
    12, 12, 14, 19, 26, 58, 60, 55,
    14, 13, 16, 24, 40, 57, 69, 56,
    14, 17, 22, 29, 51, 87, 80, 62,
    18, 22, 37, 56, 68, 109, 103, 77,
    24, 35, 55, 64, 81, 104, 113, 92,
    49, 64, 78, 87, 103, 121, 120, 101,
    72, 92, 95, 98, 112, 100, 103, 99,
)

_C_BASE = (
    17, 18, 24, 47, 99, 99, 99, 99,
    18, 21, 26, 66, 99, 99, 99, 99,
    24, 26, 56, 99, 99, 99, 99, 99,
    47, 66, 99, 99, 99, 99, 99, 99,
    99, 99, 99, 99, 99, 99, 99, 99,
    99, 99, 99, 99, 99, 99, 99, 99,
    99, 99, 99, 99, 99, 99, 99, 99,
    99, 99, 99, 99, 99, 99, 99, 99,
)


def _round_int(value: float) -> int:
    return int(value + 0.5) if value >= 0 else int(value - 0.5)


def _clamp(value: float) -> int:
    v = _round_int(value)
    if v < 0:
        return 0
    if v > 255:
        return 255
    return v


def _quant_table(base: tuple[int, ...], quality: int) -> list[int]:
    if quality < 1 or quality > 100:
        raise ValueError("quality out of range")
    scale = 5000 // quality if quality < 50 else 200 - 2 * quality
    return [max(1, (value * scale + 50) // 100) for value in base]


def _rgb_to_ycbcr(pixels: bytes) -> tuple[list[float], list[float], list[float]]:
    n = len(pixels) // 3
    y = [0.0] * n
    cb = [0.0] * n
    cr = [0.0] * n
    for i in range(n):
        r = pixels[3 * i]
        g = pixels[3 * i + 1]
        b = pixels[3 * i + 2]
        y[i] = 0.299 * r + 0.587 * g + 0.114 * b
        cb[i] = -0.168736 * r - 0.331264 * g + 0.5 * b + 128.0
        cr[i] = 0.5 * r - 0.418688 * g - 0.081312 * b + 128.0
    return y, cb, cr


def _ycbcr_to_rgb(y: list[float], cb: list[float], cr: list[float]) -> bytes:
    out = bytearray()
    for i in range(len(y)):
        cbp = cb[i] - 128.0
        crp = cr[i] - 128.0
        r = y[i] + 1.402 * crp
        g = y[i] - 0.344136 * cbp - 0.714136 * crp
        b = y[i] + 1.772 * cbp
        out.extend((_clamp(r), _clamp(g), _clamp(b)))
    return bytes(out)


def _subsample(plane: list[float], width: int, height: int) -> tuple[list[float], int, int]:
    cw = (width + 1) >> 1
    ch = (height + 1) >> 1
    out = [0.0] * (cw * ch)
    for y in range(ch):
        sy = min(2 * y + 1, height - 1)
        for x in range(cw):
            sx = min(2 * x + 1, width - 1)
            total = 0.0
            for yy in (min(2 * y, height - 1), sy):
                row = yy * width
                total += plane[row + min(2 * x, width - 1)]
                total += plane[row + sx]
            out[y * cw + x] = total * 0.25
    return out, cw, ch


def _upsample(plane: list[float], cw: int, ch: int,
              width: int, height: int) -> list[float]:
    out = [0.0] * (width * height)
    for y in range(height):
        sy = min(y >> 1, ch - 1)
        for x in range(width):
            out[y * width + x] = plane[sy * cw + min(x >> 1, cw - 1)]
    return out


def _blocks(plane: list[float], width: int, height: int) -> list[list[float]]:
    bw = (width + 7) >> 3
    bh = (height + 7) >> 3
    out = []
    for by in range(bh):
        for bx in range(bw):
            block = []
            for dy in range(8):
                y = min(by * 8 + dy, height - 1)
                row = y * width
                for dx in range(8):
                    x = min(bx * 8 + dx, width - 1)
                    block.append(plane[row + x] - 128.0)
            out.append(block)
    return out


def _magnitude(value: int) -> int:
    v = value if value > 0 else -value
    size = 0
    while v:
        size += 1
        v >>= 1
    return size


def _extra_bits(value: int, size: int) -> int:
    if value > 0:
        return value
    return value + (1 << size) - 1


def _block_symbols(coeffs: list[float], quant: list[int]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    run = 0
    for k in range(64):
        idx = _ZIGZAG[k]
        value = _round_int(coeffs[idx] / quant[idx])
        if value == 0:
            run += 1
            continue
        while run >= 16:
            out.append((ZRL, 0))
            run -= 16
        size = _magnitude(value)
        out.append(((run << 4) | size, _extra_bits(value, size)))
        run = 0
    out.append((EOB, 0))
    return out


def _decode_block(reader: BitReader, table: HuffmanTable,
                  quant: list[int]) -> list[float]:
    coeffs = [0.0] * 64
    k = 0
    while True:
        sym = table.read(reader)
        if sym == EOB:
            break
        if sym == ZRL:
            k += 16
            if k > 64:
                raise ValueError("invalid zero run")
            continue
        run = sym >> 4
        size = sym & 0x0F
        if size == 0:
            raise ValueError("invalid coefficient size")
        k += run
        if k >= 64:
            raise ValueError("invalid coefficient run")
        value = reader.read_bits(size)
        if value < (1 << (size - 1)):
            value -= (1 << size) - 1
        idx = _ZIGZAG[k]
        coeffs[idx] = value * quant[idx]
        k += 1
    return coeffs


def _rebuild_plane(blocks: list[list[float]], width: int,
                   height: int, quant: list[int]) -> list[float]:
    out = [0.0] * (width * height)
    bw = (width + 7) >> 3
    bh = (height + 7) >> 3
    for by in range(bh):
        for bx in range(bw):
            block = blocks[by * bw + bx]
            samples = idct2d(block)
            for dy in range(8):
                y = by * 8 + dy
                if y >= height:
                    break
                for dx in range(8):
                    x = bx * 8 + dx
                    if x >= width:
                        break
                    out[y * width + x] = _clamp(samples[dy * 8 + dx] + 128.0)
    return out


def encode(ppm: bytes, quality: int = 75) -> bytes:
    width, height, pixels = read_image(ppm)
    y_plane, cb_full, cr_full = _rgb_to_ycbcr(pixels)
    cb_plane, cw, ch = _subsample(cb_full, width, height)
    cr_plane, _, _ = _subsample(cr_full, width, height)

    qy = _quant_table(_Y_BASE, quality)
    qc = _quant_table(_C_BASE, quality)

    streams: list[list[tuple[int, int]]] = []
    freq: dict[int, int] = {}
    for plane, quant, dims in ((y_plane, qy, (width, height)),
                               (cb_plane, qc, (cw, ch)),
                               (cr_plane, qc, (cw, ch))):
        for block in _blocks(plane, dims[0], dims[1]):
            symbols = _block_symbols(dct2d(block), quant)
            streams.append(symbols)
            for sym, _ in symbols:
                freq[sym] = freq.get(sym, 0) + 1

    table = build_huffman(freq)
    writer = BitWriter()
    for symbols in streams:
        for sym, extra in symbols:
            table.write(writer, sym)
            size = sym & 0x0F
            if sym not in (EOB, ZRL) and size:
                writer.write_bits(extra, size)

    out = bytearray(MAGIC)
    out.extend(width.to_bytes(4, "big"))
    out.extend(height.to_bytes(4, "big"))
    out.append(quality)
    out.extend(len(table.lengths()).to_bytes(2, "big"))
    for sym in sorted(table.lengths()):
        out.append(sym)
        out.append(table.lengths()[sym])
    out.extend(writer.getvalue())
    return bytes(out)


def decode(block: bytes) -> bytes:
    if len(block) < _HEADER or block[:4] != MAGIC:
        raise ValueError("invalid jds block")

    pos = 4
    width = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    height = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    quality = block[pos]
    pos += 1
    nbytes = int.from_bytes(block[pos:pos + 2], "big")
    pos += 2

    lengths: dict[int, int] = {}
    for _ in range(nbytes):
        if pos + 2 > len(block):
            raise ValueError("truncated huffman header")
        lengths[block[pos]] = block[pos + 1]
        pos += 2

    table = HuffmanTable(canonical_codes(lengths))
    reader = BitReader(block[pos:])

    qy = _quant_table(_Y_BASE, quality)
    qc = _quant_table(_C_BASE, quality)
    cw = (width + 1) >> 1
    ch = (height + 1) >> 1
    nblocks_y = ((width + 7) >> 3) * ((height + 7) >> 3)
    nblocks_c = ((cw + 7) >> 3) * ((ch + 7) >> 3)

    def read_plane(count: int, quant: list[int]) -> list[list[float]]:
        return [_decode_block(reader, table, quant) for _ in range(count)]

    y_coeffs = read_plane(nblocks_y, qy)
    cb_coeffs = read_plane(nblocks_c, qc)
    cr_coeffs = read_plane(nblocks_c, qc)

    y_plane = _rebuild_plane(y_coeffs, width, height, qy)
    cb_plane = _rebuild_plane(cb_coeffs, cw, ch, qc)
    cr_plane = _rebuild_plane(cr_coeffs, cw, ch, qc)

    cb_full = _upsample(cb_plane, cw, ch, width, height)
    cr_full = _upsample(cr_plane, cw, ch, width, height)
    return write_ppm(width, height, _ycbcr_to_rgb(y_plane, cb_full, cr_full))
