# Analyse d’algorithmes de compression de données — « From Scratch »

## 1. Le but du projet, simplement

Le projet ne consiste pas seulement à « faire un programme qui compresse ».
Il demande **deux choses** :

1. **Écrire soi-même** les algorithmes de compression, en Python pur,
   sans bibliothèque externe et sans wrapper natif.
2. **Analyser** ces algorithmes : expliquer comment ils marchent, les comparer,
   mesurer le gain et la qualité, et dire pourquoi on choisit tel codec pour tel
   type de fichier.

« From scratch » veut dire : **je code l’algorithme moi-même**.
Ça ne veut pas dire : je refuse les formats de fichiers réels.
Le livrable doit donc contenir **du code qui tourne** et **cette analyse**.

Concrètement, l’application est un **banc de test (benchmark)**, pas un clone
de WinRAR : elle charge des données, choisit un ou plusieurs algorithmes,
compresse/décompresse pour prouver la reconstruction, puis affiche un tableau
de mesures. C’est exactement le cœur du sujet. C’est un **projet d’examen à
déposer sur GitHub** (aucune soutenance n’est supposée) : le lien du dépôt
et ce fichier constituent la partie « analyse ».

Règle suivie : **80 % effort algorithmes + métriques, 20 % interface**.
L’interface utilise uniquement `tkinter`, intégré à Python, donc aucun paquet
à installer. Le CLI (`python main.py ...`) fonctionne tout seul et reste la
voie la plus sûre.

---

## 2. Ce qui est livré

| Partie | Où | Rôle |
|---|---|---|
| Moteurs de base | `core/` | Bitstream, Huffman, LZ77, CRC, DCT/MDCT, range coder, DEFLATE RFC 1951 + PNG (`core/png.py`), JPEG séquentiel et progressif (`core/jpeg_io.py`), BMP (`core/bmp_io.py`), détection de format (`core/media_probe.py`) |
| 10 codecs | `codecs/` | lz4, bzip2, deflate, brotli, lzma, png8, dct, adpcm, mdct, video |
| Mesures | `analysis/metrics.py`, `analysis/benchmark.py` | SHA-256, MSE, PSNR, SNR, ratio, gain, entropie, temps, débit |
| Rapport | `analysis/report.py` | `rapport_analyse.html` : tableaux + graphiques SVG générés en Python pur |
| Tests | `tests/` | `assert` partout, lancés par `python main.py selftest` |
| Interface | `ui/app.py` | Action → type de fichier → codec filtré → Entrée/Sortie → aide complète |
| Démonstration | `main.py`, `TESTER.bat`, `TESTER.sh`, `samples/` | compresser, décompresser, benchmark, rapport |
| Analyse | ce fichier + `GUIDE.md` + `docs/github_analysis.md` | explications et comparaison |

Aucun import de `zlib`, `gzip`, `bz2`, `lzma`, `numpy`, `PIL`, `cv2`, `ffmpeg`.

---

## 3. Les algorithmes analysés

| Codec | Algorithme écrit à la main | Complexité (ordre de grandeur) | Point fort | Limite |
|---|---|---|---|---|
| `lz4` | LZ77 + tokens 4+4 bits, table de hachage, offset 16 bits | O(n) | Très rapide | Moins compact que Huffman |
| `bzip2` | BWT (suffix array) → MTF → RLE → Huffman | O(n log n) | Très compact sur texte | Plus lent, mémoire plus grande |
| `deflate` | LZ77 + deux tables de Huffman canoniques | O(n × fenêtre) | Bon compromis, base de PNG/ZIP | Plus lent que LZ4 |
| `brotli` | LZ77 + range coder + contexte de l’octet précédent (`BR01`) | O(n) | Compact, contexte adaptatif | Variante maison, pas un `.br` RFC 7932 |
| `lzma` | Fenêtre glissante + range coder binaire + état/arbre (`LX01`) | O(n) | Très compact sur répétitions | Variante maison, pas un `.xz` officiel |
| `png8` | Réduction de palette (median cut) + filtres PNG + notre Deflate | O(n × couleurs) | Exact à 256 couleurs | Perte de couleurs si palette trop petite |
| `dct` | DCT 2D 8×8, quantification, zigzag, Huffman | O(n) par bloc | Forte compression image | Avec perte (PSNR) |
| `adpcm` | Quantification différentielle 4 bits | O(n) | Très simple et rapide | Qualité sonore faible |
| `mdct` | MDCT avec recouvrement, quantification, Huffman | O(n log n) | Bien meilleur que ADPCM sur musique | Avec perte (SNR) |
| `video` | Images I complètes + images P (mouvement, SAD 16×16) | O(n) par image | Exploite la redondance temporelle | Entrée = dossier d’images, pas de H.264 décodé |

