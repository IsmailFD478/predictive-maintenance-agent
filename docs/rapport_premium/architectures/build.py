"""Construit tous les schémas : python build.py [numéro …]. Sorties dans sorties/."""

import sys
from pathlib import Path

import engine

modules = []
for name in ("planches_a", "planches_b", "planches_c"):
    try:
        modules.append(__import__(name))
    except ModuleNotFoundError as e:
        if e.name != name:
            raise
diagrams = [f() for m in modules for f in m.ALL]
if sys.argv[1:]:
    diagrams = [d for d in diagrams if d.name[:2] in sys.argv[1:]]
bad = 0
for d in diagrams:
    for p in d.check():
        bad += 1
        print(d.name, ":", p)
engine.render(diagrams, Path(__file__).resolve().parent / "sorties")
print(len(diagrams), "schémas,", bad, "problème(s)")
