"""Décodeur JPEG Huffman écrit en Python pur, sans bibliothèque externe.

Prend en charge les modes séquentiel (SOF0/SOF1) et progressif (SOF2) :
marqueurs, tables Huffman, quantification, IDCT 2D et YCbCr -> RGB.
Aucun PIL, aucun wrapper natif.
"""

import math

from .huffman import HuffmanTable

_ZIGZAG = (
    0, 1, 8, 16, 9, 2, 3, 10,
    17, 24, 32, 25, 18, 11, 4, 5,
    12, 19, 26, 33, 40, 48, 41, 34,
    27, 20, 13, 6, 7, 14, 21, 28,
    35, 42, 49, 56, 57, 50, 43, 36,
    29, 22, 15, 23, 30, 37, 44, 51,
    58, 59, 52, 45, 38, 31, 39, 46,
    53, 60, 61, 54, 47, 55, 62, 63,
)
_NATURAL_TO_ZIGZAG = [0] * 64
for _k, _pos in enumerate(_ZIGZAG):
    _NATURAL_TO_ZIGZAG[_pos] = _k

_COS = tuple(tuple(math.cos((2 * x + 1) * u * math.pi / 16.0)
                   for u in range(8)) for x in range(8))
_NORM = (1.0 / math.sqrt(2.0),) + (1.0,) * 7

_STANDALONE = (0xD8, 0xD9, 0x01) + tuple(range(0xD0, 0xD8))


def _segments(data: bytes):
    """Parcourt les segments jusqu'au premier SOS (utile pour jpeg_info)."""
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        raise ValueError("jpeg : en-tête SOI absent")
    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            raise ValueError("jpeg : marqueur invalide")
        while pos < len(data) and data[pos] == 0xFF:
            pos += 1
        marker = data[pos]
        pos += 1
        if marker in _STANDALONE:
            continue
        if pos + 2 > len(data):
            raise ValueError("jpeg : segment tronqué")
        length = int.from_bytes(data[pos:pos + 2], "big")
        if length < 2 or pos + length > len(data):
            raise ValueError("jpeg : longueur de segment invalide")
        payload = data[pos + 2:pos + length]
        yield marker, payload, pos + length
        if marker == 0xDA:
            return
        pos += length
    raise ValueError("jpeg : fin d'en-tête introuvable")


def jpeg_info(data: bytes) -> dict:
    """Lit seulement l'en-tête : largeur, hauteur, composantes, mode."""
    info = {}
    for marker, payload, _ in _segments(data):
        if marker in (0xC0, 0xC1) and len(payload) >= 6:
            info["width"] = int.from_bytes(payload[3:5], "big")
            info["height"] = int.from_bytes(payload[1:3], "big")
            info["components"] = payload[5]
            info["progressive"] = False
        elif marker == 0xC2 and len(payload) >= 6:
            info["width"] = int.from_bytes(payload[3:5], "big")
            info["height"] = int.from_bytes(payload[1:3], "big")
            info["components"] = payload[5]
            info["progressive"] = True
    if "width" not in info:
        raise ValueError("jpeg : SOF absent")
    return info


class _Bits:
    """Lecteur de bits JPEG avec déstuffage FF 00 et marqueurs RSTn."""

    def __init__(self, data: bytes, pos: int, end: int | None = None) -> None:
        self.data = data
        self.pos = pos
        self.end = len(data) if end is None else end
        self.acc = 0
        self.nbits = 0

    def _byte(self) -> int:
        if self.pos >= self.end:
            raise ValueError("jpeg : flux entropique épuisé")
        value = self.data[self.pos]
        self.pos += 1
        if value != 0xFF:
            return value
        if self.pos >= self.end or self.data[self.pos] != 0x00:
            raise ValueError("jpeg : marqueur inattendu dans les données")
        self.pos += 1
        return 0xFF

    def read_bit(self) -> int:
        if self.nbits == 0:
            self.acc = self._byte()
            self.nbits = 8
        self.nbits -= 1
        return (self.acc >> self.nbits) & 1

    def read_bits(self, count: int) -> int:
        value = 0
        for _ in range(count):
            value = (value << 1) | self.read_bit()
        return value

    def align(self) -> None:
        self.nbits = 0

    def restart(self, index: int) -> None:
        self.align()
        if self.pos + 1 >= self.end:
            raise ValueError("jpeg : marqueur restart absent")
        expected = 0xD0 + (index % 8)
        if self.data[self.pos] != 0xFF or self.data[self.pos + 1] != expected:
            raise ValueError("jpeg : marqueur restart invalide")
        self.pos += 2


