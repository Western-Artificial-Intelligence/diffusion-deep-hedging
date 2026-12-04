"""Checks on the downloaded files. Run the fetch script first; CI skips these."""

import pytest

from dhedge.marketdata import storage, universe
from dhedge.marketdata.returns import load_pooled_returns

pytestmark = pytest.mark.data


@pytest.fixture(scope="module")
def manifest():
    m = storage.load_manifest()
    if not m["files"]:
        pytest.skip("no manifest in data/")
    return m


def test_every_ticker_has_a_file(manifest):
    tickers = {e["ticker"] for e in manifest["files"].values() if "ticker" in e}
    assert tickers == set(universe.ALL_TICKERS)


def test_files_match_manifest_checksums(manifest):
    for key, entry in manifest["files"].items():
        path = storage.DATA_DIR / key
        assert storage.file_sha256(path) == entry["sha256"], key
        assert storage.content_hash(storage.read_table(path)) == entry["content_sha256"], key


def test_no_trading_days_missing(manifest):
    pytest.importorskip("pandas_market_calendars")
    from dhedge.marketdata.calendar import calendar_gaps, nyse_trading_days

    expected = nyse_trading_days(manifest["start"], manifest["end"])
    for key, entry in manifest["files"].items():
        if "ticker" in entry:
            gaps = calendar_gaps(storage.read_table(storage.DATA_DIR / key)["date"], expected)
            assert gaps == {"missing": [], "extra": []}, key


def test_pooled_returns_cover_the_pool(manifest):
    pooled = load_pooled_returns()
    assert set(pooled["ticker"]) == set(universe.POOL)
    assert pooled["log_return"].notna().all()
    assert not pooled.duplicated(["date", "ticker"]).any()
