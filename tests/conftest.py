import pytest

from app.data import provider

# data_version of the reference dataset (single "Raw Material Purchases.xlsx", 3 months).
GOLDEN_DATA_VERSION = "d5f64c0b44f5"


@pytest.fixture(scope="session")
def frame():
    try:
        df = provider.frame()
    except FileNotFoundError:
        pytest.skip("no ingested store — run `python -m app.ingest` first")
    if df.empty:
        pytest.skip("ingested store is empty")
    return df


@pytest.fixture(scope="session")
def data_version():
    return provider.data_version


@pytest.fixture(scope="session")
def golden(data_version):
    """True when running against the reference dataset (enables exact-value assertions)."""
    return data_version == GOLDEN_DATA_VERSION
