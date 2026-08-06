"""DataProvider — the single data seam skills read through (ticket 2).

Wraps the canonical store: loads the frame once (cached by data_version) and exposes the
current data_version for cache keying. Skills never touch disk directly.
"""
from __future__ import annotations

import pandas as pd

from . import store


class DataProvider:
    def frame(self, dataset: str = "purchases") -> pd.DataFrame:
        return store.load_frame(dataset)

    @property
    def data_version(self) -> str:
        return store.get_data_version()


provider = DataProvider()
