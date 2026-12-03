"""Download daily prices from Yahoo Finance and rebuild everything under data/ from scratch.

Usage, from the repo root (needs the ``data`` extra: pip install -e ".[data]"):

    python -m dhedge.marketdata.fetch            # download, write files and manifest
    python -m dhedge.marketdata.fetch --verify   # download again, compare with the manifest
    python -m dhedge.marketdata.fetch --check    # offline: file checksums and trading calendar

How the download is pinned. Yahoo's "Adj Close" is rewritten every time a new dividend is paid,
so it is never stored. We store the unadjusted close (Yahoo's ``Close``, which is split-adjusted
but not dividend-adjusted) together with the dividend and split columns, over a fixed date range,
rounded to fixed decimals. Dividend-inclusive returns are computed from those columns here, so
they only change if the stored inputs change. ``--verify`` tells you if they have: the one known
cause is a new stock split, which rescales a ticker's whole history.
"""

import argparse
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from dhedge.marketdata import storage, universe
from dhedge.marketdata.calendar import calendar_gaps, nyse_trading_days
from dhedge.marketdata.returns import build_pooled_returns

SOURCE = "Yahoo Finance via yfinance"
_YAHOO_COLUMNS = {
    "Open": "open",
    "High": "high",
    "Low": "low",
    "Close": "close",
    "Dividends": "dividends",
    "Stock Splits": "splits",
}


def download(ticker: str, start: str, end: str, retries: int = 3) -> pd.DataFrame:
    """One ticker's daily prices from start to end inclusive, in canonical form."""
    import yfinance as yf

    # yfinance treats ``end`` as exclusive, so ask for one more day.
    end_exclusive = (date.fromisoformat(end) + timedelta(days=1)).isoformat()
    for attempt in range(retries):
        try:
            raw = yf.Ticker(ticker).history(
                start=start, end=end_exclusive, auto_adjust=False, actions=True
            )
            if raw.empty:
                raise RuntimeError(f"no rows returned for {ticker}")
            frame = raw.rename(columns=_YAHOO_COLUMNS)
            for col in ("dividends", "splits"):
                if col not in frame:  # Yahoo leaves these out for an index
                    frame[col] = 0.0
            return storage.canonicalize_prices(frame)
        except Exception as exc:  # network errors, rate limits
            if attempt == retries - 1:
                raise RuntimeError(f"download failed for {ticker}: {exc}") from exc
            time.sleep(2.0 * (attempt + 1))
    raise AssertionError("unreachable")


def validate(prices: pd.DataFrame, ticker: str) -> list[str]:
    """Problems that would make the data unusable. An empty list means the table is fine."""
    problems = []
    if prices["date"].duplicated().any():
        problems.append(f"{ticker}: duplicate dates")
    if prices["close"].isna().any():
        problems.append(f"{ticker}: {int(prices['close'].isna().sum())} missing closes")
    if (prices["close"] <= 0).any():
        problems.append(f"{ticker}: non-positive closes")
    return problems


def build(data_dir: Path, start: str, end: str, tickers: list[str]) -> int:
    import yfinance as yf

    pulled = date.today().isoformat()
    manifest = {
        "source": SOURCE,
        "yfinance_version": yf.__version__,
        "start": start,
        "end": end,
        "files": {},
    }
    tables, problems = {}, []
    for ticker in tickers:
        prices = download(ticker, start, end)
        problems += validate(prices, ticker)
        path = storage.raw_path(universe.file_stem(ticker), data_dir)
        storage.write_table(prices, path)
        key, entry = storage.manifest_entry(
            prices, path, data_dir, ticker=ticker, source=SOURCE, pulled=pulled
        )
        manifest["files"][key] = entry
        tables[ticker] = prices
        print(f"{ticker:6s} {entry['rows']:5d} rows  {entry['first_date']} to {entry['last_date']}")

    pooled = build_pooled_returns({t: tables[t] for t in universe.POOL if t in tables})
    path = storage.pooled_returns_path(data_dir)
    storage.write_table(pooled, path)
    key, entry = storage.manifest_entry(
        pooled,
        path,
        data_dir,
        source="derived from raw/ by dhedge.marketdata.returns",
        pulled=pulled,
    )
    manifest["files"][key] = entry
    storage.save_manifest(manifest, data_dir)
    print(f"pooled returns: {len(pooled)} rows, {pooled['ticker'].nunique()} tickers")

    for p in problems:
        print("PROBLEM:", p)
    return 1 if problems else 0


def verify(data_dir: Path) -> int:
    """Download every raw file again and compare its content checksum with the manifest."""
    manifest = storage.load_manifest(data_dir)
    if not manifest["files"]:
        print("no manifest; run the fetch first")
        return 1
    changed = 0
    for key, entry in sorted(manifest["files"].items()):
        if "ticker" not in entry:
            continue  # derived file, rebuilt from raw
        fresh = download(entry["ticker"], manifest["start"], manifest["end"])
        if storage.content_hash(fresh) == entry["content_sha256"]:
            print(f"same     {key}")
            continue
        changed += 1
        old = storage.read_table(data_dir / key)
        print(f"CHANGED  {key}: {_first_difference(old, fresh)}")
    print(f"{changed} file(s) changed at the source")
    return 1 if changed else 0


def _first_difference(old: pd.DataFrame, new: pd.DataFrame) -> str:
    if len(old) != len(new) or not old["date"].equals(new["date"]):
        return f"dates differ ({len(old)} rows stored, {len(new)} rows now)"
    diff = (old[storage.PRICE_COLUMNS] != new[storage.PRICE_COLUMNS]).any(axis=1)
    i = int(diff.to_numpy().argmax())
    cols = [c for c in storage.PRICE_COLUMNS if old.at[i, c] != new.at[i, c]]
    return f"first change on {old.at[i, 'date'].date()} in {cols}, {int(diff.sum())} rows differ"


def check(data_dir: Path) -> int:
    """Offline: files match their manifest checksums and no trading days are missing."""
    manifest = storage.load_manifest(data_dir)
    if not manifest["files"]:
        print("no manifest; run the fetch first")
        return 1
    expected = nyse_trading_days(manifest["start"], manifest["end"])
    bad = 0
    for key, entry in sorted(manifest["files"].items()):
        path = data_dir / key
        if not path.exists():
            print(f"MISSING  {key}")
            bad += 1
            continue
        if storage.file_sha256(path) != entry["sha256"]:
            print(f"CHECKSUM {key} does not match the manifest")
            bad += 1
        if "ticker" in entry:
            gaps = calendar_gaps(storage.read_table(path)["date"], expected)
            if gaps["missing"] or gaps["extra"]:
                bad += 1
                print(f"CALENDAR {key}: missing {gaps['missing'][:5]}, extra {gaps['extra'][:5]}")
    print("all files OK" if not bad else f"{bad} problem(s)")
    return 1 if bad else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--verify", action="store_true", help="re-download and compare checksums")
    mode.add_argument("--check", action="store_true", help="offline checksum and calendar check")
    parser.add_argument("--data-dir", type=Path, default=storage.DATA_DIR)
    args = parser.parse_args(argv)
    if args.verify:
        return verify(args.data_dir)
    if args.check:
        return check(args.data_dir)
    return build(args.data_dir, universe.START_DATE, universe.END_DATE, universe.ALL_TICKERS)


if __name__ == "__main__":
    sys.exit(main())
