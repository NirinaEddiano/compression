#!/usr/bin/env bash
cd "$(dirname "$0")" || exit 1

echo "Lancement de l'interface..."
if command -v python3 >/dev/null 2>&1; then
    python3 ui/app.py
else
    python ui/app.py
fi

if [ $? -ne 0 ]; then
    echo ""
    echo "ERREUR : Python n'a pas demarre. Installe Python 3."
fi
