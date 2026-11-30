from core.bitstream import BitReader, BitWriter
from core.formats import read_wav, write_wav
from core.huffman import HuffmanTable, build_huffman, canonical_codes
from core.transforms import imdct, mdct, overlap_add

MAGIC = b"AM01"


def _round_int(value: float) -> int:
    return int(value + 0.5) if value >= 0 else int(value - 0.5)


def _fold(value: int) -> int:
    return 2 * value if value >= 0 else -2 * value - 1


def _unfold(value: int) -> int:
    return value >> 1 if value % 2 == 0 else -(value >> 1) - 1


def _step_x100(quality: int) -> int:
    if quality < 1 or quality > 100:
        raise ValueError("quality out of range")
    return max(20, (100 - quality) * 10)


def _frames(samples: list[int], m: int) -> list[list[float]]:
    n = len(samples)
    if n == 0:
        return []
    x = [sample / 32768.0 for sample in samples]
    pre = [x[min(m - 1 - i, n - 1)] for i in range(m)]
    pre += [x[min(i, n - 1)] for i in range(m)]
    frames = [pre]

    for start in range(0, n + m, m):
        block = x[start:start + 2 * m]
        block += [0.0] * (2 * m - len(block))
        frames.append(block)
    return frames


def _write_lengths(out: bytearray, lengths: dict[int, int]) -> None:
    out.extend(len(lengths).to_bytes(2, "big"))
    for sym in sorted(lengths):
        out.extend(sym.to_bytes(2, "big"))
        out.append(lengths[sym])


def _read_lengths(block: bytes, pos: int) -> tuple[dict[int, int], int]:
    if pos + 2 > len(block):
        raise ValueError("truncated huffman header")
    count = int.from_bytes(block[pos:pos + 2], "big")
    pos += 2
    lengths: dict[int, int] = {}
    for _ in range(count):
        if pos + 3 > len(block):
            raise ValueError("truncated huffman header")
        sym = int.from_bytes(block[pos:pos + 2], "big")
        lengths[sym] = block[pos + 2]
        pos += 3
    return lengths, pos


def encode(wav: bytes, quality: int = 75, m: int = 64) -> bytes:
    channels, rate, samples = read_wav(wav)
    if m < 2 or (m & 1):
        raise ValueError("mdct half-size must be even")

    count = len(samples) // channels
    step_x100 = _step_x100(quality)
    step = step_x100 / 100.0

    all_frames = []
    freq: dict[int, int] = {}
    for ch in range(channels):
        channel_samples = samples[ch::channels]
        frames = []
        for block in _frames(channel_samples, m):
            quantized = [_round_int(value / step) for value in mdct(block)]
            frames.append(quantized)
            for value in quantized:
                sym = _fold(value)
                freq[sym] = freq.get(sym, 0) + 1
        all_frames.append(frames)

    table = build_huffman(freq)
    nframes = len(all_frames[0]) if all_frames else 0

    out = bytearray(MAGIC)
    out.append(channels)
    out.extend(rate.to_bytes(4, "big"))
    out.extend(count.to_bytes(4, "big"))
    out.extend(m.to_bytes(2, "big"))
    out.extend(step_x100.to_bytes(4, "big"))
    out.extend(nframes.to_bytes(4, "big"))
    _write_lengths(out, table.lengths())

    writer = BitWriter()
    for frames in all_frames:
        for values in frames:
            for value in values:
                table.write(writer, _fold(value))
    out.extend(writer.getvalue())
    return bytes(out)


def decode(block: bytes) -> bytes:
    if len(block) < 23 or block[:4] != MAGIC:
        raise ValueError("invalid am01 block")

    pos = 4
    channels = block[pos]
    pos += 1
    rate = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    count = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    m = int.from_bytes(block[pos:pos + 2], "big")
    pos += 2
    step_x100 = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    nframes = int.from_bytes(block[pos:pos + 4], "big")
    pos += 4
    if channels == 0 or m < 2 or (m & 1) or step_x100 <= 0:
        raise ValueError("invalid mdct parameters")

    lengths, pos = _read_lengths(block, pos)
    table = HuffmanTable(canonical_codes(lengths))
    reader = BitReader(block[pos:])
    step = step_x100 / 100.0

    decoded_channels = []
    for _ in range(channels):
        frames = []
        for _ in range(nframes):
            values = [_unfold(table.read(reader)) for _ in range(m)]
            frames.append([value * step for value in values])

        if not frames:
            channel_out = []
        else:
            first = imdct(frames[0])
            tail = first[m:]
            channel_out = []
            for coefficients in frames[1:]:
                piece, tail = overlap_add(tail, coefficients)
                channel_out.extend(piece)
            channel_out = channel_out[:count]
        decoded_channels.append(channel_out)

    samples = [0] * (count * channels)
    for ch, values in enumerate(decoded_channels):
        samples[ch::channels] = [_clamp_sample(v) for v in values]
    return write_wav(channels, rate, samples)


def _clamp_sample(value: float) -> int:
    v = _round_int(value * 32768.0)
    if v < -32768:
        return -32768
    if v > 32767:
        return 32767
    return v
