"""Génère infra/grafana/dashboards/scania_fleet.json (tableau de bord du parc SCANIA).

Modifier ce script puis lancer : uv run python infra/grafana/generator/build_scania_dashboard.py
"""

import json
from pathlib import Path

DS = {"type": "grafana-postgresql-datasource", "uid": "timescaledb"}
OUT = Path(__file__).resolve().parents[1] / "dashboards" / "scania_fleet.json"
_ids = iter(range(1, 100))


def target(sql: str, fmt: str = "table") -> list[dict]:
    return [{"refId": "A", "format": fmt, "rawQuery": True, "editorMode": "code", "rawSql": sql}]


def panel(kind: str, title: str, sql: str, pos: tuple[int, int, int, int], **extra) -> dict:
    x, y, w, h = pos
    return {
        "id": next(_ids),
        "type": kind,
        "title": title,
        "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": target(sql),
        **extra,
    }


def stat(title: str, sql: str, x: int, color: str = "blue", desc: str = "") -> dict:
    return panel(
        "stat",
        title,
        sql,
        (x, 0, 4, 4),
        description=desc,
        fieldConfig={
            "defaults": {"color": {"mode": "fixed", "fixedColor": color}},
            "overrides": [],
        },
        options={
            "colorMode": "background",
            "graphMode": "none",
            "textMode": "value",
            "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
        },
    )


NOTICE = (
    "Données réelles SCANIA Component X (DOI 10.5878/jvb5-d390, CC BY 4.0), véhicules de "
    "développement rejoués. Score de risque C1 **non calibré** (pas une probabilité, pas une "
    "durée de vie restante) ; pas de temps **anonymisés**, jamais convertis en heures. "
    "Démonstration de fonctionnement : ces véhicules ont servi à l'entraînement."
)

