import os
import sys

_ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_ROOT, "codecs"))

from analysis.benchmark import format_table, run_all
from analysis.report import write_report
from audio_adpcm import decode as adpcm_decode
from audio_adpcm import encode as adpcm_encode
from audio_mdct import decode as mdct_decode
from audio_mdct import encode as mdct_encode
from core.formats import read_frame_folder, write_frame_folder
from core.media_probe import describe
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
from tests.test_analysis import run as test_analysis
from tests.test_audio_adpcm import run as test_audio_adpcm
from tests.test_audio_mdct import run as test_audio_mdct
from tests.test_bitstream import run as test_bitstream
from tests.test_huffman import run as test_huffman
from tests.test_image_dct import run as test_image_dct
from tests.test_image_png8 import run as test_image_png8
from tests.test_png_input import run as test_png_input
from tests.test_media_formats import run as test_media_formats
from tests.test_report import run as test_report
from tests.test_lz77 import run as test_lz77
from tests.test_range_coder import run as test_range_coder
from tests.test_text_brotli import run as test_text_brotli
from tests.test_text_bzip2 import run as test_text_bzip2
from tests.test_text_deflate import run as test_text_deflate
from tests.test_text_lz4 import run as test_text_lz4
from tests.test_text_lzma import run as test_text_lzma
from tests.test_transforms import run as test_transforms
from tests.test_video_ip import run as test_video_ip

_CODECS = {
    "lz4": (lz4_encode, lz4_decode),
    "bzip2": (bzip2_encode, bzip2_decode),
    "deflate": (deflate_encode, deflate_decode),
    "brotli": (brotli_encode, brotli_decode),
    "lzma": (lzma_encode, lzma_decode),
    "png8": (png_encode, png_decode),
    "dct": (dct_encode, dct_decode),
    "adpcm": (adpcm_encode, adpcm_decode),
    "mdct": (mdct_encode, mdct_decode),
    "video": (video_encode, video_decode),
}

_USAGE = """usage: main.py <command> [args]

commands:
  selftest                       run all unit tests
  compress <codec> <in> <out>    encode a file or frame folder
  decompress <codec> <in> <out>  decode to a file or frame folder
  benchmark                      print comparative metrics
  report [path]                  write HTML/SVG analysis report
  probe <file>                   identify format and processing mode

codecs: lz4, bzip2, deflate, brotli, lzma, png8, dct, adpcm, mdct, video
raw image input: .ppm, .png, .jpg (séquentiel ou progressif), .bmp
raw audio input: .wav PCM 8/16/24/32 bits
video input: folder of .ppm/.png/.jpg/.bmp frames
"""


def selftest() -> None:
    test_bitstream()
    test_huffman()
    test_lz77()
    test_range_coder()
    test_transforms()
    test_text_lz4()
    test_text_bzip2()
    test_text_deflate()
    test_text_brotli()
    test_text_lzma()
    test_image_png8()
    test_png_input()
    test_media_formats()
    test_image_dct()
    test_audio_adpcm()
    test_audio_mdct()
    test_video_ip()
    test_analysis()
    test_report()
    print("selftest ok")


def compress(name: str, src: str, dst: str) -> None:
    if name not in _CODECS:
        raise ValueError("unknown codec: " + name)
    encoder = _CODECS[name][0]
    if name == "video":
        payload = encoder(read_frame_folder(src))
    else:
        with open(src, "rb") as handle:
            payload = encoder(handle.read())
    with open(dst, "wb") as handle:
        handle.write(payload)


def decompress(name: str, src: str, dst: str) -> None:
    if name not in _CODECS:
        raise ValueError("unknown codec: " + name)
    decoder = _CODECS[name][1]
    with open(src, "rb") as handle:
        payload = handle.read()
    if name == "video":
        write_frame_folder(dst, decoder(payload))
    else:
        with open(dst, "wb") as handle:
            handle.write(decoder(payload))


def main(argv=None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    if not args or args[0] in ("-h", "--help"):
        print(_USAGE)
        return 0

    cmd = args[0]
    if cmd == "selftest":
        selftest()
        return 0
    if cmd == "benchmark":
        print(format_table(run_all()))
        return 0
    if cmd == "report":
        if len(args) > 2:
            print(_USAGE)
            return 2
        try:
            path = write_report(run_all(), args[1] if len(args) == 2 else None)
        except OSError as exc:
            print("error:", exc)
            return 1
        print("rapport ecrit :", path)
        return 0
    if cmd == "probe":
        if len(args) != 2:
            print(_USAGE)
            return 2
        try:
            with open(args[1], "rb") as handle:
                data = handle.read(65536)
        except OSError as exc:
            print("error:", exc)
            return 1
        print(describe(data, args[1]))
        return 0
    if cmd in ("compress", "decompress"):
        if len(args) != 4:
            print(_USAGE)
            return 2
        try:
            if cmd == "compress":
                compress(args[1], args[2], args[3])
            else:
                decompress(args[1], args[2], args[3])
        except (OSError, ValueError) as exc:
            print("error:", exc)
            return 1
        return 0

    print("unknown command:", cmd)
    print(_USAGE)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
