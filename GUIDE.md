# Guide pour débuter

Ce projet compresse et décompresse des fichiers **sans aucune bibliothèque externe**.
Tout est écrit en Python pur. Ce guide est valable sur **Windows, Linux et macOS** :
aucun chemin personnel n’est nécessaire.

> **La partie « analyse » est dans [`ANALYSE.md`](ANALYSE.md)** : explication des
> dix algorithmes, complexités, résultats chiffrés, limites assumées et
> résumé pour le dépôt GitHub. Le code seul ne suffit pas : il faut aussi
> expliquer et comparer.

## 1. Préparer des fichiers d’exemple

Depuis le dossier du projet :

```bash
python samples/make_samples.py
```

Ou :

- Windows : double-clique sur `TESTER.bat`
- Linux/macOS : `bash TESTER.sh`

Tu obtiens :

| Fichier | À utiliser avec |
|---|---|
| `samples/texte.txt` | lz4, bzip2, deflate, brotli, lzma |
| `samples/image.ppm`, `.png`, `.jpg`, `.bmp` (ou ton propre `.gif` animé) | png8, dct |
| `samples/audio.wav` | adpcm, mdct |
| `samples/frames/` (dossier) | video |

Ce sont des **exemples uniquement**. Tu peux les remplacer par tes propres fichiers
du même type.

## 2. Lancer l’interface

- Windows : double-clique sur `LANCER.bat`
- Linux/macOS : `bash LANCER.sh`
- Partout : `python ui/app.py`

La barre du haut contient quatre menus :

| Menu | Contenu |
|---|---|
| **Navigation** | Utiliser, Comprendre / Aide, charger un exemple, quitter |
| **Actions** | Compresser, Décompresser, Aller-retour, Self-test, Benchmark, Rapport HTML |
| **Aide** | Guide général, Quel fichier choisir ?, Rôle du codec, Comprendre l’interface, Pourquoi la vidéo est un dossier, Samples, Lexique |

La liste des codecs est explicite :
`lz4 = TOUT FICHIER (.txt/.png/.jpg/.mp4...) - très rapide - fichier exact`.
Tu n’as pas besoin de connaître le mot technique.

## 3. Les deux questions qui simplifient tout

L’interface commence maintenant par deux listes :

1. **Que veux-tu faire ?**
   - **Compresser** : Entrée = fichier original, Sortie = fichier compressé.
   - **Décompresser** : Entrée = fichier compressé, Sortie = fichier reconstruit.
   - **Tester (aller-retour)** : Entrée = original, Sortie = reconstruit.
     Le fichier compressé intermédiaire est écrit à côté de la sortie.

   Le choix change automatiquement les indications **Entrée** et **Sortie**.

2. **Quel fichier ?** : Texte, Image, Son, Vidéo ou Déjà compressé.
   La liste des **codecs se filtre toute seule** :

   | Type choisi | Codecs proposés |
   |---|---|
   | Texte / binaire | lz4, bzip2, deflate, brotli, lzma |
   | Image `.ppm`/`.png`/`.jpg`/`.bmp`/`.gif` | png8, dct |
   | Son `.wav` PCM 8/16/24/32 bits | adpcm, mdct |
   | Vidéo (dossier d’images) | video |

Le codec est la **méthode de compression**, pas le fichier.
Tu ne peux pas mettre n’importe quoi n’importe où :

- `png8`, `dct` acceptent `.ppm` P6, vrai `.png` (`core/png.py`),
  `.jpg` séquentiel **ou progressif** (`core/jpeg_io.py`), `.bmp`
  (`core/bmp_io.py`) et `.gif` animé (`core/gif_io.py`, LZW maison) ;
  `png8` écrit un **vrai PNG palette** lisible par tous les lecteurs ;
  sur une grande photo, il affiche l’avancement et peut rester long :
  pour une reconstruction exacte, choisis plutôt `Déjà compressé` + `deflate` ;
- `adpcm`, `mdct` acceptent un `.wav` PCM 8/16/24/32 bits
  (pas de `.mp3`/`.ogg`/`.flac` décodés) ;
- `video` accepte un **dossier** d’images `.ppm`/`.png`/`.jpg`/`.bmp`/`.gif`
  (mélange possible, même taille), mais pas un H.264 décodé ;
- `lz4`, `bzip2`, `deflate`, `brotli`, `lzma` acceptent n’importe quels octets :
  `.mp3`, `.ogg`, `.flac`, `.mp4`, `.avi`, `.zip` passent en « Déjà compressé »
  avec reconstruction exacte. La commande `python main.py probe <fichier>`
  indique le format et le mode conseillé.

