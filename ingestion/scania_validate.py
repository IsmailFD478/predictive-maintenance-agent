"""Validation des relevés SCANIA reçus par MQTT : fonctions pures, testables sans broker.

Topic : ``scania/{vehicle_id}/readout``. Contenu :
``{"vehicle_id": 2745, "time_step": 85.4, "values": {"171_0": 1234.0, ..., "837_0": null}}``.

Contrôles (un message à la fois, sans jamais corriger ni réétiqueter une observation) :

1. topic, JSON, schéma, cohérence topic / contenu ;
2. schéma exact des 105 capteurs anonymisés (``config/scania/sensors.txt``) ;
3. valeurs finies et positives ou nulles (compteurs et histogrammes) ; ``null`` = absente ;
4. pas de temps : jamais antérieur au dernier relevé connu du véhicule (un relevé identique
   est un doublon, ignoré par la base).

Les pas de temps sont anonymisés : ils ne sont jamais convertis en heures.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ingestion.validate import Rejection

TOPIC_PREFIX = "scania"
SUBSCRIPTION = "scania/+/readout"
SENSORS_FILE = Path(__file__).resolve().parents[1] / "config" / "scania" / "sensors.txt"


@lru_cache
def sensor_names() -> tuple[str, ...]:
    """Les 105 colonnes de capteurs des CSV officiels, dans leur ordre d'origine."""
    names = tuple(line.strip() for line in SENSORS_FILE.read_text().splitlines() if line.strip())
    if len(names) != len(set(names)):
        raise ValueError("Duplicate sensor name in sensors.txt")
    return names


def topic_for(vehicle_id: int) -> str:
    """Topic MQTT d'un véhicule."""
    return f"{TOPIC_PREFIX}/{vehicle_id}/readout"


class ReadoutMessage(BaseModel):
    """Contenu d'un relevé (champ inconnu = rejet : le schéma est figé)."""

    model_config = ConfigDict(extra="forbid")

    vehicle_id: int = Field(ge=0)
    time_step: float = Field(ge=0, allow_inf_nan=False)
    values: dict[str, float | None]


@dataclass(frozen=True)
class AcceptedReadout:
    """Relevé accepté, prêt à insérer dans ``scania_readouts``."""

    vehicle_id: int
    time_step: float
    values: dict[str, float | None]

    @property
    def missing(self) -> int:
        return sum(v is None for v in self.values.values())


@dataclass
class StepGuard:
    """Dernier pas de temps accepté par véhicule (rechargé depuis la base au démarrage)."""

    last: dict[int, float] = field(default_factory=dict)

    def resync(self, vehicle_id: int, stored_max: float | None) -> None:
        """Recale la mémoire sur la base (relevés effacés depuis, par exemple par un reset)."""
        if stored_max is None:
            self.last.pop(vehicle_id, None)
        else:
            self.last[vehicle_id] = stored_max

    def check(self, vehicle_id: int, time_step: float) -> str | None:
        previous = self.last.get(vehicle_id)
        if previous is not None and time_step < previous:
            return "time_regression"
        self.last[vehicle_id] = time_step if previous is None else max(previous, time_step)
        return None


def parse_readout(topic: str, payload: bytes | str) -> ReadoutMessage | Rejection:
    """Décode et contrôle un relevé ; retourne le message ou la raison du rejet."""
    parts = topic.split("/")
    if len(parts) != 3 or parts[0] != TOPIC_PREFIX or parts[2] != "readout":
        return Rejection("bad_topic", detail={"topic": topic})
    topic_vehicle = parts[1]
    try:
        raw = json.loads(payload)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return Rejection("malformed_json", machine_id=topic_vehicle)
    if not isinstance(raw, dict):
        return Rejection("malformed_json", machine_id=topic_vehicle)
    try:
        msg = ReadoutMessage.model_validate(raw)
    except ValidationError as exc:
        errors = [{"field": ".".join(map(str, e["loc"])), "msg": e["msg"]} for e in exc.errors()]
        return Rejection("schema", machine_id=topic_vehicle, detail={"errors": errors[:10]})
    if str(msg.vehicle_id) != topic_vehicle:
        return Rejection(
            "topic_mismatch", machine_id=str(msg.vehicle_id), detail={"topic": topic_vehicle}
        )
    expected = set(sensor_names())
    if set(msg.values) != expected:
        return Rejection(
            "sensor_schema",
            machine_id=str(msg.vehicle_id),
            detail={
                "missing": sorted(expected - set(msg.values))[:10],
                "unexpected": sorted(set(msg.values) - expected)[:10],
            },
        )
    invalid = {
        k: v for k, v in msg.values.items() if v is not None and (not math.isfinite(v) or v < 0)
    }
    if invalid:
        # Un compteur négatif ou infini n'a pas de sens : le relevé entier est refusé
        # (on ne corrige pas une observation réelle).
        return Rejection(
            "invalid_value",
            machine_id=str(msg.vehicle_id),
            detail={"sensors": {k: str(v) for k, v in list(invalid.items())[:10]}},
        )
    return msg


def process_readout(
    topic: str, payload: bytes | str, guard: StepGuard
) -> tuple[AcceptedReadout | None, Rejection | None]:
    """Chaîne complète : relevé accepté, ou raison du rejet à tracer."""
    parsed = parse_readout(topic, payload)
    if isinstance(parsed, Rejection):
        return None, parsed
    reason = guard.check(parsed.vehicle_id, parsed.time_step)
    if reason is not None:
        return None, Rejection(
            reason,
            machine_id=str(parsed.vehicle_id),
            detail={"time_step": parsed.time_step, "last": guard.last[parsed.vehicle_id]},
        )
    values = {name: parsed.values[name] for name in sensor_names()}
    return AcceptedReadout(parsed.vehicle_id, parsed.time_step, values), None


def readout_payload(vehicle_id: int, time_step: float, values: dict[str, Any]) -> str:
    """Message MQTT d'un relevé (utilisé par la diffusion et les tests)."""
    clean = {
        k: (None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v))
        for k, v in values.items()
    }
    return json.dumps(
        {"vehicle_id": int(vehicle_id), "time_step": float(time_step), "values": clean}
    )
