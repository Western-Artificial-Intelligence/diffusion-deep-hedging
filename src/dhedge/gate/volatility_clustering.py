"""Volatility-clustering statistics for the admission gate."""

import numpy as np


def absolute_return_acf(returns: np.ndarray, max_lag: int = 20) -> np.ndarray:
    """Calculate autocorrelation of absolute returns within each window.

    Rows represent independent windows; columns represent trading days.
    Pairs never cross from one window into another.
    """
    windows = np.asarray(returns, dtype=float)

    if windows.ndim != 2:
        raise ValueError("Returns must be a 2D array of windows.")

    if windows.shape[1] <= max_lag:
        raise ValueError("Windows must be longer than max_lag.")

    if not np.all(np.isfinite(windows)):
        raise ValueError("Returns must contain only finite values.")

    absolute_returns = np.abs(windows)
    correlations = []

    for lag in range(1, max_lag + 1):
        within_window_correlations = []

        for window in absolute_returns:
            earlier = window[:-lag]
            later = window[lag:]

            if np.std(earlier) == 0 or np.std(later) == 0:
                raise ValueError("Cannot calculate correlation for constant values.")

            correlation = np.corrcoef(earlier, later)[0, 1]
            within_window_correlations.append(correlation)

        correlations.append(float(np.mean(within_window_correlations)))

    return np.asarray(correlations)


def volatility_clustering_gate(
    generated_returns: np.ndarray,
    reference_returns: np.ndarray,
    *,
    strength_fraction: float,
    max_lag: int = 20,
) -> tuple[bool, float, float]:
    """Test whether generated returns preserve volatility clustering."""
    if not 0.0 < strength_fraction <= 1.0:
        raise ValueError("strength_fraction must be between 0 and 1.")

    reference = np.asarray(reference_returns, dtype=float)

    if reference.ndim == 1:
        reference = reference.reshape(1, -1)

    generated_acf = absolute_return_acf(generated_returns, max_lag)
    reference_acf = absolute_return_acf(reference, max_lag)

    reference_min = float(np.min(reference_acf))
    if reference_min <= 0:
        raise ValueError("Reference returns must show positive clustering through max_lag.")

    statistic = float(np.min(generated_acf))
    threshold = strength_fraction * reference_min

    passed = bool(statistic > 0 and statistic >= threshold)

    return passed, statistic, threshold
