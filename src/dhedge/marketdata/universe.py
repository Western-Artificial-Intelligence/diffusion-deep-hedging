"""Tickers to download and the date range of the snapshot."""

START_DATE = "2000-01-01"
# Fixed so reruns give the same files. Change it in a PR if we need newer data.
END_DATE = "2026-11-30"

INDEX = "^GSPC"  # S&P 500 price index (no dividends)

# Pool for the generator. All have Yahoo history back to ~2000 and no spin-offs before 2017.
POOL_STOCKS = [
    "AAPL", "MSFT", "AMZN", "ORCL", "CSCO", "INTC", "IBM", "TXN", "QCOM",
    "JPM", "BAC", "WFC", "JNJ", "PFE", "MRK", "AMGN", "UNH", "XOM", "CVX",
    "PG", "KO", "PEP", "WMT", "HD", "MCD", "COST", "DIS", "CAT",
]  # fmt: skip
POOL_ETFS = ["SPY", "QQQ", "DIA", "IWM", "EFA", "XLF", "XLK", "XLE"]  # IWM, EFA start later

POOL = POOL_STOCKS + POOL_ETFS
ALL_TICKERS = [INDEX] + POOL


def file_stem(ticker):
    # "^GSPC" -> "GSPC" since ^ is annoying in file names
    return ticker.replace("^", "")
