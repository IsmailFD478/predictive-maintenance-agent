"""Détecteurs d'anomalies : tous prennent les scores z du profil sain et renvoient un score
(plus grand = plus anormal) et la contribution de chaque indicateur.

Les z manquants (NaN : indicateur non mesuré) sont ignorés par ``zscore`` et
``autoencoder`` (score calculé sur les seuls indicateurs mesurés) ; l'Isolation Forest,
qui exige des vecteurs complets, les remplace par 0 (valeur médiane saine).

- ``zscore``  : moyenne des z² — référence simple et totalement lisible ;
- ``iforest`` : Isolation Forest (scikit-learn) ;
- ``autoencoder`` : autoencodeur dense (PyTorch) ; score = erreur de reconstruction,
  détaillée par indicateur (base de l'explicabilité du jalon 5).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

import numpy as np
import pandas as pd


class Detector(ABC):
    """Interface commune."""

    name: str

    @abstractmethod
    def fit(self, z: pd.DataFrame) -> Detector: ...

    @abstractmethod
    def score(self, z: pd.DataFrame) -> np.ndarray: ...

    def contributions(self, z: pd.DataFrame) -> pd.DataFrame:
        """Part de chaque indicateur dans le score (par défaut : z², 0 si non mesuré)."""
        return (z**2).fillna(0.0)

    def params(self) -> dict[str, Any]:
        return {}


class ZScoreDetector(Detector):
    """Score = moyenne des z² sur les indicateurs."""

    name = "zscore"

    def fit(self, z: pd.DataFrame) -> ZScoreDetector:
        return self

    def score(self, z: pd.DataFrame) -> np.ndarray:
        return (z**2).mean(axis=1, skipna=True).to_numpy()


class IsolationForestDetector(Detector):
    """Isolation Forest ; contributions approchées par z² (SHAP au jalon 5)."""

    name = "iforest"

    def __init__(self, seed: int = 0, n_estimators: int = 300) -> None:
        self.seed = seed
        self.n_estimators = n_estimators
        self.model: Any = None

    def fit(self, z: pd.DataFrame) -> IsolationForestDetector:
        from sklearn.ensemble import IsolationForest

        self.model = IsolationForest(
            n_estimators=self.n_estimators, random_state=self.seed, n_jobs=1
        ).fit(z.fillna(0.0).to_numpy())
        return self

    def score(self, z: pd.DataFrame) -> np.ndarray:
        return -self.model.score_samples(z.fillna(0.0).to_numpy())

    def params(self) -> dict[str, Any]:
        return {"n_estimators": self.n_estimators}


class AutoencoderDetector(Detector):
    """Autoencodeur **débruiteur** dense d → 12 → 4 → 12 → d, appris sur la période saine.

    À l'entraînement, une fraction aléatoire des entrées est masquée (mise à 0) et le réseau
    doit reconstruire le vecteur complet : il apprend à compléter un indicateur manquant à
    partir des autres. Au scoring, les indicateurs non mesurés sont masqués de la même façon
    et l'erreur n'est calculée que sur les indicateurs mesurés.
    """

    name = "autoencoder"

    def __init__(
        self,
        seed: int = 0,
        hidden: int = 12,
        bottleneck: int = 4,
        epochs: int = 300,
        lr: float = 1e-3,
        patience: int = 25,
        mask_rate: float = 0.15,
    ) -> None:
        self.seed = seed
        self.hidden = hidden
        self.bottleneck = bottleneck
        self.epochs = epochs
        self.lr = lr
        self.patience = patience
        self.mask_rate = mask_rate
        self.state: dict[str, Any] | None = None
        self.n_features = 0
        self.epochs_run = 0

    def _network(self) -> Any:
        import torch.nn as nn

        d, h, b = self.n_features, self.hidden, self.bottleneck
        return nn.Sequential(
            nn.Linear(d, h), nn.Tanh(), nn.Linear(h, b), nn.Tanh(),
            nn.Linear(b, h), nn.Tanh(), nn.Linear(h, d),
        )  # fmt: skip

    def fit(self, z: pd.DataFrame) -> AutoencoderDetector:
        import torch

        torch.manual_seed(self.seed)
        torch.set_num_threads(1)
        x = torch.tensor(z.fillna(0.0).to_numpy(), dtype=torch.float32)
        self.n_features = x.shape[1]
        rng = np.random.default_rng(self.seed)
        perm = rng.permutation(len(x))
        n_val = max(1, len(x) // 6)
        x_val, x_train = x[perm[:n_val]], x[perm[n_val:]]

        net = self._network()
        opt = torch.optim.Adam(net.parameters(), lr=self.lr)
        best, best_state, stale = float("inf"), None, 0
        gen = torch.Generator().manual_seed(self.seed)
        epoch = 0
        for epoch in range(self.epochs):  # noqa: B007 - utilisé après la boucle
            net.train()
            for idx in torch.randperm(len(x_train), generator=gen).split(64):
                batch = x_train[idx]
                keep = (torch.rand(batch.shape, generator=gen) >= self.mask_rate).float()
                opt.zero_grad()
                loss = torch.mean((net(batch * keep) - batch) ** 2)
                loss.backward()
                opt.step()
            net.eval()
            with torch.no_grad():
                val = float(torch.mean((net(x_val) - x_val) ** 2))
            if val < best - 1e-5:
                best, stale = val, 0
                best_state = {k: v.clone() for k, v in net.state_dict().items()}
            else:
                stale += 1
                if stale >= self.patience:
                    break
        self.epochs_run = epoch + 1
        self.state = best_state
        return self

    def _errors(self, z: pd.DataFrame) -> np.ndarray:
        import torch

        net = self._network()
        assert self.state is not None, "autoencodeur non entraîné"
        net.load_state_dict(self.state)
        net.eval()
        observed = z.notna().to_numpy()
        x = torch.tensor(z.fillna(0.0).to_numpy(), dtype=torch.float32)
        with torch.no_grad():
            err = ((net(x) - x) ** 2).numpy()
        return np.where(observed, err, np.nan)  # erreur seulement sur les indicateurs mesurés

    def score(self, z: pd.DataFrame) -> np.ndarray:
        return np.nanmean(self._errors(z), axis=1)

    def contributions(self, z: pd.DataFrame) -> pd.DataFrame:
        errors = np.nan_to_num(self._errors(z), nan=0.0)
        return pd.DataFrame(errors, index=z.index, columns=z.columns)

    def params(self) -> dict[str, Any]:
        return {
            "hidden": self.hidden,
            "bottleneck": self.bottleneck,
            "lr": self.lr,
            "mask_rate": self.mask_rate,
            "epochs_run": self.epochs_run,
        }


DETECTORS = {
    "zscore": ZScoreDetector,
    "iforest": IsolationForestDetector,
    "autoencoder": AutoencoderDetector,
}


def make_detector(name: str, seed: int = 0) -> Detector:
    """Instancie un détecteur par son nom."""
    if name == "zscore":
        return ZScoreDetector()
    if name not in DETECTORS:
        raise ValueError(f"détecteur inconnu : {name}")
    return DETECTORS[name](seed=seed)  # type: ignore[call-arg]