### Pourquoi plusieurs familles ?

- **Texte / binaire** : on veut une reconstruction **exacte**. Contrôle : SHA-256.
- **Image** : on accepte une perte pour gagner beaucoup de place. Contrôle : PSNR.
- **Son** : pareil, contrôle : SNR/MSE.
- **Vidéo** : image + temps. Contrôle : PSNR minimale sur les images.

---

## 4. Résultats mesurés (benchmark sur les exemples)

```text
codec      family     orig  packed  ratio saved%     H  enc_ms  dec_ms enc_MB/s dec_MB/s      quality
lz4        text       1760      62  28.39   96.5  4.82    1.50    0.22     1.17     8.07        exact
bzip2      text       1760     130  13.54   92.6  5.69   27.04    1.55     0.07     1.13        exact
deflate    text       1760     152  11.58   91.4  4.91    3.36    0.35     0.52     5.09        exact
brotli     text       1760      94  18.72   94.7  5.95    8.33    2.12     0.21     0.83        exact
lzma       text       1760      94  18.72   94.7  6.15    4.52    1.87     0.39     0.94        exact
png8       image     12301     301  40.87   97.6  6.05   23.93    2.73     0.51     4.50        exact
dct        image     12301     232  53.02   98.1  6.66   21.19   31.82     0.58     0.39      37.0 dB
adpcm      audio      8044    2020   3.98   74.9  5.42    5.43   10.01     1.48     0.80      28.1 dB
mdct       audio      8044     762  10.56   90.5  3.44  102.53   51.88     0.08     0.16      23.1 dB
video_i_p  video     98408    3589  27.42   96.4  7.53 3381.26  190.43     0.03     0.52  27.2 dB min
```

`H` = entropie du flux compressé ; `enc_ms`/`dec_ms` = temps ; `MB/s` = débit.
Les temps dépendent de la machine, les tailles et les dB sont reproductibles.

Lecture : `deflate` compresse 11,58 fois, `dct` 53 fois mais avec perte,
`adpcm` seulement 4 fois parce que le son est déjà très peu redondant.
`lz4` est le plus rapide à encoder ; `video` est le plus lent car il cherche
des blocs de mouvement sur 8 images.

Le même tableau, plus deux graphiques en barres, est généré automatiquement
dans `rapport_analyse.html` par `python main.py report` (ou le bouton
**Rapport HTML**). Le HTML et le SVG sont écrits par `analysis/report.py` :
aucun Matplotlib, aucun JavaScript, aucune bibliothèque externe.

Vérification réelle faite sur un fichier PHP de 243 929 octets :
- compressé en 51 968 octets avec `deflate` ;
- gain 78,7 % ;
- décompressé puis comparé : **SHA-256 identique**.

---

## 5. Les formats d’entrée : chaque format a un mode de traitement

Le programme ne refuse pas un format : il reconnaît sa signature
(`core/media_probe.py`) et indique s’il peut reconstruire des données brutes
(pixels/échantillons) ou s’il doit compresser les octets tels quels.

### Décodés en Python pur

- **Texte / binaire** : n’importe quel fichier d’octets.
- **PPM P6** : lu directement par `core/formats.py`.
- **PNG** : vrai `.png` lu/écrit par `core/png.py` (DEFLATE RFC 1951 maison,
  en-tête zlib, Adler-32, filtres 0 à 4). Aucun `zlib`.
- **JPEG séquentiel et progressif** : vrai `.jpg` lu par `core/jpeg_io.py`
  (marqueurs, tableaux Huffman, zigzag, quantification, IDCT 2D, YCbCr,
  sous-échantillonnage 4:2:0/4:2:2/4:4:4, marqueurs RSTn). Le mode progressif
  (SOF2) décode les scans DC/AC, la sélection spectrale `Ss/Se` et les passes
  d’approximation successive `Ah/Al` ; plus aucun JPEG n’est renvoyé en binaire.
