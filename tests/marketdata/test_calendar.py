"""Trading-calendar gap detection on hand-built dates."""

import pandas as pd

from dhedge.marketdata.calendar import calendar_gaps

EXPECTED = pd.DatetimeIndex(["2016-01-04", "2016-01-05", "2016-01-06", "2016-01-07"])


def test_complete_dates_have_no_gaps():
    assert calendar_gaps(EXPECTED, EXPECTED) == {"missing": [], "extra": []}


def test_missing_day_is_reported():
    have = EXPECTED.delete(1)
    assert calendar_gaps(have, EXPECTED)["missing"] == ["2016-01-05"]


def test_extra_day_is_reported():
    have = EXPECTED.append(pd.DatetimeIndex(["2016-01-09"]))  # a Saturday
    assert calendar_gaps(have, EXPECTED)["extra"] == ["2016-01-09"]


def test_late_start_is_not_missing_days():
    # A ticker that lists on the 6th should only be checked from the 6th on.
    assert calendar_gaps(EXPECTED[2:], EXPECTED) == {"missing": [], "extra": []}
