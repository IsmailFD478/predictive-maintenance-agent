"""Écrit SCREENSHOTS_MANIFEST.json. Lancer depuis docs/report_assets."""

import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path("screenshots")
TEX = "".join(p.read_text(encoding="utf-8") for p in Path("../rapport_premium").glob("0*.tex"))
AUDIT, SETUP = "1d271fd", "7fab40f"
STATIC = "Fichiers statiques réels servis sans API ni modèle"
WINDOW = "Programme réel, Linux (Xvfb, 192 ppp)"
# préfixe : scénario, source, résultat observé, statut, commit
SHOTS = {
    "01_01": ("Interface, étape 1", STATIC, "Parc annoncé indisponible", "PARTIEL", AUDIT),
    "04_01": ("Registre avant accès", STATIC, "Jeton requis, aucun dossier", "PARTIEL", AUDIT),
    "05_01": ("Tables TimescaleDB", "psql, base initialisée", "7 objets SCANIA", "OK", AUDIT),
    "05_02": (
        "Grafana, six véhicules",
        "Recette Windows du 17/12 avec C1",
        "6 véhicules, 46 relevés, 1 au-dessus du seuil",
        "ARCHIVE",
        "5a0084d (base)",
    ),
    "06_01": ("Installateur, accueil", WINDOW, "Dossier du projet choisi", "OK", SETUP),
    "06_02": ("Installateur, prérequis", WINDOW, "Six contrôles réussis", "OK", SETUP),
    "06_03": ("Installateur, archive étrangère", WINDOW, "Refus avant écriture", "OK", SETUP),
    "06_04": (
        "Services Docker",
        "docker compose ps, image sans PyTorch",
        "5 services sains, API arrêtée faute de modèle",
        "PARTIEL",
        AUDIT,
    ),
    "06_05": ("API sans modèle", "docker compose logs", "Démarrage refusé", "OK", AUDIT),
    "06_06": (
        "Installateur, état des services",
        WINDOW,
        "3 services démarrés pour l'essai, 5 absents",
        "PARTIEL",
        SETUP,
    ),
    "06_07": (
        "Installateur, interruption",
        WINDOW,
        "Arrêt réel à l'étape 2 : modèle C1 absent",
        "OK",
        SETUP,
    ),
    "07_01": (
        "Tests unitaires",
        "pytest -q -ra",
        "312 réussis, 2 ignorés, 1 échec (PyTorch absent)",
        "PARTIEL",
        SETUP,
    ),
    "07_02": ("Tests d'intégration", "pytest -m integration", "8 réussis, 2 ignorés", "OK", AUDIT),
    "07_03": ("Tests métier", "pytest -v, 9 fichiers", "33 réussis", "OK", AUDIT),
    "07_04": ("GitHub Actions", "gh api", "12 exécutions réussies", "OK", "f897417 et antérieurs"),
    "07_05": (
        "Créneaux libérés",
        "Même test sur TimescaleDB",
        "Échec avant correction, réussite après",
        "OK",
        "d0c5e3e puis 1d271fd",
    ),
}
WANTED = [
    "Accueil avec véhicules disponibles",
    "Sélection d'un véhicule réel",
    "Analyse avec score et seuil",
    "Explication SHAP",
    "Véhicule à inspecter",
    "Véhicule sous le seuil",
    "RUL expérimentale",
    "Proposition d'inspection",
    "Priorité et créneau",
    "Validation humaine",
    "Ordre de travail créé",
    "Refus ou annulation",
    "Idempotence",
    "Registre authentifié avec décisions",
    "Filtrage",
    "Détail d'un dossier",
    "Historique des ordres",
    "Pagination et export CSV",
    "Décisions après redémarrage",
    "Installateur exécuté sous Windows",
    "Paquet authentique validé",
    "Installation réussie",
    "Huit services opérationnels",
    "Grafana actualisé",
    "MLflow avec C1",
    "Swagger",
    "Comptages TimescaleDB",
    "Tests finaux",
]
FOUND = {20: "06_02", 23: "06_06", 24: "05_02", 27: "05_01", 28: "07_01"}
NOTES = {
    20: "Programme réel exécuté sous Linux. Exécution Windows à faire.",
    23: "Trois services seulement, sans modèle C1.",
    24: "Capture du 17 décembre, non actualisée.",
    27: "Schéma réel, tables sans relevé.",
    28: "Un échec dû à l'absence de PyTorch.",
}
MISSING = "Exige le paquet privé (modèle C1 et relevés), absent de l'environnement d'audit."


def main():
    files = []
    for path in sorted(ROOT.rglob("*.png")):
        key = path.name[:5]
        if key in SHOTS:
            scenario, source, result, status, commit = SHOTS[key]
            used = path.name in TEX
        else:
            scenario, source = path.stem[3:], "Figure produite depuis les résultats gelés"
            result, status, commit = "Aucun calcul de modèle", "FIGURE", "données gelées"
            used = f"fig_{path.stem[3:]}.pdf" in TEX
        files.append(
            {
                "fichier": str(path),
                "scenario": scenario,
                "source": source,
                "resultat": result,
                "statut": status,
                "date": "2026-12-17" if status == "ARCHIVE" else "2026-12-22",
                "commit": commit,
                "dans_le_rapport": used,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
    wanted = [
        {
            "numero": n,
            "capture": name,
            "statut": "PARTIEL" if n in FOUND else "NON_PRODUITE",
            "fichier": next(
                (f["fichier"] for f in files if FOUND.get(n, "?") in f["fichier"]), None
            ),
            "remarque": NOTES.get(n, MISSING),
        }
        for n, name in enumerate(WANTED, 1)
    ]
    summary = Counter(w["statut"] for w in wanted)
    data = {
        "projet": "SCANIA Component X",
        "genere_le": "2026-12-22",
        "synthese_captures_demandees": dict(summary),
        "fichiers": files,
        "captures_demandees": wanted,
    }
    text = json.dumps(data, ensure_ascii=False, indent=2)
    Path("SCREENSHOTS_MANIFEST.json").write_text(text + "\n", encoding="utf-8")
    shots = [f for f in files if f["statut"] != "FIGURE"]
    print(len(shots), "captures,", sum(f["dans_le_rapport"] for f in shots), "au rapport", summary)


if __name__ == "__main__":
    main()