- **BMP** : `.bmp` non compressé 8/24/32 bits lu/écrit par `core/bmp_io.py`.
- **WAV PCM** : vrai `.wav` PCM 8/16/24/32 bits, mono ou stéréo, lu par
  `core/formats.py` (les échantillons sont normalisés sur 16 bits).
- **GIF animé** : `core/gif_io.py` décode le LZW GIF87a/GIF89a et recompose
  toutes les frames sur le canevas (transparence et dispositions 0/1/2/3).
  `decode_frames()` expose toutes les images ; `png8` et `dct` utilisent la
  dernière image composée, comme une photo.
  Aucun des trois dépôts amis ne le fait : ils ne lisent que la frame 0 via
  Pillow, ou traitent le `.gif` comme un octet opaque.
- **Vidéo** : dossier d’images `.ppm`/`.png`/`.jpg`/`.bmp`/`.gif`, compressé en un
  seul `.vd`. Les formats d’images peuvent être mélangés, mais les images doivent
  avoir la même taille (contrainte du codec I/P).

### Acceptés en mode « Déjà compressé »

| Format reconnu par signature | Traitement |
|---|---|
| `.webp`, `.tif`, `.ico`, `.avif`, `.heic`, `.jxl`, `.jp2`, `.psd`, `.qoi`, `.djvu` | Octets compressés sans perte ; le nom exact du format est affiché. Le `.gif`, lui, est décodé en pixels (ligne plus haut) |
| `.mp3`, `.ogg`/Opus/Vorbis/Theora, `.flac`, `.m4a`/AAC, `.wma`, `.ac3`, `.dts`, `.amr`, `.aiff`, `.ape`, `.wv`, `.mid` | Octets compressés sans perte ; la signature donne la version, la couche, la fréquence ou les canaux quand c’est disponible |
| `.mp4`/MOV, `.avi`, `.mkv`/WebM, `.flv`, `.ts`, `.wmv`, `.mpg` | Octets compressés sans perte ; la durée ou le nombre d’images est lu dans l’en-tête quand c’est possible |
| `.zip`, `.gz`, `.bz2`, `.xz`, `.7z`, `.rar`, `.tar`, `.iso` | Archives déjà compressées : octets compressés sans perte |
| `.pdf`, base SQLite, exécutables ELF/PE, `.svg`, `.csv`, `.json`, tout texte UTF-8 | Document ou binaire : octets compressés sans perte |
| Signature inconnue | `binaire inconnu` traité comme n’importe quels octets, **jamais refusé** |

Quand la signature est absente ou ambiguë, `core/media_probe.py` utilise
l’extension fournie par le nom de fichier (`image.webp`, `film.mkv`,
`Archive.ZIP`, ...) pour annoncer la famille, puis applique le même mode binaire.
C’est l’idée de couverture des formats des dépôts acceptés, réimplémentée ici
sans Pillow, NumPy ni ffprobe.

Le H.264/AAC d’un `.mp4` n’est pas décodé par le codec vidéo : ce serait un
décodeur complet, distinct des algorithmes de compression à analyser ici.
Le fichier `.mp4` reste accepté et reconstruit exactement (SHA-256).

`python main.py probe <fichier>` affiche le format détecté, ses métadonnées et
le mode conseillé. Ce n’est pas un refus de « from scratch » : c’est un choix
de périmètre explicite et documenté.

---

## 6. Lien avec les références demandées

