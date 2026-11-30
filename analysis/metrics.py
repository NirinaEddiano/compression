import hashlib
import math


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def entropy(data: bytes) -> float:
    if not data:
        return 0.0
    counts = [0] * 256
    for byte in data:
        counts[byte] += 1
    n = len(data)
    result = 0.0
    for count in counts:
        if count:
            p = count / n
            result -= p * math.log2(p)
    return result


def mse(a: bytes, b: bytes) -> float:
    if len(a) != len(b):
        raise ValueError("size mismatch")
    if not a:
        return 0.0
    return sum((x - y) ** 2 for x, y in zip(a, b)) / len(a)


def psnr(a: bytes, b: bytes, peak: int = 255) -> float:
    value = mse(a, b)
    if value == 0:
        return float("inf")
    return 10.0 * math.log10(peak * peak / value)


def snr(a: bytes, b: bytes) -> float:
    if len(a) != len(b):
        raise ValueError("size mismatch")
    signal = sum(x * x for x in a)
    noise = sum((x - y) ** 2 for x, y in zip(a, b))
    if noise == 0:
        return float("inf")
    if signal == 0:
        return float("-inf")
    return 10.0 * math.log10(signal / noise)


def ratio(original: int, compressed: int) -> float:
    if compressed <= 0:
        return float("inf")
    return original / compressed


def saved(original: int, compressed: int) -> float:
    if original <= 0:
        return 0.0
    return 100.0 * (original - compressed) / original
