# Analyse des algorithmes de compression

## 1. Objectif

Le sujet demande deux choses : **écrire soi-même** des algorithmes de compression
en Python pur, puis **les analyser** : fonctionnement, complexité, gain, qualité
et choix du codec selon le type de fichier.

Le livrable est un **banc de test**, pas un clone de WinRAR : on charge des
données, on compresse/décompresse pour prouver la reconstruction, puis on affiche
des mesures comparatives. Répartition suivie : 80 % algorithmes + métriques,
20 % interface (`tkinter`, intégré à Python).

## 2. Ce qui est livré

| Partie | Où | Rôle |
|---|---|---|
| Moteurs | `core/` | Huffman, LZ77, CRC, DCT/MDCT, range coder, DEFLATE/PNG, JPEG, BMP, détection de format |
| Codecs | `codecs/` | 10 codecs maison |
| Mesures | `analysis/` | SHA-256, MSE, PSNR, SNR, ratio, entropie, temps, débit |
| Rapport | `analysis/report.py` | HTML + graphiques SVG générés en Python |
| Tests | `tests/` | `assert` nus, lancés par `python main.py selftest` |
| Interface | `ui/app.py` | Action → type → codec filtré → Entrée/Sortie → aide |
| Démo | `main.py`, `TESTER.*`, `samples/` | CLI et exemples |

Aucun import de `zlib`, `gzip`, `bz2`, `lzma`, `numpy`, `PIL`, `cv2` ou ffmpeg.

## 3. Algorithmes analysés

| Codec | Algorithme écrit à la main | Complexité | Point fort | Limite |
|---|---|---|---|---|
| `lz4` | LZ77, token 4+4 bits, offset 16 bits | O(n) | Très rapide | Moins compact |
| `bzip2` | BWT → MTF → RLE → Huffman | O(n log n) | Très compact sur texte | Plus lent |
| `deflate` | LZ77 + deux Huffman canoniques | O(n × fenêtre) | Bon compromis | Plus lent que LZ4 |
| `brotli` | LZ77 + range coder + contexte (`BR01`) | O(n) | Adaptatif | Variante maison |
| `lzma` | Fenêtre + range coder binaire + état (`LX01`) | O(n) | Très compact sur répétitions | Variante maison |
| `png8` | Median cut + filtres PNG + notre Deflate | O(n × couleurs) | Exact ≤ 256 couleurs | Perte au-delà |
| `dct` | DCT 8×8, quantification, zigzag, Huffman | O(n) par bloc | Forte compression | Avec perte |
| `adpcm` | Quantification différentielle 4 bits | O(n) | Simple et rapide | Qualité faible |
| `mdct` | MDCT avec recouvrement, quantification, Huffman | O(n log n) | Meilleur que ADPCM | Avec perte |
| `video` | Images I + P (SAD 16×16) | O(n) par image | Redondance temporelle | Pas de H.264 décodé |

Familles : texte/binaire → reconstruction **exacte** (SHA-256) ; image → PSNR ;
son → SNR ; vidéo → PSNR minimale.

## 4. Résultats mesurés

Benchmark sur les exemples fournis (`python main.py benchmark`) :

| Codec | Origine | Compacté | Gain | Qualité |
|---|---:|---:|---:|---|
| lz4 | 1760 | 62 | 96,5 % | exact |
| bzip2 | 1760 | 130 | 92,6 % | exact |
| deflate | 1760 | 152 | 91,4 % | exact |
| brotli | 1760 | 98 | 94,4 % | exact |
| lzma | 1760 | 98 | 94,4 % | exact |
| png8 | 12301 | 242 | 98,0 % | exact |
| dct | 12301 | 232 | 98,1 % | 37,0 dB |
| adpcm | 8044 | 2020 | 74,9 % | 28,1 dB |
| mdct | 8044 | 762 | 90,5 % | 23,1 dB |
| video_i_p | 98408 | 3589 | 96,4 % | 27,2 dB min |

Le tableau complet ajoute entropie, temps et débit. `H` est estimée sur les
4096 premiers octets du flux ; les temps dépendent de la machine, les tailles
et les dB sont reproductibles. Le même tableau est généré dans
`rapport_analyse.html` par `python main.py report`, sans Matplotlib ni JavaScript.

Vérification réelle : un fichier de 243 929 octets est passé à 51 968 octets
avec `deflate` (gain 78,7 %) puis reconstruit avec SHA-256 identique.

## 5. Traitement des formats

**Décodés en pixels/échantillons par notre code :** PPM P6, PNG (notre DEFLATE,
Adam7, alpha, `tRNS`), JPEG séquentiel et progressif (Huffman + IDCT), BMP non
compressé, GIF animé (LZW maison, toutes les frames composées), WAV PCM et
dossier d’images pour la vidéo.

**Acceptés en mode « Déjà compressé » :** MP3, OGG, FLAC, MP4/MOV, AVI, MKV,
ZIP, GZ, XZ, RAR, PDF, SQLite, exécutables, tout texte UTF-8 et tout binaire
inconnu. On compresse les octets **sans perte**, jamais de refus. `probe` donne
le mode conseillé. Le H.264/AAC n’est pas décodé : ce serait un décodeur complet,
hors périmètre des algorithmes étudiés ici.

## 6. Références et comparaison

Huffman canonique (`nayuki`), DEFLATE (`pynflate`, `pyflate`), LZ77+Huffman,
BWT/MTF/RLE, Brotli et LZMA ont servi de **modèles d’étude**, jamais de code copié.
Les conteneurs `DF01`, `BZS1`, `BR01`, `LX01`, `JDS1`, `AD01`, `AM01`, `VD01`
sont les nôtres.

Les trois dépôts déjà acceptés (`Tech_Compression`, `Jadensan999/compression`,
`CodecScope`) délèguent image/audio/vidéo à Pillow, NumPy, FFmpeg, 7z ou
Streamlit. Aucun n’écrit Huffman, LZ77, BWT, DCT ou LZW. Le GIF animé y est
souvent réduit à la frame 0, et le MP4 passe par FFmpeg. Selon la règle posée,
notre approche reste donc dans le sujet. Détail dans
[`docs/github_analysis.md`](docs/github_analysis.md).

## 7. Limites assumées

- Pas de décodage H.264/AAC : le `.mp4` est reconstruit octet pour octet.
- `BR01`/`LX01` ne sont pas des fichiers `.br`/`.xz` officiels.
- JPEG arithmétique (SOF9/SOF10) non pris en charge ; le progressif Huffman l’est.
- `png8` reste plus long qu’un codec natif sur une très grande photo, mais il
  est borné, progressif et produit un vrai PNG lisible partout.

Ces évolutions possibles ne remettent pas en cause le socle : algorithmes écrits
à la main, analyse, mesures et tests sont en place.
