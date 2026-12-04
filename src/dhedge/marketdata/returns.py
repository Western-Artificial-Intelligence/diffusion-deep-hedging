"""Daily log returns (with dividends) and the pooled return table for Dev 2."""

import numpy as np
import pandas as pd

from dhedge.marketdata import storage


def total_return_log_returns(prices):
    # close isn't dividend adjusted, so add the dividend back on the ex-date
    close = prices["close"].to_numpy(dtype="float64")
    div = prices["dividends"].to_numpy(dtype="float64")
    r = np.log((close[1:] + div[1:]) / close[:-1])
    return pd.Series(r, index=pd.DatetimeIndex(prices["date"].iloc[1:]), name="log_return")


def build_pooled_returns(tables):
    parts = []
    for ticker, prices in tables.items():
        r = total_return_log_returns(prices)
        parts.append(pd.DataFrame({"date": r.index, "ticker": ticker, "log_return": r.values}))
    out = pd.concat(parts, ignore_index=True)
    return out.sort_values(["ticker", "date"]).reset_index(drop=True)


def load_pooled_returns(wide=False, data_dir=storage.DATA_DIR):
    """Long table (date, ticker, log_return), or one column per ticker if wide=True.

    Goes up to 2026 -- only use dates <= 2016-12-31 for fitting (firewall).
    """
    df = storage.read_table(storage.pooled_returns_path(data_dir))
    if wide:
        return df.pivot(index="date", columns="ticker", values="log_return")
    return df
