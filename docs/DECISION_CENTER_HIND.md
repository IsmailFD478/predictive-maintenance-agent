# SCANIA Maintenance Decision Center

## Contribution technique

Module de consultation et de tracabilite des decisions de maintenance
developpe sur la branche `userhilal/maintenance-decision-center`.

## Objectif

Completer la chaine SCANIA existante par une interface permettant
de consulter les propositions de maintenance et leur validation humaine.

Le module ne modifie ni le modele C1, ni son seuil, ni les donnees
scientifiques figees.

## Architecture

Modele SCANIA C1 + SHAP
    |
Agent LangGraph deterministe
    |
Proposition de maintenance
    |
Validation humaine
    |
GMAO simulee (SQLite)
    |
API Maintenance Decision Center
    |
Interface web /decision-center

## Fonctionnalites

- Historique des decisions persistantes dans SQLite.
- Filtrage par vehicule et statut.
- Pagination des resultats.
- Consultation detaillee des propositions et ordres de travail.
- Affichage des scores et explications enregistrees.
- Export CSV de la page affichee.
- Lecture protegee par jeton d'approbateur.
- Interface responsive.
- Consultation sans modification de la GMAO.

## API

GET /decision-center/decisions

Parametres :
- vehicle_id : filtre facultatif.
- status : APPROVED ou PENDING_HUMAN_APPROVAL.
- limit : 1 a 100.
- offset : pagination.

GET /decision-center/decisions/{key}

Retourne la proposition et son ordre de travail eventuel.

Les routes necessitent le jeton d'approbateur transmis
dans l'en-tete X-Write-Token.

## Precautions scientifiques

- C1 est un prototype RESEARCH_ONLY.
- Le score est non calibre et n'est pas une probabilite.
- Les pas de temps sont anonymises, pas des heures.
- Les facteurs SHAP ne prouvent pas une cause mecanique.
- La GMAO est simulee, sans intervention industrielle reelle.
- Les vehicules de demonstration ne prouvent pas
  la performance de generalisation du modele.

## Validation

Tests cibles executes le 18 decembre 2026 :

- 40 tests reussis.
- 1 test ignore.
- 1 avertissement de deprecation MLflow.
- Ruff valide.
- API verifiee sur une decision effectivement enregistree.

Exemple local verifie :
- Vehicule : 29151.
- Action : INSPECTION_REVIEW.
- Priorite : NORMAL.
- Statut : APPROVED.
- Ordre GMAO : MOCK-974354fc15775f0c.

Cet exemple concerne le parcours de demonstration.
Il ne constitue pas une validation industrielle.

## Lancement local

Le modele C1 doit deja etre restaure dans le registre MLflow local.

Selection :
artifacts/scania-team/local/c1/selection.json

Base GMAO :
artifacts/scania-team/decision-center-orders.db

L'application est accessible sur /decision-center
apres demarrage de FastAPI.

Les secrets locaux ne doivent jamais etre ajoutes a Git.
