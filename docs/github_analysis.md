# Analyse de dépôts GitHub de référence

Les dépôts ci-dessous ont été clonés dans un dossier temporaire hors du projet,
lus et analysés, puis supprimés. Aucun code n’a été copié : seules les idées
algorithmiques et les choix de conception ont servi de modèle.

## Dépôts analysés

| Dépôt | Contenu pertinent |
|---|---|
| `DmShums/compression_algorithms` | Huffman, LZ77, LZW, Deflate sous forme de notebook |
| `dannyblaker/learn-compression-algorithms-with-python` | RLE, Huffman, LZ77, LZW, arithmétique, BWT+MTF+RLE |
| `simondotm/lz4enc-python` | LZ4 (port de smallz4) et Huffman canonique |
| `Thyran85/Tech_Compression` | Dépôt déjà accepté à l’examen : IHM Tkinter + moteur qui délègue image/audio/vidéo à Pillow, NumPy et FFmpeg |
| `Jadensan999/compression` | Second dépôt accepté : application Tkinter, conteneur `.bin`, détection multi-critères, codecs pilotés par Pillow/FFmpeg/7z |
| `Nau-stack-110/CodecScope` | Troisième dépôt accepté : banc Streamlit, 17 pipelines, métriques riches, détection par signatures + ffprobe |

## Points repris comme modèle

### 1. Huffman canonique plutôt qu’un arbre sérialisé

`simondotm/huffman.py` convertit les longueurs de codes en codes canoniques
triés par `(longueur, symbole)`. Le décodeur reconstruit les codes à partir
du seul tableau des longueurs, sans transmettre l’arbre.

Notre `core/huffman.py` fait le même choix : `canonical_codes(lengths)` et
`HuffmanTable.read()` reconstruisent la table depuis les longueurs. En revanche,
`dannyblaker` sérialise l’arbre en préfixant chaque nœud interne par `0` et
chaque feuille par `1` — plus simple à écrire, mais plus coûteux en en-tête.
Notre approche est plus proche de Deflate/PNG.

### 2. Longueur du flux transmise explicitement

Les trois dépôts stockent la taille non compressée dans l’en-tête. C’est
indispensable : le bit-packing ajoute des bits de padding, et le décodeur doit
savoir exactement combien de symboles lire.

Tous nos conteneurs font de même : `BZS1`, `DF01`, `JDS1`, `AD01`, `AM01`,
`VD01`. Le cas `AM01` montre pourquoi c’est critique : sans `count`, les
derniers échantillons seraient ambigus après le padding Huffman.

### 3. BWT avec index primaire

`dannyblaker/burrows_wheeler.py` calcule les rotations, les trie, extrait la
dernière colonne et conserve `original_index`. Notre `text_bzip2.py` utilise un
suffix array par doubling (plus rapide que de trier toutes les rotations) mais
conserve exactement le même principe : `primary` remplace le symbole sentinelle.

Le dépôt applique ensuite MTF puis un RLE optimisé pour les zéros. Notre RLE est
plus général (échappement `255` pour n’importe quel symbole et runs > 255), ce
qui évite d’ambigüiser les données contenant des `0` littéraux.

### 4. LZ77 : recherche glissante vs hash chain

`dannyblaker/lz77_compression.py` parcourt tout le buffer de recherche pour
chaque position (`search_buffer_size = 1024`, `lookahead = 18`). C’est
pédagogique mais O(n × fenêtre). Notre `core/lz77.py` indexe les triplets par
hash et suit une chaîne de candidats, ce qui restait nécessaire pour que le
benchmark sur 3000+ octets reste rapide.

Les deux produisent des tokens `(distance, longueur, littéral)` — même modèle
conceptuel, sérialisation différente.

### 5. LZ4 : le détail du token

`simondotm/lz4enc.py` confirme les constantes que nous avions retenues :
`MinMatch = 4`, `MaxDistance = 65535`, offsets sur 2 octets, et le token dont
le nibble bas encode `match_len - 4`. C’est exactement la convention de
`codecs/text_lz4.py`. Le dépôt utilise un parsing optimal (slow en Python) ;
notre version greedy suffit pour un usage pédagogique.

