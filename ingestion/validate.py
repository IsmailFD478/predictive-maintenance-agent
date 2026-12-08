"""Règles de validation de l'ingestion : fonctions pures, testables sans MQTT ni base.

Ne contient que des contrôles **rapides et causaux** (un message à la fois) :

1. ``parse_message`` : topic, JSON, schéma, machine connue, cohérence topic / contenu ;
2. ``apply_bounds`` : valeur hors bornes physiques → remplacée par NULL (message conservé) ;
3. ``ClockGuard`` : horodatage dans le futur ou incohérent avec l'historique de la machine.

Le nettoyage statistique (pics, capteurs figés, lacunes, dérive) est fait plus loin,
sur des fenêtres de données, par le module ``preprocessing``.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from pydantic import AwareDatetime, BaseModel, ConfigDict, ValidationError, field_validator

from common.config import FleetConfig

MEASURES: tuple[str, ...] = (
    "vibration_rms",
    "vib_1x",
    "vib_hf",
    "temperature_c",
    "current_a",
    "rpm",
)
# Les bandes vibratoires partagent les bornes de la vibration globale.
BOUNDS_SOURCE = {"vib_1x": "vibration_rms", "vib_hf": "vibration_rms"}
TOPIC_PATTERN = "factory/{site}/{line}/{machine_id}/telemetry"


class TelemetryMessage(BaseModel):
    """Contenu d'un message de télémétrie (champs inconnus ignorés)."""

    model_config = ConfigDict(extra="ignore")

    machine_id: str
    timestamp: AwareDatetime
    vibration_rms: float | None = None
    vib_1x: float | None = None
    vib_hf: float | None = None
    temperature_c: float | None = None
    current_a: float | None = None
    rpm: float | None = None

    @field_validator(*MEASURES)
    @classmethod
    def _finite(cls, value: float | None) -> float | None:
        """NaN / infini → valeur manquante."""
        if value is None or not math.isfinite(value):
            return None
        return value


@dataclass(frozen=True)
class Rejection:
    """Message (ou valeur) rejeté, avec sa raison."""

    reason: str
    machine_id: str | None = None
    msg_time: datetime | None = None
    detail: dict[str, Any] = field(default_factory=dict)


def topic_for(site: str, line: str, machine_id: str) -> str:
    """Topic MQTT d'une machine."""
    return TOPIC_PATTERN.format(site=site, line=line, machine_id=machine_id)


def parse_message(
    topic: str, payload: bytes | str, fleet: FleetConfig
) -> TelemetryMessage | Rejection:
    """Décode et contrôle un message ; retourne le message ou la raison du rejet."""
    parts = topic.split("/")
    if len(parts) != 5 or parts[0] != "factory" or parts[4] != "telemetry":
        return Rejection("bad_topic", detail={"topic": topic})
    _, site, line, topic_machine, _ = parts
    try:
        raw = json.loads(payload)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return Rejection("malformed_json", machine_id=topic_machine)
    if not isinstance(raw, dict):
        return Rejection("malformed_json", machine_id=topic_machine)
    try:
        msg = TelemetryMessage.model_validate(raw)
    except ValidationError as exc:
        errors = [{"field": ".".join(map(str, e["loc"])), "msg": e["msg"]} for e in exc.errors()]
        return Rejection("schema", machine_id=topic_machine, detail={"errors": errors})
    if msg.machine_id != topic_machine:
        return Rejection(
            "topic_mismatch",
            machine_id=msg.machine_id,
            msg_time=msg.timestamp,
            detail={"topic_machine": topic_machine},
        )
    try:
        machine = fleet.machine(msg.machine_id)
    except KeyError:
        return Rejection("unknown_machine", machine_id=msg.machine_id, msg_time=msg.timestamp)
    if site != fleet.site or line != machine.line:
        return Rejection(
            "topic_mismatch",
            machine_id=msg.machine_id,
            msg_time=msg.timestamp,
            detail={"expected": topic_for(fleet.site, machine.line, machine.id)},
        )
    return msg


