LIT = 0
MATCH = 1


def _key(data: bytes, pos: int) -> int:
    return (data[pos] << 16) | (data[pos + 1] << 8) | data[pos + 2]


def encode(data: bytes, window_size: int = 32768, min_match: int = 3,
           max_match: int = 258, max_chain: int = 16) -> list[tuple]:
    n = len(data)
    if n == 0:
        return []
    if min_match < 3 or max_match < min_match or max_chain < 1:
        raise ValueError("invalid lz77 parameters")

    head: dict[int, int] = {}
    prev = [-1] * n
    tokens: list[tuple] = []
    i = 0

    while i < n:
        best_len = 0
        best_dist = 0

        if i + min_match <= n:
            key = _key(data, i)
            limit = min(max_match, n - i)
            target = data[i:i + limit]
            cand = head.get(key, -1)
            steps = 0

            while cand >= 0 and i - cand <= window_size and steps < max_chain:
                length = 0
                while length < limit and data[cand + length] == data[i + length]:
                    length += 1
                dist = i - cand
                if length >= min_match and (length > best_len or
                                            (length == best_len and
                                             (best_dist == 0 or dist < best_dist))):
                    best_len = length
                    best_dist = dist
                cand = prev[cand]
                steps += 1

            prev[i] = head.get(key, -1)
            head[key] = i

        if best_len >= min_match:
            tokens.append((MATCH, best_len, best_dist))
            end = i + best_len
            p = i + 1
            while p < end and p + min_match <= n:
                k = _key(data, p)
                prev[p] = head.get(k, -1)
                head[k] = p
                p += 1
            i = end
        else:
            tokens.append((LIT, data[i]))
            i += 1

    return tokens


def decode(tokens: list[tuple]) -> bytes:
    out = bytearray()
    for tok in tokens:
        if tok[0] == LIT:
            out.append(tok[1])
        elif tok[0] == MATCH:
            _, length, distance = tok
            if distance <= 0 or distance > len(out):
                raise ValueError("invalid match distance")
            src = len(out) - distance
            for _ in range(length):
                out.append(out[src])
                src += 1
        else:
            raise ValueError("invalid token")
    return bytes(out)
