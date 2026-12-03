"""Daily log returns, including dividends, and the pooled return table for the generator."""

import numpy as np
import pandas as pd

from dhedge.marketdata import storage


def total_return_log_returns(prices: pd.DataFrame) -> pd.Series:
    """Daily log total returns from a canonical price table, indexed by date.

    r_t = log((close_t + dividend_t) / close_{t-1})

    ``close`` is not dividend-adjusted, so on an ex-dividend day it drops by about the dividend.
    Adding the dividend back means that drop isn't counted as a loss. Splits need no handling:
    Yahoo's close is already split-adjusted. The first day has no return and is dropped.
    """
    close = prices["close"].to_numpy(dtype="float64")
    div = prices["dividends"].to_numpy(dtype="float64")
    r = np.log((close[1:] + div[1:]) / close[:-1])
    return pd.Series(r, index=pd.DatetimeIndex(prices["date"].iloc[1:]), name="log_return")


def build_pooled_returns(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Long table with one row per (date, ticker): columns date, ticker, log_return."""
    parts = []
    for ticker, prices in tables.items():
        r = total_return_log_returns(prices)
        parts.append(pd.DataFrame({"date": r.index, "ticker": ticker, "log_return": r.values}))
    out = pd.concat(parts, ignore_index=True)
    return out.sort_values(["ticker", "date"]).reset_index(drop=True)


def load_pooled_returns(wide: bool = False, data_dir=storage.DATA_DIR) -> pd.DataFrame:
    """Read the pooled returns. ``wide=True`` pivots to one column per ticker (NaN before a
    ticker's first trading day).

    This file covers every date up to the snapshot end. Anything that fits a model must cut it at
    December 31, 2016 (the firewall).
    """
    df = storage.read_table(storage.pooled_returns_path(data_dir))
    if wide:
        return df.pivot(index="date", columns="ticker", values="log_return")
    return df