| Référence | Ce qui a été étudié | Ce qui est dans le projet |
|---|---|---|
| `nayuki/Reference-Huffman-coding` | Codes canoniques, construction de l’arbre | `core/huffman.py` (écrit à la main) |
| `pynflate`, `pfalcon/pyflate` | DEFLATE, blocs Huffman | `core/png.py` (inflate) + `codecs/text_deflate.py` |
| LZ77 + Huffman simples | Tokens littéral/match | `core/lz77.py` |
| BWT → MTF → RLE → Huffman | Chaîne bzip2 | `codecs/text_bzip2.py` |
| `brotlidecpy`, `brotlipython` | Range coder + contextes | `codecs/text_brotli.py` (`BR01`) |
| `minlzma`, XZ | Range coder binaire + état | `codecs/text_lzma.py` (`LX01`) + `core/range_coder.py` |
| Gist LZ4 `weigon` | Tokens 4+4 bits, offset 16 bits | `codecs/text_lz4.py` |
| `Thyran85/Tech_Compression` | Dépôt déjà accepté : couches domaine/application/infrastructure, IHM Tkinter, journal thread-safe | Architecture plus claire, file de messages `queue.Queue` + `after()`, filtres de fichiers ; ses dépendances Pillow/NumPy/FFmpeg ne sont pas reprises |
| `Jadensan999/compression` | Dépôt déjà accepté : conteneur `.bin`, détection extensions + signatures, interface Tkinter | Idée de détection multi-critères et d’acceptation des médias ; ses wrappers Pillow/FFmpeg/7z ne sont pas repris |
| `Nau-stack-110/CodecScope` | Dépôt déjà accepté : 17 pipelines, métriques détaillées, detection par signature + ffprobe | Idée de classer chaque format avant de choisir le mode ; Streamlit, NumPy, SciPy, FFmpeg et py7zr ne sont pas repris |

Les deux derniers dépôts sont acceptés mais **hors sujet au sens strict** du
« from scratch » : leurs algorithmes sont des appels à Pillow, NumPy, ffmpeg,
7z ou à des modules natifs. Le nôtre reste dans le sujet : il couvre les mêmes
formats utiles, mais il écrit ses codecs et ses lecteurs en Python pur.
Aucun code de ces dépôts n’a été copié : ce sont des **références d’étude**.
Les conteneurs `DF01`, `BZS1`, `BR01`, `LX01`, `JDS1`, `AD01`, `AM01`, `VD01`
sont les nôtres.

---

## 7. Résumé à mettre dans le README du dépôt GitHub

> « Mon projet implémente dix algorithmes de compression en Python pur, sans
> bibliothèque externe. Pour le texte, je compare LZ4, BWT/Huffman, DEFLATE et
> deux variantes à range coder inspirées de Brotli et LZMA. Pour l’image, je
> lis de vrais PNG avec un décompresseur DEFLATE écrit à la main, de vrais JPEG
> séquentiels **et progressifs** avec un décodeur Huffman + IDCT maison et des
> BMP, puis j’applique
> une palette ou une DCT. Pour le son, j’ai ADPCM et MDCT sur de vrais WAV PCM.
> Pour la vidéo, je compresse un dossier d’images en un fichier avec images I
> et P. Je vérifie l’exactitude avec SHA-256 quand c’est sans perte, et je
> mesure PSNR/SNR quand il y a perte. Le banc de test affiche taille, ratio,
> gain, entropie, temps, débit et qualité, et génère un rapport HTML/SVG sans
> bibliothèque. Le benchmark montre par exemple 78,7 % de gain sur un fichier
> PHP avec DEFLATE, reconstruction exacte. Une commande `probe` reconnaît les
> formats par signature, par contenu puis par extension et indique toujours le
> mode de traitement : images/son décodés maison ou octets compressés sans perte
> pour MP3/MP4/ZIP/PDF/etc. Aucun fichier n’est refusé. »

Pour déposer le projet : `git init`, `git add .`, `git commit`, puis le lien du
dépôt dans la description du rendu. Le fichier `rapport_analyse.html` peut être
régénéré avec `python main.py report` et joint au dépôt.

---

## 8. Ce qu’il reste à améliorer (à documenter, pas à cacher)

- Étendre le lecteur JPEG au mode arithmétique (SOF9/SOF10) ; le progressif
  Huffman (SOF2) est déjà pris en charge.
- Étendre `BR01` vers une vraie compatibilité RFC 7932.
- Étendre `LX01` vers un vrai conteneur XZ.
- Ajouter un extracteur d’images depuis un conteneur vidéo si un décodeur
  H.264 maison est écrit.

Ce sont des évolutions possibles, pas des erreurs : le socle demandé
(algorithmes écrits à la main + analyse + mesures) est en place et testé.
