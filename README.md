# Analyse d’algorithmes de compression — From Scratch

Banc de test pédagogique en **Python pur** : 10 codecs écrits à la main, sans
`numpy`, `PIL`, `cv2`, `zlib`, `gzip`, `bz2`, `lzma` ni FFmpeg.

Ce n’est pas un clone de WinRAR. On compresse, on décompresse, on vérifie la
reconstruction (SHA-256 ou PSNR/SNR) et on compare les résultats.

## Démarrage

Python 3 suffit (Windows, Linux, macOS), aucune installation.

```bash
python samples/make_samples.py
python main.py selftest
python main.py benchmark
python main.py report
python main.py probe samples/image.png
python main.py compress deflate samples/texte.txt samples/sortie.df
python main.py decompress deflate samples/sortie.df samples/retour.txt
python ui/app.py
```

Windows : `TESTER.bat` / `LANCER.bat`. Linux/macOS : `bash TESTER.sh` / `bash LANCER.sh`.

## Les 10 codecs

| Famille | Codecs | Vérification |
|---|---|---|
| Tout fichier | `lz4`, `bzip2`, `deflate`, `brotli` (`BR01`), `lzma` (`LX01`) | SHA-256 identique |
| Image | `png8`, `dct` | exact ou PSNR |
| Audio | `adpcm`, `mdct` (WAV PCM 8/16/24/32 bits) | SNR |
| Vidéo | `video_i_p` (dossier d’images → `.vd`) | PSNR minimale |

## Formats décodés en Python pur

`.ppm` P6, vrai `.png` (DEFLATE maison, Adam7, alpha, `tRNS`, 1/2/4/8/16 bits),
`.jpg` séquentiel et progressif (Huffman + IDCT), `.bmp` non compressé,
`.gif` animé (LZW maison, toutes les frames composées), `.wav` PCM et dossier
d’images `.ppm`/`.png`/`.jpg`/`.bmp`/`.gif`.

`png8` réduit les couleurs et réécrit un **vrai PNG palette** lisible par tous
les lecteurs. Sur une très grande photo, préfère `Déjà compressé` + `deflate`
pour une reconstruction exacte.

Les autres formats (`.mp3`, `.ogg`, `.flac`, `.mp4`, `.avi`, `.mkv`, `.zip`,
`.pdf`...) sont acceptés avec `lz4`/`deflate`/`brotli`/`lzma`/`bzip2` : les
octets sont reconstruits exactement. Le H.264/AAC n’est pas décodé ; c’est une
limite assumée. `python main.py probe <fichier>` indique le mode conseillé.

`BR01` et `LX01` sont des variantes pédagogiques, pas des `.br`/`.xz` officiels.

## Mesures

Taille, ratio, gain %, entropie (estimée sur 4096 octets), temps, débit MB/s,
SHA-256 pour le sans perte, PSNR/SNR pour le avec perte. Le rapport HTML contient
les mêmes données et des graphiques SVG générés par Python, sans Matplotlib.

## Documentation

- [`ANALYSE.md`](ANALYSE.md) — algorithmes, complexités, résultats, limites.
- [`GUIDE.md`](GUIDE.md) — guide d’utilisation pas à pas.
- [`docs/github_analysis.md`](docs/github_analysis.md) — comparaison avec les dépôts de référence.

Aucun chemin personnel n’apparaît dans le code.
