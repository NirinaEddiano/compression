from core.formats import read_wav, write_wav

MAGIC = b"AD01"

_STEP = (
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17,
    19, 21, 23, 25, 28, 31, 34, 37, 41, 45,
    50, 55, 60, 66, 73, 80, 88, 97, 107, 118,
    130, 143, 157, 173, 190, 209, 230, 253, 279, 307,
    337, 371, 408, 449, 494, 544, 598, 658, 724, 796,
    876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066,
    2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358,
    5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635, 13899,
    15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767,
)
_INDEX = (-1, -1, -1, -1, 2, 4, 6, 8)


def _clamp(value: int) -> int:
    if value < -32768:
        return -32768
    if value > 32767:
        return 32767
    return value


def _delta(code: int, step: int) -> int:
    value = step >> 3
    if code & 1:
        value += step >> 2
    if code & 2:
        value += step >> 1
    if code & 4:
        value += step
    return value


def _encode_channel(samples: list[int]) -> tuple[int, int, bytes]:
    if not samples:
        return 0, 0, b""

    predictor = samples[0]
    index = 0
    start_index = index
    codes = []

    for sample in samples[1:]:
        diff = sample - predictor
        step = _STEP[index]
        diff_abs = abs(diff)
        code = 0
        if diff_abs >= step:
            code |= 4
            diff_abs -= step
        if diff_abs >= step >> 1:
            code |= 2
            diff_abs -= step >> 1
        if diff_abs >= step >> 2:
            code |= 1
        if diff < 0:
            code |= 8

        delta = _delta(code, step)
        predictor = _clamp(predictor - delta if code & 8 else predictor + delta)
        index = min(88, max(0, index + _INDEX[code & 7]))
        codes.append(code)

    packed = bytearray()
    for i, code in enumerate(codes):
        if i & 1:
            packed[-1] |= (code & 0x0F) << 4
        else:
            packed.append(code & 0x0F)
    return samples[0], start_index, bytes(packed)


def _decode_channel(predictor: int, index: int, payload: bytes,
                    count: int) -> list[int]:
    if count <= 0:
        return []
    if len(payload) < (count >> 1):
        raise ValueError("truncated adpcm payload")

    out = [predictor]
    for i in range(1, count):
        byte = payload[(i - 1) >> 1]
        code = byte & 0x0F if ((i - 1) & 1) == 0 else byte >> 4
        step = _STEP[index]
        delta = _delta(code, step)
        predictor = _clamp(predictor - delta if code & 8 else predictor + delta)
        index = min(88, max(0, index + _INDEX[code & 7]))
        out.append(predictor)
    return out


def encode(wav: bytes) -> bytes:
    channels, rate, samples = read_wav(wav)
    n = len(samples) // channels
    states = []
    payloads = []

    for ch in range(channels):
        predictor, index, packed = _encode_channel(samples[ch::channels])
        states.append((predictor, index))
        payloads.append(packed)

    out = bytearray(MAGIC)
    out.append(channels)
    out.extend(rate.to_bytes(4, "big"))
    out.extend(n.to_bytes(4, "big"))
    for predictor, index in states:
        out.extend(predictor.to_bytes(2, "big", signed=True))
        out.append(index)
    for packed in payloads:
        out.extend(len(packed).to_bytes(4, "big"))
        out.extend(packed)
    return bytes(out)


def decode(block: bytes) -> bytes:
    if len(block) < 10 or block[:4] != MAGIC:
        raise ValueError("invalid ad01 block")

    pos = 4
    channels = block[pos]
    pos += 1
    rate = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    count = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    if channels == 0:
        raise ValueError("invalid channel count")

    states = []
    for _ in range(channels):
        if pos + 3 > len(block):
            raise ValueError("truncated adpcm state")
        predictor = int.from_bytes(block[pos:pos + 2], "big", signed=True)
        index = block[pos + 2]
        pos += 3
        if index >= len(_STEP):
            raise ValueError("invalid step index")
        states.append((predictor, index))

    decoded = []
    for predictor, index in states:
        if pos + 4 > len(block):
            raise ValueError("truncated adpcm payload")
        length = int.from_bytes(block[pos:pos + 4], "big")
        pos += 4
        if pos + length > len(block):
            raise ValueError("truncated adpcm payload")
        decoded.append(_decode_channel(predictor, index, block[pos:pos + length], count))
        pos += length

    samples = [0] * (count * channels)
    for ch, values in enumerate(decoded):
        samples[ch::channels] = values[:count]
    return write_wav(channels, rate, samples)