def apply_bounds(
    msg: TelemetryMessage, fleet: FleetConfig
) -> tuple[TelemetryMessage, Rejection | None]:
    """Remplace par NULL les valeurs hors bornes physiques.

    Returns:
        Le message corrigé et, si des valeurs ont été retirées, un rejet ``out_of_bounds``
        qui les trace (le reste du message est conservé).
    """
    bounds = fleet.machine_types[fleet.machine(msg.machine_id).type].bounds
    nulled: dict[str, float] = {}
    updates: dict[str, None] = {}
    for name in MEASURES:
        value = getattr(msg, name)
        if value is None:
            continue
        low, high = bounds[BOUNDS_SOURCE.get(name, name)]  # type: ignore[index]
        if not low <= value <= high:
            nulled[name] = value
            updates[name] = None
    if not nulled:
        return msg, None
    rejection = Rejection(
        "out_of_bounds", machine_id=msg.machine_id, msg_time=msg.timestamp, detail=nulled
    )
    return msg.model_copy(update=updates), rejection


@dataclass
class ClockGuard:
    """Contrôle de cohérence temporelle, par machine.

    Un message est rejeté si son horodatage est :

    - dans le futur (au-delà de ``future_tolerance`` par rapport à ``now``) ;
    - antérieur de plus de ``backward_tolerance`` au dernier horodatage accepté ;
    - postérieur de plus de ``max_forward_jump`` au dernier horodatage accepté.
      Après une vraie coupure, ``resync_count`` messages consécutifs cohérents entre eux
      suffisent pour accepter la nouvelle référence de temps.
    """

    future_tolerance: timedelta = timedelta(minutes=5)
    backward_tolerance: timedelta = timedelta(minutes=10)
    max_forward_jump: timedelta = timedelta(hours=6)
    resync_count: int = 3
    last: dict[str, datetime] = field(default_factory=dict)
    _pending: dict[str, tuple[datetime, int]] = field(default_factory=dict)

    def check(self, machine_id: str, ts: datetime, now: datetime) -> str | None:
        """Retourne None si l'horodatage est accepté (et met à jour l'état), sinon la raison."""
        if ts > now + self.future_tolerance:
            return "clock_future"
        last = self.last.get(machine_id)
        if last is not None:
            if ts < last - self.backward_tolerance:
                return "clock_backward"
            if ts > last + self.max_forward_jump and not self._resync(machine_id, ts):
                return "clock_jump"
        self._pending.pop(machine_id, None)
        self.last[machine_id] = ts if last is None else max(last, ts)
        return None

    def _resync(self, machine_id: str, ts: datetime) -> bool:
        """Compte les sauts cohérents successifs ; True quand il y en a assez."""
        pending = self._pending.get(machine_id)
        if pending and timedelta(0) <= ts - pending[0] <= self.backward_tolerance:
            count = pending[1] + 1
        else:
            count = 1
        self._pending[machine_id] = (ts, count)
        return count >= self.resync_count


@dataclass(frozen=True)
class Accepted:
    """Message accepté : ligne prête à insérer dans ``telemetry``."""

    row: dict[str, Any]


def process(
    topic: str,
    payload: bytes | str,
    fleet: FleetConfig,
    clock: ClockGuard,
    now: datetime,
) -> tuple[Accepted | None, list[Rejection]]:
    """Chaîne complète de validation d'un message.

    Returns:
        (ligne acceptée ou None, rejets à tracer). Un message peut être accepté
        **et** produire un rejet ``out_of_bounds`` pour certaines valeurs.
    """
    parsed = parse_message(topic, payload, fleet)
    if isinstance(parsed, Rejection):
        return None, [parsed]
    reason = clock.check(parsed.machine_id, parsed.timestamp, now)
    if reason is not None:
        return None, [Rejection(reason, machine_id=parsed.machine_id, msg_time=parsed.timestamp)]
    msg, bounds_rejection = apply_bounds(parsed, fleet)
    row = {"time": msg.timestamp, "machine_id": msg.machine_id}
    row.update({name: getattr(msg, name) for name in MEASURES})
    return Accepted(row), [bounds_rejection] if bounds_rejection else []
