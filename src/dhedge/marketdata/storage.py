"""Where data files live, how a price table is made canonical, and the manifest.

Layout under the top-level data/ folder (git ignores all of it):

    data/
      manifest.json                     one entry per file: source, date pulled, checksums
      raw/<TICKER>.parquet              daily prices for one ticker, e.g. raw/GSPC.parquet
      processed/pooled_returns.parquet  daily log returns for the generator pool, long format

Two checksums per file:

- ``sha256`` hashes the bytes on disk. It tells you the file wasn't corrupted or edited.
- ``content_sha256`` hashes a canonical text form of the table (fixed rounding, fixed column
  order, plain CSV). It does not depend on the parquet library version, so it is the one to
  compare when you rerun the fetch on another machine.
"""

import hashlib
import json
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[3] / "data"
RAW_DIR = "raw"
PROCESSED_DIR = "processed"
MANIFEST_NAME = "manifest.json"

# Column order and rounding of a raw price table. Yahoo quotes come back as float32 noise like
# 7150.390137; rounding to a fixed number of decimals before hashing removes that jitter.
PRICE_COLUMNS = ["open", "high", "low", "close", "dividends", "splits"]
PRICE_DECIMALS = 4
DIVIDEND_DECIMALS = 6


def canonicalize_prices(frame: pd.DataFrame) -> pd.DataFrame:
    """Return the price table in canonical form: a tz-naive ``date`` column, fixed columns, rounded.

    Input has a date index (tz-aware or not) or a ``date`` column, plus the PRICE_COLUMNS.
    """
    df = frame.copy()
    if "date" not in df.columns:
        df = df.rename_axis("date").reset_index()
    dates = pd.to_datetime(df["date"])
    if dates.dt.tz is not None:
        # Yahoo stamps each day at midnight New York time. Drop the zone but keep the calendar
        # date; converting to UTC first would be harmless here but tz_localize(None) is clearer.
        dates = dates.dt.tz_localize(None)
    df["date"] = dates.dt.normalize().astype("datetime64[ns]")
    df = df[["date", *PRICE_COLUMNS]].astype({c: "float64" for c in PRICE_COLUMNS})
    df[["open", "high", "low", "close"]] = df[["open", "high", "low", "close"]].round(
        PRICE_DECIMALS
    )
    df[["dividends", "splits"]] = df[["dividends", "splits"]].round(DIVIDEND_DECIMALS)
    return df.sort_values("date").reset_index(drop=True)


def content_hash(frame: pd.DataFrame) -> str:
    """SHA-256 of a table's canonical CSV text. Same values give the same hash on any machine."""
    text = frame.to_csv(
        index=False, float_format="%.6f", date_format="%Y-%m-%d", lineterminator="\n"
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def raw_path(stem: str, data_dir: Path = DATA_DIR) -> Path:
    return data_dir / RAW_DIR / f"{stem}.parquet"


def pooled_returns_path(data_dir: Path = DATA_DIR) -> Path:
    return data_dir / PROCESSED_DIR / "pooled_returns.parquet"


def write_table(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)


def read_table(path: Path) -> pd.DataFrame:
    return pd.read_parquet(path)


def load_manifest(data_dir: Path = DATA_DIR) -> dict:
    path = data_dir / MANIFEST_NAME
    if not path.exists():
        return {"files": {}}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_manifest(manifest: dict, data_dir: Path = DATA_DIR) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    with open(data_dir / MANIFEST_NAME, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, sort_keys=True)
        f.write("\n")


def manifest_entry(frame: pd.DataFrame, path: Path, data_dir: Path, **fields) -> tuple[str, dict]:
    """Key (path relative to data/, with forward slashes) and entry for one written file."""
    key = path.relative_to(data_dir).as_posix()
    entry = {
        "rows": int(len(frame)),
        "first_date": str(pd.Timestamp(frame["date"].min()).date()),
        "last_date": str(pd.Timestamp(frame["date"].max()).date()),
        "sha256": file_sha256(path),
        "content_sha256": content_hash(frame),
        **fields,
    }
    return key, entry
