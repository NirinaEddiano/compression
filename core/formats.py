import os

_WS = b" \t\r\n"


def read_ppm(data: bytes) -> tuple[int, int, bytes]:
    if data[:2] != b"P6":
        raise ValueError("not a binary ppm file")
    pos = 2

    def next_token() -> bytes:
        nonlocal pos
        while pos < len(data):
            c = data[pos:pos + 1]
            if c in _WS:
                pos += 1
                continue
            if c == b"#":
                while pos < len(data) and data[pos] not in b"\r\n":
                    pos += 1
                continue
            start = pos
            while pos < len(data) and data[pos] not in _WS:
                pos += 1
            return data[start:pos]
        raise ValueError("truncated ppm header")

    width = int(next_token())
    height = int(next_token())
    maxval = int(next_token())
    if width <= 0 or height <= 0 or maxval != 255:
        raise ValueError("unsupported ppm header")
    if pos >= len(data) or data[pos] not in _WS:
        raise ValueError("invalid ppm separator")
    pos += 1

    pixels = data[pos:]
    if len(pixels) != width * height * 3:
        raise ValueError("ppm size mismatch")
    return width, height, pixels


def read_image(data: bytes) -> tuple[int, int, bytes]:
    """Lit PPM P6, PNG, JPEG séquentiel/progressif, BMP ou GIF -> (W, H, RGB)."""
    if data[:2] == b"P6":
        return read_ppm(data)
    if data[:6] in (b"GIF87a", b"GIF89a"):
        from .gif_io import decode as decode_gif
        return decode_gif(data)
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        from .png import read_png
        return read_png(data)
    if data[:2] == b"\xff\xd8":
        from .jpeg_io import decode as decode_jpeg
        return decode_jpeg(data)
    if data[:2] == b"BM":
        from .bmp_io import decode as decode_bmp
        return decode_bmp(data)
    raise ValueError("image : choisis .ppm P6, .png, .jpg (séquentiel ou progressif), .bmp ou .gif")


def write_ppm(width: int, height: int, pixels: bytes) -> bytes:
    if len(pixels) != width * height * 3:
        raise ValueError("ppm size mismatch")
    return f"P6\n{width} {height}\n255\n".encode() + pixels


def read_wav(data: bytes) -> tuple[int, int, list[int]]:
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise ValueError("not a riff wave file")

    pos = 12
    fmt = None
    payload = None
    while pos + 8 <= len(data):
        kind = data[pos:pos + 4]
        size = int.from_bytes(data[pos + 4:pos + 8], "little")
        start = pos + 8
        end = start + size
        if end > len(data):
            raise ValueError("truncated wave chunk")
        chunk = data[start:end]
        if kind == b"fmt ":
            fmt = chunk
        elif kind == b"data":
            payload = chunk
        pos = end + (size & 1)

    if fmt is None or len(fmt) < 16 or payload is None:
        raise ValueError("missing wave chunks")
    audio = int.from_bytes(fmt[0:2], "little")
    channels = int.from_bytes(fmt[2:4], "little")
    rate = int.from_bytes(fmt[4:8], "little")
    bits = int.from_bytes(fmt[14:16], "little")
    if audio == 0xFFFE and len(fmt) >= 26:
        audio = int.from_bytes(fmt[24:26], "little")
    if audio != 1 or bits not in (8, 16, 24, 32) or channels <= 0 or rate <= 0:
        raise ValueError("unsupported wave format")
    step = bits // 8
    block = channels * step
    if len(payload) % block:
        raise ValueError("wave size mismatch")

    samples = []
    for pos in range(0, len(payload), block):
        for chan in range(channels):
            raw = payload[pos + chan * step:pos + (chan + 1) * step]
            if bits == 8:
                value = (raw[0] - 128) * 256
            elif bits == 16:
                value = int.from_bytes(raw, "little", signed=True)
            elif bits == 24:
                value = int.from_bytes(raw, "little", signed=True) >> 8
            else:
                value = int.from_bytes(raw, "little", signed=True) >> 16
            samples.append(max(-32768, min(32767, value)))
    return channels, rate, samples


def write_wav(channels: int, rate: int, samples: list[int]) -> bytes:
    if channels <= 0 or rate <= 0 or len(samples) % channels:
        raise ValueError("invalid wave parameters")

    pcm = bytearray()
    for sample in samples:
        if sample < -32768 or sample > 32767:
            raise ValueError("sample out of range")
        pcm.extend(sample.to_bytes(2, "little", signed=True))

    fmt = bytearray(16)
    fmt[0:2] = (1).to_bytes(2, "little")
    fmt[2:4] = channels.to_bytes(2, "little")
    fmt[4:8] = rate.to_bytes(4, "little")
    fmt[8:12] = (rate * channels * 2).to_bytes(4, "little")
    fmt[12:14] = (channels * 2).to_bytes(2, "little")
    fmt[14:16] = (16).to_bytes(2, "little")

    total = 36 + len(pcm) + (len(pcm) & 1)
    out = bytearray(b"RIFF")
    out.extend(total.to_bytes(4, "little"))
    out.extend(b"WAVE")
    out.extend(b"fmt ")
    out.extend((16).to_bytes(4, "little"))
    out.extend(fmt)
    out.extend(b"data")
    out.extend(len(pcm).to_bytes(4, "little"))
    out.extend(pcm)
    if len(pcm) & 1:
        out.append(0)
    return bytes(out)


def read_frame_folder(path: str) -> list[bytes]:
    names = sorted(name for name in os.listdir(path)
                   if name.lower().endswith((".ppm", ".png", ".jpg", ".jpeg", ".bmp", ".gif")))
    frames = []
    for name in names:
        with open(os.path.join(path, name), "rb") as handle:
            data = handle.read()
        if not data.startswith(b"P6"):
            width, height, pixels = read_image(data)
            data = write_ppm(width, height, pixels)
        frames.append(data)
    return frames


def write_frame_folder(path: str, frames: list[bytes]) -> None:
    os.makedirs(path, exist_ok=True)
    for idx, frame in enumerate(frames):
        with open(os.path.join(path, f"frame_{idx:04d}.ppm"), "wb") as handle:
            handle.write(frame)