### 6. Deflate = LZ77 + Huffman

Le notebook de `DmShums` décrit le pipeline exact que nous avons implémenté :
LZ77 puis deux tables Huffman distinctes (littéraux/longueurs et distances).
Notre `text_deflate.py` reprend cette structure avec les tables de longueurs
`257..285` et de distances `0..29`.

## Comparaison avec `Thyran85/Tech_Compression`

Ce dépôt a été cloné puis lu intégralement avant la correction du décodage JPEG
progressif. Il sert de référence de **présentation** (architecture en couches,
IHM soignée), pas de référence algorithmique : son `requirements.txt` demande
`numpy`, `Pillow` et `pillow-jxl-plugin`, et `media_engine.py` appelle FFmpeg,
Brotli et LZ4 natifs. Son README précise lui-même qu’il configure les outils
sans réimplémenter leurs algorithmes.

| Aspect | `Tech_Compression` | Notre projet |
|---|---|---|
| Algorithmes | Wrappers Pillow/FFmpeg + `lzma`/`bz2` stdlib | Huffman, LZ77, BWT, range coder, DCT/MDCT, DEFLATE/PNG, JPEG, BMP écrits à la main |
| Formats image | Entrée JPEG via `Image.open()` : le progressif passe par Pillow | PPM/PNG/JPEG séquentiel **et progressif SOF2**/BMP/**GIF animé LZW** décodés par notre code |
| Vérification | Aucun SHA-256 | SHA-256 pour le sans perte, PSNR/SNR/MSE pour le avec perte |
| Banc de test | Aucun benchmark ni rapport | 10 codecs comparés + rapport HTML/SVG Python pur |
| Aide intégrée | Aucun menu Aide | 10 rubriques dans le menu **Aide**, dont un test rapide JPEG/MP4 |
| Filtres de dialogue | Aucun `filetypes` | Filtres par famille et par extension dans les dialogues |
| Journal IHM | `queue.Queue` + `after()` depuis un thread | Même modèle adopté ici pour éviter d’écrire dans Tk depuis un thread |

Les points repris sont uniquement organisationnels : séparation claire des
couches, file de messages thread-safe, fenêtre qui s’adapte à l’écran. Aucun
fichier du dépôt n’a été copié, et aucune dépendance externe n’a été ajoutée.

## Comparaison avec `Jadensan999/compression` et `Nau-stack-110/CodecScope`

Ces deux dépôts ont aussi été acceptés à l’examen. Ils sont donc utiles comme
**modèles de couverture des formats**, mais pas comme modèles algorithmiques.

| Aspect | `Jadensan999/compression` | `Nau-stack-110/CodecScope` | Notre projet |
|---|---|---|---|
| Interface | Tkinter, fenêtre unique | Streamlit | Tkinter, menu **Aide** complet |
| Dépendances | Pillow, NumPy, scikit-image, brotli, lz4, OpenCV annoncé | Streamlit, NumPy, Pillow, SciPy, scikit-image, brotli, lz4, py7zr | **Aucune** hors stdlib autorisée |
| Outils externes | ffmpeg, ffprobe, 7z, cjxl/djxl, c44/ddjvu | ffmpeg, ffprobe, 7z, cjb2/ddjvu, ImageMagick | **Aucun** |
| Algorithmes | Wrappers ; aucun codec maison | Wrappers ; recherche de paramètres et métriques mais pas de primitives | Huffman, LZ77, BWT, range coder, DCT/MDCT, DEFLATE/PNG, JPEG, BMP écrits à la main |
| Formats | Beaucoup d’extensions ; fichier binaire inconnu refusé ; GIF = frame 0 | Beaucoup de signatures ; repli générique binaire ; GIF = frame 0 | Signature + contenu + extension ; GIF LZW complet ; **aucun refus** |
| JPEG progressif | Passe via Pillow, non traité explicitement | Passe via Pillow/ffmpeg, pas de marqueur SOF2 explicite | SOF2 décodé par notre Huffman/IDCT |
| Vérification | Conteneur `.bin` avec checksum SHA-256, égalité octets par `filecmp` | SHA-256 affiché, égalité octets/pixels | `sha256(original) == sha256(reconstruit)` pour le sans perte |
| Tests | `unittest`, 34 méthodes | Aucun test `assert` | 20 fichiers de tests en `assert` nus |
| Verdict | Hors-sujet strict, mais accepté | Hors-sujet strict, mais accepté | **Dans le sujet** : plus pédagogique que les deux |

Leur point fort commun est la **détection exhaustive** : extension, signature,
puis outil d’analyse. Nous en gardons le principe, mais nous le réimplémentons
sans dépendance dans `core/media_probe.py` :

1. signature binaire d’abord (PNG, JPEG même progressif, BMP, RIFF/WAVE/AVI,
   GIF, TIFF, ICO, WebP, JXL, AVIF/HEIC, MP4, MKV/WebM, FLAC, Ogg, MP3, ZIP,
   GZIP, XZ, 7z, RAR, TAR, PDF, MIDI, etc.) ;
2. heuristique de contenu ensuite (UTF-8 imprimable → texte) ;
3. extension du nom de fichier en dernier recours ;
4. sinon `binaire inconnu`, **traité comme n’importe quels octets**, jamais refusé.

Ils sont acceptés parce que le correcteur a jugé l’ensemble du travail
pertinent (interface, métriques, banc de test). Cela ne rend pas leurs dépendances
autorisées par le cahier des charges. Notre projet n’est donc **pas hors sujet** :
il couvre les mêmes formats utiles tout en respectant la contrainte « from
scratch » qu’eux contournent par des bibliothèques ou des exécutables.

## Vérification ligne par ligne : décodent-ils réellement TOUS les formats ?

La question posée était conditionnelle : si les trois dépôts amis décodent
tout en pixels/échantillons **avec leur propre code**, alors notre projet serait
hors sujet ; sinon, on garde notre approche. Verdict après relecture complète :
**NON, aucun des trois ne le fait.**

| Format | `Tech_Compression` | `Jadensan999/compression` | `Nau-stack-110/CodecScope` | Notre projet |
|---|---|---|---|---|
| JPEG progressif | Pillow/libjpeg `media_engine.py:305` | Pillow `compress_image.py:47`, `metrics.py:42` | Pillow/FFmpeg `image.py:147`, `utils.py:319` | Huffman + IDCT maison `core/jpeg_io.py` |
| GIF animé | `.gif` absent de `models.py:8-12` → traité comme texte `models.py:78` | frame 0 seule, aucun `n_frames`/`seek` dans le dépôt | `n_frames` lu en métadonnée `utils.py:323`, mais une seule image chargée `image.py:147` | LZW maison, **toutes les frames** composées `core/gif_io.py` |
| MP4 / H.264 / AAC | FFmpeg par `subprocess.run` `media_engine.py:83`, transcodage `:447` | FFmpeg `ffmpeg_tools.py:22` | FFmpeg `utils.py:74`, `metrics.py:527` | octets du conteneur reconstruits à l’identique |
| MP3 / OGG / FLAC | FFmpeg `media_engine.py:101` | FFmpeg `compress_audio.py:64` | FFmpeg `metrics.py:333` | octets reconstruits à l’identique ; WAV PCM décodé maison |
| WAV | FFmpeg `media_engine.py:101` | FFmpeg + `wave` `metrics.py:80` | FFmpeg `metrics.py:333` | `read_wav()` maison dans `core/formats.py` |
| ZIP / archives | blob recompressé + 7z externe `media_engine.py:245-275` | refus `media.py:140` | blob `lossless.py:211-345` | blob sans perte, jamais refusé |
| Binaire inconnu | classé texte `models.py:78` | refus `media.py:140` | blob `utils.py:311` | blob `binaire inconnu`, jamais refusé |

Ils obtiennent parfois de vrais pixels ou de vrais échantillons, mais toujours
par `Image.open()` ou `subprocess.run(["ffmpeg", ...])`. **Aucun d’eux n’écrit
Huffman, LZ77, BWT, DCT ou LZW.** Leurs README et `requirements.txt` déclarent
Pillow, NumPy, SciPy, scikit-image, brotli, lz4, py7zr, FFmpeg/ffprobe et 7z.

Donc, selon ta propre règle : on accepte leur couverture de formats, mais on ne
copie pas leur méthode. Nous sommes même au-dessus sur deux points précis : le
JPEG progressif est décodé par notre code et le GIF animé est entièrement décodé
alors qu’eux ne gardent que la première image, voire le classent comme texte.

## Ce que nous n’avons pas repris

- `heapq`, `collections`, `argparse`, `typing`, `unittest`/`pytest` : interdits
  par le cahier des charges ou hors liste autorisée. Notre Huffman trie une
  petite liste de nœuds, nos tests sont des `assert` nus.
- Le port LZ4 de `simondotm` est Python 2 et dépend de `profile` : incompatible.
- Le range coder arithmétique est bien présent (`core/range_coder.py`). Le LZW
  n’était pas dans la liste de départ, mais il a été ajouté **sans dépendance**
  dans `core/gif_io.py` précisément pour décoder le GIF animé en pixels.
- Aucune structure de classe n’a été copiée ; nos modules restent des
  fonctions courtes avec des noms simples.

## Références supplémentaires citées dans le sujet

Le sujet mentionne aussi les dépôts suivants. Ils n’ont pas été copiés.
Les principes déjà couverts par notre projet sont indiqués ci-dessous.

| Référence | Principe | État dans notre projet |
|---|---|---|
| `nayuki/Reference-Huffman-coding` | Huffman canonique, zéro dépendance | ✅ `core/huffman.py` fait le même choix, écrit à la main |
| `pynflate/pynflate`, `pfalcon/pyflate` | DEFLATE pur Python | ✅ principe LZ77 + deux Huffman dans `text_deflate.py`, mais conteneur `DF01` maison, pas un flux zlib byte-compatible |
| `julyanserra/Basic-LZ77-in-Python`, `senderh55/LZ77_huffman_encoding` | LZ77 + Huffman lisible | ✅ `core/lz77.py` et `text_deflate.py` |
| `pfalcon/pyflate` (logique bzip2) | BWT + MTF + RLE + Huffman | ✅ chaîne complète dans `text_bzip2.py`, conteneur `BZS1` maison |
| `sidney/brotlidecpy`, `pothos/brotlipython` | Brotli pur Python (RFC 7932) | ✅ variante pédagogique dans `text_brotli.py` : LZ77 + range coder + contextes par octet précédent, conteneur `BR01` maison, pas un `.br` RFC 7932 |
| `ionescu007/minlzma` | LZMA/LZMA2 + range coder dans XZ | ✅ variante pédagogique dans `text_lzma.py` : fenêtre glissante + range coder binaire + état/arbre, conteneur `LX01` maison, pas un `.xz` officiel |
| Gist `weigon/43e217...` | LZ4 bloc, token 4+4 bits, offset 16 bits | ✅ `text_lz4.py` respecte exactement ce format, encodeur à table de hachage écrit à la main |

### Précision importante pour le rapport GitHub

Nos conteneurs `DF01`, `BZS1`, `BR01`, `LX01`, `JDS1`, `AD01`, `AM01`, `VD01`
sont **nos propres formats**. Ils suivent les mêmes principes que
DEFLATE/Bzip2/Brotli/LZMA/PNG/LZ4, mais ne sont pas des fichiers zlib, gzip,
bzip2, `.br`, `.xz` ou png « officiels ». C’est volontaire : aucun wrapper natif
n’est utilisé.

Brotli et LZMA sont bien présents dans les 10 codecs du projet. Le moteur commun
`core/range_coder.py` fournit le codage par plages adaptatif utilisé par les deux
variantes ; aucun module natif `zlib`, `bz2` ou `lzma` n’est importé.

## Conclusion

Les dépôts confirment que nos choix (Huffman canonique, taille explicite,
index primaire BWT, hash chain LZ77, token LZ4 à nibble) sont les choix
standards pour une implémentation « from scratch ». Les trois dépôts déjà
acceptés montrent qu’une interface soignée et une large couverture de formats
sont appréciées ; nous reprenons cette couverture, mais pas leurs dépendances.
Aucun fichier de ces dépôts n’est présent dans le projet final.
