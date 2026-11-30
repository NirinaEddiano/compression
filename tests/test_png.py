import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from core.png import SIGNATURE, inflate, read_png, write_png

# PNG 1x1 reel, produit par un encodeur standard (entete 0806 = RGBA).
_REAL_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c63f8cfc0f01f00050001ff89993d1d"
    "0000000049454e44ae426082"
)


def run() -> None:
    width = height = 8
    pixels = bytes(
        byte
        for y in range(height)
        for x in range(width)
        for byte in (x * 30, y * 30, (x + y) * 12 % 256)
    )
    blob = write_png(width, height, pixels)
    assert blob.startswith(SIGNATURE)
    assert read_png(blob) == (width, height, pixels)

    decoded = read_png(_REAL_PNG)
    assert decoded[0] == 1 and decoded[1] == 1
    assert len(decoded[2]) == 3

    assert inflate(bytes.fromhex("030000000000")) == b""
    assert inflate(bytes.fromhex("010300fcff414243")) == b"ABC"

    try:
        read_png(b"not a png")
    except ValueError:
        pass
    else:
        raise AssertionError("invalid png accepted")


if __name__ == "__main__":
    run()
    print("png ok")
