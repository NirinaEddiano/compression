import base64
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.bmp_io import write_bmp
from core.formats import write_ppm, write_wav
from core.png import write_png

HERE = os.path.dirname(os.path.abspath(__file__))

# JPEG baseline 8x8 gris, généré par notre encodeur de test (aucun PIL/ffmpeg).
TINY_JPEG = base64.b64decode(
    "/9j/2wBDABAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQ"
    "EBAQEBAQEBAQEBAQEBD/wAALCAAIAAgBAREA/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcI"
    "CQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAk"
    "M2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqD"
    "hIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl"
    "5ufo6erx8vP09fb3+Pn6/9oACAEBAAA/ANCg/9k="
)


def make_text():
    path = os.path.join(HERE, "texte.txt")
    with open(path, "wb") as handle:
        handle.write(b"the quick brown fox jumps over the lazy dog " * 50)
    return path


def make_image():
    path = os.path.join(HERE, "image.ppm")
    w = h = 64
    pixels = bytearray()
    for y in range(h):
        for x in range(w):
            pixels.extend((x * 4, y * 4, ((x + y) * 3) % 256))
    with open(path, "wb") as handle:
        handle.write(write_ppm(w, h, bytes(pixels)))
    png_path = os.path.join(HERE, "image.png")
    with open(png_path, "wb") as handle:
        handle.write(write_png(w, h, bytes(pixels)))
    bmp_path = os.path.join(HERE, "image.bmp")
    with open(bmp_path, "wb") as handle:
        handle.write(write_bmp(w, h, bytes(pixels)))
    jpg_path = os.path.join(HERE, "image.jpg")
    with open(jpg_path, "wb") as handle:
        handle.write(TINY_JPEG)
    return path


def make_audio():
    path = os.path.join(HERE, "audio.wav")
    samples = [int(12000 * math.sin(2 * math.pi * 220 * i / 8000))
               for i in range(8000)]
    with open(path, "wb") as handle:
        handle.write(write_wav(1, 8000, samples))
    return path


def make_frames():
    folder = os.path.join(HERE, "frames")
    os.makedirs(folder, exist_ok=True)
    for idx in range(8):
        pixels = bytearray()
        for y in range(64):
            for x in range(64):
                if 4 + idx * 2 <= x < 20 + idx * 2 and 4 + idx * 2 <= y < 20 + idx * 2:
                    pixels.extend((230, 40, 40))
                else:
                    pixels.extend((x * 3, y * 3, 120))
        path = os.path.join(folder, f"frame_{idx:04d}.ppm")
        with open(path, "wb") as handle:
            handle.write(write_ppm(64, 64, bytes(pixels)))
    return folder


if __name__ == "__main__":
    for path in (make_text(), make_image(), make_audio(), make_frames(),
                 os.path.join(HERE, "image.jpg")):
        print(path)
    print("echantillons prets")
