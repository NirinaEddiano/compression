import base64
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "codecs"))

from core.bmp_io import bmp_info, decode as bmp_decode, write_bmp
from core.formats import read_frame_folder, read_image, read_wav
from core.gif_io import decode as gif_decode, decode_frames as gif_frames, gif_info
import core.jpeg_io as jpeg_module
from core.jpeg_io import decode as jpeg_decode, jpeg_info
from core.media_probe import describe, probe
from core.png import write_png
from image_dct import decode as dct_decode
from image_dct import encode as dct_encode
from image_png8 import decode as png8_decode
from image_png8 import encode as png8_encode

# JPEG baseline 8x8 gris, généré par notre propre encodeur de test.
TINY_JPEG = base64.b64decode(
    "/9j/2wBDABAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQ"
    "EBAQEBAQEBAQEBAQEBD/wAALCAAIAAgBAREA/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcI"
    "CQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAk"
    "M2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqD"
    "hIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl"
    "5ufo6erx8vP09fb3+Pn6/9oACAEBAAA/ANCg/9k="
)


def _jpeg_segment(marker: int, payload: bytes) -> bytes:
    return bytes((0xFF, marker)) + (len(payload) + 2).to_bytes(2, "big") + payload


def _progressive_header(width: int, height: int) -> bytes:
    """En-tête SOF2 seul : suffit pour reproduire le cas 1200x1600 de l'IHM."""
    sof = b"\x08" + height.to_bytes(2, "big") + width.to_bytes(2, "big")
    sof += b"\x01\x01\x11\x00"
    sos = b"\x01\x01\x00\x00\x00\x00"
    return (b"\xff\xd8" + _jpeg_segment(0xC2, sof) +
            _jpeg_segment(0xDA, sos) + b"\xff\xd9")


def _progressive_jpeg() -> bytes:
    """JPEG progressif 8x8 gris : DC, AC first (Al=1) puis AC refine."""
    dc_counts = bytes((1,) + (0,) * 15)
    ac_counts = bytes((2,) + (0,) * 15)
    dqt = _jpeg_segment(0xDB, b"\x00" + bytes([1] * 64))
    sof = b"\x08" + (8).to_bytes(2, "big") + (8).to_bytes(2, "big")
    sof += b"\x01\x01\x11\x00"

    def scan(ss: int, se: int, ah: int, al: int, entropy: bytes) -> bytes:
        sos = b"\x01\x01\x00" + bytes((ss, se, (ah << 4) | al))
        return _jpeg_segment(0xDA, sos) + entropy

    return (b"\xff\xd8" + dqt + _jpeg_segment(0xC2, sof) +
            _jpeg_segment(0xC4, b"\x00" + dc_counts + b"\x00") +
            _jpeg_segment(0xC4, b"\x10" + ac_counts + b"\x00\x01") +
            scan(0, 0, 0, 0, b"\x7f") +      # DC = 0
            scan(1, 1, 0, 1, b"\xbf") +      # AC[1] = -2
            scan(1, 1, 1, 0, b"\x7f") +      # raffinement : AC[1] = -3
            b"\xff\xd9")


PROGRESSIVE_JPEG = _progressive_jpeg()
BIG_PROGRESSIVE_HEADER = _progressive_header(1200, 1600)


