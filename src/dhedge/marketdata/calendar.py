"""Compare the dates in a price table with the days the exchange was open."""

import pandas as pd


def nyse_trading_days(start: str, end: str) -> pd.DatetimeIndex:
    """Every NYSE trading day from start to end inclusive, as tz-naive dates.

    Includes the unplanned closures (September 11-14, 2001, Hurricane Sandy, national days of
    mourning), because pandas_market_calendars knows about them.
    """
    import pandas_market_calendars as mcal  # optional dependency, only needed for this check

    days = mcal.get_calendar("NYSE").valid_days(start_date=start, end_date=end)
    return pd.DatetimeIndex(days.tz_localize(None).normalize()).astype("datetime64[ns]")


def calendar_gaps(dates, expected: pd.DatetimeIndex) -> dict[str, list[str]]:
    """Days missing from ``dates`` and days in ``dates`` that should not exist.

    Only the stretch from the first to the last date in ``dates`` is checked, so a ticker that
    starts trading after the snapshot start (an IPO, a new ETF) is not counted as missing days.
    """
    have = pd.DatetimeIndex(pd.to_datetime(dates)).normalize()
    if len(have) == 0:
        return {"missing": [], "extra": []}
    window = expected[(expected >= have.min()) & (expected <= have.max())]
    missing = window.difference(have)
    extra = have.difference(expected)
    return {
        "missing": [str(d.date()) for d in missing],
        "extra": [str(d.date()) for d in extra],
    }
