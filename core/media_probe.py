"""Reconnaissance des formats par signature, sans bibliothèque externe.

Le but n'est pas de tout décoder : c'est de dire honnêtement ce qui peut être
reconstruit en pixels/échantillons et ce qui doit être traité comme binaire.
Contrairement aux dépôts de référence, aucun fichier n'est refusé : un format
non décodé passe en « déjà compressé » avec les codecs sans perte maison.
"""

_ID3 = b"ID3"
_OGG = b"OggS"
_FLAC = b"fLaC"
_EBML = b"\x1a\x45\xdf\xa3"
_ASF = bytes.fromhex("3026b2758e66cf11a6d900aa0062ce6c") if hasattr(bytes, "fromhex") else b"0&\xb2u\x8ef\xcf\x11\xa6\xd9\x00\xaa\x00b\xce\x6c"

_TEXT_EXTS = {
    ".txt", ".text", ".md", ".markdown", ".csv", ".tsv", ".json", ".xml",
    ".yaml", ".yml", ".html", ".htm", ".css", ".js", ".py", ".c", ".h",
    ".cpp", ".java", ".log", ".ini", ".cfg", ".conf", ".toml", ".rst",
    ".tex", ".svg", ".sql", ".bat", ".sh", ".ps1",
}
_IMAGE_EXTS = {
    ".ppm", ".pgm", ".png", ".jpg", ".jpeg", ".jpe", ".jfif", ".bmp",
    ".gif", ".webp", ".tif", ".tiff", ".ico", ".avif", ".heic", ".jxl",
    ".jp2", ".psd", ".qoi", ".djvu", ".djv",
}
_AUDIO_EXTS = {
    ".wav", ".mp3", ".mp2", ".aac", ".m4a", ".ogg", ".oga", ".opus",
    ".flac", ".wma", ".ac3", ".dts", ".amr", ".aiff", ".aif", ".wv",
    ".ape", ".mid", ".midi",
}
_VIDEO_EXTS = {
    ".mp4", ".m4v", ".mov", ".mkv", ".webm", ".avi", ".ts", ".mts",
    ".flv", ".wmv", ".mpg", ".mpeg", ".3gp", ".ogv",
}
_ARCHIVE_EXTS = {
    ".zip", ".gz", ".bz2", ".xz", ".7z", ".rar", ".tar", ".iso", ".cab",
}


def _extension(name: str) -> str:
    if not name:
        return ""
    index = name.rfind(".")
    return name[index:].lower() if index >= 0 else ""


def _riff_chunks(data: bytes):
    pos = 12
    while pos + 8 <= len(data):
        kind = data[pos:pos + 4]
        size = int.from_bytes(data[pos + 4:pos + 8], "little")
        start = pos + 8
        end = start + size
        if end > len(data):
            break
        yield kind, data[start:end]
        pos = end + (size & 1)


def _wave_info(data: bytes) -> dict:
    for kind, chunk in _riff_chunks(data):
        if kind != b"fmt " or len(chunk) < 16:
            continue
        audio = int.from_bytes(chunk[0:2], "little")
        channels = int.from_bytes(chunk[2:4], "little")
        rate = int.from_bytes(chunk[4:8], "little")
        bits = int.from_bytes(chunk[14:16], "little")
        if audio == 0xFFFE and len(chunk) >= 26:
            audio = int.from_bytes(chunk[24:26], "little")
        return {
            "channels": channels,
            "rate": rate,
            "bits": bits,
            "pcm": audio == 1 and bits in (8, 16, 24, 32),
        }
    return {}


def _mp3_header(data: bytes) -> dict:
    pos = 0
    if data[:3] == _ID3 and len(data) >= 10:
        size = ((data[6] & 0x7F) << 21) | ((data[7] & 0x7F) << 14) | \
               ((data[8] & 0x7F) << 7) | (data[9] & 0x7F)
        pos = 10 + size
    while pos + 4 <= len(data):
        if data[pos] == 0xFF and (data[pos + 1] & 0xE0) == 0xE0:
            version = (data[pos + 1] >> 3) & 3
            layer = (data[pos + 1] >> 1) & 3
            rate_index = (data[pos + 2] >> 2) & 3
            rates = {
                (3, 0): 44100, (3, 1): 48000, (3, 2): 32000,
                (2, 0): 22050, (2, 1): 24000, (2, 2): 16000,
                (0, 0): 11025, (0, 1): 12000, (0, 2): 8000,
            }
            names = {3: "MPEG-1", 2: "MPEG-2", 0: "MPEG-2.5"}
            layers = {3: "Layer I", 2: "Layer II", 1: "Layer III"}
            return {
                "version": names.get(version, "MPEG"),
                "layer": layers.get(layer, "inconnu"),
                "rate": rates.get((version, rate_index), 0),
            }
        pos += 1
    return {}