def _entropy_end(data: bytes, pos: int) -> int:
    """Trouve le marqueur qui termine un flux entropique (FF 00/RSTn ignorés)."""
    while pos < len(data):
        if data[pos] != 0xFF:
            pos += 1
            continue
        q = pos
        while q < len(data) and data[q] == 0xFF:
            q += 1
        if q >= len(data):
            return q
        marker = data[q]
        if marker == 0x00 or 0xD0 <= marker <= 0xD7:
            pos = q + 1
            continue
        # Revenir sur le 0xFF : _parse() attend le début du marqueur.
        return q - 1
    return len(data)


def _huffman_from_dht(counts: list[int], symbols: list[int]) -> HuffmanTable:
    """Codes canoniques dans l'ordre de déclaration du marqueur DHT.

    Important : JPEG donne les symboles dans l'ordre canonique, pas dans
    l'ordre numérique. Trier par valeur (comme `canonical_codes` le fait pour
    nos codecs) décale les codes des tables optimisées/progressives réelles.
    """
    if not symbols:
        return HuffmanTable({})
    lengths = []
    for size, count in enumerate(counts, start=1):
        lengths.extend([size] * count)
    max_len = max(lengths)
    by_length = [0] * (max_len + 1)
    for length in lengths:
        by_length[length] += 1
    code = 0
    next_code = [0] * (max_len + 1)
    for size in range(1, max_len + 1):
        code = (code + by_length[size - 1]) << 1
        next_code[size] = code
    codes = {}
    for symbol, length in zip(symbols, lengths):
        codes[symbol] = (next_code[length], length)
        next_code[length] += 1
    return HuffmanTable(codes)


def _build_tables(payload: bytes, tables: dict) -> None:
    pos = 0
    while pos < len(payload):
        spec = payload[pos]
        pos += 1
        counts = list(payload[pos:pos + 16])
        if len(counts) != 16:
            raise ValueError("jpeg : table Huffman tronquée")
        pos += 16
        total = sum(counts)
        symbols = list(payload[pos:pos + total])
        if len(symbols) != total:
            raise ValueError("jpeg : symboles Huffman manquants")
        pos += total
        tables[(spec >> 4, spec & 15)] = _huffman_from_dht(counts, symbols)


def _parse(data: bytes) -> dict:
    """Parse tous les marqueurs et tous les scans, avec tables à chaque scan."""
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        raise ValueError("jpeg : en-tête SOI absent")

    quant: dict[int, list[int]] = {}
    tables: dict[tuple[int, int], HuffmanTable] = {}
    components: list[dict] = []
    scans: list[dict] = []
    restart_interval = 0
    progressive = False
    width = height = 0
    pos = 2

    while pos + 1 < len(data):
        if data[pos] != 0xFF:
            raise ValueError("jpeg : marqueur invalide")
        q = pos
        while q < len(data) and data[q] == 0xFF:
            q += 1
        if q >= len(data):
            break
        marker = data[q]
        pos = q + 1
        if marker == 0xD9:
            break
        if marker in _STANDALONE:
            continue
        if pos + 2 > len(data):
            raise ValueError("jpeg : segment tronqué")
        length = int.from_bytes(data[pos:pos + 2], "big")
        if length < 2 or pos + length > len(data):
            raise ValueError("jpeg : longueur de segment invalide")
        payload = data[pos + 2:pos + length]
        after = pos + length

        if marker == 0xDB:
            off = 0
            while off < len(payload):
                spec = payload[off]
                off += 1
                precision = spec >> 4
                table_id = spec & 15
                size = 64 * (2 if precision else 1)
                values = []
                for idx in range(64):
                    if precision:
                        values.append(int.from_bytes(
                            payload[off + idx * 2:off + idx * 2 + 2], "big"))
                    else:
                        values.append(payload[off + idx])
                quant[table_id] = values
                off += size
        elif marker == 0xC4:
            _build_tables(payload, tables)
        elif marker == 0xDD and len(payload) >= 2:
            restart_interval = int.from_bytes(payload[:2], "big")
        elif marker in (0xC0, 0xC1, 0xC2) and len(payload) >= 6:
            height = int.from_bytes(payload[1:3], "big")
            width = int.from_bytes(payload[3:5], "big")
            count = payload[5]
            if count not in (1, 3) or len(payload) < 6 + count * 3:
                raise ValueError("jpeg : SOF non pris en charge")
            progressive = marker == 0xC2
            components = []
            for idx in range(count):
                base = 6 + idx * 3
                components.append({
                    "id": payload[base],
                    "h": payload[base + 1] >> 4,
                    "v": payload[base + 1] & 15,
                    "tq": payload[base + 2],
                })
            if any(comp["h"] == 0 or comp["v"] == 0 for comp in components):
                raise ValueError("jpeg : facteur d'échantillonnage invalide")
        elif marker == 0xDA:
            count = payload[0]
            if len(payload) < 1 + 2 * count + 3:
                raise ValueError("jpeg : SOS tronqué")
            by_id = {comp["id"]: idx for idx, comp in enumerate(components)}
            scan_components = []
            for idx in range(count):
                cs = payload[1 + idx * 2]
                table = payload[2 + idx * 2]
                if cs not in by_id:
                    raise ValueError("jpeg : composante inconnue dans le scan")
                scan_components.append({
                    "index": by_id[cs], "td": table >> 4, "ta": table & 15,
                })
            base = 1 + 2 * count
            ss, se = payload[base], payload[base + 1]
            ah, al = payload[base + 2] >> 4, payload[base + 2] & 15
            if not progressive:
                ss, se, ah, al = 0, 63, 0, 0
            end = _entropy_end(data, after)
            scans.append({
                "start": after, "end": end,
                "components": scan_components,
                "ss": ss, "se": se, "ah": ah, "al": al,
                "quant": dict(quant), "tables": dict(tables),
                "restart": restart_interval,
            })
            pos = end
            continue

        pos = after

    if not components or not scans or not width or not height:
        raise ValueError("jpeg : en-tête incomplet")
    if not any(comp["tq"] in scan["quant"] for comp in components
               for scan in scans):
        raise ValueError("jpeg : table de quantification absente")
    return {
        "width": width, "height": height, "components": components,
        "scans": scans, "progressive": progressive,
        "quant": quant,
    }


