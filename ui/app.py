import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, ttk

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _ROOT)
sys.path.insert(0, os.path.join(_ROOT, "codecs"))

from analysis.benchmark import format_table, run_all
from analysis.report import write_report
from analysis.metrics import psnr, saved, sha256, snr
from core.formats import (read_frame_folder, read_image, read_ppm, read_wav,
                          write_frame_folder, write_ppm)
from core.media_probe import describe, probe
from core.png import write_png
from main import selftest

from audio_adpcm import decode as adpcm_decode
from audio_adpcm import encode as adpcm_encode
from audio_mdct import decode as mdct_decode
from audio_mdct import encode as mdct_encode
from image_dct import decode as dct_decode
from image_dct import encode as dct_encode
from image_png8 import decode as png_decode
from image_png8 import encode as png_encode
from text_brotli import decode as brotli_decode
from text_brotli import encode as brotli_encode
from text_bzip2 import decode as bzip2_decode
from text_bzip2 import encode as bzip2_encode
from text_deflate import decode as deflate_decode
from text_deflate import encode as deflate_encode
from text_lz4 import decode as lz4_decode
from text_lz4 import encode as lz4_encode
from text_lzma import decode as lzma_decode
from text_lzma import encode as lzma_encode
from video_ip import decode as video_decode
from video_ip import encode as video_encode

_CODECS = {
    "lz4": (lz4_encode, lz4_decode, "Texte / binaire", "lossless"),
    "bzip2": (bzip2_encode, bzip2_decode, "Texte / binaire", "lossless"),
    "deflate": (deflate_encode, deflate_decode, "Texte / binaire", "lossless"),
    "brotli": (brotli_encode, brotli_decode, "Texte / binaire", "lossless"),
    "lzma": (lzma_encode, lzma_decode, "Texte / binaire", "lossless"),
    "png8": (png_encode, png_decode, "Image PPM P6", "lossless / lossy"),
    "dct": (dct_encode, dct_decode, "Image PPM P6", "lossy"),
    "adpcm": (adpcm_encode, adpcm_decode, "Audio WAV PCM16", "lossy"),
    "mdct": (mdct_encode, mdct_decode, "Audio WAV PCM16", "lossy"),
    "video": (video_encode, video_decode, "Dossier de PPM", "lossy"),
}

_INFO = {
    "lz4": {
        "what": "Compresse très vite. Il repère les morceaux qui se répètent et les remplace par une référence courte.",
        "in": "N'importe quel fichier (.txt, .bin, .png, .jpg, .mp4). Meilleur sur du contenu répétitif.",
        "out": "Un fichier .lz4",
        "verdict": "SANS PERTE : le fichier reconstruit est exactement identique à l'original.",
        "tip": "Choisis un texte avec beaucoup de répétitions. Exemple : samples\\texte.txt",
    },
    "bzip2": {
        "what": "Réorganise les octets (BWT), puis remplace les répétitions par des petits nombres (MTF), puis compresse avec Huffman.",
        "in": "N'importe quel fichier (.txt, .bin, .png, .jpg, .mp4), plutôt volumineux et répétitif.",
        "out": "Un fichier .bz2",
        "verdict": "SANS PERTE : reconstruction exacte, vérifiée avec SHA-256.",
        "tip": "Plus lent que LZ4 mais souvent plus compact sur de gros textes.",
    },
    "deflate": {
        "what": "Combine LZ77 (références aux répétitions) et deux tables de Huffman. C'est le principe utilisé dans ZIP et PNG.",
        "in": "N'importe quel fichier : .txt, .bin, .png, .jpg, .mp4, .pdf...",
        "out": "Un fichier .df",
        "verdict": "SANS PERTE : reconstruction exacte.",
        "tip": "Bon compromis entre vitesse et taille. Exemple : samples\\texte.txt",
    },
    "brotli": {
        "what": "Repère les répétitions avec LZ77, puis code les bits avec un range coder dont les probabilités dépendent de l'octet précédent.",
        "in": "N'importe quel fichier : .txt, .bin, .png, .jpg, .mp4, .pdf...",
        "out": "Un fichier .br01 (notre variante, pas un .br officiel).",
        "verdict": "SANS PERTE : reconstruction exacte, vérifiée avec SHA-256.",
        "tip": "Variante pédagogique de Brotli : contexte de l'octet précédent, fichier exact. Exemple : samples\\texte.txt",
    },
    "lzma": {
        "what": "Utilise une fenêtre glissante LZ, un range coder binaire et un état (littéral ou répétition) avec des contextes en arbre.",
        "in": "N'importe quel fichier : .txt, .bin, .png, .jpg, .mp4, .pdf...",
        "out": "Un fichier .lx01 (notre variante, pas un .xz officiel).",
        "verdict": "SANS PERTE : reconstruction exacte, vérifiée avec SHA-256.",
        "tip": "Variante pédagogique de LZMA : très compact sur les répétitions. Exemple : samples\\texte.txt",
    },
    "png8": {
        "what": "Réduit les couleurs à une palette de 256 maximum, puis compresse avec notre Deflate maison.",
        "in": "Image .ppm P6, vrai .png, .jpg séquentiel/progressif, .bmp ou .gif animé (décodés en Python pur).",
        "out": "Un fichier .png",
        "verdict": "SANS PERTE si la palette contient toutes les couleurs, sinon AVEC PERTE (qualité réglable).",
        "tip": "Mets 256 dans « Qualité » pour garder toutes les couleurs. Exemple : samples\\image.ppm",
    },
    "dct": {
        "what": "Coupe l'image en blocs 8×8, transforme chaque bloc (DCT), puis garde seulement les informations importantes.",
        "in": "Image .ppm P6, .png, .jpg séquentiel/progressif, .bmp ou .gif animé (sans bibliothèque externe).",
        "out": "Un fichier .jds, ou un .png si la sortie choisie porte cette extension",
        "verdict": "AVEC PERTE : l'image reconstruite ressemble à l'originale mais n'est pas identique.",
        "tip": "Qualité 90 = bonne image, petit fichier. Qualité 10 = très petit, image dégradée.",
    },
    "adpcm": {
        "what": "Ne stocke pas chaque échantillon audio, seulement la différence avec le précédent, codée sur 4 bits.",
        "in": "Un fichier .wav PCM 8/16/24/32 bits (mono ou stéréo).",
        "out": "Un fichier .adpcm",
        "verdict": "AVEC PERTE : le son est proche mais pas identique.",
        "tip": "Débit divisé par 4 environ. Exemple : samples\\audio.wav",
    },
    "mdct": {
        "what": "Transforme le son en fréquences (MDCT), puis ne garde que les coefficients utiles. Comme un codec audio moderne.",
        "in": "Un fichier .wav PCM 8/16/24/32 bits.",
        "out": "Un fichier .mdct",
        "verdict": "AVEC PERTE : le son est proche mais pas identique.",
        "tip": "Bien plus compact que ADPCM sur de la musique. Qualité 90 recommandée.",
    },
    "video": {
        "what": "Une image complète de temps en temps (I), et entre les deux seulement les mouvements et le résidu (P).",
        "in": "Un DOSSIER d'images .ppm/.png/.jpg/.bmp/.gif. Pour un .mp4, choisis « Déjà compressé ».",
        "out": "Un fichier .vd à la compression, un DOSSIER d'images à la décompression.",
        "verdict": "AVEC PERTE : les images reconstruites sont proches mais pas identiques.",
        "tip": "Utilise samples\\frames. La recherche de mouvement trouve les blocs qui bougent.",
    },
}

_EXT = {
    "lz4": ".lz4", "bzip2": ".bz2", "deflate": ".df",
    "brotli": ".br01", "lzma": ".lx01",
    "png8": ".png", "dct": ".jds", "adpcm": ".adpcm",
    "mdct": ".mdct", "video": ".vd",
}

_MAGIC = {
    "bzip2": b"BZS1", "deflate": b"DF01", "brotli": b"BR01",
    "lzma": b"LX01", "png8": b"\x89PNG\r\n\x1a\n", "dct": b"JDS1",
    "adpcm": b"AD01", "mdct": b"AM01", "video": b"VD01",
}

_EXT_TO_ORIGINAL = {
    ".lz4": ".txt", ".bz2": ".txt", ".df": ".txt",
    ".br01": ".txt", ".lx01": ".txt",
    ".png": ".png", ".jds": ".png", ".adpcm": ".wav",
    ".mdct": ".wav", ".vd": "",
}

_IMAGE_PATTERNS = "*.ppm *.png *.jpg *.jpeg *.bmp *.gif"
_ALL_FILES = ("Tous les fichiers", "*.*")