def _looks_like_text(data: bytes) -> bool:
    """Heuristique contentuelle : octets imprimables, sans NUL, décodables UTF-8."""
    head = data[:8192]
    if not head or b"\x00" in head:
        return False
    try:
        text = head.decode("utf-8")
    except UnicodeDecodeError:
        return False
    if not text:
        return False
    printable = sum(char.isprintable() or char in "\n\r\t" for char in text)
    return printable / len(text) > 0.9


def _brand(data: bytes) -> str:
    if len(data) < 12 or data[4:8] != b"ftyp":
        return ""
    return data[8:12].decode("latin1", "replace")


def probe(data: bytes, name: str = "") -> dict:
    """Retourne le format détecté et le mode de traitement conseillé.

    ``name`` est facultatif : il sert seulement de repli quand la signature
    est ambiguë ou absente (TGA, texte sans BOM, etc.).
    """
    result = {
        "name": "binaire inconnu",
        "family": "binaire",
        "raw": False,
        "detail": "octets quelconques",
    }
    ext = _extension(name)

    if data.startswith(b"P6"):
        result.update(name="PPM P6", family="image", raw=True,
                      detail="image brute RGB")
    elif data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 26:
        result.update(name="PNG", family="image", raw=True,
                      width=int.from_bytes(data[16:20], "big"),
                      height=int.from_bytes(data[20:24], "big"),
                      detail="image compressée décodable par notre DEFLATE")
    elif data.startswith(b"\xff\xd8"):
        from .jpeg_io import jpeg_info
        try:
            info = jpeg_info(data)
        except ValueError:
            result.update(name="JPEG", family="image",
                          detail="en-tête tronqué : traité comme binaire")
        else:
            progressive = info.get("progressive", False)
            result.update(name="JPEG", family="image", raw=True,
                          width=info["width"], height=info["height"],
                          detail=("JPEG progressif (SOF2) décodable par notre Huffman/IDCT"
                                  if progressive else
                                  "JPEG séquentiel décodable par notre Huffman/IDCT"))
    elif data.startswith(b"BM"):
        from .bmp_io import bmp_info
        try:
            info = bmp_info(data)
        except ValueError:
            result.update(name="BMP", family="image",
                          detail="en-tête tronqué : traité comme binaire")
        else:
            raw = info["compression"] == 0 and info["bits"] in (8, 24, 32)
            result.update(name="BMP", family="image", raw=raw,
                          width=info["width"], height=info["height"],
                          detail=("BMP non compressé"
                                  if raw else "BMP compressé : traité comme binaire"))
    elif data.startswith(b"RIFF") and len(data) >= 12 and data[8:12] == b"WEBP":
        result.update(name="WebP", family="image",
                      detail="VP8/VP8L/VP8X : traité comme binaire")
    elif data.startswith((b"GIF87a", b"GIF89a")) and len(data) >= 10:
        result.update(name="GIF", family="image", raw=True,
                      width=int.from_bytes(data[6:8], "little"),
                      height=int.from_bytes(data[8:10], "little"),
                      detail="LZW maison, frames animées décodables en pixels")
    elif data.startswith((b"II*\x00", b"MM\x00*")):
        result.update(name="TIFF", family="image",
                      detail="TIFF : traité comme binaire")
    elif data.startswith(b"\x00\x00\x01\x00"):
        result.update(name="ICO", family="image",
                      detail="icône Windows : traité comme binaire")
    elif data.startswith(b"\xff\x0a"):
        result.update(name="JPEG XL", family="image",
                      detail="flux JXL : traité comme binaire")
    elif data.startswith(b"\x00\x00\x00\x0cjP  \r\n\x87\n"):
        result.update(name="JPEG 2000", family="image",
                      detail="codage wavelet : traité comme binaire")
    elif data.startswith(b"8BPS"):
        result.update(name="PSD", family="image",
                      detail="Photoshop : traité comme binaire")
    elif data.startswith(b"qoif"):
        result.update(name="QOI", family="image",
                      detail="format QOI : traité comme binaire")
    elif data.startswith((b"AT&T", b"DJVU", b"DJVM")):
        result.update(name="DjVu", family="image",
                      detail="document/scanner : traité comme binaire")
    elif data.startswith(b"RIFF") and len(data) >= 12:
        kind = data[8:12]
        if kind == b"WAVE":
            info = _wave_info(data)
            raw = info.get("pcm", False)
            result.update(name="WAV", family="audio", raw=raw,
                          detail=("PCM décodable : %s canaux, %s Hz, %s bits"
                                  % (info.get("channels", "?"), info.get("rate", "?"),
                                     info.get("bits", "?")) if raw else
                                  "WAV non PCM : traité comme binaire"))
        elif kind == b"AVI ":
            detail = "AVI : flux vidéo déjà compressé, traité comme binaire"
            idx = data.find(b"avih")
            if idx > 0 and idx + 28 <= len(data):
                usec = int.from_bytes(data[idx + 8:idx + 12], "little")
                frames = int.from_bytes(data[idx + 24:idx + 28], "little")
                if usec and frames:
                    detail += ", ~%.1f s, %d images" % (usec * frames / 1_000_000, frames)
            result.update(name="AVI", family="vidéo", detail=detail)
        else:
            result.update(name="RIFF " + kind.decode("latin1", "replace"),
                          detail="conteneur binaire")
    elif data.startswith(b"FORM") and len(data) >= 12 and data[8:12] in (
            b"AIFF", b"AIFC"):
        result.update(name="AIFF", family="audio",
                      detail="audio PCM/compressé : traité comme binaire")
    elif data.startswith(_OGG):
        detail = "Ogg : flux déjà compressé, traité comme binaire"
        if b"OpusHead" in data[:64]:
            detail = "Ogg Opus : traité comme binaire"
        elif b"\x01vorbis" in data[:64]:
            detail = "Ogg Vorbis : traité comme binaire"
        elif b"theora" in data[:64]:
            detail = "Ogg Theora (vidéo) : traité comme binaire"
        result.update(name="OGG", family="audio", detail=detail)
    elif data.startswith(_FLAC):
        value = int.from_bytes(data[18:26], "big")
        result.update(name="FLAC", family="audio",
                      rate=value >> 44, channels=((value >> 41) & 7) + 1,
                      detail="FLAC : traité comme binaire")
    elif _brand(data):
        brand = _brand(data)
        detail = "MP4/MOV : flux déjà compressé, traité comme binaire"
        if brand in ("avif", "avis"):
            result.update(name="AVIF", family="image", detail="AV1 intra : traité comme binaire")
        elif brand in ("heic", "heix", "hevc", "mif1"):
            result.update(name="HEIC/HEIF", family="image", detail="HEVC intra : traité comme binaire")
        elif brand.startswith("jxl"):
            result.update(name="JPEG XL", family="image", detail="JXL en conteneur : traité comme binaire")
        elif brand.startswith("M4A") or brand in ("mp4a", "opus"):
            result.update(name="M4A/AAC", family="audio",
                          detail="audio dans conteneur MP4 : traité comme binaire")
        else:
            idx = data.find(b"mvhd")
            if idx > 0 and idx + 24 <= len(data):
                version = data[idx + 4]
                if version == 0:
                    scale = int.from_bytes(data[idx + 16:idx + 20], "big")
                    duration = int.from_bytes(data[idx + 20:idx + 24], "big")
                else:
                    scale = int.from_bytes(data[idx + 24:idx + 28], "big")
                    duration = int.from_bytes(data[idx + 28:idx + 36], "big")
                if scale:
                    detail += ", ~%.1f s" % (duration / scale)
            result.update(name="MP4/MOV", family="vidéo", detail=detail, brand=brand)
    elif data.startswith(_EBML):
        result.update(name="Matroska", family="vidéo",
                      detail="MKV/WebM : traité comme binaire")
    elif data.startswith(_ASF):
        result.update(name="ASF", family="audio",
                      detail="WMA/WMV : traité comme binaire")
    elif data.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        detail = "archive déjà compressée"
        if b"application/epub+zip" in data[:1024] or ext == ".epub":
            detail = "ePub (ZIP) : traité comme binaire"
        result.update(name="ZIP", family="binaire", detail=detail)
    elif data.startswith(b"\x1f\x8b"):
        result.update(name="GZIP", family="binaire", detail="archive gzip")
    elif data.startswith(b"BZh") and len(data) >= 4 and data[3:4].isdigit():
        result.update(name="BZIP2", family="binaire", detail="archive bzip2")
    elif data.startswith(b"\xfd7zXZ\x00"):
        result.update(name="XZ", family="binaire", detail="archive xz/LZMA2")
    elif data.startswith(b"7z\xbc\xaf\x27\x1c"):
        result.update(name="7-Zip", family="binaire", detail="archive 7z")
    elif data.startswith(b"Rar!\x1a\x07"):
        result.update(name="RAR", family="binaire", detail="archive RAR")
    elif len(data) >= 512 and data[257:262] == b"ustar":
        result.update(name="TAR", family="binaire", detail="archive tar")
    elif len(data) >= 32774 and data[32768:32774] == b"CD001":
        result.update(name="ISO 9660", family="binaire", detail="image disque")
    elif data.startswith(b"%PDF-"):
        result.update(name="PDF", family="document",
                      detail="format PDF : traité comme binaire")
    elif data.startswith(b"SQLite format 3\x00"):
        result.update(name="SQLite", family="binaire", detail="base de données")
    elif data.startswith(b"FLV\x01"):
        result.update(name="FLV", family="vidéo", detail="Flash Video : traité comme binaire")
    elif len(data) >= 2 and data[0] == 0x47 and data[1] & 0x80 == 0 and len(data) >= 188 \
            and data[188:189] == b"G":
        result.update(name="MPEG-TS", family="vidéo", detail="transport stream")
    elif data.startswith(b"\x00\x00\x01\xba"):
        result.update(name="MPEG-PS", family="vidéo", detail="program stream")
    elif data.startswith(b"MThd"):
        result.update(name="MIDI", family="audio", detail="partition MIDI : traité comme binaire")
    elif data.startswith(b"MAC "):
        result.update(name="Monkey's Audio", family="audio", detail="APE : traité comme binaire")
    elif data.startswith(b"wvpk"):
        result.update(name="WavPack", family="audio", detail="traité comme binaire")
    elif data.startswith(b"#!AMR\n"):
        result.update(name="AMR", family="audio", detail="voix AMR : traité comme binaire")
    elif data.startswith(b"\x0b\x77"):
        result.update(name="AC-3", family="audio", detail="Dolby Digital : traité comme binaire")
    elif data.startswith((b"\x7f\xfe\x80\x01", b"\x1f\x8e\xe8\x00")):
        result.update(name="DTS", family="audio", detail="DTS : traité comme binaire")
    elif len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xF6) == 0xF0:
        result.update(name="AAC", family="audio", detail="ADTS AAC : traité comme binaire")
    elif data[:3] == _ID3 or (len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0):
        info = _mp3_header(data)
        result.update(name="MP3", family="audio",
                      detail=("MP3 %s %s : traité comme binaire"
                              % (info.get("version", "MPEG"), info.get("layer", ""))))
    elif data.startswith(b"\x7fELF") or data.startswith(b"MZ"):
        result.update(name="exécutable", family="binaire", detail="binaire")
    elif _looks_like_text(data):
        result.update(name="texte", family="document",
                      detail="contenu UTF-8 imprimable (extension : %s)" % (ext or "aucune"))
    elif ext in _TEXT_EXTS:
        result.update(name="texte", family="document",
                      detail="extension %s : contenu non UTF-8, traité comme binaire" % ext)
    elif ext in _IMAGE_EXTS:
        result.update(name="image", family="image",
                      detail="extension %s : signature inconnue, traitée comme binaire" % ext)
    elif ext in _AUDIO_EXTS:
        result.update(name="audio", family="audio",
                      detail="extension %s : traité comme binaire" % ext)
    elif ext in _VIDEO_EXTS:
        result.update(name="vidéo", family="vidéo",
                      detail="extension %s : traité comme binaire" % ext)
    elif ext in _ARCHIVE_EXTS:
        result.update(name="archive", family="binaire",
                      detail="extension %s : traité comme binaire" % ext)
    return result


def describe(data: bytes, name: str = "") -> str:
    """Phrase courte pour l'interface et la ligne de commande."""
    info = probe(data, name)
    line = "%s (%s) : %s" % (info["name"], info["family"], info["detail"])
    if "width" in info:
        line += " [%dx%d]" % (info["width"], info["height"])
    if info["raw"]:
        line += " -> décodable en données brutes"
    else:
        line += " -> mode binaire conseillé (deflate/lzma/lz4/brotli/bzip2)"
    return line


if __name__ == "__main__":
    import sys
    path = sys.argv[1]
    with open(path, "rb") as handle:
        payload = handle.read()
    print(describe(payload, path))
