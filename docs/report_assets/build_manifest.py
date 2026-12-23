"""Écrit SCREENSHOTS_MANIFEST.json. Lancer depuis docs/report_assets."""

import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path("screenshots")
TEX = "".join(p.read_text(encoding="utf-8") for p in Path("../rapport_premium").glob("*.tex"))
AUDIT, FINAL = "1d271fd", "f19e95c"
APP = "Application installée sous Windows 11, modèles authentiques"
ISO = "Pile Docker isolée, Windows 11, modèle authentique"
WIN = "Installateur réel, Windows 11"
CON = "Console Windows réelle"
WEB = "Page publique du dépôt GitHub"
# préfixe : scénario, source, résultat observé, statut, commit
SHOTS = {
    "05_01": ("Tables TimescaleDB", "psql, base initialisée", "7 objets SCANIA", "OK", AUDIT),
    "06_05": ("API sans modèle", "docker compose logs", "Démarrage refusé", "OK", AUDIT),
    "07_05": (
        "Créneaux libérés",
        "Même test sur TimescaleDB",
        "Échec avant correction, réussite après",
        "OK",
        "d0c5e3e puis 1d271fd",
    ),
    "01_02": ("Vue du parc", APP, "6 véhicules, 46 relevés", "OK", FINAL),
    "01_03": (
        "Évolution du score, 29151",
        ISO,
        "12 relevés, seuil franchi sur les deux derniers",
        "OK",
        FINAL,
    ),
    "01_04": (
        "Score, SHAP et RUL, 29151",
        APP,
        "0,791, au-dessus du seuil ; RUL affichée",
        "OK",
        FINAL,
    ),
    "01_05": ("Analyse, 2745", ISO, "0,619, sous le seuil, surveillance", "OK", FINAL),
    "01_06": ("Analyse sur écran étroit", ISO, "Lisible sans débordement", "OK", FINAL),
    "04_02": ("Proposition en attente", ISO, "Créneau proposé", "OK", FINAL),
    "04_03": ("Proposition avec un jeton d'approbateur", ISO, "Refus 403", "OK", FINAL),
    "04_04": ("Refus d'une proposition", ISO, "Confirmation demandée", "OK", FINAL),
    "04_05": ("Ordre simulé créé", ISO, "Un ordre MOCK", "OK", FINAL),
    "04_06": ("Registre et agenda", ISO, "Un refus, une approbation", "OK", FINAL),
    "04_07": ("Ordre du 21 décembre", APP, "Conservé après réinstallation", "OK", FINAL),
    "05_03": ("Grafana", APP, "6 véhicules, 46 relevés, 1 au-dessus du seuil", "OK", FINAL),
    "05_04": ("MLflow", APP, "C1 vérifié dans le registre", "OK", FINAL),
    "05_05": ("Swagger", APP, "Routes de l'API", "OK", FINAL),
    "06_10": ("Installateur, accueil", WIN, "Dossier du projet choisi", "OK", FINAL),
    "06_11": ("Installateur, prérequis", WIN, "Contrôles réussis", "OK", FINAL),
    "06_12": ("Installateur, archive étrangère", WIN, "Refus avant écriture", "OK", FINAL),
    "06_13": (
        "Installateur, paquet C1 et RUL",
        WIN,
        "Contenu conforme aux empreintes attendues",
        "OK",
        FINAL,
    ),
    "06_14": ("Installateur, progression", WIN, "Étapes annoncées par le lanceur", "OK", FINAL),
    "06_15": ("Installateur, installation réussie", WIN, "9 étapes sur 9", "OK", FINAL),
    "06_16": ("Installateur, services", WIN, "8 services opérationnels", "OK", FINAL),
    "06_17": ("Installateur, fin", WIN, "6 véhicules, 46 relevés, 46 scores", "OK", FINAL),
    "06_18": ("Installateur, mémoire insuffisante", WIN, "Arrêt réel et expliqué", "OK", FINAL),
    "07_06": ("Tests finaux", CON, "322 unitaires, 9 intégration, 1 ignoré", "OK", FINAL),
    "07_07": ("Persistance", CON, "Ordre conservé après redémarrage", "OK", FINAL),
    "07_08": ("GitHub Actions", WEB, "Exécutions réussies", "OK", FINAL),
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
    "Contenu du paquet vérifié",
    "Installation réussie",
    "Huit services opérationnels",
    "Grafana actualisé",
    "MLflow avec C1",
    "Swagger",
    "Comptages TimescaleDB",
    "Tests finaux",
]
FOUND = {
    1: "01_02",
    2: "01_03",
    3: "01_04",
    4: "01_04",
    5: "01_04",
    6: "01_05",
    7: "01_04",
    8: "04_02",
    9: "04_02",
    10: "04_05",
    11: "04_05",
    12: "04_04",
    14: "04_06",
    16: "04_07",
    17: "04_06",
    19: "07_07",
    20: "06_10",
    21: "06_13",
    22: "06_17",
    23: "06_16",
    24: "05_03",
    25: "05_04",
    26: "05_05",
    27: "07_07",
    28: "07_06",
}
NOTES = {
    13: "Vérifiée par test et recette (huit approbations, un ordre), sans capture dédiée.",
    15: "Vérifié dans le navigateur, sans capture dédiée.",
    18: "Vérifiés dans le navigateur, sans capture dédiée.",
    28: "Un test d'intégration ignoré : modèle synthétique historique absent.",
}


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
                "fichier": path.as_posix(),
                "scenario": scenario,
                "source": source,
                "resultat": result,
                "statut": status,
                "date": "2026-12-22",
                "commit": commit,
                "dans_le_rapport": used,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
    wanted = [
        {
            "numero": n,
            "capture": name,
            "statut": "PRODUITE" if n in FOUND else "SANS_CAPTURE_DEDIEE",
            "fichier": next(
                (f["fichier"] for f in files if FOUND.get(n, "?") in f["fichier"]), None
            ),
            "remarque": NOTES.get(n, ""),
        }
        for n, name in enumerate(WANTED, 1)
    ]
    summary = Counter(w["statut"] for w in wanted)
    data = {
        "projet": "SCANIA Component X",
        "genere_le": "2026-12-23",
        "traitement": "Captures réduites, recompressées ou recadrées, sans retouche du contenu",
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
