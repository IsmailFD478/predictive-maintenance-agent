#!/bin/sh
# Compile le rapport. Prérequis : TeX Live avec LuaLaTeX, biber et latexmk.
cd "$(dirname "$0")" || exit 1
latexmk -lualatex -interaction=nonstopmode -halt-on-error Rapport_SCANIA_FINAL_SOUTENANCE.tex >build.log 2>&1
r=$?; grep -E "^!|Overfull|undefined|Output written" Rapport_SCANIA_FINAL_SOUTENANCE.log | sort | uniq -c; exit $r
