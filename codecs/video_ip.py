from core.formats import read_ppm, write_ppm
from image_dct import decode as dct_decode
from image_dct import encode as dct_encode

MAGIC = b"VD01"
I_FRAME = 0
P_FRAME = 1
_HEADER = 19


def _clip8(value: int) -> int:
    if value < 0:
        return 0
    if value > 255:
        return 255
    return value


def _pad(pixels: bytes, width: int, height: int,
         pw: int, ph: int) -> bytes:
    if width == pw and height == ph:
        return pixels
    out = bytearray(pw * ph * 3)
    for y in range(ph):
        sy = min(y, height - 1)
        for x in range(pw):
            sx = min(x, width - 1)
            s = (sy * width + sx) * 3
            d = (y * pw + x) * 3
            out[d:d + 3] = pixels[s:s + 3]
    return bytes(out)


def _crop(pixels: bytes, width: int, height: int,
          pw: int, ph: int) -> bytes:
    if width == pw and height == ph:
        return pixels
    out = bytearray(width * height * 3)
    for y in range(height):
        s = y * pw * 3
        d = y * width * 3
        out[d:d + width * 3] = pixels[s:s + width * 3]
    return bytes(out)


def _sad(cur: bytes, ref: bytes, pw: int, ph: int, x: int, y: int,
         dx: int, dy: int, block: int) -> int | None:
    rx = x + dx
    ry = y + dy
    if rx < 0 or ry < 0 or rx + block > pw or ry + block > ph:
        return None
    total = 0
    for row in range(block):
        c = ((ry + row) * pw + rx) * 3
        r = ((y + row) * pw + x) * 3
        for k in range(block * 3):
            diff = cur[c + k] - ref[r + k]
            total += diff if diff >= 0 else -diff
    return total


def _block_mvs(cur: bytes, ref: bytes, pw: int, ph: int,
               block: int, search: int) -> list[tuple[int, int]]:
    nbx = pw // block
    nby = ph // block
    mvs = []
    for by in range(nby):
        for bx in range(nbx):
            x = bx * block
            y = by * block
            best = (0, 0)
            best_sad = None
            for dy in range(-search, search + 1):
                for dx in range(-search, search + 1):
                    score = _sad(cur, ref, pw, ph, x, y, dx, dy, block)
                    if score is None:
                        continue
                    if best_sad is None or score < best_sad:
                        best_sad = score
                        best = (dx, dy)
            mvs.append(best)
    return mvs


