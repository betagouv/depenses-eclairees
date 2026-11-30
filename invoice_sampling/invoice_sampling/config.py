"""Paramètres figés d'un run. Les grilles ne sont pas un choix de K."""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path


def default_csv_path() -> Path:
    """Chemin d'entrée explore : variable INVOICE_SAMPLE_INPUT ou --input explicite."""
    raw = os.environ.get("INVOICE_SAMPLE_INPUT", "").strip()
    if raw:
        return Path(raw)
    return Path("runs/explore/filtre.parquet")


DEFAULT_CSV = default_csv_path()


@dataclass(frozen=True)
class SampleConfig:
    seed: int = 42
    holdout_seed: int = 20261013
    n_representatif: int = 750
    n_couverture: int = 525
    n_atypique: int = 225
    n_holdout: int = 2000
    n_vague: int = 250
    max_features: int = 20_000
    min_df: int = 3
    max_df: float = 0.90
    ngram_max: int = 2
    k: int = 200
    batch_size: int = 4096
    n_init: int = 3
    min_label_chars: int = 3
    vocab_grid: tuple[int, ...] = (20_000, 50_000, 100_000)
    min_df_grid: tuple[int, ...] = (2, 3, 5)
    k_grid: tuple[int, ...] = (100, 200, 300)
    batch_grid: tuple[int, ...] = (2048, 4096, 8192)
    cluster_seeds: tuple[int, ...] = (42, 43)
    max_df_grid_labels: int | None = None

    @property
    def n_total(self) -> int:
        return self.n_representatif + self.n_couverture + self.n_atypique


def reduced_config() -> SampleConfig:
    """Grille courte pour les tests et le jeu synthétique."""
    return SampleConfig(
        n_representatif=8,
        n_couverture=6,
        n_atypique=4,
        n_holdout=10,
        n_vague=6,
        max_features=200,
        min_df=1,
        k=4,
        batch_size=64,
        n_init=1,
        vocab_grid=(100, 200),
        min_df_grid=(1, 2),
        k_grid=(3, 4),
        batch_grid=(32, 64),
        cluster_seeds=(42, 43),
    )


def config_to_dict(config: SampleConfig) -> dict:
    raw = asdict(config)
    for key, value in list(raw.items()):
        if isinstance(value, tuple):
            raw[key] = list(value)
    return raw


def config_hash(config: SampleConfig) -> str:
    payload = json.dumps(config_to_dict(config), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
