import math
import os
import sys
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(_ROOT, "codecs"))

from analysis.metrics import entropy, psnr, ratio, saved, sha256, snr
from audio_adpcm import decode as adpcm_decode
from audio_adpcm import encode as adpcm_encode
from audio_mdct import decode as mdct_decode
from audio_mdct import encode as mdct_encode
from core.formats import read_ppm, read_wav, write_ppm, write_wav
from image_dct import decode as dct_decode
from image_dct import encode as dct_encode
from image_png8 import decode as png_decode
from image_png8 import encode as png_encode
from text_brotli import decode as brotli_decode
from text_brotli import encode as brotli_encode
from text_bzip2 import decode as bzip2_decode
from text_bzip2 import encode as bzip2_encode
from text_deflate import decode as deflate_decode
from text_deflate import encode as deflate_encode
from text_lz4 import decode as lz4_decode
from text_lz4 import encode as lz4_encode
from text_lzma import decode as lzma_decode
from text_lzma import encode as lzma_encode
from video_ip import decode as video_decode
from video_ip import encode as video_encode


def _text() -> bytes:
    return b"the quick brown fox jumps over the lazy dog " * 40


def _image() -> bytes:
    w = h = 64
    palette = [(i * 16, (i * 7) % 256, 255 - i * 16) for i in range(16)]
    pixels = bytearray()
    for y in range(h):
        for x in range(w):
            pixels.extend(palette[(x // 8 + y // 8) % 16])
    return write_ppm(w, h, bytes(pixels))


def _audio() -> bytes:
    samples = [int(12000 * math.sin(2 * math.pi * 220 * i / 8000))
               for i in range(4000)]
    return write_wav(1, 8000, samples)


def _video() -> list[bytes]:
    frames = []
    for idx in range(8):
        x0 = 4 + idx * 2
        pixels = bytearray()
        for y in range(64):
            for x in range(64):
                if x0 <= x < x0 + 16 and x0 <= y < x0 + 16:
                    pixels.extend((230, 40, 40))
                else:
                    pixels.extend((x * 3, y * 3, 120))
        frames.append(write_ppm(64, 64, bytes(pixels)))
    return frames


def _row(name, family, original, packed, t_enc, t_dec, quality):
    return {
        "name": name,
        "family": family,
        "original": original,
        "compressed": len(packed),
        "ratio": ratio(original, len(packed)),
        "saved": saved(original, len(packed)),
        "entropy": entropy(packed[:4096]),
        "encode_s": t_enc,
        "decode_s": t_dec,
        "encode_mbs": original / t_enc / 1_000_000 if t_enc > 0 else float("inf"),
        "decode_mbs": original / t_dec / 1_000_000 if t_dec > 0 else float("inf"),
        "quality": quality,
    }


def run_all() -> list[dict]:
    rows = []

    text = _text()
    for name, enc, dec in (("lz4", lz4_encode, lz4_decode),
                           ("bzip2", bzip2_encode, bzip2_decode),
                           ("deflate", deflate_encode, deflate_decode),
                           ("brotli", brotli_encode, brotli_decode),
                           ("lzma", lzma_encode, lzma_decode)):
        t0 = time.perf_counter()
        packed = enc(text)
        t1 = time.perf_counter()
        assert sha256(dec(packed)) == sha256(text)
        t2 = time.perf_counter()
        rows.append(_row(name, "text", len(text), packed,
                         t1 - t0, t2 - t1, "exact"))

    image = _image()
    for name, enc, dec in (("png8", png_encode, png_decode),
                           ("dct", dct_encode, dct_decode)):
        t0 = time.perf_counter()
        packed = enc(image)
        t1 = time.perf_counter()
        rebuilt = dec(packed)
        t2 = time.perf_counter()
        _, _, a = read_ppm(image)
        _, _, b = read_ppm(rebuilt)
        value = psnr(a, b)
        quality = "exact" if value == float("inf") else f"{value:.1f} dB"
        rows.append(_row(name, "image", len(image), packed,
                         t1 - t0, t2 - t1, quality))

    audio = _audio()
    _, _, original_samples = read_wav(audio)
    for name, enc, dec, q in (("adpcm", adpcm_encode, adpcm_decode, None),
                              ("mdct", mdct_encode, mdct_decode, 90)):
        t0 = time.perf_counter()
        packed = enc(audio) if q is None else enc(audio, quality=q)
        t1 = time.perf_counter()
        _, _, rebuilt = read_wav(dec(packed))
        t2 = time.perf_counter()
        value = snr(original_samples, rebuilt)
        quality = "exact" if value == float("inf") else f"{value:.1f} dB"
        rows.append(_row(name, "audio", len(audio), packed,
                         t1 - t0, t2 - t1, quality))

    frames = _video()
    original_size = sum(len(f) for f in frames)
    t0 = time.perf_counter()
    packed = video_encode(frames, quality=85, gop=8)
    t1 = time.perf_counter()
    rebuilt = video_decode(packed)
    t2 = time.perf_counter()
    values = []
    for src, got in zip(frames, rebuilt):
        _, _, a = read_ppm(src)
        _, _, b = read_ppm(got)
        values.append(psnr(a, b))
    quality = (f"{min(values):.1f} dB min" if values else "n/a")
    rows.append(_row("video_i_p", "video", original_size, packed,
                     t1 - t0, t2 - t1, quality))

    return rows


def format_table(rows: list[dict]) -> str:
    head = (f"{'codec':<10} {'family':<7} {'orig':>7} {'packed':>7} "
            f"{'ratio':>6} {'saved%':>6} {'H':>5} {'enc_ms':>7} {'dec_ms':>7} "
            f"{'enc_MB/s':>8} {'dec_MB/s':>8} {'quality':>12}")
    lines = [head, "-" * len(head)]
    for row in rows:
        lines.append(
            f"{row['name']:<10} {row['family']:<7} {row['original']:>7} "
            f"{row['compressed']:>7} {row['ratio']:>6.2f} {row['saved']:>6.1f} "
            f"{row['entropy']:>5.2f} {row['encode_s'] * 1000:>7.2f} "
            f"{row['decode_s'] * 1000:>7.2f} {row['encode_mbs']:>8.2f} "
            f"{row['decode_mbs']:>8.2f} {row['quality']:>12}"
        )
    return "\n".join(lines)