def _extend(value: int, size: int) -> int:
    if size == 0:
        return 0
    if value < (1 << (size - 1)):
        value -= (1 << size) - 1
    return value


def _receive(bits: _Bits, size: int) -> int:
    return _extend(bits.read_bits(size), size)


def _idct(coefs: list[int]) -> list[float]:
    """IDCT 2D séparable. Le cas DC seul est accéléré."""
    if not any(coefs[1:]):
        value = 128.0 + coefs[0] / 8.0
        return [value] * 64

    vertical = [[0.0] * 8 for _ in range(8)]
    for col in range(8):
        for y in range(8):
            total = 0.0
            for row in range(8):
                total += coefs[row * 8 + col] * _NORM[row] * _COS[y][row]
            vertical[y][col] = 0.5 * total

    out = [0.0] * 64
    for y in range(8):
        for x in range(8):
            total = 0.0
            for col in range(8):
                total += vertical[y][col] * _NORM[col] * _COS[x][col]
            out[y * 8 + x] = 128.0 + 0.5 * total
    return out


def _clamp(value: float) -> int:
    if value < 0:
        return 0
    if value > 255:
        return 255
    return int(value + 0.5)


def _ac_first(bits: _Bits, table: HuffmanTable, block: list[int],
              start: int, end: int, al: int, eobrun: int) -> int:
    """Premier balayage AC : lecture des coefficients puis des EOB run.

    Algorithme F.2.2.2 / Figure F.14, identique à decode_mcu_AC_first()
    de libjpeg : `eobrun` compte les blocs restant dans une plage de zéros.
    """
    if eobrun:
        return eobrun - 1
    k = start
    while k <= end:
        rs = table.read(bits)
        run, size = rs >> 4, rs & 15
        if size:
            k += run
            if k > end:
                raise ValueError("jpeg : coefficient AC hors bloc")
            block[_ZIGZAG[k]] = _receive(bits, size) << al
            k += 1
        elif run == 15:
            k += 16  # ZRL : 16 zéros, boucle while sans incrément final.
        else:
            eobrun = 1 << run
            if run:
                eobrun += bits.read_bits(run)
            eobrun -= 1  # le bloc courant est consommé
            break
    return eobrun


