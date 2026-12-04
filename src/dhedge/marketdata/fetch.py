"""Download daily prices from Yahoo and rebuild data/ from scratch.

    python -m dhedge.marketdata.fetch            # download everything
    python -m dhedge.marketdata.fetch --verify   # download again and compare checksums
    python -m dhedge.marketdata.fetch --check    # offline checksum + calendar check

We don't store Yahoo's Adj Close because it gets revised every time a dividend is paid.
Instead we keep the raw close and dividends and compute returns ourselves.
"""

import argparse
import sys
import time
from datetime import date, timedelta
from pathlib import Path

from dhedge.marketdata import storage, universe
from dhedge.marketdata.calendar import calendar_gaps, nyse_trading_days
from dhedge.marketdata.returns import build_pooled_returns

SOURCE = "Yahoo Finance via yfinance"
RENAME = {
    "Open": "open",
    "High": "high",
    "Low": "low",
    "Close": "close",
    "Dividends": "dividends",
    "Stock Splits": "splits",
}


def download(ticker, start, end, retries=3):
    import yfinance as yf

    end_plus_one = (date.fromisoformat(end) + timedelta(days=1)).isoformat()  # yf end is exclusive
    for attempt in range(retries):
        try:
            raw = yf.Ticker(ticker).history(
                start=start, end=end_plus_one, auto_adjust=False, actions=True
            )
            break
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(2 * (attempt + 1))
    if raw.empty:
        raise RuntimeError(f"no data for {ticker}")

    df = raw.rename(columns=RENAME)
    for col in ["dividends", "splits"]:
        if col not in df:  # the index has no dividend column
            df[col] = 0.0
    return storage.canonicalize_prices(df)


def find_problems(prices, ticker):
    problems = []
    if prices["date"].duplicated().any():
        problems.append(f"{ticker}: duplicate dates")
    if prices["close"].isna().any():
        problems.append(f"{ticker}: missing closes")
    if (prices["close"] <= 0).any():
        problems.append(f"{ticker}: non-positive closes")
    return problems


def build(data_dir, start, end, tickers):
    import yfinance as yf

    today = date.today().isoformat()
    manifest = {
        "source": SOURCE,
        "yfinance_version": yf.__version__,
        "start": start,
        "end": end,
        "files": {},
    }
    tables = {}
    problems = []

    for ticker in tickers:
        prices = download(ticker, start, end)
        problems += find_problems(prices, ticker)
        path = storage.raw_path(universe.file_stem(ticker), data_dir)
        storage.write_table(prices, path)
        key, entry = storage.manifest_entry(
            prices, path, data_dir, ticker=ticker, source=SOURCE, pulled=today
        )
        manifest["files"][key] = entry
        tables[ticker] = prices
        print(f"{ticker:6s} {len(prices):5d} rows  {entry['first_date']} to {entry['last_date']}")

    pooled = build_pooled_returns({t: tables[t] for t in universe.POOL})
    path = storage.pooled_returns_path(data_dir)
    storage.write_table(pooled, path)
    key, entry = storage.manifest_entry(
        pooled, path, data_dir, source="computed from raw/", pulled=today
    )
    manifest["files"][key] = entry
    storage.save_manifest(manifest, data_dir)
    print(f"pooled returns: {len(pooled)} rows")

    for p in problems:
        print("PROBLEM:", p)
    return 1 if problems else 0


def verify(data_dir):
    manifest = storage.load_manifest(data_dir)
    if not manifest["files"]:
        print("no manifest, run the fetch first")
        return 1

    changed = 0
    for key, entry in sorted(manifest["files"].items()):
        if "ticker" not in entry:
            continue  # pooled returns are computed, not downloaded
        fresh = download(entry["ticker"], manifest["start"], manifest["end"])
        if storage.content_hash(fresh) == entry["content_sha256"]:
            print(f"same     {key}")
        else:
            changed += 1
            old = storage.read_table(data_dir / key)
            print(f"CHANGED  {key}: {describe_change(old, fresh)}")
    print(f"{changed} file(s) changed")
    return 1 if changed else 0


def describe_change(old, new):
    if len(old) != len(new) or not old["date"].equals(new["date"]):
        return f"dates differ ({len(old)} rows before, {len(new)} now)"
    diff = (old[storage.PRICE_COLUMNS] != new[storage.PRICE_COLUMNS]).any(axis=1)
    i = diff.to_numpy().argmax()
    return f"first change on {old.at[i, 'date'].date()}, {diff.sum()} rows differ"


def check(data_dir):
    manifest = storage.load_manifest(data_dir)
    if not manifest["files"]:
        print("no manifest, run the fetch first")
        return 1

    trading_days = nyse_trading_days(manifest["start"], manifest["end"])
    bad = 0
    for key, entry in sorted(manifest["files"].items()):
        path = data_dir / key
        if not path.exists():
            print(f"MISSING  {key}")
            bad += 1
            continue
        if storage.file_sha256(path) != entry["sha256"]:
            print(f"CHECKSUM {key} doesn't match the manifest")
            bad += 1
        if "ticker" in entry:
            gaps = calendar_gaps(storage.read_table(path)["date"], trading_days)
            if gaps["missing"] or gaps["extra"]:
                print(f"CALENDAR {key}: missing {gaps['missing'][:5]}, extra {gaps['extra'][:5]}")
                bad += 1
    print("all files OK" if bad == 0 else f"{bad} problem(s)")
    return 1 if bad else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Download and check market data.")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--data-dir", type=Path, default=storage.DATA_DIR)
    args = parser.parse_args(argv)

    if args.verify:
        return verify(args.data_dir)
    if args.check:
        return check(args.data_dir)
    return build(args.data_dir, universe.START_DATE, universe.END_DATE, universe.ALL_TICKERS)


if __name__ == "__main__":
    sys.exit(main())
