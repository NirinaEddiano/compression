@echo off
cd /d "%~dp0"
echo Lancement de l'interface...
python ui\app.py
if errorlevel 1 (
    echo.
    echo ERREUR : Python n'a pas demarre. Verifie que Python est installe.
)
pause