def _ac_refine(bits: _Bits, table: HuffmanTable, block: list[int],
               start: int, end: int, al: int, eobrun: int) -> int:
    """Raffinement AC : un bit par coefficient déjà non nul.

    Reproduit decode_mcu_AC_refine() de libjpeg. Les nouveaux coefficients
    n'ont qu'un bit de magnitude (size=1) : ils valent +/- 2**Al.
    """
    p1 = 1 << al
    m1 = -p1
    k = start

    if not eobrun:
        while k <= end:
            rs = table.read(bits)
            run, size = rs >> 4, rs & 15
            new_value = 0
            if size == 0 and run == 15:
                # ZRL : on saute 16 coefficients nuls, mais on raffine
                # ceux qui sont deja non nuls. L'increment de k est ici
                # indispensable : la boucle generique ci-dessous s'arrete
                # sur le 16e zero sans l'avancer, comme dans libjpeg.
                skipped = 0
                while k <= end and skipped < 16:
                    pos = _ZIGZAG[k]
                    if block[pos]:
                        if bits.read_bit() and not (block[pos] & p1):
                            block[pos] += p1 if block[pos] > 0 else m1
                    else:
                        skipped += 1
                    k += 1
                continue
            if size:
                if size != 1:
                    raise ValueError("jpeg : taille de raffinement invalide")
                new_value = p1 if bits.read_bit() else m1
            else:
                if run != 15:
                    eobrun = 1 << run
                    if run:
                        eobrun += bits.read_bits(run)
                    break
            # Avance sur `run` zéros, en corrigeant les coefficients non nuls.
            while k <= end:
                pos = _ZIGZAG[k]
                if block[pos]:
                    if bits.read_bit() and not (block[pos] & p1):
                        block[pos] += p1 if block[pos] > 0 else m1
                else:
                    run -= 1
                    if run < 0:
                        break
                k += 1
            if new_value:
                if k > end:
                    raise ValueError("jpeg : coefficient AC hors bloc")
                block[_ZIGZAG[k]] = new_value
                k += 1

    if eobrun:
        # Le symbole EOB a été lu : on corrige la fin de bande du bloc courant.
        while k <= end:
            pos = _ZIGZAG[k]
            if block[pos] and bits.read_bit() and not (block[pos] & p1):
                block[pos] += p1 if block[pos] > 0 else m1
            k += 1
        eobrun -= 1
    return eobrun


