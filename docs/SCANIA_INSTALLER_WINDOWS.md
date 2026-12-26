# Installateur Windows SCANIA

L'exécutable graphique `SCANIA-Installer.exe` est publié comme artefact du
workflow **Windows installer** de la PR #14. Il contient uniquement le code de
l'interface et le vérificateur des ZIP ; aucun modèle, CSV, mot de passe ou jeton.

## Installer

1. Installer Python 3.12+, Git, [uv](https://docs.astral.sh/uv/getting-started/installation/)
   et Docker Desktop avec Compose v2. Démarrer Docker Desktop.
2. Cloner la branche `claude/elegant-volta-la23x7` et recevoir séparément
   le ZIP privé `SCANIA_DEPLOYMENT_INPUTS.zip` (C1), ou un ZIP complet C1 + RUL.
3. Lancer `SCANIA-Installer.exe` et suivre les six étapes : Accueil (dossier du projet),
   Prérequis, Paquet, Installation, Services, Terminé. Le bouton **Continuer** reste
   inactif tant que les prérequis ou le paquet ne sont pas validés.
4. L'écran final n'apparaît qu'après la ligne `SCANIA_DEPLOYMENT_READY` du lanceur. Il
   affiche les comptages renvoyés par la base et ouvre SCANIA, Grafana et MLflow.

## Interface

| Élément | Origine de l'information |
|---|---|
| Prérequis | Commandes exécutées une par une sur le poste, version affichée |
| Paquet | `scania_deploy_bundle` : contenu exact, tailles et empreintes, avant toute écriture |
| Barre de progression | Lignes `SCANIA_STAGE n/9` du lanceur ; dans une étape : couches Docker, services sains et scores présents en base. Aucune estimation de temps |
| Journal | Sortie complète du lanceur, enregistrable dans un fichier texte |
| Erreurs | Traduction par `scania_installer.explain` ; le texte d'origine reste dans le journal |
| Services | `docker compose ps --all --format json` |

Le code est séparé en deux : `scripts/scania_installer.py` (contrôles, commandes, ligne de
commande) et `scripts/scania_installer_ui.py` (affichage). Les images viennent de
`scripts/installer_assets/build.py` et du logo du projet déjà présent dans `scania/static`.

## Captures de recette

Cette commande parcourt le vrai programme avec le vrai paquet, réalise l'installation et
enregistre une capture par étape dans `artifacts/captures-installateur` (hors Git) :

```powershell
uv run --frozen python -m scripts.scania_installer_capture --bundle C:\chemin\SCANIA_DEPLOYMENT_INPUTS_RUL.zip
```

Le ZIP C1 local de recette porte le SHA-256
`82723098CCFDB83AFA452DDF4B75F597E7AFD3FC51305D2C945F7CDF0A197016`.
Le vérificateur contrôle aussi les empreintes de chaque fichier et refuse
d'écraser un fichier existant différent. Il accepte uniquement un package C1
complet ou C1 + RUL complet conformes au manifeste et aux empreintes épinglées
dans `scripts/scania_deploy_bundle.py`. Le ZIP C1 + RUL porte le SHA-256
`FF01B4A1D675A4D122BF82CF5CA16F2F7B98CCFA69ACB501FBCE1BB8DD19AB3F` ; le demander
à l'équipe. Ne jamais fabriquer ou substituer un artefact.

Les ports locaux sont SCANIA 18002, Grafana 13000 et MLflow 15001. Si un port
est occupé ou la mémoire insuffisante, le lanceur interrompt l'installation
sans supprimer les données. Les secrets générés restent sous
`artifacts/deployment`, ignoré par Git. Le score C1 n'est pas une probabilité ;
la GMAO est simulée et l'approbation humaine reste obligatoire.

## Arrêter, redémarrer, réinstaller, désinstaller

**Arrêter** utilise `docker compose stop` pour le seul projet
`scania-deployment-final-integrated` ; les volumes sont conservés.
**Redémarrer** relance le lanceur verrouillé et vérifie les services et les
comptages. **Lancer l'installation** réutilise le ZIP vérifié, refuse les
fichiers divergents et conserve la base et les volumes. Pour désinstaller,
arrêter les services, puis supprimer uniquement le dépôt et l'exécutable après
avoir sauvegardé les données souhaitées. La suppression des volumes Docker
nécessite une décision explicite de l'utilisateur ; le bouton Arrêter ne le fait
jamais.

## Construction reproductible

Sur Windows, dans le dépôt :

```powershell
py -3.12 -m venv .venv-installer
.venv-installer/Scripts/python -m pip install pyinstaller==6.17.0
.venv-installer/Scripts/python -m PyInstaller --noconfirm --clean --onefile --windowed --name SCANIA-Installer --icon scripts/installer_assets/scania.ico --add-data "scripts/installer_assets;installer_assets" --paths . scripts/scania_installer.py
Get-FileHash dist/SCANIA-Installer.exe -Algorithm SHA256
```

Le workflow Windows exécute la même construction, ouvre brièvement l'interface
et publie l'exécutable en artefact. `dist/` et `artifacts/` restent hors Git.
Ne pas placer de ZIP privé à côté du code suivi ni dans l'artefact CI.

## Résultat local

### Interface actuelle, 22 décembre 2026 (`f19e95c`)

Installation complète sous Windows 11 avec le paquet C1 + RUL : neuf étapes sur neuf,
huit services sains, six véhicules, 46 relevés et 46 scores. Elle a duré 54 secondes, l'image
Docker étant déjà en cache ; une première installation est nettement plus longue. L'ordre approuvé
la veille a été conservé. Quatre essais précédents avaient été arrêtés par le contrôle de mémoire
(plus de 1 536 Mio libres) ; ce seuil n'a pas été modifié. L'installation sur un poste vierge n'a
pas été essayée.

### Première interface, 21 décembre 2026 (`f897417`)

Le 21 décembre 2026, Python 3.12.4 et PyInstaller 6.17.0 ont construit
`dist/SCANIA-Installer.exe` sur Windows 11 (SHA-256
`B4C610B3B200AA5CF75560A9528E9A72A9C4428ADF2F8D5C6A3838098ED1FA85`).
L'ouverture graphique cachée a retourné le code 0. Les prérequis et le ZIP C1
authentique ont été acceptés ; un ZIP invalide a été refusé par les tests.
Le lancement C1 via le contrôleur de l'installateur a produit huit services
sains, six véhicules, 46 relevés et 46 scores. SCANIA `/ui`, Grafana et
MLflow ont répondu HTTP 200. Le score C1 du véhicule 29151 était 0,791,
avec SHAP ; la proposition sans jeton a été refusée 403, une proposition
avec jeton agent a été mise en attente, l'agent n'a pas pu l'approuver (403)
et l'approbateur a créé un ordre GMAO simulé `OPEN`.
L'arrêt et le redémarrage par le `.exe` ont réussi ; les 46 relevés,
46 scores et l'ordre approuvé ont persisté. La réinstallation C1 par le
`.exe` a réussi sans changer les comptages. Les cinq conteneurs Maintidoc
temporairement arrêtés pour libérer la mémoire ont été redémarrés ; la
stack SCANIA a été laissée arrêtée, volumes conservés.

Le paquet RUL n'était pas disponible pour cette première recette ; il a été validé le 22 décembre.
