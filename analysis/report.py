"""Rapport d'analyse HTML + graphiques SVG, généré en Python pur.

Aucune bibliothèque externe : le HTML et le SVG sont du texte écrit à la main.
Le fichier produit s'ouvre directement dans un navigateur.
"""

import math
import os
import time

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _esc(value) -> str:
    """Échappe le texte injecté dans du HTML ou du SVG."""
    return (str(value)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))


def _num(value, digits=2) -> str:
    if value == float("inf"):
        return "inf"
    if value == float("-inf"):
        return "-inf"
    return f"{value:.{digits}f}"


def _bars(rows: list[dict], key: str, label: str, unit: str, color: str) -> str:
    """Un graphique en barres SVG, sans JavaScript ni librairie."""
    finite = [row[key] for row in rows if math.isfinite(row[key])]
    peak = max(finite) if finite else 1.0
    if peak <= 0:
        peak = 1.0

    width = 900
    left = 210
    right = 95
    bar_h = 22
    gap = 9
    top = 34
    height = top + len(rows) * (bar_h + gap) + 16

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}" '
        f'role="img" aria-label="{_esc(label)}">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<text x="12" y="20" font-family="Segoe UI, Arial, sans-serif" '
        f'font-size="14" font-weight="bold" fill="#20334a">{_esc(label)}</text>',
    ]
    for index, row in enumerate(rows):
        value = row[key]
        length = max(0.0, value) / peak * (width - left - right)
        length = min(length, width - left - right)
        y = top + index * (bar_h + gap)
        parts.append(
            f'<text x="12" y="{y + 16}" font-family="Segoe UI, Arial, sans-serif" '
            f'font-size="12" fill="#20334a">{_esc(row["name"])}</text>'
        )
        parts.append(
            f'<rect x="{left}" y="{y}" width="{length:.1f}" height="{bar_h}" '
            f'fill="{color}" rx="3"/>'
        )
        parts.append(
            f'<text x="{left + length + 8:.1f}" y="{y + 16}" '
            f'font-family="Segoe UI, Arial, sans-serif" font-size="12" '
            f'fill="#20334a">{_num(value)} {_esc(unit)}</text>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def _table(rows: list[dict]) -> str:
    columns = (
        ("codec", "name"), ("famille", "family"), ("octets", "original"),
        ("compressé", "compressed"), ("ratio", "ratio"), ("gain %", "saved"),
        ("entropie", "entropy"), ("enc ms", "encode_s"),
        ("déc ms", "decode_s"), ("enc MB/s", "encode_mbs"),
        ("déc MB/s", "decode_mbs"), ("qualité", "quality"),
    )
    parts = ["<table>", "<thead><tr>"]
    for label, _ in columns:
        parts.append(f"<th>{_esc(label)}</th>")
    parts.append("</tr></thead><tbody>")
    for row in rows:
        parts.append("<tr>")
        for _, key in columns:
            value = row[key]
            if key == "encode_s" or key == "decode_s":
                text = _num(value * 1000.0, 2)
            elif isinstance(value, float):
                text = _num(value, 2)
            else:
                text = str(value)
            parts.append(f"<td>{_esc(text)}</td>")
        parts.append("</tr>")
    parts.append("</tbody></table>")
    return "\n".join(parts)


def build_html(rows: list[dict], title: str = "Rapport d'analyse — compression from scratch",
               generated=None) -> str:
    """Construit le rapport complet sous forme de chaîne HTML."""
    if generated is None:
        generated = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())

    exact = sum(1 for row in rows if row["quality"] == "exact")
    lossy = len(rows) - exact

    return "\n".join((
        "<!DOCTYPE html>",
        '<html lang="fr">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f"<title>{_esc(title)}</title>",
        "<style>",
        "body { font-family: Segoe UI, Arial, sans-serif; color: #20334a;",
        "      max-width: 1100px; margin: 32px auto; padding: 0 18px; }",
        "h1 { color: #14425f; } h2 { color: #14425f; margin-top: 32px; }",
        "table { border-collapse: collapse; width: 100%; font-size: 13px; }",
        "th, td { border: 1px solid #c8d4dd; padding: 6px 8px; text-align: right; }",
        "th { background: #e8f0f5; } td:first-child, th:first-child,",
        "td:nth-child(2), th:nth-child(2) { text-align: left; }",
        "code { background: #eef3f6; padding: 2px 5px; border-radius: 3px; }",
        "footer { margin-top: 32px; font-size: 13px; color: #516579; }",
        "</style>",
        "</head>",
        "<body>",
        f"<h1>{_esc(title)}</h1>",
        f"<p>Généré le {_esc(generated)} par <code>python main.py report</code>. ",
        "Tout est calculé par le projet lui-même, sans bibliothèque externe : ",
        "ni NumPy pour les graphiques, ni zlib pour la compression.</p>",
        "<h2>1. Ce que mesure le banc de test</h2>",
        "<p>Dix codecs écrits à la main sont exécutés sur quatre familles de données ",
        "(texte, image, audio, vidéo). Pour chacun : taille avant/après, ratio, gain, ",
        "entropie du flux compressé, temps et débit d'encodage/décodage, puis vérification ",
        "de la reconstruction (SHA-256 si sans perte, PSNR/SNR sinon).</p>",
        f"<p><strong>{len(rows)} codecs testés</strong> : {exact} exacts (SHA-256 identique), ",
        f"{lossy} avec perte (qualité mesurée en dB).</p>",
        "<h2>2. Tableau comparatif</h2>",
        _table(rows),
        "<h2>3. Gain de place</h2>",
        _bars(rows, "saved", "Espace gagné (%)", "%", "#2e7d9b"),
        "<h2>4. Débit d'encodage</h2>",
        _bars(rows, "encode_mbs", "Débit d'encodage (MB/s)", "MB/s", "#6b8e23"),
        "<h2>5. Lecture des résultats</h2>",
        "<ul>",
        "<li><strong>Ratio</strong> = taille initiale / taille compressée. Plus c'est haut, plus c'est compact.</li>",
        "<li><strong>Gain</strong> = pourcentage d'espace économisé.</li>",
        "<li><strong>Entropie</strong> = information moyenne par octet, estimée sur les 4096 premiers octets du flux compressé (0 à 8 bits).</li>",
        "<li><strong>Débit</strong> = octets d'origine traités par seconde ; les temps varient selon la machine.</li>",
        "<li><strong>« exact »</strong> = fichier reconstruit identique ; <strong>dB</strong> = avec perte.</li>",
        "</ul>",
        "<h2>6. Périmètre assumé</h2>",
        "<p>Les vrais formats pris en charge en entrée sont : tout fichier binaire (texte, ",
        "déjà compressé ou inconnu), l'image <code>.ppm</code>, le vrai <code>.png</code> ",
        "décodé par notre DEFLATE, le <code>.jpg</code> séquentiel ou progressif décodé par ",
        "notre Huffman/IDCT, le <code>.bmp</code>, le son <code>.wav</code> PCM 8/16/24/32 bits, ",
        "et la vidéo sous forme de dossier d'images. La détection par signature, contenu puis ",
        "extension nomme explicitement WebP, TIFF, ICO, AVIF, JXL, MKV, GZIP, XZ, RAR, PDF, ",
        "SQLite et bien d'autres ; aucun format n'est refusé. Le H.264 reste un projet à part.</p>",
        "<footer>Rapport généré en Python pur : HTML et SVG écrits directement dans le fichier, ",
        "aucun graphique externe, aucun JavaScript.</footer>",
        "</body>",
        "</html>",
    ))


def write_report(rows=None, path=None, generated=None) -> str:
    """Écrit le rapport et retourne le chemin du fichier créé."""
    if rows is None:
        from analysis.benchmark import run_all
        rows = run_all()
    if path is None:
        path = os.path.join(_ROOT, "rapport_analyse.html")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(build_html(rows, generated=generated))
    return path


if __name__ == "__main__":
    print(write_report())