# La liste affichée dans la fenêtre. Le nom technique est gardé, mais la phrase
# qui suit explique immédiatement à quoi il sert.
_LABEL = {
    "lz4": "lz4 = TOUT FICHIER (.txt/.png/.jpg/.mp4) - très rapide - exact",
    "bzip2": "bzip2 = TOUT FICHIER (.txt/.png/.jpg/.mp4) - très compact - exact",
    "deflate": "deflate = TOUT FICHIER (.txt/.png/.jpg/.mp4) - équilibré - exact",
    "brotli": "brotli = TOUT FICHIER (.txt/.png/.jpg/.mp4) - range coder - exact (.br01)",
    "lzma": "lzma = TOUT FICHIER (.txt/.png/.jpg/.mp4) - état + arbre - exact (.lx01)",
    "png8": "png8 = IMAGE (.ppm/.png/.jpg/.bmp/.gif) - couleurs réduites - proche de l'original",
    "dct": "dct = IMAGE (.ppm/.png/.jpg/.bmp/.gif) - comme un JPEG - proche de l'original",
    "adpcm": "adpcm = SON (.wav) - 4 bits - son proche de l'original",
    "mdct": "mdct = SON (.wav) - comme un MP3 - son proche de l'original",
    "video": "video = VIDÉO (dossier d'images) - images proches de l'original",
}
_KEY_FROM_LABEL = {label: key for key, label in _LABEL.items()}

_SAMPLE_DISPLAY = {
    "lz4": "samples/texte.txt", "bzip2": "samples/texte.txt",
    "deflate": "samples/texte.txt", "brotli": "samples/texte.txt",
    "lzma": "samples/texte.txt", "png8": "samples/image.png",
    "dct": "samples/image.png", "adpcm": "samples/audio.wav",
    "mdct": "samples/audio.wav", "video": "samples/frames/ (un DOSSIER)",
}

# Première question posée à l'utilisateur : quel type de fichier il traite.
_FAMILIES = {
    "texte": {
        "label": "Tout fichier (.txt, .bin, .png, .jpg, .mp4)",
        "codecs": ["lz4", "bzip2", "deflate", "brotli", "lzma"],
        "hint": "N'importe quel octet, y compris .png/.jpg/.mp4. Reconstruction exacte.",
    },
    "deja_compresse": {
        "label": "Déjà compressé (.mp3, .ogg, .flac, .mp4, .avi, .zip...)",
        "codecs": ["lz4", "bzip2", "deflate", "brotli", "lzma"],
        "hint": "On compresse les octets sans perte. En décompression, l'entrée est le fichier .df/.br01/... produit, pas le .mp4 d'origine.",
    },
    "image": {
        "label": "Image (.ppm, .png, .jpg séquentiel/progressif, .bmp, .gif)",
        "codecs": ["png8", "dct"],
        "hint": "Images décodées en Python pur : PPM, PNG, JPEG séquentiel/progressif, BMP et GIF animé.",
    },
    "son": {
        "label": "Son (.wav PCM 8/16/24/32 bits)",
        "codecs": ["adpcm", "mdct"],
        "hint": "WAV PCM décodé maison. Pour .mp3/.ogg/.flac, choisis « Déjà compressé ».",
    },
    "video": {
        "label": "Vidéo (dossier d'images .ppm/.png/.jpg/.bmp/.gif)",
        "codecs": ["video"],
        "hint": "Dossier d'images décodées maison. Pour un .mp4/.avi, choisis « Déjà compressé ».",
    },
}
_FAMILY_FROM_LABEL = {value["label"]: key for key, value in _FAMILIES.items()}

# Deuxième question : quelle action l'utilisateur veut faire.
_ACTIONS = {
    "compress": "Compresser",
    "decompress": "Décompresser",
    "roundtrip": "Tester (aller-retour)",
}
_ACTION_FROM_LABEL = {label: key for key, label in _ACTIONS.items()}

_PLACE_IN = "Cliquez sur Parcourir pour choisir l'entrée..."
_PLACE_OUT = "Cliquez sur Parcourir pour choisir la sortie..."


_GUIDE = """GUIDE GENERAL - VALABLE SUR TOUS LES ORDINATEURS
=================================================

Ce projet fonctionne sur Windows, Linux et macOS. Il n'y a aucun chemin
personnel : tous les exemples sont dans le dossier samples/ du projet.

DEMARRER (depuis le dossier du projet)
--------------------------------------
Windows   : double-clique sur LANCER.bat
            (ou TESTER.bat pour lancer tous les tests)
Linux/mac : bash LANCER.sh   (ou bash TESTER.sh)
Partout   : python samples/make_samples.py
            python ui/app.py

Les exemples crees dans samples/ :
    samples/texte.txt    -> codecs lz4, bzip2, deflate, brotli, lzma
    samples/image.ppm
    samples/image.png    -> codecs png8, dct (vrai PNG maison)
    samples/audio.wav    -> codecs adpcm, mdct
    samples/frames/      -> codec video (dossier de 8 images PPM)

Ce sont des EXEMPLES UNIQUEMENT, pas des fichiers obligatoires.
Tu peux les remplacer par tes propres fichiers du meme type.

QU'EST-CE QU'UN CODEC ?
-----------------------
Un codec est la METHODE de compression. Ce n'est pas le fichier.
Tu choisis le codec EN FONCTION DU TYPE DE FICHIER :
    tout fichier       -> lz4, bzip2, deflate, brotli ou lzma (exact)
    .mp3/.ogg/.mp4/.zip -> les memes codecs, categorie « Déjà compressé »
    image PPM/PNG/JPG/BMP -> png8 ou dct
    son WAV PCM        -> adpcm ou mdct
    dossier d'images   -> video
La phrase dans la liste te le rappelle directement.

LES TROIS QUESTIONS DANS L'INTERFACE
-------------------------------------
1. « Que veux-tu faire ? » : Compresser, Decompresser ou Tester.
   L'action change automatiquement les cases Entree et Sortie.
   - Compresser  : Entree = fichier original, Sortie = fichier compresse.
   - Decompresser: Entree = fichier compresse, Sortie = fichier reconstruit.
   - Tester      : Entree = original, Sortie = reconstruit, et le fichier
                   compresse est aussi ecrit a cote.

2. « Quel fichier ? » : Tout fichier, Déjà compressé, Image, Son ou Video.
   Des que tu choisis, la liste des codecs se filtre toute seule :
   Tout fichier -> lz4/bzip2/deflate/brotli/lzma, Image -> png8/dct,
   Son -> adpcm/mdct, Video -> video uniquement.

3. Codec : la methode, deja adaptee au type choisi.

Si tu ne sais pas quoi mettre : clique sur
« Charger automatiquement l'exemple pour ce codec ».
Les deux cases sont remplies toutes seules selon l'action choisie.

BOUTONS
-------
Lancer l'action choisie : execute le choix 1 (le plus simple).
Compresser / Decompresser / Aller-retour : boutons directs.
Self-test                : verifie les 10 codecs.
Benchmark                : compare les 10 codecs.
Rapport HTML             : genère rapport_analyse.html (tableaux + SVG).
Probe                    : en ligne de commande, python main.py probe fichier.

FORMATS RECONNUS
----------------
Le programme reconnait les formats par leur signature (core/media_probe.py)
et dit toujours ce qu'il peut faire :

- Images decodees maison : PPM P6, PNG, JPEG séquentiel/progressif, BMP non
  compresse et GIF87a/GIF89a (LZW maison, frames animatees composees).
- Son decode maison : WAV PCM 8/16/24/32 bits.
- Video : dossier d'images PPM/PNG/JPG/BMP/GIF.
- Deja compresses : MP3, OGG, FLAC, MP4, AVI, MKV, ZIP, WebP, TIFF,
  ICO, AVIF, JXL, DjVu, GZIP, XZ, RAR, PDF, SQLite... Ils sont acceptes
  en mode « Déjà compressé » avec deflate/lzma/lz4/brotli/bzip2 : on
  compresse les octets, sans perte, et on affiche leur metadonnees.
  Un format sans signature connue est traite comme binaire, jamais refuse.

Le H.264/AAC d'un .mp4 n'est pas decode : il faudrait un decodeur complet,
et ce n'est pas un algorithme de compression-a-analyser du projet.
"From scratch" = on ecrit le code, pas on refuse les formats.

RESULTATS
---------
Sans perte : « SHA-256 identique : True » = fichier exact.
Avec perte : un nombre en dB (PSNR image, SNR son). Plus haut = meilleur.
"""

