"""Canonical store access — thin read layer over the ingested parquet + manifest.

Ticket 8 will wrap this in a caching DataProvider; this keeps ingestion self-verifiable
and gives skills a single place to load the frame + read the current data_version.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
META_PATH = ROOT / "data" / "_meta.json"


def _meta() -> dict:
    if not META_PATH.exists():
        raise FileNotFoundError(
            f"No store manifest at {META_PATH}. Run `python -m app.ingest` first."
        )
    return json.loads(META_PATH.read_text(encoding="utf-8"))


def get_data_version() -> str:
    return _meta()["data_version"]


@lru_cache(maxsize=8)
def _load_cached(dataset: str, data_version: str) -> pd.DataFrame:
    # data_version is part of the cache key so a re-ingest invalidates the in-process cache.
    store = ROOT / _meta()["datasets"][dataset]["store"]
    return pd.read_parquet(store)


def load_frame(dataset: str = "purchases") -> pd.DataFrame:
    """Load the canonical dataframe (cached in-process, keyed by data_version)."""
    return _load_cached(dataset, get_data_version()).copy()
