"""Générateur de données synthétiques (CLI).

Deux modes :

- ``fleet`` (défaut) : historique du parc de ``fleet.yaml`` se terminant à l'heure courante,
  avec dérives en cours (pannes dans le futur) et défauts de données injectés ;
- ``trajectories`` : N trajectoires complètes jusqu'à la panne (entraînement RUL, jalon 4).

Chaque exécution tire une nouvelle graine, toujours enregistrée dans ``meta.json`` ;
``--seed`` rejoue exactement le même jeu de données.

Sorties dans ``data/raw/<run_id>/`` :

- ``clean.parquet``     : mesures vraies + vérité terrain (marche, charge, santé, RUL) ;
- ``corrupted.parquet`` : journal des messages à diffuser (défauts inclus) ;
- ``labels.parquet``    : un défaut injecté par ligne ;
- ``meta.json``         : graine, paramètres, dates de dérive et de panne par machine.

Exemples ::

    uv run python -m simulator.generate
    uv run python -m simulator.generate --seed 42 --machines PUMP-01 --days 14
    uv run python -m simulator.generate --mode trajectories --n 50 --types pump
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from common.config import FleetConfig, LineSchedule, MachineType, load_fleet_config
from common.settings import get_settings
from simulator.defects import inject_defects, labels_to_frame
from simulator.physics import Degradation, perturb_nominal, simulate_machine

log = logging.getLogger(__name__)
GENERATOR_VERSION = "1.0"
TRAJECTORY_EPOCH = pd.Timestamp("2026-01-05", tz="UTC")  # un lundi


@dataclass
class RunOutput:
    """Résultat d'une génération, avant écriture."""

    clean: pd.DataFrame
    messages: pd.DataFrame | None
    labels: pd.DataFrame | None
    machines_meta: list[dict[str, Any]]


def new_seed() -> int:
    """Graine aléatoire sur 32 bits."""
    return secrets.randbits(32)


def _uniform(rng: np.random.Generator, bounds: tuple[float, float]) -> float:
    return float(rng.uniform(*bounds))


def _machine_frame(
    df: pd.DataFrame, machine_id: str, extra: dict[str, Any] | None = None
) -> pd.DataFrame:
    out = df.rename_axis("time").reset_index()
    out.insert(1, "machine_id", machine_id)
    for key, value in (extra or {}).items():
        out[key] = value
    return out


def _simulate_one(
    rng_phys: np.random.Generator,
    rng_defects: np.random.Generator,
    times: pd.DatetimeIndex,
    machine_id: str,
    machine_type: MachineType,
    line: LineSchedule,
    degradation: Degradation | None,
    fleet: FleetConfig,
    with_defects: bool,
    scenario_fault: Any = None,
) -> tuple[pd.DataFrame, pd.DataFrame | None, list[Any], dict[str, float]]:
    nominal = perturb_nominal(rng_phys, machine_type, fleet.simulation.nominal_spread)
    clean = simulate_machine(
        rng_phys, times, nominal, line, degradation, fleet.simulation.ambient_c
    )
    if not with_defects:
        return clean, None, [], nominal
    result = inject_defects(
        rng_defects, clean, machine_id, machine_type, nominal, fleet.data_quality, scenario_fault
    )
    return clean, result.messages, result.labels, nominal