def _progressive_zrl_jpeg() -> bytes:
    """8x8 progressif : un ZRL en raffinement AC (bug historique des pixels)."""
    dqt = _jpeg_segment(0xDB, b"\x00" + bytes([1] * 64))
    sof = b"\x08" + (8).to_bytes(2, "big") + (8).to_bytes(2, "big")
    sof += b"\x01\x01\x11\x00"
    dc_counts = bytes((1,) + (0,) * 15)
    ac_counts = bytes((1, 2) + (0,) * 14)

    def scan(ss: int, se: int, ah: int, al: int, entropy: bytes) -> bytes:
        sos = b"\x01\x01\x00" + bytes((ss, se, (ah << 4) | al))
        return _jpeg_segment(0xDA, sos) + entropy

    return (b"\xff\xd8" + dqt + _jpeg_segment(0xC2, sof) +
            _jpeg_segment(0xC4, b"\x00" + dc_counts + b"\x00") +
            _jpeg_segment(0xC4, b"\x10" + ac_counts + b"\x00\x01\xF0") +
            scan(0, 0, 0, 0, b"\x7F") +
            scan(1, 63, 0, 1, b"\xBD\x7F") +
            scan(1, 63, 1, 0, b"\xF6\xFF\x00") +
            b"\xff\xd9")


ZRL_PROGRESSIVE_JPEG = _progressive_zrl_jpeg()

# Progressif 17x17, 3 composantes (Y 2x2) : le scan AC non entrelacé code
# 3x3 blocs, pas la grille MCU 4x4. Ce cas a révélé un débordement de flux
# sur un vrai JPEG progressif IJG (227x149).
MCU_PROGRESSIVE_JPEG = base64.b64decode(
    "/9j/2wCEAAEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAf/CABEIABEAEQMBIgACEQEDEQH/xAAUAAEAAAAAAAAAAAAAAAAAAAAA/8QAFRACAAAAAAAAAAAAAAAAAAAABwD/2gAMAwEAAgADAAAAAAAAAP/aAAgBAQABPwB/v9/v9/v9/v8Af4D/2gAIAQIAAT8A8P/aAAgBAwABPwDw/9k="
)

# GIF 2x1 : rouge puis noir. Flux LZW minimal : clear(4), 0, 1, end(5).
TINY_GIF = (
    b"GIF89a"
    + (2).to_bytes(2, "little") + (1).to_bytes(2, "little")
    + b"\x80\x00\x00"
    + b"\xff\x00\x00\x00\x00\x00"
    + b"\x2c" + bytes(4) + (2).to_bytes(2, "little") + (1).to_bytes(2, "little") + b"\x00"
    + b"\x02" + b"\x02" + b"\x44\x0a" + b"\x00"
    + b"\x3b"
)


def _wav(bits: int, data: bytes, channels: int = 1) -> bytes:
    step = bits // 8
    block = channels * step
    fmt = bytearray(16)
    fmt[0:2] = (1).to_bytes(2, "little")
    fmt[2:4] = channels.to_bytes(2, "little")
    fmt[4:8] = (8000).to_bytes(4, "little")
    fmt[8:12] = (8000 * block).to_bytes(4, "little")
    fmt[12:14] = block.to_bytes(2, "little")
    fmt[14:16] = bits.to_bytes(2, "little")
    out = bytearray(b"RIFF")
    out.extend((36 + len(data)).to_bytes(4, "little"))
    out.extend(b"WAVEfmt ")
    out.extend((16).to_bytes(4, "little"))
    out.extend(fmt)
    out.extend(b"data")
    out.extend(len(data).to_bytes(4, "little"))
    out.extend(data)
    return bytes(out)