panels = [
    stat("Véhicules suivis", "SELECT count(*) FROM scania_vehicles", 0),
    stat(
        "Véhicules au-dessus du seuil",
        "SELECT count(*) FROM scania_fleet_status WHERE alert",
        4,
        "red",
        "Dernier score ≥ seuil figé de C1 (budget d'alertes de 10 % en développement).",
    ),
    stat(
        "Propositions à valider",
        "SELECT count(*) FROM scania_proposals WHERE status = 'PENDING_HUMAN_APPROVAL'",
        8,
        "orange",
    ),
    stat(
        "OT validés", "SELECT count(*) FROM scania_proposals WHERE status = 'APPROVED'", 12, "green"
    ),
    stat("Relevés ingérés", "SELECT count(*) FROM scania_readouts", 16),
    stat(
        "Relevés rejetés (24 h)",
        "SELECT count(*) FROM ingestion_rejects WHERE topic LIKE 'scania/%' "
        "AND received_at > now() - interval '24 hours'",
        20,
        "purple",
    ),
    {
        "id": next(_ids),
        "type": "text",
        "title": "",
        "gridPos": {"x": 0, "y": 4, "w": 24, "h": 2},
        "options": {"mode": "markdown", "content": NOTICE},
    },
    panel(
        "table",
        "État du parc (dernier relevé de chaque véhicule)",
        'SELECT vehicle_id AS "Véhicule", source AS "Origine", readouts AS "Relevés", '
        'last_time_step AS "Dernier pas", risk_score AS "Score", threshold AS "Seuil", '
        "CASE WHEN alert THEN 'ALERTE' ELSE '—' END AS \"État\", "
        "CASE WHEN data_incomplete THEN 'incomplètes' ELSE 'ok' END AS \"Données\", "
        'main_factor AS "Principal facteur (SHAP)", proposal_status AS "Proposition", '
        'proposal_priority AS "Priorité", slot_start AS "Créneau" '
        "FROM scania_fleet_status ORDER BY risk_score DESC NULLS LAST",
        (0, 6, 24, 9),
        fieldConfig={
            "defaults": {},
            "overrides": [
                {
                    "matcher": {"id": "byName", "options": "Score"},
                    "properties": [
                        {"id": "custom.cellOptions", "value": {"type": "gauge", "mode": "basic"}},
                        {"id": "min", "value": 0},
                        {"id": "max", "value": 1},
                        {
                            "id": "thresholds",
                            "value": {
                                "mode": "absolute",
                                "steps": [
                                    {"color": "green", "value": None},
                                    {"color": "red", "value": 0.657407128264385},
                                ],
                            },
                        },
                    ],
                },
                {
                    "matcher": {"id": "byName", "options": "État"},
                    "properties": [
                        {"id": "custom.cellOptions", "value": {"type": "color-text"}},
                        {
                            "id": "mappings",
                            "value": [
                                {
                                    "type": "value",
                                    "options": {"ALERTE": {"color": "red", "index": 0}},
                                }
                            ],
                        },
                    ],
                },
            ],
        },
    ),
    panel(
        "trend",
        "Score de risque du véhicule $vehicle selon le pas de temps (anonymisé)",
        'SELECT time_step AS "Pas de temps", risk_score AS "Score C1", threshold AS "Seuil" '
        "FROM scania_risk WHERE vehicle_id = $vehicle ORDER BY time_step",
        (0, 15, 14, 9),
        options={
            "xField": "Pas de temps",
            "legend": {"displayMode": "list", "placement": "bottom"},
        },
        fieldConfig={
            "defaults": {
                "custom": {"lineWidth": 2, "pointSize": 6, "showPoints": "always"},
            },
            "overrides": [
                {
                    "matcher": {"id": "byRegexp", "options": "Score C1|Seuil"},
                    "properties": [{"id": "min", "value": 0}, {"id": "max", "value": 1}],
                },
                {
                    "matcher": {"id": "byName", "options": "Seuil"},
                    "properties": [
                        {"id": "color", "value": {"mode": "fixed", "fixedColor": "red"}},
                        {"id": "custom.lineStyle", "value": {"fill": "dash", "dash": [8, 6]}},
                    ],
                },
            ],
        },
    ),
    panel(
        "barchart",
        "Contributions SHAP par famille de capteurs (dernier score de $vehicle, log-odds)",
        "SELECT f->>'family' AS \"Famille\", (f->>'contribution')::float AS \"Contribution\" "
        "FROM (SELECT families FROM scania_risk WHERE vehicle_id = $vehicle "
        "ORDER BY time_step DESC LIMIT 1) s, jsonb_array_elements(s.families) f",
        (14, 15, 10, 9),
        options={
            "orientation": "horizontal",
            "xField": "Famille",
            "showValue": "auto",
            "legend": {"showLegend": False},
        },
        fieldConfig={
            "defaults": {
                "color": {"mode": "thresholds"},
                "thresholds": {
                    "mode": "absolute",
                    "steps": [{"color": "green", "value": None}, {"color": "red", "value": 0}],
                },
            },
            "overrides": [],
        },
    ),
    panel(
        "table",
        "Pourquoi ce score ? Principaux facteurs SHAP du dernier relevé de $vehicle",
        "SELECT f->>'label' AS \"Signal\", (f->>'value')::float AS \"Valeur\", "
        "(f->>'contribution')::float AS \"Contribution (log-odds)\", f->>'direction' AS \"Effet\" "
        "FROM (SELECT factors FROM scania_risk WHERE vehicle_id = $vehicle "
        "ORDER BY time_step DESC LIMIT 1) s, jsonb_array_elements(s.factors) f",
        (0, 24, 14, 7),
    ),
    panel(
        "table",
        "Notifications de l'agent",
        'SELECT created_at AS "Date", subject AS "Objet", message AS "Message" '
        "FROM notifications ORDER BY id DESC LIMIT 50",
        (14, 24, 10, 7),
    ),
    panel(
        "table",
        "Propositions d'OT (GMAO simulée, validation humaine obligatoire)",
        'SELECT created_at AS "Créée", vehicle_id AS "Véhicule", time_step AS "Pas", '
        'action AS "Action", priority AS "Priorité", round(risk_score::numeric, 3) AS "Score", '
        'slot_start AS "Début créneau", plan_status AS "Planification", status AS "Statut", '
        'order_id AS "OT", approver AS "Validé par", diagnosis->>\'summary\' AS "Signaux" '
        "FROM scania_proposals ORDER BY created_at DESC",
        (0, 31, 24, 8),
    ),
    panel(
        "table",
        "Relevés SCANIA rejetés à l'ingestion",
        'SELECT received_at AS "Reçu", machine_id AS "Véhicule", reason AS "Raison", '
        "detail::text AS \"Détail\" FROM ingestion_rejects WHERE topic LIKE 'scania/%' "
        "ORDER BY id DESC LIMIT 100",
        (0, 39, 24, 6),
    ),
]

VEHICLES = "SELECT vehicle_id FROM scania_fleet_status ORDER BY risk_score DESC NULLS LAST"

dashboard = {
    "uid": "scania-fleet",
    "title": "Parc SCANIA — risque, explications et OT",
    "tags": ["scania", "maintenance"],
    "schemaVersion": 39,
    "editable": True,
    "refresh": "10s",
    "time": {"from": "now-24h", "to": "now"},
    "templating": {
        "list": [
            {
                "name": "vehicle",
                "label": "Véhicule",
                "type": "query",
                "datasource": DS,
                "query": VEHICLES,
                "definition": VEHICLES,
                "refresh": 2,
                "includeAll": False,
                "multi": False,
            }
        ]
    },
    "panels": panels,
}
OUT.write_text(json.dumps(dashboard, indent=2, ensure_ascii=False) + "\n")
print(f"{OUT} : {len(panels)} panneaux")