_FILES_HELP = """QUEL FICHIER METTRE EN ENTREE ET EN SORTIE ?
============================================

Le plus simple : choisis d'abord l'action et le type de fichier dans les
deux premieres listes. Le codec se filtre tout seul, puis clique sur
« Charger automatiquement l'exemple pour ce codec » et sur
« Lancer l'action choisie ». Tu n'as rien a deviner.

Attention : les indications changent selon l'action :
- Compresser   : Entree = original, Sortie = fichier compresse.
- Decompresser : Entree = fichier compresse, Sortie = reconstruit.
- Tester       : Entree = original, Sortie = reconstruit.

Tableau general (cas « Compresser ») :

CODEC      | ENTREE (Parcourir gauche)       | SORTIE (Choisir destination)
-----------|--------------------------------|---------------------------
lz4        | n'importe quel fichier .txt/.bin | exemple_lz4.lz4
bzip2      | n'importe quel fichier .txt/.bin | exemple_bzip2.bz2
deflate    | n'importe quel fichier .txt/.bin | exemple_deflate.df
brotli     | n'importe quel fichier .txt/.bin | exemple_brotli.br01
lzma       | n'importe quel fichier .txt/.bin | exemple_lzma.lx01
png8       | .ppm/.png/.jpg/.bmp/.gif          | exemple_png8.png
dct        | .ppm/.png/.jpg/.bmp/.gif          | exemple_dct.jds
adpcm      | son .wav PCM 8/16/24/32 bits     | exemple_adpcm.adpcm
mdct       | son .wav PCM 8/16/24/32 bits     | exemple_mdct.mdct
video      | DOSSIER d'images .ppm/.png/.jpg/.bmp/.gif | fichier .vd (puis dossier)

ATTENTION AUX GRANDES IMAGES
--------------------------
png8 limite son travail a 32768 seaux de couleurs, mais sur une photo de
plus de 2 millions de pixels le traitement reste long en Python pur.
L'interface affiche maintenant l'avancement et un conseil. Pour une
reconstruction EXACTE et rapide, choisis « Déjà compressé » + deflate.

OU EST ENREGISTRE LE FICHIER DE SORTIE ?
----------------------------------------
Par defaut, l'application propose la sortie A COTE du fichier d'entree.
Ce n'est pas obligatoire. Tu as trois facons de changer :

1. Tape directement le chemin voulu dans la case « 5. Sortie ».
   Exemple : samples/resultats/php.txt.df (chemin relatif au projet)
2. Clique sur « Choisir destination... » (a droite de la case) pour
   choisir le dossier ET le nom du fichier.
3. Clique sur « Changer dossier... » pour garder le meme nom de fichier
   mais ecrire dans un autre dossier.

Des que tu choisis ou tapes une sortie, l'application ne la remplace plus
automatiquement quand tu changes l'entree. Pour revenir a la suggestion,
clique sur « Charger automatiquement l'exemple pour ce codec ».

PUIS-JE METTRE DU SON, DE L'IMAGE OU DE LA VIDEO N'IMPORTE COMMENT ?
------------------------------------------------------------------
Non, il faut respecter le type demande par le codec :

- lz4, bzip2, deflate, brotli, lzma : n'importe quel fichier d'octets passe.
  Donc OUI, .png, .jpg, .mp3, .mp4 ou .zip peuvent etre compresses :
  choisis « Tout fichier » ou « Déjà compressé ». Le resultat est exact.
  Le bouton « probe » (CLI) affiche le format reconnu et le mode conseille.

- png8 et dct : .ppm P6, vrai .png, .jpg séquentiel/progressif, .bmp non
  compresse et .gif anime. Le .png est decode par notre DEFLATE (core/png.py),
  le .jpg par notre Huffman + IDCT (core/jpeg_io.py), le .bmp par
  core/bmp_io.py, le .gif par notre LZW (core/gif_io.py, toutes les frames).

- adpcm et mdct : .wav PCM 8, 16, 24 ou 32 bits. Les echantillons sont
  normalises sur 16 bits. .mp3/.ogg/.flac passent en « Déjà compressé ».

- video : un DOSSIER d'images .ppm/.png/.jpg/.bmp/.gif, melange possible mais
  images de la meme taille.
  Un .mp4 ou .avi n'est pas decode par le codec video, mais le FICHIER
  peut etre compresse sans perte avec « Déjà compressé » + lzma.

POURQUOI LA VIDEO DEMANDE UN DOSSIER ?
--------------------------------------
Le codec « video » ne decode pas le flux H.264 d'un .mp4. On travaille
sur une suite d'images, une par instant de la video. Le dossier entier
est compresse en UN SEUL fichier (par exemple exemple_video.vd).
Le FICHIER .mp4 reste accepte en « Déjà compressé » (octets exacts).
A la decompression, on recupere le dossier d'images.
C'est donc bien une compression de fichiers : plusieurs entrees,
une seule sortie compressee.

Les exemples sont crees par :
    python samples/make_samples.py
ou LANCER.sh / TESTER.sh / TESTER.bat.
"""

_TEST_HELP = """TEST RAPIDE : UN JPEG ET UN MP4
===============================

Tu veux verifier toi-meme en deux minutes ? Voici les deux cas.

CAS 1 - UN FICHIER .jpg
-----------------------
A. Reconstruction EXACTE du fichier .jpg :
   1. Action : « Tester ».
   2. Type : « Tout fichier » ou « Déjà compressé ».
   3. Codec : deflate (ou lz4/lzma/brotli/bzip2).
   4. Entree : ton .jpg. Sortie : par exemple retour.jpg.
   5. Clique sur « Lancer l'action choisie ».
   Attendu : « SHA-256 identique : True ». Le .jpg revient octet pour octet.

B. Decodage en pixels puis recompression :
   1. Action : « Tester ».
   2. Type : « Image ».
   3. Codec : png8 (qualite 256 = au plus 256 couleurs) ou dct.
   4. Entree : ton .jpg sequentiel OU progressif.
   5. Clique sur « Lancer l'action choisie ».
   Attendu : une image .png ou .jds, avec PSNR si le codec est avec perte.
   Ce n'est PAS le meme fichier .jpg : on a decode les pixels, puis
   reencode. Le JPEG progressif (SOF2) est bien accepte.

CAS 2 - UN FICHIER .mp4
-----------------------
1. Action : « Tester ».
2. Type : « Déjà compressé ».
3. Codec : lzma ou deflate.
4. Entree : ton .mp4. Sortie : par exemple retour.mp4.
5. Clique sur « Lancer l'action choisie ».
Attendu : « SHA-256 identique : True ». Le .mp4 revient exactement.

N'utilise PAS le codec « video » avec un .mp4 : il attend un DOSSIER
d'images .ppm/.png/.jpg/.bmp/.gif. Le message te le dira clairement.
Le H.264/AAC n'est pas decode : on compresse les octets du conteneur.

ATTENTION : en action « Decompresser », l'Entree n'est PAS le .mp4 d'origine,
mais le petit fichier .df/.lx01/etc. obtenu apres compression. Le .mp4
reconstruit est la Sortie. Si tu choisis le .mp4 en Entree, le programme
le refusera avec un message clair.

SI UN TEST ECHoue
-----------------
- Lis la ligne « Format detecte » dans Resultats : elle annonce le type
  reconnu et le mode conseille.
- Change de TYPE dans la 2e liste, pas seulement de codec.
- Relance le self-test (menu Actions) pour verifier les 10 codecs.
"""

_LEXIQUE_HELP = """LES NOMS BIZARRES DE LA LISTE
=============================

lz4, bzip2, deflate, brotli, lzma, png8, dct, adpcm, mdct, video
Ce sont seulement des NOMS DE METHODES. Tu n'as pas a les connaitre :
la phrase a cote te dit toujours quel fichier utiliser.

CODEC
    La methode de compression choisie. Il se choisit selon le type
    du fichier d'entree, pas selon ton envie.

ENTREE / SORTIE
    Entree  = ce que tu donnes au programme.
    Sortie  = ce que le programme cree.

TOUT FICHIER / BINAIRE (.txt, .bin, .png, .jpg, .mp4)
    Un fichier d'octets, n'importe lequel. Controle : SHA-256,
    donc reconstruction exacte. C'est ici qu'on compresse .jpg/.mp4.

DEJA COMPRESSE (.mp3, .ogg, .flac, .mp4, .avi, .zip)
    Le fichier est deja compact. On compresse ses octets sans perte,
    sans decoder le JPEG ni le H.264. Gain souvent faible mais reel.

IMAGE .ppm / .png / .jpg / .bmp / .gif
    .ppm = image brute, .png decode par notre DEFLATE,
    .jpg séquentiel/progressif decode par notre Huffman + IDCT,
    .bmp non compresse, .gif anime decode par notre LZW.
    Aucun module zlib / PIL n'est utilise.

SON .wav
    Un son brut en PCM 8, 16, 24 ou 32 bits, normalise sur 16 bits.

SANS PERTE / EXACT
    Le fichier reconstruit est identique octet pour octet.
    Tu vois : « SHA-256 identique : True ».

AVEC PERTE / PROCHE
    Le fichier reconstruit ressemble a l'original mais n'est pas identique.
    Tu vois un nombre en dB (PSNR image, SNR son).
    Plus le nombre est grand, meilleure est la qualite.

QUALITE (1 a 100, ou 1 a 256 pour png8)
    Plus haut = meilleure qualite, mais fichier compresse plus gros.
    256 couleurs pour png8 = reconstruction exacte si l'image en a moins.
    Le champ est grise pour les codecs exacts.

RATIO / GAIN %
    Ratio 10 = fichier 10 fois plus petit. Gain 90 % = 90 % d'espace gagne.

SIGNATURE
    Les premiers octets du fichier compresse, par exemple b'DF01'.
    Elle sert a reconnaitre le format.
"""

