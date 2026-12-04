"""Tests for the volatility-clustering admission gate."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from dhedge.gate.volatility_clustering import volatility_clustering_gate


def test_gbm_fails_volatility_clustering():
    """GBM should fail because its daily volatility is constant."""
    rng = np.random.default_rng(2026)

    # Simulate 1,000 GBM windows, each containing 80 daily log returns.
    annual_return = 0.08
    annual_volatility = 0.20

    gbm_returns = rng.normal(
        loc=(annual_return - 0.5 * annual_volatility**2) / 252,
        scale=annual_volatility / np.sqrt(252),
        size=(1000, 80),
    )

    # Controlled positive-ACF reference for testing gate mechanics.
    # This is NOT real SPY data.
    reference = np.tile(np.linspace(0.01, 0.03, 80), (1000, 1))

    passed, statistic, threshold = volatility_clustering_gate(
        gbm_returns,
        reference,
        strength_fraction=0.5,
    )

    assert passed is False
    assert statistic < threshold


def test_ar1_fails_volatility_clustering():
    """AR(1) return dependence should not mimic persistent volatility clustering."""
    rng = np.random.default_rng(2027)

    # Generate 1,000 independent windows of 80 daily observations.
    innovations = rng.normal(size=(1000, 80))
    ar1_returns = np.zeros_like(innovations)

    coefficient = 0.2

    for day in range(1, 80):
        ar1_returns[:, day] = coefficient * ar1_returns[:, day - 1] + innovations[:, day]

    # Controlled reference with positive absolute-return autocorrelation.
    reference = np.tile(np.linspace(0.01, 0.03, 80), (1000, 1))

    passed, statistic, threshold = volatility_clustering_gate(
        ar1_returns,
        reference,
        strength_fraction=0.5,
    )

    assert passed is False
    assert statistic < threshold


@pytest.mark.data
def test_historical_spy_passes_volatility_clustering():
    """Historical SPY returns should exhibit clustering through lag 20."""

    data_path = Path("data/spy_2000_2016.csv")

    if not data_path.exists():
        pytest.skip("Historical SPY data is not available locally.")

    prices = pd.read_csv(data_path)["Close"].to_numpy()
    returns = np.diff(np.log(prices))

    # Use non-overlapping windows of 252 trading days.
    window_size = 252
    n_windows = len(returns) // window_size
    assert n_windows >= 2

    spy_windows = returns[: n_windows * window_size].reshape(n_windows, window_size)

    passed, statistic, threshold = volatility_clustering_gate(
        spy_windows,
        spy_windows,
        strength_fraction=0.5,
    )

    assert statistic > 0
    assert passed is True
    assert statistic >= threshold