def run() -> None:
    assert jpeg_info(TINY_JPEG) == {
        "width": 8, "height": 8, "components": 1, "progressive": False
    }
    width, height, pixels = jpeg_decode(TINY_JPEG)
    assert (width, height) == (8, 8)
    assert set(pixels) == {160}
    assert read_image(TINY_JPEG) == (8, 8, pixels)
    assert probe(TINY_JPEG)["name"] == "JPEG"
    assert "décodable" in describe(TINY_JPEG)

    # JPEG progressif : l'ancien message d'erreur disait "binaire conseillé".
    assert jpeg_info(PROGRESSIVE_JPEG) == {
        "width": 8, "height": 8, "components": 1, "progressive": True
    }
    p_width, p_height, p_pixels = jpeg_decode(PROGRESSIVE_JPEG)
    assert (p_width, p_height) == (8, 8)
    assert len(p_pixels) == 8 * 8 * 3
    assert len(set(p_pixels)) > 1  # le raffinement AC a bien modifié l'image
    assert read_image(PROGRESSIVE_JPEG) == (p_width, p_height, p_pixels)
    assert probe(PROGRESSIVE_JPEG)["raw"] is True
    assert "progressif" in describe(PROGRESSIVE_JPEG)
    assert "décodable en données brutes" in describe(PROGRESSIVE_JPEG)

    # ZRL en raffinement : sans l'increment de k, un coefficient fantome
    # apparaissait en zigzag 17 au lieu du seul zigzag 19.
    coefficients = []
    original_scan = jpeg_module._decode_scan

    def watch(scan, components, data):
        original_scan(scan, components, data)
        block = components[0]["coefs"][0]
        coefficients.append([(k, block[jpeg_module._ZIGZAG[k]])
                             for k in range(64) if block[jpeg_module._ZIGZAG[k]]])

    jpeg_module._decode_scan = watch
    try:
        jpeg_decode(ZRL_PROGRESSIVE_JPEG)
    finally:
        jpeg_module._decode_scan = original_scan
    assert coefficients[-1] == [(1, 3), (18, 3), (19, 1)]

    # Cas exact signalé : 1200x1600 progressif accepté par la validation IHM.
    big = jpeg_info(BIG_PROGRESSIVE_HEADER)
    assert (big["width"], big["height"], big["progressive"]) == (1200, 1600, True)
    assert probe(BIG_PROGRESSIVE_HEADER)["raw"] is True
    assert "[1200x1600]" in describe(BIG_PROGRESSIVE_HEADER)
    assert "décodable en données brutes" in describe(BIG_PROGRESSIVE_HEADER)

    # Régression : grille naturelle d'un scan non entrelacé (3x3) vs grille MCU
    # entrelacée (4x4). Le décodeur doit s'arrêter après les 9 blocs codés.
    m_info = jpeg_info(MCU_PROGRESSIVE_JPEG)
    assert (m_info["width"], m_info["height"], m_info["progressive"]) == (17, 17, True)
    m_width, m_height, m_pixels = jpeg_decode(MCU_PROGRESSIVE_JPEG)
    assert (m_width, m_height) == (17, 17)
    assert len(set(m_pixels)) > 1
    assert read_image(MCU_PROGRESSIVE_JPEG) == (m_width, m_height, m_pixels)
    assert probe(MCU_PROGRESSIVE_JPEG)["raw"] is True

    packed = png8_encode(TINY_JPEG, max_colors=256)
    assert read_image(png8_decode(packed)) == (8, 8, pixels)
    jds = dct_encode(TINY_JPEG, quality=90)
    r_width, r_height, _ = read_image(dct_decode(jds))
    assert (r_width, r_height) == (8, 8)

    p_packed = png8_encode(PROGRESSIVE_JPEG, max_colors=256)
    assert read_image(png8_decode(p_packed)) == (p_width, p_height, p_pixels)
    p_jds = dct_encode(PROGRESSIVE_JPEG, quality=90)
    assert read_image(dct_decode(p_jds))[:2] == (p_width, p_height)

    bmp = write_bmp(3, 2, bytes(range(18)))
    assert bmp_info(bmp)["width"] == 3
    assert bmp_decode(bmp) == (3, 2, bytes(range(18)))
    assert read_image(bmp) == (3, 2, bytes(range(18)))
    assert probe(bmp)["name"] == "BMP"

    assert read_wav(_wav(8, bytes((128, 255, 0))))[2] == [0, 32512, -32768]
    assert read_wav(_wav(24, b"\x00\x00\x40"))[2] == [16384]
    assert read_wav(_wav(32, b"\x00\x00\x00\x40"))[2] == [16384]
    assert probe(_wav(8, bytes((128,))))["raw"] is True

    # GIF : LZW maison, y compris les frames animées stockées dans la palette.
    assert gif_info(TINY_GIF) == {"width": 2, "height": 1, "frames": 1}
    assert gif_decode(TINY_GIF) == (2, 1, b"\xff\x00\x00\x00\x00\x00")
    assert len(gif_frames(TINY_GIF)[2]) == 1
    assert read_image(TINY_GIF) == (2, 1, b"\xff\x00\x00\x00\x00\x00")
    assert probe(TINY_GIF)["raw"] is True
    assert "LZW" in describe(TINY_GIF)
    assert read_image(png8_decode(png8_encode(TINY_GIF, max_colors=256))) == (
        2, 1, b"\xff\x00\x00\x00\x00\x00")
    assert probe(b"GIF89a" + (4).to_bytes(2, "little") + (3).to_bytes(2, "little"))["name"] == "GIF"
    assert probe(b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x00")["name"] == "MP3"
    assert probe(b"OggS" + bytes(58) + b"\x01vorbis")["name"] == "OGG"
    assert probe(b"fLaC" + bytes(4) + bytes(34))["name"] == "FLAC"
    assert probe(b"\x00\x00\x00\x18ftypisom" + bytes(16))["name"] == "MP4/MOV"
    avi = b"RIFF" + (100).to_bytes(4, "little") + b"AVI avih" + (56).to_bytes(4, "little")
    avi += (40000).to_bytes(4, "little") + bytes(16) + (25).to_bytes(4, "little") + bytes(32)
    assert probe(avi)["name"] == "AVI"
    assert probe(b"PK\x03\x04" + bytes(16))["name"] == "ZIP"

    # Détection élargie : chaque signature est nommée, aucun fichier n'est refusé.
    assert probe(b"hello world")["name"] == "texte"
    assert probe(b"\xff\x00\x01\x02")["name"] == "binaire inconnu"
    assert probe(b"RIFF" + (12).to_bytes(4, "little") + b"WEBP" + bytes(4))["name"] == "WebP"
    assert probe(b"II*\x00" + bytes(8))["name"] == "TIFF"
    assert probe(b"\x00\x00\x01\x00" + bytes(8))["name"] == "ICO"
    assert probe(b"\xff\x0a" + bytes(8))["name"] == "JPEG XL"
    assert probe(b"\x00\x00\x00\x18ftypavif" + bytes(16))["name"] == "AVIF"
    assert probe(b"\x1a\x45\xdf\xa3" + bytes(8))["name"] == "Matroska"
    assert probe(b"\x1f\x8b\x08" + bytes(8))["name"] == "GZIP"
    assert probe(b"%PDF-1.7" + bytes(8))["name"] == "PDF"
    # Le nom de fichier sert de repli quand la signature est absente ou ambiguë.
    assert probe(bytes(64), "image.webp")["family"] == "image"
    assert probe(bytes(64), "film.mkv")["family"] == "vidéo"
    assert probe(bytes(64), "Archive.ZIP")["name"] == "archive"

    folder = os.path.join(ROOT, "tests", "_tmp_media_frames")
    try:
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "a.ppm"), "wb") as handle:
            handle.write(b"P6\n2 1\n255\n\x01\x02\x03\x04\x05\x06")
        with open(os.path.join(folder, "b.png"), "wb") as handle:
            handle.write(write_png(2, 1, bytes((7, 8, 9, 10, 11, 12))))
        with open(os.path.join(folder, "c.jpg"), "wb") as handle:
            handle.write(TINY_JPEG)
        with open(os.path.join(folder, "d.bmp"), "wb") as handle:
            handle.write(write_bmp(2, 1, bytes((20, 21, 22, 23, 24, 25))))
        with open(os.path.join(folder, "e.jpg"), "wb") as handle:
            handle.write(PROGRESSIVE_JPEG)
        frames = read_frame_folder(folder)
        assert len(frames) == 5
        assert all(frame.startswith(b"P6") for frame in frames)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    run()
    print("media formats ok")