La reconnaissance couvre aussi WebP, TIFF, ICO, AVIF/HEIC, JXL, DjVu, MKV/WebM,
FLV, GZIP, XZ, 7z, RAR, TAR, ISO, PDF, SQLite, MIDI et les exécutables. Un
format sans signature connue est traité comme binaire, jamais refusé.

Si tu choisis le mauvais codec, un message clair s’affiche dans **Resultats**.

## 4. Utiliser l’onglet « Utiliser »

1. Choisis **l’action** (première liste).
2. Choisis **le type de fichier** (deuxième liste). Les codecs s’adaptent.
3. Choisis le **codec** dans la liste filtrée.
4. Lis le **panneau bleu** : il rappelle l’action, le type, l’entrée, la sortie et l’exemple.
5. Clique sur **Charger automatiquement l’exemple pour ce codec** si tu es perdu.
   Les cases **Entrée** et **Sortie** se remplissent seules selon l’action.
6. Clique sur **Lancer l’action choisie**.

Les textes gris sont des **indications**, pas des valeurs à taper.
Utilise les boutons **Parcourir...** ou le chargement automatique.

La **Sortie** n’est pas obligée d’être dans le dossier de l’Entrée.
L’application la propose à côté par défaut, mais tu peux :
- taper directement le chemin dans la case **5. Sortie** ;
- cliquer sur **Choisir destination...** pour choisir dossier + nom ;
- cliquer sur **Changer dossier...** pour garder le nom et changer seulement le dossier.

Une fois que tu as choisi ou tapé une Sortie, elle n’est plus remplacée
automatiquement quand tu changes l’Entrée.

## 5. Pourquoi la vidéo demande un dossier ?

**Réponse courte : le codec `video` ne prend pas un `.mp4`/`.avi` décodé, mais le fichier est accepté en « Déjà compressé ».**

Ce projet n’utilise pas ffmpeg et ne décode pas H.264/AAC.
La vidéo analysée est représentée par une suite d’images :

```text
samples/frames/frame_0000.ppm
samples/frames/frame_0001.png
samples/frames/frame_0002.jpg
samples/frames/frame_0003.bmp
...
```

Le codec compresse **tout le dossier en un seul fichier** (par exemple `video.vd`).
À la décompression, tu récupères un dossier d’images.
C’est bien une compression de fichiers : plusieurs entrées, une sortie compressée,
puis plusieurs fichiers reconstruits. Les noms `frame_0000.ppm` viennent des exemples ;
tes propres images peuvent s’appeler autrement. Pour un `.mp4`/`.avi`, choisis
« Déjà compressé » + `lzma` : le fichier revient exactement, et les métadonnées
de son en-tête sont affichées.

## 6. Les boutons

| Bouton | Ce que ça fait |
|---|---|
| Lancer l’action choisie | Exécute l’action sélectionnée en haut. Le plus simple. |
| Compresser | Crée le fichier compressé, rien d’autre. |
| Décompresser | Reconstruit le fichier ou le dossier depuis le compressé. |
| Aller-retour | Fait les deux et affiche taille, gain, signature et vérification. |
| Self-test | Lance tous les tests du projet. |
| Benchmark | Compare les 10 codecs : taille, ratio, gain, entropie, temps, débit, qualité. |
| Rapport HTML | Écrit `rapport_analyse.html` avec tableaux et graphiques SVG, sans librairie. |

## 7. Ce que veulent dire les résultats

### Sans perte

Pour `lz4`, `bzip2`, `deflate`, `brotli` et `lzma` :

```text
SHA-256 identique : True
-> fichier reconstruit EXACTEMENT
```

**SHA-256** est une empreinte du fichier. Si les deux empreintes sont pareilles,
le fichier reconstruit est identique octet pour octet.

### Avec perte

Pour `png8`, `dct`, `adpcm`, `mdct` et `video`, tu vois un nombre en dB :

```text
PSNR 37.05 dB. Au-dessus de 30 dB, l'image est proche de l'originale.
```

**PSNR** (images) et **SNR** (audio) mesurent la différence en décibels.
Plus le nombre est grand, meilleure est la qualité.

### Autres mots

| Mot | Signification |
|---|---|
| Taille avant / après | Nombre d’octets avant et après compression. |
| Gain % | Pourcentage d’espace gagné. |
| Entropie | Bits d’information par octet du flux compressé (0 à 8). |
| Temps / débit | Millisecondes et MB/s traités : ça dépend de ton ordinateur. |
| Signature | Premiers octets du fichier compressé, par exemple `b'DF01'` pour deflate. |
| Qualité | Réglage de 1 à 100, plus haut = meilleure qualité mais fichier plus gros. |

