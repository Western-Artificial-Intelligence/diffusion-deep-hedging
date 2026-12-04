"""Dividend-inclusive log returns and the pooled table, on hand-built examples."""

import numpy as np
import pandas as pd

from dhedge.marketdata.returns import build_pooled_returns, total_return_log_returns


def _prices(closes, dividends):
    return pd.DataFrame(
        {
            "date": pd.date_range("2016-01-04", periods=len(closes), freq="B"),
            "close": closes,
            "dividends": dividends,
        }
    )


def test_no_dividends_is_plain_log_return():
    r = total_return_log_returns(_prices([100.0, 110.0, 99.0], [0.0, 0.0, 0.0]))
    np.testing.assert_allclose(r.values, [np.log(1.1), np.log(0.9)])
    assert r.index[0] == pd.Timestamp("2016-01-05")  # first day has no return


def test_ex_dividend_drop_is_not_a_loss():
    # Stock at 100 pays a 2.00 dividend; on the ex-date it opens and closes at 98.
    # A holder still has 98 + 2 = 100, so the total return that day is zero.
    r = total_return_log_returns(_prices([100.0, 98.0], [0.0, 2.0]))
    np.testing.assert_allclose(r.values, [0.0], atol=1e-15)


def test_pooled_is_long_with_one_row_per_date_and_ticker():
    tables = {
        "AAA": _prices([100.0, 101.0, 102.0], [0.0, 0.0, 0.0]),
        "BBB": _prices([50.0, 49.0], [0.0, 0.0]),
    }
    pooled = build_pooled_returns(tables)
    assert list(pooled.columns) == ["date", "ticker", "log_return"]
    assert len(pooled) == 2 + 1
    assert not pooled.duplicated(["date", "ticker"]).any()
    np.testing.assert_allclose(
        pooled.loc[pooled.ticker == "BBB", "log_return"].values, [np.log(49 / 50)]
    )