_ROLE_HELP = """LE CODEC EST-IL CHOISI SELON LE FICHIER ?
=========================================

Oui. Le codec n'est pas un nom au hasard : il depend du TYPE de fichier
que tu veux compresser. C'est pour cela que l'interface te demande
d'abord « Quel fichier ? » et filtre la liste des codecs toute seule.
Tu n'as plus a faire ce raisonnement toi-meme.

    Ton fichier                  | Codec a choisir
    -----------------------------|-------------------------
    .txt ou .bin                 | lz4, bzip2, deflate, brotli ou lzma
    .ppm/.png/.jpg séquentiel/progressif/.bmp/.gif | png8 ou dct
    .wav PCM 8/16/24/32 bits     | adpcm ou mdct
    dossier d'images             | video
    .mp3/.ogg/.flac/.mp4/.avi    | « Déjà compressé » + deflate/lzma

Si tu choisis le mauvais codec, le programme le dira dans la zone
« Resultats » avec un conseil.

Exemple : si tu as un son, tu prends adpcm ou mdct.
Si tu as une image, tu prends png8 ou dct.
Si tu as un dossier de images, tu prends video.
"""

_INTERFACE_HELP = """COMPRENDRE L'INTERFACE ETAPE PAR ETAPE
======================================

Regarde l'onglet « Utiliser » de haut en bas.

1. QUESTION 1 - « Que veux-tu faire ? »
   Tu choisis : Compresser, Decompresser ou Tester (aller-retour).
   Ce choix change automatiquement les indications Entree et Sortie :
   - Compresser   : Entree = original, Sortie = fichier compresse.
   - Decompresser : Entree = compresse, Sortie = fichier reconstruit.
   - Tester       : Entree = original, Sortie = reconstruit.

2. QUESTION 2 - « Quel fichier ? »
   Tu choisis : Texte, Image, Son, Video ou Deja compresse.
   La liste des codecs est alors FILTREE automatiquement :
   Texte -> lz4/bzip2/deflate/brotli/lzma, Image -> png8/dct,
   Son -> adpcm/mdct, Video -> video.

3. CODEC
   Tu choisis dans la liste deja adaptee. La phrase t'explique tout.

4. PANNEAU BLEU
   Il rappelle l'action, le type, l'entree, la sortie et l'exemple.
   Si tu es perdu, lis-le.

5. BOUTON « Charger automatiquement l'exemple pour ce codec »
   Clique dessus : les cases se remplissent seules selon ton action.
   C'est le moyen le plus sur de commencer.

6. ENTREE / SORTIE
   Entree = ce que tu donnes. Sortie = ce que le programme cree.
   Le bouton « Parcourir... » de gauche ouvre l'entree.
   A droite, « Choisir destination... » choisit le dossier ET le nom,
   et « Changer dossier... » garde le nom mais change le dossier.
   Tu peux aussi taper le chemin directement dans la case « Sortie ».
   Donc non, la sortie n'est pas forcee a etre dans le dossier de l'entree.

7. « Lancer l'action choisie »
   Un seul bouton a utiliser pour ton choix. Les boutons directs
   Compresser / Decompresser / Aller-retour restent disponibles.

8. RESULTATS (en bas)
   Taille avant/apres, gain, signature, verification.

9. MENU AIDE (en haut)
   - Quel fichier choisir ?
   - Le role du codec
   - Comprendre l'interface
   - Pourquoi la video est un dossier / .mp4 ?
   - A quoi servent les samples
   - Lexique des termes
"""

_VIDEO_HELP = """POURQUOI LA VIDEO EST UN DOSSIER ET PAS UN FICHIER ?
====================================================

REPONSE COURTE : le codec « video » n'entre pas un .mp4/.avi, mais le
FICHIER .mp4/.avi est accepté en mode « Déjà compressé ».

Ce projet n'utilise pas ffmpeg. Pour faire de la video « from scratch »,
on utilise une suite d'images, et le dossier peut mélanger les formats
que l'on sait décoder nous-mêmes (toutes de la même taille) :

    samples/frames/frame_0000.ppm
    samples/frames/frame_0001.png
    samples/frames/frame_0002.jpg
    samples/frames/frame_0003.bmp
    ...

Chaque image est une image de la video. Le codec video :
- compresse TOUT le dossier en UN SEUL fichier, par exemple video.vd ;
- garde une image complete de temps en temps (image I) ;
- entre deux images completes, ne garde que les mouvements (image P).

A la decompression, tu choisis un dossier de sortie et tu retrouves
les images reconstruites.

Donc oui, c'est bien de la compression : plusieurs fichiers en entree,
un seul fichier compresse en sortie, puis plusieurs fichiers en retour.
Les noms frame_0000.ppm sont ceux des EXEMPLES. Tes propres images
peuvent s'appeler autrement : l'important est d'etre dans un dossier.
Pour un .mp4/.avi : choisis « Déjà compressé » + deflate/lzma. Le fichier
est reconstruit exactement (SHA-256), et le programme affiche ses
métadonnées (durée, nombre d'images) via sa signature RIFF/MP4.
"""

_SAMPLES_HELP = """A QUOI SERVENT LES SAMPLES ?
=============================

Les fichiers dans samples/ sont des EXEMPLES pour tester.
Ils ne sont pas obligatoires et pas caches : tu peux les ouvrir,
les modifier ou les remplacer.

Ils sont crees automatiquement par :
    python samples/make_samples.py
ou en double-cliquant sur TESTER.bat / en lançant TESTER.sh.

Ils contiennent :
    texte.txt    : texte repetitif, ideal pour lz4/bzip2/deflate/brotli/lzma
    image.ppm / image.png / image.jpg / image.bmp : images pour png8/dct
    (tu peux aussi mettre ton propre .gif anime)
    audio.wav    : son simple, ideal pour adpcm/mdct
    frames/      : 8 images PPM, ideal pour video

Le bouton « Charger automatiquement l'exemple pour ce codec » utilise
ces fichiers pour remplir les cases. C'est seulement un racourci.
Après, tu peux choisir tes propres fichiers avec « Parcourir... ».
"""

_REFS_HELP = """REFERENCES GITHUB ET CONFORMITE
================================

Les dépôts cites dans le sujet ont servi de MODELES, jamais de code copie.
Les anciens clones ont ete supprimes. Le detail est dans docs/github_analysis.md.

REFERENCE                          | RESPECTE ? | DETAIL
-----------------------------------|------------|-------------------------------
nayuki/Reference-Huffman-coding    | OUI        | Huffman canonique maison, core/huffman.py
pynflate/pynflate                  | OUI        | LZ77 + Huffman, mais conteneur DF01 maison
pfalcon/pyflate (deflate)          | OUI        | meme principe, pas un flux zlib officiel
LZ77 simple (julyanserra, etc.)    | OUI        | core/lz77.py avec table de hachage
pfalcon/pyflate (bzip2)            | OUI        | BWT + MTF + RLE + Huffman dans text_bzip2.py
Brotli (brotlidecpy, brotlipython) | OUI        | variante BR01 : LZ77 + range coder + contextes
7-zip / minlzma (LZMA, LZMA2)      | OUI        | variante LX01 : etat + arbre + range coder
LZ4 gist weigon                    | OUI        | token 4+4 bits, offset 16 bits, encoding maison

DEPOTS DEJA ACCEPTES A L'EXAMEN
-------------------------------
Thyran85/Tech_Compression, Jadensan999/compression et Nau-stack-110/CodecScope
ont ete acceptes. Ils sont hors sujet au sens strict du "from scratch" :
Pillow, NumPy, FFmpeg, 7z, Streamlit ou des modules natifs font le travail.
On ne reprend QUE leur couverture des formats et leur clarte d'interface.
Notre projet reste dans le sujet : il fait la meme chose en Python pur.

ATTENTION DANS LE RAPPORT GITHUB
-------------------------------
Nos formats DF01, BZS1, BR01, LX01, JDS1, AD01, AM01, VD01 sont LES NOTRES.
Ils suivent les memes principes que DEFLATE, bzip2, Brotli, LZMA, PNG, LZ4,
mais ne sont pas des fichiers zlib/gzip/bzip2/br/xz officiels.
C'est volontaire : aucun wrapper natif n'est utilise.

Brotli et LZMA sont donc bien presents dans les 10 codecs, mais sous nos
signatures BR01 et LX01. Ce sont des variantes pedagogiques "from scratch",
pas des fichiers .br ou .xz compatibles avec les outils systeme.
"""