## 8. Tester en ligne de commande (optionnel)

```bash
python main.py selftest
python main.py benchmark
python main.py report
python main.py compress deflate samples/texte.txt samples/sortie.df
python main.py decompress deflate samples/sortie.df samples/retour.txt
```

Vérification :

```bash
python -c "import hashlib; a=open('samples/texte.txt','rb').read(); b=open('samples/retour.txt','rb').read(); print(hashlib.sha256(a).hexdigest()==hashlib.sha256(b).hexdigest())"
```

Résultat attendu : `True`.

## 8 bis. Test rapide avec un JPEG et un MP4

Dans l’interface, ouvre le menu **Aide → Test rapide JPEG / MP4**. La procédure
est aussi celle-ci :

- **JPEG exact** : action `Tester`, type `Tout fichier` ou `Déjà compressé`,
  codec `deflate`, entrée ton `.jpg`, sortie `retour.jpg`. Attendu :
  `SHA-256 identique : True`. Le fichier revient octet pour octet.
- **JPEG décodé en pixels** : action `Tester`, type `Image`, codec `png8`
  (qualité 256 = au plus 256 couleurs) ou `dct`. Le JPEG séquentiel
  **et progressif** est accepté.
  Attendu : une image `.png`/`.jds` et une PSNR si le codec est avec perte.
  Ce n’est pas le même `.jpg` : les pixels ont été décodés puis réencodés.
- **MP4** : action `Tester`, type `Déjà compressé`, codec `lzma` ou
  `deflate`, entrée ton `.mp4`, sortie `retour.mp4`. Attendu :
  `SHA-256 identique : True`. Le H.264/AAC n’est pas décodé : on compresse
  les octets du conteneur.

N’utilise pas le codec `video` avec un `.mp4` : il attend un dossier
d’images. Le message d’erreur le rappelle clairement.

## 9. Références GitHub utilisées comme modèles

Les dépôts du sujet ont servi de **modèles**, jamais de code copié.
Les anciens clones ont été supprimés. Le détail est dans `docs/github_analysis.md`.

| Principe | État |
|---|---|
| Huffman canonique (`nayuki/...`) | ✅ écrit à la main dans `core/huffman.py` |
| DEFLATE = LZ77 + Huffman (`pynflate`, `pyflate`, LZ77 simple) | ✅ principe respecté, conteneur `DF01` maison |
| Bzip2 = BWT + MTF + RLE + Huffman (`pyflate`) | ✅ chaîne complète dans `text_bzip2.py` |
| LZ4 bloc token 4+4 bits, offset 16 bits (gist `weigon`) | ✅ `text_lz4.py`, aucun binding C |
| Brotli (`brotlidecpy`, `brotlipython`) | ✅ variante pédagogique `BR01` : LZ77 + range coder + contextes |
| LZMA/LZMA2/XZ (`minlzma`) | ✅ variante pédagogique `LX01` : état + arbre binaire + range coder |
| Dépôts déjà acceptés (`Thyran85`, `Jadensan999`, `Nau-stack-110`) | ✅ idée de couverture des formats et d’interface reprise ; dépendances Pillow/NumPy/FFmpeg/7z/Streamlit écartées |
| Détection multi-critères | ✅ signature → contenu → extension dans `core/media_probe.py`, aucun fichier refusé |

Nos formats (`DF01`, `BZS1`, `BR01`, `LX01`, ...) sont les nôtres : ils suivent
les mêmes principes mais ne sont pas des fichiers zlib/gzip/bzip2/`.br`/`.xz`
officiels. C’est volontaire pour rester « from scratch » sans wrapper natif.

Dans l’interface, ouvre le menu **Aide → Références GitHub / conformité**.

## 10. Conseils

- Commence par **lz4** avec `samples/texte.txt` : c’est le plus simple.
- Ensuite **png8** avec `samples/image.png` (vrai PNG) ou `samples/image.ppm`, puis regarde le PSNR.
- Pour la vidéo, choisis bien le **dossier** `samples/frames/`, pas un fichier.
- Clique sur **Rapport HTML** puis ouvre `rapport_analyse.html` dans ton navigateur.
- Si tu ne sais pas quoi faire, ouvre le menu **Aide** dans l’interface.
- Si une erreur apparaît, c’est presque toujours un mauvais type de fichier ou un mauvais chemin.
