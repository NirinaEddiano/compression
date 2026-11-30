MAX_DISTANCE = 65535
MIN_MATCH = 4
MAX_CHAIN = 8


def _key(data: bytes, pos: int) -> int:
    return ((data[pos] << 24) | (data[pos + 1] << 16) |
            (data[pos + 2] << 8) | data[pos + 3])


def _write_ext(out: bytearray, value: int) -> None:
    while value >= 255:
        out.append(255)
        value -= 255
    out.append(value)


def _write_sequence(out: bytearray, literals: bytes, match_len: int,
                    distance: int) -> None:
    lit_len = len(literals)
    short = match_len - MIN_MATCH if match_len else 0
    token = (min(lit_len, 15) << 4) | min(short, 15)
    out.append(token)

    if lit_len >= 15:
        _write_ext(out, lit_len - 15)
    out.extend(literals)

    if match_len:
        out.append(distance & 0xFF)
        out.append((distance >> 8) & 0xFF)
        if short >= 15:
            _write_ext(out, short - 15)


def encode(data: bytes) -> bytes:
    n = len(data)
    if n == 0:
        return b""

    head: dict[int, int] = {}
    prev = [-1] * n
    out = bytearray()
    anchor = 0
    i = 0

    while i + MIN_MATCH <= n - 5:
        key = _key(data, i)
        cand = head.get(key, -1)
        prev[i] = cand
        head[key] = i

        best_len = 0
        best_dist = 0
        limit = n - 5 - i
        steps = 0

        while cand >= 0 and i - cand <= MAX_DISTANCE and steps < MAX_CHAIN:
            length = MIN_MATCH
            while length < limit and data[cand + length] == data[i + length]:
                length += 1
            dist = i - cand
            if length >= MIN_MATCH and (length > best_len or
                                        (length == best_len and
                                         (best_dist == 0 or dist < best_dist))):
                best_len = length
                best_dist = dist
            cand = prev[cand]
            steps += 1

        if best_len >= MIN_MATCH:
            _write_sequence(out, data[anchor:i], best_len, best_dist)
            end = i + best_len
            p = i + 1
            while p < end and p + MIN_MATCH <= n - 5:
                k = _key(data, p)
                prev[p] = head.get(k, -1)
                head[k] = p
                p += 1
            i = end
            anchor = i
        else:
            i += 1

    _write_sequence(out, data[anchor:], 0, 0)
    return bytes(out)


def _read_ext(block: bytes, pos: int, base: int) -> tuple[int, int]:
    value = base
    while True:
        if pos >= len(block):
            raise ValueError("truncated lz4 block")
        b = block[pos]
        pos += 1
        value += b
        if b != 255:
            return value, pos


def decode(block: bytes) -> bytes:
    n = len(block)
    out = bytearray()
    pos = 0

    while pos < n:
        token = block[pos]
        pos += 1

        lit_len = token >> 4
        if lit_len == 15:
            lit_len, pos = _read_ext(block, pos, 15)
        if pos + lit_len > n:
            raise ValueError("truncated literals")
        out.extend(block[pos:pos + lit_len])
        pos += lit_len

        if pos >= n:
            break
        if pos + 2 > n:
            raise ValueError("truncated offset")
        distance = block[pos] | (block[pos + 1] << 8)
        pos += 2
        if distance == 0 or distance > len(out):
            raise ValueError("invalid lz4 distance")

        match_len = token & 0x0F
        if match_len == 15:
            match_len, pos = _read_ext(block, pos, 15)
        match_len += MIN_MATCH

        src = len(out) - distance
        for _ in range(match_len):
            out.append(out[src])
            src += 1

    return bytes(out)
