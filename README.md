# Analyse d’algorithmes de compression de données — « From Scratch »

Projet d’examen : **implémenter et analyser** des algorithmes de compression en
Python pur, sans bibliothèque externe ni wrapper natif (pas de `numpy`, `PIL`,
`cv2`, `zlib`, `gzip`, `bz2`, `lzma`, `ffmpeg`).

Ce n’est pas un clone de WinRAR : c’est un **banc de test**. Le programme
compresse, décompresse, vérifie la reconstruction et affiche des mesures
comparatives.

## Démarrage

Aucune installation. Python 3 suffit (Windows, Linux, macOS).

```bash
python samples/make_samples.py   # fichiers d'exemple
python main.py selftest          # tous les tests (assert)
python main.py benchmark         # tableau comparatif des 10 codecs
python main.py report            # génère rapport_analyse.html
python main.py probe samples/image.png   # reconnaît le format et le mode
python main.py probe samples/image.jpg   # JPEG séquentiel/progressif décodé maison
python main.py compress deflate samples/texte.txt samples/sortie.df
python main.py decompress deflate samples/sortie.df samples/retour.txt
```

Interface graphique (tkinter, intégré à Python) : l’action, le type de fichier
(filtré) puis le codec sont choisis dans l’ordre ; l’aide complète est dans le
menu **Aide**.

```bash
python ui/app.py
```

Sur Windows, double-clique sur `TESTER.bat` ou `LANCER.bat`.
Sur Linux/macOS : `bash TESTER.sh` ou `bash LANCER.sh`.

## Les 10 codecs

| Famille | Codecs | Contrôle |
|---|---|---|
| Texte / tout fichier | `lz4`, `bzip2`, `deflate`, `brotli` (`BR01`), `lzma` (`LX01`) | SHA-256 identique |
| Image | `png8`, `dct` | exact ou PSNR |
| Audio | `adpcm`, `mdct` (sur vrai `.wav` PCM 8/16/24/32 bits) | SNR |
| Vidéo | `video_i_p` (dossier d’images → `.vd`) | PSNR minimale |

Entrées réelles décodées en Python pur : `.ppm` P6, **vrai `.png`** (notre
DEFLATE RFC 1951 dans `core/png.py`, y compris Adam7 entrelacé, alpha et
niveaux de gris 1/2/4/8/16 bits composés en RGB), **`.jpg` séquentiel ou progressif** (Huffman + IDCT dans
`core/jpeg_io.py`, y compris les scans SOF2 `Ss/Se/Ah/Al`), **`.bmp`** non
compressé (`core/bmp_io.py`), **`.gif` GIF87a/GIF89a** (LZW maison, frames
animées composées dans `core/gif_io.py`), `.wav` PCM 8/16/24/32 bits, et
dossier d’images `.ppm`/`.png`/`.jpg`/`.bmp`/`.gif` (même taille). Le
quantificateur `png8` borne son histogramme à 32 768 seaux, affiche
l’avancement et réécrit un **vrai PNG palette** (chunk `IDAT` au format zlib)
lisible par n’importe quel lecteur. Sur une très grande photo, préfère
`deflate` pour une reconstruction exacte.

Tous les autres formats (`.mp3`, `.ogg`, `.flac`, `.mp4`, `.avi`,
`.mkv`, `.zip`...) sont **acceptés** en mode « Déjà compressé » avec
`lz4`, `bzip2`, `deflate`, `brotli` ou `lzma` : on compresse les octets sans
perte. `python main.py probe <fichier>` indique le format reconnu et le mode
conseillé. La détection teste la signature, puis le contenu (texte UTF-8), puis
l’extension : WebP, TIFF, ICO, JXL, AVIF, MKV, GZIP, XZ, RAR, PDF, SQLite,
exécutables, etc. sont nommés explicitement. Un format inconnu reste accepté
comme binaire. Le H.264/AAC n’est pas décodé : ce serait un décodeur complet,
différent des algorithmes de compression à analyser ici.

`BR01` et `LX01` sont des **variantes pédagogiques** maison inspirées de Brotli
et LZMA, pas des fichiers `.br`/`.xz` officiels.

## Mesures affichées

Taille avant/après, ratio, gain %, entropie, temps d’encodage/décodage, débit
MB/s, SHA-256 (sans perte), PSNR/SNR (avec perte). Le rapport HTML contient les
mêmes données et deux graphiques en barres en **SVG généré par Python**, sans
Matplotlib ni JavaScript.

## Documentation

- [`ANALYSE.md`](ANALYSE.md) — analyse des algorithmes, complexités, résultats,
  limites et résumé pour le dépôt.
- [`GUIDE.md`](GUIDE.md) — guide d’utilisation pas à pas.
- [`docs/github_analysis.md`](docs/github_analysis.md) — conformité avec les
  références GitHub du sujet, y compris les trois dépôts déjà acceptés
  (étudiés, jamais copiés).

Aucun chemin personnel n’apparaît dans le code.
