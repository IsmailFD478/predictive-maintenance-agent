#!/bin/sh
# Compile chaque schéma en PDF vectoriel, puis en SVG.
cd "$(dirname "$0")" || exit 1
for f in arch*.tex; do ( lualatex -interaction=nonstopmode -halt-on-error "$f" >"${f%.tex}.build" 2>&1 && pdftocairo -svg "${f%.tex}.pdf" "${f%.tex}.svg" && rm -f "${f%.tex}.build" "${f%.tex}.aux" "${f%.tex}.log" || echo "ECHEC $f" ) & done; wait
