# Analyse des dépôts GitHub de référence

Les dépôts ci-dessous ont été clonés hors du projet, lus puis supprimés.
Aucun code n’a été copié : seuls les principes algorithmiques et les choix
d’interface ont servi de modèle.

## Dépôts étudiés

| Dépôt | Contenu pertinent |
|---|---|
| `DmShums/compression_algorithms` | Huffman, LZ77, LZW, Deflate en notebook |
| `dannyblaker/learn-compression-algorithms-with-python` | RLE, Huffman, LZ77, LZW, arithmétique, BWT+MTF+RLE |
| `simondotm/lz4enc-python` | LZ4 et Huffman canonique |
| `Thyran85/Tech_Compression` | Dépôt accepté : IHM Tkinter, mais Pillow/NumPy/FFmpeg |
| `Jadensan999/compression` | Dépôt accepté : Tkinter, conteneur `.bin`, Pillow/FFmpeg/7z |
| `Nau-stack-110/CodecScope` | Dépôt accepté : Streamlit, 17 pipelines, ffmpeg/ffprobe |

## Principes repris

- **Huffman canonique** : on transmet les longueurs, pas l’arbre sérialisé
  (`core/huffman.py`), comme dans DEFLATE/PNG.
- **Taille non compressée explicite** dans tous nos conteneurs : le padding
  Huffman rend le dernier symbole ambigu sinon.
- **BWT avec index primaire**, MTF puis RLE : même chaîne que bzip2, avec un
  suffix array par doubling et un RLE plus général.
- **LZ77 à hash chain** : recherche indexée plutôt qu’un scan complet de la
  fenêtre, pour rester rapide sur 3000+ octets.
- **LZ4** : token à nibbles 4+4, `MinMatch=4`, offset sur 2 octets.
- **Deflate** : LZ77 + deux tables Huffman distinctes, longueurs 257..285 et
  distances 0..29.

## Comparaison avec les trois dépôts déjà acceptés

| Aspect | Les trois dépôts | Notre projet |
|---|---|---|
| Dépendances | Pillow, NumPy, SciPy, Streamlit, brotli, lz4, py7zr | **Aucune** hors stdlib autorisée |
| Outils externes | ffmpeg, ffprobe, 7z, ImageMagick | **Aucun** |
| Algorithmes | Wrappers ; pas de primitives écrites à la main | Huffman, LZ77, BWT, range coder, DCT/MDCT, DEFLATE/PNG, JPEG, BMP, LZW |
| JPEG progressif | Passe par Pillow/FFmpeg | SOF2 décodé par notre Huffman + IDCT |
| GIF animé | Frame 0 seule, ou classé comme texte | LZW maison, **toutes les frames** composées |
| MP3 / MP4 / ZIP | FFmpeg, 7z ou refus | Octets reconstruits exactement, jamais refusé |
| Vérification | SHA-256 ou égalité selon le dépôt | SHA-256 pour le sans perte, PSNR/SNR sinon |
| Tests | `unittest` ou aucun | Tests `assert` nus |
| Verdict | Acceptés mais hors-sujet strict | **Dans le sujet** : from scratch |

## Décodent-ils réellement TOUS les formats ?

La question posée était conditionnelle : si les trois dépôts décodent tout eux-mêmes
en pixels/échantillons, notre projet serait hors sujet ; sinon notre approche
reste valide.

**Verdict après relecture : NON, aucun des trois ne le fait.**

| Format | Eux | Nous |
|---|---|---|
| JPEG progressif | `Image.open()` / ffmpeg | Huffman + IDCT maison |
| GIF animé | Frame 0 ou texte | LZW maison, frames composées |
| MP4 / H.264 / AAC | `subprocess` ffmpeg | Conteneur reconstruit à l’identique |
| MP3 / OGG / FLAC | ffmpeg | Octets reconstruits à l’identique |
| WAV | ffmpeg + module `wave` | `read_wav()` maison |
| ZIP / binaire inconnu | 7z, blob ou refus | Blob sans perte, jamais refusé |

Ils obtiennent parfois de vrais pixels, mais toujours via une bibliothèque ou
un exécutable externe. **Aucun n’écrit Huffman, LZ77, BWT, DCT ou LZW.**
Selon la règle posée, notre approche est donc acceptée ; nous sommes même au-dessus
sur le JPEG progressif et le GIF animé.

## Ce que nous n’avons pas repris

- `heapq`, `collections`, `argparse`, `unittest`/`pytest` : hors liste autorisée.
- Le port LZ4 de `simondotm` (Python 2, dépendance à `profile`).
- Le range coder arithmétique est bien présent dans `core/range_coder.py` ; le
  LZW a été ajouté sans dépendance dans `core/gif_io.py` pour le GIF animé.
- Aucune classe ni structure de ces dépôts n’a été copiée.

Nos conteneurs `DF01`, `BZS1`, `BR01`, `LX01`, `JDS1`, `AD01`, `AM01`, `VD01`
suivent les mêmes principes que DEFLATE/Bzip2/Brotli/LZMA/PNG/LZ4, mais ne sont
pas des fichiers officiels. C’est volontaire pour rester from scratch.

## Conclusion

Les dépôts confirment que nos choix sont standards pour une implémentation
from scratch. Les trois dépôts acceptés montrent qu’une interface soignée et une
large couverture de formats sont appréciées : nous reprenons cette couverture,
mais pas leurs dépendances. Aucun fichier de ces dépôts n’est présent dans le
projet final.