def generate_fleet(
    fleet: FleetConfig,
    seed: int,
    *,
    end: pd.Timestamp | None = None,
    days: float | None = None,
    period_s: int | None = None,
    machine_ids: list[str] | None = None,
    with_defects: bool = True,
) -> RunOutput:
    """Génère l'historique du parc (mode ``fleet``)."""
    sim = fleet.simulation
    period_s = period_s or sim.sampling_period_s
    days = days or sim.duration_days
    freq = pd.Timedelta(seconds=period_s)
    end = (end or pd.Timestamp(datetime.now(UTC))).floor(freq)
    times = pd.date_range(end - pd.Timedelta(days=days), end, freq=freq, inclusive="left")

    # Une sous-graine par machine (selon sa position dans fleet.yaml) : générer un
    # sous-ensemble de machines redonne exactement les mêmes données pour celles-ci.
    children = np.random.SeedSequence(seed).spawn(len(fleet.machines))
    selected = set(machine_ids) if machine_ids else None
    if selected and (unknown := selected - {m.id for m in fleet.machines}):
        raise ValueError(f"machines inconnues : {sorted(unknown)}")

    cleans, messages, labels, metas = [], [], [], []
    for machine, child in zip(fleet.machines, children, strict=True):
        if selected and machine.id not in selected:
            continue
        rng_timing, rng_phys, rng_defects = (np.random.default_rng(s) for s in child.spawn(3))
        scenario = machine.scenario
        degradation = None
        if scenario.kind == "degradation":
            assert scenario.failure_mode is not None
            deg_cfg = sim.degradation
            after_end = scenario.failure_after_end_days or deg_cfg.failure_after_end_days
            lead = scenario.lead_days or deg_cfg.lead_days
            failure_time = end + pd.Timedelta(days=_uniform(rng_timing, after_end)).floor("s")
            onset = failure_time - pd.Timedelta(days=_uniform(rng_timing, lead)).floor("s")
            degradation = Degradation(scenario.failure_mode, onset, failure_time)

        clean, msgs, labs, nominal = _simulate_one(
            rng_phys,
            rng_defects,
            times,
            machine.id,
            fleet.machine_types[machine.type],
            fleet.lines[machine.line],
            degradation,
            fleet,
            with_defects,
            scenario.sensor_fault,
        )
        cleans.append(_machine_frame(clean, machine.id))
        if msgs is not None:
            messages.append(msgs)
        labels.extend(labs)
        metas.append(
            {
                "machine_id": machine.id,
                "type": machine.type,
                "line": machine.line,
                "scenario": scenario.kind,
                "failure_mode": scenario.failure_mode,
                "sensor_fault": scenario.sensor_fault.model_dump()
                if scenario.sensor_fault
                else None,
                "drift_onset": str(degradation.onset) if degradation else None,
                "failure_time": str(degradation.failure_time) if degradation else None,
                "nominal": nominal,
            }
        )
        log.info("%s : %d mesures, %d défauts injectés", machine.id, len(clean), len(labs))

    return RunOutput(
        clean=pd.concat(cleans, ignore_index=True),
        messages=pd.concat(messages, ignore_index=True) if messages else None,
        labels=labels_to_frame(labels) if with_defects else None,
        machines_meta=metas,
    )


def generate_trajectories(
    fleet: FleetConfig,
    seed: int,
    *,
    n: int,
    types: list[str] | None = None,
    period_s: int | None = None,
    length_days: tuple[float, float] = (15.0, 45.0),
    onset_fraction: tuple[float, float] = (0.3, 0.6),
    with_defects: bool = False,
) -> RunOutput:
    """Génère ``n`` trajectoires complètes jusqu'à la panne (mode ``trajectories``)."""
    types = types or list(fleet.machine_types)
    if unknown := set(types) - set(fleet.machine_types):
        raise ValueError(f"types inconnus : {sorted(unknown)}")
    freq = pd.Timedelta(seconds=period_s or fleet.simulation.sampling_period_s)
    lines = list(fleet.lines.values())
    children = np.random.SeedSequence(seed).spawn(n)

    cleans, messages, labels, metas = [], [], [], []
    for i, child in enumerate(children):
        rng_timing, rng_phys, rng_defects = (np.random.default_rng(s) for s in child.spawn(3))
        type_name = types[i % len(types)]
        machine_type = fleet.machine_types[type_name]
        mode = str(rng_timing.choice(machine_type.failure_modes))
        length = pd.Timedelta(days=_uniform(rng_timing, length_days))
        failure_time = (TRAJECTORY_EPOCH + length).floor(freq)
        onset = TRAJECTORY_EPOCH + length * _uniform(rng_timing, onset_fraction)
        degradation = Degradation(mode, onset, failure_time)  # type: ignore[arg-type]
        line = lines[int(rng_timing.integers(len(lines)))]
        times = pd.date_range(TRAJECTORY_EPOCH, failure_time, freq=freq, inclusive="left")
        traj_id = f"{type_name.upper()}-T{i:04d}"

        clean, msgs, labs, nominal = _simulate_one(
            rng_phys,
            rng_defects,
            times,
            traj_id,
            machine_type,
            line,
            degradation,
            fleet,
            with_defects,
        )
        extra = {"machine_type": type_name, "failure_mode": mode}
        cleans.append(_machine_frame(clean, traj_id, extra))
        if msgs is not None:
            messages.append(msgs)
        labels.extend(labs)
        metas.append(
            {
                "machine_id": traj_id,
                "type": type_name,
                "failure_mode": mode,
                "drift_onset": str(onset),
                "failure_time": str(failure_time),
                "nominal": nominal,
            }
        )
    log.info("%d trajectoires générées", n)
    return RunOutput(
        clean=pd.concat(cleans, ignore_index=True),
        messages=pd.concat(messages, ignore_index=True) if messages else None,
        labels=labels_to_frame(labels) if with_defects else None,
        machines_meta=metas,
    )


