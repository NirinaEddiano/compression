@echo off
cd /d "%~dp0"
echo ============================================
echo 1) Creation des fichiers d'exemple
echo ============================================
python samples\make_samples.py
if errorlevel 1 exit /b 1
echo.
echo ============================================
echo 2) Self-test : verification des 10 codecs
echo ============================================
python main.py selftest
if errorlevel 1 exit /b 1
echo.
echo ============================================
echo 3) Benchmark : comparaison des codecs
echo ============================================
python main.py benchmark
if errorlevel 1 exit /b 1
echo.
echo ============================================
echo 4) Rapport HTML/SVG : tableau + graphiques sans bibliotheque
echo ============================================
python main.py report
if errorlevel 1 exit /b 1
echo.
echo ============================================
echo 5) Probe : reconnaissance des formats
echo ============================================
python main.py probe samples\image.png
if errorlevel 1 exit /b 1
python main.py probe samples\image.jpg
if errorlevel 1 exit /b 1
python main.py probe samples\image.bmp
if errorlevel 1 exit /b 1
python main.py probe samples\audio.wav
if errorlevel 1 exit /b 1
echo.
echo ============================================
echo 6) Exemple concret : texte compresse / decompresse
echo ============================================
python main.py compress deflate samples\texte.txt samples\sortie.df
if errorlevel 1 exit /b 1
python main.py decompress deflate samples\sortie.df samples\retour.txt
if errorlevel 1 exit /b 1
python -c "import hashlib; a=open('samples/texte.txt','rb').read(); b=open('samples/retour.txt','rb').read(); print('SHA-256 identique :', hashlib.sha256(a).digest()==hashlib.sha256(b).digest())"
if errorlevel 1 exit /b 1
echo.
pause
