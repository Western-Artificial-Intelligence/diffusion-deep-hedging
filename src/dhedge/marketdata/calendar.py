"""Check price tables against the NYSE trading calendar."""

import pandas as pd


def nyse_trading_days(start, end):
    import pandas_market_calendars as mcal

    days = mcal.get_calendar("NYSE").valid_days(start_date=start, end_date=end)
    return pd.DatetimeIndex(days.tz_localize(None).normalize()).astype("datetime64[ns]")


def calendar_gaps(dates, expected):
    """Missing and extra days. Only checks from the ticker's first date, so late listings are ok."""
    have = pd.DatetimeIndex(pd.to_datetime(dates)).normalize()
    if len(have) == 0:
        return {"missing": [], "extra": []}
    window = expected[(expected >= have.min()) & (expected <= have.max())]
    return {
        "missing": [str(d.date()) for d in window.difference(have)],
        "extra": [str(d.date()) for d in have.difference(expected)],
    }