_BENCH_HELP = """BANC DE TEST ET RAPPORT HTML
============================

Ce programme n'est pas un clone de WinRAR : c'est un banc de test.
Il prouve que les algorithmes fonctionnent et il les compare.

1. Clique sur « Benchmark » : tu vois les 10 codecs, les octets avant/apres,
   le ratio, le gain, l'entropie, les temps, les debits et la qualite.
2. Clique sur « Rapport HTML » : le programme ecrit rapport_analyse.html
   a la racine du projet. Ouvre-le dans ton navigateur : les tableaux et
   les graphiques en barres sont du SVG genere par notre code, sans Matplotlib.

Colonnes importantes :
- ratio = fois plus petit ; gain % = espace economise ;
- entropie = bits d'information par octet du flux compresse ;
- enc/dec MB/s = debit, donc temps de calcul ;
- « exact » = SHA-256 identique apres reconstruction ;
- « dB » = avec perte, PSNR (image/video) ou SNR (son).

Le rapport HTML se retrouve aussi avec : python main.py report
"""


class App:
    def __init__(self, root):
        self.root = root
        self.root.title("Compression From Scratch - guide complet")
        self.root.geometry("920x680")
        self.root.minsize(820, 580)

        self.action = tk.StringVar(value="roundtrip")
        self.action_display = tk.StringVar(value=_ACTIONS["roundtrip"])
        self.family = tk.StringVar(value="texte")
        self.family_display = tk.StringVar(value=_FAMILIES["texte"]["label"])
        self.codec = tk.StringVar(value="lz4")
        self.codec_display = tk.StringVar(value=_LABEL["lz4"])
        self.quality = tk.IntVar(value=85)
        self.status = tk.StringVar(value="Pret : choisis un codec, puis clique sur Charger l'exemple.")
        self.input_path = tk.StringVar()
        self.output_path = tk.StringVar()
        self.output_auto = True
        self.input_place = _PLACE_IN
        self.output_place = _PLACE_OUT
        self.example_hint = tk.StringVar(value="")
        self._log_queue = queue.Queue()

        self._build_menu()
        self._build()
        self._on_codec()
        self.root.after(100, self._drain_log)

    def _build_menu(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        navigation = tk.Menu(menubar, tearoff=0)
        navigation.add_command(label="Accueil / Utiliser", command=lambda: self._tab(0))
        navigation.add_command(label="Comprendre / Aide", command=lambda: self._tab(1))
        navigation.add_separator()
        navigation.add_command(label="Charger un exemple", command=self._load_example)
        navigation.add_separator()
        navigation.add_command(label="Quitter", command=self.root.destroy)
        menubar.add_cascade(label="Navigation", menu=navigation)

        actions = tk.Menu(menubar, tearoff=0)
        actions.add_command(label="Compresser", command=self._run_compress)
        actions.add_command(label="Decompresser", command=self._run_decompress)
        actions.add_command(label="Aller-retour + metriques", command=self._run_roundtrip)
        actions.add_separator()
        actions.add_command(label="Self-test", command=self._run_selftest)
        actions.add_command(label="Benchmark", command=self._run_benchmark)
        actions.add_command(label="Rapport HTML", command=self._run_report)
        menubar.add_cascade(label="Actions", menu=actions)

        aide = tk.Menu(menubar, tearoff=0)
        aide.add_command(label="Guide general", command=lambda: self._show_help("guide"))
        aide.add_command(label="Quel fichier choisir ?", command=lambda: self._show_help("files"))
        aide.add_command(label="Test rapide JPEG / MP4", command=lambda: self._show_help("test"))
        aide.add_command(label="Le role du codec", command=lambda: self._show_help("role"))
        aide.add_command(label="Comprendre l'interface", command=lambda: self._show_help("interface"))
        aide.add_command(label="Pourquoi la video est un dossier / .mp4 ?", command=lambda: self._show_help("video"))
        aide.add_command(label="A quoi servent les samples", command=lambda: self._show_help("samples"))
        aide.add_command(label="Lexique des termes (lz4, PSNR...)", command=lambda: self._show_help("lexique"))
        aide.add_command(label="Références GitHub / conformité", command=lambda: self._show_help("refs"))
        aide.add_command(label="Banc de test et rapport HTML", command=lambda: self._show_help("bench"))
        aide.add_separator()
        aide.add_command(label="Charger l'exemple automatique", command=self._load_example)
        menubar.add_cascade(label="Aide", menu=aide)

    def _tab(self, index):
        self.tabs.select(index)

    def _set_help(self, text):
        self.help_text.configure(state=tk.NORMAL)
        self.help_text.delete("1.0", tk.END)
        self.help_text.insert(tk.END, text)
        self.help_text.configure(state=tk.DISABLED)

    def _show_help(self, topic):
        self._tab(1)
        texts = {
            "files": _FILES_HELP,
            "test": _TEST_HELP,
            "role": _ROLE_HELP,
            "interface": _INTERFACE_HELP,
            "video": _VIDEO_HELP,
            "samples": _SAMPLES_HELP,
            "lexique": _LEXIQUE_HELP,
            "refs": _REFS_HELP,
            "bench": _BENCH_HELP,
        }
        self._set_help(texts.get(topic, _GUIDE))

    def _sample_paths(self, name):
        samples = os.path.join(_ROOT, "samples")
        packed = os.path.join(samples, "exemple_" + name + _EXT[name])
        if name in ("lz4", "bzip2", "deflate", "brotli", "lzma"):
            return (os.path.join(samples, "texte.txt"), packed)
        if name in ("png8", "dct"):
            return (os.path.join(samples, "image.png"), packed)
        if name in ("adpcm", "mdct"):
            return (os.path.join(samples, "audio.wav"), packed)
        return (os.path.join(samples, "frames"), packed)

    def _rebuild_path(self, name):
        original, _ = self._sample_paths(name)
        if name == "video":
            return os.path.join(_ROOT, "samples", "retour_frames")
        return os.path.join(_ROOT, "samples",
                            "retour_" + os.path.basename(original))

    def _paths_for_action(self, name):
        original, packed = self._sample_paths(name)
        action = self.action.get()
        if action == "compress":
            return original, packed
        if action == "decompress":
            return packed, self._rebuild_path(name)
        return original, self._rebuild_path(name)

    def _ensure_examples(self, name):
        from samples.make_samples import make_text, make_image, make_audio, make_frames
        if name in ("lz4", "bzip2", "deflate", "brotli", "lzma"):
            make_text()
        elif name in ("png8", "dct"):
            make_image()
        elif name in ("adpcm", "mdct"):
            make_audio()
        else:
            make_frames()

        original, packed = self._sample_paths(name)
        blob = self._encode_args(_CODECS[name][0], name, original)
        with open(packed, "wb") as handle:
            handle.write(blob)
        return original, packed

    def _suggest_output(self, path, name):
        action = self.action.get()
        folder = os.path.dirname(path)
        if action == "compress":
            extension = _EXT[name]
            if extension and path.lower().endswith(extension.lower()):
                # image.png + png8 ne doit pas donner image.png.png.
                root, old = os.path.splitext(path)
                return root + "_" + name + old
            return path + extension
        base = os.path.basename(path)
        if name == "video":
            return os.path.join(folder, "retour_frames")
        if action == "decompress":
            root, extension = os.path.splitext(base)
            original_ext = _EXT_TO_ORIGINAL.get(extension, extension)
            return os.path.join(folder, "retour_" + root + original_ext)
        return os.path.join(folder, "retour_" + base)

    def _on_action(self, label=None):
        if label is not None:
            self.action.set(_ACTION_FROM_LABEL[label])
        self.action_display.set(_ACTIONS[self.action.get()])
        family = _FAMILIES[self.family.get()]
        self._set_placeholders(self.codec.get())
        self._set_status("Action : " + _ACTIONS[self.action.get()] +
                        " | Type : " + family["label"] + ".")

    def _on_family(self, label=None):
        if label is not None:
            self.family.set(_FAMILY_FROM_LABEL[label])
        family = _FAMILIES[self.family.get()]
        self.family_display.set(family["label"])
        keys = family["codecs"]
        self.codec_combo.configure(values=[_LABEL[key] for key in keys])
        if self.codec.get() not in keys:
            self.codec.set(keys[0])
        self._on_codec()
        self._set_status("Type : " + family["label"] + ". " +
                        "Codecs possibles : " + ", ".join(keys) + ".")

    def _launch(self):
        action = self.action.get()
        if action == "compress":
            self._run_compress()
        elif action == "decompress":
            self._run_decompress()
        else:
            self._run_roundtrip()

    def _load_example(self):
        name = self.codec.get()
        try:
            self._ensure_examples(name)
        except Exception as exc:
            self._write("ERREUR : impossible de créer l'exemple : " + str(exc))
            self._set_status("Echec de la création de l'exemple")
            return

        src, dst = self._paths_for_action(name)
        self.input_path.set(src)
        self.input_entry.configure(foreground="black")
        self.output_path.set(dst)
        self.output_entry.configure(foreground="black")
        self.output_auto = True

        self._tab(0)
        self._write("-" * 60)
        self._write("EXEMPLE PRET POUR : " + _ACTIONS[self.action.get()].upper() +
                    " / " + name.upper())
        self._write("  ENTREE : " + src)
        self._write("  SORTIE : " + dst)
        self._write("Clique maintenant sur « Lancer l'action choisie ».")
        self._write("-" * 60)
        self._set_status("Exemple pret. Clique sur Lancer l'action choisie.")

    def _build(self):
        outer = ttk.Frame(self.root, padding=10)
        outer.pack(fill=tk.BOTH, expand=True)

        title = ttk.Label(outer, text="Compression From Scratch",
                          font=("Segoe UI", 16, "bold"))
        title.pack(anchor="w")

        sub = ttk.Label(outer, text="Choisis un codec, le panneau t'explique quoi selectionner.",
                        foreground="#555555")
        sub.pack(anchor="w", pady=(2, 8))

        tabs = ttk.Notebook(outer)
        tabs.pack(fill=tk.BOTH, expand=True)
        self.tabs = tabs

        use = ttk.Frame(tabs, padding=10)
        understand = ttk.Frame(tabs, padding=10)
        tabs.add(use, text="Utiliser")
        tabs.add(understand, text="Comprendre / Aide")

        self._build_use(use)
        self._build_guide(understand)

    def _build_use(self, parent):
        first = ttk.Frame(parent)
        first.pack(fill=tk.X, pady=(0, 6))

        ttk.Label(first, text="1. Que veux-tu faire ?",
                  font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)
        action_combo = ttk.Combobox(first, textvariable=self.action_display,
                                    values=list(_ACTIONS.values()),
                                    state="readonly", width=22)
        action_combo.pack(side=tk.LEFT, padx=(8, 18))
        action_combo.bind("<<ComboboxSelected>>",
                          lambda _: self._on_action(action_combo.get()))

        ttk.Label(first, text="2. Quel fichier ?",
                  font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)
        family_combo = ttk.Combobox(first, textvariable=self.family_display,
                                    values=[item["label"] for item in _FAMILIES.values()],
                                    state="readonly", width=40)
        family_combo.pack(side=tk.LEFT, padx=(8, 0))
        family_combo.bind("<<ComboboxSelected>>",
                          lambda _: self._on_family(family_combo.get()))

        row = ttk.Frame(parent)
        row.pack(fill=tk.X, pady=(0, 4))

        ttk.Label(row, text="3. Codec (adapté au choix)",
                  font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)
        self.codec_combo = ttk.Combobox(
            row,
            textvariable=self.codec_display,
            values=[_LABEL[key] for key in _FAMILIES[self.family.get()]["codecs"]],
            state="readonly",
            width=66,
        )
        self.codec_combo.pack(side=tk.LEFT, padx=(8, 16))
        self.codec_combo.bind("<<ComboboxSelected>>",
                              lambda _: self._on_codec(self.codec_combo.get()))

        ttk.Label(row, text="Qualite", font=("Segoe UI", 10, "bold")).pack(side=tk.LEFT)
        self.quality_spin = ttk.Spinbox(row, from_=1, to=100,
                                        textvariable=self.quality, width=6)
        self.quality_spin.pack(side=tk.LEFT, padx=8)

        ttk.Label(parent, text="Le nom (lz4, dct...) est juste le nom de la méthode. La phrase ci-dessus dit tout.",
                  foreground="#666666").pack(anchor="w", pady=(0, 4))

        self.info = tk.Text(parent, height=8, wrap="word", bg="#f4f6f8",
                            relief=tk.GROOVE, font=("Segoe UI", 10))
        self.info.pack(fill=tk.X, pady=(0, 6))
        self.info.configure(state=tk.DISABLED)

        example_row = ttk.Frame(parent)
        example_row.pack(fill=tk.X, pady=(0, 10))
        ttk.Button(example_row, text="Charger automatiquement l'exemple pour ce codec",
                   command=self._load_example).pack(side=tk.LEFT)
        ttk.Label(example_row, textvariable=self.example_hint,
                  foreground="#8a5a00").pack(side=tk.LEFT, padx=(12, 0))

        ttk.Label(parent, text="4. Entree", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        erow = ttk.Frame(parent)
        erow.pack(fill=tk.X, pady=(2, 8))
        self.input_entry = tk.Entry(erow, textvariable=self.input_path,
                                    font=("Segoe UI", 10), relief=tk.GROOVE)
        self.input_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(erow, text="Parcourir...", command=self._choose_input).pack(side=tk.LEFT, padx=(8, 0))

        ttk.Label(parent, text="5. Sortie (tu peux changer le dossier)",
                  font=("Segoe UI", 10, "bold")).pack(anchor="w")
        srow = ttk.Frame(parent)
        srow.pack(fill=tk.X, pady=(2, 10))
        self.output_entry = tk.Entry(srow, textvariable=self.output_path,
                                     font=("Segoe UI", 10), relief=tk.GROOVE)
        self.output_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(srow, text="Choisir destination...",
                   command=self._choose_output).pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(srow, text="Changer dossier...",
                   command=self._choose_folder_output).pack(side=tk.LEFT, padx=(6, 0))

        ttk.Label(parent, text="6. Lancer", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        actions = ttk.Frame(parent)
        actions.pack(fill=tk.X, pady=(2, 10))
        ttk.Button(actions, text="Lancer l'action choisie", command=self._launch).pack(
            side=tk.LEFT, padx=(0, 10))
        ttk.Button(actions, text="Compresser", command=self._run_compress).pack(side=tk.LEFT, padx=(0, 6))
        ttk.Button(actions, text="Decompresser", command=self._run_decompress).pack(side=tk.LEFT, padx=6)
        ttk.Button(actions, text="Aller-retour", command=self._run_roundtrip).pack(side=tk.LEFT, padx=6)
        ttk.Button(actions, text="Self-test", command=self._run_selftest).pack(side=tk.LEFT, padx=6)
        ttk.Button(actions, text="Benchmark", command=self._run_benchmark).pack(side=tk.LEFT, padx=6)
        ttk.Button(actions, text="Rapport HTML", command=self._run_report).pack(side=tk.LEFT, padx=6)

        ttk.Label(parent, text="Resultats", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        logrow = ttk.Frame(parent)
        logrow.pack(fill=tk.BOTH, expand=True)
        self.log = tk.Text(logrow, height=12, wrap="word", bg="white",
                           relief=tk.GROOVE, font=("Consolas", 10))
        self.log.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll = ttk.Scrollbar(logrow, command=self.log.yview)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.log.configure(yscrollcommand=scroll.set)

        ttk.Label(parent, textvariable=self.status, foreground="#27632a").pack(anchor="w", pady=(6, 0))

        self._bind_placeholder(self.input_entry, self.input_path, "input")
        self._bind_placeholder(self.output_entry, self.output_path, "output")
        self.output_entry.bind("<KeyRelease>", self._output_edited)

    def _build_guide(self, parent):
        self.help_text = tk.Text(parent, wrap="word", bg="white", relief=tk.GROOVE,
                                 font=("Consolas", 10))
        self.help_text.pack(fill=tk.BOTH, expand=True)
        self.help_text.insert(tk.END, _GUIDE)
        self.help_text.configure(state=tk.DISABLED)

    def _output_edited(self, _event):
        if self._value(self.output_path, "output_place"):
            self.output_auto = False

    def _bind_placeholder(self, entry, var, which):
        def focus_in(_event):
            current = getattr(self, which + "_place")
            if var.get() == current:
                entry.delete(0, tk.END)
                entry.configure(foreground="black")

        def focus_out(_event):
            current = getattr(self, which + "_place")
            if not var.get():
                entry.delete(0, tk.END)
                entry.insert(0, current)
                entry.configure(foreground="#888888")

        entry.bind("<FocusIn>", focus_in)
        entry.bind("<FocusOut>", focus_out)
        entry.insert(0, getattr(self, which + "_place"))
        entry.configure(foreground="#888888")

    def _set_placeholders(self, name):
        action = self.action.get()
        if action == "decompress":
            new_in = "Choisir le fichier COMPRESSÉ à décompresser..."
        elif name == "video":
            new_in = "Choisir le DOSSIER des images .ppm/.png/.jpg/.bmp/.gif (ex: samples/frames)..."
        else:
            new_in = "Choisir un fichier " + _CODECS[name][2].lower() + " ..."

        if action == "compress":
            new_out = ("Choisir le nom du fichier .vd a créer..."
                       if name == "video" else
                       "Choisir le nom du fichier " + _EXT[name] + " a créer...")
        else:
            new_out = ("Choisir le DOSSIER où écrire les images reconstruites..."
                       if name == "video" else
                       "Choisir le nom du fichier reconstruit a créer...")

        for entry, var, attr, value in (
            (self.input_entry, self.input_path, "input_place", new_in),
            (self.output_entry, self.output_path, "output_place", new_out),
        ):
            old = getattr(self, attr)
            if var.get() in ("", old, _PLACE_IN, _PLACE_OUT) or var.get().startswith("Choisir "):
                entry.delete(0, tk.END)
                entry.insert(0, value)
                entry.configure(foreground="#888888")
                setattr(self, attr, value)
                if attr == "output_place":
                    self.output_auto = True

    def _on_codec(self, label=None):
        if label is not None:
            self.codec.set(_KEY_FROM_LABEL[label])
        self.codec_display.set(_LABEL[self.codec.get()])
        name = self.codec.get()
        info = _INFO[name]
        limit = 256 if name == "png8" else 100
        self.quality_spin.configure(from_=1, to=limit,
                                    state=("disabled" if name in
                                           ("lz4", "bzip2", "deflate", "brotli",
                                            "lzma", "adpcm") else "normal"))
        if self.quality.get() > limit:
            self.quality.set(limit)

        action = self.action.get()
        family = _FAMILIES[self.family.get()]
        if action == "decompress":
            input_text = "le fichier compressé à décompresser"
            output_text = "le fichier ou le dossier reconstruit"
        elif name == "video" and action == "compress":
            input_text = "un dossier d'images .ppm/.png/.jpg/.bmp/.gif"
            output_text = "un fichier .vd"
        else:
            input_text = info["in"]
            output_text = "le fichier ou dossier reconstruit"

        lines = [
            "ACTION : " + _ACTIONS[action],
            "TYPE DE FICHIER : " + family["label"] + " -> " + family["hint"],
            "CODEC : " + name.upper() + "   ->   " + _LABEL[name],
            "",
            "ENTRÉE (bouton Parcourir de gauche) : " + input_text,
            "SORTIE (bouton Choisir destination a droite) : " + output_text,
            "",
            "Exemple déjà prêt : " + _SAMPLE_DISPLAY[name],
            "Si tu ne sais pas quoi choisir : clique sur le bouton « Charger automatiquement l'exemple » juste en dessous.",
            "",
            "Ce que ça fait : " + info["what"],
            "Résultat : " + info["verdict"],
            "Conseil : " + info["tip"],
        ]
        self.info.configure(state=tk.NORMAL)
        self.info.delete("1.0", tk.END)
        self.info.insert(tk.END, "\n".join(lines))
        self.info.configure(state=tk.DISABLED)
        self.example_hint.set("Exemple conseillé : " + _SAMPLE_DISPLAY[name])
        self._set_placeholders(name)
        self._set_status("Choisis : action, type, codec. Puis charge un exemple ou utilise Parcourir.")

    def _value(self, var, attr):
        value = var.get()
        return "" if value in (getattr(self, attr), _PLACE_IN, _PLACE_OUT) or value.startswith("Choisir ") else value

    def _input_filetypes(self, name, action):
        if action == "decompress":
            ext = _EXT.get(name, "")
            if not ext:
                return [_ALL_FILES]
            return [("Fichier " + name + " (" + ext + ")", "*" + ext), _ALL_FILES]
        if name in ("png8", "dct"):
            return [("Images décodables", _IMAGE_PATTERNS), _ALL_FILES]
        if name in ("adpcm", "mdct"):
            return [("Son WAV PCM", "*.wav"), _ALL_FILES]
        return [_ALL_FILES]

    def _output_filetypes(self, name, action):
        if action == "decompress":
            ext = _EXT_TO_ORIGINAL.get(name) or _EXT.get(name, "")
        else:
            ext = _EXT.get(name, "")
        if not ext:
            return [_ALL_FILES]
        return [("Fichier " + ext, "*" + ext), _ALL_FILES]

    def _choose_input(self):
        name = self.codec.get()
        action = self.action.get()
        if action == "decompress":
            path = filedialog.askopenfilename(
                title="Fichier compressé à décompresser",
                filetypes=self._input_filetypes(name, action))
        elif name == "video":
            path = filedialog.askdirectory(
                title="Dossier d'images .ppm/.png/.jpg/.bmp/.gif")
        else:
            path = filedialog.askopenfilename(
                title="Fichier à traiter",
                filetypes=self._input_filetypes(name, action))
        if path:
            self.input_entry.configure(foreground="black")
            self.input_path.set(path)
            if self.output_auto or not self._value(self.output_path, "output_place"):
                self.output_path.set(self._suggest_output(path, name))
                self.output_entry.configure(foreground="black")
                self.output_auto = True

    def _choose_output(self):
        name = self.codec.get()
        needs_folder = name == "video" and self.action.get() != "compress"
        if needs_folder:
            path = filedialog.askdirectory(title="Dossier où écrire les images reconstruites")
        else:
            action = self.action.get()
            filetypes = self._output_filetypes(name, action)
            ext = (_EXT_TO_ORIGINAL.get(name) if action == "decompress"
                   else _EXT.get(name, ""))
            path = filedialog.asksaveasfilename(
                title="Fichier de sortie", filetypes=filetypes,
                defaultextension=ext or None)
        if path:
            self.output_entry.configure(foreground="black")
            self.output_path.set(path)
            self.output_auto = False

    def _choose_folder_output(self):
        folder = filedialog.askdirectory(title="Dossier où enregistrer la sortie")
        if not folder:
            return
        name = self.codec.get()
        needs_folder = name == "video" and self.action.get() != "compress"
        if needs_folder:
            target = folder
        else:
            current = self._value(self.output_path, "output_place")
            filename = os.path.basename(current) if current else "sortie" + _EXT.get(name, "")
            target = os.path.join(folder, filename)
        self.output_path.set(target)
        self.output_entry.configure(foreground="black")
        self.output_auto = False
        self._set_status("Sortie changée : " + target)

    def _write(self, text):
        """Dépose un message dans la file : appelable depuis un thread."""
        self._log_queue.put(("log", text))

    def _set_status(self, text):
        self._log_queue.put(("status", text))

    def _drain_log(self):
        """Applique les messages sur le thread Tk, jamais depuis le worker."""
        while True:
            try:
                kind, text = self._log_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "status":
                self.status.set(text)
            else:
                self.log.insert(tk.END, text + "\n")
                self.log.see(tk.END)
        self.root.after(100, self._drain_log)

    def _snapshot(self):
        """Copie les variables Tk sur le thread principal, avant le worker."""
        return {
            "codec": self.codec.get(),
            "quality": self.quality.get(),
            "src": self._value(self.input_path, "input_place"),
            "dst": self._value(self.output_path, "output_place"),
        }

    def _task(self, fn):
        snap = self._snapshot()
        def worker():
            self._set_status("Travail en cours...")
            try:
                fn(snap)
            except Exception as exc:
                self._write("ERREUR : " + type(exc).__name__ + " : " + str(exc))
                self._write("Conseil : ouvre le menu Aide > Quel fichier choisir ?")
                self._set_status("Echec")
        threading.Thread(target=worker, daemon=True).start()

    def _require(self, snap=None):
        if snap is None:
            src = self._value(self.input_path, "input_place")
            dst = self._value(self.output_path, "output_place")
        else:
            src = snap["src"]
            dst = snap["dst"]
        if not src or not dst:
            raise ValueError("choisis l'entree ET la sortie avec les boutons Parcourir")
        if os.path.abspath(src) == os.path.abspath(dst):
            raise ValueError("l'entree et la sortie sont le MEME fichier : choisis une autre sortie")
        return src, dst

    def _check_input(self, name, src):
        if name != "video" and not os.path.isfile(src):
            raise ValueError("choisis un FICHIER, pas un dossier : " + src)
        if name == "video":
            if not os.path.isdir(src):
                raise ValueError("video : choisis un DOSSIER d'images, pas un fichier")
            frames = [n for n in os.listdir(src)
                      if n.lower().endswith((".ppm", ".png", ".jpg", ".jpeg", ".bmp", ".gif"))]
            if not frames:
                raise ValueError("video : le dossier ne contient aucune image .ppm/.png/.jpg/.bmp/.gif")
            return
        with open(src, "rb") as handle:
            head = handle.read()
        if name in ("png8", "dct"):
            recognized = (head.startswith(b"P6") or
                          head.startswith(b"\x89PNG\r\n\x1a\n") or
                          head.startswith(b"\xff\xd8") or
                          head.startswith(b"BM") or
                          head.startswith((b"GIF87a", b"GIF89a")))
            if not recognized:
                raise ValueError("image : choisis .ppm P6, .png, .jpg séquentiel/progressif, .bmp ou .gif. "
                                 + describe(head, src))
            info = probe(head, src)
            if not info.get("raw", False):
                raise ValueError("image : ce format n'est pas décodable en pixels. "
                                 + describe(head, src))
            width = info.get("width", 0)
            height = info.get("height", 0)
            if width * height > 2_000_000:
                self._write("Conseil : image " + str(width) + "x" + str(height) +
                            ". png8 va réduire les couleurs à la palette choisie "
                            "(avec perte) et écrire un NOUVEAU PNG. En Python pur, "
                            "cela peut être long. Pour garder ton PNG exact, "
                            "choisis « Déjà compressé » + deflate.")
            return
        if name in ("adpcm", "mdct"):
            if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
                info = probe(head, src)
                if info.get("raw"):
                    return
                raise ValueError("son : WAV non PCM. " + describe(head, src))
            raise ValueError("son : choisis un .wav PCM. " + describe(head, src))

    def _encode_args(self, encoder, name, source=None, quality=None):
        if quality is None:
            quality = self.quality.get()
        src = source if source is not None else self._value(self.input_path, "input_place")
        if name == "video":
            return encoder(read_frame_folder(src), quality=quality)
        with open(src, "rb") as handle:
            data = handle.read()
        if name == "mdct" or name == "dct":
            return encoder(data, quality=quality)
        if name == "png8":
            return encoder(data, max_colors=quality,
                           progress=self._write)
        return encoder(data)

    def _decode_args(self, decoder, name, payload, dst=None):
        if dst is None:
            dst = self._value(self.output_path, "output_place")
        if name == "video":
            frames = decoder(payload)
            write_frame_folder(dst, frames)
            return frames
        data = decoder(payload)
        result = data
        if name in ("png8", "dct") and dst.lower().endswith(".png"):
            width, height, pixels = read_ppm(data)
            result = write_png(width, height, pixels)
        with open(dst, "wb") as handle:
            handle.write(result)
        return data

    def _run_compress(self):
        self._task(self._compress)

    def _compress(self, snap=None):
        snap = snap or self._snapshot()
        name = snap["codec"]
        src, dst = self._require(snap)
        self._check_input(name, src)
        if os.path.isfile(src):
            with open(src, "rb") as handle:
                head = handle.read(65536)
            info = probe(head, src)
            self._write("Format detecte : " + describe(head, src))
            if not info.get("raw", False):
                self._write("Conseil : " + info["name"] +
                            " est deja compresse ; le gain restera faible. "
                            "Garde lz4 pour la vitesse ou teste deflate/lzma.")
        packed = self._encode_args(_CODECS[name][0], name, src,
                                   quality=snap["quality"])
        with open(dst, "wb") as handle:
            handle.write(packed)
        size = os.path.getsize(src) if os.path.isfile(src) else len(read_frame_folder(src))
        self._write("Compression " + name.upper())
        self._write("  Entree : " + src)
        self._write("  Taille avant : " + str(size) + " octets")
        self._write("  Taille apres : " + str(len(packed)) + " octets")
        self._write("  Gain : " + f"{saved(size, len(packed)):.1f}" + " %")
        self._write("  Sortie : " + dst)
        self._set_status("Compression terminee")

    def _run_decompress(self):
        self._task(self._decompress)

    def _decompress(self, snap=None):
        snap = snap or self._snapshot()
        name = snap["codec"]
        src, dst = self._require(snap)
        with open(src, "rb") as handle:
            payload = handle.read()
        expected = _MAGIC.get(name)
        if expected and not payload.startswith(expected):
            raise ValueError(
                "decompression : l'entree doit etre le fichier " + _EXT[name] +
                " produit par " + name + ", pas le fichier d'origine. "
                "Signature attendue " + repr(expected[:4]) + ", recu " +
                repr(payload[:4]) + ". Pour partir d'un .mp4, choisis "
                "Compresser ou Tester avec « Deja compresse ».")
        result = self._decode_args(_CODECS[name][1], name, payload, dst)
        count = (str(len(result)) + " images") if name == "video" else (
            str(len(result)) + " octets")
        self._write("Decompression " + name.upper())
        self._write("  Fichier lu : " + src)
        self._write("  Signature trouvee : " + repr(payload[:4]))
        self._write("  Sortie : " + dst + " (" + count + ")")
        self._set_status("Decompression terminee")

    def _run_roundtrip(self):
        self._task(self._roundtrip)

    def _image_pixels(self, data):
        return read_image(data)[2]

    def _explain_quality(self, name, value):
        if name in ("png8", "dct", "video"):
            return ("PSNR " + f"{value:.2f}" + " dB. Au-dessus de 30 dB, l'image est proche de l'originale.")
        return ("SNR " + f"{value:.2f}" + " dB. Au-dessus de 20 dB, le son est proche de l'original.")

    def _roundtrip(self, snap=None):
        snap = snap or self._snapshot()
        name = snap["codec"]
        src, dst = self._require(snap)
        self._check_input(name, src)
        packed = self._encode_args(_CODECS[name][0], name, src,
                                   quality=snap["quality"])

        # Le compacté intermediaire va a cote de la SORTIE, jamais a cote de
        # l'entree, et on n'ecrase aucun fichier existant.
        packed_path = dst + ".packed" + _EXT[name]
        suffix = 1
        while os.path.exists(packed_path):
            packed_path = dst + ".packed" + str(suffix) + _EXT[name]
            suffix += 1
        with open(packed_path, "wb") as handle:
            handle.write(packed)

        self._write("=" * 60)
        self._write("ALLER-RETOUR : " + name.upper())
        self._write("=" * 60)
        if os.path.isfile(src):
            with open(src, "rb") as handle:
                head = handle.read(65536)
            self._write("0. Format detecte : " + describe(head, src))
            info = probe(head, src)
            if not info.get("raw", False):
                self._write("   Conseil : " + info["name"] +
                            " est deja compresse ; un faible gain est normal.")
        self._write("1. Compression puis decompression de : " + src)
        self._write("2. Signature : " + repr(packed[:4]) +
                    " | fichier compressé : " + packed_path)

        if name == "video":
            original = read_frame_folder(src)
            rebuilt = self._decode_args(_CODECS[name][1], name, packed, dst)
            values = []
            for a, b in zip(original, rebuilt):
                _, _, pa = read_ppm(a)
                _, _, pb = read_ppm(b)
                values.append(psnr(pa, pb))
            self._write("3. Images traitees : " + str(len(values)))
            quality = (self._explain_quality(name, min(values)) + " (qualite minimale)"
                       if values else "aucune image a mesurer")
            self._write("4. " + quality)
            self._write("5. Resultat ecrit dans : " + dst)
        else:
            with open(src, "rb") as handle:
                raw = handle.read()
            rebuilt = self._decode_args(_CODECS[name][1], name, packed, dst)
            self._write("3. Taille : " + str(len(raw)) + " -> " + str(len(packed)) +
                        " octets (gain " + f"{saved(len(raw), len(packed)):.1f}" + " %)")
            if name in ("png8", "dct"):
                a = self._image_pixels(raw)
                b = self._image_pixels(rebuilt)
                self._write("4. " + self._explain_quality(name, psnr(a, b)))
            elif name in ("adpcm", "mdct"):
                _, _, a = read_wav(raw)
                _, _, b = read_wav(rebuilt)
                self._write("4. " + self._explain_quality(name, snr(a, b)))
            else:
                same = sha256(raw) == sha256(rebuilt)
                self._write("4. SHA-256 identique : " + str(same))
                self._write("   -> " + ("fichier reconstruit EXACTEMENT" if same else
                                        "ATTENTION : difference detectee"))
            self._write("5. Resultat ecrit dans : " + dst)

        self._write("")
        self._set_status("Aller-retour termine : regarde les explications ci-dessus.")

    def _run_selftest(self):
        self._task(self._selftest)

    def _selftest(self, snap=None):
        self._write("Lancement de tous les tests...")
        selftest()
        self._write("RESULTAT : selftest ok. Les 10 codecs fonctionnent.")
        self._set_status("Self-test reussi")

    def _run_benchmark(self):
        self._task(self._benchmark)

    def _benchmark(self, snap=None):
        self._write("=" * 60)
        self._write("BENCHMARK : comparaison des 10 codecs")
        self._write("ratio = fois plus petit / saved% = espace gagne / H = entropie")
        self._write("enc_ms, dec_ms = temps / MB/s = debit de traitement")
        self._write("=" * 60)
        self._write(format_table(run_all()))
        self._write("")
        self._write("« exact » = sans perte. « dB » = avec perte, plus c'est haut mieux c'est.")
        self._set_status("Benchmark termine")

    def _run_report(self):
        self._task(self._report)

    def _report(self, snap=None):
        path = write_report(run_all())
        self._write("Rapport ecrit : " + path)
        self._write("Ouvre ce fichier dans ton navigateur : tableaux + graphiques SVG.")
        self._write("Aucune bibliotheque externe utilisee pour le rapport.")
        self._set_status("Rapport HTML termine")


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
