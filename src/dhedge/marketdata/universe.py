"""Which tickers we download, and the fixed date range of the snapshot.

The end date is pinned on purpose. If it moved with the calendar, every rerun would add rows and
every checksum would change. To extend the data, change END_DATE in a reviewed PR and rebuild.
"""

START_DATE = "2000-01-01"
END_DATE = "2026-11-30"  # inclusive

# The S&P 500 price index. SPX options settle on this level. It ignores dividends.
INDEX = "^GSPC"

# Pool of liquid underliers for Dev 2's generator. Chosen to have continuous Yahoo history under
# the same ticker since 2000 (or soon after) and no pre-2017 spin-off that would show up as a fake
# one-day crash. Every name is a survivor as of today, so the pool carries survivorship bias.
POOL_STOCKS = [
    "AAPL", "MSFT", "AMZN", "ORCL", "CSCO", "INTC", "IBM", "TXN", "QCOM",  # tech
    "JPM", "BAC", "WFC",  # banks
    "JNJ", "PFE", "MRK", "AMGN", "UNH",  # health care
    "XOM", "CVX",  # energy
    "PG", "KO", "PEP", "WMT", "HD", "MCD", "COST", "DIS",  # consumer
    "CAT",  # industrials
]  # fmt: skip

# Broad equity ETFs. QQQ traded as QQQQ from 2004 to 2011; Yahoo serves the whole history as QQQ.
# IWM starts in May 2000, EFA in August 2001.
POOL_ETFS = ["SPY", "QQQ", "DIA", "IWM", "EFA", "XLF", "XLK", "XLE"]

POOL = POOL_STOCKS + POOL_ETFS

# Everything the fetch script downloads. SPY is in the pool and is also the SPX proxy.
ALL_TICKERS = [INDEX, *POOL]


def file_stem(ticker: str) -> str:
    """File name for a ticker. "^GSPC" becomes "GSPC"; other tickers are unchanged."""
    return ticker.replace("^", "")
