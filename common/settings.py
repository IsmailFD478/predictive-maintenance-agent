"""Paramètres d'exécution lus depuis l'environnement / le fichier ``.env``."""

from __future__ import annotations

from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Paramètres de connexion et chemins. Aucun secret en dur : tout vient de ``.env``."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    postgres_host: str = "localhost"
    postgres_port: int = 5433
    postgres_db: str = "maintenance"
    postgres_user: str = "pm_user"
    postgres_password: SecretStr

    mqtt_host: str = "localhost"
    mqtt_port: int = 1883

    fleet_config: str = "config/fleet.yaml"

    mlflow_tracking_uri: str = "http://localhost:5001"

    @property
    def postgres_dsn(self) -> str:
        """Chaîne de connexion libpq (le mot de passe n'est jamais journalisé)."""
        return (
            f"host={self.postgres_host} port={self.postgres_port} dbname={self.postgres_db} "
            f"user={self.postgres_user} password={self.postgres_password.get_secret_value()}"
        )


@lru_cache
def get_settings() -> Settings:
    """Instance unique des paramètres."""
    return Settings()  # type: ignore[call-arg]