def _predict(ref: bytes, mvs: list[tuple[int, int]], pw: int,
             ph: int, block: int) -> bytes:
    nbx = pw // block
    out = bytearray(pw * ph * 3)
    for by in range(ph // block):
        for bx in range(nbx):
            dx, dy = mvs[by * nbx + bx]
            sx = bx * block + dx
            sy = by * block + dy
            # Un vecteur corruption ne doit pas raccourcir la sortie : on
            # laisse un bloc noir a la place d'une lecture hors image.
            if sx < 0 or sy < 0 or sx + block > pw or sy + block > ph:
                continue
            for row in range(block):
                s = ((sy + row) * pw + sx) * 3
                d = ((by * block + row) * pw + bx * block) * 3
                out[d:d + block * 3] = ref[s:s + block * 3]
    return bytes(out)


def _reconstruct(pred: bytes, residual: bytes) -> bytes:
    return bytes(_clip8(pred[i] + residual[i] - 128)
                 for i in range(len(pred)))


def _parse_mvs(payload: bytes, nblocks: int) -> tuple[list[tuple[int, int]], bytes]:
    if len(payload) < nblocks * 2:
        raise ValueError("truncated motion vectors")
    mvs = []
    for i in range(nblocks):
        dx = payload[2 * i] - 256 if payload[2 * i] > 127 else payload[2 * i]
        dy = payload[2 * i + 1] - 256 if payload[2 * i + 1] > 127 else payload[2 * i + 1]
        mvs.append((dx, dy))
    return mvs, payload[nblocks * 2:]


def encode(frames: list[bytes], quality: int = 75, gop: int = 8,
           block: int = 16, search: int = 8) -> bytes:
    if not frames:
        return MAGIC + (0).to_bytes(4, "big") * 3 + bytes((quality, block, search))
    if block < 2 or search < 0 or search > 127:
        raise ValueError("invalid motion parameters")

    width, height, pixels = read_ppm(frames[0])
    pw = ((width + block - 1) // block) * block
    ph = ((height + block - 1) // block) * block
    nblocks = (pw // block) * (ph // block)

    out = bytearray(MAGIC)
    out.extend(width.to_bytes(4, "big"))
    out.extend(height.to_bytes(4, "big"))
    out.extend(len(frames).to_bytes(4, "big"))
    out.append(quality)
    out.append(block)
    out.append(search)

    ref = None
    for idx, frame in enumerate(frames):
        w, h, cur_pixels = read_ppm(frame)
        if (w, h) != (width, height):
            raise ValueError("frame size mismatch")

        if ref is None or idx % gop == 0:
            payload = dct_encode(frame, quality)
            _, _, built = read_ppm(dct_decode(payload))
            ref = _pad(built, w, h, pw, ph)
            kind = I_FRAME
        else:
            cur = _pad(cur_pixels, w, h, pw, ph)
            mvs = _block_mvs(cur, ref, pw, ph, block, search)
            pred = _predict(ref, mvs, pw, ph, block)

            residual = bytearray(pw * ph * 3)
            for i in range(len(residual)):
                diff = cur[i] - pred[i]
                if diff < -127:
                    diff = -127
                elif diff > 127:
                    diff = 127
                residual[i] = diff + 128

            dct_payload = dct_encode(write_ppm(pw, ph, bytes(residual)), quality)
            mvs_bytes = bytearray()
            for dx, dy in mvs:
                mvs_bytes.append(dx & 0xFF)
                mvs_bytes.append(dy & 0xFF)
            payload = bytes(mvs_bytes) + dct_payload

            _, _, built_res = read_ppm(dct_decode(dct_payload))
            ref = _reconstruct(pred, built_res)
            kind = P_FRAME

        out.append(kind)
        out.extend(len(payload).to_bytes(4, "big"))
        out.extend(payload)

    return bytes(out)


def decode(blob: bytes) -> list[bytes]:
    if len(blob) < _HEADER or blob[:4] != MAGIC:
        raise ValueError("invalid vd01 block")

    pos = 4
    width = int.from_bytes(blob[pos:pos + 4], "big")
    pos += 4
    height = int.from_bytes(blob[pos:pos + 4], "big")
    pos += 4
    nframes = int.from_bytes(blob[pos:pos + 4], "big")
    pos += 4
    quality = blob[pos]
    pos += 1
    block = blob[pos]
    pos += 1
    search = blob[pos]
    pos += 1
    if nframes == 0:
        return []
    if width <= 0 or height <= 0 or block < 2 or search > 127:
        raise ValueError("invalid video parameters")

    pw = ((width + block - 1) // block) * block
    ph = ((height + block - 1) // block) * block
    nblocks = (pw // block) * (ph // block)

    frames = []
    ref = None
    for _ in range(nframes):
        if pos + 5 > len(blob):
            raise ValueError("truncated frame header")
        kind = blob[pos]
        pos += 1
        length = int.from_bytes(blob[pos:pos + 4], "big")
        pos += 4
        if pos + length > len(blob):
            raise ValueError("truncated frame payload")
        payload = blob[pos:pos + length]
        pos += length

        if kind == I_FRAME:
            _, _, built = read_ppm(dct_decode(payload))
            ref = _pad(built, width, height, pw, ph)
        elif kind == P_FRAME:
            if ref is None:
                raise ValueError("p-frame without reference")
            mvs, dct_payload = _parse_mvs(payload, nblocks)
            pred = _predict(ref, mvs, pw, ph, block)
            _, _, built_res = read_ppm(dct_decode(dct_payload))
            ref = _reconstruct(pred, built_res)
        else:
            raise ValueError("invalid frame type")

        frames.append(write_ppm(width, height, _crop(ref, width, height, pw, ph)))

    return frames
