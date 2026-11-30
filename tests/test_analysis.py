import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from analysis.benchmark import format_table, run_all
from analysis.metrics import entropy, mse, psnr, ratio, saved, sha256, snr


def run() -> None:
    assert sha256(b"abc") == (
        "ba7816bf8f01cfea414140de5dae2223"
        "b00361a396177a9cb410ff61f20015ad"
    )
    assert entropy(b"") == 0.0
    assert entropy(b"A" * 100) == 0.0
    assert abs(entropy(b"AB") - 1.0) < 1e-9

    assert mse(bytes(4), bytes(4)) == 0.0
    assert mse(b"\x00\x04", b"\x00\x00") == 8.0
    assert psnr(bytes(4), bytes(4)) == float("inf")
    assert psnr(b"\x00", b"\x04") < 40
    assert snr(b"\x04" * 4, b"\x04" * 4) == float("inf")
    assert abs(snr(b"\x04" * 4, bytes(4))) < 1e-9
    assert snr(bytes(4), b"\x04" * 4) == float("-inf")

    assert ratio(100, 10) == 10.0
    assert ratio(100, 0) == float("inf")
    assert saved(100, 25) == 75.0
    assert saved(0, 0) == 0.0

    rows = run_all()
    assert len(rows) == 10
    assert {r["family"] for r in rows} == {"text", "image", "audio", "video"}
    assert all(r["compressed"] > 0 for r in rows)
    assert all(r["ratio"] > 1 for r in rows)
    assert all(math.isfinite(r["encode_s"]) for r in rows)
    assert all(r["encode_mbs"] > 0 and r["decode_mbs"] > 0 for r in rows)
    table = format_table(rows)
    assert "codec" in table and "enc_MB/s" in table and "dec_ms" in table


if __name__ == "__main__":
    run()
    print("analysis ok")
