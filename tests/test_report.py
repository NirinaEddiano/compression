import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from analysis.report import build_html, write_report


def _rows():
    return [
        {
            "name": "test&exact", "family": "text", "original": 100,
            "compressed": 10, "ratio": 10.0, "saved": 90.0,
            "entropy": 3.25, "encode_s": 0.002, "decode_s": 0.001,
            "encode_mbs": 50.0, "decode_mbs": 100.0, "quality": "exact",
        },
        {
            "name": "test<lossy>", "family": "image", "original": 200,
            "compressed": 20, "ratio": 10.0, "saved": 90.0,
            "entropy": 4.5, "encode_s": 0.004, "decode_s": 0.002,
            "encode_mbs": 50.0, "decode_mbs": 100.0, "quality": "35.0 dB",
        },
    ]


def run() -> None:
    html = build_html(_rows(), generated="test")
    assert "<!DOCTYPE html>" in html
    assert "<html lang=\"fr\">" in html
    assert "<svg" in html and "</svg>" in html
    assert "<table>" in html and "<thead>" in html
    assert "test&amp;exact" in html
    assert "test&lt;lossy&gt;" in html
    assert "enc MB/s" in html and "entropie" in html
    assert "1 exacts" in html and "1 avec perte" in html
    assert "aucun JavaScript" in html

    path = os.path.join(ROOT, "_rapport_test_tmp.html")
    try:
        assert write_report(_rows(), path, generated="test") == path
        with open(path, "r", encoding="utf-8") as handle:
            assert handle.read() == html
    finally:
        if os.path.exists(path):
            os.remove(path)


if __name__ == "__main__":
    run()
    print("report ok")
