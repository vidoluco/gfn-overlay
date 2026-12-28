#!/bin/bash
# Avvia il coach. Serve il permesso "Registrazione schermo" per il terminale che lo lancia.
cd "$(dirname "$0")" || exit 1
exec uv run -q --python 3.12 --with-requirements requirements.txt python -u coach.py