def _decode_scan(scan: dict, components: list[dict], data: bytes) -> None:
    """Décode un scan séquentiel ou progressif dans les coefficients.

    Les scans progressifs AC ne contiennent qu'une composante : le MCest
    alors un seul bloc. Les scans DC (et les scans séquentiels) peuvent être
    entrelacés : le MCUi suit la grille de MCU de l'image.
    """
    bits = _Bits(data, scan["start"], scan["end"])
    restart = scan["restart"]
    ss, se, ah, al = scan["ss"], scan["se"], scan["ah"], scan["al"]
    is_dc = ss == 0
    eobrun = 0
    predictors = [0] * len(scan["components"])
    interleaved = len(scan["components"]) > 1

    def handle(sci: int, comp: dict, block: list[int]) -> None:
        nonlocal eobrun
        table_dc = scan["tables"].get((0, scan["components"][sci]["td"]))
        table_ac = scan["tables"].get((1, scan["components"][sci]["ta"]))
        dc_table = table_dc if table_dc is not None else HuffmanTable({})
        ac_table = table_ac if table_ac is not None else HuffmanTable({})
        if is_dc and ah:
            # Raffinement DC : le bit code le bit de poids Al du coefficient.
            if bits.read_bit():
                block[0] |= 1 << al
        elif is_dc:
            predictors[sci] += _receive(bits, dc_table.read(bits))
            block[0] = predictors[sci] << al
            if not scan["progressive"]:
                eobrun = _ac_first(bits, ac_table, block, 1, 63, 0, 0)
        elif ah:
            eobrun = _ac_refine(bits, ac_table, block, ss, se, al, eobrun)
        else:
            eobrun = _ac_first(bits, ac_table, block, ss, se, al, eobrun)

    def reset_at_restart(index: int) -> None:
        nonlocal eobrun
        if restart and index and index % restart == 0:
            bits.restart(index // restart - 1)
            for pos in range(len(predictors)):
                predictors[pos] = 0
            eobrun = 0

    mcu_index = 0
    if interleaved:
        # Grille de MCU du scan, pas forcément celle de la première composante.
        scan_components = [components[item["index"]]
                           for item in scan["components"]]
        rows = max(comp["blocks_h"] // comp["v"] for comp in scan_components)
        cols = max(comp["blocks_w"] // comp["h"] for comp in scan_components)
        for my in range(rows):
            for mx in range(cols):
                reset_at_restart(mcu_index)
                for sci, item in enumerate(scan["components"]):
                    comp = components[item["index"]]
                    for by in range(comp["v"]):
                        for bx in range(comp["h"]):
                            x = mx * comp["h"] + bx
                            y = my * comp["v"] + by
                            block = comp["coefs"][y * comp["blocks_w"] + x]
                            handle(sci, comp, block)
                mcu_index += 1
    else:
        # Scan non entrelacé : un MCU = un bloc, et la grille est celle de la
        # composante (sans le rembourrage MCU des scans entrelacés).
        item = scan["components"][0]
        comp = components[item["index"]]
        blocks_h = comp.get("natural_blocks_h", comp["blocks_h"])
        blocks_w = comp.get("natural_blocks_w", comp["blocks_w"])
        for by in range(blocks_h):
            for bx in range(blocks_w):
                reset_at_restart(mcu_index)
                block = comp["coefs"][by * comp["blocks_w"] + bx]
                handle(0, comp, block)
                mcu_index += 1


def decode(data: bytes) -> tuple[int, int, bytes]:
    """Décode un JPEG séquentiel ou progressif et retourne (W, H, RGB)."""
    parsed = _parse(data)
    width = parsed["width"]
    height = parsed["height"]
    components = parsed["components"]
    quant = parsed["quant"]

    max_h = max(comp["h"] for comp in components)
    max_v = max(comp["v"] for comp in components)
    cols = (width + 8 * max_h - 1) // (8 * max_h)
    rows = (height + 8 * max_v - 1) // (8 * max_v)

    for comp in components:
        comp["w"] = cols * 8 * comp["h"]
        comp["h_px"] = rows * 8 * comp["v"]
        # Grille MCU rembourrée (scans entrelacés) et grille naturelle
        # (scans non entrelacés : un seul bloc par MCU).
        comp["blocks_w"] = cols * comp["h"]
        comp["blocks_h"] = rows * comp["v"]
        comp_px_w = (width * comp["h"] + max_h - 1) // max_h
        comp_px_h = (height * comp["v"] + max_v - 1) // max_v
        comp["natural_blocks_w"] = (comp_px_w + 7) // 8
        comp["natural_blocks_h"] = (comp_px_h + 7) // 8
        comp["coefs"] = [[0] * 64 for _ in range(comp["blocks_w"] * comp["blocks_h"])]

    for scan in parsed["scans"]:
        scan["progressive"] = parsed["progressive"]
        _decode_scan(scan, components, data)

    planes = []
    for comp in components:
        qtable = quant[comp["tq"]]
        plane = bytearray(comp["w"] * comp["h_px"])
        for by in range(comp["blocks_h"]):
            for bx in range(comp["blocks_w"]):
                source = comp["coefs"][by * comp["blocks_w"] + bx]
                dequant = [source[i] * qtable[_NATURAL_TO_ZIGZAG[i]]
                           for i in range(64)]
                block = _idct(dequant)
                for y in range(8):
                    gy = by * 8 + y
                    if gy >= comp["h_px"]:
                        continue
                    row = gy * comp["w"]
                    for x in range(8):
                        gx = bx * 8 + x
                        if gx < comp["w"]:
                            plane[row + gx] = _clamp(block[y * 8 + x])
        planes.append(plane)

    if len(components) == 1:
        comp = components[0]
        pixels = bytearray()
        for y in range(height):
            sy = min(comp["h_px"] - 1, y * comp["v"] // max_v)
            for x in range(width):
                sx = min(comp["w"] - 1, x * comp["h"] // max_h)
                value = planes[0][sy * comp["w"] + sx]
                pixels.extend((value, value, value))
        return width, height, bytes(pixels)

    if len(components) != 3:
        raise ValueError("jpeg : conversion couleur non prise en charge")

    luma, cb, cr = planes
    yc, cbc, crc = components
    pixels = bytearray()
    for y in range(height):
        sy_y = min(yc["h_px"] - 1, y * yc["v"] // max_v)
        sy_c = min(cbc["h_px"] - 1, y * cbc["v"] // max_v)
        for x in range(width):
            sx_y = min(yc["w"] - 1, x * yc["h"] // max_h)
            sx_c = min(cbc["w"] - 1, x * cbc["h"] // max_h)
            luma_value = luma[sy_y * yc["w"] + sx_y]
            blue = cb[sy_c * cbc["w"] + sx_c] - 128
            red = cr[sy_c * crc["w"] + sx_c] - 128
            pixels.extend((
                _clamp(luma_value + 1.402 * red),
                _clamp(luma_value - 0.344136 * blue - 0.714136 * red),
                _clamp(luma_value + 1.772 * blue),
            ))
    return width, height, bytes(pixels)


if __name__ == "__main__":
    import sys
    width, height, pixels = decode(open(sys.argv[1], "rb").read())
    print("jpeg ok", width, height, len(pixels))