def write_run(output: RunOutput, out_dir: Path, meta: dict[str, Any], config_path: Path) -> Path:
    """Écrit les fichiers du run et retourne son répertoire."""
    out_dir.mkdir(parents=True, exist_ok=False)
    output.clean.to_parquet(out_dir / "clean.parquet", index=False)
    if output.messages is not None:
        output.messages.to_parquet(out_dir / "corrupted.parquet", index=False)
    if output.labels is not None:
        output.labels.to_parquet(out_dir / "labels.parquet", index=False)
    meta = {
        **meta,
        "generator_version": GENERATOR_VERSION,
        "config_path": str(config_path),
        "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
        "rows_clean": len(output.clean),
        "messages": None if output.messages is None else len(output.messages),
        "defect_counts": (
            None
            if output.labels is None
            else output.labels["defect"].value_counts().sort_index().to_dict()
        ),
        "machines": output.machines_meta,
    }
    (out_dir / "meta.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
    )
    return out_dir


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--mode", choices=["fleet", "trajectories"], default="fleet")
    parser.add_argument("--seed", type=int, help="graine (défaut : nouvelle graine aléatoire)")
    parser.add_argument("--config", type=Path, help="fichier du parc (défaut : FLEET_CONFIG)")
    parser.add_argument("--out", type=Path, default=Path("data/raw"))
    parser.add_argument("--period", type=int, help="période d'échantillonnage (s)")
    parser.add_argument("--days", type=float, help="[fleet] durée de l'historique (jours)")
    parser.add_argument("--end", type=pd.Timestamp, help="[fleet] fin de l'historique (UTC)")
    parser.add_argument("--machines", help="[fleet] liste d'identifiants séparés par des virgules")
    parser.add_argument("--n", type=int, default=50, help="[trajectories] nombre de trajectoires")
    parser.add_argument("--types", help="[trajectories] types séparés par des virgules")
    defects = parser.add_mutually_exclusive_group()
    defects.add_argument("--no-defects", action="store_true", help="[fleet] sans défauts")
    defects.add_argument("--with-defects", action="store_true", help="[trajectories] avec défauts")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> Path:
    """Point d'entrée CLI ; retourne le répertoire du run."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args = _parse_args(argv)
    config_path = args.config or Path(get_settings().fleet_config)
    fleet = load_fleet_config(config_path)
    seed = args.seed if args.seed is not None else new_seed()
    created = datetime.now(UTC)

    if args.mode == "fleet":
        end = (
            args.end.tz_localize("UTC")
            if args.end is not None and args.end.tz is None
            else args.end
        )
        output = generate_fleet(
            fleet,
            seed,
            end=end,
            days=args.days,
            period_s=args.period,
            machine_ids=args.machines.split(",") if args.machines else None,
            with_defects=not args.no_defects,
        )
        times = output.clean["time"]
        period = pd.Timedelta(seconds=args.period or fleet.simulation.sampling_period_s)
        # "end" est exclusif : c'est la valeur à repasser à --end pour rejouer le run.
        meta = {"start": str(times.min()), "end": str(times.max() + period)}
    else:
        output = generate_trajectories(
            fleet,
            seed,
            n=args.n,
            types=args.types.split(",") if args.types else None,
            period_s=args.period,
            with_defects=args.with_defects,
        )
        meta = {"n_trajectories": args.n}

    run_id = f"{args.mode}-{created:%Y%m%dT%H%M%S}-s{seed}"
    meta = {
        "run_id": run_id,
        "mode": args.mode,
        "seed": seed,
        "created_at": created.isoformat(),
        "sampling_period_s": args.period or fleet.simulation.sampling_period_s,
        **meta,
    }
    out_dir = write_run(output, args.out / run_id, meta, config_path)
    log.info("Run %s écrit dans %s (graine %d)", run_id, out_dir, seed)
    if args.mode == "fleet":
        log.info("Rejouer à l'identique : --seed %d --end '%s'", seed, meta["end"])
    print(out_dir)
    return out_dir


if __name__ == "__main__":
    main()
