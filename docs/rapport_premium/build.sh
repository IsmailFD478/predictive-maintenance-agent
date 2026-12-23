#!/bin/sh
# Compile le rapport puis le dossier d'architecture. Prérequis : TeX Live ou MiKTeX avec LuaLaTeX, biber et latexmk.
cd "$(dirname "$0")" || exit 1
for doc in Rapport_SCANIA_FINAL_PREMIUM Architecture_SCANIA_PREMIUM; do
    latexmk -lualatex -interaction=nonstopmode -halt-on-error "$doc.tex" >build.log 2>&1 || exit 1
    grep -E "^!|Overfull|undefined|Output written" "$doc.log" | sort | uniq -c
done
