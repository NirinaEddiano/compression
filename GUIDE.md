# Guide pour débuter

Projet en **Python pur**, sans bibliothèque externe. Valable sur Windows, Linux
et macOS, sans chemin personnel. La partie analyse est dans
[`ANALYSE.md`](ANALYSE.md).

## 1. Préparer les exemples

```bash
python samples/make_samples.py
```

Ou `TESTER.bat` (Windows) / `bash TESTER.sh` (Linux/macOS).

| Exemple | À utiliser avec |
|---|---|
| `samples/texte.txt` | lz4, bzip2, deflate, brotli, lzma |
| `samples/image.ppm`, `.png`, `.jpg`, `.bmp`, `.gif` | png8, dct |
| `samples/audio.wav` | adpcm, mdct |
| `samples/frames/` (dossier) | video |

Tu peux remplacer ces exemples par tes propres fichiers du même type.

## 2. Lancer l’interface

- Windows : `LANCER.bat`
- Linux/macOS : `bash LANCER.sh`
- Partout : `python ui/app.py`

Menus : **Navigation**, **Actions** (Compresser, Décompresser, Aller-retour,
Self-test, Benchmark, Rapport HTML) et **Aide** (guide, choix du fichier, rôle du
codec, interface, vidéo, samples, lexique, références, test rapide JPEG/MP4).

## 3. Les trois questions

1. **Que veux-tu faire ?**
   - Compresser : Entrée = original, Sortie = compressé.
   - Décompresser : Entrée = fichier compressé, Sortie = reconstruit.
   - Tester : fait les deux et affiche la vérification. Le compacté intermédiaire
     est écrit à côté de la sortie.

2. **Quel fichier ?** La liste des codecs se filtre seule :

   | Type | Codecs |
   |---|---|
   | Tout fichier / Déjà compressé | lz4, bzip2, deflate, brotli, lzma |
   | Image | png8, dct |
   | Son (WAV PCM) | adpcm, mdct |
   | Vidéo (dossier d’images) | video |

3. **Quel codec ?** C’est la méthode, pas le fichier.

Le panneau bleu résume le choix. **Charger l’exemple** remplit les deux chemins.
Les textes gris sont des indications. Les boutons **Parcourir...** et
**Choisir destination...** servent à changer les chemins.

## 4. Règles de type

- `png8`, `dct` : PPM P6, vrai PNG, JPEG séquentiel **ou progressif**, BMP,
  GIF animé. `png8` écrit un vrai PNG palette. Sur une grande photo, prendre
  `Déjà compressé` + `deflate` pour un résultat exact.
- `adpcm`, `mdct` : seulement WAV PCM 8/16/24/32 bits.
- `video` : un **dossier** d’images `.ppm/.png/.jpg/.bmp/.gif` de même taille.
- `lz4`, `bzip2`, `deflate`, `brotli`, `lzma` : n’importe quels octets, y compris
  `.mp3`, `.ogg`, `.flac`, `.mp4`, `.avi`, `.zip` en mode « Déjà compressé ».
- En **Décompresser**, l’entrée est le fichier `.df`/`.lz4`/`.br01`/`.lx01`...,
  pas le fichier d’origine. Un MP4 est la sortie, pas l’entrée.
- `python main.py probe <fichier>` affiche le format reconnu et le mode conseillé.

Un mauvais type affiche un message clair dans **Résultats**.

## 5. Lire les résultats

**Sans perte** (`lz4`, `bzip2`, `deflate`, `brotli`, `lzma`) :

```text
SHA-256 identique : True
-> fichier reconstruit EXACTEMENT
```

**Avec perte** (`png8`, `dct`, `adpcm`, `mdct`, `video`) : un nombre en dB.
PSNR pour les images, SNR pour le son. Plus c’est haut, meilleure est la qualité.

| Mot | Signification |
|---|---|
| Taille avant / après | Octets avant et après compression |
| Gain % | Espace gagné |
| Entropie | Bits d’information par octet (0 à 8), estimés sur 4096 octets |
| Temps / débit | ms et MB/s, dépendent de la machine |
| Signature | Premiers octets du compressé, par exemple `b'DF01'` |
| Qualité | 1 à 100, ou 1 à 256 pour `png8` |

## 6. Test rapide JPEG / MP4

- **JPEG exact** : Tester → Déjà compressé → `deflate` → `.jpg` en entrée.
  Attendu : `SHA-256 identique : True`.
- **JPEG en pixels** : Tester → Image → `png8` (qualité 256) ou `dct`.
  Séquentiel et progressif acceptés ; on obtient une image plus une PSNR.
- **MP4** : Tester → Déjà compressé → `lzma` ou `deflate` → `.mp4` en entrée.
  Attendu : `SHA-256 identique : True`. Le H.264/AAC n’est pas décodé.

Ne pas utiliser le codec `video` avec un `.mp4` : il attend un dossier d’images.

## 7. Ligne de commande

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

## 8. Conseils

- Commencer par `lz4` avec `samples/texte.txt`.
- Ensuite `png8` avec `samples/image.png`, puis regarder la PSNR.
- Pour la vidéo, choisir le dossier `samples/frames/`, pas un fichier.
- Cliquer sur **Rapport HTML** puis ouvrir `rapport_analyse.html`.
- Le détail des dépôts de référence est dans
  [`docs/github_analysis.md`](docs/github_analysis.md).
