"""Config-driven ingestion of Excel purchase files into a canonical parquet store.

Run:  python -m app.ingest              # uses app/config/ingestion.yaml
      python -m app.ingest --dry-run    # profile only, write nothing
      python -m app.ingest --config path/to/other.yaml

Adding a new monthly file/sheet requires NO code or config change — see
app/config/ingestion.yaml. The store + data_version are rebuilt idempotently each run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, date
from pathlib import Path

import pandas as pd
import yaml

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "app" / "config" / "ingestion.yaml"

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _log(msg: str) -> None:
    print(f"[ingest] {msg}", flush=True)


def _resolve_path(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else (ROOT / p)


def _resolve_source_dir(cfg: dict) -> Path:
    import os

    env_name = cfg.get("source_dir_env")
    if env_name and os.environ.get(env_name):
        return Path(os.environ[env_name]).resolve()
    return _resolve_path(cfg.get("source_dir", "source")).resolve()


def parse_month(sheet_name: str) -> tuple[str, date] | None:
    """'June 26' / 'Apr 26' / 'Jul26' -> ('Jun-26', date(2026,6,1))."""
    m = re.match(r"^\s*([A-Za-z]{3,9})\s*(\d{2})\s*$", str(sheet_name))
    if not m:
        return None
    mon_word, yy = m.group(1).lower()[:3], int(m.group(2))
    if mon_word not in _MONTHS:
        return None
    label = f"{mon_word.title()}-{yy:02d}"
    return label, date(2000 + yy, _MONTHS[mon_word], 1)


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# --------------------------------------------------------------------------- #
# core
# --------------------------------------------------------------------------- #
def _read_sheet(path: Path, sheet: str, dcfg: dict) -> pd.DataFrame | None:
    header_idx = int(dcfg["header_row"]) - 1
    raw = pd.read_excel(path, sheet_name=sheet, header=header_idx, engine="openpyxl", dtype=object)
    raw.columns = [str(c).strip() for c in raw.columns]

    keep = dcfg.get("keep_rows", {})
    for col in keep.get("require_nonblank", []):
        if col in raw.columns:
            raw = raw[raw[col].notna() & (raw[col].astype(str).str.strip() != "")]
    for col, val in (keep.get("equals") or {}).items():
        if col in raw.columns:
            raw = raw[raw[col].astype(str).str.strip() == str(val)]
    if raw.empty:
        return None

    colmap = dcfg["columns"]
    present = {src: dst for src, dst in colmap.items() if src in raw.columns}
    missing = [src for src in colmap if src not in raw.columns]
    if missing:
        _log(f"  WARN {path.name}[{sheet}] missing source columns: {missing}")
    df = raw[list(present)].rename(columns=present).copy()

    if dcfg.get("period_from") == "sheet_name":
        parsed = parse_month(sheet)
        if parsed is None:
            _log(f"  WARN could not parse month from sheet '{sheet}' — skipped")
            return None
        df["source_month"], df["period"] = parsed[0], pd.Timestamp(parsed[1])
    return df


def _coerce_types(df: pd.DataFrame, dcfg: dict) -> pd.DataFrame:
    dt = dcfg.get("dtypes", {})
    for col in dt.get("floats", []):
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0).astype(float)
    fmt = dcfg.get("date_format")
    for col in dt.get("dates", []):
        if col in df:
            df[col] = pd.to_datetime(df[col], format=fmt, errors="coerce")
    for col in dt.get("strings", []):
        if col in df:
            s = df[col].astype(str).str.strip()
            df[col] = s.where(~s.isin(["nan", "None", "NaT", ""]), other=pd.NA)
    return df


def _run_assertions(df: pd.DataFrame, dcfg: dict) -> None:
    for a in dcfg.get("assertions", []):
        try:
            ok = df.eval(a["expr"])
            bad = int((~ok).sum())
            _log(f"  assert {a['name']}: {'OK' if bad == 0 else f'{bad} rows FAIL'}")
        except Exception as e:  # noqa: BLE001 - warn only, never block ingest
            _log(f"  assert {a['name']}: could not evaluate ({e})")


def ingest_dataset(name: str, dcfg: dict, source_dir: Path, dry_run: bool) -> dict:
    files = sorted(source_dir.glob(dcfg["file_glob"]))
    if not files:
        _log(f"dataset '{name}': NO files match {dcfg['file_glob']} in {source_dir}")
        return {}
    sheet_re = re.compile(dcfg["sheet_name_regex"])
    frames, used_files = [], []
    for path in files:
        xls = pd.ExcelFile(path, engine="openpyxl")
        sheets = [s for s in xls.sheet_names if sheet_re.match(str(s).strip())]
        _log(f"dataset '{name}': {path.name} -> sheets {sheets}")
        got = False
        for sheet in sheets:
            df = _read_sheet(path, sheet, dcfg)
            if df is not None and not df.empty:
                frames.append(df)
                got = True
        if got:
            used_files.append(path)

    if not frames:
        _log(f"dataset '{name}': matched files but produced 0 rows")
        return {}

    full = pd.concat(frames, ignore_index=True)
    full = _coerce_types(full, dcfg)
    full = full.sort_values(["period", "voucher_no"], kind="stable").reset_index(drop=True)
    full.insert(0, "row_id", range(1, len(full) + 1))
    _run_assertions(full, dcfg)

    by_month = full.groupby("source_month")["gross_amount_dc"].agg(["sum", "count"])
    _log(f"dataset '{name}': {len(full)} rows across months:")
    for m, r in by_month.iterrows():
        _log(f"    {m}: {int(r['count'])} rows, spend {r['sum']:,.0f}")

    store_path = _resolve_path(dcfg["output"]["store"])
    if not dry_run:
        store_path.parent.mkdir(parents=True, exist_ok=True)
        full.to_parquet(store_path, index=False)
        _log(f"dataset '{name}': wrote {store_path.relative_to(ROOT)}")

    return {
        "rows": int(len(full)),
        "store": str(store_path.relative_to(ROOT)).replace("\\", "/"),
        "months": [str(m) for m in by_month.index],
        "source_files": [
            {"name": p.name, "sha256": file_sha256(p)[:16]} for p in used_files
        ],
        "columns": list(full.columns),
    }


def compute_data_version(datasets_meta: dict, schema_version: int) -> str:
    payload = {
        "schema_version": schema_version,
        "datasets": {
            k: {
                "rows": v.get("rows"),
                "files": sorted(f["sha256"] for f in v.get("source_files", [])),
            }
            for k, v in datasets_meta.items()
        },
    }
    blob = json.dumps(payload, sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()[:12]


def run(config_path: Path = DEFAULT_CONFIG, dry_run: bool = False) -> dict:
    cfg = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    source_dir = _resolve_source_dir(cfg)
    _log(f"config: {Path(config_path).name} | source dir: {source_dir}")
    if not source_dir.exists():
        _log(f"ERROR: source dir does not exist: {source_dir}")
        _log("Set the source folder via the PURCHASES_SOURCE_DIR env var or `source_dir` in the config.")
        sys.exit(2)

    datasets_meta = {}
    for name, dcfg in cfg["datasets"].items():
        meta = ingest_dataset(name, dcfg, source_dir, dry_run)
        if meta:
            datasets_meta[name] = meta

    data_version = compute_data_version(datasets_meta, cfg.get("schema_version", 1))
    meta = {
        "data_version": data_version,
        "schema_version": cfg.get("schema_version", 1),
        "built_at": datetime.now().isoformat(timespec="seconds"),
        "source_dir": str(source_dir),
        "datasets": datasets_meta,
    }
    if not dry_run and datasets_meta:
        meta_path = _resolve_path(cfg["meta_file"])
        meta_path.parent.mkdir(parents=True, exist_ok=True)
        meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        _log(f"data_version = {data_version}  (wrote {meta_path.relative_to(ROOT)})")
    else:
        _log(f"data_version = {data_version}  (dry-run: nothing written)")
    return meta


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="Config-driven Excel purchase ingestion.")
    ap.add_argument("--config", default=str(DEFAULT_CONFIG))
    ap.add_argument("--dry-run", action="store_true", help="profile only; write nothing")
    args = ap.parse_args(argv)
    run(Path(args.config), dry_run=args.dry_run)


if __name__ == "__main__":
    main()
