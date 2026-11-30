#!/usr/bin/env bash
cd "$(dirname "$0")" || exit 1
set -e

PYTHON=python
if command -v python3 >/dev/null 2>&1; then
    PYTHON=python3
fi

echo "============================================"
echo "1) Creation des fichiers d'exemple"
echo "============================================"
$PYTHON samples/make_samples.py
echo ""

echo "============================================"
echo "2) Self-test : verification des 10 codecs"
echo "============================================"
$PYTHON main.py selftest
echo ""

echo "============================================"
echo "3) Benchmark : comparaison des codecs"
echo "============================================"
$PYTHON main.py benchmark
echo ""

echo "============================================"
echo "4) Rapport HTML/SVG : tableau + graphiques sans bibliotheque"
echo "============================================"
$PYTHON main.py report
echo ""

echo "============================================"
echo "5) Probe : reconnaissance des formats"
echo "============================================"
$PYTHON main.py probe samples/image.png
$PYTHON main.py probe samples/image.jpg
$PYTHON main.py probe samples/image.bmp
$PYTHON main.py probe samples/audio.wav
echo ""

echo "============================================"
echo "6) Exemple concret : texte compresse / decompresse"
echo "============================================"
$PYTHON main.py compress deflate samples/texte.txt samples/sortie.df
$PYTHON main.py decompress deflate samples/sortie.df samples/retour.txt
$PYTHON -c "import hashlib; a=open('samples/texte.txt','rb').read(); b=open('samples/retour.txt','rb').read(); print('SHA-256 identique :', hashlib.sha256(a).digest()==hashlib.sha256(b).digest())"
