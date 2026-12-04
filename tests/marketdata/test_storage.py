"""Canonical form, checksums and the manifest. No network, no files in data/."""

import pandas as pd
import pytest

from dhedge.marketdata import storage


def _yahoo_like(closes, dividends=None, tz="America/New_York"):
    """A small table shaped like yfinance output: tz-aware date index, capitalised columns."""
    n = len(closes)
    idx = pd.date_range("2016-01-04", periods=n, freq="B", tz=tz, name="Date")
    return pd.DataFrame(
        {
            "open": closes,
            "high": closes,
            "low": closes,
            "close": closes,
            "dividends": dividends or [0.0] * n,
            "splits": [0.0] * n,
        },
        index=idx,
    )


def test_canonical_dates_are_tz_naive_calendar_dates():
    df = storage.canonicalize_prices(_yahoo_like([100.0, 101.0, 102.0]))
    assert df["date"].dt.tz is None
    # Midnight New York must stay on the same calendar day, not shift to the previous one.
    assert list(df["date"].dt.strftime("%Y-%m-%d")) == ["2016-01-04", "2016-01-05", "2016-01-06"]
    assert list(df.columns) == ["date", *storage.PRICE_COLUMNS]


def test_content_hash_ignores_float_noise_below_rounding():
    a = storage.canonicalize_prices(_yahoo_like([7150.390137, 7227.410156]))
    b = storage.canonicalize_prices(_yahoo_like([7150.39013671875, 7227.41015625]))
    assert storage.content_hash(a) == storage.content_hash(b)


def test_content_hash_sees_a_real_change():
    a = storage.canonicalize_prices(_yahoo_like([100.0, 101.0]))
    b = storage.canonicalize_prices(_yahoo_like([100.0, 101.01]))
    assert storage.content_hash(a) != storage.content_hash(b)


def test_content_hash_does_not_depend_on_row_order():
    frame = _yahoo_like([100.0, 101.0, 102.0])
    a = storage.canonicalize_prices(frame)
    b = storage.canonicalize_prices(frame.iloc[::-1])
    assert storage.content_hash(a) == storage.content_hash(b)


def test_write_read_round_trip_keeps_content_hash(tmp_path):
    df = storage.canonicalize_prices(_yahoo_like([100.0, 101.5, 99.25], [0.0, 0.5, 0.0]))
    path = storage.raw_path("TEST", tmp_path)
    storage.write_table(df, path)
    assert storage.content_hash(storage.read_table(path)) == storage.content_hash(df)


def test_manifest_round_trip(tmp_path):
    df = storage.canonicalize_prices(_yahoo_like([100.0, 101.0]))
    path = storage.raw_path("TEST", tmp_path)
    storage.write_table(df, path)
    key, entry = storage.manifest_entry(df, path, tmp_path, ticker="TEST", pulled="2026-12-03")
    assert key == "raw/TEST.parquet"
    assert entry["rows"] == 2
    assert entry["first_date"] == "2016-01-04"
    assert entry["sha256"] == storage.file_sha256(path)
    storage.save_manifest({"files": {key: entry}}, tmp_path)
    assert storage.load_manifest(tmp_path)["files"][key] == entry


def test_missing_manifest_is_empty(tmp_path):
    assert storage.load_manifest(tmp_path) == {"files": {}}


@pytest.mark.parametrize("ticker, stem", [("^GSPC", "GSPC"), ("SPY", "SPY")])
def test_file_stem(ticker, stem):
    from dhedge.marketdata.universe import file_stem

    assert file_stem(ticker) == stem
