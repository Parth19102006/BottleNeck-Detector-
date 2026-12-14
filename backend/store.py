"""In-memory bounded LRU/TTL store for datasets and analysis results."""

from __future__ import annotations

import os
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import pandas as pd

from src.generator import SCENARIOS
from src.quality import DataQualityReport, assess_data_quality
from src.schema import ValidationResult, validate

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SCENARIO_FILES: dict[str, Path] = {
    "breakdown": DATA_DIR / "sample_breakdown.csv",
    "slow_tooling": DATA_DIR / "sample_slow_tooling.csv",
    "under_capacity": DATA_DIR / "sample_under_capacity.csv",
}


@dataclass
class StoredDataset:
    """Validated canonical dataset stored in memory."""

    dataset_id: str
    source_type: Literal["scenario", "upload"]
    filename: str
    df: pd.DataFrame
    quality_report: DataQualityReport
    default_demand_per_hr: float | None = None
    warnings: list[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)


class DatasetStore:
    """Thread-safe LRU + TTL store for uploaded datasets and cached analyses."""

    def __init__(self, max_datasets: int = 50, max_analyses: int = 100, ttl_seconds: int = 7200) -> None:
        self._lock = threading.RLock()
        self._max_datasets = max_datasets
        self._max_analyses = max_analyses
        self._ttl_seconds = ttl_seconds
        self._scenarios: dict[str, StoredDataset] = {}
        self._uploads: OrderedDict[str, StoredDataset] = OrderedDict()
        self._analyses: OrderedDict[str, tuple[float, object]] = OrderedDict()

    def load_scenarios(self) -> None:
        """Load and validate all preloaded synthetic scenarios into memory."""
        with self._lock:
            for key, csv_path in SCENARIO_FILES.items():
                if key in self._scenarios or not csv_path.exists():
                    continue
                raw_df = pd.read_csv(csv_path)
                val_res: ValidationResult = validate(raw_df)
                if not val_res.ok or val_res.data is None:
                    raise RuntimeError(f"Preloaded scenario '{key}' failed validation: {val_res.errors}")
                quality = assess_data_quality(val_res)
                scenario_meta = SCENARIOS[key]
                dataset_id = f"scenario_{key}"
                self._scenarios[key] = StoredDataset(
                    dataset_id=dataset_id,
                    source_type="scenario",
                    filename=csv_path.name,
                    df=val_res.data,
                    quality_report=quality,
                    default_demand_per_hr=float(scenario_meta.demand_per_hr),
                    warnings=list(val_res.warnings),
                )

    def get_scenario(self, scenario_key: str) -> StoredDataset | None:
        with self._lock:
            if not self._scenarios:
                self.load_scenarios()
            return self._scenarios.get(scenario_key)

    def save_upload(self, dataset: StoredDataset) -> None:
        with self._lock:
            self._evict_expired()
            if dataset.dataset_id in self._uploads:
                self._uploads.move_to_end(dataset.dataset_id)
            self._uploads[dataset.dataset_id] = dataset
            while len(self._uploads) > self._max_datasets:
                evicted_id, _ = self._uploads.popitem(last=False)
                self._purge_analyses_for_dataset(evicted_id)

    def get_dataset(self, dataset_id: str) -> StoredDataset | None:
        with self._lock:
            if not self._scenarios:
                self.load_scenarios()
            if dataset_id.startswith("scenario_"):
                key = dataset_id.removeprefix("scenario_")
                return self._scenarios.get(key)
            self._evict_expired()
            ds = self._uploads.get(dataset_id)
            if ds is not None:
                self._uploads.move_to_end(dataset_id)
            return ds

    def save_analysis(self, analysis_id: str, result: object) -> None:
        with self._lock:
            now = time.time()
            if analysis_id in self._analyses:
                self._analyses.move_to_end(analysis_id)
            self._analyses[analysis_id] = (now, result)
            while len(self._analyses) > self._max_analyses:
                self._analyses.popitem(last=False)

    def get_analysis(self, analysis_id: str) -> object | None:
        with self._lock:
            entry = self._analyses.get(analysis_id)
            if entry is None:
                return None
            created_at, result = entry
            if time.time() - created_at > self._ttl_seconds:
                del self._analyses[analysis_id]
                return None
            dataset_id = getattr(result, "dataset_id", None)
            if isinstance(dataset_id, str) and self.get_dataset(dataset_id) is None:
                del self._analyses[analysis_id]
                return None
            self._analyses.move_to_end(analysis_id)
            return result

    def _purge_analyses_for_dataset(self, dataset_id: str) -> None:
        stale = [
            aid
            for aid, (_, res) in self._analyses.items()
            if getattr(res, "dataset_id", None) == dataset_id
        ]
        for aid in stale:
            del self._analyses[aid]

    def _evict_expired(self) -> None:
        now = time.time()
        expired = [k for k, v in self._uploads.items() if now - v.created_at > self._ttl_seconds]
        for k in expired:
            del self._uploads[k]
            self._purge_analyses_for_dataset(k)


_TTL = int(os.getenv("DATASET_TTL_SECONDS", "7200"))
store = DatasetStore(ttl_seconds=_TTL)
