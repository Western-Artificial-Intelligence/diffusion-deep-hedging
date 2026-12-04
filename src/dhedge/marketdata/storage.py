"""File layout under data/, checksums, and the manifest.

data/
  manifest.json
  raw/<TICKER>.parquet
  processed/pooled_returns.parquet
"""

import hashlib
import json
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
PRICE_COLUMNS = ["open", "high", "low", "close", "dividends", "splits"]


def canonicalize_prices(frame):
    """Clean up a yfinance table: date column with no timezone, fixed columns, rounded values."""
    df = frame.copy()
    if "date" not in df.columns:
        df = df.rename_axis("date").reset_index()
    dates = pd.to_datetime(df["date"])
    if dates.dt.tz is not None:
        dates = dates.dt.tz_localize(None)  # keeps the calendar date
    df["date"] = dates.dt.normalize().astype("datetime64[ns]")

    df = df[["date"] + PRICE_COLUMNS].astype({c: "float64" for c in PRICE_COLUMNS})
    # yahoo returns float noise like 7150.390137 that changes between downloads
    df[["open", "high", "low", "close"]] = df[["open", "high", "low", "close"]].round(4)
    df[["dividends", "splits"]] = df[["dividends", "splits"]].round(6)
    return df.sort_values("date").reset_index(drop=True)


def content_hash(frame):
    # hash the values as CSV text, so it doesn't depend on the parquet version
    text = frame.to_csv(
        index=False, float_format="%.6f", date_format="%Y-%m-%d", lineterminator="\n"
    )
    return hashlib.sha256(text.encode()).hexdigest()


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def raw_path(stem, data_dir=DATA_DIR):
    return data_dir / "raw" / f"{stem}.parquet"


def pooled_returns_path(data_dir=DATA_DIR):
    return data_dir / "processed" / "pooled_returns.parquet"


def write_table(frame, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)


def read_table(path):
    return pd.read_parquet(path)


def load_manifest(data_dir=DATA_DIR):
    path = data_dir / "manifest.json"
    if not path.exists():
        return {"files": {}}
    return json.loads(path.read_text())


def save_manifest(manifest, data_dir=DATA_DIR):
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


def manifest_entry(frame, path, data_dir, **extra):
    key = path.relative_to(data_dir).as_posix()
    entry = {
        "rows": len(frame),
        "first_date": str(frame["date"].min().date()),
        "last_date": str(frame["date"].max().date()),
        "sha256": file_sha256(path),
        "content_sha256": content_hash(frame),
        **extra,
    }
    return key, entry
