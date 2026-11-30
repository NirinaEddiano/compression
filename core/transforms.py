import math

_DCT_CACHE: dict[int, list[list[float]]] = {}
_MDCT_CACHE: dict[int, tuple[list[float], tuple[tuple[float, ...], ...]]] = {}


def _side(block: list[float]) -> int:
    n = int(math.sqrt(len(block)))
    if n * n != len(block) or n == 0:
        raise ValueError("block size must be a non-zero square")
    return n


def _dct_matrix(n: int) -> list[list[float]]:
    got = _DCT_CACHE.get(n)
    if got is not None:
        return got
    scale = math.sqrt(2.0 / n)
    matrix = []
    for u in range(n):
        alpha = 1.0 / math.sqrt(2.0) if u == 0 else 1.0
        row = [scale * alpha * math.cos((2 * x + 1) * u * math.pi / (2 * n))
               for x in range(n)]
        matrix.append(row)
    _DCT_CACHE[n] = matrix
    return matrix


def dct1d(values: list[float]) -> list[float]:
    n = len(values)
    matrix = _dct_matrix(n)
    return [sum(values[x] * matrix[u][x] for x in range(n)) for u in range(n)]


def idct1d(coeffs: list[float]) -> list[float]:
    n = len(coeffs)
    matrix = _dct_matrix(n)
    return [sum(coeffs[u] * matrix[u][x] for u in range(n)) for x in range(n)]


def dct2d(block: list[float]) -> list[float]:
    n = _side(block)
    matrix = _dct_matrix(n)
    tmp = [[0.0] * n for _ in range(n)]

    for y in range(n):
        row = block[y * n:(y + 1) * n]
        for u in range(n):
            m = matrix[u]
            s = 0.0
            for x in range(n):
                s += row[x] * m[x]
            tmp[u][y] = s

    out = [0.0] * (n * n)
    for u in range(n):
        line = tmp[u]
        for v in range(n):
            m = matrix[v]
            s = 0.0
            for y in range(n):
                s += line[y] * m[y]
            out[u * n + v] = s
    return out


def idct2d(coeffs: list[float]) -> list[float]:
    n = _side(coeffs)
    matrix = _dct_matrix(n)
    tmp = [[0.0] * n for _ in range(n)]

    for x in range(n):
        line = tmp[x]
        for u in range(n):
            mv = matrix[u][x]
            for v in range(n):
                line[v] += coeffs[u * n + v] * mv

    out = [0.0] * (n * n)
    for x in range(n):
        line = tmp[x]
        for y in range(n):
            s = 0.0
            for v in range(n):
                s += line[v] * matrix[v][y]
            out[y * n + x] = s
    return out


def _haar_region(data: list[float], stride: int, w: int, h: int,
                 inverse: bool) -> None:
    if w < 2 or h < 2 or (w & 1) or (h & 1):
        raise ValueError("haar region must have even dimensions")
    hw = w >> 1
    hh = h >> 1

    region = [0.0] * (w * h)
    for r in range(h):
        base = r * stride
        row = r * w
        for c in range(w):
            region[row + c] = data[base + c]

    for r in range(hh):
        for c in range(hw):
            src = 2 * r * stride + 2 * c
            a = src
            b = src + 1
            lo = src + stride
            lr = lo + 1

            dst_ll = r * stride + c
            dst_hl = dst_ll + hw
            dst_lh = dst_ll + hh * stride
            dst_hh = dst_lh + hw

            rll = r * w + c
            rhl = rll + hw
            rlh = rll + hh * w
            rhh = rlh + hw
            si = 2 * r * w + 2 * c

            if inverse:
                s00 = region[rll]
                s10 = region[rhl]
                s01 = region[rlh]
                s11 = region[rhh]
                data[a] = (s00 + s10 + s01 + s11) * 0.5
                data[b] = (s00 + s10 - s01 - s11) * 0.5
                data[lo] = (s00 - s10 + s01 - s11) * 0.5
                data[lr] = (s00 - s10 - s01 + s11) * 0.5
            else:
                x0 = region[si]
                x1 = region[si + 1]
                x2 = region[si + w]
                x3 = region[si + w + 1]
                data[dst_ll] = (x0 + x1 + x2 + x3) * 0.5
                data[dst_hl] = (x0 + x1 - x2 - x3) * 0.5
                data[dst_lh] = (x0 - x1 + x2 - x3) * 0.5
                data[dst_hh] = (x0 - x1 - x2 + x3) * 0.5


def haar2d(data: list[float], width: int, height: int,
           levels: int = 1) -> list[float]:
    if len(data) != width * height:
        raise ValueError("data size does not match dimensions")
    if levels < 0 or width % (1 << levels) or height % (1 << levels):
        raise ValueError("dimensions must be divisible by 2^levels")
    out = [float(x) for x in data]
    w, h = width, height
    for _ in range(levels):
        _haar_region(out, width, w, h, False)
        w >>= 1
        h >>= 1
    return out


def ihaar2d(coeffs: list[float], width: int, height: int,
            levels: int = 1) -> list[float]:
    if len(coeffs) != width * height:
        raise ValueError("data size does not match dimensions")
    if levels < 0 or width % (1 << levels) or height % (1 << levels):
        raise ValueError("dimensions must be divisible by 2^levels")
    out = [float(x) for x in coeffs]
    if levels == 0:
        return out
    w = width >> (levels - 1)
    h = height >> (levels - 1)
    for _ in range(levels):
        _haar_region(out, width, w, h, True)
        w <<= 1
        h <<= 1
    return out


def _mdct_tables(m: int) -> tuple[list[float], tuple[tuple[float, ...], ...]]:
    got = _MDCT_CACHE.get(m)
    if got is not None:
        return got
    win = [math.sin(math.pi * (n + 0.5) / (2 * m)) for n in range(2 * m)]
    cos = tuple(
        tuple(math.cos(math.pi * (n + 0.5 + m / 2.0) * (k + 0.5) / m)
              for n in range(2 * m))
        for k in range(m)
    )
    got = (win, cos)
    _MDCT_CACHE[m] = got
    return got


def mdct(samples: list[float]) -> list[float]:
    length = len(samples)
    if length == 0 or (length & 1):
        raise ValueError("mdct needs an even number of samples")
    m = length >> 1
    win, cos = _mdct_tables(m)
    return [sum(samples[n] * win[n] * cos[k][n] for n in range(length))
            for k in range(m)]


def imdct(coeffs: list[float]) -> list[float]:
    m = len(coeffs)
    if m == 0:
        return []
    win, cos = _mdct_tables(m)
    scale = 2.0 / m
    out = []
    for n in range(2 * m):
        s = 0.0
        for k in range(m):
            s += coeffs[k] * cos[k][n]
        out.append(scale * win[n] * s)
    return out


def overlap_add(tail: list[float], coeffs: list[float]) -> tuple[list[float], list[float]]:
    m = len(coeffs)
    if len(tail) != m:
        raise ValueError("tail length must match mdct length")
    y = imdct(coeffs)
    out = [tail[i] + y[i] for i in range(m)]
    return out, y[m:]
